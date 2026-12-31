"""Offline state/identity regressions. Real ERP/MariaDB and kiosk acceptance remain separate."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest.mock import Mock, patch
from cfg_kanban.services import certificate_input_model as model

ROOT = Path(__file__).resolve().parents[1]
INPUT='CFG Certificate Input'; OUTPUT='CFG Certificate Output'; RUN='CFG Process Certificate Run'
PROGRESS='CFG Certificate Process Progress'; HU='CFG Kanban Handling Unit'; DECL='CFG Kanban Output Declaration'

class Row(dict):
    def as_dict(self):return dict(self)
    __getattr__=dict.get
    __setattr__=dict.__setitem__


def key(*args):return hashlib.sha256(json.dumps(args,sort_keys=True).encode()).hexdigest()


class ModelTests(unittest.TestCase):
    def test_nonfinite_zero_negative_and_duplicate_source_requests_are_rejected(self):
        for value in (0,-1,'nan','inf',None):
            with self.subTest(value=value),self.assertRaises(ValueError):model.normalise_sources([dict(scan_value='MESH',qty=value)])
        with self.assertRaises(ValueError):model.normalise_sources([dict(scan_value='A',qty=1),dict(scan_value='A',qty=2)])

    def test_mixed_inputs_preserve_exact_quantities_across_micro_lots(self):
        sources=[dict(name='PENDING',qty=60),dict(name='STOCK',qty=40)]
        previous=[]
        for _ in range(20):previous+=model.plan_progress(sources,previous,5,0)
        self.assertEqual(model.totals(previous),{'PENDING':{'good_qty':60,'reject_qty':0},'STOCK':{'good_qty':40,'reject_qty':0}})
        with self.assertRaises(ValueError):model.plan_progress(sources,previous,1,0)

    def test_rejects_are_attributed_and_do_not_become_certified_output(self):
        rows=model.plan_progress([dict(name='A',qty=10)],[],8,2)
        self.assertEqual(rows,[dict(input='A',good_qty=8,reject_qty=2)])
        with self.assertRaises(ValueError):model.plan_progress([dict(name='A',qty=10)],rows,1,0)

    def test_binding_refuses_unsubmitted_cancelled_wrong_batch_hut_and_reduced_stock(self):
        claim=dict(company='CO',item_code='ITEM',stock_uom='Nos',source_warehouse='FG',source_batch='B',qty=100)
        decl=dict(status='Posted',stock_entry='MAN',work_order='WO',material_trace_line='TL',qty=100)
        entry=dict(name='MAN',docstatus=1,purpose='Manufacture',work_order='WO')
        line=dict(name='TL',status='Confirmed',handling_unit='H',qty=100)
        unit=dict(name='H',inventory_company='CO',item_code='ITEM',stock_uom='Nos',current_warehouse='FG',batch_no='B',identity_state='Active',quality_state='Released',origin_reference_name='MAN')
        model.validate_binding(claim,decl,entry,line,unit)
        for target,field,value in ((entry,'docstatus',0),(entry,'docstatus',2),(entry,'work_order','OTHER'),(line,'handling_unit','OTHER'),(unit,'batch_no','OTHER'),(unit,'origin_reference_name','OTHER'),(line,'qty',95),(decl,'qty',95)):
            original=target[field];target[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):model.validate_binding(claim,decl,entry,line,unit)
            target[field]=original

    def test_native_repack_tampering_and_nan_quantities_fail_closed(self):
        row=dict(item_code='ITEM',qty=100,s_warehouse='FG',batch_no='B')
        model.require_manifest([row],[row])
        for changed in (dict(row,qty=101),dict(row,qty=float('nan')),dict(row,batch_no='OTHER'),dict(row,s_warehouse='OTHER')):
            with self.assertRaises(ValueError):model.require_manifest([changed],[row])


class Harness(unittest.TestCase):
    def setUp(self):
        self.data={};self.ledger={};self.events=[];self.local=threading.local();self.locks={};self.guard=threading.RLock()
        owner=self
        class Doc(Row):
            def __getattribute__(self,name):
                if name=='items' and 'items' in self:return dict.__getitem__(self,name)
                return super().__getattribute__(name)
            def __init__(self,values):super().__init__(copy.deepcopy(values));object.__setattr__(self,'flags',Row())
            def insert(self,**kwargs):
                rows=owner.data.setdefault(self.doctype,{})
                self.name=self.get('name') or (self.get('handling_unit_id') if self.doctype==HU else None) or self.doctype+'-'+str(len(rows)+1)
                self.setdefault('docstatus',0)
                if self.doctype==INPUT:self.setdefault('released_qty',0)
                if self.doctype==HU:
                    self.setdefault('identity_state','Active');self.setdefault('quality_state','Released')
                    self.setdefault('current_qty',0 if self.flags.skip_initial_ledger else self.get('qty',0));self.setdefault('reserved_qty',0)
                    self['available_qty']=self.current_qty-self.reserved_qty
                if self.doctype=='Stock Entry':
                    for index,row in enumerate(self.items,1):row.name='DETAIL-'+str(index)
                for field in ('idempotency_key','active_tag_key'):
                    if self.get(field) and any(row.get(field)==self[field] for row in rows.values()):raise ValueError('duplicate identity')
                rows[self.name]=Row(copy.deepcopy(dict(self)));return self
            def db_set(self,field,value=None,**kwargs):
                values=field if isinstance(field,dict) else {field:value};self.update(values);owner.data[self.doctype][self.name].update(copy.deepcopy(values))
            def as_dict(self):return copy.deepcopy(dict(self))
            def reload(self):self.update(copy.deepcopy(owner.data[self.doctype][self.name]));return self
            def append(self,field,value):self.setdefault(field,[]).append(Row(value))
            def submit(self):
                owner.subject.validate_repack(self)
                self.db_set('docstatus',1)
                owner.process.reconcile_certificate_process(owner.run.name)
        self.Doc=Doc
        def doc(dt,name=None):return Doc(dt if isinstance(dt,dict) else self.data[dt][name])
        def matches(row,filters):
            for field,wanted in (filters or {}).items():
                value=row.get(field)
                if isinstance(wanted,(list,tuple)):
                    op,other=wanted
                    if op=='in' and value not in other:return False
                    if op=='not in' and value in other:return False
                    if op=='!=' and value==other:return False
                    if op=='>' and not (value and value>other):return False
                elif value!=wanted:return False
            return True
        def get_all(dt,filters=None,fields=None,pluck=None,or_filters=None,**kwargs):
            result=[]
            for original in self.data.get(dt,{}).values():
                if not matches(original,filters):continue
                if or_filters and not any(original.get(k)==v for k,v in or_filters.items()):continue
                if pluck:result.append(original.get(pluck));continue
                result.append(Row(copy.deepcopy(dict(original))) if fields==['*'] or not fields else Row({f:copy.deepcopy(original.get(f)) for f in fields}))
            return result
        def get_value(dt,filters,fields='name',as_dict=False,**kwargs):
            rows=get_all(dt,filters if isinstance(filters,dict) else {'name':filters},fields=['*'])
            if not rows:return None
            if isinstance(fields,list):return Row({f:rows[0].get(f) for f in fields}) if as_dict else tuple(rows[0].get(f) for f in fields)
            return rows[0].get(fields)
        def exists(dt,filters):return get_value(dt,filters,'name')
        def set_value(dt,name,field,value=None,**kwargs):
            values=field if isinstance(field,dict) else {field:value}
            for row in self.data.get(dt,{}).values():
                if matches(row,name if isinstance(name,dict) else {'name':name}):row.update(copy.deepcopy(values))
        def sql(query,args=None,as_dict=False):
            dt=query.split('`tab')[1].split('`')[0]
            if '/* certificate genealogy current */' in query:
                import re
                self.assertTrue(query.endswith('for update nowait'))
                predicates=re.findall(r'`([^`]+)`([=>])%s',query.split(' where ',1)[1])
                self.assertEqual(len(predicates),len(args))
                fields=re.findall(r'`([^`]+)`',query.split(' from ',1)[0])
                filters={field:value if op=='=' else [op,value] for (field,op),value in zip(predicates,args)}
                return get_all(dt,filters=filters,fields=fields)
            if 'where name=%s for update' in query:
                name=args[0] if isinstance(args,tuple) else args
                if getattr(self.local,'transaction',False):
                    with self.guard:lock=self.locks.setdefault((dt,name),threading.RLock())
                    lock.acquire();self.local.held.append(lock)
                return [Row(copy.deepcopy(self.data[dt][name]))] if name in self.data.get(dt,{}) else []
            if dt=='CFG Kanban Output Declaration' and 'where work_order=' in query:
                return [Row(copy.deepcopy(r)) for r in self.data.get(dt,{}).values() if r.work_order==args]
            if dt=='Job Card' and 'work_order=%s and operation=%s' in query:
                return [Row(copy.deepcopy(r)) for r in self.data.get(dt,{}).values() if r.work_order==args[0] and r.operation==args[1] and r.docstatus<2]
            if dt == OUTPUT and 'where tag_code=%s' in query:
                return [Row(copy.deepcopy(row)) for row in self.data.get(OUTPUT, {}).values()
                    if row.get('tag_code') == args and row.status == 'Pending' and row.get('active_tag_key')]
            if 'active_tag_key=%s' in query:
                return [Row(name=row.name) for row in self.data.get(dt,{}).values() if row.get('active_tag_key')==args]
            if 'output_claim_key=%s' in query:
                return [Row(name=row.name) for row in self.data.get(dt,{}).values() if row.get('output_claim_key')==args]
            if 'source_declaration=%s' in query:
                return [Row(qty=row.qty-row.get('released_qty',0)) for row in self.data.get(INPUT,{}).values() if row.source_declaration==args[0] and row.status in args[1:]]
            raise AssertionError(query)
        def parse(value):return json.loads(value) if isinstance(value,str) else value
        self.frappe=types.ModuleType('frappe');self.frappe.PermissionError=ValueError;self.frappe.ValidationError=ValueError;self.frappe._dict=Row;self.frappe.parse_json=parse;self.frappe.get_doc=doc;self.frappe.get_all=get_all
        self.frappe.db=types.SimpleNamespace(get_value=get_value,get_all=get_all,set_value=set_value,exists=exists,sql=sql,table_exists=lambda dt:dt in self.data)
        self.frappe.get_meta=lambda dt:Row(has_field=lambda field:True)
        self.frappe.whitelist=lambda *a,**kw:lambda f:f
        self.frappe.throw=lambda message,*a:(_ for _ in ()).throw(ValueError(message))
        self.frappe.session=Row(user='terminal')
        utils=types.ModuleType('frappe.utils');utils.flt=lambda v:float(v or 0);utils.cint=lambda v:int(v or 0);utils.now_datetime=lambda:'2026-12-16 10:00:00';utils.add_days=lambda v,n:v
        self.profile=Row(employee='EMP',kanban_role='Supervisor',active=1);self.session=Row(name='SESSION',terminal_user='terminal')
        def quantity(**kw):
            token=kw['idempotency_key']
            if token in self.ledger:return Row(doctype='Ledger',name=token)
            source=self.data[HU][kw['source_handling_unit']];qty=float(kw['qty']);event=kw['event_type']
            if event=='Reserve':
                if source.current_qty-source.reserved_qty+model.EPS<qty:raise ValueError('insufficient exact HUT')
                source.reserved_qty+=qty
            elif event=='Unreserve':
                if source.reserved_qty+model.EPS<qty:raise ValueError('invalid unreserve')
                source.reserved_qty-=qty
            elif event in ('Split','Merge'):
                if source.current_qty-source.reserved_qty+model.EPS<qty:raise ValueError('insufficient physical source')
                source.current_qty-=qty
                destination=self.data[HU][kw['destination_handling_unit']];destination.current_qty+=qty;destination.available_qty=destination.current_qty-destination.reserved_qty
            source.available_qty=source.current_qty-source.reserved_qty
            self.ledger[token]=copy.deepcopy(kw)
            return Row(doctype='Ledger',name=token)
        def record(event_type,**kw):
            self.events.append(((event_type,),kw))
            token=kw.get('idempotency_key')
            values=self.data.setdefault('CFG Kanban Event',{})
            old=next((r for r in values.values() if token and r.get('idempotency_key')==token),None)
            if old:return Row(copy.deepcopy(old))
            name='EVT-'+str(len(values)+1)
            row=Row(doctype='CFG Kanban Event',name=name,event_type=event_type,idempotency_key=token,
                payload_json=json.dumps(kw.get('payload',{}),default=str),**{k:v for k,v in kw.items() if k not in ('payload','idempotency_key')})
            values[name]=row;return Row(copy.deepcopy(row))
        dependencies={
            'material_run_holds':dict(assert_movement=Mock()),  # No Material Draws in this certificate fixture.
            'events':dict(record=Mock(side_effect=record)),
            'idempotency':dict(canonical_key=key),
            'logistics_foundation':dict(assert_erp_stock=Mock(),post_quantity_event=quantity,resolve_logistics_scan=lambda v:dict(identity_type='Registered Tag Identity',issued_company='CO',name=v)),
            'operator_auth':dict(require_operator=lambda *a,**kw:(self.profile,self.session)),
            'physical_identity':dict(normalize_physical_code=lambda v:v),
            'state_machine':dict(set_cycle_state=lambda doc,state,**kw:doc.db_set('status',state),transition_card=lambda doc,state,**kw:doc.db_set('current_state',state)),
            'output_declarations':dict(canonical_output_code=lambda v:v,identity_key=lambda v:key('declaration',v),lock_identity=lambda v:None,reservation=lambda v:None),
            'operation_material_runs':dict(_resolve_material_source=lambda scan:(doc(HU,scan),None),_operationally_available_source_qty=lambda unit:unit.current_qty-unit.reserved_qty),
            'production_trace':dict(_get_trace=lambda name:self.trace),
            'adhoc_tasks':dict(company_allowed=Mock(return_value=True)),
            'production_cancellation':dict(assert_cycle_not_under_cancellation=Mock()),
            'container_contents':dict(unload_production_output_content=Mock()),
        }
        modules={'frappe':self.frappe,'frappe.utils':utils}
        for name,values in dependencies.items():modules['cfg_kanban.services.'+name]=types.SimpleNamespace(**values)
        self.modules=modules;self.patcher=patch.dict(sys.modules,modules);self.patcher.start();self.addCleanup(self.patcher.stop)
        def load(name):
            spec=importlib.util.spec_from_file_location('cfg_certificate_test_'+name,ROOT/'services'/('certificate_'+name+'.py'))
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
        self.subject=load('inputs');self.process=load('process')
        self.patcher2=patch.dict(sys.modules,{'cfg_kanban.services.certificate_inputs':self.subject,'cfg_kanban.services.certificate_process':self.process})
        self.patcher2.start();self.addCleanup(self.patcher2.stop)
        # from package imports must not reuse a cached service from a preceding fixture.
        import cfg_kanban.services as package
        self.package_patch=patch.multiple(package,certificate_inputs=self.subject,certificate_process=self.process,create=True)
        self.package_patch.start();self.addCleanup(self.package_patch.stop)
        self.pool=load('output_pool')
        pool_patch=patch.dict(sys.modules,{'cfg_kanban.services.certificate_output_pool':self.pool})
        pool_patch.start();self.addCleanup(pool_patch.stop)
        pool_package=patch.multiple(package,certificate_output_pool=self.pool,create=True)
        pool_package.start();self.addCleanup(pool_package.stop)
        self.destination=load('output_preview')
        destination_patch=patch.dict(sys.modules,{'cfg_kanban.services.certificate_output_preview':self.destination})
        destination_patch.start();self.addCleanup(destination_patch.stop)
        destination_package=patch.multiple(package,certificate_output_preview=self.destination,create=True)
        destination_package.start();self.addCleanup(destination_package.stop)
        self.capture=load('data')
        capture_patch=patch.dict(sys.modules,{'cfg_kanban.services.certificate_data':self.capture})
        capture_patch.start();self.addCleanup(capture_patch.stop)
        capture_package=patch.multiple(package,certificate_data=self.capture,create=True)
        capture_package.start();self.addCleanup(capture_package.stop)
        self.process.certificate_data=self.capture
        self.process._result_certificate_set=Mock(return_value=Row(name='RESULT'))
        self.process._validate_certificate_requirements=Mock();self.process._validate_retain_evidence=Mock()
        self.process._validate_pending_unused_output_tag=Mock();self.process._issue_output_certificates=Mock()
        self.process._resolve_output_batch=lambda item,source,requested,expiry:requested or source
        self.run=self.add(RUN,'RUN',status='Ready',unified_inputs=1,planned_qty=100,selected_qty=0,good_qty=0,reject_qty=0,company='CO',item_code='ITEM',stock_uom='Nos',source_warehouse='FG',output_warehouse='FG',source_batch=None,source_certificate_set=None,item_batch_controlled=0,kanban_master='CERT',kanban_cycle='CERT-CYCLE',kanban_card='CARD',operation='Certify',progress_mode='Consolidated Partial Progress',inputs_closed=0)
        self.master=self.add('CFG Kanban Master','CERT',certificate_process_allow_partial_qty=1,certificate_process_operation='Certify',certificate_requirements=[],certificate_output_rules=[Row(action='Issue',operation='Certify')],certificate_process_posting_mode='Create Draft for Review')
        self.add('CFG Kanban Master','PROD',enable_certification_output_handoff=1)
        self.add('CFG Kanban Cycle','CERT-CYCLE',status='Released',kanban_master='CERT',kanban_card='CARD')
        self.add('CFG Kanban Card','CARD',current_state='Production Released')
        self.add('Work Order','WO',docstatus=1,status='In Process',qty=1000,operations=[Row(name='OP',operation='Pack',idx=1)])
        self.add('Job Card','JC',work_order='WO',operation='Pack',operation_id='OP',workstation='WS',docstatus=0,total_completed_qty=100,status='Work In Progress')
        self.add('CFG Kanban Operation Progress','OP-PROGRESS',linked_job_card='JC',material_run='MR',good_qty=100,cancelled=0)
        self.add(DECL,'DECL',status='Declared',work_order='WO',kanban_cycle='PROD-CYCLE',kanban_master='PROD',company='CO',item_code='ITEM',stock_uom='Nos',warehouse='FG',qty=100,source_progress='OP-PROGRESS',planned_batch=None,physical_container=None,tag_code='MESH',container_code=None,active_tag_key=key('declaration','MESH'),active_container_key=None)
        self.add('CFG Kanban Operation Material Run','MR',status='Progress Posted',work_order='WO',progress='OP-PROGRESS')
        # Execute the production declaration validator, not a replacement algorithm.
        from cfg_kanban.tests.test_container_repacking import functions as actual_functions
        bundle_ns=dict(frappe=self.frappe,DT=DECL,EPS=1e-6,flt=utils.flt,cint=utils.cint)
        actual=actual_functions('services/output_declarations.py',
            {'bundle_allocations','_declarations','_final_jobs','validate_bundle_sources','source_has_declarations'},bundle_ns)
        self.modules['cfg_kanban.services.output_declarations'].validate_bundle_sources=actual.validate_bundle_sources
        self.modules['cfg_kanban.services.output_declarations'].bundle_allocations=actual.bundle_allocations
        self.modules['cfg_kanban.services.output_declarations'].source_has_declarations=actual.source_has_declarations
        self.stock('STOCK',100)
        self.data.setdefault(INPUT,{});self.data.setdefault(OUTPUT,{});self.data.setdefault(PROGRESS,{})

    def add(self,dt,name,**values):return self.frappe.get_doc(dict(doctype=dt,name=name,**values)).insert()
    def stock(self,name,qty,**values):return self.add(HU,name,handling_unit_id=name,item_code='ITEM',stock_uom='Nos',inventory_company='CO',current_warehouse='FG',batch_no=None,process_certificate_set=None,current_qty=qty,reserved_qty=0,**values)
    def start(self,rows,run=None):
        run=run or self.frappe.get_doc(RUN,self.run.name)
        return self.subject.start_inputs(run,self.master,rows,'START',self.profile,self.session)
    def report(self,qty,tag='OUT',token='PROGRESS'):
        return self.process.report_certificate_process_progress('CERT-CYCLE',qty,output_tag_scan=tag,event_token=token,operator_session_token='TOKEN')
    def post_source(self):
        self.add('Stock Entry','MAN',docstatus=1,purpose='Manufacture',work_order='WO',items=[])
        self.stock('MADE',100,origin_reference_name='MAN',origin_reference_row='FG-DETAIL')
        self.trace=Row(lines=[Row(name='TL',status='Confirmed',handling_unit='MADE',qty=100,stock_entry_detail='FG-DETAIL')])
        self.frappe.db.set_value(DECL,'DECL',dict(status='Posted',stock_entry='MAN',material_trace_line='TL',handling_unit='MADE'))
        self.subject.bind_declared_inputs(self.frappe.get_doc('Stock Entry','MAN'))


class ContainerInputTests(Harness):
    """Use the real container resolver and execute its locking membership SQL."""
    CONTENT = 'CFG Kanban Container Content'
    SCAN = 'MESH_CONTAINER_1'

    def setUp(self):
        super().setUp()
        import ast
        import sqlite3
        self.stock('CONTAINER',0,tag_kind='Reusable Container',
                   reusable_container_role='Production Output Container')
        self.data[DECL]['DECL'].update(physical_container='CONTAINER',
            container_code=self.SCAN,active_container_key=key('declaration',self.SCAN))
        metadata=json.loads((ROOT/'cfg_kanban/doctype/cfg_kanban_container_content/cfg_kanban_container_content.json').read_text())
        self.loaded_state=next(field['default'] for field in metadata['fields'] if field['fieldname']=='state')
        self.assertEqual(self.loaded_state,'Loaded')
        namespace=dict(frappe=self.frappe,_=lambda value:value,cint=lambda value:int(value or 0),
                       flt=lambda value:float(value or 0),TOLERANCE=model.EPS)
        def load_functions(filename,names):
            tree=ast.parse((ROOT/'services'/filename).read_text())
            nodes=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in names]
            self.assertEqual(len(nodes),len(names))
            exec(compile(ast.Module(body=nodes,type_ignores=[]),filename,'exec'),namespace)
        load_functions('container_contents.py',{'active_container_contents','production_output_content',
                                              'validate_production_container_location'})
        container_module=self.modules['cfg_kanban.services.container_contents']
        for name in ('production_output_content','validate_production_container_location'):
            setattr(container_module,name,namespace[name])
        load_functions('operation_material_runs.py',{'_resolve_material_source'})
        self.modules['cfg_kanban.services.operation_material_runs']._resolve_material_source=namespace['_resolve_material_source']
        self.modules['cfg_kanban.services.logistics_foundation'].resolve_logistics_scan=lambda scan:dict(
            identity_type='Handling Unit',name='CONTAINER' if scan==self.SCAN else scan)
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.execute('create table `tabCFG Kanban Container Content` '
                   '(name text, container_handling_unit text, content_handling_unit text, state text)')
        original_sql=self.frappe.db.sql
        self.membership_queries=[]
        def sql(query,args=None,as_dict=False):
            if 'from `tabCFG Kanban Container Content`' not in query:
                return original_sql(query,args,as_dict=as_dict)
            self.assertTrue(query.rstrip().endswith(' for update'))
            self.membership_queries.append(query)
            db.execute('delete from `tabCFG Kanban Container Content`')
            db.executemany('insert into `tabCFG Kanban Container Content` values (?,?,?,?)',[
                (row.name,row.container_handling_unit,row.content_handling_unit,row.state)
                for row in self.data.get(self.CONTENT,{}).values()])
            # SQLite exercises the real predicate; MariaDB locking remains a live-site check.
            statement=query.rstrip().removesuffix(' for update').replace('%s','?')
            return [Row(dict(row)) for row in db.execute(statement,args if isinstance(args,tuple) else (args,))]
        self.frappe.db.sql=sql

    def post_container(self,virtual=True):
        self.post_source()
        self.data[HU]['MADE'].update(tag_kind='Main Stock Tag',virtual_content=int(virtual),
            physical_container='CONTAINER' if virtual else None)
        self.add(self.CONTENT,'LOAD',state=self.loaded_state,container_handling_unit='CONTAINER',
                 content_handling_unit='MADE',loaded_on='2026-12-17 10:00:00')

    def replacement(self):
        self.stock('REPLACEMENT',100,tag_kind='Main Stock Tag',virtual_content=1,
                   physical_container='CONTAINER',origin_reference_name='MAN')

    def test_digital_preview_can_start_exact_loaded_erp_fill_after_settlement(self):
        preview=self.subject.resolve_source(self.run,self.SCAN)
        self.assertEqual(preview['kind'],'Declared Output')
        self.post_container()
        self.add(self.CONTENT,'HISTORY',state='Unloaded',container_handling_unit='CONTAINER',
                 content_handling_unit='PREVIOUS-FILL',loaded_on='2026-12-16 10:00:00')
        rows=[dict(scan_value=self.SCAN,qty=2,source_identity=preview['source_identity'])]
        self.start(rows);self.start(rows)
        self.assertEqual(len(self.data[INPUT]),1)
        claim=next(iter(self.data[INPUT].values()))
        self.assertEqual((claim.source_kind,claim.source_handling_unit,claim.physical_container,claim.status),
                         ('ERP Stock','MADE','CONTAINER','Reserved'))
        self.assertEqual(self.data[HU]['MADE'].reserved_qty,2)
        self.assertEqual(self.data[RUN]['RUN'].status,'In Progress')
        self.assertTrue(self.membership_queries)

    def test_loaded_physical_stock_tag_is_also_accepted(self):
        self.post_container(virtual=False)
        self.start([dict(scan_value=self.SCAN,qty=2)])
        self.assertEqual(self.data[HU]['MADE'].reserved_qty,2)

    def test_replacement_during_confirmation_is_rejected(self):
        self.post_container();self.replacement()
        original=self.subject._lock
        def lock(doctype,name):
            if doctype==HU and name=='CONTAINER':
                self.data[self.CONTENT]['LOAD'].content_handling_unit='REPLACEMENT'
            return original(doctype,name)
        with patch.object(self.subject,'_lock',side_effect=lock):
            with self.assertRaisesRegex(ValueError,'occupancy changed'):
                self.start([dict(scan_value=self.SCAN,qty=2)])
        self.assertFalse(self.data[INPUT]);self.assertFalse(self.ledger)

    def test_current_membership_rejects_changed_empty_or_ambiguous_stale_reads(self):
        self.post_container();self.replacement()
        stale=copy.deepcopy(self.data[self.CONTENT]['LOAD'])
        get_doc=self.frappe.get_doc;get_all=self.frappe.get_all
        def stale_doc(doctype,name=None):
            return self.Doc(stale) if doctype==self.CONTENT else get_doc(doctype,name)
        def stale_rows(doctype,*args,**kwargs):
            return [Row(copy.deepcopy(stale))] if doctype==self.CONTENT else get_all(doctype,*args,**kwargs)
        for scenario in ('changed','empty','ambiguous'):
            with self.subTest(scenario=scenario):
                self.data[self.CONTENT]={'LOAD':Row(copy.deepcopy(stale))}
                if scenario=='changed':self.data[self.CONTENT]['LOAD'].content_handling_unit='REPLACEMENT'
                elif scenario=='empty':self.data[self.CONTENT]['LOAD'].state='Unloaded'
                else:self.add(self.CONTENT,'OTHER',state=self.loaded_state,container_handling_unit='CONTAINER',content_handling_unit='REPLACEMENT')
                with patch.object(self.frappe,'get_doc',side_effect=stale_doc),patch.object(self.frappe,'get_all',side_effect=stale_rows):
                    with self.assertRaisesRegex(ValueError,'physical container now has different contents'):
                        self.start([dict(scan_value=self.SCAN,qty=2)])
                self.assertFalse(self.data[INPUT]);self.assertFalse(self.ledger)

    def test_same_work_order_does_not_allow_substitution_after_refill(self):
        self.post_container()
        preview=self.subject.resolve_source(self.run,self.SCAN)
        self.replacement()
        self.data[self.CONTENT]['LOAD'].content_handling_unit='REPLACEMENT'
        self.add(DECL,'DECL-2',**{field:value for field,value in self.data[DECL]['DECL'].items()
                               if field not in ('doctype','name','handling_unit','active_tag_key','active_container_key')},handling_unit='REPLACEMENT')
        with self.assertRaisesRegex(ValueError,'different contents now'):
            self.start([dict(scan_value=self.SCAN,qty=2,source_identity=preview['source_identity'])])
        self.assertFalse(self.data[INPUT]);self.assertFalse(self.ledger)

    def test_container_company_warehouse_and_release_gates_remain_required(self):
        self.post_container()
        for field,value,message in (('inventory_company','OTHER','different Companies'),
                                    ('current_warehouse','OTHER','output Warehouse'),
                                    ('quality_state','Hold','Hold')):
            original=self.data[HU]['CONTAINER'][field]
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,message):
                self.data[HU]['CONTAINER'][field]=value
                self.start([dict(scan_value=self.SCAN,qty=2)])
            self.data[HU]['CONTAINER'][field]=original
        self.assertFalse(self.data[INPUT]);self.assertFalse(self.ledger)


class WorkflowTests(Harness):
    def test_pending_work_retags_without_stock_and_closes_only_after_exact_manufacture(self):
        self.start([dict(scan_value='MESH',qty=100)])
        self.report(50,'OUT1','P1');self.report(50,'OUT2','P2')
        self.assertEqual(len(self.data[OUTPUT]),2)
        self.assertEqual(sum(row.current_qty for row in self.data[HU].values()),100)
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].status,'Awaiting Source ERP Stock')
        self.assertFalse(self.data.get('Stock Entry'));self.process._issue_output_certificates.assert_not_called()
        self.post_source()
        self.assertEqual(self.data[HU]['MADE'].reserved_qty,100)
        self.assertEqual(self.data[HU]['MADE'].available_qty,0)
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].status,'Awaiting ERP Submission')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertEqual(self.data[HU]['MADE'].current_qty,0)
        self.assertEqual(self.data[HU]['OUT1'].current_qty,50)
        self.assertEqual(self.data[HU]['OUT2'].current_qty,50)
        self.assertEqual(self.process._issue_output_certificates.call_count,2)
        self.assertEqual(sum(row.current_qty for row in self.data[HU].values()),200)
        self.assertEqual(self.data['Work Order']['WO'].status,'In Process')

    def test_mixed_pending_and_posted_sources_share_one_work_and_twenty_micro_lots(self):
        self.start([dict(scan_value='MESH',qty=60),dict(scan_value='STOCK',qty=40)])
        for number in range(20):self.report(5,'OUT','P'+str(number))
        self.assertEqual(len(self.data[INPUT]),2)
        self.assertEqual(model.totals(self.subject.progress_allocations(self.run)),{list(self.data[INPUT])[0]:dict(good_qty=60,reject_qty=0),list(self.data[INPUT])[1]:dict(good_qty=40,reject_qty=0)})
        self.post_source();self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        self.assertEqual(self.data[HU]['MADE'].current_qty,40)
        self.assertEqual(self.data[HU]['STOCK'].current_qty,60)
        self.assertEqual(self.data[HU]['OUT'].current_qty,100)

    def test_late_stock_certification_does_not_need_new_manufacture_or_open_source_wo(self):
        self.data['Work Order']['WO'].status='Closed'
        self.start([dict(scan_value='STOCK',qty=100)])
        self.report(100);self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].status,'Completed')
        self.assertTrue(all(row.purpose=='Repack' for row in self.data['Stock Entry'].values()))

    def test_completed_close_and_submit_retry_return_existing_result_without_new_stock(self):
        self.start([dict(scan_value='STOCK',qty=100)]);self.report(100)
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        entry_count=len(self.data['Stock Entry']);ledger_count=len(self.ledger)
        result=self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.assertEqual(result['run']['status'],'Completed')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        self.assertEqual(len(self.data['Stock Entry']),entry_count)
        self.assertEqual(len(self.ledger),ledger_count)

    def test_start_and_progress_retries_do_not_duplicate_claims_or_physical_output(self):
        rows=[dict(scan_value='MESH',qty=100)]
        self.start(rows);self.start(rows)
        self.assertEqual(len(self.data[INPUT]),1)
        self.report(5);self.report(5)
        self.assertEqual(len(self.data[PROGRESS]),1)
        self.assertEqual(self.data[RUN]['RUN'].good_qty,5)
        with self.assertRaises(ValueError):self.start([dict(scan_value='MESH',qty=90)])
        with self.assertRaises(ValueError):self.report(6)

    def test_changed_material_run_and_reduced_source_progress_block_settlement(self):
        self.start([dict(scan_value='MESH',qty=100)]);self.report(100)
        self.data['CFG Kanban Operation Material Run']['MR'].status='Cancelled'
        with self.assertRaisesRegex(ValueError,'Material Run'):self.post_source()
        self.assertTrue(all(row.status=='Pending ERP' for row in self.data[INPUT].values()))
        self.process._issue_output_certificates.assert_not_called()

    def test_manual_flag_changes_cannot_disable_the_run_settlement_guard(self):
        import ast
        path=ROOT/'cfg_kanban/doctype/cfg_process_certificate_run/cfg_process_certificate_run.py'
        tree=ast.parse(path.read_text())
        node=next(row for row in tree.body if isinstance(row,ast.ClassDef))
        namespace={'Document':self.Doc,'frappe':self.frappe,'flt':lambda value:float(value or 0)}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(path),'exec'),namespace)
        record=namespace['CFGProcessCertificateRun'](dict(self.run,unified_inputs=0))
        record.is_new=lambda:False;record.get_doc_before_save=lambda:Row(unified_inputs=1)
        record.flags.controlled_certificate_run=True
        with self.assertRaisesRegex(ValueError,'controlled'):record.validate()

    def test_current_lock_snapshot_overrides_stale_repeatable_read_document(self):
        stale=self.frappe.get_doc(HU,'STOCK')
        self.data[HU]['STOCK'].reserved_qty=100
        self.data[HU]['STOCK'].available_qty=0
        original=self.frappe.get_doc
        self.frappe.get_doc=lambda dt,name=None:stale if dt==HU and name=='STOCK' else original(dt,name)
        locked=self.subject._lock(HU,'STOCK')
        self.assertEqual(locked.reserved_qty,100)
        self.assertEqual(locked.available_qty,0)
        with self.assertRaises(ValueError):self.start([dict(scan_value='STOCK',qty=100)])
        self.assertFalse(self.data[INPUT])

    def test_cancel_after_inflight_binding_refreshes_claim_and_unreserves_stock(self):
        self.start([dict(scan_value='MESH',qty=100)])
        stale=self.subject.inputs(self.run)
        self.post_source()
        self.subject.inputs=Mock(return_value=stale)
        self.subject.cancel_inputs(self.run,'Supervisor reconciled physical labels',self.profile,self.session)
        self.assertEqual(self.data[HU]['MADE'].reserved_qty,0)
        self.assertTrue(all(row.status=='Cancelled' for row in self.data[INPUT].values()))

    def test_unused_return_after_inflight_binding_keeps_reserved_state_and_correct_balance(self):
        self.start([dict(scan_value='MESH',qty=100)]);self.report(80)
        stale=self.subject.inputs(self.run);self.post_source()
        self.subject.inputs=Mock(return_value=stale)
        self.subject.finalize_input_usage(self.frappe.get_doc(RUN,'RUN'))
        claim=next(iter(self.data[INPUT].values()))
        self.assertEqual(claim.status,'Reserved');self.assertEqual(claim.released_qty,20)
        self.assertEqual(self.data[HU]['MADE'].reserved_qty,80)

    def test_legacy_and_shared_runs_cannot_claim_each_others_output_tags(self):
        self.start([dict(scan_value='MESH',qty=100)])
        legacy=self.add(RUN,'LEGACY',unified_inputs=0,output_claim_key='NEW:LEGACY-OUT')
        with self.assertRaisesRegex(ValueError,'claimed'):self.report(5,'LEGACY-OUT','P1')
        self.report(5,'SHARED-OUT','P2')
        with self.assertRaisesRegex(ValueError,'pending Certificate'):
            self.process._claim_output_identity(legacy,dict(pending_code='SHARED-OUT',handling_unit=None))

    def test_changed_container_occupancy_cannot_replace_a_previewed_source(self):
        with self.assertRaisesRegex(ValueError,'different contents'):
            self.start([dict(scan_value='MESH',qty=100,source_identity='OLD-OCCUPANCY')])
        self.assertFalse(self.data[INPUT])

    def test_claim_limits_and_company_scope_are_server_checks(self):
        with self.assertRaises(ValueError):self.start([dict(scan_value='MESH',qty=101)])
        self.modules['cfg_kanban.services.adhoc_tasks'].company_allowed.return_value=False
        with self.assertRaisesRegex(ValueError,'Company'):self.start([dict(scan_value='STOCK',qty=100)])

    def test_existing_source_gates_cannot_be_bypassed_with_pending_output(self):
        self.master.certificate_requirements=[Row(operation='Certify')]
        with self.assertRaisesRegex(ValueError,'cannot prove'):self.start([dict(scan_value='MESH',qty=100)])

    def test_native_submit_refuses_changed_rows_cancelled_source_and_wrong_binding(self):
        self.start([dict(scan_value='MESH',qty=100)]);self.report(100);self.post_source()
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry)
        entry.items[0].qty=99
        with self.assertRaisesRegex(ValueError,'quantity changed'):self.subject.validate_repack(entry)
        entry.items[0].qty=100;self.data['Stock Entry']['MAN'].docstatus=2
        with self.assertRaisesRegex(ValueError,'not been submitted'):self.subject.validate_repack(entry)
        self.data['Stock Entry']['MAN'].docstatus=1;self.data[DECL]['DECL'].handling_unit='STOCK'
        with self.assertRaises(ValueError):self.subject.validate_repack(entry)
        self.process._issue_output_certificates.assert_not_called()

    def test_source_receipt_and_new_pending_tags_are_protected(self):
        self.start([dict(scan_value='MESH',qty=100)]);self.report(100)
        with self.assertRaisesRegex(ValueError,'pending Certificate'):self.subject.assert_output_available('OUT')
        with self.assertRaisesRegex(ValueError,'supplies certification'):self.subject.protect_declaration(self.frappe.get_doc(DECL,'DECL'))
        self.post_source()
        with self.assertRaisesRegex(ValueError,'supplies certification'):self.subject.protect_source_cancellation(self.frappe.get_doc('Stock Entry','MAN'))

    def test_unprocessed_pending_claim_is_explicitly_returned_at_physical_close(self):
        self.start([dict(scan_value='STOCK',qty=50),dict(scan_value='MESH',qty=50)])
        self.report(50)
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.assertEqual(self.data[RUN]['RUN'].status,'Awaiting ERP Submission')
        pending=[row for row in self.data[INPUT].values() if row.source_kind=='Declared Output'][0]
        self.assertEqual(pending.status,'Cancelled');self.assertEqual(pending.released_qty,50)
        self.assertEqual(len(self.data['Stock Entry']),1)

    def test_reject_quantity_remains_ordinary_stock_and_never_becomes_certified(self):
        self.start([dict(scan_value='STOCK',qty=100)])
        self.process.report_certificate_process_progress('CERT-CYCLE',80,reject_qty=20,output_tag_scan='OUT',event_token='P1',operator_session_token='TOKEN')
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        self.assertEqual(self.data[HU]['STOCK'].current_qty,20)
        self.assertEqual(self.data[HU]['OUT'].current_qty,80)
        self.assertEqual(self.data[HU]['STOCK'].reserved_qty,0)

    def test_controlled_recovery_restores_each_original_source_and_voids_new_tags(self):
        self.start([dict(scan_value='STOCK',qty=100)]);self.report(50,'OUT1','P1');self.report(50,'OUT2','P2')
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        run=self.frappe.get_doc(RUN,'RUN')
        self.assertIsNone(self.subject.recovery_blocker(run))
        self.subject.recover_projection(Row(name='REC',previous_run_status='Completed'),run)
        self.assertEqual(self.data[HU]['STOCK'].current_qty,100)
        self.assertEqual(self.data[HU]['OUT1'].current_qty,0)
        self.assertEqual(self.data[HU]['OUT2'].identity_state,'Void')
        self.assertTrue(all(row.status=='Cancelled' for row in self.data[INPUT].values()))

    def test_later_output_activity_and_direct_repack_cancellation_require_reconciliation(self):
        self.start([dict(scan_value='STOCK',qty=100)]);self.report(100)
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        self.process.submit_certificate_process('RUN',operator_session_token='TOKEN')
        self.add('CFG Kanban Handling Unit Quantity Ledger','LATER',source_handling_unit='OUT',creation='2026-12-16 10:00:01')
        self.assertIn('later quantity activity',self.subject.recovery_blocker(self.frappe.get_doc(RUN,'RUN')))
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry)
        with self.assertRaisesRegex(ValueError,'controlled'):self.subject.protect_repack_cancellation(entry)

    def test_native_batch_bundle_cannot_silently_substitute_another_batch(self):
        self.data[RUN]['RUN'].item_batch_controlled=1
        self.data[HU]['STOCK'].batch_no='B1'
        self.start([dict(scan_value='STOCK',qty=100)]);self.report(100)
        self.process.close_consolidated_certificate_process('CERT-CYCLE',operator_session_token='TOKEN')
        trace=self.modules['cfg_kanban.services.production_trace']
        trace._row_batch_numbers=lambda row:['B1','B2']
        trace._stock_ledger_batch_numbers=Mock(return_value=['B1'])
        trace._submitted_bundle_batch_numbers=Mock(return_value=['B1'])
        entry=self.frappe.get_doc('Stock Entry',self.data[RUN]['RUN'].repack_stock_entry)
        with self.assertRaisesRegex(ValueError,'Batch identity changed'):self.subject.validate_repack(entry)
        self.process._issue_output_certificates.assert_not_called()

    def test_declaration_cohort_limits_and_planned_batch_are_validated_server_side(self):
        import ast
        path=ROOT/'services/output_declarations.py'
        nodes=[node for node in ast.parse(path.read_text()).body if isinstance(node,ast.FunctionDef) and node.name in ('_handoff_choices','_validate_handoff_declaration')]
        namespace={'frappe':self.frappe,'cint':lambda value:int(value or 0),'flt':lambda value:float(value or 0),'EPS':model.EPS}
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),str(path),'exec'),namespace)
        declarations=[Row(source_progress='OP-PROGRESS',qty=60,status='Posted')]
        choices=namespace['_handoff_choices'](Row(name='WO'),self.master,[Row(name='JC')],declarations)
        self.assertEqual(choices[0]['available_qty'],40)
        info=dict(progress_choices=choices,batch_controlled=True)
        producer=Row(enable_certification_output_handoff=1)
        order=Row(name='WO',production_item='ITEM')
        self.add('Batch','B1',item='ITEM')
        namespace['_validate_handoff_declaration'](order,producer,info,40,'OP-PROGRESS','B1')
        for qty,progress,batch in ((41,'OP-PROGRESS','B1'),(40,None,'B1'),(40,'OP-PROGRESS','OTHER')):
            with self.assertRaises(ValueError):namespace['_validate_handoff_declaration'](order,producer,info,qty,progress,batch)

    def test_incompatible_source_batches_are_refused_in_one_work(self):
        self.data[RUN]['RUN'].item_batch_controlled=1
        self.data[DECL]['DECL'].planned_batch='B1'
        self.data[HU]['STOCK'].batch_no='B2'
        with self.assertRaisesRegex(ValueError,'compatible source Batches'):
            self.start([dict(scan_value='MESH',qty=50),dict(scan_value='STOCK',qty=50)])
        self.assertFalse(self.data[INPUT])

    def test_two_concurrent_runs_cannot_claim_the_same_pending_quantity(self):
        second=self.add(RUN,'RUN2',**{k:v for k,v in self.run.items() if k not in ('doctype','name')})
        barrier=threading.Barrier(2);original=self.subject.resolve_source
        def resolve(run,scan,lock=False):
            result=original(run,scan,lock)
            if not lock:barrier.wait(timeout=3)
            return result
        self.subject.resolve_source=resolve
        results=[]
        def worker(name):
            self.local.transaction=True;self.local.held=[]
            try:
                self.start([dict(scan_value='MESH',qty=60)],self.frappe.get_doc(RUN,name));results.append('accepted')
            except ValueError:results.append('denied')
            finally:
                for lock in reversed(self.local.held):lock.release()
        threads=[threading.Thread(target=worker,args=(name,)) for name in ('RUN','RUN2')]
        for thread in threads:thread.start()
        for thread in threads:thread.join(timeout=5)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertCountEqual(results,['accepted','denied'])
        self.assertEqual(sum(row.qty for row in self.data[INPUT].values()),60)
