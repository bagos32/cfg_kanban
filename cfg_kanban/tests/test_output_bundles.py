"""Grouped pending output and exact-bin top-ups; no real ERP/database acceptance."""
import copy,json,sys,types,unittest
from unittest.mock import Mock,patch
from cfg_kanban.services import output_bundle_model as model
from cfg_kanban.tests.test_container_repacking import Row,functions
from cfg_kanban.tests import test_output_declarations as declarations_tests
DT=declarations_tests.DT
from cfg_kanban.tests import test_production_output_topups as topup_tests
HU=topup_tests.HU;CLAIM=topup_tests.CLAIM
from cfg_kanban.tests import test_finished_certificate_data as finished_tests


class BundleRules(unittest.TestCase):
    def choices(self):return [dict(name='P50',available_qty=50,material_run='R50'),dict(name='P25',available_qty=25,material_run='R25')]
    def test_two_tranches_make_one_75_bundle(self):
        p=model.plan(self.choices(),75);self.assertEqual([r['qty'] for r in p['sources']],[50,25]);self.assertEqual(p['remaining_compatible_qty'],0)
    def test_partial_tranche_leaves_exact_remainder(self):
        p=model.plan(self.choices(),45);self.assertEqual(p['sources'],[dict(source_progress='P50',material_run='R50',qty=45)]);self.assertEqual(p['remaining_compatible_qty'],30)
    def test_different_shared_expiries_require_explicit_group(self):
        rows=self.choices()
        for r,expiry in zip(rows,['2027-01-01','2027-02-01']):r['fields']=[dict(key='expiry',data_type='Date',target_field='expiry_date',value_scope='Shared Value',value=expiry)]
        self.assertTrue(model.plan(rows,20)['needs_group'])
        with self.assertRaises(ValueError):model.plan(rows,75)
        group=model.groups(rows)[1];self.assertEqual(model.plan(rows,20,group['key'])['sources'][0]['source_progress'],'P25')
    def test_per_report_boundaries_can_differ(self):
        rows=self.choices()
        for r,serial in zip(rows,['00001','00051']):r['fields']=[dict(key='serial',data_type='Data',value_scope='Per Report',reports=[dict(value=serial)])]
        self.assertEqual(len(model.plan(rows,75)['sources']),2)
    def test_nan_overallocation_duplicate_sources_and_wrong_total_are_refused(self):
        for qty in ('nan','inf',0,-1,76):
            with self.subTest(qty=qty),self.assertRaises(ValueError):model.plan(self.choices(),qty)
        for rows in [[dict(source_progress='P50',qty=51)],[dict(source_progress='P50',qty=20)]*2,[dict(source_progress='P50',qty=49)]]:
            with self.assertRaises(ValueError):model.validate_sources(self.choices(),rows,50)
    def test_legacy_and_appended_source_totals_are_counted_once(self):
        row=dict(qty=75,status='Declared',source_progress='P50',bundle_increments_json=json.dumps(dict(version=1,increments=[
            dict(qty=50,sources=[dict(source_progress='P50',qty=50)]),dict(qty=25,sources=[dict(source_progress='P25',qty=25)])])))
        self.assertEqual(model.used_quantities([row]),dict(P50=50,P25=25))
        row['status']='Cancelled';self.assertEqual(model.used_quantities([row]),{})
        self.assertEqual(model.used_quantities([dict(qty=25,status='Posted',source_progress='OLD')]),dict(OLD=25))


class PendingBundleWorkflow(unittest.TestCase):
    def setUp(self):
        self.h=declarations_tests.TestOutputDeclarations(methodName='runTest');self.h.setUp();self.addCleanup(self.h.doCleanups)
        h=self.h;h.order.qty=100;h.data['Work Order']['WO'].qty=100;h.jobs[0].total_completed_qty=100
        h.master.enable_certification_output_handoff=1;h.data[h.master.doctype][h.master.name].enable_certification_output_handoff=1
        for name,qty in [('P0',25),('P1',50),('P2',25)]:
            h.data.setdefault('CFG Kanban Operation Progress',{})[name]=Row(name=name,linked_job_card='JC',good_qty=qty,material_run='RUN-'+name,posting_datetime=name,cancelled=0)
            h.data.setdefault('CFG Kanban Operation Material Run',{})['RUN-'+name]=Row(name='RUN-'+name,status='Progress Posted',work_order='WO',progress=name)
        h.container('C','Production Output Container');h.container('D','Production Output Container')
    def declare(self,**kw):return self.h.declare(**kw)
    def test_screenshot_25_already_plus_50_and_25_uses_same_bin(self):
        first=self.declare(qty=25,source_progress='P0',container_code='B')
        plan=self.h.output.preview_output_bundle('STATION1','WO',75,'OS',destination_scan='B')
        self.assertEqual([r['qty'] for r in plan['sources']],[50,25])
        second=self.declare(qty=75,event_token='SECOND',tag_code=None,container_code='B',sources=plan['sources'])
        self.assertEqual(first['name'],second['name']);row=self.h.data[DT][first['name']]
        self.assertEqual(row.qty,100);self.assertEqual(len(self.h.data[DT]),1)
        self.assertEqual({r['source_progress']:r['qty'] for r in self.h.output.bundle_allocations(row)},dict(P0=25,P1=50,P2=25))
        self.assertEqual(row.status,'Declared');self.assertEqual(self.h.data[HU]['B'].movement_state,'Reserved')
        self.assertFalse(self.h.contents('B'))
    def test_45_from_50_then_5_plus_25_into_next_bin(self):
        self.declare(qty=25,source_progress='P0',container_code='B')
        p=self.h.output.preview_output_bundle('STATION1','WO',45,'OS')
        self.declare(qty=45,event_token='PART',tag_code=None,container_code='C',sources=p['sources'])
        info=self.h.output.station_output_context('STATION1','OS')['choices'][0]
        self.assertEqual(info['available_qty'],30);self.assertEqual([r['available_qty'] for r in info['progress_choices']],[5,25])
        p=self.h.output.preview_output_bundle('STATION1','WO',30,'OS')
        self.declare(qty=30,event_token='REST',tag_code=None,container_code='D',sources=p['sources'])
        self.assertEqual(sum(r.qty for r in self.h.data[DT].values()),100)
    def test_append_retry_preserves_original_delta_and_records_once(self):
        first=self.declare(qty=25,source_progress='P0',container_code='B')
        p=self.h.output.preview_output_bundle('STATION1','WO',50,'OS')
        request=dict(qty=50,event_token='ADD',tag_code=None,container_code='B',sources=p['sources'])
        self.declare(**request);before=len(self.h.events);again=self.declare(**request)
        self.assertTrue(again['duplicate']);self.assertEqual(again['qty'],50);self.assertEqual(again['bundle_qty'],75);self.assertEqual(before,len(self.h.events))
        old=self.declare(qty=25,source_progress='P0',container_code='B');self.assertEqual(old['qty'],25);self.assertEqual(self.h.data[DT][first['name']].qty,75)
    def test_bound_and_certification_claimed_bins_refuse_append(self):
        first=self.declare(qty=25,source_progress='P0',container_code='B');row=self.h.data[DT][first['name']]
        row.status='Bound to Draft';row.stock_entry='SE'
        with self.assertRaisesRegex(ValueError,'bound'):self.h.output.classify_output_identity('STATION1','WO','B','OS')
        row.status='Declared';row.stock_entry=None
        old=self.h.frappe.db.table_exists;self.h.frappe.db.table_exists=lambda dt:True if dt=='CFG Certificate Input' else old(dt)
        with patch.dict(sys.modules,{'cfg_kanban.services.certificate_inputs':types.SimpleNamespace(protect_declaration=Mock(side_effect=ValueError('reserved for certification')))}):
            with self.assertRaisesRegex(ValueError,'certification'):self.h.output.classify_output_identity('STATION1','WO','B','OS')
    def test_local_station_cannot_auto_allocate_another_workstations_reports(self):
        h=self.h;h.jobs.append(Row(name='FOREIGN-JOB',operation='Pack',operation_id='OP2',workstation='OTHER',total_completed_qty=50,docstatus=0,status='Work In Progress'))
        h.data['CFG Kanban Operation Progress']['FOREIGN']=Row(name='FOREIGN',linked_job_card='FOREIGN-JOB',good_qty=50,material_run='FOREIGN-RUN',cancelled=0)
        h.data['CFG Kanban Operation Material Run']['FOREIGN-RUN']=Row(name='FOREIGN-RUN',work_order='WO',progress='FOREIGN',status='Progress Posted')
        info=h.output.station_output_context('STATION1','OS')['choices'][0]
        self.assertNotIn('FOREIGN',{r['name'] for r in info['progress_choices']})
        h.data[h.master.doctype][h.master.name].output_packing_workstation='WS'
        info=h.output.station_output_context('STATION1','OS')['choices'][0]
        self.assertIn('FOREIGN',{r['name'] for r in info['progress_choices']})

    def test_later_tranche_reduction_blocks_certification_and_posting(self):
        p=self.h.output.preview_output_bundle('STATION1','WO',75,'OS')
        out=self.declare(qty=75,sources=p['sources'],container_code='B')
        self.h.data['CFG Kanban Operation Progress']['P1'].good_qty=1
        with self.assertRaisesRegex(ValueError,'reduced'):self.h.output.validate_bundle_sources(self.h.data[DT][out['name']],self.h.order)
    def test_one_trace_line_adopts_the_whole_physical_bundle(self):
        p=self.h.output.preview_output_bundle('STATION1','WO',75,'OS')
        out=self.declare(qty=75,sources=p['sources'],container_code='B')
        entry=self.h.make_entry();entry.items[0].qty=75;entry.items[0].transfer_qty=75
        self.h.data[entry.doctype][entry.name]['items'][0].qty=75;self.h.data[entry.doctype][entry.name]['items'][0].transfer_qty=75
        self.h.profile.kanban_role='Supervisor'
        self.h.output.adopt(entry.name,list(self.h.data[DT].values()),'OS','CARD')
        self.assertEqual(len(self.h.trace.lines),1);self.assertEqual(self.h.trace.lines[0].qty,75)


class ExistingBinTopup(unittest.TestCase):
    def setUp(self):
        self.h=topup_tests.ProductionOutputTopupTests(methodName='runTest');self.h.setUp();self.addCleanup(self.h.doCleanups);h=self.h
        h.data[HU]['BIN'].update(virtual_content=1,physical_container='MESH',work_order='WO')
        h.add(HU,'MESH',handling_unit_id='MESH',tag_kind='Reusable Container',reusable_container_role='Production Output Container',
            identity_state='Active',quality_state='Released',movement_state='Packed',inventory_company='CO',current_warehouse='FG',reserved_qty=0,current_qty=0)
        h.add('CFG Kanban Container Content','LOAD',container_handling_unit='MESH',content_handling_unit='BIN',state='Loaded',qty=40)
        ns=dict(frappe=h.frappe,cint=lambda v:int(v or 0),_=lambda v:v)
        actual=functions('services/container_contents.py',{'active_container_contents','production_output_content','validate_production_container_location'},ns)
        content=types.SimpleNamespace(**{k:v for k,v in actual.items() if callable(v)},assert_container_not_in_open_manifest=Mock(),assert_container_not_in_open_delivery=Mock(),unload_production_output_content=Mock())
        self.mods=patch.dict(sys.modules,{'cfg_kanban.services.container_contents':content});self.mods.start();self.addCleanup(self.mods.stop);self.content=content
        # Resolver in this fixture distinguishes permanent container versus stocked tag.
        original=h.output.resolve_logistics_scan
        resolver=lambda code:dict(identity_type='Handling Unit',name='MESH') if code=='MESH' else original(code)
        h.output.resolve_logistics_scan=resolver
        foundation=sys.modules['cfg_kanban.services.logistics_foundation'];foundation.resolve_logistics_scan=resolver
        h.add('CFG Kanban Operation Material Run','NOOP',status='Cancelled')
        operation=patch.dict(sys.modules,{'cfg_kanban.services.operation_hoppers':types.SimpleNamespace(assert_no_operation_fill=Mock())});operation.start();self.addCleanup(operation.stop)
    def declare(self):return self.h.output.declare_output('STATION','WO',5,'BUNDLE',container_code='MESH',operator_session_token='TOKEN')
    def test_current_fill_is_kept_and_added_only_after_native_receipt(self):
        p=self.h.output.classify_output_identity('STATION','WO','MESH','TOKEN');self.assertEqual(p['kind'],'bin');self.assertEqual(p['qty_before'],40)
        out=self.declare();self.assertEqual(self.h.data[HU]['BIN'].current_qty,40)
        with self.assertRaisesRegex(ValueError,'pending production top-ups'):self.h.topups.assert_identity_available('MESH')
        entry=self.h.make_receipt();self.h.submit(entry)
        self.assertEqual(self.h.data[HU]['BIN'].current_qty,45);self.assertEqual(self.h.data['CFG Kanban Container Content']['LOAD'].state,'Loaded')
        self.assertEqual(self.h.declarations[out['name']].handling_unit,'BIN');self.assertFalse(self.h.activation_attempts)
    def test_batch_controlled_bin_prefills_and_accepts_only_its_existing_batch(self):
        self.h.batched=True;self.h.add('Batch','B1',item='ITEM',expiry_date=None)
        self.h.data[HU]['BIN'].batch_no='B1'
        p=self.h.output.classify_output_identity('STATION','WO','MESH','TOKEN')
        self.assertEqual(p['batch_no'],'B1')
        self.h.output.declare_output('STATION','WO',5,'BATCH-BUNDLE',container_code='MESH',planned_batch='B1',operator_session_token='TOKEN')
        self.assertEqual(self.h.data[HU]['BIN'].current_qty,40)

    def test_wrong_wo_hold_reservation_and_moved_occupancy_are_refused(self):
        original=copy.deepcopy(self.h.data[HU]['BIN'])
        for field,value in [('work_order','OTHER'),('reserved_qty',1),('quality_state','Hold')]:
            self.h.data[HU]['BIN'].update(original);self.h.data[HU]['BIN'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.declare()
        self.assertFalse(self.h.declarations)
    def test_reversal_removes_only_increment_and_keeps_existing_fill_loaded(self):
        self.declare();entry=self.h.make_receipt();self.h.submit(entry);entry.docstatus=2;self.h.data[entry.doctype][entry.name].docstatus=2;self.h.trace_service.reverse_stock_entry_trace(entry);self.h.output.reverse_receipt(entry)
        self.assertEqual(self.h.data[HU]['BIN'].current_qty,40);self.assertEqual(self.h.data['CFG Kanban Container Content']['LOAD'].state,'Loaded')
        self.content.unload_production_output_content.assert_not_called()


class BundleInheritedFields(unittest.TestCase):
    def setUp(self):
        self.h=finished_tests.FinishedServiceTests(methodName='runTest');self.h.setUp();self.addCleanup(self.h.doCleanups)
    def test_several_report_snapshots_publish_one_expiry_with_all_provenance(self):
        h=self.h;h.make_progress('P1',50);h.make_progress('P2',25)
        cycle=h.h.doc('CFG Kanban Cycle','PROD-CYCLE')
        data=h.service.bundle_snapshot(h.h.order,cycle,[dict(source_progress='P1',qty=50),dict(source_progress='P2',qty=25)])
        self.assertEqual(data['qty'],75);self.assertEqual(len(data['sources']),2);self.assertEqual(h.service.summary(data)['expiry_date'],'2027-06-30')
    def test_one_native_output_gets_all_tranche_proofs_without_duplicate_stock(self):
        h=self.h;h.make_progress('P1',50);h.make_progress('P2',25)
        out=h.h.output.declare_output('STATION','WO',75,'COMBINED',tag_code='NEW',operator_session_token='TOKEN',
            sources=[dict(source_progress='P1',qty=50),dict(source_progress='P2',qty=25)])
        entry=h.h.make_receipt();h.submit(entry)
        line=next(r for r in h.h.get_trace(entry.name).lines if r.direction=='Output')
        unit=h.h.doc(HU,line.handling_unit);data=h.service.tag_data(unit)
        self.assertEqual(unit.current_qty,75);self.assertEqual(unit.expiry_date,'2027-06-30')
        self.assertEqual([r['qty'] for r in data['evidence'][0]['source_allocations']],[50,25])
        self.assertEqual(h.h.declarations[out['name']].status,'Posted')
        h.h.feedback(entry);self.assertEqual(h.h.data[HU][unit.name].current_qty,75)

    def test_certification_binds_the_exact_multi_report_bundle_after_manufacture(self):
        h=self.h;h.make_progress('P1',50);h.make_progress('P2',25)
        h.h.data['CFG Kanban Master']['PROD'].enable_certification_output_handoff=1
        h.h.output.declare_output('STATION','WO',75,'EARLY',tag_code='NEW',operator_session_token='TOKEN',
            sources=[dict(source_progress='P1',qty=50),dict(source_progress='P2',qty=25)])
        old_tables=h.h.frappe.db.table_exists
        h.h.frappe.db.table_exists=lambda dt:True if dt=='CFG Certificate Input' else old_tables(dt)
        h.h.subject.start_inputs(h.h.run,h.h.doc('CFG Kanban Master','CERT'),[dict(scan_value='NEW',qty=75)],'CERT-BUNDLE',h.h.profile,h.h.session)
        self.assertEqual(next(iter(h.h.data['CFG Certificate Input'].values())).status,'Pending ERP')
        entry=h.h.make_receipt();h.submit(entry)
        claim=next(iter(h.h.data['CFG Certificate Input'].values()))
        self.assertEqual(claim.status,'Reserved');self.assertEqual(claim.qty,75)
        self.assertEqual(h.h.data[HU][claim.bound_handling_unit].current_qty,75)

    def test_different_reported_expiries_cannot_be_pooled(self):
        h=self.h;h.make_progress('P1',50)
        h.stock('BAG2',1000,item_code='BAG',stock_uom='Nos',process_certificate_set='PRINT-SET',inventory_company='CO',current_warehouse='RM')
        h.make_progress('P2',25,'BAG2',printed_expiry='2027-07-31')
        with self.assertRaisesRegex(ValueError,'differ|separate'):
            h.service.bundle_snapshot(h.h.order,h.h.doc('CFG Kanban Cycle','PROD-CYCLE'),[dict(source_progress='P1',qty=50),dict(source_progress='P2',qty=25)])


if __name__=='__main__':unittest.main()
