"""Released ERP source and exact-draw recovery checks; no live stock transactions."""
import ast
import json
import math
import sys
import types
import unittest
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock,patch

from cfg_kanban.tests.test_material_actuals_yield import Row,functions,frappe_double
from cfg_kanban.tests import test_material_run_receipts as receipt_tests

ROOT=Path(__file__).resolve().parents[1]


def all_functions(path, namespace):
    names=[n.name for n in ast.parse((ROOT/path).read_text()).body if isinstance(n,ast.FunctionDef)]
    return functions(path,names,namespace)


class ERPDocument(Row):
    """Metadata-aware child-table fixture; SQL rows deliberately lack a doctype."""
    CHILD_TYPES={'Work Order':{'required_items':'Work Order Item'},'Job Card':{'items':'Job Card Item'}}

    def __init__(self,**values):
        super().__init__(values)
        for field in self.CHILD_TYPES.get(self.doctype,{}):
            self.set(field,self.get(field) or [])

    def set(self,field,values):
        child_type=self.CHILD_TYPES.get(self.doctype,{}).get(field)
        if child_type:
            self[field]=[Row(row,doctype=child_type,parent=self.name,parenttype=self.doctype,parentfield=field)
                for row in values or []]
        else:
            self[field]=values

    def get_all_children(self):
        return [row for field in self.CHILD_TYPES.get(self.doctype,{}) for row in self.get(field) or []]


class SourceFixture(unittest.TestCase):
    def setUp(self):
        self.f=frappe_double();self.f.db.set_value=Mock();self.f.ValidationError=ValueError;self.f.as_json=lambda value:json.dumps(value,default=str)
        self.f._dict=Row;self.f.whitelist=lambda *args,**kwargs:lambda fn:fn
        self.order=ERPDocument(doctype='Work Order',name='WO',company='CFG',skip_transfer=1,docstatus=1,qty=100,
            transfer_material_against='Work Order',source_warehouse='F02',bom_no='BOM',cfg_kanban_cycle='OWNER',cfg_kanban_controlled=1,
            required_items=[Row(name='COMPONENT',item_code='BAG',operation='Pack',source_warehouse='Raw',stock_uom='Nos',required_qty=100)])
        self.rule=Row(rule_row='RULE',item_code='BAG',operation='Pack',stock_uom='Nos',source_warehouse='Raw',scan_warehouse='Raw',qty_per_output=1)
        self.master=Row(doctype='CFG Kanban Master',name='MASTER',company='CFG',control_type='Production',production_material_mode='Skip WIP Transfer',
            material_flow_rules=[Row(name='RULE',item_code='BAG',operation='Pack',source_warehouse='Raw',material_run_scan_warehouse='Raw',material_run_tracking_mode='Source Tag Quantity')])
        self.job=ERPDocument(doctype='Job Card',name='JC',work_order='WO',operation='Pack',docstatus=1,status='Completed',items=[])
        self.exec=Row(doctype='CFG Kanban Process Execution',name='EXEC',kanban_master='MASTER',kanban_cycle='OWNER',job_card='JC',operation='Pack',material_run_rules_json=json.dumps([self.rule]))
        self.owner=Row(doctype='CFG Kanban Cycle',name='OWNER',work_order='WO',kanban_master='MASTER')
        self.bom=receipt_tests.Document(name='BOM',items=[Row(item_code='BAG',operation='Pack')])
        self.unit=Row(doctype='CFG Kanban Handling Unit',name='TAG',handling_unit_id='103-18',item_code='BAG',stock_uom='Nos',inventory_company='CFG',
            current_warehouse='Raw',batch_no=None,identity_state='Active',quality_state='Released',current_qty=100,available_qty=100,reserved_qty=0,process_certificate_set='CERT',
            origin_reference_doctype='CFG Process Certificate Run',origin_reference_name='CERT-RUN')
        self.draws=[Row(name='D'+str(i),work_order='WO',job_card='JC',kanban_cycle='OWNER' if i==3 else 'RUNTIME',kanban_master='MASTER',process_execution='EXEC' if i==3 else 'EXEC-RUNTIME',
            operation='Pack',material_flow_rule_row='RULE',item_code='BAG',batch_no=None,stock_uom='Nos',source_handling_unit='TAG',source_visible_code='103-18',
            source_warehouse='F02',physical_container=None,used_qty=qty,drawn_qty=qty,remaining_qty=0,status='Used',material_trace=None,material_trace_line=None,
            drawn_on='2026-12-24 14:'+str(50+i)+':00',material_rotation_evidence=json.dumps({'certificate_source':{'handling_unit':'TAG','certificate_set':'CERT'}}))
            for i,qty in enumerate((25,50,25),1)]
        self.documents={('Work Order','WO'):self.order,('Job Card','JC'):self.job,('CFG Kanban Master','MASTER'):self.master,
            ('CFG Kanban Process Execution','EXEC'):self.exec,('CFG Kanban Process Execution','EXEC-RUNTIME'):Row(self.exec,name='EXEC-RUNTIME',kanban_cycle='RUNTIME'),('CFG Kanban Cycle','OWNER'):self.owner,('CFG Kanban Cycle','RUNTIME'):self.owner,
            ('BOM','BOM'):self.bom,('CFG Kanban Handling Unit','TAG'):self.unit,
            ('CFG Process Certificate Run','CERT-RUN'):Row(repack_stock_entry='REPACK'),
            ('Stock Entry','REPACK'):Row(docstatus=1,company='CFG'),('Warehouse','F02'):Row(doctype='Warehouse',name='F02',company='CFG'),('Item','BAG'):Row(doctype='Item',name='BAG',stock_uom='Nos')}
        self.documents.update({('CFG Kanban Operation Material Draw',d.name):d for d in self.draws})
        self.sle=[Row(name='SLE',actual_qty=100,batch_no=None,serial_and_batch_bundle=None,voucher_detail_no='RECEIPT-ROW',posting_date='2026-12-24',posting_time='12:29:07')]
        self.ledger=[];self.inbound=[Row(name='INBOUND',event_type='Split',posting_datetime='2026-12-24 12:29:07',destination_warehouse='F02',reference_doctype='CFG Process Certificate Run',reference_name='CERT-RUN',destination_qty_delta=100)]
        self.dimension=None;self.eligible=100
        self.approvals={};self.erp_balance=100;self.native_exists=False;self.counter=0
        def sql(query,args=None,**kwargs):
            if 'tabCFG Kanban Operation Material Draw' in query:return self.draws
            if 'tabCFG Kanban Event' in query:return [Row(payload_json=json.dumps(self.saved_event,default=str))] if hasattr(self,'saved_event') else []
            rows=self.job.get('items') if 'tabJob Card Item' in query else self.order.required_items
            return [Row({key:value for key,value in row.items() if key!='doctype'}) for row in rows]
        self.f.db.sql.side_effect=sql
        self.f.get_doc.side_effect=self.get_doc;self.f.get_all.side_effect=self.get_all;self.f.db.get_value.side_effect=self.get_value
        self.f.db.table_exists=Mock(return_value=True);self.f.db.exists.side_effect=self.exists
        self.src=all_functions('services/material_run_sources.py',{'frappe':self.f,'flt':lambda v:float(v or 0)})
        self.src_module=types.ModuleType('cfg_kanban.services.material_run_sources');self.src_module.__dict__.update(self.src)
        bridge=Row(_operator=Mock(return_value=(Row(employee='SUP',can_override=1),Row(name='SESSION',terminal_user='terminal'))),
            _scope=Mock(),_source=lambda x:({'operation':'Pack'},None),_company_allowed=lambda *args:True,
            _deny=lambda message:self.f.throw(message))
        self.f.has_permission=Mock(return_value=True)
        self.records=[]
        self.rec=all_functions('services/material_source_recovery.py',{'frappe':self.f,'json':json,'math':math,
            'cint':lambda x:int(x or 0),'flt':lambda x:float(x or 0),'get_datetime':lambda x:datetime.fromisoformat(str(x)),
            'now_datetime':lambda:'2026-12-25 11:00:00','component_scope':self.src['component_scope'],
            'fingerprint':lambda x:json.dumps(x,sort_keys=True,default=str),'canonical_key':lambda *args:str(args),
            'DOCTYPE':'CFG Kanban Material Source Recovery','DRAW':'CFG Kanban Operation Material Draw','EPS':1e-6,
            'CREATE':ContextVar('test_material_source_create',default=False),'bridge':bridge,
            'IDENTITY':('name','work_order','job_card','process_execution','kanban_cycle','kanban_master','operation','material_flow_rule_row','item_code','batch_no','stock_uom','source_warehouse','source_handling_unit','source_visible_code','physical_container','used_qty','drawn_on'),
            'record':self.record})
        self.rec_module=types.ModuleType('cfg_kanban.services.material_source_recovery');self.rec_module.__dict__.update(self.rec)
        utils=types.ModuleType('erpnext.stock.utils');utils.get_stock_balance=lambda *a,**kw:self.erp_balance
        hoppers=types.ModuleType('cfg_kanban.services.operation_hoppers');hoppers.lock_execution=lambda *a,**kw:self.exec
        dimension=types.ModuleType('cfg_kanban.services.stock_tag_reconciliation');dimension._dimension=lambda:self.dimension;dimension._erp_quantities=lambda scope,dim:{'CERT':self.eligible}
        reader=types.ModuleType('cfg_kanban.services.dispatch_stock_bridge');reader._quantity_reader=lambda *a,**kw:lambda unit,warehouse:self.erp_balance
        self.visibility=Mock()
        control=types.ModuleType('cfg_kanban.services.material_quantity_control');control._assert_material_visible=self.visibility
        hidden=types.ModuleType('cfg_kanban.services.hidden_items');hidden.get_hidden_item_policy=lambda:{'items':set(),'can_view':True}
        self.patch=patch.dict(sys.modules,{self.src_module.__name__:self.src_module,self.rec_module.__name__:self.rec_module,utils.__name__:utils,hoppers.__name__:hoppers,dimension.__name__:dimension,reader.__name__:reader,control.__name__:control,hidden.__name__:hidden})
        self.patch.start();self.addCleanup(self.patch.stop)

    def record(self,event,**values):
        self.records.append((event,values))
        if values.get('idempotency_key'):self.saved_event=values['payload']
        return Row(name='EVENT')
    def get_doc(self,doctype,name=None,**kwargs):
        if isinstance(doctype,dict):
            row=Row(doctype);row.name='REC-'+row.material_draw
            def insert(**options):
                assert self.rec['CREATE'].get()
                if row.material_draw in self.approvals:raise ValueError('unique draw')
                self.approvals[row.material_draw]=row;self.documents[(row.doctype,row.name)]=row;return row
            row.insert=insert;return row
        return self.documents[(doctype,name)]
    def get_value(self,doctype,name,fields,**kwargs):
        if doctype=='Work Order':return self.order.get(fields)
        if doctype=='CFG Kanban Master':return self.master.get(fields)
        if doctype=='CFG Kanban Cycle':return 'WO'
        if doctype=='CFG Kanban Material Source Recovery':return self.approvals.get(name['material_draw'],{}).get('name')
        if doctype=='CFG Kanban Event':return json.dumps(self.saved_event,default=str) if hasattr(self,'saved_event') else None
        if doctype=='CFG Kanban Handling Unit':return self.unit.get(fields)
        return None
    def exists(self,doctype,filters):
        if doctype=='Stock Entry':return self.native_exists
        if doctype=='Stock Ledger Entry':return True
        if doctype=='CFG Kanban Material Source Recovery':return filters['material_draw'] in self.approvals
        return False
    def get_all(self,doctype,filters=None,fields=None,**kwargs):
        if doctype=='Stock Ledger Entry':return [r for r in self.sle if not self.dimension or r.get(self.dimension)==filters.get(self.dimension)]
        if doctype=='CFG Kanban Handling Unit Quantity Ledger':return self.inbound if isinstance(filters,dict) else self.ledger
        if doctype=='CFG Kanban Operation Material Draw':return self.draws
        raise AssertionError(doctype)
    def recovered(self):
        self.unit.current_warehouse='F02';self.rule.scan_warehouse='F02';self.exec.material_run_rules_json=json.dumps([self.rule]);self.documents[('CFG Kanban Process Execution','EXEC-RUNTIME')].material_run_rules_json=json.dumps([self.rule])
    def facts(self):return self.rec['_facts'](self.order,self.draws)
    def approve(self):
        reviewed=self.rec['review']('OWNER',[d.name for d in self.draws],'TOKEN')
        return self.rec['approve']('OWNER',[d.name for d in self.draws],reviewed['review_hash'],'Verified original certified receipt and physical use','stable-request-token-123','TOKEN')

    def check_child_metadata(self,doctype,permission,doc=None,**kwargs):
        # Frappe's user-permission check resolves metadata for every child row.
        if doc is self.order or doc is self.job:
            for row in doc.get_all_children():
                if not row.get('doctype'):
                    raise ValueError('DocType None not found')
                self.assertEqual(row.doctype,ERPDocument.CHILD_TYPES[doc.doctype][row.parentfield])
                self.assertEqual((row.parent,row.parenttype),(doc.name,doc.doctype))
        return True


class TestReleasedSource(SourceFixture):
    def test_component_override_is_preserved_when_general_master_source_is_f02(self):
        hidden=types.ModuleType('cfg_kanban.services.hidden_items');hidden.get_hidden_item_policy=lambda:{'items':set(),'can_view':True}
        ns=functions('services/production_material_flow.py',['apply_master_material_flow'],{'frappe':self.f,'get_hidden_item_policy':hidden.get_hidden_item_policy})
        self.order.required_items[0].source_warehouse='F02'
        with patch.dict(sys.modules,{hidden.__name__:hidden}):ns['apply_master_material_flow'](self.order,self.master)
        self.assertEqual(self.order.source_warehouse,'F02');self.assertEqual(self.order.required_items[0].source_warehouse,'Raw')
    def test_raw_tag_is_allowed_from_exact_released_component_with_empty_job_items(self):
        scope=self.src['validate_scan_source'](self.exec,self.rule,self.unit)
        self.assertEqual((scope['source_warehouse'],scope['scope']),('Raw','Work Order'))
        self.f.db.set_value.assert_not_called()
    def test_wrong_tag_and_conflicting_scan_setting_show_both_warehouses_and_item(self):
        for invalid in ('tag','setting'):
            with self.subTest(invalid=invalid):
                self.unit.current_warehouse='F02' if invalid=='tag' else 'Raw';self.rule.scan_warehouse='F02' if invalid=='setting' else 'Raw'
                with self.assertRaisesRegex(ValueError,'BAG.*Pack.*Raw.*F02'):self.src['validate_scan_source'](self.exec,self.rule,self.unit)
        self.assertFalse(self.records)
    def test_locked_confirmation_reloads_changed_erp_component_source(self):
        self.src['validate_scan_source'](self.exec,self.rule,self.unit)
        self.order.required_items[0].source_warehouse='Other'
        with self.assertRaisesRegex(ValueError,'Other.*Raw'):self.src['validate_scan_source'](self.exec,self.rule,self.unit,lock=True)
        self.assertTrue(any(call.kwargs.get('for_update') for call in self.f.get_doc.call_args_list))
    def test_locked_scan_retains_work_order_child_metadata_and_original_scope(self):
        scope=self.src['validate_scan_source'](self.exec,self.rule,self.unit,lock=True)
        self.check_child_metadata('Work Order','read',doc=self.order)
        self.assertEqual(scope['component_rows'],['COMPONENT'])
        self.assertEqual(scope['source_warehouse'],'Raw')
        self.assertTrue(any('tabWork Order Item' in call.args[0] and 'for update' in call.args[0]
            for call in self.f.db.sql.call_args_list))
        self.f.db.set_value.assert_not_called()
    def test_locked_job_card_scope_rehydrates_both_native_child_tables(self):
        self.order.transfer_material_against='Job Card'
        self.job.set('items',[Row(name='JCITEM',item_code='BAG',source_warehouse='Raw',uom='Nos')])
        scope=self.src['validate_scan_source'](self.exec,self.rule,self.unit,lock=True)
        self.assertEqual((scope['scope'],scope['component_rows']),('Job Card',['JCITEM']))
        self.check_child_metadata('Work Order','read',doc=self.order)
        self.check_child_metadata('Job Card','read',doc=self.job)
    def test_item_outside_wo_cannot_be_accepted_by_scanner_configuration(self):
        self.rule.item_code='UNPLANNED'
        with self.assertRaisesRegex(ValueError,'UNPLANNED'):self.src['validate_scan_source'](self.exec,self.rule,self.unit)
    def test_other_operation_or_ambiguous_warehouse_is_rejected(self):
        self.order.required_items[0].operation='Other'
        with self.assertRaises(ValueError):self.src['component_scope'](self.order,'BAG','Pack',self.job)
        self.order.required_items[0].operation='Pack';self.order.required_items.append(Row(self.order.required_items[0],name='OTHER',source_warehouse='Other'))
        with self.assertRaisesRegex(ValueError,'ambiguous'):self.src['component_scope'](self.order,'BAG','Pack',self.job)
    def test_blank_operation_uses_only_a_uniquely_matching_bom_component(self):
        self.order.required_items[0].operation=''
        self.assertEqual(self.src['component_scope'](self.order,'BAG','Pack')['source_warehouse'],'Raw')
        self.bom.items.append(Row(item_code='BAG',operation='Other'))
        with self.assertRaisesRegex(ValueError,'unambiguous'):self.src['component_scope'](self.order,'BAG','Pack')
    def test_job_scoped_sources_are_resolved_from_exact_job_items(self):
        self.order.transfer_material_against='Job Card';self.job.items=[Row(name='JCITEM',item_code='BAG',source_warehouse='JobSource',uom='Nos')]
        self.assertEqual(self.src['component_scope'](self.order,'BAG','Pack',self.job)['source_warehouse'],'JobSource')
    def test_release_checks_scan_source_against_native_component(self):
        self.master.material_flow_rules[0].material_run_scan_warehouse='F02'
        with self.assertRaisesRegex(ValueError,'BAG.*Raw.*F02'):self.src['validate_release'](self.order,self.master)
    def test_draw_record_cannot_be_relabelled_by_moving_its_current_tag(self):
        with self.assertRaisesRegex(ValueError,'Original Material Draw.*F02.*Raw'):
            self.src['validate_recorded_source'](self.exec,self.rule,self.draws[0],self.unit,lock=True)
    def test_confirmation_preflight_rejects_before_a_run_or_draw_is_created(self):
        self.unit.current_warehouse='F02'
        ns=functions('services/operation_material_runs.py',['_validate_draw_request_sources'],{
            '_resolve_material_source':lambda scan:(self.unit,None),'_match_source_rule':lambda execution,unit:self.rule})
        with self.assertRaisesRegex(ValueError,'Raw.*F02'):
            ns['_validate_draw_request_sources'](self.exec,[{'scan_value':'103-18','qty':100}])
        self.f.db.set_value.assert_not_called()

    def test_non_skip_wip_is_unchanged(self):
        self.order.skip_transfer=0;self.rule.scan_warehouse='F02'
        self.assertIsNone(self.src['validate_scan_source'](self.exec,self.rule,self.unit))


class TestSourceRecovery(SourceFixture):
    def test_approval_native_permission_traversal_keeps_locked_child_metadata(self):
        self.recovered();self.f.has_permission.side_effect=self.check_child_metadata
        result=self.approve()
        self.assertEqual((result['qty'],len(result['approvals'])),(100,3))
        self.assertEqual(self.saved_event['permission_mode'],'Native ERP Permissions')
        self.assertEqual(self.order.required_items[0].source_warehouse,'Raw')
        self.assertIsNone(self.draws[0].material_trace)
        self.f.db.set_value.assert_not_called()
    def test_mirrored_permission_checks_receive_typed_children_after_lock(self):
        self.recovered();self.f.has_permission.return_value=False
        bridge=self.rec['bridge'];bridge._actor=Mock(return_value='ACTOR')
        bridge.require=Mock(side_effect=lambda actor,doctype,permission,doc=None:
            self.check_child_metadata(doctype,permission,doc=doc))
        self.assertEqual(self.approve()['qty'],100)
        self.assertEqual(self.saved_event['permission_mode'],'Mirrored ERP Roles')
        self.assertTrue(any(call.args[1:3]==('Work Order','read') for call in bridge.require.call_args_list))
        self.f.db.set_value.assert_not_called()
    def test_child_metadata_fix_does_not_bypass_a_denied_mirrored_permission(self):
        self.recovered();reviewed=self.rec['review']('OWNER',['D1','D2','D3'],'TOKEN')
        self.f.has_permission.return_value=False
        bridge=self.rec['bridge'];bridge._actor=Mock(return_value='ACTOR')
        def require(actor,doctype,permission,doc=None):
            self.check_child_metadata(doctype,permission,doc=doc)
            if permission=='submit':raise ValueError('Stock Entry Submit denied')
        bridge.require=Mock(side_effect=require)
        with self.assertRaisesRegex(ValueError,'Submit denied'):
            self.rec['approve']('OWNER',['D1','D2','D3'],reviewed['review_hash'],
                'Verified original certified receipt and physical use','stable-request-token-123','TOKEN')
        self.assertFalse(self.approvals);self.assertFalse(self.records)
        self.f.db.set_value.assert_not_called()

    def test_actual_case_raw_tag_cannot_approve_f02_despite_the_repack_receipt(self):
        self.rule.scan_warehouse='F02';self.exec.material_run_rules_json=json.dumps([self.rule]);self.documents[('CFG Kanban Process Execution','EXEC-RUNTIME')].material_run_rules_json=json.dumps([self.rule])
        with self.assertRaisesRegex(ValueError,'current Warehouse Raw.*used F02'):self.facts()
        self.assertFalse(self.approvals);self.f.db.set_value.assert_not_called()
    def test_100_from_three_draws_and_two_cycles_has_exact_receipt_evidence(self):
        self.recovered();facts=self.facts()
        self.assertEqual(sum(d['used_qty'] for d in facts['draws']),100)
        self.assertEqual({d['kanban_cycle'] for d in facts['draws']},{'OWNER','RUNTIME'})
        self.assertEqual(facts['tags']['D1']['proofs'][0]['name'],'REPACK')
        self.assertEqual(facts['components']['D1']['source_warehouse'],'Raw')
    def test_approval_is_supervisor_authorized_immutable_and_idempotent(self):
        self.recovered();result=self.approve()
        self.assertEqual((len(result['approvals']),result['qty']),(3,100))
        self.assertEqual(len(self.records),1);self.assertEqual(self.order.required_items[0].source_warehouse,'Raw')
        saved=self.saved_event['request'];again=self.rec['approve']('OWNER',saved['draw_names'],saved['review_hash'],saved['reason'],'stable-request-token-123','TOKEN')
        self.assertTrue(again['duplicate']);self.assertEqual(len(self.approvals),3)
        self.f.db.set_value.assert_not_called()
    def test_non_supervisor_is_denied_and_native_permission_failure_requires_bridge(self):
        self.recovered();self.rec['bridge']._operator.return_value=(Row(employee='EMP',can_override=0),Row(name='S',terminal_user='terminal'))
        with self.assertRaisesRegex(ValueError,'Supervisor Override'):self.approve()
    def test_hidden_component_read_policy_is_not_bypassed_by_supervisor_recovery(self):
        self.recovered();self.visibility.side_effect=ValueError('Restricted component')
        with self.assertRaisesRegex(ValueError,'Restricted component'):self.approve()
        self.assertFalse(self.approvals)

    def test_changed_review_and_altered_retry_are_rejected(self):
        self.recovered();review=self.rec['review']('OWNER',['D1','D2','D3'],'TOKEN');self.erp_balance=101
        with self.assertRaisesRegex(ValueError,'changed after review'):self.rec['approve']('OWNER',['D1','D2','D3'],review['review_hash'],'Verified original physical source','stable-request-token-123','TOKEN')
        self.assertFalse(self.approvals)
    def test_insufficient_erp_stock_and_receipt_quantity_are_rejected(self):
        self.recovered();self.erp_balance=99
        with self.assertRaisesRegex(ValueError,'Insufficient verified'):self.facts()
        self.erp_balance=100;self.sle[0].actual_qty=75
        with self.assertRaisesRegex(ValueError,'receipts do not cover'):self.facts()
    def test_changed_batch_certificate_source_and_later_receipt_are_rejected(self):
        self.recovered();self.unit.batch_no='OTHER'
        with self.assertRaisesRegex(ValueError,'Item or Batch'):self.facts()
        self.unit.batch_no=None;self.unit.process_certificate_set='CHANGED'
        with self.assertRaisesRegex(ValueError,'certification identity'):self.facts()
        self.unit.process_certificate_set='CERT';self.sle[0].posting_date='2026-12-25'
        with self.assertRaisesRegex(ValueError,'later than the original draw'):self.facts()
    def test_a_different_erp_certificate_dimension_is_not_eligible_source_stock(self):
        self.recovered();self.dimension='cfg_process_certificate_set';self.sle[0][self.dimension]='OTHER'
        with self.assertRaisesRegex(ValueError,'No submitted positive ERP receipt'):self.facts()
        self.sle[0][self.dimension]='CERT';self.assertTrue(self.facts()['tags']['D1']['proofs'])

    def test_total_erp_stock_cannot_substitute_for_missing_eligible_certificate_stock(self):
        self.recovered();self.dimension='cfg_process_certificate_set';self.sle[0][self.dimension]='CERT';self.eligible=99
        with self.assertRaisesRegex(ValueError,'Insufficient verified ERP source stock'):self.facts()

    def test_existing_work_order_stock_entry_or_trace_cannot_be_recovered_again(self):
        self.recovered();self.native_exists=True
        with self.assertRaisesRegex(ValueError,'existing Work Order stock'):self.facts()
        self.native_exists=False;self.draws[0].material_trace='TRACE'
        with self.assertRaisesRegex(ValueError,'unposted draws'):self.facts()
    def test_submitted_proof_is_rechecked_when_native_settlement_is_submitted(self):
        self.recovered();self.approve()
        self.assertIsNotNone(self.rec['approval_for'](self.draws[0],self.order))
        self.documents[('Stock Entry','REPACK')].docstatus=2
        with self.assertRaisesRegex(ValueError,'not submitted'):self.rec['approval_for'](self.draws[0],self.order)
    def test_editing_the_tag_back_cannot_hide_the_later_transfer_to_raw(self):
        self.recovered()
        self.ledger=[Row(name='LATER',event_type='Location Transfer',posting_datetime='2026-12-25 10:41:11',source_warehouse='F02',destination_warehouse='Raw',source_qty_delta=0,stock_qty=100,reference_doctype='Stock Entry',reference_name='BAD-TRANSFER')]
        with self.assertRaisesRegex(ValueError,'last warehouse ledger records Raw'):self.facts()
    def test_controlled_compensating_transfer_and_its_proof_are_preserved(self):
        self.recovered()
        self.ledger=[Row(name='BAD',event_type='Location Transfer',posting_datetime='2026-12-25 10:41:11',source_warehouse='F02',destination_warehouse='Raw',source_qty_delta=0,stock_qty=100,reference_doctype='Stock Entry',reference_name='BAD-TRANSFER'),
            Row(name='RESTORED',event_type='Location Transfer',posting_datetime='2026-12-25 11:00:00',source_warehouse='Raw',destination_warehouse='F02',source_qty_delta=0,stock_qty=100,reference_doctype='Stock Entry',reference_name='CORRECTION')]
        for name,source,target in [('BAD-TRANSFER','F02','Raw'),('CORRECTION','Raw','F02')]:
            self.documents[('Stock Entry',name)]=receipt_tests.Document(docstatus=1,purpose='Material Transfer',company='CFG',items=[Row(item_code='BAG',s_warehouse=source,t_warehouse=target,qty=100,transfer_qty=100,stock_uom='Nos')])
        facts=self.facts();self.assertEqual([m['reference_name'] for m in facts['tags']['D1']['warehouse_movements']],['BAD-TRANSFER','CORRECTION'])
        self.approve();self.documents[('Stock Entry','CORRECTION')].docstatus=2
        with self.assertRaisesRegex(ValueError,'submitted ERP transfer'):self.rec['approval_for'](self.draws[0],self.order)

    def test_another_item_or_source_is_not_covered_by_an_approval(self):
        self.recovered();self.approve();self.draws[0].used_qty=26
        with self.assertRaisesRegex(ValueError,'no longer matches'):self.rec['approval_for'](self.draws[0],self.order)
    def test_unapproved_f02_never_gets_a_canonical_native_scope(self):
        self.recovered()
        with self.assertRaisesRegex(ValueError,'Supervisor source recovery'):self.rec['canonical_draw_key'](self.draws[0],self.order)


class TestSettlementScope(SourceFixture):
    def test_stale_quantity_or_warehouse_cannot_be_silently_settled(self):
        ns=functions('services/production_material_flow.py',['_assert_reviewed_settlement'],{'frappe':self.f})
        actual=[{'item_code':'BAG','source_warehouse':'F02','qty':100}]
        ns['_assert_reviewed_settlement'](actual,actual)
        for value in ({'item_code':'BAG','source_warehouse':'F02','qty':75},{'item_code':'BAG','source_warehouse':'Raw','qty':100}):
            with self.assertRaisesRegex(ValueError,'changed after review'):ns['_assert_reviewed_settlement'](actual,[value])
    def test_nonfinite_confirmation_never_reaches_native_posting(self):
        ns=functions('services/production_material_flow.py',['_validated_confirmation_lines'],{'frappe':self.f,'flt':lambda value:float(value or 0)})
        for quantity in (float('nan'),float('inf')):
            with self.assertRaisesRegex(ValueError,'finite'):ns['_validated_confirmation_lines']([{'item_code':'BAG','source_warehouse':'F02','qty':quantity}])

    def test_job_end_context_keeps_all_used_draws_across_operation_card_cycles(self):
        def rows(doctype,**kw):
            if doctype=='CFG Kanban Operation Material Draw':
                self.assertEqual(kw['filters']['work_order'],'WO')
                self.assertEqual(kw['filters']['job_card'],'JC')
                self.assertNotIn('kanban_cycle',kw['filters'])
                return self.draws
            return [Row(name='EXEC',material_run_settlement_timing='At Job Card End'),Row(name='EXEC-RUNTIME',material_run_settlement_timing='At Job Card End')]
        self.f.get_all.side_effect=rows
        ns=functions('services/operation_material_runs.py',['material_run_settlement_context','material_run_settlement_lines'],{
            'frappe':self.f,'flt':lambda v:float(v or 0),'_':lambda v:v,'ACTIVE_DRAW_STATUSES':('Used',),
            'SETTLEMENT_TIMINGS':('At Job Card End','At Work Order Manufacture Receipt'),'TOLERANCE':1e-6})
        self.assertEqual(ns['material_run_settlement_lines']('WO','JC'),[{'item_code':'BAG','source_warehouse':'F02','stock_uom':'Nos','qty':100}])
    def test_work_order_scope_with_empty_job_items_accepts_only_actual_erp_component_source(self):
        runs=types.ModuleType('cfg_kanban.services.operation_material_runs');runs.material_run_settlement_context=lambda *a:{'At Job Card End':self.draws}
        ns=functions('services/production_material_flow.py',['_validate_consumption_scope'],{'frappe':self.f})
        for draw in self.draws:draw.source_warehouse='Raw'
        with patch.dict(sys.modules,{runs.__name__:runs}):
            ns['_validate_consumption_scope'](self.order,[{'item_code':'BAG','source_warehouse':'Raw','qty':100}],set(),job_card='JC')
            with self.assertRaisesRegex(ValueError,'outside the selected'):
                ns['_validate_consumption_scope'](self.order,[{'item_code':'UNPLANNED','source_warehouse':'Raw','qty':100}],set(),job_card='JC')
    def test_approved_f02_input_can_coexist_with_valid_raw_input_without_switching_warehouses(self):
        self.recovered();self.approve()
        regular=Row(self.draws[0],name='NORMAL',source_warehouse='Raw',used_qty=25)
        entry=receipt_tests.Document(items=[Row(name='NATIVE',item_code='BAG',s_warehouse='Raw',t_warehouse=None,stock_uom='Nos',qty=1000,transfer_qty=1000,conversion_factor=1)])
        entry.append=lambda field,values:entry.items.append(Row(values))
        self.rec['remap_approved_inputs'](entry,self.order,[*self.draws,regular])
        self.assertEqual(sorted((r.s_warehouse,r.qty) for r in entry.items),[('F02',100),('Raw',25)])
        ns=functions('integrations/erp_gateway.py',['_apply_confirmed_production_lines'],{'frappe':self.f,'flt':lambda v:float(v or 0)})
        ns['_apply_confirmed_production_lines'](entry,[{'item_code':'BAG','source_warehouse':'Raw','qty':25},{'item_code':'BAG','source_warehouse':'F02','qty':100}],input_only=True)
        self.assertEqual(sorted((r.s_warehouse,r.qty) for r in entry.items),[('F02',100),('Raw',25)])


class TestRecoveredReceiptAccounting(SourceFixture):
    def prepare_receipt(self,settled):
        self.recovered();self.approve()
        h=receipt_tests.TestMaterialRunReceiptActuals();h.setUp()
        h.order=self.order;h.order.qty=100;h.order.required_items[0].required_qty=100
        h.jobs=[Row(name='JC',operation='Pack',docstatus=1,status='Completed',for_quantity=100)]
        h.executions=[Row(e,material_run_control='Required Before Progress',material_run_settlement_timing='At Job Card End' if settled else 'At Work Order Manufacture Receipt') for e in (self.exec,self.documents[('CFG Kanban Process Execution','EXEC-RUNTIME')])]
        h.draws=self.draws
        for d in h.draws:
            d.status='Bound to ERP' if settled else 'Used';d.material_trace='TRACE-SETTLED' if settled else None;d.material_trace_line=d.name if settled else None
        h.native.work_order='WO';h.native.company='CFG';h.native.docstatus=1
        h.settled_trace.lines=[Row(name=d.name,direction='Input',handling_unit='TAG',item_code='BAG',warehouse='F02',stock_uom='Nos',qty=d.used_qty,status='Confirmed') for d in h.draws]
        h.entry.company='CFG';h.entry.items=[h.input(100,item='BAG',warehouse='Raw',uom='Nos'),h.entry.items[-1]]
        h.frappe.db.sql.side_effect=lambda *a,**kw:[Row(item_code='BAG',warehouse='F02',stock_uom='Nos',qty=100)] if settled else []
        h.frappe.ValidationError=ValueError
        def append(field,values):
            row=Row(values);row.name='APPENDED';h.entry.items.append(row);return row
        h.entry.append=append
        module=types.ModuleType('cfg_kanban.services.operation_material_runs')
        module._cloned_entry_input_row=lambda template,qty,batch:{**template,'name':None,'qty':qty,'transfer_qty':qty,'batch_no':batch}
        return h,module
    def test_posted_f02_100_removes_raw_estimate_and_cannot_consume_again(self):
        h,module=self.prepare_receipt(True)
        with patch.dict(sys.modules,{module.__name__:module}):
            changes=h.reconcile();self.assertEqual([r.item_code for r in h.entry.items],['FG'])
            self.assertEqual(h.reconcile(),[])
        self.assertTrue(changes);self.assertEqual(h.entry.items[0].qty,5)
    def test_receipt_timed_recovery_maps_f02_once_and_removes_raw_estimate(self):
        h,module=self.prepare_receipt(False)
        with patch.dict(sys.modules,{module.__name__:module}):
            h.reconcile();rows=[r for r in h.entry.items if r.s_warehouse]
            self.assertEqual([(r.item_code,r.s_warehouse,r.transfer_qty) for r in rows],[('BAG','F02',100)])
            self.assertEqual(h.reconcile(),[])
    def test_unapproved_exception_blocks_manufacture_instead_of_consuming_raw(self):
        h,module=self.prepare_receipt(True);self.approvals.clear()
        with patch.dict(sys.modules,{module.__name__:module}),self.assertRaisesRegex(ValueError,'Supervisor source recovery'):h.reconcile()
        self.assertEqual(h.entry.items[0].s_warehouse,'Raw')
    def test_erp_posted_quantity_must_equal_exact_original_draw_evidence(self):
        h,module=self.prepare_receipt(True)
        h.frappe.db.sql.side_effect=lambda *a,**kw:[Row(item_code='BAG',warehouse='F02',stock_uom='Nos',qty=99)]
        with patch.dict(sys.modules,{module.__name__:module}),self.assertRaisesRegex(ValueError,'differs from Material Run actuals'):h.reconcile()


if __name__=='__main__':unittest.main()
