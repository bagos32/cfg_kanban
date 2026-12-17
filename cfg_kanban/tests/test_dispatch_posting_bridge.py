"""Actual shared API, private dispatch adapter and ERP gateway, offline doubles.

Live MariaDB locking, native ERP controllers and tablet acceptance remain in the
dedicated guide; these tests do not claim to replace live stock acceptance.
"""
import ast
import copy
import datetime as dt
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.services import permission_bridge_model as roles

ROOT = Path(__file__).resolve().parents[1]
M, C, B = 'CFG Kanban Movement Manifest', 'CFG ERP Command', 'CFG Kanban Permission Bridge'
NOW = dt.datetime(2026, 12, 12, 10)


class Row(dict):
    def __getattribute__(self, name):
        if not name.startswith('__') and name in self: return self[name]
        return super().__getattribute__(name)
    def __deepcopy__(self, memo):
        return type(self)({k:copy.deepcopy(v,memo) for k,v in dict.items(self)})
    def __getattr__(self, name):
        if name.startswith('__'): raise AttributeError(name)
        return self.get(name)
    def __setattr__(self, name, value): self[name] = value
    def db_set(self, values, value=None, **kw):
        self.update(values if isinstance(values, dict) else {values: value})
    def reload(self): return self
    def as_dict(self): return dict(self)


def functions(path, ns, names):
    body = []
    for node in ast.parse((ROOT / path).read_text()).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            node.decorator_list = []; body.append(node)
    exec(compile(ast.Module(body=body, type_ignores=[]), str(path), 'exec'), ns)
    return ns


class TestDispatchPostingBridge(unittest.TestCase):
    def setUp(self):
        self.data, self.queue, self.events, self.locks, self.identity_changes = {}, [], [], [], []
        self.denied_native = set(); self.company_limit = []; self.source_error = False
        self.native_terminal = False; self.requirements = []; self.snapshots = {}
        self.profile = Row(name='OP', employee='EMP', active=1, can_complete=1, erp_bridge_roles=[
            Row(erp_role='Dispatch Job', company='Company B', responsibility='Dispatch')])
        self.session = Row(name='SESSION', employee='EMP', operator_profile='OP', terminal_user='terminal@example.com',
            active=1, expires_on=NOW + dt.timedelta(hours=1), terminal_browser_hash='BROWSER', development_proxy=0)
        self.manifest = Row(doctype=M, name='KMF1', source_company='Company B', destination_company='Company B',
            source_warehouse='SOURCE', destination_warehouse='LORRY', logistics_route='ROUTE',
            manifest_type='Internal Warehouse Transfer', internal_transfer_mode='Direct Transfer', state='Prepared',
            auto_submit_internal_dispatch=1, lines=[Row(doctype='CFG Kanban Manifest Line', name='ML1',
                item_code='ITEM', stock_uom='Nos', dispatch_qty=24, handling_unit='HUT1', batch_no=None)])
        self.setup = Row(doctype=B, name='Company B', company='Company B', enabled=1,
            execution_user='private@example.com', allow_dispatch_posting=1)
        self.route = Row(name='ROUTE', active=1, source_company='Company B', destination_company='Company B',
            source_warehouse='SOURCE', destination_warehouse='LORRY', dispatch_responsibility='Dispatch')
        for doctype, doc in [(M,self.manifest),(B,self.setup),('CFG Kanban Logistics Route',self.route),
            ('CFG Kanban Operator Profile',self.profile),('CFG Kanban Operator Session',self.session),
            ('Company',Row(name='Company B',doctype='Company')),
            ('Employee',Row(name='EMP',status='Active')),
            ('Role',Row(name='Dispatch Job',disabled=0)),
            ('User',Row(name='private@example.com',enabled=1,user_type='System User')),
            ('User',Row(name='terminal@example.com',enabled=1,user_type='System User')),
            ('Item',Row(name='ITEM',doctype='Item',stock_uom='Nos',is_stock_item=1)),
            ('Warehouse',Row(name='SOURCE',doctype='Warehouse',company='Company B',is_group=0,disabled=0)),
            ('Warehouse',Row(name='LORRY',doctype='Warehouse',company='Company B',is_group=0,disabled=0))]:
            self.data.setdefault(doctype,{})[doc.name]=doc
        self.data[C] = {}; self.data['Stock Entry'] = {}
        self.data['CFG Kanban Manifest Line']={'ML1':self.manifest.lines[0]}
        self.permissions = {n:[Row(role=r,read=1,create=1,write=1,submit=1) for r in ('Dispatch Job','Private Stock')]
            for n in ('Company',M,'CFG Kanban Manifest Line','Stock Entry','Stock Entry Detail','Warehouse','Item')}
        self.field_levels = {}
        self.f = types.ModuleType('frappe'); self.f.PermissionError=PermissionError
        self.f.session=Row(user=self.session.terminal_user);self.f.local=Row(request=object())
        self.f.whitelist=lambda **kw:lambda fn:fn
        self.f.get_doc=self.get_doc;self.f.get_meta=self.get_meta;self.f.has_permission=self.native_permission
        self.f.get_roles=lambda user=None: ['Private Stock'] if user=='private@example.com' else ['Kanban Terminal','All','Desk User']
        self.f.set_user=self.set_user;self.f.parse_json=lambda value:json.loads(value) if isinstance(value,str) else value
        self.f.as_json=lambda value:json.dumps(value,default=str);self.f.throw=self.throw
        self.f.enqueue=lambda fn,**kwargs:self.queue.append((fn,kwargs))
        self.cache={};self.f.cache=Row(get_value=lambda key:self.cache.get(key),set_value=lambda key,value,**kw:self.cache.__setitem__(key,value))
        self.f.permissions=Row(get_user_permissions=lambda user:{'Company':self.company_limit},
            get_allowed_docs_for_doctype=lambda rows,name:[r['doc'] for r in rows if not r.get('applicable_for') or r['applicable_for']==name])
        self.f.permissions.has_permission=lambda typ,right,doc=None,user=None,raise_exception=False:self.f.has_permission(typ,right,doc=doc,user=user)
        self.f.db=Row(get_value=self.get_value,commit=self.commit,rollback=self.rollback,
            savepoint=lambda name:self.snapshots.__setitem__(name,copy.deepcopy(self.data)),table_exists=lambda n:False,
            set_value=lambda typ,name,field,value,**kw:self.data[typ][name].db_set(field,value))
        self.f.get_traceback=lambda:__import__('traceback').format_exc()
        util=types.ModuleType('frappe.utils');util.flt=lambda v:float(v or 0);util.get_datetime=lambda v:v
        util.getdate=lambda:NOW.date();util.now_datetime=lambda:NOW
        auth=types.ModuleType('cfg_kanban.services.operator_auth');auth.terminal_user_allowed=lambda user:True
        auth.require_operator=self.require_operator
        self.log=types.ModuleType('cfg_kanban.api.logistics')
        self.log._require_route_responsibility=lambda profile,responsibility,action: self.throw('Responsibility denied',PermissionError) if profile.get('wrong_responsibility') else None
        ev=types.ModuleType('cfg_kanban.services.events');ev.record=lambda kind,**values:self.events.append((kind,values))
        feedback=types.ModuleType('cfg_kanban.integrations.logistics_feedback')
        feedback.validate_internal_transfer_evidence=self.validate_evidence
        self.gateway=types.ModuleType('cfg_kanban.integrations.erp_gateway')
        self.gateway.build_internal_transfer_stock_entry=self.build
        self.gateway.get_required_erp_inputs=lambda entry:copy.deepcopy(self.requirements)
        self.gateway.HANDLERS={}
        self.gateway.__dict__.update(frappe=self.f,json=json,now_datetime=lambda:NOW)
        functions('integrations/erp_gateway.py',self.gateway.__dict__,{'execute_command','create_internal_transfer_dispatch','_link_internal_transfer_details'})
        self.gateway.HANDLERS['Create Internal Transfer Dispatch']=self.gateway.create_internal_transfer_dispatch
        mods={'frappe':self.f,'frappe.utils':util,auth.__name__:auth,self.log.__name__:self.log,
            ev.__name__:ev,feedback.__name__:feedback,self.gateway.__name__:self.gateway}
        reads=types.ModuleType('cfg_kanban.services.dispatch_stock_bridge')
        reads.__dict__.update(frappe=self.f,roles=roles)
        functions('services/dispatch_stock_bridge.py',reads.__dict__,
            {'_native_request','_require_native_read','_require_read','_deny'})
        mods[reads.__name__]=reads
        patcher=patch.dict(sys.modules,mods);patcher.start();self.addCleanup(patcher.stop)
        name='cfg_kanban.services.dispatch_posting_bridge'
        spec=importlib.util.spec_from_file_location(name,ROOT/'services/dispatch_posting_bridge.py')
        self.bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.bridge)
        patcher=patch.dict(sys.modules,{name:self.bridge});patcher.start();self.addCleanup(patcher.stop)
        self.log.__dict__.update(frappe=self.f,require_operator=self.require_operator,now_datetime=lambda:NOW,
            canonical_key=lambda *args:'DISPATCH-KMF1',insert_once=self.insert_once,
            execute_command=self.gateway.execute_command,get_manifest=lambda name,token:dict(self.data[M][name]),
            _is_non_stock_operational_manifest=lambda doc:False,_dispatch_retry_available=lambda doc:bool(doc.get('dispatch_command') and self.data[C][doc.dispatch_command].status=='Failed'),
            _set_transfer_status=lambda *a:None,_resolve_manifest_exception=lambda *a:None,
            _manifest_exception=self.manifest_exception)
        functions('api/logistics.py',self.log.__dict__,{'confirm_dispatch','get_dispatch_requirements','_internal_transfer_payload','_dispatch_stage'})
        self.log.build_internal_transfer_stock_entry=self.build
        self.log.get_required_erp_inputs=self.gateway.get_required_erp_inputs
        self.commit()

    def throw(self,msg,exc=ValueError):raise exc(msg)
    def set_user(self,user):
        self.identity_changes.append((self.f.local.request is None,user));self.f.session.user=user
    def get_meta(self,name):
        return Row(name=name,is_submittable=1,permissions=self.permissions[name],get_field=lambda field:
            Row(fieldname=field,permlevel=self.field_levels.get((name,field),0)))
    def get_value(self,doctype,filters,field):
        if isinstance(filters,str):return self.data.get(doctype,{}).get(filters,{}).get(field)
        for doc in self.data.get(doctype,{}).values():
            def matches(k,v):
                if isinstance(v,list):return doc.get(k) in v[1] if v[0]=='in' else doc.get(k,0)<v[1]
                return doc.get(k)==v
            if all(matches(k,v) for k,v in filters.items()):return doc.get(field)
    def get_doc(self,doctype,name=None,**kwargs):
        if isinstance(doctype,dict):return Row(doctype)
        if kwargs.get('for_update'):self.locks.append((doctype,name))
        return self.data[doctype][name]
    def native_permission(self,doctype,right,doc=None,user=None):
        user=user or self.f.session.user
        if user=='terminal@example.com':return self.native_terminal
        return (doctype,right) not in self.denied_native
    def require_operator(self,token,action):
        if token!='TOKEN' or not self.session.active or self.f.session.user!=self.session.terminal_user:
            raise PermissionError('Invalid operator session')
        return self.profile,self.session
    def insert_once(self,doc,key,**kw):
        if self.data[C]:return next(iter(self.data[C].values())),False
        doc.name='CMD1';doc.attempt_count=0;self.data[C][doc.name]=doc;return doc,True
    def commit(self):self.snapshots['transaction']=copy.deepcopy(self.data)
    def rollback(self,save_point=None):
        snap=self.snapshots.get(save_point or 'transaction')
        if snap is not None:
            for typ in list(self.data):
                if typ not in snap:del self.data[typ]
            for typ,docs in snap.items():
                table=self.data.setdefault(typ,{})
                for name in list(table):
                    if name not in docs:del table[name]
                for name,doc in docs.items():
                    if name in table:table[name].clear();table[name].update(copy.deepcopy(doc))
                    else:table[name]=copy.deepcopy(doc)
    def manifest_exception(self,doc,*args):doc.state='Exception';return Row(name='EXC')
    def validate_evidence(self,doc):
        if doc.items[0].qty!=self.manifest.lines[0].dispatch_qty:raise ValueError('Manifest quantities changed')
    def build(self,manifest,payload,command=None):
        env=self
        class Entry(Row):
            def is_new(self):return not bool(self.get('name'))
            def check_permission(self,right):env.check_native('Stock Entry',right)
            def insert(self,ignore_permissions=False):
                if ignore_permissions:raise AssertionError('ERP insert must retain native permission checks')
                env.check_native('Stock Entry','create');env.bridge.protect_stock_entry(self,'before_insert')
                self.name='STE1';env.data['Stock Entry'][self.name]=self
                for index,row in enumerate(self.items):row.name='SED'+str(index)
                return self
            def submit(self):
                env.check_native('Stock Entry','submit');env.bridge.protect_stock_entry(self,'before_submit')
                if env.source_error:raise ValueError('Insufficient ERP stock')
                self.docstatus=1;env.manifest.state='Awaiting Receipt';return self
        return Entry(doctype='Stock Entry',name=None,docstatus=0,
            cfg_movement_manifest=manifest.name,cfg_transfer_stage=payload['stage'],purpose='Material Transfer',
            company=manifest.source_company,items=[Row(qty=r.dispatch_qty,cfg_manifest_line=r.name) for r in manifest.lines])
    def check_native(self,typ,right):
        if not self.native_permission(typ,right):raise PermissionError('Native '+right+' denied')
    def confirm(self,inputs=None):return self.log.confirm_dispatch('KMF1','EVT','TOKEN',inputs)
    def worker(self):
        self.commit();self.f.local.request=None
        try:self.bridge.execute('CMD1')
        finally:self.f.local.request=object()
    def actor(self):return self.bridge.select(self.manifest,self.profile,self.session)
    def command(self):return self.data[C]['CMD1']

    def enable_native(self):
        self.native_terminal=True;self.profile.erp_bridge_roles=[]
        self.f.get_roles=lambda user=None:['Native Dispatch','All','Desk User'] if user==self.session.terminal_user else ['Private Stock']
        self.native_denials=set()
        original=self.f.has_permission
        self.f.has_permission=lambda typ,right,doc=None,user=None:(False if user==self.session.terminal_user and (typ,right) in self.native_denials else original(typ,right,doc=doc,user=user))
        self.f.permissions.has_permission=lambda typ,right,doc=None,user=None,raise_exception=False:self.f.has_permission(typ,right,doc=doc,user=user)
        original_meta=self.f.get_meta
        def meta(typ):
            value=original_meta(typ);old=value.get_field
            def field(name):
                result=old(name)
                if name=='lines':result.fieldtype='Table'
                return result
            value.get_field=field;value.get_permlevel_access=lambda **kw:[0]
            return value
        self.f.get_meta=meta
        model=types.ModuleType('frappe.model')
        fields=('source_company','source_warehouse','destination_warehouse','logistics_route','state',
            'company','item_code','batch_no','stock_uom','dispatch_qty','handling_unit','is_stock_item','item')
        model.get_permitted_fields=lambda typ,**kw:[field for field in fields if not self.field_levels.get((typ,field),0)]
        patcher=patch.dict(sys.modules,{'frappe.model':model});patcher.start();self.addCleanup(patcher.stop)

    def test_native_confirm_uses_normal_gateway_without_a_mirror_or_private_user(self):
        self.enable_native();self.setup.execution_user='NOT-CONFIGURED'
        self.assertIsNone(self.actor())
        self.confirm()
        with self.assertRaisesRegex(ValueError,'Awaiting Receipt'):self.confirm()
        self.assertEqual(len(self.data['Stock Entry']),1)
        self.assertEqual(next(iter(self.data['Stock Entry'].values())).docstatus,1)
        self.assertFalse(self.queue);self.assertFalse(self.identity_changes)
        self.assertNotIn(self.bridge.BINDING,json.loads(self.command().request_payload))
    def test_native_preflight_does_not_queue_or_change_erp_identity(self):
        self.enable_native();self.requirements=[{'fieldname':'test_required','fieldtype':'Data','label':'Required'}]
        result=self.log.get_dispatch_requirements('KMF1','TOKEN')
        self.assertEqual(result['doctype'],'Stock Entry');self.assertEqual(result['fields'],self.requirements)
        self.assertFalse(self.queue);self.assertFalse(self.data[C]);self.assertFalse(self.identity_changes)
    def test_native_confirm_requires_each_stock_entry_right(self):
        self.enable_native()
        for right in ('read','create','write','submit'):
            self.native_denials.add(('Stock Entry',right))
            with self.subTest(right=right),self.assertRaises(PermissionError):self.actor()
            self.native_denials.clear()
        self.assertFalse(self.queue);self.assertFalse(self.data['Stock Entry'])
    def test_native_draft_dispatch_does_not_require_submit_authority(self):
        self.enable_native();self.manifest.auto_submit_internal_dispatch=0
        self.native_denials.add(('Stock Entry','submit'))
        self.confirm();self.assertEqual(next(iter(self.data['Stock Entry'].values())).docstatus,0)
        self.assertFalse(self.identity_changes)
    def test_native_confirm_keeps_company_complete_and_source_field_checks(self):
        self.enable_native();self.company_limit=[{'doc':'OTHER'}]
        with self.assertRaises(PermissionError):self.actor()
        self.company_limit=[];self.profile.can_complete=0
        with self.assertRaises(PermissionError):self.actor()
        self.profile.can_complete=1;self.field_levels[('Item','stock_uom')]=1
        with self.assertRaises(PermissionError):self.actor()
    def test_matching_mirror_confirm_denial_cannot_use_broader_native_permissions(self):
        original=list(self.profile.erp_bridge_roles);self.enable_native();self.profile.erp_bridge_roles=original
        for row in self.permissions['Stock Entry']:
            if row.role=='Dispatch Job':row.create=0
        with self.assertRaisesRegex(PermissionError,'Mirrored roles'):self.actor()
        self.assertFalse(self.identity_changes)
    def test_existing_mirror_bound_command_cannot_be_switched_to_native(self):
        self.confirm();original=self.command().request_payload;self.enable_native()
        with self.assertRaisesRegex(PermissionError,'existing mirrored dispatch request'):self.actor()
        self.assertEqual(self.command().request_payload,original)
        self.assertEqual(len(self.queue),1);self.assertFalse(self.data['Stock Entry'])
    def test_worker_recheck_cannot_fall_back_to_native_after_mirror_revocation(self):
        self.confirm();self.enable_native();binding=json.loads(self.command().request_payload)[self.bridge.BINDING]
        with self.assertRaisesRegex(PermissionError,'No current mirrored role'):
            self.bridge._recheck(self.manifest,binding)
        self.assertFalse(self.data['Stock Entry'])

    def test_terminal_without_native_stock_rights_posts_via_actual_command_gateway(self):
        self.assertFalse(self.native_permission('Stock Entry','create'))
        response=self.confirm();self.assertTrue(response['_cfg_dispatch_bridge']);self.assertEqual(response['state'],'Pending')
        self.assertFalse(self.data['Stock Entry']);self.assertFalse(self.identity_changes)
        self.worker();self.assertEqual(self.command().status,'Completed');self.assertEqual(len(self.data['Stock Entry']),1)
        self.assertEqual(self.data['Stock Entry']['STE1'].docstatus,1)
        self.assertTrue(all(private for private,user in self.identity_changes))
        self.assertEqual(self.f.session.user,'terminal@example.com')
        result=self.bridge.result('CMD1','TOKEN');self.assertEqual(result['value'],dict(manifest_name='KMF1'))
        self.assertNotIn('request_payload',result);self.assertNotIn('private_error',result)
        self.assertEqual(self.events[-1][1]['operator'],'EMP');self.assertEqual(self.events[-1][1]['terminal_user'],'terminal@example.com')
        self.assertIn((M,'KMF1'),self.locks);self.assertIn((C,'CMD1'),self.locks)
        self.assertFalse(self.native_permission('Stock Entry','read'))

    def test_disabled_feature_retains_native_erp_denial(self):
        self.setup.allow_dispatch_posting=0
        with self.assertRaisesRegex(PermissionError,'Native create denied'):self.confirm()
        self.assertFalse(self.identity_changes)

    def test_each_mirrored_posting_right_is_required(self):
        for right in ('read','create','write','submit'):
            with self.subTest(right=right):
                self.permissions['Stock Entry'][0][right]=0
                with self.assertRaisesRegex(PermissionError,'Mirrored roles need'):self.confirm()
                self.permissions['Stock Entry'][0][right]=1
        self.assertFalse(self.queue)

    def test_executor_native_right_is_an_independent_upper_bound(self):
        self.denied_native.add(('Stock Entry','create'))
        with self.assertRaisesRegex(PermissionError,'Private execution user needs Create'):self.confirm()

    def test_secondary_company_is_resolved_from_manifest_not_defaults(self):
        self.profile.erp_bridge_roles.append(Row(erp_role='Dispatch Job',company='Company A'))
        self.assertEqual(self.actor()['setup'].company,'Company B')
        self.profile.erp_bridge_roles=self.profile.erp_bridge_roles[1:]
        with self.assertRaisesRegex(PermissionError,'Native ERP Read'):self.confirm()

    def test_terminal_company_restriction_is_preserved(self):
        self.company_limit=[dict(doc='Company A',applicable_for='Stock Entry')]
        with self.assertRaisesRegex(PermissionError,'outside the terminal user permissions'):self.confirm()

    def test_duplicate_submit_and_worker_retries_reuse_one_command(self):
        self.confirm();second=self.confirm();self.assertEqual(second['job_name'],'CMD1')
        self.assertEqual(len(self.data[C]),1);self.assertEqual(len(self.queue),1)
        self.worker();self.worker();self.assertEqual(len(self.data['Stock Entry']),1);self.assertEqual(self.command().attempt_count,1)

    def test_repeat_after_completed_posting_returns_existing_manifest(self):
        self.confirm();self.worker();self.manifest.state='Received'
        result=self.confirm()
        self.assertEqual(result['name'],'KMF1');self.assertEqual(len(self.queue),1)
        self.assertEqual(len(self.data['Stock Entry']),1)

    def test_revoked_identity_permissions_stop_queued_posting(self):
        for field,value in [('active',0),('can_complete',0),('wrong_responsibility',True)]:
            with self.subTest(field=field):
                self.setUp_request_if_needed()
                self.confirm();self.profile[field]=value;self.worker()
                self.assertEqual(self.command().status,'Failed');self.assertFalse(self.data['Stock Entry'])
                self.profile[field]=1 if field in ('active','can_complete') else False
                self.manifest.state='Prepared'

    def setUp_request_if_needed(self):
        if self.data[C]:self.data[C].clear();self.manifest.dispatch_command=None

    def test_bridge_disable_after_enqueue_is_denied(self):
        self.confirm();self.setup.allow_dispatch_posting=0;self.worker()
        self.assertEqual(self.command().status,'Failed');self.assertFalse(self.data['Stock Entry'])

    def test_changed_source_is_denied_before_erp_posting(self):
        self.confirm();self.manifest.lines[0].dispatch_qty=25;self.worker()
        self.assertEqual(self.command().status,'Failed');self.assertFalse(self.data['Stock Entry'])

    def test_changed_payload_cannot_be_injected_into_queued_command(self):
        self.confirm();p=json.loads(self.command().request_payload);p['stage']='Receipt'
        self.command().request_payload=json.dumps(p);self.worker()
        self.assertEqual(self.command().status,'Failed');self.assertFalse(self.data['Stock Entry'])

    def test_native_stock_validation_failure_rolls_back_then_explicit_retry_reuses_command(self):
        self.confirm();self.source_error=True;self.worker()
        self.assertEqual(self.command().status,'Failed');self.assertFalse(self.data['Stock Entry'])
        self.assertEqual(self.manifest.state,'Exception')
        self.source_error=False;self.confirm();self.worker()
        self.assertEqual(self.command().status,'Completed');self.assertEqual(len(self.data[C]),1)

    def test_preflight_runs_in_private_worker_and_returns_only_field_descriptors(self):
        receipt=self.log.get_dispatch_requirements('KMF1','TOKEN')
        self.assertTrue(receipt['job_name'].startswith('DPR-'));self.assertFalse(self.identity_changes)
        self.f.local.request=None;self.bridge._requirements_worker(receipt['job_name']);self.f.local.request=object()
        result=self.bridge.result(receipt['job_name'],'TOKEN')
        self.assertEqual(result['value'],dict(doctype='Stock Entry',fields=[]));self.assertFalse(self.data['Stock Entry'])

    def test_required_input_field_permission_and_unknown_input_rejections(self):
        actor=self.actor();desc=[dict(scope='parent',fieldname='cost_center',fieldtype='Data',default=None)]
        self.field_levels[('Stock Entry','cost_center')]=1
        with self.assertRaisesRegex(PermissionError,'required Stock Entry.cost_center'):self.bridge._field_inputs(actor,desc)
        self.field_levels.clear()
        with self.assertRaisesRegex(PermissionError,'current missing required fields'):
            self.bridge._field_inputs(actor,desc,dict(parent=dict(company='Company A')))

    def test_native_erp_and_http_context_are_not_overridden(self):
        unrelated=Row(doctype='Stock Entry',company='Other')
        self.assertIsNone(self.bridge.protect_stock_entry(unrelated))
        with self.assertRaisesRegex(PermissionError,'worker-only'):
            with self.bridge._private(self.actor()):pass
        self.assertFalse(self.identity_changes)

    def test_private_worker_rejects_unrelated_or_receipt_stock_entries(self):
        actor=self.actor();self.f.local.request=None
        with self.bridge._private(actor):
            for bad in [dict(cfg_transfer_stage='Receipt'),dict(cfg_movement_manifest='OTHER'),dict(company='Company A'),dict(purpose='Manufacture')]:
                entry=self.build(self.manifest,dict(stage='Direct'));entry.update(bad)
                with self.assertRaisesRegex(PermissionError,'outside its outbound Manifest'):self.bridge.protect_stock_entry(entry)
        self.f.local.request=object()

    def test_removed_role_cannot_read_a_completed_result(self):
        self.confirm();self.worker();self.profile.erp_bridge_roles=[]
        with self.assertRaisesRegex(PermissionError,'No current mirrored role'):self.bridge.result('CMD1','TOKEN')

    def test_wrong_session_cannot_poll_a_job(self):
        self.confirm();self.session.name='OTHER'
        with self.assertRaisesRegex(PermissionError,'another operator session'):self.bridge.result('CMD1','TOKEN')

    def test_existing_private_mobile_identity_keeps_its_original_adapter(self):
        self.f.session.user='private@example.com';self.assertIsNone(self.bridge.select(self.manifest,self.profile,self.session))

    def test_vehicle_loading_plan_uses_its_claimed_lorry_and_rechecks_the_link(self):
        self.manifest.dispatch_plan='DPL1'
        plan=Row(name='DPL1',movement_manifest='KMF1',company='Company B',source_warehouse='SOURCE',
            vehicle_warehouse='LORRY',logistics_route='ROUTE')
        self.data['CFG Kanban Dispatch Plan']={'DPL1':plan}
        # Vehicle choice is authorised by the Plan; a fixed route destination
        # need not be the lorry currently claimed for this Plan.
        self.route.destination_warehouse='DEFAULT-LORRY'
        self.assertIsNotNone(self.actor())
        plan.movement_manifest='OTHER'
        with self.assertRaisesRegex(PermissionError,'outside its current vehicle Dispatch Plan'):self.actor()

    def test_draft_dispatch_is_created_without_automatic_submit(self):
        self.manifest.auto_submit_internal_dispatch=0
        self.permissions['Stock Entry'][0].submit=0
        self.confirm();self.worker()
        self.assertEqual(self.command().status,'Completed')
        self.assertEqual(self.data['Stock Entry']['STE1'].docstatus,0)
        self.assertEqual(self.manifest.dispatch_stock_entry,'STE1')
        self.assertEqual(self.manifest.state,'Dispatch Document Pending')

    def test_preexisting_draft_is_reused_by_the_real_gateway_handler(self):
        entry=self.build(self.manifest,dict(stage='Direct'));entry.name='STE1'
        self.data['Stock Entry']['STE1']=entry;self.manifest.dispatch_stock_entry='STE1'
        self.confirm();self.worker()
        self.assertEqual(self.command().status,'Completed')
        self.assertEqual(len(self.data['Stock Entry']),1);self.assertEqual(entry.docstatus,1)

    def test_pending_status_survives_manifest_refresh_without_returning_erp_payload(self):
        self.confirm()
        status=self.bridge.manifest_status(self.manifest,self.profile,self.session)
        self.assertEqual(status,dict(command_name='CMD1',state='Pending'))
        self.assertNotIn('TOKEN',self.command().request_payload)
        self.session.name='OTHER'
        self.assertIsNone(self.bridge.manifest_status(self.manifest,self.profile,self.session))

    def test_private_executor_and_mirrored_roles_are_rechecked_in_worker(self):
        self.confirm();self.permissions['Stock Entry'][0].create=0;self.worker()
        self.assertEqual(self.command().status,'Failed');self.assertFalse(self.data['Stock Entry'])

    def test_result_identifier_rejects_non_string_filters(self):
        with self.assertRaisesRegex(PermissionError,'Invalid dispatch request identifier'):
            self.bridge.result({'name':'CMD1'},'TOKEN')

    def test_recovery_manifest_keeps_its_original_dedicated_path(self):
        self.manifest.dispatch_recovery_review='RECOVERY1'
        self.assertIsNone(self.bridge.select(self.manifest,self.profile,self.session))

    def test_schema_default_off_and_denial_hooks_keep_existing_handlers(self):
        d=json.loads((ROOT/'cfg_kanban/doctype/cfg_kanban_permission_bridge/cfg_kanban_permission_bridge.json').read_text())
        field=next(x for x in d['fields'] if x['fieldname']=='allow_dispatch_posting');self.assertEqual(field['default'],'0')
        hooks=(ROOT/'hooks.py').read_text()
        self.assertIn('dispatch_posting_bridge.protect_stock_entry',hooks)
        self.assertIn('cfg_kanban.integrations.erp_feedback.validate_stock_entry',hooks)


if __name__=='__main__':unittest.main()
