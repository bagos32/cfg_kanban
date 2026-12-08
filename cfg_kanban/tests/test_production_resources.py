"""Four-resource pilot over real material-run/QC services; in-memory native doubles.

No native ERP site is connected. SQL transaction/isolation and scanner hardware
acceptance remain explicit deployed-site checks, not claims from this fixture.
"""
import contextlib
import copy
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import threading
import types
import unittest
from unittest.mock import patch
from cfg_kanban.tests.test_operation_hoppers import HopperHarness,Doc as BaseDoc,Row
from cfg_kanban.services import production_resource_model as model

ROOT=Path(__file__).resolve().parents[1]

class Doc(BaseDoc):
    def as_dict(self,**kw):return {k:v for k,v in self.items()if k!='owner'}
    def is_new(self):return self.name not in self.owner.data.get(self.doctype,{})
    def get_doc_before_save(self):return self.get('_before')
    def save(self,**kw):return self.insert(**kw)
    def insert(self,**kw):
        if self.doctype=='CFG Kanban Process Task':self.setdefault('execution_values',[])
        if self.doctype=='CFG Kanban Resource Cycle':
            for row in self.owner.data.get(self.doctype,{}).values():
                if row.name!=self.name and row.active_resource_key and row.active_resource_key==self.active_resource_key:raise ValueError('Concurrent occupancy')
        self.setdefault('name',self.doctype+'-'+str(len(self.owner.data.get(self.doctype,{}))+1))
        self.modified=self.owner.clock();self.owner.data.setdefault(self.doctype,{})[self.name]=self
        return self
    def db_set(self,values,value=None,**kw):
        self.update(values if isinstance(values,dict)else{values:value})
        if kw.get('update_modified',True):self.modified=self.owner.clock()
    def set(self,k,v):self[k]=v
    def append(self,k,v):self.setdefault(k,[]).append(Row(v))

class ResourceHarness(HopperHarness):
    def setUp(self):
        super().setUp();self.tick=dt.datetime(2026,12,8,10);self.serial=0;self.locks=[];self.callback=[];self.roles='System Manager';self.current_token='FILL';self.mutex=threading.RLock()
        f=self.modules['frappe'];self.f=f;f._dict=Row;f.PermissionError=PermissionError;f.UniqueValidationError=type('Unique', (Exception,),{});f.session=Row(user='office');f.conf=Row();f.local=Row(site='test',request=None)
        f.throw=self.throw;f.only_for=lambda *a:None if self.roles=='System Manager'else self.throw('Administrator only',PermissionError)
        f.as_json=lambda x:json.dumps(x,default=str);f.parse_json=lambda x:json.loads(x)if isinstance(x,str)else x
        f.get_doc=self.get_doc;f.get_all=self.get_all;f.db.get_value=self.get_value;f.db.sql=self.sql
        f.db.count=lambda doctype,filters:len(self.get_all(doctype,filters))
        f.db.after_commit=Row(add=self.callback.append);f.cache=Row(set_value=lambda *a,**kw:None)
        self.modules['frappe.utils'].now_datetime=self.clock
        self.modules['cfg_kanban.services.idempotency'].canonical_key=lambda *parts:hashlib.sha256(json.dumps(parts,default=str).encode()).hexdigest()
        f.parse_json=json.loads
        dynamic=types.ModuleType('cfg_kanban.services.dynamic_forms');dynamic.definitions=lambda *a,**kw:[];dynamic.normalized_values=lambda r,v:[];dynamic.validate_values=lambda *a:None
        adhoc=types.ModuleType('cfg_kanban.services.adhoc_tasks');adhoc.company_allowed=lambda profile,company,*a:profile.company==company and profile.active
        adhoc.scoped=lambda profile,company,role,station:profile.company==company and profile.active and role in {r.responsibility for r in profile.responsibilities}and(not profile.allowed_workstations or station in {r.workstation for r in profile.allowed_workstations})
        access=types.ModuleType('cfg_kanban.services.task_access');access.workstation_allowed=lambda w,p:not p.allowed_workstations or not w or w in {r.workstation for r in p.allowed_workstations}
        cancel=types.ModuleType('cfg_kanban.services.production_cancellation');cancel.assert_cycle_not_under_cancellation=lambda *a:None
        f.utils=Row();util=self.modules['frappe.utils'];util.cint=lambda x:int(x or 0);util.get_datetime=lambda x:dt.datetime.fromisoformat(str(x));util.add_to_date=lambda date,**kw:date+dt.timedelta(**kw)
        self.profiles={}
        for key,employee,ops,roles in [('FILL','F', ['Rinse'],['Floor']),('PACK','P',['Pack'],['Floor']),('QC','Q',['Rinse'],['QC']),('VERIFY','V',[],['QC','Floor']),('OTHER','X',['Rinse'],['Floor'])]:
            self.profiles[key]=Row(name=employee,employee=employee,company='OTHER'if key=='OTHER'else'CFG',active=1,kanban_role='Supervisor'if key=='VERIFY'else'Operator',responsibilities=[Row(responsibility=r)for r in roles],allowed_operations=[Row(operation=o)for o in ops],allowed_workstations=[],can_start=1,can_complete=1,can_partial_complete=1,can_verify_tasks=int(key=='VERIFY'),can_override=int(key=='VERIFY'))
        self.modules['cfg_kanban.services.operator_auth'].require_operator=self.require
        def record(event,**values):
            row=self.doc('CFG Kanban Event','E'+str(len(self.data.get('CFG Kanban Event',{}))+1),event_type=event,payload_json=f.as_json(values.get('payload')or{}),idempotency_key=values.get('idempotency_key'));self.events.append((event,values));return row
        self.modules['cfg_kanban.services.events'].record=record
        extra={m.__name__:m for m in [dynamic,adhoc,access,cancel]};self.ext=patch.dict(sys.modules,extra);self.ext.start();self.addCleanup(self.ext.stop)
        # Load into module slots so every runtime hook shares this fixture's Frappe.
        self.resources=self.load('production_resources');self.tasks=self.load('process_tasks')
        self.extra=patch.dict(sys.modules,{'cfg_kanban.services.production_resources':self.resources,'cfg_kanban.services.process_tasks':self.tasks});self.extra.start();self.addCleanup(self.extra.stop)
        self.rinse.status='Ready';self.pack.status='Ready';self.rinse.started_on=None;self.pack.started_on=None
        self.rinse.operator='F';self.pack.operator='P';self.rinse.runtime_allocation='ALLOC-F';self.rinse.target_qty=100;self.pack.target_qty=100
        for cycle in ('RINSE','PACK'):self.data['CFG Kanban Cycle'][cycle].update(company='CFG',kanban_master='MASTER',item_code='SKU',stock_uom='Nos',batch_no='B1',started_on=self.tick)
        master=self.data['CFG Kanban Master']['MASTER'];master.item_code='SKU';master.process_task_profiles=[]
        self.profile=Doc(owner=self,task_key='HOPPER-QC',task_name='Hopper specific QC',sequence=1,task_category='Quality',task_type='QC',task_scope='Resource Cycle',trigger_point='Before WIP Release',linked_operation='Rinse',mandatory=1,blocking=1,responsible_role='QC',workstation=None,asset=None,qc_controlled=1,test_method='TEST',specification_reference='SPEC-1',allow_conditional_release=1,checklist='',require_supervisor_verification=1,completion_rule='Supervisor Verified',reuse_while_valid=0,validity_duration_hours=0,enable_sample_traveller=1)
        master.process_task_profiles=[self.profile]
        self.doc('CFG Kanban Production Resource Type','Hopper',active=1,shape='Hopper')
        self.doc('Item','SKU',stock_uom='Nos',uoms=[Row(uom='Box',conversion_factor=10)])
        for n in range(1,5):
            if n>2:self.doc('CFG Kanban Handling Unit','HU-'+str(n),handling_unit_id='HOPPER_'+str(n),tag_kind='Reusable Container',handling_unit_type='Hopper',reusable_container_role='Production Output Container',inventory_company='CFG',current_warehouse='Production',identity_state='Active',quality_state='Released',movement_state='Empty',operation_wip_qty=0,operation_wip_reserved_qty=0)
            unit=self.data['CFG Kanban Handling Unit']['HU-'+str(n)];unit.production_resource='R'+str(n)
            self.doc(self.resources.RESOURCE,'R'+str(n),resource_name='Hopper '+str(n),resource_type='Hopper',active=1,company='CFG',kanban_master='MASTER',handling_unit=unit.name,capacity=10,capacity_uom='Nos',capacity_stock_qty=10,stock_uom='Nos',filling_operation='Rinse',consuming_operation='Pack',require_qc_release=1,qc_task_key='HOPPER-QC',allow_partial_withdrawal=1,require_empty_confirmation=1,require_cleaning_before_refill=1,readiness_state='Available',hold_kind=None,qr_payload='CFG:RESOURCE:R'+str(n),resource_sequence=n,state_since=self.tick)
        def append(cycle,kind,qty,**kw):self.wip.append(((cycle,kind,qty),kw));return self.doc('CFG Kanban WIP Ledger','W'+str(len(self.wip)),kanban_cycle=cycle,transaction_type=kind,qty=qty,**kw)
        self.modules['cfg_kanban.services.wip'].append_entry=append
    def clock(self):self.serial+=1;return self.tick+dt.timedelta(microseconds=self.serial)
    @staticmethod
    def throw(message,exc=ValueError):raise exc(message)
    def doc(self,doctype,name,**values):
        values.setdefault('modified','2026-12-08 10:00:00')
        row=Doc(values,doctype=doctype,name=name,owner=self);self.data.setdefault(doctype,{})[name]=row;return row
    def get_doc(self,doctype,name=None,**kw):
        if isinstance(doctype,dict):return Doc(doctype,owner=self)
        return self.data[doctype][name]
    def get_value(self,doctype,name,field,*args,**kw):
        row=next(iter(self.get_all(doctype,name)),None)if isinstance(name,dict)else self.data.get(doctype,{}).get(name)
        if not row:return None
        return Row({k:row.get(k)for k in field})if isinstance(field,list)else row.get(field)
    def matches(self,row,filters):
        for key,value in (filters or {}).items():
            actual=row.get(key)
            if isinstance(value,(list,tuple)):
                op,rhs=value
                if op=='in'and actual not in rhs:return False
                if op=='not in'and actual in rhs:return False
                if op=='is'and rhs=='set'and not actual:return False
                if op=='is'and rhs=='not set'and actual:return False
            elif actual!=value:return False
        return True
    def sql(self,query,values=None,as_dict=False):
        self.locks.append((query,values))
        match=re.search(r'select \* from `tab([^`]+)` where name=%s',query)
        if match:return [Row(self.data[match.group(1)][values])]if values in self.data.get(match.group(1),{})else[]
        return super().sql(query,values,as_dict)
    def require(self,token=None,action=None,operation=None,workstation=None,execution=None,**kw):
        p=self.profiles[token or self.current_token]
        if execution:operation=operation or execution.operation;workstation=workstation or execution.workstation
        flag={'report_progress':'can_partial_complete','override':'can_override','task_verify':'can_verify_tasks','task_start':'can_start','task_complete':'can_complete'}.get(action)
        if flag and not p.get(flag):raise PermissionError('Action denied')
        if p.allowed_operations and operation and operation not in {r.operation for r in p.allowed_operations}:raise PermissionError('Operation denied')
        return p,Row(name='SESSION-'+p.employee,terminal_user='terminal')
    def make_run(self,name,execution):
        row=super().make_run(name,execution);row.opened_by_operator='F'if execution.operation=='Rinse'else'P';row.runtime_allocation=None;return row
    def reserve(self,n=1):
        run=self.make_run('FILL-'+str(len(self.data.get('CFG Kanban Operation Material Run',{}))),self.rinse)
        self.hoppers.prepare_run_hopper(self.rinse,run,'CFG:RESOURCE:R'+str(n));return run
    def fill(self,n=1,qty=8):
        run=self.reserve(n);self.rinse.status='In Progress';self.rinse.started_on=self.clock()
        progress=self.doc('CFG Kanban Operation Progress','PROGRESS-'+run.name,good_qty=qty,processed_qty=qty,operator='F')
        self.hoppers.validate_run_hopper(self.rinse,run,qty,qty);self.hoppers.apply_run_hopper(self.rinse,run,progress)
        run.status='Progress Posted';self.rinse.processed_qty+=qty
        occ=self.data[self.resources.CYCLE][self.data[self.resources.RESOURCE]['R'+str(n)].current_cycle]
        return occ,run
    def qc(self,occ,result='Pass',verify=True):
        task=self.tasks.start_task(occ.qc_task,'QC');self.tasks.complete_task(task.name,'QC',sample_id='S-'+occ.name,qc_result=result,qc_disposition_notes='Observed test result')
        if result!='Fail'and verify:self.tasks.verify_task(task.name,'VERIFY')
        return task
    def action(self,n,action,token='VERIFY',**kw):
        r=self.resources.context('CFG:RESOURCE:R'+str(n),token)
        return self.resources.act(r['resource'],r['qr_payload'],action,'Verified physical operation',kw.pop('event_token','token-'+str(self.serial).zfill(20)),operator_session_token=token,expected_basis=kw.pop('expected_basis',r['basis']),**kw)

class ResourcePilotTests(ResourceHarness):
    def test_four_occupancies_one_master_no_new_work_orders(self):
        rows=[self.fill(n)[0]for n in range(1,5)]
        self.assertEqual(len({r.name for r in rows}),4);self.assertEqual({r.work_order for r in rows},{'WO'});self.assertEqual({r.kanban_master for r in rows},{'MASTER'})
        self.assertEqual(len({r.qc_task for r in rows}),4);self.assertEqual(len(self.data['Work Order']),1)
        self.assertEqual(self.resources.context('CFG:RESOURCE:R1','QC')['status'],'Awaiting QC')
    def test_reservation_does_not_claim_physical_filling_started(self):
        self.reserve();self.assertEqual(self.resources.context('CFG:RESOURCE:R1','FILL')['status'],'Reserved for Filling')
        self.assertEqual(self.rinse.status,'Ready')
    def test_capacity_excess_rejected_before_reporting(self):
        run=self.reserve()
        with self.assertRaisesRegex(ValueError,'capacity'):self.hoppers.validate_run_hopper(self.rinse,run,11,11)
        self.assertEqual(self.data[self.resources.FILL][run.operation_hopper_fill].qty,0)
    def test_qc_independent_and_verification_required(self):
        a,_=self.fill(1);b,_=self.fill(2);self.qc(a,verify=False)
        self.assertEqual(self.resources.context('CFG:RESOURCE:R1','QC')['status'],'Awaiting Verification')
        with self.assertRaisesRegex(ValueError,'released'):self.hoppers.prepare_run_hopper(self.pack,self.make_run('PACK-1',self.pack),'CFG:RESOURCE:R1')
        self.tasks.verify_task(a.qc_task,'VERIFY');self.assertEqual(self.resources.context('CFG:RESOURCE:R1','PACK')['status'],'QC Released')
        self.assertEqual(self.resources.context('CFG:RESOURCE:R2','QC')['status'],'Awaiting QC')
    def test_self_verification_and_out_of_company_denied(self):
        occ,_=self.fill();task=self.qc(occ,verify=False)
        self.profiles['QC'].can_verify_tasks=1
        with self.assertRaisesRegex(ValueError,'different'):self.tasks.verify_task(task.name,'QC')
        with self.assertRaises(PermissionError):self.resources.context('CFG:RESOURCE:R1','OTHER')
    def test_fail_retains_cycle_hold_and_retest_history(self):
        occ,_=self.fill();task=self.qc(occ,'Fail');self.assertEqual(self.data['CFG Kanban Cycle']['RINSE'].status,'Hold')
        with self.assertRaises(ValueError):self.hoppers.prepare_run_hopper(self.pack,self.make_run('PACK-1',self.pack),'CFG:RESOURCE:R1')
        self.tasks.reset_qc_for_retest(task.name,'VERIFY','New representative sample');self.assertEqual(task.qc_attempt,2);self.assertEqual(len(json.loads(task.qc_attempt_history)),1)
        self.qc(occ);self.assertEqual(self.resources.context('CFG:RESOURCE:R1','PACK')['status'],'QC Released')
    def test_retest_does_not_clear_unrelated_manual_hold(self):
        occ,_=self.fill();task=self.qc(occ,'Fail');self.tasks.reset_qc_for_retest(task.name,'VERIFY','Retest')
        self.data['CFG Kanban Cycle']['RINSE'].exception='MANUAL-HOLD'
        self.qc(occ);self.assertEqual(self.data['CFG Kanban Cycle']['RINSE'].status,'Hold')
    def test_partial_withdrawal_and_empty_cleaning_gates(self):
        occ,_=self.fill();self.qc(occ);run=self.make_run('PACK-1',self.pack);self.hoppers.prepare_run_hopper(self.pack,run,'CFG:RESOURCE:R1')
        self.pack.status='In Progress';self.hoppers.validate_run_hopper(self.pack,run,3,3);self.hoppers.apply_run_hopper(self.pack,run,Row(name='P1',processed_qty=3,good_qty=3));self.assertEqual(occ.remaining_qty,5)
        with self.assertRaises(ValueError):self.reserve()
        run=self.make_run('PACK-2',self.pack);self.hoppers.prepare_run_hopper(self.pack,run,'CFG:RESOURCE:R1');self.hoppers.apply_run_hopper(self.pack,run,Row(name='P2',processed_qty=5,good_qty=5))
        self.assertEqual(occ.status,'Empty Confirmation');self.assertTrue(occ.active_resource_key)
        with self.assertRaises(ValueError):self.action(1,'Confirm Cleaning')
        self.action(1,'Confirm Empty',physical_qty=0);self.assertEqual(occ.status,'Cleaning Required')
        self.action(1,'Confirm Cleaning');self.assertEqual(occ.status,'Closed');self.assertIsNone(occ.active_resource_key)
        next_cycle,_=self.fill();self.assertNotEqual(next_cycle.qc_task,occ.qc_task);self.assertEqual(self.data[self.resources.TASK][next_cycle.qc_task].qc_result,'Pending')
    def test_reserved_consumption_cannot_start_after_qc_or_hold_changes(self):
        occ,_=self.fill();self.qc(occ);run=self.make_run('PACK-1',self.pack);self.hoppers.prepare_run_hopper(self.pack,run,'CFG:RESOURCE:R1');self.pack.open_material_run=run.name
        self.assertEqual(self.resources.context('CFG:RESOURCE:R1','PACK')['status'],'Reserved for Consumption')
        self.action(1,'Maintenance Hold')
        with self.assertRaises(ValueError):self.hoppers.assert_hopper_prepared(self.pack)
    def test_partial_disabled_and_conflicting_consumer(self):
        r=self.data[self.resources.RESOURCE]['R1'];r.allow_partial_withdrawal=0;occ,_=self.fill();self.qc(occ)
        run=self.make_run('PACK-1',self.pack);self.hoppers.prepare_run_hopper(self.pack,run,'CFG:RESOURCE:R1')
        with self.assertRaises(ValueError):self.hoppers.validate_run_hopper(self.pack,run,2,2)
        with self.assertRaises(ValueError):self.hoppers.prepare_run_hopper(self.pack,self.make_run('PACK-2',self.pack),'CFG:RESOURCE:R1')
    def test_outflow_uom_and_exact_wip_trace_no_stock_entry(self):
        occ,_=self.fill();self.qc(occ);self.action(1,'Record Outflow',quantity=2,quantity_uom='Nos',outflow_kind='Sample')
        self.assertEqual(occ.remaining_qty,6);last=self.wip[-1];self.assertEqual(last[0],('MAIN','Rejected',2));self.assertEqual(last[1]['resource_cycle'],occ.name)
        with self.assertRaises(ValueError):self.action(1,'Record Outflow',quantity=1,quantity_uom='Kg',outflow_kind='Loss')
        self.assertNotIn('Stock Entry',self.data)
    def test_duplicate_exception_request_and_stale_occupancy_basis(self):
        context=self.resources.context('CFG:RESOURCE:R1','VERIFY');token='stable-resource-action-001'
        args=dict(resource_name='R1',resource_scan=context['qr_payload'],action='Maintenance Hold',reason='Breakdown',event_token=token,expected_basis=context['basis'],operator_session_token='VERIFY')
        self.resources.act(**args);count=len(self.events);self.assertTrue(self.resources.act(**args)['duplicate']);self.assertEqual(len(self.events),count)
        with self.assertRaises(ValueError):self.resources.act(**dict(args,event_token='new-resource-action-002',action='Clear Operational Hold',physical_qty=0))
    def test_operator_cannot_override_and_no_manual_quantity_restore(self):
        with self.assertRaises(PermissionError):self.action(1,'Maintenance Hold',token='FILL')
        occ,_=self.fill();self.qc(occ);self.action(1,'Report Discrepancy',token='FILL')
        with self.assertRaises(ValueError):self.action(1,'Clear Operational Hold',physical_qty=10)
        self.assertEqual(occ.remaining_qty,8)
    def test_complete_disposal_retains_failed_qc_and_uses_independent_verifier(self):
        occ,_=self.fill();task=self.qc(occ,'Fail');self.action(1,'Record Outflow',quantity=8,quantity_uom='Nos',outflow_kind='Reject')
        with self.assertRaises(ValueError):self.action(1,'Confirm Empty',physical_qty=0)
        self.action(1,'Close Disposed QC');self.assertEqual(task.status,'Disposed');self.assertEqual(task.qc_result,'Fail');self.assertFalse(model.qc_released(task))
        self.action(1,'Confirm Empty',physical_qty=0);self.action(1,'Confirm Cleaning');self.assertEqual(occ.status,'Closed')
    def test_item_conversion_and_snapshot_stays_effective(self):
        r=self.data[self.resources.RESOURCE]['R1'];r.capacity=1;r.capacity_uom='Box'
        self.assertEqual(self.resources._capacity(r,self.data['CFG Kanban Master']['MASTER']),10)
        occ,_=self.fill();r.capacity=100
        self.assertEqual(json.loads(occ.policy_json)['capacity'],1);self.assertAlmostEqual(model.percentage(8,10),80)
    def test_two_simultaneous_claims_are_serialised_by_physical_slot_contract(self):
        barrier=threading.Barrier(2);results=[]
        def attempt():
            barrier.wait()
            try:
                with self.mutex:self.reserve()
                results.append('reserved')
            except ValueError:results.append('denied')
        threads=[threading.Thread(target=attempt)for _ in range(2)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(sorted(results),['denied','reserved']);self.assertEqual(len(self.data[self.resources.CYCLE]),1)
        self.assertTrue(any('tabCFG Kanban Handling Unit`'in q and 'for update'in q for q,v in self.locks))
    def test_non_hopper_type_uses_same_controlled_lifecycle(self):
        self.data['CFG Kanban Handling Unit']['HU-1'].handling_unit_type='Other';self.data[self.resources.RESOURCE]['R1'].resource_type='Tank'
        occ,_=self.fill();self.qc(occ);self.assertEqual(occ.remaining_qty,8)
    def test_board_state_uses_actual_quantity_not_elapsed_time(self):
        occ,_=self.fill();self.tick+=dt.timedelta(hours=4);info=self.resources.context('CFG:RESOURCE:R1','QC')
        self.assertEqual(info['remaining_qty'],8);self.assertEqual(info['status'],'Awaiting QC')

    def test_completed_filling_cycle_retains_released_wip_until_work_order_closes(self):
        occ,_=self.fill();self.qc(occ);self.data['CFG Kanban Cycle']['RINSE'].status='Completed'
        self.assertEqual(self.resources.context('CFG:RESOURCE:R1','PACK')['status'],'QC Released')
        run=self.make_run('PACK-AFTER-FILL-CLOSED',self.pack);self.hoppers.prepare_run_hopper(self.pack,run,'CFG:RESOURCE:R1')
        self.assertEqual(occ.active_consuming_run,run.name)
        self.order.status='Closed'
        with self.assertRaises(ValueError):self.hoppers.validate_run_hopper(self.pack,run,2,2)
    def test_cancelled_unstarted_fill_keeps_physical_empty_and_cleaning_gates(self):
        run=self.reserve();self.hoppers.cancel_run_hopper(run.name,'Wrong resource selected');occ=self.resources._active(self.data[self.resources.RESOURCE]['R1'])
        self.assertEqual(occ.status,'Empty Confirmation');self.assertIsNone(occ.qc_task)
        self.action(1,'Confirm Empty',physical_qty=0);self.action(1,'Confirm Cleaning')
        self.assertIsNone(self.data[self.resources.RESOURCE]['R1'].current_cycle)
    def test_no_qc_policy_still_requires_actual_filling_and_gate_completion(self):
        resource=self.data[self.resources.RESOURCE]['R1'];resource.require_qc_release=0;resource.require_empty_confirmation=0;resource.require_cleaning_before_refill=0
        occ,_=self.fill();self.assertIsNone(occ.qc_task);self.assertEqual(occ.status,'Ready for Consumption')
        run=self.make_run('PACK-NO-QC',self.pack);self.hoppers.prepare_run_hopper(self.pack,run,'CFG:RESOURCE:R1');self.hoppers.apply_run_hopper(self.pack,run,Row(name='P-NO-QC',processed_qty=8,good_qty=8))
        self.assertEqual(occ.status,'Closed');self.assertIsNone(resource.current_cycle)
    def test_qc_configuration_is_captured_for_each_occupancy(self):
        occ,_=self.fill();task=self.data[self.resources.TASK][occ.qc_task]
        self.profile.specification_reference='NEW-SPEC';self.profile.require_supervisor_verification=0
        self.assertEqual(task.specification_reference,'SPEC-1');self.assertTrue(task.verification_required)
        self.assertEqual(json.loads(occ.policy_json)['qc_profile']['specification_reference'],'SPEC-1')
    def test_get_only_documents_work_in_pure_state_model(self):
        class Document:
            def __init__(self,row):self.row=row
            def get(self,key,default=None):return self.row.get(key,default)
        occ,_=self.fill();r=self.data[self.resources.RESOURCE]['R1'];fill=self.data[self.resources.FILL][occ.hopper_fill]
        facts=dict(resource=Document(r),occupancy=Document(occ),fill=Document(fill),task=Document(self.data[self.resources.TASK][occ.qc_task]),policy=json.loads(occ.policy_json),unit=Document(self.data[self.resources.HU]['HU-1']))
        self.assertEqual(model.state(**facts)[0],'Awaiting QC')
        r.hold_kind='Maintenance Hold';self.assertEqual(model.state(**facts)[0],'Maintenance Hold');r.hold_kind=None
        fill.current_handling_unit='OTHER';self.assertEqual(model.state(**facts)[0],'Reconciliation Required')
    def test_qc_evidence_cannot_be_borrowed_from_another_occupancy(self):
        a,_=self.fill(1);b,_=self.fill(2);self.qc(b);a.qc_task=b.qc_task
        self.assertEqual(self.resources.context('CFG:RESOURCE:R1','PACK')['status'],'Reconciliation Required')
        with self.assertRaises(ValueError):self.hoppers.prepare_run_hopper(self.pack,self.make_run('PACK-MISMATCH',self.pack),'CFG:RESOURCE:R1')
    def test_packing_operator_can_report_discrepancy_without_filling_role(self):
        self.fill();self.action(1,'Report Discrepancy',token='PACK')
        self.assertEqual(self.data[self.resources.RESOURCE]['R1'].hold_kind,'Reconciliation Required')
    def test_generic_handling_unit_form_cannot_remove_registry_or_edit_reported_balance(self):
        unit=self.data[self.resources.HU]['HU-1'];unit._before=Row(unit);unit.production_resource=None
        with self.assertRaises(PermissionError):self.resources.protect_unit(unit)
        unit.production_resource='R1';unit.operation_wip_qty=99
        with self.assertRaises(PermissionError):self.resources.protect_unit(unit)
    def test_resource_qc_cannot_be_edited_through_generic_document_save(self):
        occ,_=self.fill();task=self.data[self.resources.TASK][occ.qc_task]
        with self.assertRaises(PermissionError):self.resources.protect_qc_task(task)
        task._before=Row(task);task.resource_cycle='OTHER'
        with self.assertRaises(PermissionError):self.resources.protect_qc_task(task)
    def test_resource_settings_validate_real_operation_pair_and_item_units(self):
        master=self.data['CFG Kanban Master']['MASTER'];master.production_material_mode='Skip WIP Transfer'
        master.operation_profiles=[Row(operation='Rinse',material_run_hopper_mode='Fill Hopper',material_run_control='Required Before Progress',output_reporting_mode='Incremental',material_run_hopper_warehouse='Production',handoff_mode='Digital Quantity Handoff',destination_operation='Pack'),
            Row(operation='Pack',material_run_hopper_mode='Consume Hopper',material_run_control='Required Before Progress',output_reporting_mode='Incremental',material_run_hopper_warehouse='Production',dependency_operation='Rinse',start_rule='Minimum Qty Available')]
        resource=self.data[self.resources.RESOURCE]['R1'];resource._before=Row(resource)
        self.resources.validate_resource(resource);self.assertEqual(resource.capacity_stock_qty,10)
        resource.capacity_uom='Litre'
        with self.assertRaisesRegex(ValueError,'conversion'):self.resources.validate_resource(resource)
        resource.capacity_uom='Nos';resource.handling_unit='HU-2'
        with self.assertRaises(ValueError):self.resources.validate_resource(resource)
    def test_admin_cannot_edit_system_resource_state_or_reconfigure_occupied_slot(self):
        resource=self.data[self.resources.RESOURCE]['R1'];resource._before=Row(resource);resource.readiness_state='Available';resource.hold_kind='Maintenance Hold'
        with self.assertRaises(PermissionError):self.resources.validate_resource(resource)
        resource.hold_kind=None;self.fill();resource._before=Row(resource);resource.capacity=20
        with self.assertRaisesRegex(ValueError,'active occupancy'):self.resources.validate_resource(resource)
    def test_outflow_retry_creates_one_wip_entry_and_does_not_raise_balance(self):
        occ,_=self.fill();self.qc(occ);context=self.resources.context('CFG:RESOURCE:R1','VERIFY')
        args=dict(resource_name='R1',resource_scan=context['qr_payload'],action='Record Outflow',reason='QC sample taken',event_token='same-outflow-request-001',quantity=1,quantity_uom='Nos',outflow_kind='Sample',expected_basis=context['basis'],operator_session_token='VERIFY')
        self.resources.act(**args);count=len(self.wip);self.resources.act(**args)
        self.assertEqual(len(self.wip),count);self.assertEqual(occ.remaining_qty,7)

    def test_passing_second_resource_cannot_clear_first_resources_pending_retest_hold(self):
        a,_=self.fill(1);b,_=self.fill(2);task=self.qc(a,'Fail');self.tasks.reset_qc_for_retest(task.name,'VERIFY','New sample')
        self.qc(b);self.assertEqual(self.data['CFG Kanban Cycle']['RINSE'].status,'Hold')
        self.qc(a);self.assertNotEqual(self.data['CFG Kanban Cycle']['RINSE'].status,'Hold')
    def test_qc_private_media_endpoint_checks_current_occupancy_and_company(self):
        from cfg_kanban.tests.test_material_actuals_yield import functions
        occ,_=self.fill();ns=functions('api/media.py',['_authorize_process_task'],{'frappe':self.f,'require_operator':self.require})
        task,profile,session=ns['_authorize_process_task'](occ.qc_task,'QC');self.assertEqual(profile.employee,'Q')
        with self.assertRaises(PermissionError):ns['_authorize_process_task'](occ.qc_task,'OTHER')
        self.data[self.resources.RESOURCE]['R1'].current_cycle=None
        with self.assertRaises(PermissionError):ns['_authorize_process_task'](occ.qc_task,'QC')
    def test_qc_task_form_keeps_original_occupancy_after_source_card_advances(self):
        occ,_=self.fill();self.data['CFG Kanban Cycle']['RINSE'].kanban_card='OLD-CARD';self.data['CFG Kanban Cycle']['RINSE'].batch_no='CHANGED'
        result=self.tasks.task_form(occ.qc_task,'Complete');self.assertEqual(result['production_context']['production_resource'],'R1')
        self.assertEqual(result['production_context']['resource_cycle'],occ.name);self.assertEqual(result['production_context']['batch_no'],'B1')
    def test_corrupt_balance_can_be_reported_and_held_but_never_released(self):
        occ,_=self.fill();fill=self.data[self.resources.FILL][occ.hopper_fill];fill.used_qty=10
        ctx=self.resources.context('CFG:RESOURCE:R1','VERIFY');self.assertIsNone(ctx['remaining_qty']);self.assertEqual(ctx['status'],'Reconciliation Required')
        self.action(1,'Report Discrepancy');self.assertEqual(self.data[self.resources.RESOURCE]['R1'].hold_kind,'Reconciliation Required')
        with self.assertRaises(ValueError):self.action(1,'Clear Operational Hold',physical_qty=0)

    def test_actual_consumption_reporter_is_not_replaced_by_reservation_opener(self):
        occ,_=self.fill();self.qc(occ);run=self.make_run('PACK-DIFFERENT-REPORTER',self.pack)
        self.hoppers.prepare_run_hopper(self.pack,run,'CFG:RESOURCE:R1')
        self.hoppers.apply_run_hopper(self.pack,run,Row(name='PROGRESS-PACK-ACTOR',operator='V',processed_qty=2,good_qty=2))
        self.assertEqual(occ.last_consuming_operator,'V');self.assertEqual(occ.remaining_qty,6)

    def test_other_company_profile_cannot_list_or_enter_registered_execution_paths(self):
        self.resources.assert_execution_scope(self.rinse,self.profiles['FILL'])
        with self.assertRaises(PermissionError):self.resources.assert_execution_scope(self.rinse,self.profiles['OTHER'])
        with self.assertRaises(PermissionError):self.resources.eligible_resources(self.rinse.name,'OTHER')
        self.current_token='OTHER'
        with self.assertRaises(PermissionError):self.hoppers.preview_scanner_hopper(self.rinse.name,'CFG:RESOURCE:R1','OTHER')
    def test_manual_entry_points_enforce_resource_company_before_side_effects(self):
        from cfg_kanban.tests.test_material_actuals_yield import functions
        for file,name in [('services/operation_material_runs.py','start_scanner_run'),('services/operation_material_runs.py','cancel_scanner_run'),('api/operator.py','submit_progress'),('api/operator.py','run_job_card_action')]:
            source=(ROOT/file).read_text();start=source.index('def '+name+'(');body=source[start:source.index('\n\ndef ',start)]
            self.assertIn('assert_execution_scope(execution,profile)',body)

    def test_native_change_observer_records_manual_start_once_per_state(self):
        run=self.reserve();self.rinse.open_material_run=run.name;self.rinse._before=Row(self.rinse);self.rinse.flags=Row()
        self.rinse.status='In Progress';self.rinse.started_on=self.clock()
        self.resources.execution_changed(self.rinse,'on_change');occ=self.resources._active(self.data[self.resources.RESOURCE]['R1'])
        self.assertEqual(occ.status,'Filling');version=occ.modified
        self.resources.execution_changed(self.rinse,'on_update');self.assertEqual(occ.modified,version)
        self.assertEqual(self.rinse.status,'In Progress')

if __name__=='__main__':unittest.main()
