"""Card-configured bag QR routing. Offline doubles, not live DB acceptance."""
from contextlib import contextmanager
from contextvars import ContextVar
import ast
import json
import math
import re
import sys
import types
from unittest.mock import Mock, patch

from cfg_kanban.services import certificate_data_model as model
from cfg_kanban.services import finished_certificate_model as finished_model
from cfg_kanban.tests import test_material_actuals_yield as helpers
from cfg_kanban.tests import test_production_certificate_pre_use as pre_use
from cfg_kanban.tests.test_operation_hoppers import HopperHarness


class TestMaterialRunScanData(HopperHarness):
    def setUp(self):
        super().setUp()
        self.frappe._dict=helpers.Row
        self.frappe.parse_json=json.loads
        self.frappe.ValidationError=ValueError
        self.frappe.throw=lambda message,*args,**kwargs:(_ for _ in ()).throw(ValueError(message))
        self.pack.material_run_control='Required Before Progress'
        self.pack.material_run_output_boundary='Every Material Run'
        self.pack.allow_material_carry_forward=0
        self.master=self.data['CFG Kanban Master']['MASTER']
        self.master.control_type='Production'
        self.master.operation_profiles=[helpers.Row(operation=self.pack.operation,material_run_control='Required Before Progress',material_run_output_boundary='Every Material Run')]
        self.card=self.doc('CFG Kanban Card','CARD',card_type='Process Kanban',active=1,blocked=0,
            kanban_master='MASTER',company='CFG',operation=self.pack.operation,active_cycle='PACK',
            material_run_data_input='Normal and CMD',material_run_data_certificate_type='PRINT',
            material_run_data_boundary_field='first_output_serial',material_run_data_expiry_field='printed_expiry')
        self.doc('CFG Kanban Cycle','PACK',company='CFG',kanban_card='CARD',work_order='WO')
        self.cert=self.doc('CFG Process Certificate Type','PRINT',active=1,docstatus=1,revision=4,capture_fields=[
            helpers.Row(field_key='printed_expiry',label='Printed Expiry',data_type='Date',scan_identifier='DATE'),
            helpers.Row(field_key='first_output_serial',label='First Printed Serial',data_type='Data',scan_identifier='BOUNDARY'),
            helpers.Row(field_key='lot',label='Bag Lot',data_type='Data',scan_identifier='LOT')])
        capture=types.SimpleNamespace(**helpers.functions('services/certificate_data.py',['checked','unpack'],{'frappe':self.frappe,'json':json}))
        ns={'frappe':self.frappe,'capture':capture,'model':model,'NORMAL':'Normal Flow','COMPOUND':'Normal and CMD',
            'DATA':'material_run_data_json','CAPTURING':ContextVar('test-capture',default=False),'contextmanager':contextmanager}
        names=['capturing','type_fields','configuration_options','release_schema','validate_card','schema_for','checked_schema',
            'preview','confirmed','values_for','summary','validate_source_expiry']
        self.service=types.ModuleType('cfg_kanban.services.material_run_scan_data')
        self.service.__dict__.update(helpers.functions('services/material_run_scan_data.py',names,ns))
        self.service.capturing=contextmanager(self.service.capturing)
        self.scans=types.ModuleType('cfg_kanban.services.certificate_output_evidence')
        self.outputs=[];self.scans.certificate_output_evidence=Mock(side_effect=lambda *args:self.outputs)
        self.extra_patch=patch.dict(sys.modules,{self.service.__name__:self.service,self.scans.__name__:self.scans})
        self.extra_patch.start();self.addCleanup(self.extra_patch.stop)
        self.route=helpers.functions('services/operation_material_runs.py',['identify_material_run_scan','_normalise_boundary'],{
            'frappe':self.frappe,'require_operator':self.modules['cfg_kanban.services.operator_auth'].require_operator,
            '_assert_enabled':Mock(),'_':lambda text:text,'re':re,'math':math,
            'flt':lambda value:float(value or 0)})

    def preview(self,payload='CMD:DATE:2027-06-30CMD:BOUNDARY:001234',**kwargs):
        return self.service.preview(self.pack,payload,kanban_card='CARD',**kwargs)

    def confirmed(self,result=None,**kwargs):
        result=result or self.preview()
        return self.service.confirmed(self.pack,{'schema_hash':result['schema_hash'],'values':result['values']},
            kwargs.get('boundary',result['boundary']),kwargs.get('printed_expiry',result['printed_expiry']),'CARD')

    def make_confirmed_run(self):
        return self.doc('CFG Kanban Operation Material Run','SCAN-RUN',process_execution='PACK',kanban_master='MASTER',
            operation=self.pack.operation,material_run_data_json=self.confirmed(),printed_expiry='2027-06-30')

    def test_same_certificate_qr_fills_run_boundary_and_date_and_preserves_zeros(self):
        result=self.preview()
        self.assertEqual((result['scan_type'],result['boundary'],result['printed_expiry']),('Data','001234','2027-06-30'))
        self.assertEqual(self.preview('CMD:DATE:2027-06-30&&CMD:BOUNDARY:001234'),result)
        self.assertNotIn('CFG Kanban Operation Material Run',self.data)

    def test_command_prefix_is_routed_before_explicit_plain_boundary_capture(self):
        result=self.route['identify_material_run_scan']('PACK','CMD:DATE:2027-06-30CMD:BOUNDARY:001234',
            capture_boundary=1,kanban_card='CARD',operator_session_token='SESSION')
        self.assertEqual(result['boundary'],'001234')
        self.modules['cfg_kanban.services.operator_auth'].require_operator.assert_called()

    def test_default_normal_card_rejects_cmd_and_does_not_create_run(self):
        self.card.material_run_data_input='Normal Flow'
        with self.assertRaisesRegex(ValueError,'disabled on this Card'):self.preview()
        self.assertIsNone(self.service.confirmed(self.pack,None,'100',kanban_card='CARD'))

    def test_malformed_unknown_duplicate_and_invalid_date_are_rejected_atomically(self):
        staged={'schema_hash':self.preview()['schema_hash'],'values':{'lot':'KEEP'}}
        for payload in ['CMD:DATE:badCMD:BOUNDARY:2','CMD:UNKNOWN:x','CMD:DATE:2027-06-30CMD:DATE:2027-06-30',
                        'CMD:DATE:2027-06-30&&','CMD:BOUNDARY:','CMD:BOUNDARY:'+('x'*141),'CMD:DATE:2027-02-30']:
            with self.subTest(payload=payload[:45]),self.assertRaises(ValueError):self.preview(payload,staged=staged)
            self.assertEqual(staged['values'],{'lot':'KEEP'})

    def test_flexible_type_identifiers_and_date_formats_reuse_certificate_parser(self):
        self.cert.capture_fields[0].scan_identifier='EXP'
        self.cert.capture_fields[0].input_format='DDMMYYYY'
        self.cert.capture_fields[1].scan_identifier='START'
        result=self.preview('CMD:START:000001CMD:EXP:30062027')
        self.assertEqual((result['boundary'],result['printed_expiry']),('000001','2027-06-30'))

    def test_settings_are_on_each_card_and_other_cards_cannot_borrow_scope(self):
        self.doc('CFG Kanban Card','OTHER',**{k:v for k,v in self.card.items() if k not in ('name','doctype','owner')})
        self.data['CFG Kanban Card']['OTHER'].active_cycle='OTHER-CYCLE'
        with self.assertRaisesRegex(ValueError,'does not own'):self.service.preview(self.pack,'CMD:BOUNDARY:1',kanban_card='OTHER')
        with self.assertRaisesRegex(ValueError,'saved Kanban Card'):self.service.preview(self.pack,'CMD:BOUNDARY:1',kanban_card=dict(self.card))
        self.card.company='OTHER'
        with self.assertRaisesRegex(ValueError,'Company'):self.preview()

    def test_physical_work_order_card_can_supply_settings_for_its_own_operation(self):
        self.card.card_type='Physical Batch Card';self.card.operation=None;self.card.active_cycle='WO-CYCLE'
        self.doc('CFG Kanban Cycle','WO-CYCLE',work_order='WO')
        self.assertEqual(self.preview()['boundary'],'001234')
        self.data['CFG Kanban Cycle']['WO-CYCLE'].work_order='OTHER'
        with self.assertRaisesRegex(ValueError,'different Work Order'):self.preview()

    def test_wrong_operation_station_inactive_and_blocked_card_are_denied(self):
        for name,value in [('operation','OTHER'),('active',0),('blocked',1)]:
            old=self.card[name];self.card[name]=value
            with self.subTest(name=name),self.assertRaises(ValueError):self.preview()
            self.card[name]=old
        self.card.card_type='Station Kanban';self.card.workstation='WRONG'
        with self.assertRaisesRegex(ValueError,'workstation'):self.preview()

    def test_no_boundary_operation_keeps_boundary_as_metadata(self):
        self.pack.material_run_output_boundary='None'
        result=self.preview()
        self.assertIsNone(result['boundary']);self.assertEqual(result['values']['first_output_serial'],'001234')
        self.confirmed(result,boundary=None)

    def test_changed_card_settings_are_rejected_at_confirmation_but_saved_runs_keep_schema(self):
        result=self.preview();run=self.make_confirmed_run()
        self.cert.capture_fields[0].scan_identifier='EXP'
        with self.assertRaisesRegex(ValueError,'settings changed'):self.confirmed(result)
        self.card.material_run_data_input='Normal Flow'
        self.assertEqual(self.service.summary(run)['printed_expiry'],'2027-06-30')

    def test_final_api_revalidates_reviewed_values_and_rejects_raw_cmd_boundary(self):
        result=self.preview()
        with self.assertRaisesRegex(ValueError,'boundary differs'):self.confirmed(result,boundary='WRONG')
        with self.assertRaisesRegex(ValueError,'expiry differs'):self.confirmed(result,printed_expiry='2027-07-31')
        with self.assertRaisesRegex(ValueError,'Scanner Input'):self.route['_normalise_boundary']('CMD:BOUNDARY:001234')
        result['values']['unknown']='x'
        with self.assertRaisesRegex(ValueError,'Unavailable'):self.confirmed(result)

    def test_confirmed_data_is_deterministic_for_retries_and_pins_source_revision(self):
        data=self.confirmed();self.assertEqual(data,self.confirmed())
        saved=json.loads(data)
        self.assertEqual((saved['schema']['card'],saved['schema']['revision']),('CARD',4))
        self.assertNotIn('ERP Posted',data)

    def test_source_date_mismatch_does_not_overwrite_certificate_or_tag(self):
        run=self.make_confirmed_run();unit=self.data['CFG Kanban Handling Unit']['HU-1']
        unit.process_certificate_set='SET';unit.item_code='BAG';unit.stock_uom='Nos'
        self.doc('CFG Kanban Operation Material Draw','DRAW',process_execution='PACK',status='Open',material_run=run.name,
            remaining_qty=2,source_handling_unit=unit.name)
        self.outputs=[{'certificate_types':['PRINT'],'printed_expiry':'2027-07-31'}]
        with self.assertRaisesRegex(ValueError,'differs from the certified source'):self.service.validate_source_expiry(self.pack,run)
        self.assertEqual(self.outputs[0]['printed_expiry'],'2027-07-31')
        self.outputs[0]['printed_expiry']='2027-06-30';self.service.validate_source_expiry(self.pack,run)

    def test_finished_inheritance_rechecks_observed_date_against_actual_consumption(self):
        run=self.make_confirmed_run();run.work_order='WO'
        self.doc('CFG Kanban Operation Material Draw','DRAW',process_execution='PACK',used_qty=0)
        ns=helpers.functions('services/finished_certificate_data.py',['progress_snapshot'],{
            'frappe':self.frappe,'flt':lambda value:float(value or 0),'model':finished_model,'capture':self.service.capture,
            'order_rules':lambda order:[{'operation':self.pack.operation}],'require_schema':Mock(),
            '_source_fields':Mock(return_value=[{'target_field':'expiry_date','value':'2027-07-31'}])})
        with self.assertRaisesRegex(ValueError,'actual consumed certificate evidence'):
            ns['progress_snapshot'](self.pack,run,[{'draw':'DRAW','qty':5}],5,5)

    def test_card_mapping_selects_do_not_restrict_approved_custom_field_keys(self):
        metadata=json.loads((helpers.ROOT/'cfg_kanban/doctype/cfg_kanban_card/cfg_kanban_card.json').read_text())
        fields={field['fieldname']:field for field in metadata['fields']}
        for name in ('material_run_data_boundary_field','material_run_data_expiry_field'):
            with self.subTest(field=name):
                self.assertEqual(fields[name]['fieldtype'],'Select')
                self.assertFalse((fields[name].get('options') or '').strip(),
                    'Fixed Select options reject approved custom keys during native Card save')

    def _use_short_custom_qr_fields(self):
        self.cert.capture_fields=[
            helpers.Row(field_key='bag_expiry',label='Bag Expiry',data_type='Date',value_scope='Shared Value',
                scan_identifier='D',input_format='YYYYMMDD'),
            helpers.Row(field_key='output_serial',label='Output Serial',data_type='Data',value_scope='Per Report',scan_identifier='B')]
        self.card.material_run_data_boundary_field='output_serial'
        self.card.material_run_data_expiry_field='bag_expiry'

    def test_custom_boundary_and_expiry_keys_validate_and_share_the_short_certificate_qr(self):
        self._use_short_custom_qr_fields()
        self.service.validate_card(self.card)
        schema={'fields':model.definitions([row.as_dict() for row in self.cert.capture_fields])}
        payload=model.encode_scan(schema,{'bag_expiry':'2027-06-30','output_serial':'001234'})
        self.assertEqual(payload,'CMD:D:20270630CMD:B:001234')
        self.assertEqual(model.parse_scan(schema,payload),{'bag_expiry':'2027-06-30','output_serial':'001234'})
        result=self.preview(payload)
        self.assertEqual((result['boundary'],result['printed_expiry']),('001234','2027-06-30'))
        saved=json.loads(self.confirmed(result))
        self.assertEqual((saved['schema']['boundary_field'],saved['schema']['expiry_field']),('output_serial','bag_expiry'))
        self.assertNotIn('CFG Kanban Operation Material Draw',self.data)

    def test_custom_mapping_choices_still_reject_unknown_or_incompatible_fields(self):
        self._use_short_custom_qr_fields()
        for name,invalid in (('material_run_data_boundary_field','first_output_serial'),
                ('material_run_data_boundary_field','unknown'),('material_run_data_boundary_field','bag_expiry'),
                ('material_run_data_expiry_field','printed_expiry'),('material_run_data_expiry_field','unknown'),
                ('material_run_data_expiry_field','output_serial')):
            original=self.card[name];self.card[name]=invalid
            with self.subTest(field=name,value=invalid),self.assertRaises(ValueError):self.service.validate_card(self.card)
            self.card[name]=original
        self.cert.capture_fields[0].value_scope='Per Report'
        with self.assertRaisesRegex(ValueError,'shared Date'):self.service.validate_card(self.card)
        self.cert.capture_fields[0].value_scope='Shared Value'
        self.service.validate_card(self.card)

    def _batched_context_execution(self):
        source=helpers.ROOT/'api/operator.py'
        function=next(node for node in ast.parse(source.read_text()).body
            if isinstance(node,ast.FunctionDef) and node.name=='get_card_context')
        query=next(node.value for node in ast.walk(function)
            if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='executions' for target in node.targets)
            and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute)
            and node.value.func.attr=='get_all' and node.value.args
            and isinstance(node.value.args[0],ast.Constant) and node.value.args[0].value=='CFG Kanban Process Execution')
        cmd_branch=next(node for node in ast.walk(function) if isinstance(node,ast.If)
            and any(isinstance(child,ast.ImportFrom) and child.module=='cfg_kanban.services.material_run_scan_data'
                for child in node.body))
        original_get_all=self.frappe.get_all
        def projected_get_all(doctype,**kwargs):
            # Native get_all returns only selected columns; the general fixture
            # otherwise returns complete Documents and hides lost context fields.
            return [helpers.Row({field:row.get(field) for field in kwargs['fields']})
                for row in original_get_all(doctype,**kwargs)]
        with patch.object(self.frappe,'get_all',side_effect=projected_get_all):
            rows=eval(compile(ast.Expression(query),str(source),'eval'),{
                'frappe':self.frappe,'cycle':self.data['CFG Kanban Cycle']['PACK'],'effective_jobs':[self.pack.job_card]})
        self.assertEqual(len(rows),1)
        execution=rows[0];execution.material_run_context={}
        exec(compile(ast.Module(body=[cmd_branch],type_ignores=[]),str(source),'exec'),{'card':self.card,'execution':execution})
        return execution

    def test_released_physical_card_context_keeps_execution_cycle_for_cmd_schema(self):
        self.card.card_type='Physical Batch Card';self.pack.status='Ready'
        execution=self._batched_context_execution()
        schema=execution.material_run_context['data_scan_schema']
        self.assertEqual(execution.kanban_cycle,'PACK')
        self.assertEqual((schema['card'],schema['master'],schema['operation']),('CARD','MASTER',self.pack.operation))
        self.assertEqual(schema['boundary_field'],'first_output_serial')
        self.assertNotIn('CFG Kanban Operation Material Run',self.data)

    def test_runtime_card_context_uses_the_selected_execution_cycle_for_cmd_schema(self):
        self.pack.workstation='PACK-WS';self.card.workstation='PACK-WS'
        for kind in ('Process Kanban','Station Kanban'):
            for status in ('Ready','In Progress'):
                self.card.card_type=kind;self.pack.status=status
                with self.subTest(card_type=kind,status=status):
                    execution=self._batched_context_execution()
                    self.assertEqual(execution.kanban_cycle,'PACK')
                    self.assertEqual(execution.material_run_context['data_scan_schema']['card'],'CARD')

    def test_normal_flow_card_refresh_does_not_load_cmd_configuration(self):
        self.card.card_type='Physical Batch Card';self.card.material_run_data_input='Normal Flow'
        self.assertNotIn('data_scan_schema',self._batched_context_execution().material_run_context)

    def test_configuration_validation_keeps_types_and_mapping_controlled(self):
        self.service.validate_card(self.card)
        self.card.material_run_data_expiry_field='first_output_serial'
        with self.assertRaisesRegex(ValueError,'shared Date'):self.service.validate_card(self.card)
        self.card.material_run_data_expiry_field='printed_expiry';self.cert.docstatus=0
        with self.assertRaisesRegex(ValueError,'approved'):self.service.validate_card(self.card)

    def test_configuration_options_require_native_card_write_and_type_read(self):
        self.card.check_permission=Mock();self.cert.check_permission=Mock()
        self.assertEqual(len(self.service.configuration_options('CARD','PRINT')['fields']),3)
        self.card.check_permission.assert_called_once_with('write');self.cert.check_permission.assert_called_once_with('read')
        self.card.check_permission.side_effect=ValueError('No Card Write')
        with self.assertRaisesRegex(ValueError,'No Card Write'):self.service.configuration_options('CARD','PRINT')

    def test_run_data_and_expiry_cannot_be_invented_or_rewritten_through_forms(self):
        source=helpers.ROOT/'cfg_kanban/doctype/cfg_kanban_operation_material_run/cfg_kanban_operation_material_run.py'
        tree=ast.parse(source.read_text())
        assign=next(node for node in tree.body if isinstance(node,ast.Assign))
        cls=next(node for node in tree.body if isinstance(node,ast.ClassDef))
        method=next(node for node in cls.body if isinstance(node,ast.FunctionDef) and node.name=='validate')
        namespace={'frappe':self.frappe,'flt':lambda value:float(value or 0)}
        exec(compile(ast.Module(body=[assign,method],type_ignores=[]),str(source),'exec'),namespace)
        doc=helpers.Row(material_run_data_json=self.confirmed(),printed_expiry='2027-06-30',is_new=lambda:True,
            status='Open',active_execution_key='PACK',process_execution='PACK',drawn_qty=0,used_qty=0,carry_forward_qty=0,
            flags={'cfg_material_run_data_capture':True})
        with self.assertRaisesRegex(ValueError,'controlled scanner'):namespace['validate'](doc)
        with self.service.capturing():namespace['validate'](doc)
        doc.is_new=lambda:False;doc.get_doc_before_save=lambda:helpers.Row(doc,printed_expiry='2027-07-31')
        with self.assertRaisesRegex(ValueError,'immutable'):namespace['validate'](doc)

    def start_fixture(self):
        fixture=pre_use.TestMaterialRunPreparation(methodName='runTest');fixture.setUp()
        ns=fixture.ns
        ns['frappe']=self.frappe;ns['require_operator']=Mock(return_value=(helpers.Row(employee='EMP'),helpers.Row(name='SESSION',terminal_user='terminal')))
        self.frappe.UniqueValidationError=type('UniqueValidationError',(Exception,),{})
        self.pack.status='Ready';self.pack.runtime_allocation=None;self.pack.workstation='PACK'
        ns.update(helpers.functions('services/operation_material_runs.py',['_assert_idempotent_match','_run_payload'],
            {'frappe':self.frappe,'_':lambda value:value,'flt':lambda value:float(value or 0)}))
        hoppers=types.ModuleType('cfg_kanban.services.operation_hoppers')
        hoppers.lock_execution=Mock(return_value=self.pack);hoppers.prepare_run_hopper=Mock()
        patcher=patch.dict(sys.modules,{hoppers.__name__:hoppers,fixture.certificates.__name__:fixture.certificates})
        patcher.start();self.addCleanup(patcher.stop)
        return ns

    def test_controlled_start_saves_data_without_posting_stock_and_replays_once(self):
        ns=self.start_fixture();data=self.preview()
        args=dict(material_run_data={'schema_hash':data['schema_hash'],'values':data['values']},
            printed_expiry=data['printed_expiry'],output_serial_boundary=data['boundary'],kanban_card='CARD')
        result=ns['start_scanner_run']('PACK','ONCE',**args)
        run=self.data['CFG Kanban Operation Material Run'][result['name']]
        self.assertEqual((run.output_serial_boundary,run.printed_expiry),('001234','2027-06-30'))
        self.assertEqual(result['label_data']['printed_expiry'],'2027-06-30')
        ns['get_existing'].return_value=run
        self.card.material_run_data_input='Normal Flow'
        self.assertTrue(ns['start_scanner_run']('PACK','ONCE',**args)['duplicate'])
        ns['_create_material_draws'].assert_called_once();ns['record'].assert_called_once()
        self.assertNotIn('Stock Entry',self.data)
        args['material_run_data']['values']['printed_expiry']='2027-07-31';args['printed_expiry']='2027-07-31'
        with self.assertRaisesRegex(ValueError,'different data'):ns['start_scanner_run']('PACK','ONCE',**args)

    def test_final_start_rejects_cmd_data_when_card_is_disabled_after_preview(self):
        ns=self.start_fixture();data=self.preview();self.card.material_run_data_input='Normal Flow'
        with self.assertRaisesRegex(ValueError,'Normal Flow'):
            ns['start_scanner_run']('PACK','ONCE',output_serial_boundary=data['boundary'],kanban_card='CARD',
                material_run_data={'schema_hash':data['schema_hash'],'values':data['values']})
        self.assertNotIn('CFG Kanban Operation Material Run',self.data)
        ns['_create_material_draws'].assert_not_called();ns['record'].assert_not_called()
