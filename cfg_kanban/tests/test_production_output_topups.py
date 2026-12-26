"""Incremental production declarations through real trace and ERP feedback functions.

Declaration, trace, ledger and feedback functions run against a simulated DB,
ERP controller, authorization and certificate dependencies. Site/MariaDB/scanner
acceptance remains separate from these offline control-flow regressions.
"""
import ast
import copy
from datetime import date
import importlib.util
import json
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.tests import test_certificate_inputs as base
from cfg_kanban.tests.test_certificate_inputs import Harness, Row, HU
from cfg_kanban.tests.test_container_repacking import functions
from cfg_kanban.services.handling_unit_math import event_deltas, apply_balance_delta

ROOT = Path(__file__).resolve().parents[1]
CLAIM = 'CFG Kanban Production Output Claim'
DECL = 'CFG Kanban Output Declaration'
TRACE = 'CFG Kanban Material Trace'
LINE = 'CFG Kanban Material Trace Line'
LEDGER = 'CFG Kanban Handling Unit Quantity Ledger'


class ProductionOutputTopupTests(Harness):
    def setUp(self):
        # Load every service from this checkout, not a module cached by another test.
        base.ROOT = ROOT
        super().setUp()
        self.original_doc = self.frappe.get_doc
        self.frappe.get_doc = self.doc
        self.frappe.as_json = lambda value:json.dumps(value, default=str)
        self.frappe.local = Row()
        self.frappe.get_roles = lambda *args:['Manufacturing Manager']
        self.frappe.db.table_exists = lambda dt:dt not in ('CFG Certificate Input','CFG Certificate Output')
        self.serial = False
        self.frappe._dict = Row
        self.data[DECL] = {};self.declarations = self.data[DECL]
        for dt in (CLAIM, TRACE, LINE, LEDGER, 'CFG Kanban Container Content'):
            self.data.setdefault(dt, {})
        self.frappe.get_meta = lambda dt:Row(has_field=lambda field:True)
        old_get_value = self.frappe.db.get_value
        def get_value(dt, filters, fields='name', **kw):
            if dt == 'Item':
                if fields == 'has_serial_no':return self.serial
                if fields == 'has_batch_no':return int(self.batched)
                if fields == 'stock_uom':return 'Nos'
            return old_get_value(dt, filters, fields, **kw)
        self.frappe.db.get_value = get_value
        self.batched = False
        self.data['Work Order']['WO'].update(company='CO', production_item='ITEM', cfg_kanban_cycle='PROD-CYCLE',
            qty=1000, produced_qty=0, fg_warehouse='FG', operations=[Row(name='OP', operation='Pack', idx=1)])
        self.data['CFG Kanban Master']['PROD'].update(company='CO', item_code='ITEM', stock_uom='Nos',
            destination_warehouse='FG', control_type='Production', enable_station_output_declarations=1,
            enable_certification_output_handoff=0, certificate_requirements=[], certificate_output_rules=[])
        self.order = self.doc('Work Order','WO')
        self.master = self.doc('CFG Kanban Master','PROD')
        self.add('CFG Kanban Cycle','PROD-CYCLE', status='In Progress', kanban_master='PROD', kanban_card='P-CARD')
        self.add('CFG Kanban Card','STATION', card_number='STATION', card_type='Workstation Queue Card',
            active=1, blocked=0, current_station='WS', queue_company='CO')
        self.jobs = [Row(name='JC', operation='Pack', operation_id='OP', workstation='WS',
            docstatus=0, status='Work In Progress', total_completed_qty=20)]
        self.profile.kanban_role = 'Supervisor';self.profile.allowed_operations=[];self.profile.allowed_workstations=[]
        self.add('Stock Entry','BASE', docstatus=1, purpose='Manufacture', items=[])
        self.stock('BIN',40, tag_kind='Main Stock Tag', origin_reference_doctype='Stock Entry',
            origin_reference_name='BASE', origin_reference_row='OLD-DETAIL', work_order='OLDER-WO')
        self.erp_stock = 40
        self.clock = '2026-12-17 10:00:00'
        self.activation_attempts = []
        old_sql = self.frappe.db.sql
        def sql(query,args=None,as_dict=False):
            if 'select current_qty, reserved_qty' in query:
                row=self.data[HU][args];return [(row.current_qty,row.reserved_qty)]
            if 'where name=%s for update' in query:return old_sql(query,args,as_dict)
            if 'tabCFG Kanban Handling Unit`' in query and 'where name in' in query:
                return [(name,) for name in args if name in self.data[HU]]
            if 'tabCFG Kanban Handling Unit`' in query and 'origin_reference_doctype=' in query:
                return [Row(name=row.name) for row in self.data[HU].values() if row.get('origin_reference_doctype')==args[0] and row.get('origin_reference_name')==args[1]]
            if 'tabCFG Kanban Tag Identity`' in query:return [(args,)]
            if 'tabCFG Kanban Production Output Claim`' in query:
                if 'active_tag_key=%s' in query:return [Row(name=r.name) for r in self.data[CLAIM].values() if r.active_tag_key==args]
                if 'stock_tag in (' in query or 'stock_tag in(' in query:
                    return [Row(name=r.name) for r in self.data[CLAIM].values() if r.stock_tag in args and r.status=='Pending' and r.active_tag_key]
            if 'tabCFG Kanban Output Declaration`' in query:
                rows=list(self.declarations.values())
                if 'where work_order=' in query:rows=[r for r in rows if r.work_order==args]
                elif 'where production_output_claim=' in query:rows=[r for r in rows if r.production_output_claim==args and r.status in ('Declared','Bound to Draft')]
                elif 'where idempotency_key=' in query:rows=[r for r in rows if r.idempotency_key==args]
                elif 'active_tag_key in (' in query:rows=[r for r in rows if (r.get('active_tag_key') in args or r.get('active_container_key') in args) and r.status in ('Declared','Bound to Draft')]
                elif 'active_tag_key=' in query:rows=[r for r in rows if r.get('active_tag_key') in args or r.get('active_container_key') in args]
                elif 'material_trace_line=' in query:rows=[r for r in rows if r.stock_entry==args[0] and r.material_trace_line==args[1] and r.status=='Bound to Draft']
                if not as_dict and query.lstrip().startswith('select name'):return [(r.name,) for r in rows]
                return [Row(copy.deepcopy(r)) for r in rows]
            if 'tabJob Card`' in query:
                return [r for r in self.jobs if r.status!='Completed'] if 'status!=' in query else self.jobs
            if 'tabStock Entry`' in query and 'docstatus=0' in query:
                return [Row(name=r.name) for r in self.data['Stock Entry'].values() if r.get('work_order')==args and r.docstatus==0 and r.purpose=='Manufacture']
            if 'tabCFG Kanban Material Trace Line`' in query and 'join' in query:
                return [Row(stock_entry=self.data[TRACE][r.parent].stock_entry) for r in self.data[LINE].values()
                    if r.status=='Pending' and r.direction=='Output' and (r.pending_tag_code==args[0] or r.get('physical_container')==args[1])]
            if 'tabCFG Kanban Handling Unit Quantity Ledger`' in query and 'creation>' in query:
                return [Row(name=r.name,reference_doctype=r.get('reference_doctype'),reference_name=r.get('reference_name')) for r in self.data[LEDGER].values() if (r.get('source_handling_unit') in args[:2] or r.get('destination_handling_unit') in args[:2])
                    and r.get('creation','')>str(args[2]) and r.get('reference_name')!=args[3]]
            return old_sql(query,args,as_dict)
        self.frappe.db.sql = sql
        def resolve(code):
            if code=='BIN-UUID':code='BIN'
            if code in self.data[HU]:return dict(identity_type='Handling Unit', name=code, visible_code=code)
            return dict(identity_type='Registered Tag Identity',name=code,visible_code=code,tag_role='Main',state='Unused')
        self.resolve=resolve
        utils=sys.modules['frappe.utils'];utils.getdate=lambda value:date.fromisoformat(str(value)[:10]);utils.today=lambda:'2026-12-17'
        def load(name,path):
            spec=importlib.util.spec_from_file_location(name,ROOT/path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
        self.topups=load('production_topups_subject', 'services/production_output_topups.py')
        self.topups.now_datetime=lambda:self.clock
        identity=types.SimpleNamespace(identity_snapshot=lambda unit:{field:unit.get(field) for field in
            ('name','handling_unit_id','item_code','stock_uom','batch_no','process_certificate_set','expiry_date','work_order','kanban_cycle','kanban_card')},
            _expiry=lambda snap:str(snap.get('expiry_date') or snap.get('batch_expiry_date') or '')[:10],
            certificate_requirement_covered=Mock(return_value=True))
        self.identity=identity
        self.dependencies={
            'cfg_kanban.services.production_output_topups':self.topups,
            'cfg_kanban.services.logistics_stock_identity':identity,
            'cfg_kanban.services.serial_evidence':types.SimpleNamespace(select_serials_for_tag=lambda *a,**kw:[],serials_to_json=json.dumps),
            'cfg_kanban.api.operator':types.SimpleNamespace(_resolve_card_name=lambda code:'STATION'),
            'cfg_kanban.services.wip_bin_loads':types.SimpleNamespace(confirm_wip_bin_stock_entry=Mock()),
        }
        material_runs=sys.modules['cfg_kanban.services.operation_material_runs']
        material_runs.confirm_material_run_settlement=Mock();material_runs.reverse_material_run_settlement=Mock();material_runs.release_material_run_draft_line=Mock()
        self.dependency_patch=patch.dict(sys.modules,self.dependencies);self.dependency_patch.start();self.addCleanup(self.dependency_patch.stop)
        ns=dict(frappe=self.frappe,flt=lambda v:float(v or 0),cint=lambda v:int(v or 0),math=__import__('math'),
            now_datetime=lambda:'2026-12-17 10:00:00',canonical_key=base.key,record=Mock(),
            event_deltas=event_deltas,apply_balance_delta=apply_balance_delta,
            normalize_physical_code=lambda code:code,resolve_logistics_scan=resolve)
        foundation=functions('services/logistics_foundation.py',{'post_quantity_event','_existing_ledger','_lock_handling_units','_calculate_updates','_require_event_endpoints'},ns)
        self.foundation=types.SimpleNamespace(**foundation)
        sys.modules['cfg_kanban.services.logistics_foundation']=self.foundation
        self.policy=Row(production_output_tag_policy='Required Physical Tag',production_input_tag_policy='No Physical Tag',allow_partial_tag_quantity=1,require_batch=0)
        trace_ns=dict(ns, NO_TAG='No Physical Tag', effective_trace_policy=lambda *a:self.policy)
        self.trace_service=types.SimpleNamespace(**functions('services/production_trace.py',None,trace_ns))
        trace_ns['_get_trace']=self.get_trace
        trace_ns['_ensure_trace']=self.ensure_trace
        trace_ns['_trace_plan']=lambda doc,trace,**kw:trace
        trace_ns['_authorize_trace_access']=lambda *a,**kw:(self.profile,self.session)
        trace_ns['_bind_submitted_output_batch']=lambda doc,row,line:None
        trace_ns['_trace_row_serials']=lambda *a:[]
        trace_ns['_lock_stock_entry']=lambda name:self.topups._lock('Stock Entry',name)
        # Functions share trace_ns; export the overwritten dependencies too.
        self.trace_service=types.SimpleNamespace(**trace_ns)
        sys.modules['cfg_kanban.services.production_trace']=self.trace_service
        sys.modules['cfg_kanban.services.trace_policy']=types.SimpleNamespace(NO_TAG='No Physical Tag',effective_trace_policy=lambda *a:self.policy)
        self.output=load('production_declarations_subject','services/output_declarations.py')
        self.output.resolve_logistics_scan=resolve
        sys.modules['cfg_kanban.services.output_declarations']=self.output
        self.output._station=lambda *a,**kw:(self.doc('CFG Kanban Card','STATION'),self.profile,self.session)
        self.output._order=lambda name,lock=False:(self.topups._lock('Work Order',name) if lock else self.doc('Work Order',name),self.doc('CFG Kanban Cycle','PROD-CYCLE'),self.doc('CFG Kanban Master','PROD'))
        self.output._final_jobs=lambda *a,**kw:('Pack',self.jobs)
        self.proof_feedback=types.SimpleNamespace(reconcile_production_output_certificates=Mock())
        self.proof_feedback._final_production_result_set=lambda *a:'SET'
        sys.modules['cfg_kanban.services.production_certificates']=self.proof_feedback
        self.feedback=functions('integrations/erp_feedback.py',{'on_stock_entry_submit'},dict(frappe=self.frappe,_cycle=lambda doc:None))['on_stock_entry_submit']
        self.data['CFG Kanban Card']['STATION'].current_state='In Progress'

    def doc(self,dt,name=None):
        doc=self.original_doc(dt,name)
        original_insert=doc.insert
        def insert(**kwargs):
            if doc.doctype==LEDGER:doc.setdefault('creation',self.clock)
            if doc.doctype==HU and doc.get('handling_unit_id') in self.data[HU]:
                self.activation_attempts.append(doc.handling_unit_id)
                raise ValueError('Tag identity '+doc.handling_unit_id+' has already been activated')
            if doc.doctype==CLAIM and not self.topups.WRITING.get():raise ValueError('Controlled actions only')
            return original_insert(**kwargs)
        doc.insert=insert
        # Store methods as real attributes, not JSON document fields.
        dict.pop(doc,'insert',None);object.__setattr__(doc,'insert',insert)
        def append(field,value):
            rows=doc.setdefault(field,[]);value=Row(value)
            value.setdefault('name',doc.name+'-LINE-'+str(len(rows)+1));value.setdefault('idx',len(rows)+1)
            value.setdefault('parent',doc.name);value.setdefault('doctype',LINE);rows.append(value);return value
        object.__setattr__(doc,'append',append)
        def save(**kwargs):
            self.data.setdefault(doc.doctype,{})[doc.name]=Row(copy.deepcopy(dict(doc)))
            if doc.doctype==TRACE:
                for line in doc.lines:self.data[LINE][line.name]=Row(copy.deepcopy(dict(line)))
            return doc
        object.__setattr__(doc,'save',save)
        object.__setattr__(doc,'check_permission',Mock())
        object.__setattr__(doc,'is_new',lambda:doc.name not in self.data.get(doc.doctype,{}))
        return doc

    def get_trace(self,entry,for_update=False):
        row=next((r for r in self.data[TRACE].values() if r.stock_entry==entry),None)
        return self.doc(TRACE,row.name) if row else None
    def ensure_trace(self,entry):
        trace=self.get_trace(entry.name)
        return trace or self.add(TRACE,'TRACE-'+entry.name,stock_entry=entry.name,status='Draft',lines=[])
    def declare(self,qty=5,token='D1',**extra):
        return self.output.declare_output('STATION','WO',qty,token,tag_code='BIN',operator_session_token='TOKEN',**extra)
    def make_receipt(self,name='SE'):
        rows=self.output.receipt_plan(self.doc('Work Order','WO'),self.master,
            sum(r.qty for r in self.declarations.values() if r.status=='Declared'),self.profile)
        qty=sum(r.qty for r in rows)
        entry=self.add('Stock Entry',name,docstatus=0,purpose='Manufacture',stock_entry_type='Manufacture',company='CO',work_order='WO',cfg_kanban_cycle='PROD-CYCLE',
            items=[Row(name='FG',item_code='ITEM',item_name='Item',qty=qty,transfer_qty=qty,stock_uom='Nos',uom='Nos',conversion_factor=1,t_warehouse='FG',s_warehouse=None,batch_no='B1' if self.batched else None)])
        self.output.adopt(entry.name,rows,'TOKEN','P-CARD')
        return self.doc('Stock Entry',name)
    def submit(self,entry):
        self.jobs[0].status='Completed'
        self.output.authorize_posting(entry,self.profile,self.session)
        self.output.validate_receipt(entry)
        self.trace_service.validate_stock_entry_trace(entry)
        entry.db_set('docstatus',1)
        self.erp_stock+=sum(r.qty for r in entry.items)
        self.feedback(entry)
        self.data['Work Order']['WO'].produced_qty+=sum(r.qty for r in entry.items)

    def test_same_active_tag_keeps_each_increment_and_posts_only_added_quantity(self):
        old=copy.deepcopy(self.data[HU]['BIN'])
        first=self.declare(5,'D1');self.declare(5,'D2');self.declare(5,'D2')
        self.assertEqual(len(self.declarations),2);self.assertEqual(len(self.data[CLAIM]),1)
        self.assertEqual(self.data[HU]['BIN'],old);self.assertEqual(self.erp_stock,40)
        entry=self.make_receipt();self.assertEqual(entry.items[0].qty,10)
        trace=self.get_trace(entry.name);self.assertEqual(len(trace.lines),2)
        self.assertEqual({r.output_declaration for r in trace.lines},set(self.declarations))
        self.submit(entry)
        self.assertEqual(self.erp_stock,50);self.assertEqual(self.data[HU]['BIN'].current_qty,50)
        self.assertEqual(self.data[HU]['BIN'].work_order,'OLDER-WO')
        self.assertEqual(self.data[HU]['BIN'].origin_reference_name,'BASE')
        self.assertEqual(len(self.data[HU]),2);self.assertEqual(self.activation_attempts,[])
        self.assertTrue(all(r.status=='Posted' for r in self.declarations.values()))
        self.assertEqual(next(iter(self.data[CLAIM].values())).status,'ERP Posted')
        self.feedback(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,50)
        self.assertEqual(len(self.data[LEDGER]),2)

    def test_preview_accepts_uuid_and_preserves_active_stock_until_receipt(self):
        result=self.output.classify_output_identity('STATION','WO','BIN-UUID','TOKEN')
        self.assertEqual(result['code'],'BIN');self.assertEqual(result['output_mode'],'Merge Existing')
        self.assertEqual(result['qty_before'],40)
        self.assertFalse(self.data[CLAIM])

    def test_bad_identity_and_reserved_or_serial_stock_are_refused(self):
        original=copy.deepcopy(self.data[HU]['BIN'])
        for key,value in [('inventory_company','OTHER'),('item_code','OTHER'),('stock_uom','Kg'),
            ('current_warehouse','OTHER'),('batch_no','B2'),('process_certificate_set','SET'),
            ('tag_kind','Child Stock Tag'),('identity_state','Void'),('quality_state','Hold'),
            ('reserved_qty',1),('current_qty',0),('virtual_content',1),('rotation_excluded',1)]:
            with self.subTest(field=key):
                self.data[HU]['BIN'].clear();self.data[HU]['BIN'].update(original);self.data[HU]['BIN'][key]=value
                with self.assertRaises(ValueError):self.declare()
                self.assertFalse(self.declarations);self.assertFalse(self.data[CLAIM])
        self.data[HU]['BIN'].clear();self.data[HU]['BIN'].update(original);self.serial=True
        with self.assertRaisesRegex(ValueError,'(?i)serial-controlled'):self.declare()

    def test_claim_blocks_certification_and_quantity_movements_until_posting(self):
        self.declare()
        with self.assertRaisesRegex(ValueError,'pending production top-ups'):
            self.topups.assert_identity_available('BIN')
        for event in ('Reserve','Production Consume','Location Transfer'):
            with self.subTest(event=event),self.assertRaisesRegex(ValueError,'held for pending'):
                self.foundation.post_quantity_event(event_type=event,qty=1,stock_uom='Nos',idempotency_key=event,source_handling_unit='BIN')
        entry=self.make_receipt();self.submit(entry)
        self.topups.assert_identity_available('BIN')
        self.foundation.post_quantity_event(event_type='Reserve',qty=1,stock_uom='Nos',idempotency_key='AFTER',source_handling_unit='BIN')
        self.assertEqual(self.data[HU]['BIN'].reserved_qty,1)

    def test_declared_budget_and_changed_retry_payload_are_refused(self):
        self.declare(5,'D1')
        with self.assertRaisesRegex(ValueError,'different output declaration'):self.declare(6,'D1')
        with self.assertRaisesRegex(ValueError,'exceeds reported good'):self.declare(16,'D2')
        self.assertEqual(len(self.declarations),1)

    def test_changed_destination_rejected_at_receipt_submission(self):
        self.declare();entry=self.make_receipt()
        self.data[HU]['BIN'].current_qty=39
        with self.assertRaisesRegex(ValueError,'quantity changed'):self.submit(entry)
        self.assertEqual(self.data['Stock Entry'][entry.name].docstatus,0)
        self.assertEqual(self.erp_stock,40)

    def test_cancelling_one_increment_retains_hold_and_last_cancel_releases_it(self):
        first=self.declare(5,'D1');second=self.declare(5,'D2')
        self.output.cancel_declaration(first['name'],'Removed provisional additions','C1','TOKEN')
        with self.assertRaises(ValueError):self.topups.assert_identity_available('BIN')
        self.output.cancel_declaration(second['name'],'Removed provisional additions','C2','TOKEN')
        self.topups.assert_identity_available('BIN')
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)
        self.assertEqual(next(iter(self.data[CLAIM].values())).status,'Cancelled')

    def test_native_trace_stage_requires_the_exact_bound_declaration(self):
        self.declare();entry=self.make_receipt()
        with self.assertRaises(ValueError):
            self.trace_service.stage_output_tag(entry.name,entry.items[0].name,'BIN',5)
        row=next(iter(self.declarations.values()))
        self.trace_service.stage_output_tag(entry.name,entry.items[0].name,'BIN',5,output_declaration=row.name)
        self.assertEqual(len(self.get_trace(entry.name).lines),1)
        with self.assertRaisesRegex(ValueError,'already staged with different'):
            self.trace_service.stage_output_tag(entry.name,entry.items[0].name,'BIN',4,output_declaration=row.name)

    def test_reversal_removes_only_new_quantity_and_keeps_original_tag(self):
        self.declare(5,'D1');self.declare(5,'D2');entry=self.make_receipt();self.submit(entry)
        self.topups.protect_receipt_cancellation(entry)
        entry.db_set('docstatus',2)
        self.trace_service.reverse_stock_entry_trace(entry)
        self.output.reverse_receipt(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)
        self.assertEqual(self.data[HU]['BIN'].identity_state,'Active')
        self.assertEqual(self.data[HU]['BIN'].origin_reference_name,'BASE')
        self.assertEqual(next(iter(self.data[CLAIM].values())).status,'Reversed')
        self.assertTrue(all(r.status=='Voided' for r in self.declarations.values()))

    def test_later_activity_and_original_receipt_cancellation_are_blocked(self):
        self.declare();entry=self.make_receipt();self.submit(entry)
        with self.assertRaisesRegex(ValueError,'later production top-ups'):
            self.topups.protect_receipt_cancellation(self.doc('Stock Entry','BASE'))
        self.data[HU]['BIN'].current_qty=44
        with self.assertRaisesRegex(ValueError,'changed'):
            self.topups.protect_receipt_cancellation(entry)

    def test_batch_must_be_exact_at_declare_stage_and_native_submission(self):
        self.batched=True
        self.add('Batch','B1',item='ITEM',expiry_date='2027-01-01')
        self.data[HU]['BIN'].update(batch_no='B1',expiry_date='2027-01-01')
        with self.assertRaisesRegex(ValueError,'exact existing ERP Batch'):self.declare()
        self.declare(planned_batch='B1');entry=self.make_receipt()
        entry.items[0].batch_no='B2'
        with self.assertRaisesRegex(ValueError,'Batch'):self.submit(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)

    def test_two_work_orders_cannot_claim_one_tag_concurrently(self):
        self.add('Work Order','WO2',**{k:v for k,v in self.data['Work Order']['WO'].items() if k not in ('doctype','name')})
        barrier=threading.Barrier(2);results=[]
        def claim(order_name):
            self.local.transaction=True;self.local.held=[]
            try:
                barrier.wait(timeout=3)
                self.topups.claim_output(self.doc('Work Order',order_name),self.master,'BIN',None)
                results.append('claimed')
            except ValueError:results.append('denied')
            finally:
                for lock in reversed(self.local.held):lock.release()
        threads=[threading.Thread(target=claim,args=(name,)) for name in ('WO','WO2')]
        for thread in threads:thread.start()
        for thread in threads:thread.join(timeout=5);self.assertFalse(thread.is_alive())
        self.assertEqual(sorted(results),['claimed','denied'])
        self.assertEqual(len(self.data[CLAIM]),1)

    def test_bound_increment_cancellation_does_not_cancel_other_increment(self):
        first=self.declare(5,'D1');second=self.declare(5,'D2');entry=self.make_receipt()
        self.output.cancel_declaration(first['name'],'Removed this increment','C1','TOKEN')
        entry.items[0].qty=5;entry.items[0].transfer_qty=5;entry.save()
        self.submit(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,45)
        self.assertEqual(self.declarations[first['name']].status,'Cancelled')
        self.assertEqual(self.declarations[second['name']].status,'Posted')

    def test_cannot_release_before_submission_or_by_an_unrelated_repack(self):
        self.declare();entry=self.make_receipt();trace=self.get_trace(entry.name)
        with self.assertRaisesRegex(ValueError,'Only submitted'):
            self.topups.confirm_line(entry,entry.items[0],trace.lines[0])
        entry.purpose='Repack'
        with self.assertRaisesRegex(ValueError,'Manufacture top-up'):
            self.trace_service.validate_stock_entry_trace(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)
        self.assertFalse(self.data[LEDGER])

    def test_native_trace_cannot_omit_or_double_a_declared_increment(self):
        self.declare(5,'D1');self.declare(5,'D2');entry=self.make_receipt()
        trace=self.get_trace(entry.name);removed=trace.lines.pop();trace.save()
        entry.items[0].qty=5;entry.items[0].transfer_qty=5
        with self.assertRaisesRegex(ValueError,'every pending increment'):
            self.trace_service.validate_stock_entry_trace(entry)
        trace.lines.append(removed);trace.lines.append(Row(removed,name='DUPLICATE'));trace.save()
        entry.items[0].qty=15;entry.items[0].transfer_qty=15
        with self.assertRaisesRegex(ValueError,'exact declared increments'):
            self.trace_service.validate_stock_entry_trace(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)

    def test_old_receipt_cannot_be_cancelled_during_pending_topup(self):
        self.declare()
        with self.assertRaisesRegex(ValueError,'later production top-ups'):
            self.topups.protect_receipt_cancellation(self.doc('Stock Entry','BASE'))

    def test_later_ledger_activity_blocks_reversal_even_if_quantity_is_restored(self):
        self.declare();entry=self.make_receipt();self.submit(entry)
        self.add(LEDGER,'LATER',source_handling_unit='BIN',creation='2026-12-18 10:00:01',reference_doctype='OTHER',reference_name='OTHER')
        with self.assertRaisesRegex(ValueError,'Later stock activity'):
            self.topups.protect_receipt_cancellation(entry)

    def test_matching_batch_posts_and_different_expiry_is_rejected(self):
        self.batched=True;self.add('Batch','B1',item='ITEM',expiry_date='2027-01-01')
        self.data[HU]['BIN'].update(batch_no='B1',expiry_date='2028-01-01')
        with self.assertRaisesRegex(ValueError,'expiry differs'):self.declare(planned_batch='B1')
        self.data[HU]['BIN'].expiry_date='2027-01-01'
        self.declare(planned_batch='B1');entry=self.make_receipt();self.submit(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,45)
        self.assertEqual(self.data[HU]['BIN'].batch_no,'B1')
        self.assertEqual(self.data[HU]['BIN'].expiry_date,'2027-01-01')

    def test_certified_topup_requires_policy_and_existing_coverage_for_original_stock(self):
        rules=[Row(operation='Pack',certificate_type='CERT',action='Issue')]
        self.master.certificate_output_rules=rules;self.data['CFG Kanban Master']['PROD'].certificate_output_rules=rules
        self.add('CFG Process Certificate Set','SET',members=[Row(certificate_type='CERT',revision_snapshot=1)])
        definition=self.add('CFG Process Certificate Type','CERT',merge_policy='Block Merge')
        self.data[HU]['BIN'].process_certificate_set='SET'
        with self.assertRaisesRegex(ValueError,'policy blocks'):self.declare()
        definition.db_set('merge_policy','Identical Active Set Required')
        self.identity.certificate_requirement_covered.return_value=False
        with self.assertRaisesRegex(ValueError,'undercovered'):self.declare()
        self.identity.certificate_requirement_covered.side_effect=lambda unit,*args:unit.current_qty==40
        self.declare(5,'D1');self.declare(5,'D2');entry=self.make_receipt()
        entry.items[0].to_process_certificate_set='SET';entry.save()
        self.submit(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,50)
        self.assertEqual(self.data[HU]['BIN'].process_certificate_set,'SET')

    def test_cancelling_topup_revokes_only_its_exact_posting_certificates(self):
        self.declare();entry=self.make_receipt();self.submit(entry)
        for name,posting,source in [('EARLIER','BASE','BASE'),('ISSUED','SE','SE'),('RETAINED','SE','EARLIER')]:
            self.add('CFG Process Certificate',name,status='Active',kanban_cycle='PROD-CYCLE',handling_unit='BIN',
                posting_stock_entry=posting,source_reference_doctype='CFG Process Certificate' if name=='RETAINED' else 'Stock Entry',source_reference_name=source)
        namespace=functions('services/production_certificates.py',{'revoke_cancelled_stock_entry_certificates'},
            dict(frappe=self.frappe,now_datetime=lambda:'2026-12-17 10:10:00'))
        namespace['revoke_cancelled_stock_entry_certificates'](entry)
        proofs=self.data['CFG Process Certificate']
        self.assertEqual(proofs['EARLIER'].status,'Active')
        self.assertEqual(proofs['ISSUED'].status,'Revoked')
        self.assertEqual(proofs['RETAINED'].status,'Revoked')

    def test_new_unused_tag_path_still_creates_its_own_stock_identity(self):
        self.output.declare_output('STATION','WO',5,'D1',tag_code='NEW',operator_session_token='TOKEN')
        self.assertFalse(self.data[CLAIM])
        entry=self.make_receipt();self.submit(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)
        self.assertEqual(self.data[HU]['NEW'].current_qty,5)
        self.assertEqual(next(iter(self.declarations.values())).handling_unit,'NEW')

    def test_claim_controller_rejects_manual_and_forged_flag_writes(self):
        path=ROOT/'cfg_kanban/doctype/cfg_kanban_production_output_claim/cfg_kanban_production_output_claim.py'
        node=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.ClassDef))
        namespace=dict(Document=self.Doc,frappe=self.frappe)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(path),'exec'),namespace)
        doc=namespace['CFGKanbanProductionOutputClaim'](dict(doctype=CLAIM))
        doc.flags.controlled_output_declaration=True
        with self.assertRaisesRegex(ValueError,'controlled production'):doc.validate()
        with self.topups.writing():doc.validate()

    def test_hold_query_uses_current_sql_and_releases_only_for_own_receipt(self):
        import sqlite3
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.execute('create table `tabCFG Kanban Production Output Claim` (name text,stock_tag text,status text,active_tag_key text)')
        db.executemany('insert into `tabCFG Kanban Production Output Claim` values (?,?,?,?)',
            [('LIVE','BIN','Pending','KEY'),('OLD','OTHER','ERP Posted',None),('CANCELLED','OTHER','Cancelled',None)])
        self.frappe.db.sql=lambda query,args,**kw:[Row(name=r[0]) for r in db.execute(query.replace('%s','?').replace(' for update',''),args)]
        self.topups.assert_no_pending_movement(['OTHER'])
        with self.assertRaisesRegex(ValueError,'held for pending'):self.topups.assert_no_pending_movement(['BIN'])
        mark=self.topups.POSTING.set('LIVE')
        try:self.topups.assert_no_pending_movement(['BIN'])
        finally:self.topups.POSTING.reset(mark)
        self.assertIsNone(self.topups.POSTING.get())

    def test_parallel_reports_cannot_overrun_same_work_order_budget(self):
        barrier=threading.Barrier(2);results=[]
        def report(token):
            self.local.transaction=True;self.local.held=[]
            try:
                barrier.wait(timeout=3);self.declare(15,token);results.append('declared')
            except ValueError as error:
                self.assertIn('exceeds reported good',str(error));results.append('denied')
            finally:
                for lock in reversed(self.local.held):lock.release()
        threads=[threading.Thread(target=report,args=(token,)) for token in ('D1','D2')]
        for thread in threads:thread.start()
        for thread in threads:thread.join(timeout=5);self.assertFalse(thread.is_alive())
        self.assertEqual(sorted(results),['declared','denied'])
        self.assertEqual(sum(row.qty for row in self.declarations.values()),15)
        self.assertEqual(len(self.data[CLAIM]),1)

    def test_invalid_whole_uom_quantity_does_not_create_a_claim(self):
        self.add('UOM','Nos',must_be_whole_number=1)
        with self.assertRaisesRegex(ValueError,'whole quantities'):self.declare(2.5)
        self.assertFalse(self.data[CLAIM]);self.assertFalse(self.declarations)

    def test_reversing_later_topup_allows_reversing_earlier_receipt(self):
        self.declare(5,'D1');first=self.make_receipt('SE1');self.submit(first)
        self.clock='2026-12-17 10:01:00'
        self.declare(5,'D2');second=self.make_receipt('SE2');self.submit(second)
        self.assertEqual(self.data[HU]['BIN'].current_qty,50)
        with self.assertRaisesRegex(ValueError,'changed'):
            self.topups.protect_receipt_cancellation(first)
        self.topups.protect_receipt_cancellation(second);second.db_set('docstatus',2)
        self.trace_service.reverse_stock_entry_trace(second);self.output.reverse_receipt(second)
        self.assertEqual(self.data[HU]['BIN'].current_qty,45)
        self.topups.protect_receipt_cancellation(first);first.db_set('docstatus',2)
        self.trace_service.reverse_stock_entry_trace(first);self.output.reverse_receipt(first)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)
        self.assertEqual(self.data[HU]['BIN'].identity_state,'Active')

    def test_customer_make_to_order_stock_cannot_mix_different_work_orders(self):
        self.data['CFG Kanban Cycle']['PROD-CYCLE'].production_policy='Customer Make-to-Order'
        with self.assertRaisesRegex(ValueError,'original Work Order'):self.declare()
        self.assertFalse(self.data[CLAIM])
        self.data[HU]['BIN'].update(work_order='WO',kanban_cycle='PROD-CYCLE')
        self.declare();entry=self.make_receipt();self.submit(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,45)

    def test_pending_new_topup_blocks_reversal_of_earlier_posted_increment(self):
        self.declare(5,'D1');first=self.make_receipt('SE1');self.submit(first)
        self.declare(5,'D2')
        with self.assertRaisesRegex(ValueError,'held for pending'):
            self.topups.protect_receipt_cancellation(first)

    def test_submitted_topup_uses_persisted_erp_batch_when_hook_row_is_stale(self):
        self.batched=True;self.add('Batch','B1',item='ITEM',expiry_date='2027-01-01')
        self.data[HU]['BIN'].update(batch_no='B1',expiry_date='2027-01-01')
        self.declare(planned_batch='B1');entry=self.make_receipt()
        self.jobs[0].status='Completed';self.output.authorize_posting(entry,self.profile,self.session)
        self.output.validate_receipt(entry);self.trace_service.validate_stock_entry_trace(entry)
        self.data['Stock Entry Detail']={entry.items[0].name:Row(name=entry.items[0].name,batch_no='B1',serial_and_batch_bundle=None)}
        entry.db_set('docstatus',1);entry.items[0].batch_no=None
        self.feedback(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,45)
        self.assertEqual(self.data[HU]['BIN'].batch_no,'B1')

    def test_different_authoritative_erp_batch_cannot_top_up_saved_tag(self):
        self.batched=True;self.add('Batch','B1',item='ITEM',expiry_date='2027-01-01')
        self.data[HU]['BIN'].update(batch_no='B1',expiry_date='2027-01-01')
        self.declare(planned_batch='B1');entry=self.make_receipt()
        self.jobs[0].status='Completed';self.output.authorize_posting(entry,self.profile,self.session)
        self.output.validate_receipt(entry);self.trace_service.validate_stock_entry_trace(entry)
        self.data['Stock Entry Detail']={entry.items[0].name:Row(name=entry.items[0].name,batch_no='B2',serial_and_batch_bundle=None)}
        entry.db_set('docstatus',1)
        with self.assertRaisesRegex(ValueError,'Batch changed'):self.feedback(entry)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)
        self.assertFalse(self.data[LEDGER])

    def test_stale_worker_metadata_is_rejected_before_reserving_a_tag(self):
        self.frappe.get_meta=lambda doctype:Row(has_field=lambda name:not (doctype==DECL and name=='production_output_claim'))
        with self.assertRaisesRegex(ValueError,'Migrate, clear cache and restart'):self.declare()
        self.assertFalse(self.data[CLAIM]);self.assertFalse(self.declarations)
        self.assertEqual(self.data[HU]['BIN'].current_qty,40)
