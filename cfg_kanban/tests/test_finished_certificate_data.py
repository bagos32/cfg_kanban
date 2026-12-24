"""Real service/trace/feedback functions against controlled offline ERP doubles.

These verify data/quantity ownership; site transactions and physical scanners are
separate acceptance checks documented in TEST_FINISHED_CERTIFICATE_DATA.md.
"""
import copy
from datetime import date, datetime
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

from cfg_kanban.services import certificate_data_model as typed
from cfg_kanban.services import finished_certificate_model as model
from cfg_kanban.tests import test_production_output_topups as topup_tests
HU, DECL, LINE = topup_tests.HU, topup_tests.DECL, topup_tests.LINE
from cfg_kanban.tests.test_certificate_inputs import Row

ROOT = Path(__file__).resolve().parents[1]


class FinishedModelTests(unittest.TestCase):
    def field(self, value='2027-06-30', **values):
        return dict(key='PRINT:printed_expiry', field_key='printed_expiry', label='Printed Expiry',
            data_type='Date', value_scope='Shared Value', target_field='expiry_date', value=value, **values)

    def reference(self, name='D1'):
        return dict(declaration=name, stock_entry='SE', received_qty=100, evidence_hash=name)

    def test_snapshot_tampering_is_rejected(self):
        data=model.seal(dict(version=1, fields=[self.field()], evidence=[]))
        self.assertEqual(model.checked(data),data)
        data['fields'][0]['value']='2029-01-01'
        with self.assertRaisesRegex(ValueError,'invalid'):model.checked(data)

    def test_equal_fields_append_exactly_one_increment_on_retry(self):
        a=model.combine(None,[self.field()],self.reference())
        self.assertEqual(model.combine(a,[self.field()],self.reference()),a)
        b=model.combine(a,[self.field()],self.reference('D2'))
        self.assertEqual(len(b['evidence']),2)
        with self.assertRaisesRegex(ValueError,'retry differs'):
            model.combine(b,[self.field()],{**self.reference(),'received_qty':99})

    def test_missing_or_conflicting_shared_field_requires_separate_tag(self):
        a=model.combine(None,[self.field()],self.reference())
        for fields in ([],[self.field('2027-07-31')]):
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError,'separate output tag'):
                model.combine(a,fields,self.reference('D2'))

    def test_report_values_retain_serial_zeros_and_never_become_scalar_ranges(self):
        a=dict(key='PRINT:first_output_serial',field_key='first_output_serial',label='First serial',data_type='Data',
            value_scope='Per Report',target_field='certificate_data',reports=[dict(value='00001',certificate_progress='P1')])
        b={**a,'reports':[dict(value='00101',certificate_progress='P2')]}
        data=model.combine(model.combine(None,[a],self.reference()),[b],self.reference('D2'))
        self.assertEqual({r['value'] for r in data['fields'][0]['reports']},{'00001','00101'})
        self.assertNotIn('value',data['fields'][0])

    def test_two_consumed_components_cannot_overwrite_one_shared_field(self):
        a={**self.field(), 'source_proofs':[{'draw':'A'}]}
        b={**self.field('2027-07-31'), 'source_proofs':[{'draw':'B'}]}
        with self.assertRaisesRegex(ValueError,'values differ'):model.coalesce([a,b])
        b['value']=a['value']
        self.assertEqual(len(model.coalesce([a,b])[0]['source_proofs']),2)


class FinishedServiceTests(unittest.TestCase):
    def setUp(self):
        self.h=topup_tests.ProductionOutputTopupTests(methodName='runTest')
        self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.f=self.h.frappe
        utils=sys.modules['frappe.utils']
        utils.get_datetime=lambda value:datetime.fromisoformat(str(value))
        utils.getdate=lambda value:date.fromisoformat(str(value)[:10])
        utils.today=lambda:'2026-12-24'
        self.f.throw=lambda message,*a,**kw:(_ for _ in ()).throw(ValueError(message))
        self.f.get_list=self.f.get_all
        self.f.PermissionError=ValueError
        self.mods={}
        def load(name,file):
            spec=importlib.util.spec_from_file_location(name,ROOT/'services'/file)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
        self.capture=load('finished_capture_test','certificate_data.py')
        import cfg_kanban.services as services
        self.capture_patch=patch.object(services,'certificate_data',self.capture,create=True)
        self.capture_patch.start();self.addCleanup(self.capture_patch.stop)
        module_patch=patch.dict(sys.modules,{'cfg_kanban.services.certificate_data':self.capture})
        module_patch.start();self.addCleanup(module_patch.stop)
        self.bindings=load('finished_bindings_test','certificate_bindings.py')
        self.mods['cfg_kanban.services.certificate_bindings']=self.bindings
        extra=patch.dict(sys.modules,self.mods);extra.start();self.addCleanup(extra.stop)
        self.service=load('finished_data_test','finished_certificate_data.py')
        patcher=patch.dict(sys.modules,{'cfg_kanban.services.finished_certificate_data':self.service,
            'cfg_kanban.services.adhoc_tasks':types.SimpleNamespace(company_allowed=lambda profile,company:company=='CO')})
        patcher.start();self.addCleanup(patcher.stop)
        self.values=dict(printed_expiry='2027-06-30',label_code='001234',bundle_count=5,measurement=1.25)
        definitions=[dict(field_key=key,label=key.replace('_',' ').title(),data_type=kind,scan_identifier='F'+str(index),
            decimal_places=2,value_scope='Shared Value') for index,(key,kind) in enumerate(
                [('printed_expiry','Date'),('label_code','Data'),('bundle_count','Integer'),('measurement','Float')])]
        self.definitions=typed.definitions(definitions)
        self.saved_rules=[dict(input_item='BAG',operation='Pack',certificate_type='PRINT-R001',revision=1,
            source_field=field['field_key'],data_type=field['data_type'],value_scope=field['value_scope'],
            target_context='Finished Stock Tag',target_field='expiry_date' if field['field_key']=='printed_expiry' else 'certificate_data',
            binding_mode='Automatic',required=True,multiple_source_policy='Require Matching Values',capture_field=field)
            for field in self.definitions]
        self.save_policy()
        self.h.data.setdefault('CFG Kanban Operation Material Draw',{})
        self.h.data.setdefault('CFG Kanban Operation Material Run',{})
        self.h.data.setdefault('CFG Kanban Operation Progress',{})
        self.source=self.stock('BAG-TAG',1000,item_code='BAG',stock_uom='Nos',process_certificate_set='PRINT-SET',
            inventory_company='CO',current_warehouse='RM')
        self.source.name='BAG-TAG'
        self.printing={}
        self.set_printing('BAG-TAG')
        self.reader=types.SimpleNamespace(certificate_output_evidence=lambda hu,*args:copy.deepcopy(self.printing.get(hu,[])))
        reader_patch=patch.dict(sys.modules,{'cfg_kanban.services.certificate_output_evidence':self.reader})
        reader_patch.start();self.addCleanup(reader_patch.stop)
        sql=self.f.db.sql
        def locked(query,args=None,as_dict=False):
            if 'tabCFG Process Certificate`' in query:
                return [Row(name=name,status=self.proof_status,valid_until=None) for name in args]
            return sql(query,args,as_dict)
        self.f.db.sql=locked;self.proof_status='Active'
        self.h.data[HU]['BIN'].update(expiry_date=None)
        self.make_progress('P1',100)
        self.h.jobs[0].total_completed_qty=1000
        self.h.jobs[0].status='Completed'
        self.h._original_snapshot=self.h.identity.identity_snapshot
        self.h.identity.identity_snapshot=lambda unit:{**self.h._original_snapshot(unit),
            **({'inherited_certificate_data_json':unit.get('inherited_certificate_data_json')} if unit.get('inherited_certificate_data_json') else {})}

    def stock(self,name,qty,**values):
        self.h.stock(name,qty)
        self.h.data[HU][name].update(values)
        return self.h.doc(HU,name)

    def save_policy(self):
        data=dict(version=1,master='PROD',master_revision=1,company='CO',output_item='ITEM',rules=copy.deepcopy(self.saved_rules))
        data['snapshot_hash']=typed.signature(data)
        self.h.data['CFG Kanban Cycle']['PROD-CYCLE'].update(company='CO',certificate_bindings_json=json.dumps(data))

    def set_printing(self, hu, **values):
        captured={**self.values,**values}
        self.printing[hu]=[dict(certificate_process_run='PRINT-RUN',repack_stock_entry='PRINT-REPACK',
            certificate_types=['PRINT-R001'],certificate_provenance=[dict(name='PROOF',status='Active')],
            printed_expiry=captured['printed_expiry'],progress=[dict(name='PRINT-PROGRESS',
                certificate_data_json=json.dumps(dict(schema_hash='CAPTURE',values=captured)),
                printed_expiry=captured['printed_expiry'])])]

    def make_progress(self,name,qty,hu='BAG-TAG',**values):
        if values:self.set_printing(hu,**values)
        run=self.h.add('CFG Kanban Operation Material Run','RUN-'+name,work_order='WO',status='Open')
        execution=Row(name='EXEC-'+name,operation='Pack')
        draw=self.h.add('CFG Kanban Operation Material Draw','DRAW-'+name,source_handling_unit=hu,
            material_run=run.name,process_execution=execution.name,work_order='WO',operation='Pack',item_code='BAG',
            stock_uom='Nos',used_qty=0,status='Open',material_rotation_evidence=json.dumps(dict(certificate_source={
                'handling_unit':hu,'company':'CO','item_code':'BAG','stock_uom':'Nos','certificate_set':'PRINT-SET','batch_no':None})))
        payload=self.service.progress_snapshot(execution,run,[dict(draw=draw.name,qty=qty)],qty,qty)
        self.h.data[draw.doctype][draw.name].update(used_qty=qty,status='Used')
        self.h.data[run.doctype][run.name].update(progress=name,status='Progress Posted')
        return self.h.add('CFG Kanban Operation Progress',name,process_execution=execution.name,material_run=run.name,
            good_qty=qty,processed_qty=qty,cancelled=0,linked_job_card='JC',operator='EMP',posting_datetime='2026-12-24',
            material_consumption_json=payload)

    def declare(self,qty=100,tag='NEW',progress='P1',token='D1',container=None):
        return self.h.output.declare_output('STATION','WO',qty,token,tag_code=tag,container_code=container,
            source_progress=progress,operator_session_token='TOKEN')

    def submit(self,entry):
        self.service.validate_receipt(entry)
        self.h.submit(entry)

    def posted(self,tag='NEW'):
        self.declare(tag=tag);entry=self.h.make_receipt();self.submit(entry)
        line=next(row for row in self.h.data[LINE].values() if row.direction=='Output')
        return entry,self.h.doc(HU,line.handling_unit)

    def test_non_batch_manufacture_activates_exact_fields_and_expiry_only_after_submit(self):
        self.declare()
        declaration=next(iter(self.h.declarations.values()))
        self.assertEqual(declaration.status,'Declared');self.assertNotIn('NEW',self.h.data[HU])
        entry=self.h.make_receipt();self.assertEqual(entry.docstatus,0)
        self.assertNotIn('NEW',self.h.data[HU]);self.assertFalse(self.h.batched)
        self.submit(entry)
        unit=self.h.doc(HU,'NEW')
        self.assertEqual(unit.expiry_date,'2027-06-30');self.assertEqual(unit.current_qty,100)
        self.assertIsNone(unit.batch_no)
        fields={r['field_key']:r['value'] for r in self.service.tag_data(unit)['fields']}
        self.assertEqual(fields,self.values)
        self.assertEqual(self.service.scan_summary(unit)['expiry_date'],'2027-06-30')

    def test_retry_callbacks_do_not_duplicate_quantity_or_binding(self):
        entry,unit=self.posted();before=copy.deepcopy(self.h.data[HU][unit.name])
        self.h.feedback(entry)
        self.assertEqual(self.h.data[HU][unit.name],before)
        self.assertEqual(len(self.service.tag_data(unit)['evidence']),1)

    def test_multiple_source_tags_equal_values_keep_exact_draw_quantities(self):
        self.stock('BAG-2',1000,item_code='BAG',stock_uom='Nos',inventory_company='CO')
        self.set_printing('BAG-2');self.make_progress('P2',40,hu='BAG-2')
        # Two declarations can use equal-value sources without multiplying their usage.
        self.declare(qty=40,progress='P2',tag='NEW-2')
        row=next(iter(self.h.declarations.values()))
        data=self.service._checked(row.output_certificate_data_json)
        self.assertEqual(data['fields'][0]['source_proofs'][0]['source_draw_qty'],40)

    def test_one_progress_can_supply_two_tags_without_consuming_source_twice(self):
        self.declare(qty=50,tag='HALF-A')
        self.declare(qty=50,tag='HALF-B',token='D2')
        with self.assertRaisesRegex(ValueError,'requested undeclared quantity'):
            self.declare(qty=1,tag='EXCESS',token='D3')
        entry=self.h.make_receipt();self.submit(entry)
        self.assertEqual([self.h.data[HU][tag].current_qty for tag in ('HALF-A','HALF-B')],[50,50])
        self.assertEqual(self.h.data['CFG Kanban Operation Material Draw']['DRAW-P1'].used_qty,100)

    def test_two_topup_declarations_publish_only_after_all_identity_checks(self):
        _entry,unit=self.posted();self.make_progress('P2',100)
        self.declare(qty=50,tag=unit.handling_unit_id,progress='P2',token='D2')
        self.declare(qty=50,tag=unit.handling_unit_id,progress='P2',token='D3')
        entry=self.h.make_receipt('SE2');self.submit(entry)
        updated=self.h.doc(HU,unit.name)
        self.assertEqual(updated.current_qty,200)
        self.assertEqual(len(self.service.tag_data(updated)['evidence']),3)

    def test_changed_source_fields_missing_required_and_expired_data_are_refused(self):
        self.set_printing('BAG-TAG',label_code='DIFFERENT')
        with self.assertRaisesRegex(ValueError,'changed after Progress'):self.declare()
        self.set_printing('BAG-TAG',printed_expiry='2020-01-01')
        with self.assertRaisesRegex(ValueError,'has passed'):self.make_progress('EXPIRED',100)
        self.set_printing('BAG-TAG');self.printing['BAG-TAG'][0]['progress'][0]['certificate_data_json']=json.dumps({'values':{}})
        with self.assertRaisesRegex(ValueError,'required certificate field'):self.make_progress('MISSING',100)

    def test_unused_source_does_not_influence_output_and_reduced_usage_is_rejected(self):
        self.stock('UNUSED',1000,item_code='BAG',stock_uom='Nos',inventory_company='CO')
        self.set_printing('UNUSED',printed_expiry='2028-01-01')
        self.declare(qty=50)
        data=self.service._checked(next(iter(self.h.declarations.values())).output_certificate_data_json)
        self.assertEqual(self.service.summary(data)['expiry_date'],'2027-06-30')
        self.h.data['CFG Kanban Operation Material Draw']['DRAW-P1'].used_qty=0
        with self.assertRaisesRegex(ValueError,'consumed packaging evidence'):self.declare(qty=50,tag='OTHER',token='D2')

    def test_exact_progress_required_and_cannot_exceed_its_good_quantity(self):
        with self.assertRaisesRegex(ValueError,'exact final Production Progress'):
            self.declare(progress=None)
        with self.assertRaisesRegex(ValueError,'requested undeclared quantity'):
            self.declare(qty=101)

    def test_one_work_order_has_separate_different_expiry_output_tags(self):
        self.declare(tag='JUNE')
        self.stock('JULY-BAG',1000,item_code='BAG',stock_uom='Nos',inventory_company='CO')
        self.set_printing('JULY-BAG',printed_expiry='2027-07-31')
        self.make_progress('P2',100,hu='JULY-BAG')
        self.declare(tag='JULY',progress='P2',token='D2')
        entry=self.h.make_receipt();self.submit(entry)
        self.assertEqual(self.h.data[HU]['JUNE'].expiry_date,'2027-06-30')
        self.assertEqual(self.h.data[HU]['JULY'].expiry_date,'2027-07-31')
        self.assertEqual(sum(self.h.data[HU][tag].current_qty for tag in ('JUNE','JULY')),200)

    def test_same_tag_topup_matching_values_retains_identity_and_each_increment(self):
        _entry,unit=self.posted()
        self.make_progress('P2',100)
        self.declare(tag=unit.handling_unit_id,progress='P2',token='D2')
        second=self.h.make_receipt('SE2');self.submit(second)
        unit=self.h.doc(HU,unit.name)
        self.assertEqual(unit.current_qty,200);self.assertEqual(unit.expiry_date,'2027-06-30')
        self.assertEqual(unit.origin_reference_name,'SE')
        self.assertEqual(len(self.service.tag_data(unit)['evidence']),2)

    def test_conflicting_topup_does_not_change_old_quantity_or_evidence(self):
        _entry,unit=self.posted();before=copy.deepcopy(self.h.data[HU][unit.name])
        self.make_progress('P2',100,label_code='CHANGED')
        with self.assertRaisesRegex(ValueError,'separate output tag'):
            self.declare(tag=unit.handling_unit_id,progress='P2',token='D2')
        self.assertEqual(self.h.data[HU][unit.name],before)

    def test_native_submission_rejects_source_revocation_and_missing_declaration_link(self):
        self.declare();entry=self.h.make_receipt()
        self.proof_status='Revoked'
        with self.assertRaisesRegex(ValueError,'revoked'):self.service.validate_receipt(entry)
        self.proof_status='Active'
        trace=self.h.get_trace(entry.name)
        next(row for row in trace.lines if row.direction=='Output').output_declaration=None
        trace.save()
        with self.assertRaisesRegex(ValueError,'exact output trace'):self.service.validate_receipt(entry)

    def test_operator_verification_is_checked_on_server(self):
        self.saved_rules[0]['binding_mode']='Operator Verification';self.save_policy();self.make_progress('P1',100)
        self.declare();cycle=self.h.doc('CFG Kanban Cycle','PROD-CYCLE')
        rows=list(self.h.declarations.values())
        with self.assertRaisesRegex(ValueError,'Operator Verification'):
            self.service.receipt_review(self.h.order,cycle,rows)
        self.assertEqual(len(self.service.receipt_review(self.h.order,cycle,rows,verified=True)),1)

    def test_legacy_cycles_do_not_acquire_new_master_bindings(self):
        self.h.data['CFG Kanban Cycle']['PROD-CYCLE'].certificate_bindings_json=None
        self.assertEqual(self.service.order_rules(self.h.order),[])

    def test_readonly_native_reference_enforces_document_permission(self):
        self.declare();entry=self.h.make_receipt()
        original=self.f.get_doc
        def denied(dt,name):
            doc=original(dt,name)
            object.__setattr__(doc,'check_permission',lambda action:(_ for _ in ()).throw(ValueError('No native Read')))
            return doc
        self.f.get_doc=denied
        with self.assertRaisesRegex(ValueError,'No native Read'):
            self.service.get_finished_output_data(stock_entry=entry.name)

    def test_scan_current_fill_uses_occupancy_data_not_a_permanent_container_date(self):
        _entry,unit=self.posted()
        container=Row(name='MESH',tag_kind='Reusable Container',reusable_container_role='Production Output Container')
        module=types.SimpleNamespace(production_output_content=lambda *a,**k:(container,unit,None),validate_production_container_location=lambda *a:None)
        with patch.dict(sys.modules,{'cfg_kanban.services.container_contents':module}):
            self.assertEqual(self.service.scan_summary(container)['expiry_date'],'2027-06-30')
            module.production_output_content=lambda *a,**k:(container,None,None)
            self.assertIsNone(self.service.scan_summary(container)['expiry_date'])

    def test_certification_preserves_fields_and_rejects_mixed_unknown_sources(self):
        _entry,unit=self.posted()
        self.assertEqual(self.service.certified_sources([unit])['inherited_expiry_date'],'2027-06-30')
        unknown=Row(name='UNTAGGED-METADATA',expiry_date=None)
        with self.assertRaisesRegex(ValueError,'unproven manufacturing fields'):
            self.service.certified_sources([unit,unknown])

    def test_provisional_certification_checks_proposed_cohorts_without_releasing_stock(self):
        first=self.declare(tag='JUNE')['name']
        self.stock('JULY-BAG',1000,item_code='BAG',stock_uom='Nos',inventory_company='CO')
        self.set_printing('JULY-BAG',printed_expiry='2027-07-31');self.make_progress('P2',100,hu='JULY-BAG')
        second=self.declare(tag='JULY',progress='P2',token='D2')['name']
        claims=[Row(name='I1',bound_handling_unit=None,source_declaration=first),Row(name='I2',bound_handling_unit=None,source_declaration=second)]
        allocations=[dict(input='I1',output_group='G',good_qty=50),dict(input='I2',output_group='G',good_qty=50)]
        inputs=types.SimpleNamespace(inputs=lambda run:claims,progress_allocations=lambda run:allocations)
        with patch.dict(sys.modules,{'cfg_kanban.services.certificate_inputs':inputs}):
            with self.assertRaisesRegex(ValueError,'separate output tag'):
                self.service.certificate_group_data(Row(name='CERT'),Row(name='G'))
            allocations.pop()
            self.assertIsNone(self.service.certificate_group_data(Row(name='CERT'),Row(name='G')))
        self.assertFalse(any(row.get('handling_unit') for row in self.h.declarations.values()))

    def test_topup_reversal_restores_previous_quantity_and_data_references(self):
        _entry,unit=self.posted();before=unit.get('inherited_certificate_data_json')
        self.make_progress('P2',100)
        self.declare(tag=unit.handling_unit_id,progress='P2',token='D2')
        second=self.h.make_receipt('SE2');self.submit(second)
        self.h.topups.protect_receipt_cancellation(second)
        second.db_set('docstatus',2)
        self.h.trace_service.reverse_stock_entry_trace(second);self.h.output.reverse_receipt(second)
        restored=self.h.doc(HU,unit.name)
        self.assertEqual(restored.current_qty,100)
        self.assertEqual(restored.get('inherited_certificate_data_json'),before)

    def test_wrong_company_and_schema_change_cannot_rebind_a_declaration(self):
        self.h.data['CFG Kanban Operation Material Draw']['DRAW-P1'].material_rotation_evidence=json.dumps({
            'certificate_source':{'handling_unit':'BAG-TAG','company':'OTHER','item_code':'BAG','stock_uom':'Nos'}})
        with self.assertRaisesRegex(ValueError,'consumed packaging evidence'):self.declare()

    def test_declared_output_still_requires_completed_job_cards_before_posting(self):
        self.declare();entry=self.h.make_receipt();self.h.jobs[0].status='Work In Progress'
        with self.assertRaisesRegex(ValueError,'Complete all Job Cards'):self.h.output.validate_receipt(entry)
        self.assertEqual(entry.docstatus,0)

    def test_document_flags_cannot_forge_inherited_data_activation(self):
        data=self.service.declaration_snapshot(self.h.order,self.h.doc('CFG Kanban Cycle','PROD-CYCLE'),'P1',100)
        payload=model.combine(None,self.service.projection(data),dict(declaration='FORGED',stock_entry='SE',received_qty=100))
        unit=Row(name='FORGED',flags=Row(controlled_finished_certificate_data=True),
            inherited_certificate_data_json=json.dumps(payload))
        with self.assertRaisesRegex(ValueError,'controlled output activation'):self.service.validate_new_tag(unit)
        with self.service.activation():self.service.validate_new_tag(unit)
        self.assertFalse(self.service.ACTIVATION.get())

    def test_single_report_correction_appends_audit_without_rewriting_original_evidence(self):
        progress=self.h.doc('CFG Kanban Operation Progress','P1')
        original=progress.material_consumption_json
        draw=self.h.doc('CFG Kanban Operation Material Draw','DRAW-P1')
        prepared=self.service.prepare_use_correction(draw,90)
        self.h.data[draw.doctype][draw.name].used_qty=90
        event=self.h.add('CFG Kanban Event','CORRECTION',event_type='Actual Material Use Corrected',work_order='WO',
            reference_name=draw.name,payload_json=json.dumps(dict(target='DRAW:'+draw.name,before=100,after=90)))
        self.service.finish_use_correction(prepared,event)
        self.assertEqual(self.h.data[progress.doctype]['P1'].material_consumption_json,original)
        self.declare()
        data=self.service._checked(next(iter(self.h.declarations.values())).output_certificate_data_json)
        self.assertEqual(data['fields'][0]['source_proofs'][0]['source_draw_qty'],90)

    def test_correction_requires_cancelling_dependent_declarations_and_never_guesses_carried_report_allocation(self):
        self.declare()
        draw=self.h.doc('CFG Kanban Operation Material Draw','DRAW-P1')
        with self.assertRaisesRegex(ValueError,'Cancel dependent'):
            self.service.prepare_use_correction(draw,90)
        for row in self.h.declarations.values():row.status='Cancelled'
        previous=self.h.doc('CFG Kanban Operation Progress','P1')
        self.h.add(previous.doctype,'P2',process_execution=previous.process_execution,cancelled=0,
            material_consumption_json=previous.material_consumption_json)
        with self.assertRaisesRegex(ValueError,'several inherited-data Progress'):
            self.service.prepare_use_correction(draw,90)
        self.assertEqual(self.h.data[draw.doctype][draw.name].used_qty,100)

    def test_mixed_printed_dates_in_one_report_are_rejected_before_progress_is_saved(self):
        self.stock('JULY-BAG',1000,item_code='BAG',stock_uom='Nos',inventory_company='CO')
        self.set_printing('JULY-BAG',printed_expiry='2027-07-31')
        self.make_progress('P2',100,hu='JULY-BAG')
        self.h.data['CFG Kanban Operation Material Draw']['DRAW-P2'].process_execution='EXEC-P1'
        run=self.h.doc('CFG Kanban Operation Material Run','RUN-P1')
        with self.assertRaisesRegex(ValueError,'values differ'):
            self.service.progress_snapshot(Row(name='EXEC-P1',operation='Pack'),run,
                [dict(draw='DRAW-P1',qty=50),dict(draw='DRAW-P2',qty=50)],100,100)

    def test_new_container_fill_receives_data_without_changing_permanent_qr(self):
        self.stock('MESH',0,tag_kind='Reusable Container',reusable_container_role='Production Output Container',
            identity_state='Active',quality_state='Released',movement_state='Empty')
        live={'fill':None}
        def load(container,fill,**kwargs):
            live['fill']=fill
        contents=types.SimpleNamespace(production_output_content=lambda name,**kwargs:(self.h.doc(HU,name),live['fill'],None),
            assert_container_not_in_open_delivery=lambda *a:None,assert_container_not_in_open_manifest=lambda *a:None,
            load_production_output_content=load,validate_production_container_location=lambda *a:None)
        with patch.dict(sys.modules,{'cfg_kanban.services.container_contents':contents}):
            self.declare(tag=None,container='MESH')
            entry=self.h.make_receipt();self.submit(entry)
            first=live['fill'];self.assertTrue(first.virtual_content)
            self.assertEqual(first.expiry_date,'2027-06-30')
            self.assertEqual(self.service.scan_summary(self.h.doc(HU,'MESH'))['expiry_date'],'2027-06-30')
            self.assertIsNone(self.h.data[HU]['MESH'].get('inherited_certificate_data_json'))
            live['fill']=None;self.h.data[HU]['MESH'].movement_state='Empty'
            self.h.data[HU][first.name].update(current_qty=0,available_qty=0,identity_state='Empty')
            self.stock('JULY-BAG',1000,item_code='BAG',stock_uom='Nos',inventory_company='CO')
            self.set_printing('JULY-BAG',printed_expiry='2027-07-31');self.make_progress('P2',100,hu='JULY-BAG')
            self.declare(tag=None,container='MESH',progress='P2',token='D2')
            second=self.h.make_receipt('SE2');self.submit(second)
            self.assertNotEqual(live['fill'].name,first.name)
            self.assertEqual(live['fill'].expiry_date,'2027-07-31')
            self.assertEqual(self.h.data[HU][first.name].expiry_date,'2027-06-30')
