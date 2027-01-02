"""Reject-aware completion contracts; adapters, not native Bench acceptance."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
from types import MethodType, ModuleType
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]


class Row(dict):
    def __getattr__(self,key):return self.get(key)
    def __setattr__(self,key,value):self[key]=value
    def as_dict(self):return dict(self)
    @property
    def items(self):return self.get('items')


def functions(file,names,env):
    tree=ast.parse((ROOT/file).read_text());nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    for n in nodes:n.decorator_list=[]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(ROOT/file),'exec'),env)
    return env


def fail(message,*args):raise ValueError(message)


class TestRejectCompletion(unittest.TestCase):
    def setUp(self):
        self.f=ModuleType('frappe');self.f.throw=fail;self.f.ValidationError=ValueError;self.f._dict=Row
        self.f.db=Mock();self.f.get_all=Mock(side_effect=self.get_all);self.f.get_doc=Mock(side_effect=self.get_doc)
        self.utils=ModuleType('frappe.utils');self.utils.flt=lambda v:float(v or 0);self.utils.cint=lambda v:int(v or 0)
        self.modpatch=patch.dict(sys.modules,{'frappe':self.f,'frappe.utils':self.utils});self.modpatch.start();self.addCleanup(self.modpatch.stop)
        fullname='cfg_kanban.services.production_completion';spec=importlib.util.spec_from_file_location(fullname,ROOT/'services/production_completion.py')
        self.mod=importlib.util.module_from_spec(spec)
        self.modulepatch=patch.dict(sys.modules,{fullname:self.mod});self.modulepatch.start();self.addCleanup(self.modulepatch.stop);spec.loader.exec_module(self.mod)
        self.order=Row(doctype='Work Order',name='MFG-WO-07219',company='A',qty=100,produced_qty=0,process_loss_qty=0,production_item='FG',docstatus=1,status='Not Started',
            operations=[Row(name='OP1',idx=1,completed_qty=99,process_loss_qty=1)])
        self.job=Row(doctype='Job Card',name='PO-JOB13066',work_order=self.order.name,company='A',operation='Pack',operation_id='OP1',for_quantity=100,total_completed_qty=99,process_loss_qty=1,docstatus=1,status='Completed')
        self.rows=[Row(name='P1',process_execution='EXEC',source='Operator',good_qty=99,reject_qty=1,processed_qty=100,correction_request=None,adjustment_proposal=None)]
        self.jobs=[self.job];self.entries=[];self.writes=[]
        self.f.db.get_value.side_effect=self.value
        self.cycle=Row(name='CYCLE',work_order=self.order.name,effective_cycle_qty=100,planned_qty=100)
        self.cycle.db_set=lambda values,**kw:self.cycle.update(values)
        self.event=Mock();events=ModuleType('cfg_kanban.services.events');events.record=self.event
        self.eventpatch=patch.dict(sys.modules,{events.__name__:events});self.eventpatch.start();self.addCleanup(self.eventpatch.stop)

    def get_all(self,dt,**kwargs):
        if dt==self.mod.PROGRESS:return self.rows
        if dt=='CFG Kanban Process Execution':return [Row(name=n,job_card=self.job.name if n=='EXEC' else 'WRONG-JOB') for n in kwargs['filters']['name'][1]]
        if dt=='Job Card':return [Row(name=j.name) for j in self.jobs]
        if dt=='Stock Entry':return [Row(name=e.name) for e in self.entries if e.docstatus==1]
        raise AssertionError((dt,kwargs))

    def get_doc(self,dt,name):
        if dt=='Job Card':return next(j for j in self.jobs if j.name==name)
        if dt=='Work Order':return self.order
        if dt=='Stock Entry':return next(e for e in self.entries if e.name==name)
        raise AssertionError((dt,name))

    def value(self,dt,name,field,*args,**kwargs):
        if dt=='CFG Kanban Process Execution':return self.job.name if name=='EXEC' else 'WRONG-JOB'
        if dt=='CFG Kanban Cycle':return self.order.name
        raise AssertionError((dt,name,field))

    def entry(self,good=99,loss=1,gross=100,docstatus=0,name='MAT-STE-TEST'):
        return Row(doctype='Stock Entry',name=name,company='A',purpose='Manufacture',work_order=self.order.name,docstatus=docstatus,cfg_kanban_cycle='CYCLE',
            fg_completed_qty=gross,process_loss_qty=loss,items=[Row(name='FG-ROW',item_code='FG',t_warehouse='Finished',s_warehouse=None,qty=good,transfer_qty=good,conversion_factor=1,is_finished_item=1)])

    def post(self,entry=None):
        self.entries.append(entry or self.entry(docstatus=1))
        self.order.produced_qty=sum(e['items'][0].transfer_qty for e in self.entries)
        self.order.process_loss_qty=sum(e.process_loss_qty for e in self.entries)
        self.order.status='Completed' if self.order.produced_qty+self.order.process_loss_qty==100 else 'In Process'

    def consumption_entry(self):
        return Row(doctype='Stock Entry',name=None,company='A',purpose='Material Consumption for Manufacture',
            work_order=self.order.name,docstatus=0,cfg_kanban_controlled=1,cfg_kanban_cycle='CYCLE',
            cfg_kanban_job_card=self.job.name,fg_completed_qty=100,
            items=[Row(name='RAW-ROW',item_code='RAW',s_warehouse='WIP',t_warehouse=None,
                qty=80,transfer_qty=80,conversion_factor=1,stock_uom='Kg')])

    def bind_consumption_validator(self,entry):
        ns=functions('services/wip_bin_loads.py',['enable_operation_scoped_consumption_validation'],dict(
            frappe=self.f,flt=self.utils.flt,TOLERANCE=0.000001,MethodType=MethodType,
            _purpose=lambda doc:doc.purpose))
        return ns['enable_operation_scoped_consumption_validation'](entry)

    def test_99_good_one_recorded_reject_balances_unchanged_100(self):
        self.job.docstatus=0;self.job.status='Work In Progress'
        result=self.mod.assert_job_balance(self.job)
        self.assertTrue(result['ready']);self.assertEqual(result['processed_qty'],100)
        self.assertEqual(result['progress'],['P1']);self.assertEqual(self.job.for_quantity,100);self.assertEqual(self.order.qty,100)

    def test_auto_calculated_missing_piece_without_reject_is_not_completion(self):
        self.rows[0].reject_qty=0;self.rows[0].processed_qty=99
        self.assertFalse(self.mod.job_balance(self.job)['ready'])
        with self.assertRaisesRegex(ValueError,'recorded Kanban'):self.mod.assert_job_balance(self.job)

    def test_mismatched_good_processed_or_nonfinite_evidence_is_blocked(self):
        for field,value in [('good_qty',98),('reject_qty',2),('processed_qty',99),('reject_qty',float('nan'))]:
            old=self.rows[0][field];self.rows[0][field]=value
            with self.subTest(field=field):
                try:result=self.mod.job_balance(self.job);self.assertFalse(result['ready'])
                except ValueError:pass
            self.rows[0][field]=old

    def test_different_job_or_unsigned_correction_cannot_supply_loss(self):
        self.rows[0].process_execution='FOREIGN';self.assertFalse(self.mod.job_balance(self.job)['ready'])
        self.rows[0].process_execution=None;self.assertFalse(self.mod.job_balance(self.job)['ready'])
        self.rows[0].process_execution='EXEC';self.rows[0].source='Correction';self.assertFalse(self.mod.job_balance(self.job)['ready'])

    def test_runtime_overview_duplicates_do_not_duplicate_progress_rejects(self):
        result=self.mod.order_balance(self.order)
        self.assertEqual(result['loss_qty'],1);self.assertEqual(result['progress'],['P1'])
        self.assertEqual(self.f.get_all.call_args_list[1].kwargs['filters']['linked_job_card'],self.job.name)

    def test_nonloss_full_good_keeps_old_path_and_partial_is_not_ready(self):
        self.job.process_loss_qty=0;self.job.total_completed_qty=100
        self.assertTrue(self.mod.job_balance(self.job)['ready']);self.assertFalse(self.f.get_all.called)
        self.job.total_completed_qty=99;self.assertFalse(self.mod.job_balance(self.job)['ready'])
        self.order.operations[0].process_loss_qty=0
        self.assertFalse(self.mod.order_balance(self.order)['enabled'])

    def test_operation_row_company_and_submitted_state_remain_exact(self):
        for key,value in [('operation_id','OTHER'),('company','B'),('docstatus',0),('status','Work In Progress'),('is_corrective_job_card',1)]:
            old=self.job.get(key);self.job[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.mod.order_balance(self.order)
            self.job[key]=old
        self.order.operations[0].completed_qty=98
        with self.assertRaises(ValueError):self.mod.order_balance(self.order)

    def test_receipt_maps_net99_to_gross100_and_loss1_without_writes(self):
        q=self.mod.receipt_quantities(self.order,99)
        self.assertEqual((q['good_qty'],q['gross_qty'],q['loss_qty']),(99,100,1))
        self.assertEqual(self.order.qty,100);self.assertEqual(self.job.for_quantity,100)
        self.assertFalse(self.event.called)
        self.mod.validate_receipt(self.entry());self.assertEqual(self.event.call_args.kwargs['qty'],99)

    def test_final_loss_receipt_cannot_be_partial_invent_100_good_or_repeat_loss(self):
        for qty in (0,5,98,100):
            with self.subTest(qty=qty),self.assertRaises(ValueError):self.mod.receipt_quantities(self.order,qty)
        self.post()
        with self.assertRaises(ValueError):self.mod.receipt_quantities(self.order,99)

    def test_prior_loss_free_partial_receipt_leaves74_good_plus_one_loss(self):
        self.post(self.entry(25,0,25,docstatus=1,name='EARLIER'))
        result=self.mod.receipt_quantities(self.order,74)
        self.assertEqual((result['good_qty'],result['loss_qty'],result['gross_qty']),(74,1,75))
        self.mod.validate_receipt(self.entry(74,1,75))

    def test_reused_loss_or_bad_native_totals_and_wrong_stock_row_rejected(self):
        for good,loss,gross in [(100,1,100),(99,0,99),(98,1,100),(99,2,101)]:
            with self.subTest(q=(good,loss,gross)),self.assertRaises(ValueError):self.mod.validate_receipt(self.entry(good,loss,gross))
        self.order.operations[0].process_loss_qty=0
        with self.assertRaises(ValueError):self.mod.validate_receipt(self.entry())

    def test_posting_company_work_order_and_conversion_cannot_be_changed(self):
        entry=self.entry();entry.company='B'
        with self.assertRaises(ValueError):self.mod.validate_receipt(entry)
        entry=self.entry();entry['items'][0].transfer_qty=198;entry['items'][0].conversion_factor=2
        with self.assertRaises(ValueError):self.mod.validate_receipt(entry)

    def test_no_card_release_from_draft_or_just_job_card_evidence(self):
        with self.assertRaises(ValueError):self.mod.closure_good_qty(self.cycle,self.order,99)
        self.entries=[self.entry()]
        with self.assertRaises(ValueError):self.mod.closure_good_qty(self.cycle,self.order,99)

    def test_submitted99_plus_loss1_releases_99_basis_without_lowering_target(self):
        self.post();self.assertEqual(self.mod.closure_good_qty(self.cycle,self.order,99),99)
        self.assertEqual(self.order.qty,100);self.assertEqual(self.cycle.effective_cycle_qty,100)
        self.assertEqual(self.order.produced_qty,99);self.assertEqual(self.order.process_loss_qty,1)
        self.assertEqual(self.entries[0]['items'][0].transfer_qty,99)

    def test_posted_good_loss_or_cycle_target_mismatch_prevents_card_release(self):
        self.post()
        self.order.produced_qty=98
        with self.assertRaises(ValueError):self.mod.closure_good_qty(self.cycle,self.order,99)
        self.order.produced_qty=99;self.cycle.effective_cycle_qty=99
        with self.assertRaises(ValueError):self.mod.closure_good_qty(self.cycle,self.order,99)

    def test_demand_linked_scope_does_not_silently_close_customer_shortfall(self):
        self.post();self.order.sales_order='SO'
        with self.assertRaisesRegex(ValueError,'demand'):self.mod.closure_good_qty(self.cycle,self.order,99)

    def test_repeated_validation_is_absolute_and_never_adds_stock_or_loss(self):
        entry=self.entry()
        before=(self.order.qty,self.job.for_quantity,entry.fg_completed_qty,entry.process_loss_qty,entry['items'][0].qty)
        for i in range(3):self.mod.validate_receipt(entry)
        self.assertEqual(before,(self.order.qty,self.job.for_quantity,entry.fg_completed_qty,entry.process_loss_qty,entry['items'][0].qty))

    def test_missing_native_evidence_is_not_repaired_by_changing_targets(self):
        self.order.operations[0].process_loss_qty=2
        with self.assertRaises(ValueError):self.mod.order_balance(self.order)
        self.assertEqual(self.job.for_quantity,100);self.assertEqual(self.order.qty,100)

    def test_gateway_submits_verified_native_job_once_and_keeps_loss_good_distinct(self):
        self.job.docstatus=0;self.job.status='Work In Progress'
        self.job.reload=lambda:self.job
        submit=Mock()
        def native_submit():
            submit();self.assertEqual(self.job.total_completed_qty+self.job.process_loss_qty,self.job.for_quantity)
            self.job.docstatus=1;self.job.status='Completed'
        self.job.submit=native_submit
        ns=functions('integrations/erp_gateway.py',['complete_job_card'],dict(frappe=self.f,_job_card_result=lambda job,**kw:kw))
        for i in range(2):ns['complete_job_card'](Row(),{'job_card':self.job.name})
        submit.assert_called_once();self.assertEqual(self.job._cfg_command_result['completion_balance']['loss_qty'],1)
        self.assertEqual(self.job.total_completed_qty,99);self.assertEqual(self.job.for_quantity,100)

    def test_gateway_cannot_complete_inferred_loss_without_recorded_reject(self):
        self.job.docstatus=0;self.rows[0].reject_qty=0;self.rows[0].processed_qty=99
        self.job.submit=Mock();ns=functions('integrations/erp_gateway.py',['complete_job_card'],dict(frappe=self.f,_job_card_result=Mock()))
        with self.assertRaises(ValueError):ns['complete_job_card'](Row(),{'job_card':self.job.name})
        self.job.submit.assert_not_called()

    def test_real_receipt_gateway_passes_gross100_to_native_mapper_and_keeps99_tag_output(self):
        entry=self.entry(name=None);entry.insert=Mock(return_value=entry);entry.submit=Mock()
        self.order.operations[0].process_loss_qty=1
        mapper=ModuleType('erpnext.manufacturing.doctype.work_order.work_order')
        mapper.make_stock_entry=Mock(return_value=entry)
        actuals=ModuleType('cfg_kanban.services.material_run_receipts');actuals.reconcile_manufacture_material_runs=Mock()
        original=self.get_doc
        self.f.get_doc.side_effect=lambda dt,name=None:dt if isinstance(dt,Row) else original(dt,name)
        ns=functions('integrations/erp_gateway.py',['create_production_manufacture_receipt'],dict(
            frappe=self.f,flt=self.utils.flt,cint=self.utils.cint,
            _exclude_submitted_wip_bin_returns=Mock(),_resolve_manufacture_batch=lambda *args:None,_apply_confirmed_production_lines=Mock()))
        with patch.dict(sys.modules,{mapper.__name__:mapper,actuals.__name__:actuals}):
            result=ns['create_production_manufacture_receipt'](Row(kanban_cycle='CYCLE',source_signal=None),
                dict(work_order=self.order.name,output_qty=99,target_warehouse='Finished'))
        mapper.make_stock_entry.assert_called_once_with(self.order.name,'Manufacture',qty=100)
        self.assertEqual(result['items'][0].qty,99);self.assertEqual(result.process_loss_qty,1)
        self.assertEqual(self.order.qty,100);entry.submit.assert_not_called();entry.insert.assert_called_once()
        actuals.reconcile_manufacture_material_runs.assert_called_once_with(entry)

    def test_real_receipt_gateway_rejects_changed_evidence_before_creating_an_entry(self):
        mapper=ModuleType('erpnext.manufacturing.doctype.work_order.work_order');mapper.make_stock_entry=Mock()
        ns=functions('integrations/erp_gateway.py',['create_production_manufacture_receipt'],dict(frappe=self.f,flt=self.utils.flt))
        with patch.dict(sys.modules,{mapper.__name__:mapper}),self.assertRaisesRegex(ValueError,'evidence changed'):
            ns['create_production_manufacture_receipt'](Row(),dict(work_order=self.order.name,output_qty=99,completion_quantities={}))
        mapper.make_stock_entry.assert_not_called()

    def test_physical_card_release_still_requires_submitted_erp_qc_materials_and_related_operations(self):
        self.post();self.cycle.kanban_card='CARD';self.cycle.kanban_master='MASTER';self.cycle.status='In Production';self.cycle.item_code='FG';self.cycle.stock_uom='Nos'
        card=Row(name='CARD',card_type='Physical Batch Card',active_cycle='CYCLE',blocked=0,current_state='In Production')
        issues={'draws':[],'hopper':False,'qc':True,'related':False,'drafts':False,'jobs':False}
        original_doc=self.get_doc;original_all=self.get_all;original_value=self.value
        def doc(dt,name):
            return self.cycle if dt=='CFG Kanban Cycle' else card if dt=='CFG Kanban Card' else Row(control_type='Production') if dt=='CFG Kanban Master' else original_doc(dt,name)
        def rows(dt,**kw):
            if dt=='Job Card' and kw.get('pluck'):return ['NOT-COMPLETED'] if issues['jobs'] else []
            if dt=='Stock Entry' and kw.get('pluck'):return ['DRAFT'] if issues['drafts'] else []
            return original_all(dt,**kw)
        self.f.get_doc.side_effect=doc;self.f.get_all.side_effect=rows
        self.f.db.get_value.side_effect=lambda dt,name,field,**kw:self.order if dt=='Work Order' else original_value(dt,name,field,**kw)
        modules={}
        for name,attrs in {
            'production_short_close':{'closure_qty':lambda *args:None},
            'operation_material_runs':{'unresolved_material_run_settlement':lambda *args:issues['draws']},
            'operation_hoppers':{'assert_no_open_hoppers':lambda *args:fail('Open hopper') if issues['hopper'] else None},
            'process_tasks':{'evaluate_gate':lambda *args:dict(open=issues['qc'],blockers=[dict(task_name='QC',status='Hold')])},
        }.items():
            module=ModuleType('cfg_kanban.services.'+name);module.__dict__.update(attrs);modules[module.__name__]=module
        release=Mock(return_value={'completed':True})
        ns=functions('integrations/erp_feedback.py',['reconcile_physical_production_cycle'],dict(frappe=self.f,flt=self.utils.flt,
            now_datetime=lambda:'NOW',_submitted_finished_goods_qty=lambda *args:99,
            _complete_related_operation_cycles=lambda *args:dict(blockers=['OPEN'] if issues['related'] else []),
            _related_operation_block_reason=lambda *args:'Related operation open',_release_completed_physical_card=release,
            set_cycle_state=lambda doc,status,**kw:setattr(doc,'status',status)))
        with patch.dict(sys.modules,modules):
            for key in ('jobs','drafts','qc','draws','related'):
                issues[key]=False if key=='qc' else ['DRAW'] if key=='draws' else True
                self.assertFalse(ns['reconcile_physical_production_cycle']('CYCLE')['completed'],key)
                release.assert_not_called();issues[key]=True if key=='qc' else [] if key=='draws' else False
            issues['hopper']=True
            with self.assertRaisesRegex(ValueError,'Open hopper'):ns['reconcile_physical_production_cycle']('CYCLE')
            release.assert_not_called();issues['hopper']=False
            result=ns['reconcile_physical_production_cycle']('CYCLE')
        self.assertTrue(result['completed']);self.assertEqual(self.cycle.actual_good_qty,99)
        self.assertEqual(self.cycle.effective_cycle_qty,100);release.assert_called_once()

    def test_reported_actual_three_tranches_for_07219_need_no_new_progress(self):
        self.rows=[Row(name=name,process_execution='EXEC',source='Operator',good_qty=g,reject_qty=r,processed_qty=p,
            correction_request=None,adjustment_proposal=None) for name,g,r,p in
            [('KPR-00229',20,0,20),('KPR-00230',29,1,30),('KPR-00231',50,0,50)]]
        result=self.mod.assert_job_balance(self.job)
        self.assertEqual((result['good_qty'],result['loss_qty'],result['processed_qty']),(99,1,100))
        self.assertEqual(result['progress'],['KPR-00229','KPR-00230','KPR-00231'])

    def test_owning_job_and_full_route_consumption_count_only_verified_loss(self):
        original=self.get_all
        self.f.get_all.side_effect=lambda dt,**kw:self.jobs if dt=='Job Card' and 'status' in kw.get('fields',[]) else original(dt,**kw)
        original_value=self.value
        self.f.db.get_value.side_effect=lambda dt,name,fields,**kw:self.job if dt=='Job Card' else original_value(dt,name,fields,**kw)
        ns=functions('services/production_material_flow.py',['operation_consumption_submission_readiness','erp_consumption_submission_readiness'],
            dict(frappe=self.f,flt=self.utils.flt))
        self.assertTrue(ns['operation_consumption_submission_readiness'](self.order.name,self.job.name)['ready'])
        self.assertTrue(ns['erp_consumption_submission_readiness'](self.order.name)['ready'])
        self.rows[0].reject_qty=0;self.rows[0].processed_qty=99
        self.assertFalse(ns['operation_consumption_submission_readiness'](self.order.name,self.job.name,required_qty=99)['ready'])
        self.assertFalse(ns['erp_consumption_submission_readiness'](self.order.name)['ready'])

    def test_native_submit_permission_failure_does_not_bypass_or_post_stock(self):
        self.job.docstatus=0;self.job.submit=Mock(side_effect=PermissionError('Submit denied'))
        ns=functions('integrations/erp_gateway.py',['complete_job_card'],dict(frappe=self.f,_job_card_result=Mock()))
        with self.assertRaises(PermissionError):ns['complete_job_card'](Row(),{'job_card':self.job.name})
        self.assertEqual(self.job.docstatus,0);self.assertEqual(self.entries,[])

    def test_auto_submit_honors_existing_setting_wip_gate_and_recorded_reject(self):
        self.job.docstatus=0;self.job.status='Work In Progress';self.job.total_completed_qty=0;self.job.process_loss_qty=100
        self.job.time_logs=[]
        self.job.append=lambda table,value:self.job[table].append(Row(**value))
        self.job.reload=lambda:self.job
        def save(**kw):
            self.job.total_completed_qty=sum(r.completed_qty for r in self.job.time_logs)
            self.job.process_loss_qty=100-self.job.total_completed_qty
        self.job.save=save
        self.job.submit=Mock(side_effect=lambda:setattr(self.job,'status','Completed'))
        self.f.get_single=Mock(return_value=Row(auto_submit_job_card=1))
        bins=ModuleType('cfg_kanban.services.wip_bin_loads');bins.job_card_wip_bin_submit_readiness=lambda name:{'ready':True}
        ns=functions('integrations/erp_gateway.py',['update_job_card'],dict(frappe=self.f,flt=self.utils.flt,
            now_datetime=lambda:2,get_datetime=lambda t:t,add_to_date=lambda t,**kw:t-1,
            _job_card_result=lambda doc,**kw:kw))
        payload=dict(job_card=self.job.name,operation_progress='P1',incremental_good_qty=99,from_time=1,to_time=2,reject_qty=1)
        with patch.dict(sys.modules,{bins.__name__:bins}):
            ns['update_job_card'](Row(),payload)
        self.job.submit.assert_called_once();self.assertTrue(self.job._cfg_command_result['auto_submitted'])
        self.assertEqual(self.job.total_completed_qty,99);self.assertEqual(self.job.process_loss_qty,1)
        self.assertEqual(len(self.job.time_logs),1)

    def test_reject_only_report_updates_native_audit_once_and_reuses_original_retry_key(self):
        execution=Row(name='EXEC',job_card=self.job.name,kanban_cycle='CYCLE',runtime_allocation=None,started_on='START')
        profile,session=Row(employee='EMP'),Row(name='SESSION',terminal_user='terminal')
        progress=Row(doctype=self.mod.PROGRESS,name='REJECT-REPORT',good_qty=0,reject_qty=1,processed_qty=1,
            posting_datetime='FINISH',notes='One permanent reject')
        saved={}
        def value(dt,name,field,*args,**kwargs):
            if dt=='CFG Kanban Event':return saved.get(name['device_id'])
            if dt=='Job Card':return self.order.name
            raise AssertionError((dt,name,field))
        self.f.db.get_value.side_effect=value
        self.f.db.set_value.side_effect=lambda dt,filters,field,key:saved.update({key:filters['reference_name']})
        self.f.get_doc.side_effect=lambda dt,name=None:execution if dt=='CFG Kanban Process Execution' else Row(dt) if isinstance(dt,dict) else self.job
        self.f.as_json=json.dumps
        modules={}
        for name,attrs in {
            'production_certificates':{'assert_pre_use_certificate_gates':Mock(),'finalize_execution_certificate_result':lambda *a:None},
            'job_ownership':{'accept_cycle_ownership':Mock()},
            'operation_material_runs':{'open_run_for_execution':lambda *a:None},
            'job_participation':{'sync_execution_participation':Mock()},
        }.items():
            module=ModuleType('cfg_kanban.services.'+name);module.__dict__.update(attrs);modules[module.__name__]=module
        report,insert,execute=Mock(return_value=progress),Mock(return_value=(Row(name='COMMAND'),True)),Mock(return_value=self.job)
        ns=functions('api/operator.py',['submit_progress','_job_card_progress_payload'],dict(frappe=self.f,flt=self.utils.flt,
            require_operator=Mock(return_value=(profile,session)),enforce_execution_crew=Mock(),_crew_actor=lambda *a:{},
            _validate_dynamic_values=Mock(),report=report,canonical_key=lambda *args:':'.join(args),
            insert_once=insert,execute_command=execute,now_datetime=lambda:'NOW'))
        with patch.dict(sys.modules,modules):
            first=ns['submit_progress']('EXEC',0,reject_qty=1,processed_qty=1,event_token='SAME-SCAN')
            retry=ns['submit_progress']('EXEC',0,reject_qty=1,processed_qty=1,event_token='SAME-SCAN')
        payload=json.loads(insert.call_args.args[0].request_payload)
        self.assertEqual((payload['incremental_good_qty'],payload['reject_qty'],payload['processed_qty']),(0,1,1))
        self.assertFalse(first['duplicate']);self.assertTrue(retry['duplicate'])
        self.assertEqual(saved,{'operator-progress:EXEC:SAME-SCAN':'REJECT-REPORT'})
        report.assert_called_once();insert.assert_called_once();execute.assert_called_once()

    def test_consumption_native_validator_accepts_verified99_plus_loss1_without_changing_inputs(self):
        entry=self.consumption_entry();self.bind_consumption_validator(entry)
        before=(self.order.qty,self.order.produced_qty,self.order.process_loss_qty,self.job.total_completed_qty,
            self.job.process_loss_qty,entry.fg_completed_qty,entry['items'][0].transfer_qty)
        for i in range(2):entry.check_if_operations_completed()
        self.assertEqual(before,(self.order.qty,self.order.produced_qty,self.order.process_loss_qty,self.job.total_completed_qty,
            self.job.process_loss_qty,entry.fg_completed_qty,entry['items'][0].transfer_qty))
        self.assertFalse(self.event.called)

    def test_consumption_validator_refuses_inferred_or_mismatched_rejects(self):
        entry=self.consumption_entry();self.bind_consumption_validator(entry)
        for reject,processed in [(0,99),(2,101)]:
            self.rows[0].reject_qty=reject;self.rows[0].processed_qty=processed
            with self.subTest(reject=reject),self.assertRaisesRegex(ValueError,'recorded Kanban'):
                entry.check_if_operations_completed()

    def test_consumption_validator_keeps_owning_job_and_submission_checks(self):
        entry=self.consumption_entry();self.bind_consumption_validator(entry)
        for key,value in [('work_order','OTHER'),('docstatus',2),('docstatus',0),('status','Work In Progress')]:
            old=self.job[key];self.job[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):entry.check_if_operations_completed()
            self.job[key]=old

    def test_consumption_validator_keeps_full_good_path_and_ignores_downstream_work(self):
        self.job.total_completed_qty=100;self.job.process_loss_qty=0
        self.jobs.append(Row(name='DOWNSTREAM',work_order=self.order.name,docstatus=0,status='Open'))
        entry=self.consumption_entry();self.bind_consumption_validator(entry);entry.check_if_operations_completed()
        self.f.get_all.assert_not_called()

    def test_consumption_validator_cannot_cover_more_than_verified_processed_work(self):
        entry=self.consumption_entry();entry.fg_completed_qty=101;self.bind_consumption_validator(entry)
        with self.assertRaises(ValueError):entry.check_if_operations_completed()
        self.assertEqual(entry['items'][0].transfer_qty,80)

    def test_consumption_validator_retains_existing_received_quantity_in_required_basis(self):
        self.order.produced_qty=25
        entry=self.consumption_entry();entry.fg_completed_qty=75;self.bind_consumption_validator(entry)
        entry.check_if_operations_completed()
        entry.fg_completed_qty=76
        with self.assertRaises(ValueError):entry.check_if_operations_completed()

    def test_consumption_validator_does_not_override_unrelated_native_entries(self):
        for key,value in [('cfg_kanban_controlled',0),('cfg_kanban_job_card',None),('work_order',None),
                ('purpose','Manufacture'),('purpose','Material Transfer for Manufacture')]:
            entry=self.consumption_entry();entry[key]=value;native=Mock();entry.check_if_operations_completed=native
            self.bind_consumption_validator(entry);entry.check_if_operations_completed()
            native.assert_called_once()
        self.f.get_all.assert_not_called()

    def test_consumption_validator_rereads_progress_before_native_submit(self):
        entry=self.consumption_entry();self.bind_consumption_validator(entry);entry.check_if_operations_completed()
        self.rows[0].reject_qty=0;self.rows[0].processed_qty=99
        with self.assertRaisesRegex(ValueError,'recorded Kanban'):entry.check_if_operations_completed()
        self.assertEqual(entry.docstatus,0);self.assertEqual(self.order.produced_qty,0)

    def test_wip_draft_and_submit_gateways_validate99_plus1_and_submit_once(self):
        self.order.skip_transfer=0;self.order.transfer_material_against='Job Card'
        entry=self.consumption_entry();mapper=ModuleType('erpnext.manufacturing.doctype.work_order.work_order')
        mapper.make_stock_entry=Mock(return_value=entry)
        bins=ModuleType('cfg_kanban.services.wip_bin_loads')
        bins.enable_operation_scoped_consumption_validation=self.bind_consumption_validator
        bins.finalize_wip_bin_consumption_entry=lambda name:entry
        self.f.get_doc.side_effect=lambda dt,name=None:dt if isinstance(dt,Row) else self.job if dt=='Job Card' else self.order if dt=='Work Order' else entry
        def insert(**kwargs):
            entry.check_if_operations_completed();entry.name='CONSUMPTION';return entry
        def submit():
            entry.check_if_operations_completed();entry.docstatus=1
        entry.insert=Mock(side_effect=insert);entry.submit=Mock(side_effect=submit)
        ns=functions('integrations/erp_gateway.py',['create_production_material_consumption','submit_production_stock_entry'],dict(
            frappe=self.f,flt=self.utils.flt,_set_wip_bin_consumption_items=Mock()))
        command=Row(kanban_cycle='CYCLE',source_signal=None)
        with patch.dict(sys.modules,{mapper.__name__:mapper,bins.__name__:bins}):
            ns['create_production_material_consumption'](command,dict(work_order=self.order.name,
                wip_bin_consumption=1,job_card=self.job.name,lines=[dict(item_code='RAW',source_warehouse='WIP',qty=80)]))
            self.assertEqual(entry.docstatus,0)
            for i in range(2):ns['submit_production_stock_entry'](command,{'stock_entry':entry.name})
        entry.insert.assert_called_once_with(ignore_permissions=False);entry.submit.assert_called_once()
        self.assertEqual(entry['items'][0].transfer_qty,80);self.assertEqual(self.order.qty,100)
        self.assertEqual((self.order.produced_qty,self.order.process_loss_qty),(0,0))

    def test_reported_skip_wip_draft_uses_before_validate_hook_and_original_three_reports(self):
        self.rows=[Row(name=name,process_execution='EXEC',source='Operator',good_qty=good,reject_qty=reject,
            processed_qty=processed,correction_request=None,adjustment_proposal=None) for name,good,reject,processed in
            [('KPR-00229',20,0,20),('KPR-00230',29,1,30),('KPR-00231',50,0,50)]]
        self.order.skip_transfer=1;self.order.transfer_material_against='Job Card'
        entry=self.consumption_entry();entry.meta=Row(has_field=lambda field:True)
        entry.set=lambda field,value:entry.__setitem__(field,[Row(r) for r in value] if field=='items' else value)
        mapper=ModuleType('erpnext.manufacturing.doctype.work_order.work_order');mapper.make_stock_entry=Mock(return_value=entry)
        runs=ModuleType('cfg_kanban.services.operation_material_runs');runs.material_run_settlement_context=lambda *args:{'At Job Card End':[]}
        recovery=ModuleType('cfg_kanban.services.material_source_recovery');recovery.validate_settlement_draws=Mock();recovery.remap_approved_inputs=Mock()
        bins=ModuleType('cfg_kanban.services.wip_bin_loads');bins.enable_operation_scoped_consumption_validation=self.bind_consumption_validator
        self.f.db.exists.return_value=True
        self.f.db.get_value.side_effect=lambda dt,*args,**kwargs:self.cycle if dt=='CFG Kanban Cycle' else None
        self.f.get_doc.side_effect=lambda dt,name=None:dt if isinstance(dt,Row) else self.job if dt=='Job Card' else self.order
        hook=functions('integrations/erp_feedback.py',['prepare_stock_entry'],dict(frappe=self.f,
            _link_value=lambda value:value,_cycle=lambda doc:doc.cfg_kanban_cycle))['prepare_stock_entry']
        def insert(**kwargs):
            hook(entry);entry.check_if_operations_completed();entry.name='SKIP-WIP-CONSUMPTION';return entry
        entry.insert=Mock(side_effect=insert);entry.submit=Mock()
        ns=functions('integrations/erp_gateway.py',['create_production_material_consumption'],dict(
            frappe=self.f,flt=self.utils.flt,_apply_confirmed_production_lines=Mock()))
        with patch.dict(sys.modules,{m.__name__:m for m in (mapper,runs,recovery,bins)}):
            result=ns['create_production_material_consumption'](Row(kanban_cycle='CYCLE',source_signal=None),
                dict(work_order=self.order.name,job_card=self.job.name,
                    lines=[dict(item_code='RAW',source_warehouse='WIP',qty=80)]))
        self.assertEqual(result.name,'SKIP-WIP-CONSUMPTION');self.assertEqual(result.docstatus,0)
        entry.insert.assert_called_once_with(ignore_permissions=False);entry.submit.assert_not_called()
        self.assertEqual(result['items'][0].qty,80);self.assertEqual(result.fg_completed_qty,100)
        self.assertEqual([r.name for r in self.rows],['KPR-00229','KPR-00230','KPR-00231'])
        self.assertFalse(self.event.called);self.assertEqual(self.order.qty,100)


if __name__=='__main__':unittest.main()
