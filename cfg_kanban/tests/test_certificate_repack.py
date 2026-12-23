"""Certificate Repack owns its existing tags; ordinary production still requires traces."""
import copy
import importlib.util
import sys
import types
from unittest.mock import Mock, patch

from cfg_kanban.tests.test_certificate_inputs import Harness, Row, ROOT, RUN, HU
from cfg_kanban.tests.test_material_actuals_yield import functions
from cfg_kanban.services import certificate_data_model as data_model


class CertificateRepackValidationTests(Harness):
    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location('certificate_repack_subject', ROOT/'services/certificate_repack.py')
        self.validator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.validator)
        original_sql = self.frappe.db.sql
        def sql(query, args=None, as_dict=False):
            if 'tabCFG Kanban Handling Unit Quantity Ledger' in query:
                return [Row(source_reserved_delta=(1 if row['event_type']=='Reserve' else -1)*row['qty'])
                    for row in self.ledger.values() if row.get('reference_doctype')==args[0]
                    and row.get('reference_name')==args[1] and row.get('source_handling_unit')==args[2]
                    and row['event_type'] in ('Reserve','Unreserve')]
            return original_sql(query,args,as_dict=as_dict)
        self.frappe.db.sql = sql
        generic = functions('services/production_trace.py', ['validate_stock_entry_trace'], dict(
            frappe=self.frappe, SUPPORTED_PURPOSES={'Repack','Manufacture'}, TOLERANCE=0.000001,
            ACTIVE_INPUT_STATUSES=('Reserved','Confirmed'), ACTIVE_OUTPUT_STATUSES=('Pending','Confirmed'),
            _purpose=lambda doc:doc.purpose, _get_trace=lambda name:None,
            effective_trace_policy=lambda *args:Row(production_input_tag_policy='Required Physical Tag',
                                                   production_output_tag_policy='Required Physical Tag'),
            _line_qty=lambda *args:0,_row_stock_qty=lambda row:row.qty,
            _is_output_row=lambda doc,row:bool(row.t_warehouse) and not row.s_warehouse))
        self.generic_validate = Mock(side_effect=generic['validate_stock_entry_trace'])
        self.generic_confirm = Mock()
        self.modules['cfg_kanban.services.production_trace'].validate_stock_entry_trace = self.generic_validate
        self.modules['cfg_kanban.services.production_trace'].confirm_stock_entry_trace = self.generic_confirm
        self.modules['cfg_kanban.services.output_declarations'].validate_receipt = Mock()
        self.extra_modules = {
            'cfg_kanban.services.certificate_repack':self.validator,
            'cfg_kanban.services.production_certificates':types.SimpleNamespace(validate_production_certificate_stock_entry=Mock()),
            'cfg_kanban.services.manufacture_expiry':types.SimpleNamespace(validate_manufacture_printed_expiry=Mock()),
            'cfg_kanban.services.wip_bin_loads':types.SimpleNamespace(validate_wip_bin_stock_entry=Mock()),
        }
        self.module_patch=patch.dict(sys.modules,self.extra_modules)
        self.module_patch.start();self.addCleanup(self.module_patch.stop)
        self.feedback=functions('integrations/erp_feedback.py',['validate_stock_entry','on_stock_entry_submit'],dict(
            frappe=self.frappe,_cycle=lambda doc:doc.get('cfg_kanban_cycle')))

    def single(self,mode='New Tag'):
        self.run.update(unified_inputs=0,status='In Progress',selected_qty=1000,good_qty=1000,reject_qty=0,
            source_handling_unit='STOCK',result_certificate_set='RESULT',output_batch=None,
            pending_output_tag_code='OUT' if mode=='New Tag' else None,
            output_handling_unit=None if mode=='New Tag' else 'STOCK',output_tag_mode=mode,
            output_claim_key='NEW:OUT' if mode=='New Tag' else 'HU:STOCK')
        self.frappe.db.set_value(RUN,self.run.name,self.run.as_dict())
        self.data[HU]['STOCK'].update(current_qty=1000,reserved_qty=0,available_qty=1000)
        self.modules['cfg_kanban.services.logistics_foundation'].post_quantity_event(event_type='Reserve',qty=1000,
            stock_uom='Nos',source_handling_unit='STOCK',item_code='ITEM',source_company='CO',
            source_warehouse='FG',reference_doctype=RUN,reference_name=self.run.name,idempotency_key='CERT-RESERVE')
        entry=self.process._create_repack_entry(self.run,1000,'RESULT',None)
        self.frappe.db.set_value(RUN,self.run.name,dict(status='Awaiting ERP Submission',repack_stock_entry=entry.name))
        self.entry=entry
        return entry

    def validate(self,entry=None):
        return self.feedback['validate_stock_entry'](entry or self.entry)

    def test_reproduces_ordinary_trace_error_but_certificate_uses_existing_1000_tag_reservation(self):
        entry=self.single()
        with self.assertRaisesRegex(ValueError,'requires production-input tags for 1000'):
            self.generic_validate(entry)
        self.generic_validate.reset_mock()
        before=copy.deepcopy(self.ledger)
        self.validate()
        self.generic_validate.assert_not_called()
        self.assertEqual(self.ledger,before)
        self.assertEqual(self.data[HU]['STOCK'].reserved_qty,1000)
        self.assertNotIn('OUT',self.data[HU])

    def test_submit_and_replay_settle_once_without_a_second_production_trace(self):
        self.single();self.validate();self.entry.docstatus=1
        self.frappe.db.set_value('Stock Entry',self.entry.name,'docstatus',1)
        self.feedback['on_stock_entry_submit'](self.entry)
        before=copy.deepcopy(self.ledger)
        self.feedback['on_stock_entry_submit'](self.entry)
        self.assertEqual(self.ledger,before)
        self.generic_confirm.assert_not_called()
        self.assertEqual(self.data[HU]['STOCK'].current_qty,0)
        self.assertEqual(self.data[HU]['STOCK'].reserved_qty,0)
        self.assertEqual(self.data[HU]['OUT'].current_qty,1000)
        self.assertEqual(self.data[RUN][self.run.name].status,'Completed')

    def test_native_desk_and_operator_paths_use_the_same_recorded_repack_validation(self):
        self.single()
        self.process.get_certificate_process_context=Mock(return_value={'submitted':True})
        def submit():
            self.validate();self.entry.docstatus=1
        self.entry.submit=submit
        original_get_doc=self.frappe.get_doc
        self.frappe.get_doc=lambda dt,name=None:self.entry if dt=='Stock Entry' and name==self.entry.name else original_get_doc(dt,name)
        result=self.process.submit_certificate_process(self.run.name,operator_session_token='TOKEN')
        self.assertEqual(result,{'submitted':True})
        self.assertEqual(self.data[HU]['OUT'].current_qty,1000)
        self.generic_validate.assert_not_called()

    def test_wrong_company_cycle_purpose_and_extra_work_order_are_rejected(self):
        self.single()
        for field,value in (('company','OTHER'),('cfg_kanban_cycle','OTHER'),('purpose','Manufacture'),('work_order','WO')):
            old=self.entry.get(field);self.entry[field]=value
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'purpose, Company or Cycle'):
                self.validate()
            self.entry[field]=old

    def test_wrong_input_output_quantities_uom_warehouse_and_certificate_dimension_are_rejected(self):
        self.single()
        for index,field,value in ((0,'qty',999),(1,'qty',1001),(0,'conversion_factor',2),(1,'stock_uom','Kg'),
                                  (0,'s_warehouse','OTHER'),(1,'to_process_certificate_set','OTHER'),(0,'batch_no','OTHER')):
            row=self.entry.items[index];old=row.get(field);row[field]=value
            with self.subTest(index=index,field=field),self.assertRaises(ValueError):self.validate()
            row[field]=old
        self.entry.items.append(Row(self.entry.items[0]))
        with self.assertRaisesRegex(ValueError,'rows changed'):self.validate()

    def test_no_source_reservation_or_a_reservation_owned_by_another_run_cannot_pass(self):
        self.single();self.data[HU]['STOCK'].reserved_qty=0
        with self.assertRaisesRegex(ValueError,'reserved quantity'):self.validate()
        self.data[HU]['STOCK'].reserved_qty=1000
        self.ledger['CERT-RESERVE']['reference_name']='OTHER-RUN'
        with self.assertRaisesRegex(ValueError,'reservation is missing'):self.validate()

    def test_source_identity_hold_and_missing_erp_stock_remain_blockers(self):
        self.single()
        for field,value in (('item_code','OTHER'),('batch_no','OTHER'),('process_certificate_set','OTHER'),('quality_state','Hold')):
            old=self.data[HU]['STOCK'].get(field);self.data[HU]['STOCK'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.validate()
            self.data[HU]['STOCK'][field]=old
        self.modules['cfg_kanban.services.logistics_foundation'].assert_erp_stock.side_effect=ValueError('ERP stock insufficient')
        with self.assertRaisesRegex(ValueError,'ERP stock insufficient'):self.validate()

    def test_unowned_repack_still_requires_ordinary_production_input_tags(self):
        self.single();self.entry.name='UNOWNED';self.entry.cfg_kanban_cycle=None
        with self.assertRaisesRegex(ValueError,'requires production-input tags'):self.validate()

    def test_duplicate_repack_for_the_same_cycle_cannot_claim_the_exception(self):
        self.single();self.entry.name='ANOTHER-REPACK'
        with self.assertRaisesRegex(ValueError,'exact Repack prepared'):self.validate()

    def test_mixed_ordinary_trace_allocations_require_controlled_cleanup(self):
        self.single()
        self.add('CFG Kanban Material Trace','TRACE',stock_entry=self.entry.name)
        self.add('CFG Kanban Material Trace Line','LINE',parent='TRACE',status='Reserved')
        with self.assertRaisesRegex(ValueError,'separate production-tag allocations'):self.validate()

    def test_full_source_reuse_is_validated_without_asking_for_a_new_tag(self):
        self.single(mode='Reuse Source');self.validate()
        self.data[RUN][self.run.name].reject_qty=1
        with self.assertRaises(ValueError):self.validate()

    def test_unified_repack_keeps_its_own_exact_source_and_output_manifest(self):
        self.start([dict(scan_value='STOCK',qty=100)])
        self.report(5,'OUT','P1')
        self.process.close_consolidated_certificate_process(self.run.kanban_cycle,operator_session_token='TOKEN')
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN][self.run.name].repack_stock_entry)
        self.validate(entry)
        self.generic_validate.assert_not_called()
        entry.items[0].qty=6
        with self.assertRaises(ValueError):self.validate(entry)

    def test_pending_digital_source_cannot_bypass_erp_settlement(self):
        self.start([dict(scan_value='MESH',qty=60),dict(scan_value='STOCK',qty=40)])
        self.report(5,'OUT','P1')
        entry=self.add('Stock Entry','PENDING-REPACK',purpose='Repack',company='CO',cfg_kanban_controlled=1,
            cfg_kanban_cycle=self.run.kanban_cycle,items=[])
        self.frappe.db.set_value(RUN,self.run.name,dict(status='Awaiting ERP Submission',repack_stock_entry=entry.name,
            repack_manifest_json='{"rows":[{}]}'))
        with self.assertRaisesRegex(ValueError,'Awaiting Source ERP Stock'):self.validate(entry)

    def test_native_batch_bundle_cannot_substitute_another_source_or_output_batch(self):
        self.single()
        self.frappe.db.set_value(RUN,self.run.name,dict(item_batch_controlled=1,source_batch='SRC-B',output_batch='OUT-B'))
        self.data[HU]['STOCK'].batch_no='SRC-B'
        self.entry.items[0].batch_no='SRC-B';self.entry.items[1].batch_no='OUT-B'
        self.modules['cfg_kanban.services.production_trace']._row_batch_numbers=lambda row: ['OTHER'] if row.get('serial_and_batch_bundle') else [row.batch_no]
        self.validate()
        self.entry.items[0].serial_and_batch_bundle='WRONG-BUNDLE'
        with self.assertRaisesRegex(ValueError,'Batch or Serial and Batch Bundle'):self.validate()

    def test_cancelled_source_stock_and_changed_output_claim_remain_blocked(self):
        self.single()
        self.add('Stock Entry','ORIGIN',docstatus=2,items=[])
        self.data[HU]['STOCK'].update(origin_reference_doctype='Stock Entry',origin_reference_name='ORIGIN')
        with self.assertRaisesRegex(ValueError,'source stock document is not submitted'):self.validate()
        self.data['Stock Entry']['ORIGIN'].docstatus=1
        self.data[RUN][self.run.name].output_claim_key='NEW:OTHER'
        with self.assertRaisesRegex(ValueError,'claim is missing or changed'):self.validate()

    def test_released_capture_rules_are_preserved_on_the_certificate_submission_route(self):
        self.single()
        saved=dict(version=1,fields=[],output_rules=[dict(operation='Certify',action='Issue',
                   certificate_type='CERT-R001',validity_days_override=None)])
        saved['schema_hash']=data_model.signature(saved)
        self.frappe.db.set_value(RUN,self.run.name,'certificate_data_schema_json',data_model.canonical(saved))
        spec=importlib.util.spec_from_file_location('certificate_repack_capture',ROOT/'services/certificate_data.py')
        capture=importlib.util.module_from_spec(spec);spec.loader.exec_module(capture)
        with patch.dict(sys.modules,{'cfg_kanban.services.certificate_data':capture}):
            self.validate()
        projected=self.process._validate_retain_evidence.call_args.args[0]
        self.assertEqual(projected.certificate_output_rules[0].certificate_type,'CERT-R001')
