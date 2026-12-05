"""Mirrored role decisions and private trigger-card execution using test records only.

These tests use real bridge services and the existing mapper/state writer with
in-memory ERP/Frappe adapters. They do not establish native-site acceptance.
"""
import ast
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from cfg_kanban.services import permission_bridge_model as model

ROOT=Path(__file__).resolve().parents[1]
TARGET='Bridge Test Inspection'
CHILD='Bridge Test Reading'
NOW=dt.datetime(2026,12,4,12)


class Row(dict):
    def __getattr__(self,k):
        if k.startswith('__'):raise AttributeError(k)
        return self.get(k)
    def __setattr__(self,k,v):self[k]=v


class ChildDocument:
    """Frappe child-row contract: attributes and .get(), no dict subscription."""
    def __init__(self, **values):
        self.__dict__.update(values)

    def get(self, key, default=None):
        return getattr(self, key, default)


class Record(Row):
    def __init__(self,fixture,**values):
        super().__init__(values);object.__setattr__(self,'fixture',fixture);self.flags=Row()
    def __deepcopy__(self,memo):
        out=Record(self.fixture);memo[id(self)]=out;out.update(copy.deepcopy(dict(self),memo));return out
    def set(self,k,v):self[k]=v
    def append(self,k,v):self.setdefault(k,[]).append(Row(v))
    def insert(self,ignore_permissions=False):
        f=self.fixture
        if not ignore_permissions:self.check_permission('create')
        if self.doctype==TARGET:
            f.posting_users.append(f.user)
            if f.validation_error:raise ValueError('private valuation is 991234.56')
            if not self.summary:raise ValueError('Summary required')
        if not self.name:self.name=('KBJ-' if self.doctype=='CFG Kanban Bridge Job' else 'TARGET-')+str(len(f.data.get(self.doctype,{}))+1)
        self.docstatus=0;f.data.setdefault(self.doctype,{})[self.name]=self
        f.writes.append((self.doctype,ignore_permissions));return self
    def save(self):self.check_permission('write');return self
    def submit(self):
        self.check_permission('write');self.check_permission('submit');self.docstatus=1
        if self.fixture.submit_callback:self.fixture.submit_callback(self)
        return self
    def db_set(self,key,value=None,update_modified=True):
        values=key if isinstance(key,dict) else {key:value}
        self.update(values)
        self.fixture.data[self.doctype][self.name].update(values)
    def update(self,*args,**kwargs):super().update(*args,**kwargs);return self
    def check_permission(self,action):
        if not self.fixture.has_permission(self.doctype,ptype=action,doc=self):raise PermissionError('Native '+action+' denied')
    def get_doc_before_save(self):return self.get('_before')
    def reload(self):
        source=self.fixture.data[self.doctype][self.name]
        if source is not self:self.clear();self.update(copy.deepcopy(dict(source)))
        return self


def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path);module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module);return module


def load_functions(path,namespace):
    body=[]
    for n in ast.parse((ROOT/path).read_text()).body:
        if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.Assign)):
            if isinstance(n,ast.FunctionDef):n.decorator_list=[]
            body.append(n)
    exec(compile(ast.Module(body=body,type_ignores=[]),str(path),'exec'),namespace)
    return namespace


class BridgeFixture(unittest.TestCase):
    def setUp(self):
        self.data={};self.meta={};self.user='terminal@example.com';self.roles={self.user:['Kanban Terminal','All','Desk User'],'private@example.com':['Inspection Role','All','Desk User']}
        self.writes=[];self.posting_users=[];self.queued=[];self.events=[];self.validation_error=False;self.committed={};self.savepoints={};self.company_permissions=[];self.submit_callback=None
        self.f=types.ModuleType('frappe');self.f.session=Row(user=self.user);self.f.local=Row(request=None)
        self.f.PermissionError=PermissionError;self.f._=lambda text,*a,**k:text;self.f._dict=Row
        self.f.get_doc=self.get_doc;self.f.get_meta=lambda name:self.meta[name];self.f.has_permission=self.has_permission
        self.f.get_roles=lambda user=None:self.roles.get(user or self.user,[])
        self.f.only_for=lambda roles:self.only_for(roles)
        self.f.throw=lambda message,kind=ValueError:(_ for _ in ()).throw(kind(message))
        self.f.whitelist=lambda *a,**k:(lambda fn:fn)
        self.f.set_user=self.set_user;self.f.enqueue=lambda method,**kwargs:self.queued.append((method,kwargs))
        self.f.get_traceback=lambda:'private traceback valuation=991234.56';self.f.as_json=json.dumps
        self.f.permissions=Row(get_user_permissions=lambda user:{'Company':self.company_permissions},
            get_allowed_docs_for_doctype=lambda rows,dt:[r['doc'] for r in rows if not r.get('applicable_for') or r['applicable_for']==dt])
        self.f.db=Row(get_value=self.get_value,exists=self.exists,set_value=self.set_value,table_exists=lambda name:True,
            savepoint=self.savepoint,rollback=self.rollback,commit=self.commit)
        utils=types.ModuleType('frappe.utils');utils.cint=lambda v:int(v or 0);utils.flt=lambda v:float(v or 0)
        utils.now_datetime=lambda:NOW;utils.getdate=lambda v=None:dt.date.fromisoformat(str(v or NOW.date())[:10])
        utils.get_datetime=lambda v:v if isinstance(v,dt.datetime) else dt.datetime.fromisoformat(str(v))
        modules={'frappe':self.f,'frappe.utils':utils}
        self.patcher=patch.dict(sys.modules,modules);self.patcher.start();self.addCleanup(self.patcher.stop)
        self.names=['cfg_kanban.services.permission_bridge','cfg_kanban.services.permission_bridge_actions','cfg_kanban.services.doctype_action_runs','cfg_kanban.services.doctype_action_writer','cfg_kanban.services.operator_auth','cfg_kanban.services.doctype_actions']
        originals={n:sys.modules.get(n) for n in self.names}
        def restore():
            for n,m in originals.items():
                if m is None:sys.modules.pop(n,None)
                else:sys.modules[n]=m
        self.addCleanup(restore)
        self.bridge=load_module(self.names[0],'services/permission_bridge.py')
        self.actions=load_module(self.names[1],'services/permission_bridge_actions.py')
        self.runs=types.ModuleType(self.names[2]);self.writer=types.ModuleType(self.names[3]);self.auth=types.ModuleType(self.names[4]);self.policies=types.ModuleType(self.names[5])
        for m in (self.runs,self.writer,self.auth,self.policies):sys.modules[m.__name__]=m
        import cfg_kanban.services as package
        for module in (self.bridge,self.actions,self.runs,self.writer,self.auth,self.policies):
            context=patch.object(package,module.__name__.rsplit('.',1)[-1],module,create=True)
            context.start();self.addCleanup(context.stop)
        self.add('Role','Inspection Role',disabled=0)
        self.add('User',self.user,enabled=1,user_type='System User')
        self.add('User','private@example.com',enabled=1,user_type='System User')
        self.add('Employee','EMP',status='Active')
        self.profile=self.add('CFG Kanban Operator Profile','OP',employee='EMP',active=1,can_start=1,
            erp_bridge_roles=[ChildDocument(erp_role='Inspection Role',company='A')],allowed_workstations=[],allowed_operations=[])
        self.session=self.add('CFG Kanban Operator Session','SESSION',employee='EMP',active=1,operator_profile='OP',terminal_user=self.user,expires_on=NOW+dt.timedelta(hours=1),development_proxy=0)
        self.setup=self.add(self.bridge.BRIDGE,'BRIDGE',company='A',enabled=1,allow_doctype_actions=1,execution_user='private@example.com',modified='SETUP-1')
        self.source=self.add('CFG Kanban Card','CARD',company='A',card_type='DocType Action Card',operation=None,workstation=None)
        fields=[Row(fieldname='summary',fieldtype='Data',label='Summary',reqd=1,permlevel=0),Row(fieldname='secret_cost',fieldtype='Currency',permlevel=1),Row(fieldname='company',fieldtype='Link',options='Company',permlevel=0)]
        permissions=[Row(role='Inspection Role',permlevel=0,read=1,create=1,write=1,submit=1)]
        self.metadata(TARGET,fields,permissions)
        self.config=dict(permission_mode=self.bridge.MODE,permission_bridge='BRIDGE',company='A',posting_policy='Submit When Authorized',parent=[dict(fieldname='summary',source_type='Operator Input',show_to_operator=1,read_only=0,required_in_kanban=1)],tables=[],columns=[],max_child_rows=10)
        snapshot=dict(configuration=self.config)
        self.run=self.add('CFG Kanban DocType Action Run','RUN',state='Form In Progress',source_doctype=self.source.doctype,source_name=self.source.name,source_event='On Scan',action_profile='FORM',operator_employee='EMP',terminal_user=self.user,
            target_doctype=TARGET,target_name=None,target_docstatus=0,bridge_job=None,mapping_hash=model.fingerprint(snapshot),mapping_snapshot=json.dumps(snapshot),form_payload=None)
        self.runs.assert_pinned_snapshot_compatible=lambda run:json.loads(run.mapping_snapshot)
        self.runs.public_run=lambda run,**kw:dict(name=run.name,state=run.state,target_name=run.target_name)
        self.runs.get_locked_run=lambda name:self.data[self.run.doctype][name]
        self.runs.transition_run=self.transition;self.runs.record_run_attempt=lambda *a,**k:self.events.append((a,k))
        self.runs.DIRECT_CARD_DOCTYPE='CFG Kanban Card';self.runs._SOURCE_ACTION={};self.runs._is_action_supervisor=lambda p:False
        self.runs._assert_direct_card_available=self.available
        self.auth.ACTION_FLAGS={'task_start':'can_start'};self.auth._require_terminal_user=lambda:None
        self.policies.HARD_DENIED_TARGETS={'User','Role','BOM','Employee'};self.policies.HARD_DENIED_MODULES={'Core'}
        self.writer.__dict__.update(load_functions('services/doctype_action_writer.py',dict(
            frappe=self.f,_=self.f._,hashlib=hashlib,json=json,cint=utils.cint,flt=utils.flt,
            getdate=utils.getdate,get_datetime=utils.get_datetime,now_datetime=utils.now_datetime,
            authorize_run_actor=lambda run,token:(self.source,self.profile,self.session),
            assert_pinned_snapshot_compatible=self.runs.assert_pinned_snapshot_compatible,
            get_locked_run=self.runs.get_locked_run,get_attempt_for_retry_token=lambda token:None,
            public_run=self.runs.public_run,record_run_attempt=self.runs.record_run_attempt,
            transition_run=self.transition,sanitize_error=str,canonical_key=lambda *v:model.fingerprint(v))))
        self.writer._release_gate_or_reconcile=lambda *a:None
        self.writer.snapshot_action_evidence=lambda *a:None
        self.initial_roles=copy.deepcopy(self.roles)
        self.addCleanup(lambda:self.assertEqual(self.roles,self.initial_roles))
        self.addCleanup(lambda:self.assertIsNone(model.current_actor()))
        self.commit()

    def set_user(self,user):self.user=user;self.f.session.user=user
    def only_for(self,roles):
        roles=[roles] if isinstance(roles,str) else roles
        if not set(roles)&set(self.roles.get(self.user,[])):raise PermissionError('Native administrator role required')
    def add(self,doctype,name,**values):
        doc=Record(self,doctype=doctype,name=name,**values);self.data.setdefault(doctype,{})[name]=doc;return doc
    def metadata(self,name,fields,permissions,**extra):
        self.meta[name]=Row(name=name,module='Custom Operations',fields=fields,permissions=permissions,is_submittable=1,issingle=0,istable=0,**extra)
        self.meta[name].get_field=lambda field:next((f for f in fields if f.fieldname==field),None)
    def get_doc(self,doctype,name=None,**kwargs):
        if isinstance(doctype,dict):return Record(self,**doctype)
        return self.data[doctype][name]
    def matches(self,doc,filters):
        return all(doc.get(k)==v for k,v in (filters or {}).items())
    def get_value(self,doctype,filters,field='name',**kwargs):
        doc=self.data.get(doctype,{}).get(filters) if isinstance(filters,str) else next((d for d in self.data.get(doctype,{}).values() if self.matches(d,filters)),None)
        if doc is None:return None
        if isinstance(field,list):return Row({k:doc.get(k) for k in field})
        return doc.get(field)
    def exists(self,doctype,filters):return self.get_value(doctype,filters,'name')
    def set_value(self,doctype,name,values,update_modified=False):self.data[doctype][name].update(values)
    def has_permission(self,doctype,ptype='read',doc=None,user=None):
        meta=self.meta.get(doctype)
        if not meta:return False
        roles=self.roles.get(user or self.user,[])
        return model.allowed(meta.permissions,roles,ptype,is_owner=bool(doc and doc.get('owner')==(user or self.user)))
    def transition(self,name,state,profile,session,token,**kwargs):
        run=self.data[self.run.doctype][name];run.state=state;run.update(kwargs.get('values') or {});return run,True
    def available(self,source,expected_profile=None):
        if source.get('disabled'):raise PermissionError('Card disabled')
    def savepoint(self,name):self.savepoints[name]=copy.deepcopy(self.data)
    def rollback(self,save_point=None):self.data=copy.deepcopy(self.savepoints[save_point] if save_point else self.committed)
    def commit(self):self.committed=copy.deepcopy(self.data)
    def context(self):return self.bridge.action_context(self.run,self.source,self.profile,self.session)
    def enqueue(self,token='request-token-12345',**values):return self.actions.enqueue_action(self.run,self.source,self.profile,self.session,token,values or dict(summary='Check cartons'))
    def execute(self,job=None):return self.actions.execute_job(job or self.run.bridge_job)


class TestMirroredRoleModel(unittest.TestCase):
    def test_arbitrary_existing_roles_and_scope_dates(self):
        rows=[dict(erp_role='Custom Inspector 42',company='A',workstation='LINE1',effective_from='2026-12-01',effective_until='2026-12-10')]
        self.assertEqual(model.selected_roles(rows,dict(company='A',workstation='LINE1'),{'Custom Inspector 42'},'2026-12-04'),['Custom Inspector 42'])
        for context,active,day in [(dict(company='B',workstation='LINE1'),{'Custom Inspector 42'},'2026-12-04'),(dict(company='A'),{'Custom Inspector 42'},'2026-12-04'),(dict(company='A',workstation='LINE1'),set(),'2026-12-04'),(dict(company='A',workstation='LINE1'),{'Custom Inspector 42'},'2026-12-11')]:
            self.assertEqual(model.selected_roles(rows,context,active,day),[])
        self.assertEqual(model.selected_roles([dict(erp_role='Administrator',company='A')],dict(company='A'),{'Administrator'},'2026-12-04'),[])
    def test_document_rows_apply_company_every_scope_and_inclusive_validity(self):
        values=dict(erp_role='Trip Role',company='A',operation='Delivery',workstation='Lorry',
            responsibility='Customer Delivery',effective_from=dt.date(2026,12,5),effective_until=dt.date(2026,12,6))
        context=dict(company='A',operation='Delivery',workstation='Lorry',responsibility='Customer Delivery')
        for factory in (dict, ChildDocument):
            row=factory(**values)
            for day in ('2026-12-05','2026-12-06'):
                with self.subTest(row_type=factory.__name__,day=day):
                    self.assertEqual(model.selected_roles([row],context,{'Trip Role'},day),['Trip Role'])
            for key in ('company','operation','workstation','responsibility'):
                for wrong in ('Other',None):
                    with self.subTest(row_type=factory.__name__,scope=key,value=wrong):
                        self.assertEqual(model.selected_roles([row],dict(context,**{key:wrong}),{'Trip Role'},'2026-12-05'),[])
            for day in ('2026-12-04','2026-12-07'):
                self.assertEqual(model.selected_roles([row],context,{'Trip Role'},day),[])
            self.assertEqual(model.selected_roles([row],context,set(),'2026-12-05'),[])
            self.assertEqual(model.selected_roles([factory(erp_role='Trip Role')],context,{'Trip Role'},'2026-12-05'),[])
            self.assertEqual(model.selected_roles([factory(erp_role='Administrator',company='A')],context,{'Administrator'},'2026-12-05'),[])

    def test_unscoped_document_assignment_combines_with_dict_without_duplicate_role(self):
        rows=[ChildDocument(erp_role='Trip Role',company='A'),dict(erp_role='Trip Role',company='A'),
            ChildDocument(erp_role='Another Role',company='A')]
        self.assertEqual(model.selected_roles(rows,dict(company='A'),{'Trip Role','Another Role'},'2026-12-05'),['Another Role','Trip Role'])

    def test_role_union_field_levels_and_owner_conditions(self):
        perms=[dict(role='ReadOnly',read=1),dict(role='Owner',read=1,write=1,create=1,submit=1,if_owner=1),dict(role='Cost',read=1,write=1,permlevel=1)]
        self.assertTrue(model.allowed(perms,['ReadOnly'],'read'));self.assertFalse(model.allowed(perms,['ReadOnly'],'write'))
        self.assertFalse(model.allowed(perms,['Owner'],'submit'));self.assertTrue(model.allowed(perms,['Owner'],'submit',is_owner=True))
        self.assertTrue(model.allowed(perms,['Owner'],'create'))
        self.assertFalse(model.field_allowed(perms,['Owner'],dict(permlevel=1),'read',is_owner=True))
        self.assertTrue(model.field_allowed(perms,['Cost'],dict(permlevel=1),'create'))
        self.assertFalse(model.allowed(perms,['ReadOnly'],'arbitrary-method'))


class TestPermissionBridge(BridgeFixture):
    def test_terminal_native_denied_but_mirrored_card_posts_in_private_worker(self):
        with self.assertRaises(PermissionError):Record(self,doctype=TARGET,owner=self.user).check_permission('create')
        result=self.enqueue();self.assertTrue(result['queued']);self.assertFalse(self.data.get(TARGET))
        self.assertEqual(set(self.queued[0][1]),{'queue','enqueue_after_commit','job_name','bridge_job'})
        job=self.data[self.bridge.JOB][self.run.bridge_job];self.assertNotIn('operator_session_token',job.payload_json)
        self.commit();result=self.execute();self.assertEqual(result['state'],'Completed')
        target=next(iter(self.data[TARGET].values()));self.assertEqual(target.docstatus,1);self.assertEqual(target.owner,'terminal@example.com')
        self.assertEqual(target.summary,'Check cartons');self.assertEqual(self.posting_users,['private@example.com'])
        self.assertEqual(self.user,'terminal@example.com')
        with self.assertRaises(PermissionError):target.check_permission('read')
        self.assertEqual(self.run.state,'Submitted')
    def test_permission_inspector_accepts_native_child_rows_and_keeps_exact_responsibility(self):
        self.policies.PILOT_TARGETS=set()
        self.profile.erp_bridge_roles[0].responsibility='Customer Delivery'
        api=load_functions('api/permission_bridge.py',dict(frappe=self.f,model=model,bridge=self.bridge,
            getdate=lambda:dt.date(2026,12,5)))
        with self.assertRaises(PermissionError):
            api['inspect_permissions']('OP','A',TARGET,responsibility='Customer Delivery')
        with patch.dict(self.roles,{self.user:['System Manager']}):
            result=api['inspect_permissions']('OP','A',TARGET,responsibility='Customer Delivery')
            self.assertIn('Inspection Role',result['roles']);self.assertTrue(result['permissions']['read'])
            wrong=api['inspect_permissions']('OP','A',TARGET,responsibility='Logistic / Driver')
            self.assertEqual(wrong['roles'],[]);self.assertFalse(wrong['permissions']['read'])
        self.assertFalse(self.writes);self.assertFalse(self.queued)

    def test_role_definition_edit_is_live_without_changing_native_user_assignments(self):
        self.meta[TARGET].permissions[0].create=0
        with self.assertRaises(PermissionError):self.enqueue()
        self.meta[TARGET].permissions[0].create=1
        self.assertTrue(self.enqueue()['queued'])
        self.assertFalse(self.has_permission(TARGET,'create'))
    def test_role_revocation_or_disabled_profile_before_worker_creates_no_target(self):
        self.enqueue();self.commit();self.data['Role']['Inspection Role'].disabled=1
        result=self.execute();self.assertEqual(result['state'],'Denied');self.assertFalse(self.data.get(TARGET))
        self.assertEqual(self.data['CFG Kanban Operator Session']['SESSION'].active,1)
    def test_permission_changes_fence_an_already_queued_request(self):
        self.enqueue();self.commit();self.meta[TARGET].permissions[0].submit=0
        self.assertEqual(self.execute()['state'],'Denied');self.assertFalse(self.data.get(TARGET))
    def test_repeated_post_and_worker_retry_reuse_one_document(self):
        first=self.enqueue();second=self.enqueue();self.assertEqual(first['bridge_job']['name'],second['bridge_job']['name'])
        with self.assertRaises(PermissionError):self.enqueue(summary='Different input')
        self.commit();self.execute();self.execute();self.assertEqual(len(self.data[TARGET]),1);self.assertEqual(len(self.queued),1)
    def test_company_source_or_session_substitution_is_denied(self):
        for field,value in [('company','B'),('company',None)]:
            old=self.source[field];self.source[field]=value
            with self.assertRaises(PermissionError):self.enqueue()
            self.source[field]=old
        self.session.employee='OTHER'
        with self.assertRaises(PermissionError):self.enqueue()
    def test_company_user_permission_applicable_to_target_is_preserved(self):
        self.company_permissions=[dict(doc='B',applicable_for=TARGET)]
        with self.assertRaises(PermissionError):self.enqueue()
        self.company_permissions[0]['applicable_for']='Other DocType'
        self.assertTrue(self.enqueue()['queued'])
    def test_native_validation_failure_rolls_back_target_and_hides_private_error(self):
        self.enqueue();self.commit();self.validation_error=True
        result=self.execute();self.assertEqual(result['state'],'Failed');self.assertFalse(self.data.get(TARGET))
        self.assertNotIn('991234',json.dumps(result));self.assertEqual(self.user,'terminal@example.com')
        job=self.data[self.bridge.JOB][self.run.bridge_job];self.assertIn('991234',job.private_error)
    def test_field_permission_level_denies_unreadable_or_unwritable_mapping(self):
        self.config['parent'].append(dict(fieldname='secret_cost',source_type='Fixed Value',default_value='991234.56',show_to_operator=0))
        self.run.mapping_snapshot=json.dumps(dict(configuration=self.config));self.run.mapping_hash=model.fingerprint(dict(configuration=self.config))
        with self.assertRaises(PermissionError):self.enqueue()
        self.assertFalse(self.queued)
    def test_browser_execution_identity_and_http_worker_calls_are_blocked(self):
        self.set_user('private@example.com')
        with self.assertRaises(PermissionError):self.bridge.deny_execution_user_http()
        self.set_user('terminal@example.com');self.bridge.deny_execution_user_http()
        self.enqueue();self.commit();self.f.local.request=object()
        with self.assertRaises(PermissionError):self.execute()
        self.assertFalse(self.data.get(TARGET))
    def test_employee_or_session_revocation_and_cancelled_run_deny_before_post(self):
        self.enqueue();self.commit();self.run.state='Cancelled'
        self.assertEqual(self.execute()['state'],'Denied');self.assertFalse(self.data.get(TARGET))
    def test_arbitrary_input_cannot_select_company_owner_or_unmapped_price(self):
        for values in (dict(owner='private@example.com'),dict(company='B'),dict(secret_cost=1)):
            with self.assertRaises(PermissionError):self.enqueue(**dict(summary='Check',**values))
        self.assertFalse(self.data.get(TARGET));self.assertFalse(self.queued)
    def test_queued_payload_tamper_is_rejected(self):
        self.enqueue();self.commit();job=self.data[self.bridge.JOB][self.run.bridge_job]
        payload=json.loads(job.payload_json);payload['payload']['parent']['summary']='tampered';job.payload_json=json.dumps(payload)
        self.assertEqual(self.execute()['state'],'Denied');self.assertFalse(self.data.get(TARGET))
    def test_context_is_finally_reset_and_never_grants_native_role(self):
        actor=self.context()
        with self.assertRaisesRegex(ValueError,'failure'),self.bridge.use_context(actor):
            self.assertIs(self.bridge.current(),actor);raise ValueError('failure')
        self.assertIsNone(self.bridge.current());self.assertFalse(self.has_permission(TARGET,'create'))
    def test_running_worker_is_fenced_and_never_recreates_uncertain_document(self):
        self.enqueue();self.commit();job=self.data[self.bridge.JOB][self.run.bridge_job];job.state='Running'
        result=self.execute();self.assertEqual(result['state'],'Needs Reconciliation');self.assertFalse(self.data.get(TARGET))


class TestBridgeAdditionalBoundaries(BridgeFixture):
    def test_disabled_company_bridge_has_no_native_fallback(self):
        self.setup.enabled=0
        with self.assertRaises(PermissionError):self.enqueue()
        self.assertFalse(self.queued);self.assertFalse(self.data.get(TARGET))

    def test_missing_executor_permissions_is_rejected_before_a_job_is_created(self):
        self.roles['private@example.com']=['All','Desk User'];self.initial_roles=copy.deepcopy(self.roles)
        with self.assertRaisesRegex(PermissionError,'private execution user'):self.enqueue()
        self.assertFalse(self.queued)

    def test_session_expiry_inactive_employee_and_missing_action_flag_deny_queued_work(self):
        for change in ('expired','employee','flag','profile','session','card'):
            with self.subTest(change=change):
                fixture=BridgeFixture(methodName='runTest')
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                fixture.enqueue();fixture.commit()
                if change=='expired':fixture.session.expires_on=NOW-dt.timedelta(seconds=1)
                if change=='employee':fixture.data['Employee']['EMP'].status='Left'
                if change=='flag':fixture.profile.can_start=0
                if change=='profile':fixture.profile.active=0
                if change=='session':fixture.session.active=0
                if change=='card':fixture.source.disabled=1
                try:
                    self.assertEqual(fixture.execute()['state'],'Denied');self.assertFalse(fixture.data.get(TARGET))
                finally:
                    fixture.doCleanups()

    def test_read_only_role_can_view_form_but_cannot_create_or_submit(self):
        self.meta[TARGET].permissions[0].update(create=0,write=0,submit=0)
        actor,form=self.actions.form_context(self.run,self.source,self.profile,self.session)
        self.assertEqual(form['roles'],['Inspection Role']);self.assertNotIn('secret_cost',json.dumps(form))
        with self.assertRaises(PermissionError):self.enqueue()
        self.assertFalse(self.queued)

    def test_mapped_field_level_changes_are_evaluated_from_current_metadata(self):
        field=self.meta[TARGET].get_field('summary');field.permlevel=1
        with self.assertRaises(PermissionError):self.enqueue()
        self.meta[TARGET].permissions.append(Row(role='Inspection Role',permlevel=1,read=1,write=1))
        self.assertTrue(self.enqueue()['queued'])

    def test_child_field_permissions_come_from_parent_permission_levels(self):
        table=Row(fieldname='readings',fieldtype='Table',options=CHILD,permlevel=0)
        self.meta[TARGET].fields.append(table)
        childfield=Row(fieldname='measurement',fieldtype='Data',label='Measurement',permlevel=1)
        self.metadata(CHILD,[childfield],[])
        self.config['tables']=[dict(table_fieldname='readings',max_rows=5,min_rows=0)]
        self.config['columns']=[dict(table_fieldname='readings',fieldname='measurement',source_type='Operator Input',show_to_operator=1)]
        self.run.mapping_snapshot=json.dumps(dict(configuration=self.config))
        self.run.mapping_hash=model.fingerprint(dict(configuration=self.config))
        with self.assertRaises(PermissionError):self.enqueue()
        self.meta[TARGET].permissions.append(Row(role='Inspection Role',permlevel=1,read=1,write=1))
        self.assertTrue(self.enqueue()['queued'])

    def test_selecting_a_native_role_does_not_change_the_user_or_expand_card_fields(self):
        actor=self.context();self.assertEqual(actor['roles'],['All','Desk User','Inspection Role'])
        self.assertEqual(self.roles['terminal@example.com'],['Kanban Terminal','All','Desk User'])
        with self.assertRaises(PermissionError):self.enqueue(summary='Check',secret_cost='1')
        self.assertFalse(self.writes)

    def test_executor_cannot_be_the_terminal_or_administrator(self):
        for user in ('terminal@example.com','Administrator'):
            self.setup.execution_user=user
            if user not in self.data['User']:self.add('User',user,enabled=1,user_type='System User')
            with self.assertRaises(PermissionError):self.enqueue()

    def test_job_recovery_fences_unknown_target_instead_of_abandoning_it(self):
        self.enqueue();job=self.data[self.bridge.JOB][self.run.bridge_job];job.state='Needs Reconciliation';job.target_name='TARGET-MAY-EXIST'
        with self.assertRaisesRegex(PermissionError,'investigate'):
            self.actions.assert_recovery_access(self.run,self.profile,self.session,'Return to Form')
        self.assertFalse(self.data.get(TARGET))

    def test_supervisor_recovery_retires_only_the_bound_job_and_is_safe_to_repeat(self):
        self.enqueue();job=self.data[self.bridge.JOB][self.run.bridge_job];job.state='Needs Reconciliation'
        result=self.actions.recovered(self.run,self.profile,self.session,dict(ok=True),'Verified no target was written')
        self.assertEqual(job.state,'Failed');self.assertEqual(job.reconciled_by,'EMP')
        before=copy.deepcopy(dict(job));self.actions.recovered(self.run,self.profile,self.session,result,'Repeat')
        self.assertEqual(dict(job),before);self.assertIsNone(result['target_link'])

    def test_bridge_assignment_changes_require_actual_native_admin_authority(self):
        self.profile._before=Record(self,erp_bridge_roles=[])
        with self.assertRaises(PermissionError):self.bridge.validate_assignments(self.profile)
        self.profile._before=Record(self,employee='EMP',erp_bridge_roles=copy.deepcopy(self.profile.erp_bridge_roles))
        self.bridge.validate_assignments(self.profile)

    def test_link_checks_do_not_expose_foreign_company_or_security_doctypes(self):
        self.metadata('Warehouse',[Row(fieldname='company',permlevel=0)],[Row(role='Inspection Role',read=1)])
        self.add('Warehouse','A-WH',company='A');self.add('Warehouse','B-WH',company='B')
        actor=self.context()
        self.assertTrue(self.bridge.link_readable(actor,'Warehouse','A-WH'))
        self.assertFalse(self.bridge.link_readable(actor,'Warehouse','B-WH'))
        self.meta['User']=Row(module='Core');self.assertFalse(self.bridge.link_readable(actor,'User','private@example.com'))


class TestBridgeCompanyPayload(BridgeFixture):
    def test_fixed_company_mapping_cannot_cross_the_bound_source_company(self):
        self.metadata('Company',[],[Row(role='Inspection Role',read=1)])
        self.add('Company','B')
        self.config['parent'].append(dict(fieldname='company',source_type='Fixed Value',fixed_value='B',show_to_operator=0))
        self.run.mapping_snapshot=json.dumps(dict(configuration=self.config));self.run.mapping_hash=model.fingerprint(dict(configuration=self.config))
        with self.assertRaises(PermissionError):self.enqueue()
        self.assertFalse(self.queued);self.assertFalse(self.data.get(TARGET))

    def test_unmapped_company_uses_verified_source_instead_of_executor_default(self):
        self.enqueue();self.commit();self.execute()
        target=next(iter(self.data[TARGET].values()))
        self.assertEqual(target.company,'A')


class TestBridgeMutationAndSetup(BridgeFixture):
    def test_source_changes_after_enqueue_are_fenced(self):
        self.source.modified='before';self.enqueue();self.commit();self.source.modified='after'
        self.assertEqual(self.execute()['state'],'Denied');self.assertFalse(self.data.get(TARGET))

    def test_submit_callback_cannot_silently_change_company(self):
        self.enqueue();self.commit();self.submit_callback=lambda doc:doc.update(company='B')
        result=self.execute();self.assertEqual(result['state'],'Denied');self.assertFalse(self.data.get(TARGET))

    def test_company_link_is_exact_even_when_role_reads_both_companies(self):
        self.metadata('Company',[],[Row(role='Inspection Role',read=1)])
        self.add('Company','A');self.add('Company','B')
        actor=self.context();self.assertTrue(self.bridge.link_readable(actor,'Company','A'))
        self.assertFalse(self.bridge.link_readable(actor,'Company','B'))

    def test_profile_employee_cannot_be_replaced_to_inherit_protected_roles(self):
        self.profile._before=Record(self,employee='OTHER',erp_bridge_roles=copy.deepcopy(self.profile.erp_bridge_roles))
        with self.assertRaises(PermissionError):self.bridge.validate_assignments(self.profile)

    def test_http_guard_still_blocks_a_disabled_bridge_execution_account(self):
        self.setup.enabled=0;self.set_user('private@example.com')
        with self.assertRaises(PermissionError):self.bridge.deny_execution_user_http()
        with self.assertRaises(PermissionError):self.bridge.deny_execution_user_login(Row(user=self.user))

    def test_native_manager_cannot_change_the_bridge_configuration(self):
        with self.assertRaises(PermissionError):self.bridge.validate_setup(self.setup)


class TestBridgeLinkPicker(BridgeFixture):
    def setUp(self):
        super().setUp()
        self.metadata('Warehouse',[Row(fieldname='company',permlevel=0)],[Row(role='Inspection Role',read=1)])
        self.add('Warehouse','A-WH',company='A');self.add('Warehouse','B-WH',company='B')
        self.meta[TARGET].fields.append(Row(fieldname='warehouse',fieldtype='Link',options='Warehouse',permlevel=0))
        self.config['parent'].append(dict(fieldname='warehouse',source_type='Operator Input',show_to_operator=1))
        self.run.mapping_snapshot=json.dumps(dict(configuration=self.config));self.run.mapping_hash=model.fingerprint(dict(configuration=self.config))
        reader=types.ModuleType('cfg_kanban.services.display_read_access')
        self.reads=[]
        def rows(doctype,**kw):
            self.reads.append((doctype,kw));return [Row(name='A-WH'),Row(name='B-WH')]
        reader.readable_rows=rows
        patcher=patch.dict(sys.modules,{'cfg_kanban.services.display_read_access':reader});patcher.start();self.addCleanup(patcher.stop)
    def options(self,field='warehouse'):
        return self.actions.link_options(self.run,self.source,self.profile,self.session,field)
    def test_picker_returns_only_names_in_approved_company_under_explicit_executor(self):
        self.assertEqual(self.options(),[['A-WH']]);name,kw=self.reads[0]
        self.assertEqual(kw['fields'],['name']);self.assertEqual(kw['user'],'private@example.com')
        self.assertEqual(kw['filters']['company'],'A');self.assertEqual(self.user,'terminal@example.com')
    def test_unknown_or_fixed_or_readonly_field_cannot_be_browsed(self):
        with self.assertRaises(PermissionError):self.options('unmapped')
        self.config['parent'][-1]['read_only']=1;self.run.mapping_snapshot=json.dumps(dict(configuration=self.config))
        with self.assertRaises(PermissionError):self.options()
        self.assertFalse(self.reads)
    def test_picker_company_mismatch_and_role_revocation_deny_all_reads(self):
        self.source.company='B'
        with self.assertRaises(PermissionError):self.options()
        self.source.company='A';self.profile.erp_bridge_roles=[]
        with self.assertRaises(PermissionError):self.options()
        self.assertFalse(self.reads)


class TestBridgeSchemaContract(unittest.TestCase):
    def schema(self,folder):
        return json.loads((ROOT/'cfg_kanban/doctype'/folder/(folder+'.json')).read_text())
    def test_configuration_defaults_off_and_is_admin_only(self):
        doc=self.schema('cfg_kanban_permission_bridge');fields={r['fieldname']:r for r in doc['fields']}
        self.assertEqual(fields['enabled']['default'],'0');self.assertEqual(fields['allow_doctype_actions']['default'],'0')
        self.assertEqual({r['role'] for r in doc['permissions']},{'System Manager'})
    def test_operator_assignments_use_existing_native_roles_at_protected_level(self):
        doc=self.schema('cfg_kanban_operator_profile');fields={r['fieldname']:r for r in doc['fields']}
        self.assertEqual(fields['erp_bridge_roles']['permlevel'],1)
        rights=[r for r in doc['permissions'] if r.get('permlevel')==1 and r.get('write')]
        self.assertEqual([r['role'] for r in rights],['System Manager'])
        child=self.schema('cfg_kanban_operator_erp_role');fields={r['fieldname']:r for r in child['fields']}
        self.assertEqual(fields['erp_role']['options'],'Role');self.assertEqual(fields['company']['reqd'],1)
    def test_jobs_cannot_be_created_written_or_deleted_through_native_roles(self):
        doc=self.schema('cfg_kanban_bridge_job')
        for row in doc['permissions']:
            for action in ('create','write','delete','submit'):self.assertFalse(row.get(action))
        fields={r['fieldname']:r for r in doc['fields']}
        self.assertTrue(fields['request_key']['unique'])
        self.assertTrue(all(r.get('read_only') for r in doc['fields']))
    def test_http_hooks_only_deny_private_identity_and_never_grant_native_roles(self):
        hooks=(ROOT/'hooks.py').read_text()
        self.assertIn('auth_hooks = ["cfg_kanban.services.permission_bridge.deny_execution_user_http"]',hooks)
        self.assertIn('on_login = "cfg_kanban.services.permission_bridge.deny_execution_user_login"',hooks)
        bridge=(ROOT/'services/permission_bridge.py').read_text()
        self.assertNotIn('frappe.set_user',bridge)
        for mutation in ('add_roles(', 'add_user_permission(', 'user.add_roles(', 'frappe.set_roles('):self.assertNotIn(mutation,bridge)
    def test_native_profile_configuration_signature_keeps_legacy_keys(self):
        ns=load_functions('services/doctype_actions.py',dict(json=json,hashlib=hashlib,cint=lambda v:int(v or 0)))
        profile=Row(parent_field_mappings=[],child_table_configs=[],child_column_mappings=[])
        payload=ns['profile_configuration_payload'](profile)
        expected={'company','target_doctype','action_mode','posting_policy','verification_policy','failure_policy','form_title','form_instructions','trigger_condition','max_child_rows','parent','tables','columns'}
        self.assertEqual(set(payload),expected)
        profile.permission_mode='Native ERP User';profile.permission_bridge='Ignored'
        self.assertEqual(ns['profile_configuration_payload'](profile),payload)
        profile.permission_mode='Mirrored ERP Roles'
        self.assertEqual(set(ns['profile_configuration_payload'](profile)),expected|{'permission_mode','permission_bridge'})
    def test_private_worker_is_not_whitelisted_and_target_posting_uses_native_rules(self):
        worker=(ROOT/'services/permission_bridge_actions.py').read_text()
        self.assertNotIn('@frappe.whitelist',worker)
        for expected in ('target.insert()', 'target.submit()', "frappe.set_user(original_user)", 'enqueue_after_commit=True'):self.assertIn(expected,worker)
        self.assertNotIn('target.insert(ignore_permissions',worker)


if __name__=='__main__':unittest.main()
