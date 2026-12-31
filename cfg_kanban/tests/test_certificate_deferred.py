"""Offline finish/binding/worker tests. Native Bench acceptance remains required."""
import ast
import copy
import importlib.util
import json
import sys
import types
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import Mock, patch

from cfg_kanban.tests.test_certificate_inputs import Harness, Row, ROOT, RUN, INPUT, OUTPUT, HU
from cfg_kanban.services import permission_bridge_model as matrix


class DeferredTests(Harness):
    def setUp(self):
        super().setUp()
        self.frappe.ValidationError=ValueError
        self.frappe.local=types.SimpleNamespace(request=None)
        self.frappe.as_json=lambda value:json.dumps(value,sort_keys=True,default=str)
        self.frappe.get_roles=lambda user=None:['All','Desk User']
        self.frappe.get_cached_doc=self.frappe.get_doc
        self.frappe.get_traceback=lambda:'private test traceback'
        self.frappe.log_error=Mock()
        self.frappe.set_user=lambda user:setattr(self.frappe.session,'user',user)
        self.callbacks=[];self.queued=[];self.commits=0;self.savepoints={}
        self.frappe.db.after_commit=Row(add=lambda callback:self.callbacks.append(callback))
        self.frappe.db.commit=self.commit
        self.frappe.db.savepoint=self.savepoint
        self.frappe.db.rollback=self.rollback
        self.frappe.db.has_column=lambda *a:True
        self.frappe.enqueue=lambda method,**kw:self.queued.append((method,kw))
        self.modules['frappe.utils'].getdate=lambda:date(2026,12,16)
        self.modules['cfg_kanban.services.operator_auth'].terminal_user_allowed=lambda user:True
        self.native=True;self.executor_enabled=True;self.allowed_companies=['CO'];self.fields={}
        self.frappe.has_permission=lambda dt,right,doc=None,user=None:self.native if user=='terminal' else self.executor_enabled
        self.frappe.permissions=Row(get_user_permissions=lambda user:{'Company':self.allowed_companies},
            get_allowed_docs_for_doctype=lambda rows,doctype:rows)
        def meta(dt):
            fields=self.fields.get(dt,[])
            return Row(name=dt,has_field=lambda field:True,is_submittable=1,
                permissions=[Row(role='Stock Mirror',permlevel=0,read=1,write=1,create=1,submit=1)],fields=fields,
                get_field=lambda name:next((field for field in fields if field.fieldname==name),Row(fieldname=name,permlevel=0)))
        self.frappe.get_meta=meta
        self.Doc.get_all_children=lambda doc:[Row(row,doctype='Stock Entry Detail',parenttype='Stock Entry') for row in doc.get('items') or []]
        bridge=types.ModuleType('cfg_kanban.services.supervisor_bridge')
        bridge_scope={'frappe':self.frappe,'model':matrix,'_deny':lambda message:self.frappe.throw(message)}
        tree=ast.parse((ROOT/'services/supervisor_bridge.py').read_text())
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('_scope','_company_allowed','require')]
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'supervisor_bridge.py','exec'),bridge_scope)
        bridge.__dict__.update(bridge_scope)
        bridge.SIGNAL='CFG Kanban Signal';bridge.MASTER='CFG Kanban Master';bridge.CYCLE='CFG Kanban Cycle'
        bridge_scope.update(SIGNAL=bridge.SIGNAL,MASTER=bridge.MASTER,CYCLE=bridge.CYCLE)
        self.bridge=bridge
        unchecked=types.ModuleType('cfg_kanban.services.driver_bridge_permissions')
        unchecked._unchecked_native_default=lambda field,value:False
        patcher=patch.dict(sys.modules,{bridge.__name__:bridge,unchecked.__name__:unchecked})
        patcher.start();self.addCleanup(patcher.stop)
        import cfg_kanban.services as services
        package_patch=patch.multiple(services,supervisor_bridge=bridge,create=True)
        package_patch.start();self.addCleanup(package_patch.stop)
        spec=importlib.util.spec_from_file_location('cfg_test_deferred',ROOT/'services/certificate_deferred.py')
        self.deferred=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.deferred)
        patcher2=patch.dict(sys.modules,{'cfg_kanban.services.certificate_deferred':self.deferred})
        patcher2.start();self.addCleanup(patcher2.stop)
        self.profile.update(name='PROFILE',can_complete=1,can_override=1,
            erp_bridge_roles=[Row(erp_role='Stock Mirror',company='CO')])
        self.session.update(operator_profile='PROFILE',employee='EMP',development_proxy=0,active=1,expires_on='2000-01-01')
        self.add('CFG Kanban Operator Profile','PROFILE',**{k:v for k,v in self.profile.items() if k!='name'})
        self.add('CFG Kanban Operator Session','SESSION',**{k:v for k,v in self.session.items() if k!='name'})
        self.add('Employee','EMP',status='Active')
        for user in ['terminal','executor']:self.add('User',user,enabled=1,user_type='System User')
        self.add('Role','Stock Mirror',disabled=0)
        self.add('Item','ITEM');self.add('Warehouse','FG',company='CO')
        self.add('CFG Kanban Permission Bridge','BRIDGE',enabled=1,company='CO',allow_certificate_settlement=1,execution_user='executor')
        self.master.db_set(dict(active=1,company='CO',item_code='ITEM',control_type='Certificate Process',certificate_process_finish_once=1))
        self.run.db_set(dict(posting_mode='Create Draft for Review',settlement_attempts=0))
        self.data['CFG Kanban Card']['CARD'].update(active_cycle='CERT-CYCLE',kanban_master='CERT')
        self.data['CFG Kanban Cycle']['CERT-CYCLE'].kanban_card='CARD'

    def commit(self):
        self.commits+=1
        callbacks,self.callbacks=self.callbacks,[]
        for callback in callbacks:callback()

    def savepoint(self,name):
        self.savepoints[name]=(copy.deepcopy(self.data),copy.deepcopy(self.ledger),copy.deepcopy(self.events))

    def rollback(self,save_point=None):
        self.data,self.ledger,self.events=copy.deepcopy(self.savepoints[save_point])

    def physical(self,pending=True,auto=False,tag='OUT'):
        if auto:
            self.master.db_set('certificate_process_posting_mode','Submit on Operator Confirmation')
            self.run.db_set('posting_mode','Submit on Operator Confirmation')
        self.start([dict(scan_value='MESH' if pending else 'STOCK',qty=5)])
        self.report(5,tag,'PHYSICAL')
        return self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')

    def worker(self):self.deferred.execute('RUN')

    def test_physical_finish_releases_card_and_preserves_pending_stock(self):
        result=self.physical()
        self.assertEqual(result['run']['status'],'Awaiting Source ERP Stock')
        self.assertTrue(result['run']['physical_finished_on'])
        self.assertNotIn('settlement_authorization_json',result['run'])
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].current_state,'Available')
        self.assertIsNone(self.data['CFG Kanban Card']['CARD'].active_cycle)
        self.assertEqual(self.data['CFG Kanban Cycle']['CERT-CYCLE'].status,'Awaiting ERP Settlement')
        self.assertFalse(self.data.get('Stock Entry'));self.assertNotIn('OUT',self.data[HU])
        self.assertEqual(self.queued,[])

    def test_disabled_string_flag_preserves_the_existing_manual_flow(self):
        self.master.db_set('certificate_process_finish_once','0')
        result=self.physical()
        self.assertFalse(result['finish_once']);self.assertFalse(result['run'].get('physical_finished_on'))
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].active_cycle,'CERT-CYCLE')

    def test_close_retry_does_not_change_finished_evidence_or_new_card_cycle(self):
        self.physical();before=copy.deepcopy(self.data[RUN]['RUN'])
        self.data['CFG Kanban Card']['CARD'].update(active_cycle='NEW',current_state='In Production')
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'],before)
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].active_cycle,'NEW')

    def test_source_feedback_schedules_only_after_commit_and_prepares_office_draft(self):
        self.physical();self.post_source()
        self.assertFalse(self.queued);self.assertTrue(self.callbacks)
        self.commit();self.assertEqual(self.queued[0][1]['run_name'],'RUN')
        self.worker()
        run=self.data[RUN]['RUN'];self.assertEqual(run.status,'Awaiting ERP Submission')
        self.assertEqual(run.settlement_state,'Draft Prepared')
        self.assertEqual(self.data['Stock Entry'][run.repack_stock_entry].docstatus,0)
        self.assertNotIn('OUT',self.data[HU])
        self.assertEqual(self.data[HU]['MADE'].reserved_qty,5)
        self.process._issue_output_certificates.assert_not_called()

    def test_auto_policy_settles_once_after_logout_and_keeps_new_cycle_active(self):
        self.physical(auto=True);self.post_source()
        self.data['CFG Kanban Operator Session']['SESSION'].active=0
        self.data['CFG Kanban Card']['CARD'].update(active_cycle='NEW',current_state='In Production')
        for _ in range(2):self.worker()
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Completed')
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        self.assertEqual(self.data[HU]['MADE'].current_qty,95)
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].active_cycle,'NEW')
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].current_state,'In Production')
        self.assertEqual(self.frappe.session.user,'terminal')

    def test_preposted_inputs_queue_without_requiring_another_source_receipt(self):
        result=self.physical(pending=False)
        self.assertEqual(result['run']['status'],'Awaiting ERP Settlement')
        self.commit();self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Draft Prepared')

    def test_manual_office_submission_releases_only_after_native_submit_feedback(self):
        self.physical();self.post_source();self.worker()
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry)
        self.assertNotIn('OUT',self.data[HU]);entry.submit()
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)

    def test_duplicate_queue_jobs_never_create_another_review_draft(self):
        self.physical();self.post_source();self.worker();before=copy.deepcopy(self.data)
        self.worker();self.assertEqual(self.data,before)

    def test_waiting_worker_cannot_replace_source_with_other_erp_stock(self):
        self.physical(auto=True);self.worker()
        self.assertEqual(self.data[RUN]['RUN'].status,'Awaiting Source ERP Stock')
        self.assertEqual(self.data[HU]['STOCK'].current_qty,100)
        self.assertFalse(self.data.get('Stock Entry'))

    def test_changed_physical_evidence_and_revoked_operator_authority_are_visible_failures(self):
        self.physical();self.post_source();self.data[RUN]['RUN'].good_qty=6
        self.worker()
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertTrue(self.data['CFG Kanban Exception'])
        self.assertNotIn('OUT',self.data[HU])

    def test_disabled_operator_cannot_settle_even_after_source_posts(self):
        self.physical();self.post_source();self.data['CFG Kanban Operator Profile']['PROFILE'].active=0
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')

    def test_changed_posting_policy_does_not_silently_upgrade_review_to_auto_submit(self):
        self.physical();self.post_source();self.master.db_set('certificate_process_posting_mode','Submit on Operator Confirmation')
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertNotIn('OUT',self.data[HU])

    def test_native_permission_revocation_does_not_use_another_user_implicitly(self):
        self.physical();self.post_source();self.native=False
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')

    def test_native_record_filter_failure_can_use_an_explicit_current_mirror(self):
        original=self.frappe.has_permission
        self.frappe.has_permission=lambda dt,right,doc=None,user=None:(False if dt==RUN and user=='terminal'
            else original(dt,right,doc=doc,user=user))
        self.physical(auto=True);self.post_source();self.worker()
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        authorization=json.loads(self.data[RUN]['RUN'].settlement_authorization_json)
        self.assertFalse(authorization['native']);self.assertEqual(authorization['executor'],'executor')

    def test_mirrored_operator_uses_private_executor_and_current_matrix(self):
        self.native=False;self.physical(auto=True);self.post_source();self.worker()
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.frappe.session.user,'terminal')

    def test_revoked_mirror_or_executor_blocks_settlement_without_stock_release(self):
        self.native=False;self.physical();self.post_source()
        self.data['Role']['Stock Mirror'].disabled=1
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertNotIn('OUT',self.data[HU])

    def test_disabled_company_bridge_is_not_a_native_permission_bypass(self):
        self.native=False;self.data['CFG Kanban Permission Bridge']['BRIDGE'].enabled=0
        with self.assertRaisesRegex(ValueError,'Enable Certificate ERP Settlement'):self.physical()

    def test_http_cannot_call_private_worker(self):
        self.frappe.local.request=object()
        with self.assertRaisesRegex(ValueError,'private worker'):self.worker()

    def test_cancelled_finished_run_does_not_reset_reused_card(self):
        self.physical();self.data['CFG Kanban Card']['CARD'].update(active_cycle='NEW',current_state='In Production')
        self.process.cancel_certificate_process('RUN','Physical labels reconciled',operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].status,'Cancelled')
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].active_cycle,'NEW')
        self.worker();self.assertFalse(self.data.get('Stock Entry'))

    def test_queue_failure_after_commit_does_not_undo_finished_work(self):
        self.physical(pending=False)
        self.frappe.enqueue=Mock(side_effect=RuntimeError('Queue offline'))
        self.commit()
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Queued')
        self.assertIsNone(self.data['CFG Kanban Card']['CARD'].active_cycle)

    def test_authorization_snapshot_never_stores_browser_tokens(self):
        self.physical()
        snapshot=self.data[RUN]['RUN'].settlement_authorization_json
        self.assertNotIn('TOKEN',snapshot);self.assertNotIn('session_token',snapshot)

    def test_duplicate_private_workers_serialize_on_the_exact_run(self):
        self.physical(auto=True);self.post_source();self.commit()
        def work():
            self.local.transaction=True;self.local.held=[]
            try:self.worker()
            finally:
                for lock in reversed(self.local.held):lock.release()
                self.local.transaction=False
        with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(lambda _:work(),range(2)))
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        self.assertEqual(self.data[HU]['MADE'].current_qty,95)
        self.assertEqual(len([e for e in self.data['Stock Entry'].values() if e.purpose=='Repack']),1)

    def test_a_failed_run_requires_explicit_retry_even_when_permissions_return(self):
        self.physical();self.post_source();self.data['CFG Kanban Operator Profile']['PROFILE'].active=0
        self.worker();before=copy.deepcopy(self.data[RUN]['RUN'])
        self.data['CFG Kanban Operator Profile']['PROFILE'].active=1
        self.worker();self.assertEqual(self.data[RUN]['RUN'],before)
        self.assertEqual(before.settlement_attempts,1)

    def test_supervisor_retry_is_audited_and_idempotent_without_changing_the_finisher(self):
        self.physical(auto=True);self.post_source();self.data['CFG Kanban Operator Profile']['PROFILE'].active=0
        self.worker()
        self.profile=Row(name='SUPERVISOR',employee='SUP',kanban_role='Supervisor',active=1,can_complete=1,can_override=1)
        self.session=Row(name='SUP-SESSION',operator_profile='SUPERVISOR',employee='SUP',terminal_user='terminal',development_proxy=0)
        self.add('Employee','SUP',status='Active')
        self.add('CFG Kanban Operator Profile','SUPERVISOR',**{k:v for k,v in self.profile.items() if k!='name'})
        self.add('CFG Kanban Operator Session','SUP-SESSION',**{k:v for k,v in self.session.items() if k!='name'})
        retry=lambda:self.deferred.retry_settlement('RUN','Authority reviewed; exact sources verified','durable-retry-token-123','TOKEN')
        self.assertTrue(retry()['queued']);self.assertTrue(retry()['duplicate'])
        self.worker();self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[RUN]['RUN'].physical_finished_by,'EMP')
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        self.assertTrue(all(e.status=='Resolved' for e in self.data['CFG Kanban Exception'].values()))

    def test_operator_cannot_use_supervisor_retry_and_reason_is_required(self):
        self.physical();self.profile.kanban_role='Operator'
        with self.assertRaisesRegex(ValueError,'Supervisor'):self.deferred.retry_settlement('RUN','A real reason here','durable-retry-token-123','TOKEN')
        self.profile.kanban_role='Supervisor'
        with self.assertRaisesRegex(ValueError,'detailed retry'):self.deferred.retry_settlement('RUN','x','durable-retry-token-123','TOKEN')

    def test_history_has_no_authorization_snapshot_and_uses_employee_visibility(self):
        self.physical();self.profile.kanban_role='Operator'
        rows=self.deferred.get_settlements('CARD','TOKEN')
        self.assertEqual([r.name for r in rows],['RUN'])
        self.assertNotIn('settlement_authorization_json',rows[0]);self.assertFalse(rows[0].can_retry)
        self.profile.employee='OTHER'
        self.assertEqual(self.deferred.get_settlements('CARD','TOKEN'),[])

    def test_company_and_operation_scope_changes_block_continuation(self):
        self.physical();self.post_source();self.allowed_companies=['OTHER']
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertNotIn('OUT',self.data[HU])
        with self.assertRaisesRegex(ValueError,'Company'):self.deferred.get_settlements('CARD','TOKEN')

    def test_mirror_field_permissions_are_checked_before_native_insert(self):
        self.native=False;self.physical();self.post_source()
        self.fields['Stock Entry']=[Row(fieldname='custom_restricted',fieldtype='Data',permlevel=1)]
        original=self.frappe.get_doc
        def get_doc(doctype,*args,**kwargs):
            result=original(doctype,*args,**kwargs)
            if isinstance(doctype,dict) and doctype.get('doctype')=='Stock Entry':result.custom_restricted='protected'
            return result
        self.frappe.get_doc=get_doc
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertNotIn('OUT',self.data[HU])

    def test_native_draft_tampering_cannot_release_certified_output(self):
        self.physical();self.post_source();self.worker()
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry)
        entry.items[0].qty=6
        with self.assertRaises(ValueError):entry.submit()
        self.assertNotIn('OUT',self.data[HU])

    def test_captured_report_data_cannot_change_after_draft_preparation(self):
        self.physical();self.post_source();self.worker()
        progress=next(iter(self.data['CFG Certificate Process Progress'].values()))
        progress.certificate_data_json='{"values":{"printed_expiry":"2099-01-01"}}'
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry)
        with self.assertRaisesRegex(ValueError,'Finished Certificate evidence changed'):entry.submit()
        self.assertNotIn('OUT',self.data[HU])

    def test_cancelled_exact_manufacture_never_uses_unrelated_stock(self):
        self.physical(auto=True);self.post_source();self.data['Stock Entry']['MAN'].docstatus=2
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertEqual(self.data[HU]['STOCK'].current_qty,100)

    def test_real_master_and_run_metadata_expose_only_opt_in_finish_controls(self):
        master=json.loads((ROOT/'cfg_kanban/doctype/cfg_kanban_master/cfg_kanban_master.json').read_text())
        flag=next(f for f in master['fields'] if f['fieldname']=='certificate_process_finish_once')
        self.assertEqual(flag['default'],'0')
        run=json.loads((ROOT/'cfg_kanban/doctype/cfg_process_certificate_run/cfg_process_certificate_run.json').read_text())
        auth=next(f for f in run['fields'] if f['fieldname']=='settlement_authorization_json')
        self.assertEqual(auth['permlevel'],1);self.assertTrue(auth['read_only'])

    def test_queue_sweep_schedules_only_fully_bound_finished_runs(self):
        self.physical();original=self.frappe.db.sql
        def sql(query,*args,**kwargs):
            if 'select r.name from' in query:
                return [Row(name='RUN')] if self.data[INPUT][next(iter(self.data[INPUT]))].status=='Reserved' else []
            return original(query,*args,**kwargs)
        self.frappe.db.sql=sql
        self.deferred.sweep();self.assertFalse(self.callbacks)
        self.post_source();self.callbacks=[]
        self.deferred.sweep();self.commit();self.assertEqual(self.queued[0][1]['run_name'],'RUN')
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Draft Prepared')

    def test_new_receipt_is_not_rolled_back_by_failed_background_settlement(self):
        self.physical();self.post_source();self.commit()
        self.data['CFG Kanban Operator Profile']['PROFILE'].active=0
        self.worker()
        self.assertEqual(self.data['Stock Entry']['MAN'].docstatus,1)
        self.assertEqual(self.data['CFG Kanban Output Declaration']['DECL'].status,'Posted')
        self.assertEqual(self.data[HU]['MADE'].current_qty,100)
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')

    def test_disabled_executor_cannot_be_used_by_a_mirrored_finished_run(self):
        self.native=False;self.physical();self.post_source()
        self.data['User']['executor'].enabled=0
        self.worker();self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')

    def test_retry_reason_and_finish_signature_cannot_be_replaced(self):
        self.physical();self.data[RUN]['RUN'].good_qty=6
        with self.assertRaisesRegex(ValueError,'physical evidence changed'):
            self.deferred.retry_settlement('RUN','This is a detailed reason','durable-retry-token-123','TOKEN')

    def test_unbound_native_repack_blocks_another_automatic_creation(self):
        self.physical();self.post_source()
        self.add('Stock Entry','ORPHAN',purpose='Repack',cfg_kanban_cycle='CERT-CYCLE',docstatus=0,items=[])
        self.worker()
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertIsNone(self.data[RUN]['RUN'].repack_stock_entry)

    def test_stock_remains_blocked_if_native_repack_submission_fails(self):
        self.physical(auto=True);self.post_source()
        original=self.Doc.submit
        self.Doc.submit=lambda doc:(_ for _ in ()).throw(ValueError('ERP native validation refused'))
        try:self.worker()
        finally:self.Doc.submit=original
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Failed')
        self.assertNotIn('OUT',self.data[HU])
        self.assertEqual(self.data[HU]['MADE'].current_qty,100)
        self.assertEqual(self.data[HU]['MADE'].reserved_qty,5)

    def test_25_posted_5_certified_then_5_from_pending_75_top_up_the_same_tag_once(self):
        self.data['Work Order']['WO'].qty=100
        self.data[HU]['STOCK'].update(current_qty=20,available_qty=20)
        self.stock('BIN',5,tag_kind='Main Stock Tag')
        self.data['Work Order']['WO'].update(company='CO', production_item='ITEM')
        self.add('Stock Entry','EARLIER-MAN',purpose='Manufacture',docstatus=1,work_order='WO',items=[])
        self.data[HU]['BIN'].update(process_certificate_set='RESULT',
            origin_reference_doctype='Stock Entry',origin_reference_name='EARLIER-MAN')
        self.add('CFG Process Certificate Set','RESULT',members=[])
        self.add(RUN,'EARLIER',status='Completed',good_qty=5,repack_stock_entry='EARLIER-REPACK')
        self.add('Stock Entry','EARLIER-REPACK',purpose='Repack',docstatus=1,items=[])
        self.add(OUTPUT,'EARLIER-OUTPUT',status='ERP Posted',certificate_process_run='EARLIER',
            handling_unit='BIN',tag_code='BIN',result_certificate_set='RESULT',good_qty=5)
        earlier=copy.deepcopy(self.data[RUN]['EARLIER'])
        self.process.resolve_logistics_scan=lambda scan:dict(identity_type='Handling Unit',name='BIN',visible_code='BIN')
        identity=types.SimpleNamespace(identity_snapshot=lambda unit:{k:unit.get(k) for k in
            ('name','item_code','stock_uom','inventory_company','current_warehouse','process_certificate_set')},
            _expiry=lambda snap:None,certificate_requirement_covered=lambda *a:True)
        patcher=patch.dict(sys.modules,{'cfg_kanban.services.logistics_stock_identity':identity})
        patcher.start();self.addCleanup(patcher.stop)
        self.data['CFG Kanban Output Declaration']['DECL'].update(qty=75,status='Bound to Draft',stock_entry='MAN-75')
        receipt=self.add('Stock Entry','MAN-75',docstatus=0,purpose='Manufacture',work_order='WO',fg_completed_qty=75,items=[])
        self.physical(auto=True,tag='BIN')
        self.assertEqual(self.data[HU]['BIN'].current_qty,5)
        self.assertEqual(receipt.fg_completed_qty,75)
        self.data['CFG Kanban Card']['CARD'].update(active_cycle='NEXT',current_state='In Production')
        receipt.db_set('docstatus',1)
        self.stock('MADE',75,origin_reference_name='MAN-75',origin_reference_row='FG-75')
        self.trace=Row(lines=[Row(name='TL-75',status='Confirmed',handling_unit='MADE',qty=75,stock_entry_detail='FG-75')])
        self.frappe.db.set_value('CFG Kanban Output Declaration','DECL',dict(status='Posted',stock_entry='MAN-75',
            material_trace_line='TL-75',handling_unit='MADE'))
        self.subject.bind_declared_inputs(receipt)
        self.commit()
        for _ in range(2):self.worker()
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[HU]['BIN'].current_qty,10)
        self.assertEqual(self.data[HU]['MADE'].current_qty,70)
        self.assertEqual(self.data[HU]['STOCK'].current_qty,20)
        self.assertEqual(self.data[RUN]['EARLIER'],earlier)
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].active_cycle,'NEXT')

    def test_two_finished_cycles_on_one_card_resume_from_one_exact_receipt(self):
        self.physical(auto=True)
        first=copy.deepcopy(self.data[RUN]['RUN'])
        second=self.add(RUN,'SECOND',**{k:v for k,v in first.items() if k not in ('doctype','name')})
        second.db_set(dict(status='Ready',kanban_cycle='SECOND-CYCLE',selected_qty=0,good_qty=0,reject_qty=0,
            deferred_settlement=0,physical_finished_on=None,physical_finished_by=None,
            settlement_authorization_json=None,settlement_state=None,inputs_closed=0,
            output_handling_unit=None,pending_output_tag_code=None,repack_stock_entry=None,start_fingerprint=None))
        self.add('CFG Kanban Cycle','SECOND-CYCLE',status='Released',kanban_master='CERT',kanban_card='CARD')
        self.data['CFG Kanban Card']['CARD'].update(active_cycle='SECOND-CYCLE',current_state='Production Released')
        self.start([dict(scan_value='MESH',qty=5)],run=second)
        self.process.report_certificate_process_progress('SECOND-CYCLE',5,output_tag_scan='OUT-SECOND',
            event_token='SECOND-REPORT',operator_session_token='TOKEN')
        self.process.close_consolidated_certificate_process('SECOND-CYCLE',operator_session_token='TOKEN')
        self.assertIsNone(self.data['CFG Kanban Card']['CARD'].active_cycle)

        self.post_source();self.commit()
        self.assertEqual({args['run_name'] for _,args in self.queued},{'RUN','SECOND'})
        self.worker();self.deferred.execute('SECOND')
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[RUN]['SECOND'].status,'Completed')
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        self.assertEqual(self.data[HU]['OUT-SECOND'].current_qty,5)
        self.assertEqual(self.data[HU]['MADE'].current_qty,90)
        self.assertIsNone(self.data['CFG Kanban Card']['CARD'].active_cycle)

    def test_finish_setting_rejects_unsupported_master_modes(self):
        tree=ast.parse((ROOT/'cfg_kanban/doctype/cfg_kanban_master/cfg_kanban_master.py').read_text())
        controller=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='CFGKanbanMaster')
        method=next(n for n in controller.body if isinstance(n,ast.FunctionDef) and n.name=='_prepare_certificate_process_configuration')
        scope=dict(frappe=self.frappe,cint=lambda value:int(value or 0),_validate_warehouse_company=Mock())
        exec(compile(ast.Module(body=[method],type_ignores=[]),'master.py','exec'),scope)
        candidate=Row(control_type='Certificate Process',bom=None,certificate_process_operation='Certify',
            source_warehouse='FG',item_code='ITEM',company='CO',certificate_process_finish_once=1,
            certificate_process_input_mode='Stock Tags Only',certificate_process_progress_mode='Consolidated Partial Progress')
        original=self.frappe.db.get_value
        self.frappe.db.get_value=lambda dt,name,field,*a,**kw:1 if dt=='Item' and field=='is_stock_item' else original(dt,name,field,*a,**kw)
        with self.assertRaisesRegex(ValueError,'Finish Once requires'):scope[method.name](candidate)

    def test_migration_helper_adds_indexes_without_finishing_or_posting_runs(self):
        tree=ast.parse((ROOT/'install.py').read_text())
        method=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_ensure_certificate_settlement_indexes')
        db=Row(exists=Mock(return_value=True),has_column=Mock(return_value=True),add_index=Mock())
        scope={'frappe':Row(db=db)}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'install.py','exec'),scope)
        scope[method.name]();self.assertEqual(db.add_index.call_count,6)
        self.assertTrue(all(call.args[0] in (RUN,INPUT,OUTPUT,'CFG Certificate Output Pool') for call in db.add_index.call_args_list))

    def test_a_single_finished_run_with_two_output_groups_releases_both_after_submit(self):
        self.master.db_set('certificate_process_posting_mode','Submit on Operator Confirmation')
        self.run.db_set('posting_mode','Submit on Operator Confirmation')
        self.start([dict(scan_value='MESH',qty=10)])
        self.report(5,'OUT-1','FIRST');self.report(5,'OUT-2','SECOND')
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.post_source();self.worker()
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[HU]['OUT-1'].current_qty,5)
        self.assertEqual(self.data[HU]['OUT-2'].current_qty,5)
        self.assertEqual(self.data[HU]['MADE'].current_qty,90)

    def test_mixed_pending_and_preposted_inputs_still_settle_in_one_finished_run(self):
        self.master.db_set('certificate_process_posting_mode','Submit on Operator Confirmation')
        self.run.db_set('posting_mode','Submit on Operator Confirmation')
        self.start([dict(scan_value='STOCK',qty=3),dict(scan_value='MESH',qty=2)])
        self.report(5,'OUT','MIXED')
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.worker();self.assertEqual(self.data[RUN]['RUN'].status,'Awaiting Source ERP Stock')
        self.post_source();self.worker()
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[HU]['STOCK'].current_qty,97)
        self.assertEqual(self.data[HU]['MADE'].current_qty,98)
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
