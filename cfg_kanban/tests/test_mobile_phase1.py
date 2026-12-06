"""Isolated mobile authorization/controller contracts. No native ERP or S3 writes."""
import base64
import contextlib
import contextvars
import copy
import datetime as dt
import hashlib
import hmac
import json
import pickle
import secrets
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from cfg_kanban.tests.test_network_display import Row,load

ROOT=Path(__file__).resolve().parents[1]


class Doc(Row):
    def is_new(self):return self.get('_new',False)
    def insert(self,**kw):
        if not self.name:self.name='M'+secrets.token_hex(8)
        self['_new']=False;self._env.rows.setdefault(self.doctype,{})[self.name]=self
        return self
    def save(self,**kw):return self.insert(**kw)
    def check_permission(self,*a,**kw):
        if self.get('denied'):raise PermissionError('Denied')
    def update(self,*a,**kw):
        super().update(*a,**kw)
        for key in ('companies','responsibilities','allowed_operations','allowed_workstations','erp_bridge_roles','mobile_access'):
            if key in self:self[key]=[Row(x)for x in self[key]]
        return self


class Env:
    def __init__(self):
        self.tick=dt.datetime(2026,12,6,12)
        self.rows={};self.cookies={};self.cache_rows={};self.locks=[];self.allowed_companies=['A'];self.queue=[]
        self.settings=Row(enabled=1,terminal_user='mobile-worker',allow_tasks=1,allow_logistics=1,allow_driver=1,session_minutes=30,absolute_session_hours=12,device_days=90,invitation_minutes=10,allow_pair_without_passkey=1)
        self.f=types.ModuleType('frappe');self.f._dict=Row;self.f.PermissionError=PermissionError;self.f.ValidationError=ValueError;self.f.RateLimitExceededError=ValueError
        self.f.local=Row(request=Row(method='POST',headers={'Origin':'https://test.invalid','X-CFG-Mobile':'1'},remote_addr='127.0.0.1',cookies=self.cookies),cookie_manager=Row(set_cookie=self.cookie))
        self.f.conf=Row();self.f.session=Row(user='Administrator');self.f.whitelist=lambda *a,**kw:lambda fn:fn
        self.f.get_doc=self.doc;self.f.get_single=lambda *a:self.settings;self.f.throw=self.throw;self.f.only_for=self.only_for
        self.f.utils=Row(get_url=lambda:'https://test.invalid');self.f.get_roles=lambda user:['System Manager']if user=='Administrator'else['Kanban Terminal']
        self.f.has_permission=lambda *a,**kw:True
        self.f.get_all=self.get_all;self.f.get_list=self.get_all;self.f.as_json=lambda x:json.dumps(x,default=str);self.f.parse_json=lambda x:json.loads(x)if isinstance(x,str)else x
        self.f.cache=Row(set_value=lambda k,v,**kw:self.cache_rows.__setitem__(k,copy.deepcopy(v)),get_value=lambda k,**kw:self.cache_rows.get(k),make_key=lambda k:k,eval=self.eval)
        self.f.permissions=Row(get_user_permissions=lambda u:{},get_allowed_docs_for_doctype=lambda *a:[])
        self.f.db=Row(get_value=self.value,exists=self.exists,set_value=self.set_value,sql=lambda *a,**kw:[],commit=lambda:None,rollback=lambda:None)
        self.f.enqueue=lambda *a,**kw:self.queue.append((a,kw))
        self.f.set_user=lambda u:setattr(self.f.session,'user',u);self.f.get_traceback=lambda:'PRIVATE_TRACE'
        self.util=types.ModuleType('frappe.utils');self.util.cint=lambda x:int(x or 0);self.util.get_datetime=lambda x:dt.datetime.fromisoformat(str(x))if not isinstance(x,dt.datetime)else x;self.util.now_datetime=lambda:self.tick;self.util.getdate=lambda:self.tick.date()
        self.fake_adhoc=types.ModuleType('cfg_kanban.services.adhoc_tasks');self.fake_adhoc.company_allowed=lambda p,c,*scope:c in self.allowed_companies
        self.fake_display=types.ModuleType('cfg_kanban.services.network_display');self.fake_display._rate=lambda *a:None
        self.fake_print=types.ModuleType('cfg_kanban.services.printing');self.fake_print.get_qr_svg=lambda v,w:'<svg>'+v+'</svg>'
        self.fake_pass=types.ModuleType('cfg_kanban.integrations.mobile_passkeys');self.fake_pass.verify=lambda *a:dict(credential_id='PUBLIC',public_key='KEY',sign_count=1)
        modules={'frappe':self.f,'frappe.utils':self.util,'cfg_kanban.services.adhoc_tasks':self.fake_adhoc,'cfg_kanban.services.network_display':self.fake_display,'cfg_kanban.services.printing':self.fake_print,'cfg_kanban.integrations.mobile_passkeys':self.fake_pass}
        self.patch=patch.dict(sys.modules,modules);self.patch.start()
        scope=dict(frappe=self.f,contextlib=contextlib,contextvars=contextvars,dt=dt,hashlib=hashlib,hmac=hmac,json=json,secrets=secrets,urlsplit=urlsplit,
            cint=self.util.cint,get_datetime=self.util.get_datetime,now_datetime=lambda:self.tick)
        ns=load('services/mobile_identity.py',scope);self.identity=types.ModuleType('cfg_kanban.services.mobile_identity');self.identity.__dict__.update(ns)
        self.identity_patch=patch.dict(sys.modules,{self.identity.__name__:self.identity});self.identity_patch.start()
        self.identity.mobile_scope=lambda *args:None
        self.op=load('services/mobile_operations.py',dict(frappe=self.f,identity=self.identity,contextlib=contextlib,inspect=__import__('inspect'),json=json,secrets=secrets,cint=self.util.cint,get_datetime=self.util.get_datetime,getdate=self.util.getdate,now_datetime=lambda:self.tick))
        for c in ('A','B'):self.add('Company',c)
        self.add('Employee','AHMAD',status='Active',employee_name='Ahmad',company='A')
        self.add('CFG Kanban Operator Profile','PROFILE',employee='AHMAD',active=1,kanban_role='Operator',responsibilities=[dict(responsibility='Customer Delivery'),dict(responsibility='Dispatch')],allowed_operations=[],allowed_workstations=[],erp_bridge_roles=[],can_start=1,can_complete=1,mobile_enabled=1,mobile_default_panel='My Tasks',mobile_access=[dict(company='A',panel=p,view_enabled=1,operate_enabled=1,post_dispatch=int(p=='Logistics'))for p in ('My Tasks','Logistics','Driver Route')])
        self.add('User','mobile-worker',enabled=1,user_type='System User')
    def close(self):self.identity_patch.stop();self.patch.stop()
    def add(self,doctype,name,**kw):
        d=Doc();object.__setattr__(d,'_env',self);d.update(doctype=doctype,name=name,**kw);self.rows.setdefault(doctype,{})[name]=d;return d
    def doc(self,doctype,name=None,**kw):
        if isinstance(doctype,dict):
            d=Doc();object.__setattr__(d,'_env',self);d.update(doctype);d['_new']=True;return d
        if kw.get('for_update'):self.locks.append((doctype,name))
        return self.rows[doctype][name]
    @staticmethod
    def throw(message,error=ValueError):raise error(message)
    def only_for(self,*args):
        if self.f.session.user!='Administrator':raise PermissionError('Office auth required')
    def cookie(self,name,value,**kw):
        assert kw['secure']and kw['httponly']and kw['samesite']=='Strict'
        self.cookies[name]=value
    @staticmethod
    def fits(row,filters):
        if isinstance(filters,str):return row.name==filters
        for key,value in (filters or {}).items():
            actual=row.get(key)
            if isinstance(value,list):
                op,expected=value
                if op=='in'and actual not in expected:return False
                if op=='not in'and actual in expected:return False
            elif actual!=value:return False
        return True
    def get_all(self,doctype,filters=None,fields=None,**kw):return [r for r in self.rows.get(doctype,{}).values()if self.fits(r,filters)]
    def value(self,doctype,filters,field,**kw):
        rows=self.get_all(doctype,filters)
        if not rows:return None
        return Row({k:rows[0].get(k)for k in field})if isinstance(field,list)else rows[0].get(field)
    def exists(self,doctype,filters):return self.value(doctype,filters,'name')
    def set_value(self,doctype,name,values,*a,**kw):self.rows[doctype][name].update(values if isinstance(values,dict)else{values:a[0]})
    def eval(self,script,n,key):
        value=self.cache_rows.pop(key,None);return pickle.dumps(value)if value is not None else None
    def invitation(self):return self.identity.issue_invitation('PROFILE',['A'],'Ahmad phone')
    def pair(self,credential=True):
        inv=self.invitation();self.identity.pairing_preview(inv['code']);self.identity.finish_pairing({'id':'test'}if credential else None,True)
        return next(r for r in self.rows[self.identity.DEVICE].values()if r.credential_hash==self.identity.digest(self.cookies[self.identity.DEVICE_COOKIE]))


class MobileIdentityTests(unittest.TestCase):
    def setUp(self):self.e=Env();self.addCleanup(self.e.close)
    def test_invitation_identity_preview_and_cookie_only_session(self):
        d=self.e.pair();actor=self.e.identity.authenticate()
        self.assertEqual(actor['profile'].employee,'AHMAD');self.assertEqual(actor['session'].employee,'AHMAD')
        self.assertNotIn('session_token',d);self.assertNotIn(self.e.cookies[self.e.identity.SESSION_COOKIE],json.dumps(d,default=str))
        self.assertIn((self.e.identity.INVITE,next(iter(self.e.rows[self.e.identity.INVITE]))),self.e.locks)
    def test_expired_reused_badge_and_wrong_scope_invites_are_rejected(self):
        inv=self.e.invitation();self.e.tick+=dt.timedelta(minutes=11)
        with self.assertRaises(PermissionError):self.e.identity.pairing_preview(inv['code'])
        with self.assertRaises(PermissionError):self.e.identity.pairing_preview('normal-employee-badge')
        self.e.tick-=dt.timedelta(minutes=11);self.e.identity.pairing_preview(inv['code']);self.e.identity.finish_pairing(None,True)
        with self.assertRaises(PermissionError):self.e.identity.pairing_preview(inv['code'])
        with self.assertRaises(PermissionError):self.e.identity.issue_invitation('PROFILE',['B'],'Wrong Company')
    def test_challenge_is_bound_single_use_and_not_a_url_credential(self):
        inv=self.e.invitation();self.assertNotIn(inv['code'],inv['url'])
        self.e.identity.pairing_preview(inv['code']);data=self.e.identity._take('pair');self.assertIn('invitation',data)
        with self.assertRaises(PermissionError):self.e.identity._take('pair')
    def test_passkey_required_unless_authorised_temporary_fallback(self):
        self.e.settings.allow_pair_without_passkey=0;inv=self.e.invitation();self.e.identity.pairing_preview(inv['code'])
        with self.assertRaises(PermissionError):self.e.identity.finish_pairing(None,True)
        self.assertFalse(next(iter(self.e.rows[self.e.identity.INVITE].values())).redeemed_on)
    def test_revoking_one_phone_does_not_close_the_other_or_shared_terminal(self):
        first=self.e.pair();first_session=first.operator_session;other=self.e.pair();other_session=other.operator_session
        shared=self.e.add('CFG Kanban Operator Session','SHARED',active=1,employee='AHMAD')
        self.e.identity.revoke_device(first.name,'Lost phone')
        self.assertFalse(self.e.rows['CFG Kanban Operator Session'][first_session].active)
        self.assertTrue(self.e.rows['CFG Kanban Operator Session'][other_session].active);self.assertTrue(shared.active)
        self.assertEqual(self.e.identity.authenticate()['device'].name,other.name)
        old_hash=first.credential_hash;self.e.cookies[self.e.identity.DEVICE_COOKIE]='not-the-current-cookie-but-long-enough-to-pass-secret-check-1234'
        with self.assertRaises(PermissionError):self.e.identity.authenticate()
    def test_inactive_profile_expiry_and_company_revocation_block_every_request(self):
        d=self.e.pair();p=self.e.rows['CFG Kanban Operator Profile']['PROFILE'];p.active=0
        with self.assertRaises(PermissionError):self.e.identity.authenticate()
        p.active=1;self.e.allowed_companies=[]
        with self.assertRaises(PermissionError):self.e.identity.authenticate()
        self.e.allowed_companies=['A'];self.e.tick+=dt.timedelta(minutes=31)
        with self.assertRaises(PermissionError):self.e.identity.authenticate()
    def test_cross_origin_and_get_requests_are_denied(self):
        self.e.f.local.request.headers['Origin']='https://other.invalid'
        with self.assertRaises(PermissionError):self.e.identity.request()
        self.e.f.local.request.headers['Origin']='https://test.invalid';self.e.f.local.request.method='GET'
        with self.assertRaises(PermissionError):self.e.identity.request()
    def test_signout_and_replacement_affect_only_the_original_phone(self):
        d=self.e.pair();session=d.operator_session;self.e.identity.sign_out();self.assertEqual(d.state,'Signed Out');self.assertFalse(self.e.rows['CFG Kanban Operator Session'][session].active)
        with self.assertRaises(PermissionError):self.e.identity.authenticate()
        inv=self.e.identity.issue_invitation('PROFILE',['A'],'Replacement',replace_device=d.name)
        self.e.identity.pairing_preview(inv['code']);self.e.identity.finish_pairing(None,True)
        self.assertEqual(d.state,'Revoked')
    def test_no_generic_rpc_or_receiving_operation_and_linked_receipt_fence(self):
        actor=Row(settings=self.e.settings,profile=self.e.rows['CFG Kanban Operator Profile']['PROFILE'])
        for op in ('confirm_receipt','receive_supplier_purchase','frappe.client.get','method'):
            with self.assertRaises(PermissionError):self.e.op['authorize'](actor,op,{})
        token=self.e.identity.ACTOR.set(actor)
        try:
            for doctype,purpose in [('Purchase Receipt',None),('Stock Entry','Material Receipt'),('Stock Entry','Manufacture')]:
                with self.assertRaises(PermissionError):self.e.op['protect_receiving'](Row(doctype=doctype,purpose=purpose))
        finally:self.e.identity.ACTOR.reset(token)
        self.e.op['protect_receiving'](Row(doctype='Purchase Receipt'))
    def test_document_metadata_has_no_guest_native_permissions(self):
        for file in (ROOT/'cfg_kanban/doctype').glob('cfg_kanban_mobile_*/cfg_kanban_mobile_*.json'):
            data=json.loads(file.read_text());self.assertFalse(any(r['role']in('Guest','All','Kanban Terminal')for r in data.get('permissions',[])),file)
    def test_binding_uses_actual_schema_and_never_invents_an_employee_user(self):
        meta=json.loads((ROOT/'cfg_kanban/doctype/cfg_kanban_route_stop/cfg_kanban_route_stop.json').read_text());self.assertIn('office_stop_key',[f['fieldname']for f in meta['fields']])
        source=(ROOT/'services/mobile_identity.py').read_text();self.assertNotIn('new_password',source);self.assertNotIn('login_as',source)
    def test_native_desk_session_is_not_replaced_by_pairing(self):
        self.e.pair();self.assertEqual(self.e.f.session.user,'Administrator');self.assertNotIn('sid',self.e.cookies)


class MobileScopeTests(unittest.TestCase):
    def setUp(self):
        self.e=Env();self.addCleanup(self.e.close);d=self.e.pair();self.actor=self.e.identity.authenticate()
        view=types.ModuleType('cfg_kanban.services.driver_routes');view.assigned=lambda t,p:t.driver==p.employee or any(r.employee==p.employee for r in t.assistant_drivers)
        access=types.ModuleType('cfg_kanban.services.task_access');access.can_view_service_task=lambda t,p:t.get('can_view',False);access.can_access_service_task=lambda t,p:t.get('detail',False);access.can_view_all_service_tasks=lambda p:False;access.can_assist_service_task=lambda t,p:False
        bridge=types.ModuleType('cfg_kanban.services.driver_bridge');bridge.policy=Row(TRIP='CFG Kanban Delivery Trip');bridge._actor=lambda *a:dict(setup=Row(execution_user='executor'));bridge._fingerprint=lambda actor:'current-role-hash'
        logs=types.ModuleType('cfg_kanban.api.logistics');logs._require_route_responsibility=lambda p,r,a:None
        self.extra=patch.dict(sys.modules,{view.__name__:view,access.__name__:access,logs.__name__:logs,bridge.__name__:bridge});self.extra.start();self.addCleanup(self.extra.stop)
        self.trip=self.e.add('CFG Kanban Delivery Trip','TRIP',company='A',driver='OTHER',assistant_drivers=[Row(employee='AHMAD')],stops=[Row(stop_key='STOP-1',customer='CUST'),Row(stop_key='STOP-2',customer='CUST')],dispatch_plans=[Row(stop_key='STOP-1',dispatch_plan='PLAN-1'),Row(stop_key='STOP-2',dispatch_plan='PLAN-2')],open_route_plan='OPEN')
    def test_assistant_access_and_reassignment_revoke_on_next_request(self):
        self.assertEqual(self.e.op['_driver'](self.actor,{'trip_name':'TRIP'}).name,'TRIP')
        self.trip.assistant_drivers=[]
        with self.assertRaises(PermissionError):self.e.op['_driver'](self.actor,{'trip_name':'TRIP'})
        self.trip.driver='AHMAD';self.assertEqual(self.e.op['_driver'](self.actor,{'trip_name':'TRIP'}).name,'TRIP')
        self.trip.company='B'
        with self.assertRaises(PermissionError):self.e.op['_driver'](self.actor,{'trip_name':'TRIP'})
    def test_exact_stop_session_and_customer_are_bound_even_for_repeat_customer(self):
        self.e.add('CFG Kanban Delivery Session','SESSION',selling_company='A',customer='CUST',dispatch_plan='PLAN-1',route_stop=None)
        args=dict(trip_name='TRIP',stop_key='STOP-1',delivery_session='SESSION')
        self.e.op['_driver'](self.actor,args)
        with self.assertRaises(PermissionError):self.e.op['_driver'](self.actor,dict(args,stop_key='STOP-2'))
        with self.assertRaises(PermissionError):self.e.op['_driver'](self.actor,dict(args,stop_key='WRONG'))
        self.e.rows['CFG Kanban Delivery Session']['SESSION'].dispatch_plan='OPEN';self.e.rows['CFG Kanban Delivery Session']['SESSION'].route_stop='RS'
        self.e.add('CFG Kanban Route Stop','RS',office_stop_key='STOP-2')
        with self.assertRaises(PermissionError):self.e.op['_driver'](self.actor,args)
    def test_owning_task_detail_and_company_checks_precede_media_dispatch(self):
        t=self.e.add('CFG Kanban Task','TASK',company='A',can_view=True,detail=False)
        self.e.op['_task'](self.actor,'TASK')
        with self.assertRaises(PermissionError):self.e.op['_task'](self.actor,'TASK',True)
        t.detail=True;t.company='B'
        with self.assertRaises(PermissionError):self.e.op['_task'](self.actor,'TASK',True)
    def test_receiving_recovery_and_changed_route_are_not_exposed(self):
        route=self.e.add('CFG Kanban Logistics Route','ROUTE',source_company='A',source_warehouse='MAIN',active=1,dispatch_responsibility='Dispatch')
        m=self.e.add('CFG Kanban Movement Manifest','M',source_company='A',source_warehouse='MAIN',logistics_route='ROUTE',manifest_type='Internal Warehouse Transfer',internal_transfer_mode='Goods in Transit',dispatch_recovery_review=None)
        self.e.op['_manifest'](self.actor,'M');m.dispatch_recovery_review='REVIEW'
        with self.assertRaises(PermissionError):self.e.op['_manifest'](self.actor,'M')
        m.dispatch_recovery_review=None;route.source_warehouse='OTHER'
        with self.assertRaises(PermissionError):self.e.op['_manifest'](self.actor,'M')
    def test_pending_result_remains_bound_to_its_original_device(self):
        row=self.e.add(self.e.identity.JOB,'JOB',device='ANOTHER-PHONE',employee='AHMAD',state='Completed')
        with self.assertRaises(PermissionError):self.e.op['receipt'](row.name)
    def test_short_session_never_outlives_absolute_limit(self):
        d=self.actor['device'];self.e.tick=get_datetime=self.e.util.get_datetime(d.session_absolute_on)-dt.timedelta(minutes=1)
        d.session_expires_on=self.e.tick+dt.timedelta(seconds=10)
        # Advance only this device; do not renew or close any shared terminal.
        self.e.f.db.set_value=lambda dt,name,values,*a,**kw:self.e.rows[dt][name].update(values if isinstance(values,dict)else{values:a[0]})
        self.e.identity.authenticate(touch=True)
        self.assertEqual(d.session_expires_on,d.session_absolute_on)


class MobileReviewTests(unittest.TestCase):
    def setUp(self):
        self.e=Env();self.addCleanup(self.e.close);d=self.e.pair()
        from cfg_kanban.services.permission_bridge_model import fingerprint
        self.mod=load('services/mobile_review.py',dict(frappe=self.e.f,identity=self.e.identity,json=json,cint=self.e.util.cint,now_datetime=lambda:self.e.tick,fingerprint=fingerprint))
        self.job=self.e.add(self.e.identity.JOB,'UNCERTAIN',device=d.name,employee='AHMAD',company='A',operation='task_progress',requested_on=self.e.tick,state='Needs Review')
        self.source=dict(operation='task_progress',employee='AHMAD',company='A',pending_posting=False,sources=[dict(doctype='CFG Kanban Task',name='TASK',status='In Progress',progress_count='2')])
        self.mod['facts']=lambda row:copy.deepcopy(self.source)
    def test_office_inspection_is_scoped_and_rechecks_changed_sources(self):
        inspected=self.mod['inspect_operation'](self.job.name)
        self.source['sources'][0]['progress_count']='3'
        with self.assertRaisesRegex(ValueError,'changed'):self.mod['resolve'](self.job.name,inspected['inspection'],'Recorded','Checked',True)
        self.assertEqual(self.job.state,'Needs Review')
        self.e.f.session.user='ordinary-user'
        with self.assertRaises(PermissionError):self.mod['inspect_operation'](self.job.name)
    def test_pending_posting_and_existing_native_receipts_cannot_be_discarded(self):
        self.source['pending_posting']=True;r=self.mod['inspect_operation'](self.job.name)
        with self.assertRaisesRegex(ValueError,'pending ERP'):self.mod['resolve'](self.job.name,r['inspection'],'Not Recorded','Checked',True)
        self.source['pending_posting']=False;self.source['matching_progress_update']=True;r=self.mod['inspect_operation'](self.job.name)
        with self.assertRaisesRegex(ValueError,'immutable native'):self.mod['resolve'](self.job.name,r['inspection'],'Not Recorded','Checked',True)
    def test_review_changes_only_the_mobile_receipt_and_is_safe_to_repeat(self):
        before=set(self.e.rows);r=self.mod['inspect_operation'](self.job.name)
        self.mod['resolve'](self.job.name,r['inspection'],'Recorded','Verified task history with the operator',True)
        self.assertEqual(self.job.state,'Completed');self.assertEqual(self.job.reviewed_by,'Administrator')
        self.assertEqual(set(self.e.rows),before);self.assertEqual(self.mod['resolve'](self.job.name,r['inspection'],'Recorded','Repeat',True)['state'],'Completed')
        self.assertEqual(self.job.review_reason,'Verified task history with the operator')
    def test_reason_confirmation_and_expired_inspection_are_required(self):
        r=self.mod['inspect_operation'](self.job.name)
        for reason,reviewed in [('',True),('Checked',False),('Checked','0')]:
            with self.assertRaises(ValueError):self.mod['resolve'](self.job.name,r['inspection'],'Recorded',reason,reviewed)
        self.e.cache_rows.clear()
        with self.assertRaises(ValueError):self.mod['resolve'](self.job.name,r['inspection'],'Recorded','Checked',True)


class MobileMatrixTests(unittest.TestCase):
    setUp=MobileScopeTests.setUp
    def test_mobile_master_switch_does_not_close_shared_terminal_sessions(self):
        shared=self.e.add('CFG Kanban Operator Session','SHARED',active=1,employee='AHMAD')
        self.actor['profile'].mobile_enabled=0
        with self.assertRaises(PermissionError):self.e.identity.authenticate()
        self.assertTrue(shared.active)
        self.assertNotIn('production_start',self.e.op['OPERATIONS'])
    def test_panel_visibility_and_operate_are_distinct_and_rechecked(self):
        row=next(r for r in self.actor['profile'].mobile_access if r.panel=='Driver Route')
        row.operate_enabled=0
        self.e.op['_driver'](self.actor,dict(trip_name='TRIP'))
        with self.assertRaisesRegex(PermissionError,'viewing only'):self.e.op['authorize'](self.actor,'driver_action',dict(trip_name='TRIP',action='Start Route'))
        row.view_enabled=0
        with self.assertRaisesRegex(PermissionError,'disabled'):self.e.op['_driver'](self.actor,dict(trip_name='TRIP'))
    def test_company_matrix_is_an_intersection_not_an_extra_company_grant(self):
        self.actor['device'].companies.append(Row(company='B'));self.e.allowed_companies=['A','B'];self.trip.company='B'
        with self.assertRaisesRegex(PermissionError,'disabled'):self.e.op['_driver'](self.actor,dict(trip_name='TRIP'))
        self.actor['profile'].mobile_access.append(Row(company='B',panel='Driver Route',view_enabled=1,operate_enabled=1))
        self.e.op['_driver'](self.actor,dict(trip_name='TRIP'))
        self.e.allowed_companies=['A']
        with self.assertRaisesRegex(PermissionError,'Company'):self.e.op['_driver'](self.actor,dict(trip_name='TRIP'))
    def test_dispatch_posting_needs_its_separate_matrix_flag(self):
        route=self.e.add('CFG Kanban Logistics Route','ROUTE',source_company='A',source_warehouse='MAIN',active=1,dispatch_responsibility='Dispatch')
        self.e.add('CFG Kanban Movement Manifest','M',source_company='A',source_warehouse='MAIN',logistics_route='ROUTE',manifest_type='Internal Warehouse Transfer',internal_transfer_mode='Goods in Transit',dispatch_recovery_review=None)
        self.e.op['_logistics_setup']=lambda *a:None
        row=next(r for r in self.actor['profile'].mobile_access if r.panel=='Logistics');row.post_dispatch=0
        with self.assertRaisesRegex(PermissionError,'Post Outbound Dispatch'):self.e.op['authorize'](self.actor,'manifest_dispatch',dict(manifest_name='M'))
        row.post_dispatch=1;self.e.op['authorize'](self.actor,'manifest_dispatch',dict(manifest_name='M'))
    def test_matrix_edit_requires_admin_and_cannot_enable_production_or_receiving(self):
        p=self.actor['profile'];p.get_doc_before_save=lambda:Row(mobile_enabled=0,mobile_access=[],mobile_default_panel='My Tasks')
        model=load('services/mobile_access.py',dict(frappe=self.e.f,cint=self.e.util.cint))
        self.e.f.session.user='ordinary-user'
        with self.assertRaises(PermissionError):model['validate_profile'](p)
        self.e.f.session.user='Administrator';p.mobile_access.append(Row(company='A',panel='Production',view_enabled=1))
        with self.assertRaisesRegex(ValueError,'supported panel'):model['validate_profile'](p)


class MobileBoundaryTests(unittest.TestCase):
    setUp=MobileScopeTests.setUp

    def test_completed_list_receipt_drops_a_reassigned_trip(self):
        self.e.f.DoesNotExistError=KeyError
        value={'trips':[{'name':'TRIP','company':'A'}],'page':1}
        self.assertEqual(len(self.e.op['_current_result'](self.actor,'driver_list',value)['trips']),1)
        self.trip.assistant_drivers=[]
        self.assertEqual(self.e.op['_current_result'](self.actor,'driver_list',value)['trips'],[])
        self.assertEqual(value['trips'],[{'name':'TRIP','company':'A'}])

    def test_driver_adapter_checks_intent_and_lead_only_rules_before_execution(self):
        calls=[]
        driver=types.ModuleType('cfg_kanban.services.driver_bridge')
        driver.policy=Row(TRIP='CFG Kanban Delivery Trip',OPERATIONS={'cfg_kanban.services.driver_route_actions.perform_driver_action':'action'})
        driver._actor=lambda trip,p,s:dict(trip=trip,profile=p,session=s,token='server-only',setup=Row(execution_user='executor'))
        def required(actor,method,args):
            calls.append('requirements')
            if args['action']=='Add Assistant' and actor['trip'].driver!=actor['profile'].employee:raise PermissionError('Lead only')
        driver._requirements=required
        driver._private=lambda actor:contextlib.nullcontext()
        driver._safe_result=lambda actor,value:value
        def action(trip_name,action,operator_session_token):
            calls.append('native');self.assertEqual(operator_session_token,'server-only');return {'recorded':True}
        self.e.f.get_attr=lambda path:action
        with patch.dict(sys.modules,{driver.__name__:driver}):
            result=self.e.op['_invoke'](self.actor,'driver_action',dict(trip_name='TRIP',action='Start Route'),'request')
            self.assertTrue(result['recorded']);self.assertEqual(calls,['requirements','native'])
            with self.assertRaisesRegex(PermissionError,'Lead only'):
                self.e.op['_invoke'](self.actor,'driver_action',dict(trip_name='TRIP',action='Add Assistant'),'request')
            self.assertEqual(calls,['requirements','native','requirements'])

    def test_logistics_erp_inputs_check_higher_parent_and_child_permission_levels(self):
        from cfg_kanban.services.permission_bridge_model import field_allowed
        permissions=[Row(role='Dispatch',permlevel=0,create=1,write=1)]
        parent=Row(permissions=permissions)
        parent_fields={'cost_center':Row(permlevel=0),'restricted':Row(permlevel=1),'items':Row(permlevel=0,fieldtype='Table',options='Stock Entry Detail')}
        child_fields={'project':Row(permlevel=0),'restricted_child':Row(permlevel=1)}
        parent.get_field=lambda key:parent_fields.get(key)
        child=Row(get_field=lambda key:child_fields.get(key))
        self.e.f.get_meta=lambda name:parent if name=='Stock Entry' else child
        bridge=types.ModuleType('cfg_kanban.services.permission_bridge')
        def check(actor,doctype,action,doc=None,fields=(),permission_meta=None):
            meta=permission_meta or self.e.f.get_meta(doctype)
            for name in fields:
                field=self.e.f.get_meta(doctype).get_field(name)
                if not field or not field_allowed(meta.permissions,['Dispatch'],field,action):raise PermissionError('Restricted input')
        bridge.check=check
        with patch.dict(sys.modules,{bridge.__name__:bridge}):
            self.e.op['_dispatch_inputs']({},'Stock Entry',{'parent':{'cost_center':'Allowed'},'tables':{'items':[{'project':'Allowed'}]}})
            for values in ({'parent':{'restricted':True}}, {'tables':{'items':[{'restricted_child':True}]}}):
                with self.assertRaisesRegex(PermissionError,'Restricted'):
                    self.e.op['_dispatch_inputs']({},'Stock Entry',values)

    def test_scheduled_mobile_action_locks_and_rechecks_current_task_assignment(self):
        task=self.e.add('CFG Kanban Task','TASK',company='A',can_view=True,detail=True)
        module=types.ModuleType('cfg_kanban.services.mobile_operations');module._task=self.e.op['_task']
        self.e.f.local.cfg_mobile_actor=self.actor
        token=self.e.identity.ACTOR.set(self.actor)
        try:
            namespace=load('services/standalone_tasks.py',dict(frappe=self.e.f))
            with patch.dict(sys.modules,{module.__name__:module}):
                self.assertIs(namespace['_locked_task']('TASK'),task)
                self.assertIn(('CFG Kanban Task','TASK'),self.e.locks)
                task.detail=False
                with self.assertRaises(PermissionError):namespace['_locked_task']('TASK')
        finally:self.e.identity.ACTOR.reset(token)


class MobileOperationReceiptTests(unittest.TestCase):
    setUp=MobileScopeTests.setUp
    def _password(self):
        module=types.ModuleType('frappe.utils.password');module.encrypt=lambda text:'test-encrypted:'+text;module.decrypt=lambda text:text.removeprefix('test-encrypted:')
        return patch.dict(sys.modules,{module.__name__:module})

    def test_responsibility_operations_require_supervisor_scope_company_and_mobile_operate(self):
        task=self.e.add('CFG Kanban Task','TEAM-TASK',company='A',status='Due')
        assignments=types.ModuleType('cfg_kanban.services.task_assignments')
        assignments.can_manage=lambda task,p:bool(p.kanban_role=='Supervisor'and p.get('can_verify_tasks'))
        with patch.dict(sys.modules,{assignments.__name__:assignments}):
            self.assertIn('task_reassign',self.e.op['WRITE'])
            for operation in ('task_team_context','task_reassign'):
                with self.assertRaises(PermissionError):self.e.op['authorize'](self.actor,operation,dict(task_name=task.name))
                self.actor['profile'].update(kanban_role='Supervisor',can_verify_tasks=1)
                self.e.op['authorize'](self.actor,operation,dict(task_name=task.name))
                row=next(r for r in self.actor['profile'].mobile_access if r.panel=='My Tasks');row.operate_enabled=0
                with self.assertRaisesRegex(PermissionError,'viewing only'):self.e.op['authorize'](self.actor,operation,dict(task_name=task.name))
                row.operate_enabled=1;task.company='B'
                with self.assertRaises(PermissionError):self.e.op['authorize'](self.actor,operation,dict(task_name=task.name))
                task.company='A';self.actor['profile'].kanban_role='Operator'

    def test_duplicate_submission_uses_one_device_receipt_and_one_queued_execution(self):
        self.e.add('CFG Kanban Task','TASK',company='A',can_view=True,detail=True)
        arguments={'task_name':'TASK','notes':'Progress','event_token':'native-progress-key'}
        locks=[];self.e.f.db.sql=lambda query,args:locks.append((query,args))
        with self._password():
            first=self.e.op['submit']('task_progress',arguments,'mobile-original-request-1234')
            retry=self.e.op['submit']('task_progress',arguments,'mobile-original-request-1234')
            self.assertEqual(first['job'],retry['job']);self.assertEqual(len(self.e.queue),1)
            self.assertTrue(any('FOR UPDATE'in query and 'Mobile Device'in query for query,args in locks))
            with self.assertRaisesRegex(PermissionError,'different details'):
                self.e.op['submit']('task_progress',dict(arguments,notes='Changed'),'mobile-original-request-1234')
            with self.assertRaisesRegex(PermissionError,'unfinished'):
                self.e.op['submit']('task_progress',arguments,'new-second-request-1234')

    def test_queued_work_rechecks_assignment_before_invoking_native_service(self):
        task=self.e.add('CFG Kanban Task','TASK',company='A',can_view=True,detail=True)
        with self._password():
            request=self.e.op['submit']('task_progress',{'task_name':'TASK','event_token':'report-key'},'mobile-request-revoked-123')
            task.detail=False;self.e.f.local.request=None
            self.e.op['_invoke']=lambda *a: self.fail('Revoked assignment invoked business work')
            result=self.e.op['execute'](request['job'])
            self.assertEqual(result['state'],'Denied')

    def test_interrupted_running_receipt_requires_review_and_never_replays(self):
        self.e.add('CFG Kanban Task','TASK',company='A',can_view=True,detail=True)
        with self._password():
            request=self.e.op['submit']('task_progress',{'task_name':'TASK','event_token':'report-key'},'mobile-request-running-123')
            row=self.e.rows[self.e.identity.JOB][request['job']];row.state='Running';self.e.f.local.request=None
            self.e.op['_invoke']=lambda *a: self.fail('Interrupted work was replayed')
            result=self.e.op['execute'](request['job'])
            self.assertEqual(result['state'],'Needs Review')

    def test_expired_success_reply_retains_record_without_queueing_another_write(self):
        self.e.add('CFG Kanban Task','TASK',company='A',can_view=True,detail=True)
        with self._password():
            request=self.e.op['submit']('task_progress',{'task_name':'TASK','event_token':'report-key'},'mobile-request-expired-123')
            row=self.e.rows[self.e.identity.JOB][request['job']];row.state='Completed'
            value=self.e.op['receipt'](row.name)
            self.assertTrue(value['expired']);self.assertEqual(len(self.e.queue),1)


    def test_completed_driver_reply_is_rejected_after_mirrored_permissions_change(self):
        with self._password():
            request=self.e.op['submit']('driver_trip',{'trip_name':'TRIP'},'mobile-driver-permissions-123')
            row=self.e.rows[self.e.identity.JOB][request['job']];row.state='Completed'
            self.e.cache_rows['cfg-mobile-result:'+row.name]={'trip':{'name':'TRIP'}}
            self.e.cache_rows['cfg-mobile-result-scope:'+row.name]='previous-role-hash'
            with self.assertRaisesRegex(PermissionError,'permissions'):
                self.e.op['receipt'](row.name)

    def test_native_executor_read_revocation_is_not_overridden_by_mobile_pairing(self):
        self.e.f.has_permission=lambda *a,**kw:False
        with self.assertRaisesRegex(PermissionError,'Read permission'):
            self.e.op['_driver'](self.actor,{'trip_name':'TRIP'})


class MobileAdHocDispatchTests(unittest.TestCase):
    setUp=MobileScopeTests.setUp
    def test_only_fixed_ad_hoc_writer_receives_server_operator_and_no_company_override(self):
        seen={}
        def save_draft(card_name, values, event_token, operator_session_token, task_name=None, expected_modified=None):
            seen.update(card=card_name,values=values,event=event_token,operator_token=operator_session_token)
            return dict(task='DRAFT',status='Ad Hoc Draft')
        self.e.f.get_attr=lambda name:save_draft if name=='cfg_kanban.services.adhoc_tasks.save_draft' else self.fail('Unexpected target')
        result=self.e.op['_invoke'](self.actor,'adhoc_save',dict(company='A',card_name='CARD',values={'task_name':'One-off'},event_token='stable-native-launch-key'),'outer-request')
        self.assertEqual(result['task'],'DRAFT');self.assertIsNone(seen['operator_token']);self.assertEqual(seen['card'],'CARD')
        self.assertIn('adhoc_save',self.e.op['WRITE']);self.assertIn('adhoc_publish',self.e.op['WRITE'])
    def test_voice_confirmation_uses_stored_audio_validation_and_not_an_unchecked_upload(self):
        self.assertEqual(self.e.op['OPERATIONS']['task_voice_confirm'],('services.task_voice.confirm_upload',True))
        for operation in ('adhoc_save','adhoc_publish','adhoc_photo_upload'):
            with self.assertRaises(PermissionError):self.e.op['authorize'](self.actor,operation,dict(company='A',user='Administrator'))
