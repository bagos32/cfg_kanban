"""Offline business/adapter tests. Native MariaDB/valuation acceptance is separate."""
import ast
from contextvars import ContextVar
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace, ModuleType
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.services import production_short_close_model as rules
from cfg_kanban.services.permission_bridge_model import fingerprint

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'services/production_short_close.py'
DT = 'CFG Kanban Production Short Close'


class Doc(SimpleNamespace):
    def get(self, name, default=None): return getattr(self,name,default)
    def set(self, name, value): setattr(self,name,value)
    def update(self, values): self.__dict__.update(values)
    def as_dict(self): return self.__dict__.copy()
    def save(self, **kwargs): return self
    def reload(self): return self
    def insert(self, **kwargs): self.name='KSC-TEST';return self
    def db_set(self, values, **kwargs): self.update(values)
    def is_new(self): return False


def functions(names, namespace):
    tree=ast.parse(SOURCE.read_text())
    selected=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names]
    for node in selected: node.decorator_list=[]
    exec(compile(ast.Module(body=selected,type_ignores=[]),str(SOURCE),'exec'),namespace)
    return namespace


def fail(message): raise ValueError(message)


class TestShortCloseQuantities(unittest.TestCase):
    def test_100_planned_75_good_25_unproduced(self):
        self.assertEqual(rules.assess(dict(planned_qty=100,reported_good_qty=75),75),
            dict(original_qty=100,accepted_qty=75,unproduced_qty=25))

    def test_invalid_count_full_output_and_discrepancy_refused(self):
        for count in (None,'bad',0,-1,float('nan'),float('inf'),74,76,100):
            with self.subTest(count=count), self.assertRaises(ValueError):
                rules.assess(dict(planned_qty=100,reported_good_qty=75),count)

    def test_stock_and_quality_blockers_are_not_ignored(self):
        with self.assertRaisesRegex(ValueError,'QC Hold'):
            rules.assess(dict(planned_qty=100,reported_good_qty=75,blockers=['QC Hold']),75)

    def test_actions_must_follow_approval_then_replan_then_settlement(self):
        for state,action in [('Requested','Replan Short Close'),('Requested','Finalize Short Close'),
                ('Approved','Finalize Short Close'),('Completed','Approve Short Close'),
                ('Awaiting ERP Settlement','Withdraw Short Close')]:
            with self.subTest(state=state,action=action),self.assertRaises(ValueError):rules.transition(state,action)
        for state,action in [('Requested','Approve Short Close'),('Approved','Replan Short Close'),
                ('Awaiting ERP Settlement','Finalize Short Close'),('Requested','Withdraw Short Close')]:
            rules.transition(state,action)


class TestShortCloseAdapter(unittest.TestCase):
    def setUp(self):
        self.record=Mock()
        events=ModuleType('cfg_kanban.services.events');events.record=self.record
        self.patch=patch.dict('sys.modules',{'cfg_kanban.services.events':events});self.patch.start();self.addCleanup(self.patch.stop)
        self.order=Doc(name='WO-TEST',qty=100,production_item='FG',company='A',required_items=[],
            bom_no='BOM',skip_transfer=1,transfer_material_against='Work Order',wip_warehouse='WIP',fg_warehouse='FGWH')
        self.cycle=Doc(name='CYCLE',effective_cycle_qty=100,planned_qty=100,stock_uom='Nos')
        self.jobcard=Doc(name='JC',operation='Pack',operation_id='OP-ROW',workstation='PACK',docstatus=0,
            for_quantity=100,total_completed_qty=75,process_loss_qty=25,items=[],time_logs=[Doc(name='TIME',completed_qty=75,employee='MEI')],status='Work In Progress')
        self.native_calls=[]
        self.jobcard.get_required_items=lambda:self.native_calls.append('native required items')
        def save():
            self.native_calls.append('native save')
            self.jobcard.process_loss_qty=max(0,self.jobcard.for_quantity-self.jobcard.total_completed_qty)
        def submit():
            self.native_calls.append('native submit');self.jobcard.docstatus=1;self.jobcard.status='Completed'
        self.jobcard.save=save;self.jobcard.submit=submit
        self.current=None
        self.frappe=Mock();self.frappe.get_doc.side_effect=self.document;self.frappe.as_json=lambda v:json.dumps(v,default=str)
        self.ns=functions(['_snapshot','_summary','_save','_perform','closure_qty'],dict(
            frappe=self.frappe,DT=DT,DOCTYPE=DT,rules=rules,EPS=1e-6,flt=lambda x:float(x or 0),cint=lambda x:int(x or 0),
            fingerprint=fingerprint,_fail=fail,now_datetime=lambda:'2026-12-24 12:00:00',
            _jobs=lambda *a,**k:[self.jobcard],_live=lambda order:self.current,
            _facts=lambda *a,**k:dict(planned_qty=100,reported_good_qty=75),
            _assess=rules.assess,_finalize=Mock(),MUTATION=ContextVar('testmutation',default=None),CLOSING=ContextVar('testclosing',default=None)))
        self.actor=dict(profile=Doc(employee='SARA'))
        self.worker=Doc(name='JOB1',action='Request Short Close',operator_session='SESSION',terminal_user='terminal',permission_mode='Native ERP Permissions')
        self.payload=dict(physical_good_qty=75,reason='Never produced: stop after 75',short_close=None)

    def document(self, value):
        self.current=Doc(**value);return self.current

    def perform(self, action):
        self.worker.action=action
        if self.current:self.payload['short_close']=self.current.name
        return self.ns['_perform'](self.worker,self.payload,self.actor,self.cycle,self.order,Doc(name="MASTER"))

    def test_request_approval_native_replan_preserves_100_target(self):
        self.perform('Request Short Close')
        self.assertEqual(self.current.status,'Requested');self.assertEqual(self.current.snapshot_hash,fingerprint(json.loads(self.current.snapshot_json)))
        self.perform('Approve Short Close');self.assertEqual(self.current.approved_by,'SARA')
        self.perform('Replan Short Close')
        self.assertEqual(self.native_calls,['native required items','native save','native submit'])
        self.assertEqual(self.jobcard.for_quantity,75);self.assertEqual(self.jobcard.process_loss_qty,0)
        self.assertEqual(self.order.qty,100);self.assertEqual(self.current.unproduced_qty,25)
        self.assertEqual(self.current.status,'Awaiting ERP Settlement')
        self.assertEqual(json.loads(self.current.snapshot_json)['jobs'][0]['target'],100)
        self.assertEqual(json.loads(self.current.replanned_snapshot_json)['jobs'][0]['target'],75)
        self.assertEqual(self.record.call_count,3)

    def test_already_full_draft_preserves_item_identity_before_native_submit(self):
        self.jobcard.for_quantity=75;self.jobcard.process_loss_qty=0
        self.jobcard.items=[Doc(name='ORIGINAL-CHILD',item_code='RAW',required_qty=75)]
        self.perform('Request Short Close');self.perform('Approve Short Close');self.perform('Replan Short Close')
        self.assertEqual(self.native_calls,['native submit'])
        self.assertEqual(self.jobcard.items[0].name,'ORIGINAL-CHILD')

    def test_changed_evidence_invalidates_approval(self):
        self.perform('Request Short Close');self.jobcard.total_completed_qty=74
        with self.assertRaisesRegex(ValueError,'evidence changed'):self.perform('Approve Short Close')
        self.assertEqual(self.current.status,'Requested')

    def test_parallel_request_and_repeat_transition_cannot_duplicate(self):
        self.perform('Request Short Close')
        with self.assertRaisesRegex(ValueError,'already exists'):self.perform('Request Short Close')
        self.perform('Approve Short Close')
        with self.assertRaisesRegex(ValueError,'not valid'):self.perform('Approve Short Close')
        self.assertEqual(self.record.call_count,2)

    def test_withdraw_before_replan_frees_scope_and_retains_history(self):
        self.perform('Request Short Close');self.perform('Withdraw Short Close')
        self.assertEqual(self.current.status,'Withdrawn');self.assertIsNone(self.current.active_work_order)
        self.assertEqual(self.jobcard.for_quantity,100);self.assertTrue(self.current.snapshot_json)

    def test_finalize_is_a_separate_gate(self):
        self.perform('Request Short Close');self.perform('Approve Short Close');self.perform('Replan Short Close')
        self.ns['_finalize'].side_effect=ValueError('Manufacture must submit first')
        with self.assertRaisesRegex(ValueError,'Manufacture must submit'):self.perform('Finalize Short Close')
        self.assertEqual(self.current.status,'Awaiting ERP Settlement');self.assertEqual(self.order.qty,100)

    def test_closure_quantity_requires_exact_private_context(self):
        self.perform('Request Short Close');self.perform('Approve Short Close');self.perform('Replan Short Close')
        fn=self.ns['closure_qty'];self.assertIsNone(fn(self.cycle,self.order))
        marker=self.ns['CLOSING'].set(self.current)
        try:
            self.assertIsNone(fn(self.cycle,self.order))
            mutation=self.ns['MUTATION'].set('WO-TEST')
            try:
                self.assertEqual(fn(self.cycle,self.order),75)
                self.assertIsNone(fn(Doc(name='OTHER'),self.order))
            finally:self.ns['MUTATION'].reset(mutation)
        finally:self.ns['CLOSING'].reset(marker)


class TestShortCloseNativeGuards(unittest.TestCase):
    def setUp(self):
        self.order=Doc(name='WO',qty=100,produced_qty=0,status='In Process')
        self.disposition=Doc(name='SC',status='Requested',original_qty=100,accepted_qty=75)
        self.db=Mock();self.frappe=Mock(db=self.db);self.frappe.get_doc.return_value=self.order
        self.ns=functions(['validate_native','assert_execution_open'],dict(frappe=self.frappe,_live=lambda o:self.disposition,
            _fail=fail,flt=lambda x:float(x or 0),cint=lambda x:int(x or 0),EPS=1e-6,
            MUTATION=ContextVar('mutation_guard',default=None),CLOSING=ContextVar('close_guard',default=None)))
        self.entry=Doc(doctype='Stock Entry',name='STE',work_order='WO',purpose='Manufacture',fg_completed_qty=75,process_loss_qty=0)

    def test_pending_request_freezes_direct_job_card_and_stock_entry(self):
        for doc in [Doc(doctype='Job Card',work_order='WO'),self.entry]:
            with self.subTest(doc=doc.doctype),self.assertRaises(ValueError):self.ns['validate_native'](doc,'before_validate')

    def test_approved_settlement_exact_limit_no_loss_or_new_transfer(self):
        self.disposition.status='Awaiting ERP Settlement';self.ns['validate_native'](self.entry,'before_submit')
        for qty,loss in [(76,0),(75,25)]:
            self.entry.fg_completed_qty=qty;self.entry.process_loss_qty=loss
            with self.assertRaises(ValueError):self.ns['validate_native'](self.entry,'before_submit')
        self.entry.purpose='Material Transfer for Manufacture';self.entry.process_loss_qty=0
        with self.assertRaisesRegex(ValueError,'No new raw-material'):self.ns['validate_native'](self.entry,'before_submit')
        self.entry.is_return=1;self.ns['validate_native'](self.entry,'before_submit')

    def test_finalized_record_cannot_be_cancelled_or_work_order_retargeted(self):
        self.disposition.status='Completed'
        with self.assertRaises(ValueError):self.ns['validate_native'](self.entry,'before_cancel')
        self.order.doctype='Work Order';self.order.qty=75
        with self.assertRaises(ValueError):self.ns['validate_native'](self.order,'validate')

    def test_closed_and_frozen_work_orders_block_floor_execution(self):
        self.db.get_value.return_value='WO'
        self.order.status='Closed'
        with self.assertRaisesRegex(ValueError,'Closed'):self.ns['assert_execution_open']('CYCLE')
        self.order.status='In Process'
        with self.assertRaisesRegex(ValueError,'frozen'):self.ns['assert_execution_open']('CYCLE')
        self.disposition=None;self.ns['assert_execution_open']('NEW-CYCLE')

    def test_native_job_card_change_is_allowed_only_in_controlled_worker(self):
        jc=Doc(doctype='Job Card',work_order='WO')
        token=self.ns['MUTATION'].set('WO')
        try:self.ns['validate_native'](jc,'before_validate')
        finally:self.ns['MUTATION'].reset(token)
        with self.assertRaises(ValueError):self.ns['validate_native'](jc,'before_validate')


class TestShortClosePermissionAdapter(unittest.TestCase):
    def setUp(self):
        self.profile=Doc(can_override=1);self.session=Doc(terminal_user='terminal')
        self.cycle=Doc(doctype='CFG Kanban Cycle');self.order=Doc(doctype='Work Order',company='A')
        self.master=Doc(doctype='CFG Kanban Master');self.jc=Doc(doctype='Job Card',operation='Pack',workstation='PACK')
        self.frappe=Mock();self.frappe.has_permission.return_value=True;self.frappe.get_roles.return_value=['Manufacturing Manager']
        self.bridge=Mock();self.bridge._company_allowed.return_value=True;self.bridge._deny.side_effect=PermissionError
        self.actor=dict(setup=Doc(name='BRIDGE',execution_user='executor',allow_production_short_close=1))
        self.bridge._actor.return_value=self.actor
        self.ns=functions(['_rights'],dict(bridge=self.bridge,frappe=self.frappe,cint=lambda v:int(v or 0),DOCTYPE=DT))
    def call(self):return self.ns['_rights'](self.profile,self.session,self.cycle,self.order,self.master,[self.jc])
    def test_native_authority_needs_no_mirror_setup(self):
        self.assertEqual(self.call()['mode'],'Native ERP Permissions');self.bridge._actor.assert_not_called()
    def test_mirrored_authority_requires_both_company_adapter_and_role_matrix(self):
        self.frappe.has_permission.return_value=False
        self.assertEqual(self.call()['mode'],'Mirrored ERP Roles')
        self.assertTrue(self.bridge.require.call_count>=8)
        self.actor['setup'].allow_production_short_close=0
        with self.assertRaises(PermissionError):self.call()
    def test_override_and_company_scope_are_not_role_name_aliases(self):
        self.profile.can_override=0
        with self.assertRaises(PermissionError):self.call()
        self.profile.can_override=1;self.bridge._company_allowed.return_value=False
        self.bridge._actor.side_effect=PermissionError('wrong Company')
        with self.assertRaisesRegex(PermissionError,'wrong Company'):self.call()
    def test_authorization_supports_native_and_mapping_permission_rows(self):
        self.frappe.get_meta.return_value=Doc(permissions=[{'role':'Manufacturing Manager','read':1,'write':1}])
        self.frappe.permissions.get_user_permissions.return_value={}
        actor=dict(mode='Native ERP Permissions',profile=Doc(employee='SARA'),session=Doc(terminal_user='terminal',terminal_browser_hash='BINDING'),roles=['Manufacturing Manager'],execution_user='terminal')
        from cfg_kanban.services import permission_bridge_model
        ns=functions(['_authorization'],dict(frappe=self.frappe,bridge=Doc(model=permission_bridge_model),DOCTYPE=DT,fingerprint=fingerprint))
        self.assertEqual(len(ns['_authorization'](actor)),64)

    def test_current_job_operations_and_workstations_are_checked(self):
        self.bridge._scope.side_effect=PermissionError('wrong workstation')
        with self.assertRaisesRegex(PermissionError,'wrong workstation'):self.call()


class TestShortCloseContracts(unittest.TestCase):
    def test_native_validation_and_loss_are_not_bypassed(self):
        source=SOURCE.read_text()
        for forbidden in ['jc.db_set','jc.process_loss_qty =','order.qty =','ignore_validate =','ignore_mandatory =']:
            self.assertNotIn(forbidden,source)
        self.assertIn('jc.get_required_items()',source);self.assertIn('jc.save()',source);self.assertIn('jc.submit()',source)
        self.assertIn("close_work_order(order.name, 'Closed')",source)
        self.assertIn('frappe.db.rollback(save_point=point)',source)
    def test_normal_completion_exception_is_only_private_and_exact(self):
        source=(ROOT/'integrations/erp_feedback.py').read_text()
        self.assertIn('short_close_qty = closure_qty(cycle, work_order)',source)
        self.assertIn('work_order.status == "Closed" and short_close_qty is not None',source)
        self.assertIn('required_qty = (short_close_qty if short_close_qty is not None else',source)
    def test_stock_and_output_identity_checks_are_retained(self):
        source=SOURCE.read_text()
        for check in ['_assert_material_balance(order, cycle, jobs)','_assert_output_settlement(order)',
            'received-flt(doc.accepted_qty)','flt(order.produced_qty)-received','frappe.get_doc(\'Work Order\', name, for_update=True)']:
            self.assertIn(check,source)
    def test_schema_defaults_off_and_unique_active_order(self):
        folder=ROOT/'cfg_kanban/doctype'
        d=json.loads((folder/'cfg_kanban_production_short_close/cfg_kanban_production_short_close.json').read_text())
        self.assertTrue(next(f for f in d['fields'] if f['fieldname']=='active_work_order')['unique'])
        settings=json.loads((folder/'cfg_kanban_settings/cfg_kanban_settings.json').read_text())
        self.assertEqual(next(f for f in settings['fields'] if f['fieldname']=='enable_production_short_close')['default'],'0')




class TestShortCloseAssessment(unittest.TestCase):
    def setUp(self):
        self.jc=Doc(name='JC',operation_id='OP',operation='Pack',workstation='PACK',for_quantity=100,
            total_completed_qty=75,docstatus=0,status='Work In Progress',process_loss_qty=25,
            is_corrective_job_card=0,scrap_items=[],time_logs=[Doc(to_time='END',completed_qty=75)],transferred_qty=0,requested_qty=0)
        self.order=Doc(name='WO',docstatus=1,status='Not Started',qty=100,produced_qty=0,process_loss_qty=0,
            production_item='FG',operations=[Doc(name='OP',operation='Pack',idx=1)])
        self.cycle=Doc(name='CYCLE',status='In Production',kanban_card='CARD',stock_uom='Nos',effective_cycle_qty=100)
        self.card=Doc(card_type='Physical Batch Card',active_cycle='CYCLE',blocked=0,kanban_master='MASTER')
        self.item=Doc(stock_uom='Nos',has_serial_no=0)
        self.master=Doc(name='MASTER',stock_uom='Nos')
        self.rows={};self.frappe=Mock();self.frappe.get_doc.return_value=self.card;self.frappe.get_cached_doc.return_value=self.item
        self.frappe.get_all.side_effect=lambda dt,**kw:self.rows.get(dt,[])
        self.frappe.db.sql.return_value=[]
        cancel=ModuleType('cfg_kanban.services.production_cancellation');cancel.assert_cycle_not_under_cancellation=Mock()
        hopper=ModuleType('cfg_kanban.services.operation_hoppers');hopper.assert_no_open_hoppers=Mock()
        self.patch=patch.dict('sys.modules',{'cfg_kanban.services.production_cancellation':cancel,'cfg_kanban.services.operation_hoppers':hopper});self.patch.start();self.addCleanup(self.patch.stop)
        self.ns=functions(['_facts'],dict(frappe=self.frappe,EPS=1e-6,flt=lambda x:float(x or 0),cint=lambda x:int(x or 0)))
    def facts(self,**kwargs):return self.ns['_facts'](self.cycle,self.order,self.master,[self.jc],**kwargs)
    def test_native_draft_inferred_loss_is_not_misclassified_as_recorded_reject(self):
        facts=self.facts();self.assertEqual(facts['blockers'],[]);self.assertEqual(facts['reported_good_qty'],75)
    def test_existing_job_card_stock_entry_refuses_target_replan(self):
        self.frappe.db.sql.return_value=[('STE',)]
        self.assertIn('Stock Entry exists','; '.join(self.facts()['blockers']))
    def test_native_transfer_or_request_quantities_refuse_rebuild(self):
        for field in ('transferred_qty','requested_qty'):
            setattr(self.jc,field,1);self.assertTrue(self.facts()['blockers']);setattr(self.jc,field,0)
    def test_reject_open_allocation_draft_command_and_material_run_are_blockers(self):
        for dt in ('CFG Kanban Process Execution','CFG Kanban Runtime Allocation','Stock Entry','CFG ERP Command','CFG Kanban Operation Material Run'):
            self.rows[dt]=['TEST'];self.assertTrue(self.facts()['blockers']);self.rows.clear()
    def test_unstarted_job_timer_and_retargeted_owner_are_rejected(self):
        self.jc.time_logs[0].to_time=None;self.assertTrue(self.facts()['blockers']);self.jc.time_logs[0].to_time='END'
        self.jc.total_completed_qty=0;self.assertTrue(self.facts()['blockers']);self.jc.total_completed_qty=75
        self.cycle.effective_cycle_qty=75;self.assertTrue(self.facts()['blockers'])
    def test_serial_demand_and_previous_manufacture_need_other_adapters(self):
        self.item.has_serial_no=1;self.assertTrue(self.facts()['blockers']);self.item.has_serial_no=0
        self.order.sales_order='SO';self.assertTrue(self.facts()['blockers']);self.order.sales_order=None
        self.order.produced_qty=10;self.assertTrue(self.facts()['blockers']);self.assertFalse(self.facts(after_replan=True)['blockers'])
    def test_wrong_final_operation_identity_is_not_guessed(self):
        self.jc.operation_id='OTHER';self.assertTrue(self.facts()['blockers'])
    def test_reused_physical_card_cannot_close_old_wo(self):
        self.card.active_cycle='NEXT-CYCLE';self.assertTrue(self.facts()['blockers'])


class TestShortCloseWorkerRollback(unittest.TestCase):
    setUp=TestShortCloseAdapter.setUp
    document=TestShortCloseAdapter.document
    perform=TestShortCloseAdapter.perform
    def test_native_submission_failure_rolls_back_replan_and_leaves_review_approved(self):
        from contextlib import contextmanager
        self.perform('Request Short Close');self.perform('Approve Short Close')
        self.worker.update(dict(action='Replan Short Close',state='Queued',production_cycle='CYCLE',
            payload_json=json.dumps(dict(self.payload,action='Replan Short Close',cycle_name='CYCLE'))))
        self.worker.request_hash=fingerprint(json.loads(self.worker.payload_json))
        captured={}
        def savepoint(name):
            captured['jc']=self.jobcard.__dict__.copy();captured['review']=self.current.__dict__.copy()
        def rollback(**kwargs):
            self.jobcard.__dict__.clear();self.jobcard.__dict__.update(captured['jc'])
            self.current.__dict__.clear();self.current.__dict__.update(captured['review'])
        self.frappe.db.savepoint.side_effect=savepoint;self.frappe.db.rollback.side_effect=rollback
        self.frappe.local=Doc(request=None);self.frappe.ValidationError=ValueError;self.frappe.PermissionError=PermissionError
        self.frappe.get_traceback.return_value='Native material validation failed'
        self.jobcard.submit=Mock(side_effect=ValueError('Native material validation failed'))
        @contextmanager
        def execution(actor,order):yield
        self.ns.update(_enabled=lambda:None,_job_actor=lambda job:self.actor,_owner=lambda *a,**kw:(self.cycle,self.order,Doc(name='MASTER')),
            _execution=execution,secrets=Doc(token_hex=lambda n:'abc'),json=json,bridge=Doc(_deny=fail))
        functions(['execute_job'],self.ns)['execute_job'](self.worker)
        self.assertEqual(self.worker.state,'Failed');self.assertEqual(self.jobcard.for_quantity,100)
        self.assertEqual(self.current.status,'Approved');self.assertEqual(self.order.qty,100)
        self.assertIn('Native material validation failed',self.worker.message)


class TestShortCloseFinalSettlement(unittest.TestCase):
    def setUp(self):
        self.order=Doc(name='WO',production_item='FG',qty=100,produced_qty=75,skip_transfer=0,wip_warehouse='WIP',status='In Process')
        self.cycle=Doc(name='CYCLE');self.review=Doc(name='SC',status='Awaiting ERP Settlement',accepted_qty=75,unproduced_qty=25)
        self.jobs=[Doc(docstatus=1,status='Completed',process_loss_qty=0,wip_warehouse='WIP')]
        self.frappe=Mock();self.frappe.get_all.return_value=[];self.frappe.as_json=json.dumps
        feedback=ModuleType('cfg_kanban.integrations.erp_feedback');self.feedback=feedback
        feedback._submitted_finished_goods_qty=Mock(return_value=75)
        feedback.reconcile_physical_production_cycle=Mock(return_value={'completed':True})
        native=ModuleType('erpnext.manufacturing.doctype.work_order.work_order');self.native=native
        native.close_work_order=Mock(side_effect=lambda *a:setattr(self.order,'status','Closed'))
        self.patch=patch.dict('sys.modules',{'cfg_kanban.integrations.erp_feedback':feedback,'erpnext.manufacturing.doctype.work_order.work_order':native})
        self.patch.start();self.addCleanup(self.patch.stop)
        self.ns=functions(['_finalize','_assert_material_balance','_assert_output_settlement'],dict(frappe=self.frappe,EPS=1e-6,
            _facts=lambda *a,**kw:dict(planned_qty=100,reported_good_qty=75),_assess=rules.assess,_fail=fail,DOCTYPE=DT,
            CLOSING=ContextVar('finalize_test',default=None),flt=lambda x:float(x or 0)))
    def call(self):return self.ns['_finalize'](self.review,self.cycle,self.order,Doc(),self.jobs)
    def test_exact_manufacture_then_native_close_and_reconcile(self):
        self.frappe.db.sql.return_value=[];self.call()
        self.native.close_work_order.assert_called_once_with('WO','Closed')
        self.assertEqual(self.order.qty,100);self.assertEqual(self.cycle.unproduced_qty,25)
        self.assertIsNone(self.ns['CLOSING'].get())
    def test_missing_extra_or_reduced_authoritative_stock_cannot_close(self):
        for received in (0,74,76):
            self.feedback._submitted_finished_goods_qty.return_value=received
            with self.subTest(received=received),self.assertRaisesRegex(ValueError,'exact accepted'):self.call()
        self.native.close_work_order.assert_not_called()
    def test_outstanding_wip_and_original_tag_declarations_block_close(self):
        self.frappe.db.sql.return_value=[Doc(item_code='RAW',warehouse='WIP',balance=25)]
        with self.assertRaisesRegex(ValueError,'remaining authoritative WIP'):self.call()
        self.frappe.db.sql.return_value=[];self.frappe.get_all.return_value=['DECL']
        with self.assertRaisesRegex(ValueError,'exact output declarations'):self.call()
        self.native.close_work_order.assert_not_called()
    def test_existing_qc_and_card_reconciliation_gates_still_block(self):
        self.frappe.db.sql.return_value=[];self.feedback.reconcile_physical_production_cycle.return_value={'completed':False,'reason':'Before Cycle Close QC hold'}
        with self.assertRaisesRegex(ValueError,'QC hold'):self.call()
        self.assertIsNone(self.ns['CLOSING'].get())




class TestShortClosePhysicalCycleIntegration(unittest.TestCase):
    def setUp(self):
        self.cycle=Doc(name='CYCLE',kanban_card='CARD',kanban_master='MASTER',status='Released',work_order='WO',
            effective_cycle_qty=100,planned_qty=100,item_code='FG',stock_uom='Nos')
        self.order=Doc(name='WO',docstatus=1,status='Completed')
        self.card=Doc(card_type='Physical Batch Card',active_cycle='CYCLE',blocked=0,current_state='In Production')
        self.rows={};self.received=75;self.qc=True
        self.frp=Mock();self.frp.db.get_value.return_value=self.order
        self.frp.get_doc.side_effect=lambda dt,*a:{'CFG Kanban Cycle':self.cycle,'CFG Kanban Card':self.card,'CFG Kanban Master':Doc(control_type='Production')}[dt]
        self.frp.get_all.side_effect=lambda dt,**kw:self.rows.get(dt,[])
        self.ns=dict(frappe=self.frp,flt=lambda x:float(x or 0),now_datetime=lambda:'NOW',
            _submitted_finished_goods_qty=lambda *a:self.received,_complete_related_operation_cycles=lambda *a:{'blockers':[]},
            _release_completed_physical_card=lambda *a:{'completed':True},set_cycle_state=lambda c,status,**kw:setattr(c,'status',status),
            CLOSING=ContextVar('physical_closing',default=None),MUTATION=ContextVar('physical_mutation',default=None))
        functions(['closure_qty'],self.ns)
        mods={}
        for name,attrs in {
            'production_short_close':{'closure_qty':self.ns['closure_qty']},
            'operation_material_runs':{'unresolved_material_run_settlement':lambda *a:[]},
            'operation_hoppers':{'assert_no_open_hoppers':lambda *a:None},
            'process_tasks':{'evaluate_gate':lambda *a:{'open':self.qc,'blockers':[{'task_name':'Inspection','status':'Hold'}]}},
        }.items():
            mod=ModuleType('cfg_kanban.services.'+name);mod.__dict__.update(attrs);mods[mod.__name__]=mod
        self.patch=patch.dict('sys.modules',mods);self.patch.start();self.addCleanup(self.patch.stop)
        tree=ast.parse((ROOT/'integrations/erp_feedback.py').read_text());node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='reconcile_physical_production_cycle')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'erp_feedback','exec'),self.ns)
    def run_gate(self):return self.ns['reconcile_physical_production_cycle']('CYCLE')
    def authorize(self):
        self.ns['MUTATION'].set('WO');self.ns['CLOSING'].set(Doc(status='Awaiting ERP Settlement',kanban_cycle='CYCLE',work_order='WO',original_qty=100,accepted_qty=75))
        self.order.status='Closed'
    def test_ordinary_100_cycle_still_requires_100_and_completed_erp(self):
        self.assertEqual(self.run_gate()['required_qty'],100)
        self.received=100;self.assertTrue(self.run_gate()['completed'])
    def test_closed_75_needs_exact_private_short_close_authority(self):
        self.order.status='Closed';self.assertFalse(self.run_gate()['completed'])
        self.authorize();self.assertTrue(self.run_gate()['completed']);self.assertEqual(self.cycle.actual_good_qty,75)
        self.assertEqual(self.cycle.planned_qty,100)
    def test_private_exception_does_not_skip_drafts_jobs_or_qc(self):
        self.authorize();self.rows['Stock Entry']=['DRAFT'];self.assertFalse(self.run_gate()['completed']);self.rows.clear()
        self.rows['Job Card']=['INCOMPLETE'];self.assertFalse(self.run_gate()['completed']);self.rows.clear()
        self.qc=False;self.assertIn('blocked',self.run_gate()['reason'])
        self.assertNotEqual(self.cycle.status,'Completed')


if __name__=='__main__':unittest.main()
