"""Same-WO pending tag regressions with real report/finish/worker services.

ERP controllers/stock are an explicit adapter boundary. SQLite executes actual
new read predicates; thread locks model identity serialization, not MariaDB.
"""
import ast
import copy
import json
import sqlite3
import sys
import threading
import types
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from cfg_kanban.tests import test_certificate_deferred as deferred_tests
from cfg_kanban.tests.test_certificate_inputs import ROOT, RUN, INPUT, OUTPUT, HU, Row

POOL = 'CFG Certificate Output Pool'


class PendingPoolTests(deferred_tests.DeferredTests):
    def setUp(self):
        super().setUp()
        self.data[POOL] = {}
        self.data['Work Order']['WO'].update(company='CO',production_item='ITEM')
        # Real tag eligibility guard and a stock identity boundary identical to
        # the existing top-up fixture. No permissive mock of pool compatibility.
        node = next(n for n in ast.parse((ROOT/'services/certificate_process.py').read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == '_validate_pending_unused_output_tag')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'certificate_process.py','exec'),self.process.__dict__)
        def resolve(code):
            name = 'OUT' if code == 'OUT-UUID' else code
            if name in self.data[HU]:
                return dict(identity_type='Handling Unit',name=name,visible_code=name)
            return dict(identity_type='Registered Tag Identity',name=name,visible_code=name,
                        state='Unused',tag_role='Main',issued_company='CO')
        self.process.resolve_logistics_scan=resolve
        self.modules['cfg_kanban.services.output_declarations'].canonical_output_code=lambda code:resolve(code)['visible_code']
        self.add('CFG Process Certificate Set','RESULT',members=[Row(certificate_type='CERT',revision_snapshot=1)])
        self.add('CFG Process Certificate Type','CERT',merge_policy='Allow Merge')
        self.snapshot=lambda unit:{key:unit.get(key) for key in ('name','item_code','stock_uom','inventory_company',
            'current_warehouse','batch_no','process_certificate_set','expiry_date','origin_reference_name','inherited_certificate_data_json')}
        identity=types.SimpleNamespace(identity_snapshot=self.snapshot,_expiry=lambda row:str(row.get('expiry_date') or '')[:10],
            certificate_requirement_covered=Mock(return_value=True))
        module_patch=patch.dict(sys.modules,{'cfg_kanban.services.logistics_stock_identity':identity})
        module_patch.start();self.addCleanup(module_patch.stop)
        # Execute pool SQL predicates in SQLite rather than copying the service
        # predicates into a fixture. Keep row locks in the original harness.
        db=sqlite3.connect(':memory:',check_same_thread=False);db.row_factory=sqlite3.Row
        self.addCleanup(db.close);original=self.frappe.db.sql
        def sql(query,args=None,as_dict=False):
            if 'where name=%s for update' in query:
                return original(query,args,as_dict=as_dict)
            is_pool='`tab'+POOL+'`' in query
            is_member='`tab'+OUTPUT+'`' in query and ('where tag_code=%s' in query or 'or output_pool=%s' in query)
            if is_pool or is_member:
                self.assertTrue(query.endswith('for update'))
                table=POOL if is_pool else OUTPUT
                metadata=json.loads((ROOT/'cfg_kanban/doctype'/table.lower().replace(' ','_')/(table.lower().replace(' ','_')+'.json')).read_text())
                columns=['name','creation',*[f['fieldname'] for f in metadata['fields']]]
                with self.guard:
                    db.execute('drop table if exists `tab'+table+'`')
                    db.execute('create table `tab'+table+'` ('+','.join('`'+c+'`' for c in columns)+')')
                    for row in self.data[table].values():
                        db.execute('insert into `tab'+table+'` values ('+','.join('?' for _ in columns)+')',tuple(row.get(c) for c in columns))
                    params=args if isinstance(args,tuple) else (args,)
                    rows=[Row(dict(row)) for row in db.execute(query.removesuffix(' for update').replace('%s','?'),params)]
                return rows
            if "and output_tag_mode='Merge Existing'" in query:
                return [Row(name=row.name) for row in self.data[OUTPUT].values() if row.get('handling_unit') in args
                    and row.status=='Pending' and row.output_tag_mode=='Merge Existing' and row.get('active_tag_key')]
            return original(query,args,as_dict=as_dict)
        self.frappe.db.sql=sql
        quantity=self.subject.post_quantity_event
        def guarded(**kw):
            if kw['idempotency_key'] not in self.ledger:
                self.subject.assert_no_pending_output_movement(sorted({kw.get(f) for f in ('source_handling_unit','destination_handling_unit') if kw.get(f)}))
            return quantity(**kw)
        self.subject.post_quantity_event=guarded
        # Harness submit normally addresses its original Run. Native feedback
        # instead resolves ownership from the exact entry, including later Runs.
        def submit(doc):
            self.subject.validate_repack(doc)
            doc.db_set('docstatus',1)
            name=self.frappe.db.get_value(RUN,{'repack_stock_entry':doc.name},'name')
            self.process.reconcile_certificate_process(name)
        self.Doc.submit=submit
        self.original_run=copy.deepcopy(self.data[RUN]['RUN'])

    def next_run(self,name='SECOND',qty=5,source='MESH'):
        run=self.add(RUN,name,**{k:v for k,v in self.original_run.items() if k not in ('doctype','name')})
        run.db_set(dict(kanban_cycle=name+'-CYCLE',posting_mode=self.master.certificate_process_posting_mode))
        self.add('CFG Kanban Cycle',run.kanban_cycle,status='Released',kanban_master='CERT',kanban_card='CARD')
        self.data['CFG Kanban Card']['CARD'].update(current_state='Production Released',active_cycle=run.kanban_cycle)
        self.start([dict(scan_value=source,qty=qty)],run=run)
        return run

    def report_for(self,name,qty=5,tag='OUT',token='NEXT'):
        return self.process.report_certificate_process_progress(self.data[RUN][name].kanban_cycle,qty,
            output_tag_scan=tag,event_token=token,operator_session_token='TOKEN')

    def finish_for(self,name):
        return self.process.close_consolidated_certificate_process(self.data[RUN][name].kanban_cycle,operator_session_token='TOKEN')

    def two_finished(self,auto=True):
        self.physical(auto=auto)
        self.next_run();self.report_for('SECOND');self.finish_for('SECOND')

    def test_two_pending_cycles_share_one_new_tag_without_changing_first_evidence(self):
        self.physical(auto=True)
        before=copy.deepcopy(self.data[RUN]['RUN']);claims=copy.deepcopy(self.data[INPUT]);reports=copy.deepcopy(self.data[self.subject.PROGRESS])
        first_output=copy.deepcopy(next(iter(self.data[OUTPUT].values())))
        self.next_run();self.report_for('SECOND');self.finish_for('SECOND')
        self.assertEqual(self.data[RUN]['RUN'],before)
        self.assertEqual(self.data[OUTPUT][first_output.name],first_output)
        self.assertTrue(all(self.data[INPUT][name]==row for name,row in claims.items()))
        self.assertTrue(all(self.data[self.subject.PROGRESS][name]==row for name,row in reports.items()))
        self.assertEqual(len(self.data[OUTPUT]),2);self.assertEqual(len(self.data[POOL]),1)
        self.assertNotIn('OUT',self.data[HU]);self.assertFalse(self.data.get('Stock Entry'))
        self.deferred.assert_finished_evidence(self.frappe.get_doc(RUN,'RUN'))
        self.deferred.assert_finished_evidence(self.frappe.get_doc(RUN,'SECOND'))
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].current_state,'Available')

    def test_reverse_queue_execution_waits_then_both_increments_post_exactly_once(self):
        self.two_finished();self.post_source()
        self.deferred.execute('SECOND')
        self.assertEqual(self.data[RUN]['SECOND'].settlement_state,'Queued')
        self.assertIn('earlier certification increment',self.data[RUN]['SECOND'].settlement_message)
        self.assertFalse(self.data[RUN]['SECOND'].repack_stock_entry)
        self.deferred.execute('RUN')
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        with self.assertRaisesRegex(ValueError,'pending Certificate'):self.subject.assert_no_pending_output_movement(['OUT'])
        self.deferred.execute('SECOND')
        self.assertEqual(self.data[RUN]['SECOND'].settlement_state,'Completed')
        self.assertEqual(self.data[HU]['OUT'].current_qty,10)
        self.assertEqual(self.data[HU]['MADE'].current_qty,90)
        self.subject.assert_no_pending_output_movement(['OUT']);self.subject.assert_output_available('OUT')
        entries=copy.deepcopy(self.data['Stock Entry']);ledger=copy.deepcopy(self.ledger)
        self.deferred.execute('SECOND');self.deferred.execute('RUN')
        self.assertEqual(self.data['Stock Entry'],entries);self.assertEqual(self.ledger,ledger)
        self.assertEqual(self.process._issue_output_certificates.call_count,2)
        self.assertEqual(next(iter(self.data[POOL].values())).status,'Settled')

    def test_review_policy_only_prepares_head_draft_and_keeps_whole_tag_held(self):
        self.two_finished(auto=False);self.post_source()
        self.deferred.execute('SECOND');self.deferred.execute('RUN')
        first=self.data[RUN]['RUN'];self.assertEqual(first.settlement_state,'Draft Prepared')
        self.assertFalse(self.data[RUN]['SECOND'].repack_stock_entry)
        entry=self.frappe.get_doc('Stock Entry',first.repack_stock_entry)
        entry.submit()
        self.deferred.execute('SECOND')
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        self.assertEqual(self.data[RUN]['SECOND'].settlement_state,'Draft Prepared')
        with self.assertRaises(ValueError):self.subject.assert_no_pending_output_movement(['OUT'])
        self.frappe.get_doc('Stock Entry',self.data[RUN]['SECOND'].repack_stock_entry).submit()
        self.assertEqual(self.data[HU]['OUT'].current_qty,10)
        self.subject.assert_no_pending_output_movement(['OUT'])

    def test_same_wo_does_not_allow_a_second_unfinished_writer(self):
        self.start([dict(scan_value='MESH',qty=5)]);self.report(5)
        self.next_run()
        with self.assertRaisesRegex(ValueError,'Finish Physical Certification'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL]);self.assertEqual(len(self.data[OUTPUT]),1)

    def test_other_wo_or_unknown_stock_genealogy_is_rejected(self):
        self.physical();self.next_run(source='STOCK')
        self.add('Work Order','OTHER-WO',docstatus=1,company='CO',production_item='ITEM')
        for work_order in (None,'OTHER-WO'):
            self.data[HU]['STOCK'].work_order=work_order
            with self.subTest(work_order=work_order),self.assertRaisesRegex(ValueError,'Work Order'):
                self.report_for('SECOND')
        self.assertFalse(self.data[POOL]);self.assertEqual(len(self.data[OUTPUT]),1)

    def test_finish_once_disable_cannot_bypass_claim_exclusion(self):
        self.physical();self.next_run();self.master.db_set('certificate_process_finish_once',0)
        with self.assertRaisesRegex(ValueError,'Enable Finish Once'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_pending_member_duplicate_report_retry_does_not_duplicate_claims_or_quantities(self):
        self.physical();self.next_run();self.report_for('SECOND')
        saved=copy.deepcopy(self.data)
        self.report_for('SECOND')
        self.assertEqual(self.data,saved)
        with self.assertRaisesRegex(ValueError,'different request'):self.report_for('SECOND',qty=4)
        self.assertEqual(self.data,saved)

    def test_tail_cancellation_keeps_root_claim_and_prior_history(self):
        self.two_finished()
        before=copy.deepcopy(self.data[RUN]['RUN'])
        self.subject.cancel_inputs(self.frappe.get_doc(RUN,'SECOND'),'Return the unposted increment',self.profile,self.session)
        self.assertEqual(self.data[RUN]['RUN'],before)
        with self.assertRaises(ValueError):self.subject.assert_output_available('OUT')
        self.assertEqual(next(iter(self.data[POOL].values())).status,'Held')
        self.subject.cancel_inputs(self.frappe.get_doc(RUN,'RUN'),'Return original contents',self.profile,self.session)
        self.subject.assert_output_available('OUT')
        self.assertEqual(next(iter(self.data[POOL].values())).status,'Cancelled')

    def test_root_cannot_cancel_or_reverse_while_later_physical_increments_exist(self):
        self.two_finished()
        run=self.frappe.get_doc(RUN,'RUN')
        self.assertIn('later physical increments',self.subject.recovery_blocker(run))
        before=copy.deepcopy(self.data)
        with self.assertRaisesRegex(ValueError,'later physical increments'):
            self.subject.cancel_inputs(run,'Cancel root',self.profile,self.session)
        self.assertEqual(self.data,before)

    def test_posted_destination_change_cannot_be_accepted_as_a_new_baseline(self):
        self.two_finished();self.post_source();self.deferred.execute('RUN')
        self.data[HU]['OUT'].current_qty=6
        self.deferred.execute('SECOND')
        self.assertEqual(self.data[RUN]['SECOND'].settlement_state,'Failed')
        self.assertIn('changed',self.data[RUN]['SECOND'].settlement_message)
        self.assertFalse(self.data[RUN]['SECOND'].repack_stock_entry)
        self.assertEqual(self.data[HU]['MADE'].current_qty,95)

    def test_native_repack_validation_rejects_tampering_after_shared_draft(self):
        self.two_finished(auto=False);self.post_source();self.deferred.execute('RUN')
        self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry).submit()
        self.deferred.execute('SECOND')
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['SECOND'].repack_stock_entry)
        entry.items[-1].qty=6
        with self.assertRaises(ValueError):entry.submit()
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)

    def test_member_claim_evidence_cannot_be_reassigned_to_another_pool(self):
        self.two_finished()
        group=next(row for row in self.data[OUTPUT].values() if row.certificate_process_run=='SECOND')
        group.pool_sequence=99
        with self.assertRaisesRegex(ValueError,'evidence changed'):
            self.deferred.assert_finished_evidence(self.frappe.get_doc(RUN,'SECOND'))

    def test_three_cycles_accumulate_without_releasing_tag_after_first_or_second(self):
        self.two_finished()
        self.next_run('THIRD');self.report_for('THIRD');self.finish_for('THIRD')
        self.post_source()
        for name,expected in [('RUN',5),('SECOND',10),('THIRD',15)]:
            self.deferred.execute(name)
            self.assertEqual(self.data[RUN][name].settlement_state,'Completed')
            self.assertEqual(self.data[HU]['OUT'].current_qty,expected)
            if name!='THIRD':
                with self.assertRaises(ValueError):self.subject.assert_no_pending_output_movement(['OUT'])
        self.subject.assert_no_pending_output_movement(['OUT'])
        self.assertEqual(self.data[HU]['MADE'].current_qty,85)

    def test_base_stock_remains_held_while_independent_topups_settle(self):
        self.add('Stock Entry','BASE-MAN',docstatus=1,purpose='Manufacture',work_order='WO',items=[])
        self.stock('OUT',40,tag_kind='Main Stock Tag',work_order='WO',origin_reference_doctype='Stock Entry',origin_reference_name='BASE-MAN')
        self.data[HU]['OUT'].process_certificate_set='RESULT'
        self.two_finished();self.post_source()
        for name,expected in [('RUN',45),('SECOND',50)]:
            self.deferred.execute(name)
            self.assertEqual(self.data[HU]['OUT'].current_qty,expected)
        self.assertEqual(next(iter(self.data[POOL].values())).current_qty,50)
        self.assertEqual(self.data[HU]['OUT'].origin_reference_name,'BASE-MAN')

    def test_new_member_can_join_after_root_posts_but_before_last_pending_increment(self):
        self.two_finished();self.post_source();self.deferred.execute('RUN')
        # The same declaration now resolves to its activated exact stock tag.
        self.next_run('THIRD',source='MADE');self.report_for('THIRD',tag='OUT-UUID');self.finish_for('THIRD')
        self.assertEqual(len(self.data[POOL]),1)
        self.assertEqual(len(self.data[OUTPUT]),3)
        self.deferred.execute('SECOND');self.deferred.execute('THIRD')
        self.assertEqual(self.data[HU]['OUT'].current_qty,15)

    def test_same_wo_but_changed_scope_or_expiry_is_rejected(self):
        self.physical();self.next_run()
        for field,value in [('company','OTHER'),('item_code','OTHER'),('stock_uom','Kg'),
                ('kanban_master','OTHER'),('operation','Other'),('output_warehouse','OTHER')]:
            original=self.data[RUN]['SECOND'].get(field)
            self.data[RUN]['SECOND'][field]=value
            with self.subTest(field=field),self.assertRaises((ValueError,KeyError)):
                self.pool._assert_scope(Row(scope_json=self.pool._json(self.pool._scope(self.frappe.get_doc(RUN,'RUN'),'RESULT',None,None))),
                    self.frappe.get_doc(RUN,'SECOND'),'RESULT',None,None)
            self.data[RUN]['SECOND'][field]=original
        for batch,expiry,result in [('B2',None,'RESULT'),(None,'2028-01-01','RESULT'),(None,None,'OTHER')]:
            with self.subTest(batch=batch,expiry=expiry,result=result),self.assertRaises(ValueError):
                self.subject.output_identity(self.frappe.get_doc(RUN,'SECOND'),'OUT',result,batch,expiry)
        self.assertFalse(self.data[POOL])

    def test_block_merge_certificate_policy_still_refuses_cross_cycle_append(self):
        self.physical();self.next_run()
        self.data['CFG Process Certificate Type']['CERT'].merge_policy='Block Merge'
        with self.assertRaisesRegex(ValueError,'policy blocks'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_partial_binding_keeps_tag_held_without_substituting_warehouse_stock(self):
        self.two_finished()
        # Another posted tag/positive ERP balance cannot replace either claim.
        self.stock('OTHER-STOCK',500,work_order='WO')
        self.deferred.execute('RUN');self.deferred.execute('SECOND')
        self.assertFalse(self.data.get('Stock Entry'));self.assertNotIn('OUT',self.data[HU])
        self.assertEqual(next(iter(self.data[POOL].values())).status,'Held')
        for name in ['RUN','SECOND']:
            self.assertFalse(self.data[RUN][name].repack_stock_entry)

    def test_forged_wo_label_cannot_hide_mixed_tag_contributions(self):
        self.physical()
        self.add('Stock Entry','FIRST-MAN',docstatus=1,purpose='Manufacture',work_order='WO',items=[])
        self.data[HU]['STOCK'].update(work_order='WO',origin_reference_doctype='Stock Entry',origin_reference_name='FIRST-MAN')
        self.next_run(source='STOCK')
        self.add(self.subject.DECLARATION,'OTHER-OUTPUT',status='Posted',work_order='OTHER-WO',handling_unit='STOCK')
        with self.assertRaisesRegex(ValueError,'same original Work Order'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_concurrent_new_cycles_have_one_physical_writer_and_one_denial(self):
        self.physical();self.next_run();self.next_run('THIRD')
        self.add('CFG Kanban Tag Identity','OUT')
        self.modules['cfg_kanban.services.output_declarations'].lock_identity=lambda code:self.subject._lock('CFG Kanban Tag Identity',code)
        barrier=threading.Barrier(2)
        def append(name):
            self.local.transaction=True;self.local.held=[]
            try:
                barrier.wait(timeout=3)
                self.report_for(name,token=name)
                return 'recorded'
            except ValueError as error:
                self.assertIn('Finish Physical Certification',str(error));return 'denied'
            finally:
                for lock in reversed(self.local.held):lock.release()
        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes=list(workers.map(append,['SECOND','THIRD']))
        self.assertEqual(sorted(outcomes),['denied','recorded'])
        self.assertEqual(len(self.data[POOL]),1);self.assertEqual(len(self.data[OUTPUT]),2)
        self.assertEqual(len(self.data[self.subject.PROGRESS]),2)

    def typed_schema(self):
        model=self.capture.model
        schema=dict(version=1,certificate_types={'CERT':dict(revision=1,validity_days=0)},
            output_rules=[dict(operation='Certify',certificate_type='CERT',action='Issue',validity_days_override=0,issue_scope='Stock Tag')],
            fields=model.definitions([
                dict(field_key='printed_expiry',label='Expiry',data_type='Date',scan_identifier='D',required=1,default_value='2027-06-30'),
                dict(field_key='output_serial',label='Boundary',data_type='Data',scan_identifier='B',required=1,value_scope='Per Report',default_value='00001')]))
        schema['schema_hash']=model.signature(schema)
        self.run.db_set('certificate_data_schema_json',json.dumps(schema))
        self.original_run['certificate_data_schema_json']=json.dumps(schema)
        return schema

    def test_shared_capture_values_match_but_per_report_boundaries_can_differ(self):
        self.typed_schema();self.physical();self.next_run()
        self.process.report_certificate_process_progress('SECOND-CYCLE',5,output_tag_scan='OUT',
            captured_data=json.dumps(dict(printed_expiry='2027-06-30',output_serial='00002')),
            event_token='OTHER-BOUNDARY',operator_session_token='TOKEN')
        self.finish_for('SECOND')
        saved=[json.loads(row.certificate_data_json)['values']['output_serial'] for row in self.data[self.subject.PROGRESS].values()]
        self.assertEqual(saved,['00001','00002'])
        self.deferred.assert_finished_evidence(self.frappe.get_doc(RUN,'RUN'))

    def test_changed_certificate_revision_is_not_implicitly_accepted(self):
        schema=self.typed_schema();self.physical();self.next_run()
        schema.pop('schema_hash');schema['certificate_types']['CERT']['revision']=2
        schema['schema_hash']=self.capture.model.signature(schema)
        self.data[RUN]['SECOND'].certificate_data_schema_json=json.dumps(schema)
        with self.assertRaisesRegex(ValueError,'compatible contents'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_changed_shared_field_rejects_entire_report_transaction(self):
        self.typed_schema();self.physical();self.next_run()
        self.savepoint('request');before=copy.deepcopy(self.data)
        with self.assertRaises(ValueError):
            try:
                self.process.report_certificate_process_progress('SECOND-CYCLE',5,output_tag_scan='OUT',
                    captured_data=json.dumps(dict(printed_expiry='2028-06-30',output_serial='00002')),
                    event_token='WRONG-DATE',operator_session_token='TOKEN')
            finally:self.rollback(save_point='request')
        self.assertEqual(self.data,before)

    def test_pool_metadata_is_read_only_and_direct_writes_are_denied(self):
        path=ROOT/'cfg_kanban/doctype/cfg_certificate_output_pool/cfg_certificate_output_pool.json'
        meta=json.loads(path.read_text())
        self.assertTrue(all(not row.get('create') and not row.get('write') for row in meta['permissions']))
        self.assertTrue(all(row.get('read_only') for row in meta['fields']))
        scope=dict(frappe=self.frappe,Document=object)
        tree=ast.parse(path.with_suffix('.py').read_text())
        cls=next(node for node in tree.body if isinstance(node,ast.ClassDef))
        exec(compile(ast.Module(body=[cls],type_ignores=[]),'pool_controller.py','exec'),scope)
        with self.assertRaisesRegex(ValueError,'controlled Certificate'):
            scope[cls.name]().validate()
        with self.assertRaisesRegex(ValueError,'cannot be deleted'):
            scope[cls.name]().on_trash()

    def test_real_posted_certificate_provenance_is_captured_after_run_and_reports_complete(self):
        import importlib.util
        from datetime import datetime
        def load(name):
            spec=importlib.util.spec_from_file_location('cfg_pool_real_'+name,ROOT/'services'/(name+'.py'))
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
        self.modules['frappe.utils'].get_datetime=lambda value:datetime.fromisoformat(str(value))
        evidence=load('certificate_output_evidence')
        evidence_patch=patch.dict(sys.modules,{'cfg_kanban.services.certificate_output_evidence':evidence})
        evidence_patch.start();self.addCleanup(evidence_patch.stop)
        identity=load('logistics_stock_identity')
        # Native certificate quantity/validity policy is covered separately; this
        # test exercises real identity + completed-Run provenance snapshots.
        identity.certificate_requirement_covered=Mock(return_value=True)
        identity_patch=patch.dict(sys.modules,{'cfg_kanban.services.logistics_stock_identity':identity})
        identity_patch.start();self.addCleanup(identity_patch.stop)
        node=next(n for n in ast.parse((ROOT/'services/certificate_process.py').read_text()).body
                  if isinstance(n,ast.FunctionDef) and n.name=='_issue_output_certificates')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'certificate_process.py','exec'),self.process.__dict__)
        self.master.db_set('certificate_output_rules',[Row(operation='Certify',certificate_type='CERT',action='Issue',validity_days_override=0,issue_scope='Stock Tag')])
        self.data['CFG Process Certificate Type']['CERT'].update(revision=1,validity_days=0)
        self.typed_schema();self.two_finished();self.post_source()
        self.deferred.execute('RUN')
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Completed',self.data[RUN]['RUN'].settlement_message)
        pool=next(iter(self.data[POOL].values()))
        first=json.loads(pool.current_identity_json)
        self.assertEqual(len(first['certificate_output_evidence']),1)
        self.assertEqual(first['certificate_output_evidence'][0]['progress'][0]['good_qty'],5)
        self.deferred.execute('SECOND')
        self.assertEqual(self.data[RUN]['SECOND'].settlement_state,'Completed',self.data[RUN]['SECOND'].settlement_message)
        final=json.loads(next(iter(self.data[POOL].values())).current_identity_json)
        self.assertEqual(len(final['certificate_output_evidence']),2)
        self.assertEqual(len(self.data['CFG Process Certificate']),2)
        self.assertEqual(self.data[HU]['OUT'].current_qty,10)

    def test_root_enrollment_uses_current_unique_lookup_after_earlier_plain_read(self):
        self.two_finished()
        root=next(row for row in self.data[OUTPUT].values() if row.certificate_process_run=='RUN')
        old=self.frappe.db.get_value
        self.frappe.db.get_value=lambda dt,name,*args,**kw:None if dt==POOL else old(dt,name,*args,**kw)
        # A stale ordinary lookup must not hide the new pool from the root Run.
        found=self.pool.for_group(root)
        self.assertIsNotNone(found)
        self.post_source();self.deferred.execute('RUN')
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Completed')
        with self.assertRaises(ValueError):self.subject.assert_no_pending_output_movement(['OUT'])

    def test_reported_tag_hold_is_visible_even_when_own_increment_is_already_posted(self):
        self.two_finished();self.post_source();self.deferred.execute('RUN')
        context=self.subject.context(self.frappe.get_doc(RUN,'RUN'))
        self.assertEqual(context['output_rows'][0]['status'],'ERP Posted')
        self.assertTrue(context['output_rows'][0]['tag_held'])
        self.assertNotIn('scope_json',context['output_rows'][0])
        self.deferred.execute('SECOND')
        self.assertFalse(self.subject.context(self.frappe.get_doc(RUN,'RUN'))['output_rows'][0]['tag_held'])

    def test_duplicate_workers_for_later_increment_post_it_once_and_preserve_earlier_stock(self):
        self.two_finished();self.post_source();self.deferred.execute('RUN')
        def work(_):
            self.local.transaction=True;self.local.held=[]
            try:self.deferred.execute('SECOND')
            finally:
                for lock in reversed(self.local.held):lock.release()
                self.local.transaction=False
        with ThreadPoolExecutor(max_workers=2) as workers:list(workers.map(work,range(2)))
        self.assertEqual(self.data[HU]['OUT'].current_qty,10)
        self.assertEqual(self.data[HU]['MADE'].current_qty,90)
        self.assertEqual(len([row for row in self.data['Stock Entry'].values() if row.purpose=='Repack']),2)

    def test_tail_cancellation_after_first_post_releases_only_remaining_hold(self):
        self.two_finished();self.post_source();self.deferred.execute('RUN')
        self.subject.cancel_inputs(self.frappe.get_doc(RUN,'SECOND'),'Supervisor returned physical five',self.profile,self.session)
        self.subject.assert_no_pending_output_movement(['OUT'])
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        self.assertEqual(self.data[HU]['MADE'].current_qty,95)
        self.assertEqual(next(iter(self.data[POOL].values())).status,'Settled')

    def test_office_cannot_reverse_root_repack_while_later_physical_increment_exists(self):
        self.two_finished();self.post_source();self.deferred.execute('RUN')
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry)
        before=copy.deepcopy(self.data)
        with self.assertRaisesRegex(ValueError,'later physical increments'):
            self.subject.protect_repack_cancellation(entry)
        self.assertEqual(self.data,before)

    def test_a_failed_predecessor_requires_reconciliation_before_another_writer(self):
        self.physical();self.next_run()
        self.data[RUN]['RUN'].settlement_state='Failed'
        with self.assertRaisesRegex(ValueError,'failure or recovery'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_shared_inherited_fields_must_match_while_per_report_evidence_can_differ(self):
        from cfg_kanban.services import finished_certificate_model as finished
        self.physical()
        self.add('Stock Entry','STOCK-MAN',docstatus=1,purpose='Manufacture',work_order='WO',items=[])
        self.data[HU]['STOCK'].update(work_order='WO',origin_reference_doctype='Stock Entry',origin_reference_name='STOCK-MAN')
        self.next_run(source='STOCK')
        def data(shared,serial):
            return json.dumps(finished.seal(dict(version=1,fields=[
                dict(key='expiry',data_type='Date',target_field='expiry_date',value_scope='Shared Value',value=shared),
                dict(key='boundary',data_type='Data',target_field='certificate_data',value_scope='Per Report',reports=[dict(value=serial)])],evidence=[])))
        decl=self.data[self.subject.DECLARATION]['DECL'];unit=self.data[HU]['STOCK']
        decl.output_certificate_data_json=data('2027-06-30','00001')
        unit.inherited_certificate_data_json=data('2027-06-30','00002')
        first=self.pool._scope(self.frappe.get_doc(RUN,'RUN'),'RESULT',None,None)
        second=self.pool._scope(self.frappe.get_doc(RUN,'SECOND'),'RESULT',None,None)
        self.assertEqual(first,second)
        unit.inherited_certificate_data_json=data('2028-06-30','00002')
        self.assertNotEqual(first,self.pool._scope(self.frappe.get_doc(RUN,'SECOND'),'RESULT',None,None))

    def test_existing_destination_with_unknown_or_different_wo_cannot_be_pooled(self):
        self.stock('OUT',40,tag_kind='Main Stock Tag',work_order='OTHER-WO')
        self.data[HU]['OUT'].process_certificate_set='RESULT'
        # Reproduce an already-recorded pre-upgrade standalone claim. New first
        # claims reject this unverified destination before it gets this far.
        with patch.object(self.destination, 'accept_claim', return_value=None):
            self.physical()
        self.next_run()
        with self.assertRaisesRegex(ValueError,'Existing destination stock'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_authorized_tail_cancellation_works_while_waiting_for_an_earlier_tag_increment(self):
        self.two_finished();self.post_source();self.deferred.execute('SECOND')
        self.assertEqual(self.data[RUN]['SECOND'].status,'Awaiting ERP Settlement')
        self.data['CFG Kanban Card']['CARD'].update(current_state='In Production',active_cycle='NEW-PHYSICAL-CYCLE')
        result=self.process.cancel_certificate_process('SECOND','Supervisor physically returned the last increment',
            event_token='CANCEL-TAIL',operator_session_token='TOKEN')
        self.assertTrue(result['cancelled'])
        self.assertEqual(self.data[RUN]['SECOND'].status,'Cancelled')
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].active_cycle,'NEW-PHYSICAL-CYCLE')
        self.assertEqual(self.data[RUN]['RUN'].status,'Awaiting Source ERP Stock')
        with self.assertRaises(ValueError):self.subject.assert_output_available('OUT')

    def test_two_exact_manufactures_posting_in_reverse_order_preserve_their_own_claims(self):
        self.physical(auto=True)
        self.data['Job Card']['JC'].total_completed_qty=200
        self.add('CFG Kanban Operation Progress','OP2',linked_job_card='JC',material_run='MR2',good_qty=100,cancelled=0)
        self.add('CFG Kanban Operation Material Run','MR2',status='Progress Posted',work_order='WO',progress='OP2')
        original=self.data[self.subject.DECLARATION]['DECL']
        second=dict(original);second.pop('name');second.pop('doctype')
        second.update(source_progress='OP2',tag_code='MESH2',active_tag_key=self.subject.canonical_key('declaration','MESH2'))
        self.add(self.subject.DECLARATION,'DECL2',**second)
        self.next_run(source='MESH2');self.report_for('SECOND');self.finish_for('SECOND')
        entry=self.add('Stock Entry','MAN2',docstatus=1,purpose='Manufacture',work_order='WO',items=[])
        self.stock('MADE2',100,origin_reference_name='MAN2',origin_reference_row='FG2')
        traces={'MAN2':Row(lines=[Row(name='TL2',status='Confirmed',handling_unit='MADE2',qty=100,stock_entry_detail='FG2')])}
        self.modules['cfg_kanban.services.production_trace']._get_trace=lambda name:traces.get(name) or self.trace
        self.frappe.db.set_value(self.subject.DECLARATION,'DECL2',dict(status='Posted',stock_entry='MAN2',material_trace_line='TL2',handling_unit='MADE2'))
        self.subject.bind_declared_inputs(entry);self.deferred.execute('SECOND')
        self.assertNotIn('OUT',self.data[HU]);self.assertFalse(self.data[RUN]['SECOND'].repack_stock_entry)
        self.assertEqual(self.data[HU]['MADE2'].reserved_qty,5)
        self.post_source();traces['MAN']=self.trace
        self.deferred.execute('RUN');self.deferred.execute('SECOND')
        self.assertEqual(self.data[HU]['OUT'].current_qty,10)
        self.assertEqual(self.data[HU]['MADE'].current_qty,95)
        self.assertEqual(self.data[HU]['MADE2'].current_qty,95)
        for name,source in [('RUN','MADE'),('SECOND','MADE2')]:
            run=self.data[RUN][name]
            self.assertEqual(run.settlement_state,'Completed',run.settlement_message)
            entry=self.data['Stock Entry'][run.repack_stock_entry]
            self.assertEqual(entry['items'][0].qty,5)
            claim=self.subject.inputs(self.frappe.get_doc(RUN,name))[0]
            self.assertEqual(claim.bound_handling_unit,source)

    def test_recovery_request_cannot_block_card_before_detecting_later_draft_dependants(self):
        self.two_finished(auto=False);self.post_source();self.deferred.execute('RUN')
        tree=ast.parse((ROOT/'services/certificate_process_recovery.py').read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='request_certificate_process_recovery')
        scope=dict(frappe=self.frappe,_require_manager=lambda:None,RECOVERY_DOCTYPE='CFG Process Certificate Recovery')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'recovery.py','exec'),scope)
        before=copy.deepcopy(self.data)
        with self.assertRaisesRegex(ValueError,'later physical increments'):
            scope[node.name]('RUN','Office reviewed the pending draft')
        self.assertEqual(self.data,before)

    def test_serial_tracking_and_changed_posting_policy_are_rejected_before_enrollment(self):
        self.physical();self.next_run()
        self.data['Item']['ITEM'].has_serial_no=1
        with self.assertRaisesRegex(ValueError,'Serial-controlled'):self.report_for('SECOND')
        self.data['Item']['ITEM'].has_serial_no=0
        self.master.db_set('certificate_process_posting_mode','Submit on Operator Confirmation')
        with self.assertRaisesRegex(ValueError,'saved Certificate posting policy'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_editable_tag_wo_hint_alone_is_not_authoritative_source_evidence(self):
        self.physical()
        self.data[HU]['STOCK'].work_order='WO'
        self.next_run(source='STOCK')
        with self.assertRaisesRegex(ValueError,'Work Order.*genealogy'):self.report_for('SECOND')
        self.assertFalse(self.data[POOL])

    def test_first_settlement_does_not_clear_a_later_cycle_still_doing_physical_work(self):
        self.physical(auto=True);self.next_run();self.report_for('SECOND')
        self.post_source();self.deferred.execute('RUN')
        self.assertEqual(self.data[RUN]['RUN'].settlement_state,'Completed')
        self.assertEqual(self.data[RUN]['SECOND'].status,'In Progress')
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].active_cycle,'SECOND-CYCLE')
        self.assertEqual(self.data['CFG Kanban Card']['CARD'].current_state,'In Production')
        self.assertEqual(self.data[HU]['OUT'].current_qty,5)
        with self.assertRaises(ValueError):self.subject.assert_no_pending_output_movement(['OUT'])
        self.finish_for('SECOND');self.deferred.execute('SECOND')
        self.assertEqual(self.data[HU]['OUT'].current_qty,10)
        self.subject.assert_no_pending_output_movement(['OUT'])
