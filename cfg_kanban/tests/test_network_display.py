"""Offline security/production integration model. No site, Redis or stock posting.

Native Frappe SQL/permissions/cookies still require the live acceptance checklist.
"""
import ast
import contextlib
import contextvars
import copy
import datetime as dt
import hashlib
import ipaddress
import json
import math
from pathlib import Path
import secrets
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


class Row(dict):
    def __getattr__(self, key):
        return self.get(key)
    def __setattr__(self, key, value):
        self[key] = value
    def as_dict(self):
        return dict(self)
    def set(self,key,value):
        self[key]=value


def load(path, namespace):
    tree = ast.parse((ROOT / path).read_text())
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            node.decorator_list = [d for d in node.decorator_list if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "whitelist")]
    exec(compile(tree, str(path), 'exec'), namespace)
    return namespace


class Cache:
    def __init__(self,clock=None):
        self.now=clock or time.time
        self.raw={}
        self.values = {}; self.counts = {}; self.guard = threading.RLock(); self.build_lock = threading.RLock()
    def get_value(self, key, **kwargs):
        with self.guard:
            v = self.values.get(key)
            return copy.deepcopy(v[0]) if v and v[1] > self.now() else None
    def set_value(self, key, value, expires_in_sec):
        with self.guard: self.values[key] = (copy.deepcopy(value), self.now() + expires_in_sec)
    def setex(self,key,seconds,value):
        self.raw[key]=(value,self.now()+seconds)
    def get(self,key):
        v=self.raw.get(key)
        return v[0] if v and v[1]>self.now() else None
    def mget(self,keys):return [self.get(key) for key in keys]
    def make_key(self, key): return key
    def eval(self, script, count, key, seconds):
        with self.guard:
            self.counts[key] = self.counts.get(key, 0) + 1
            return self.counts[key]
    def lock(self, *args, **kwargs): return self.build_lock


class Env:
    def __init__(self):
        self.data = {}; self.hidden = set(); self.denied_fields = set(); self.writes = []
        self.queries = []; self.scopes = {'OFFICE': 'A', 'OTHER': 'B'}; self.cookies = {}; self.tick = dt.datetime(2026,12,2,10)
        self.cache = Cache(clock=lambda:self.tick.timestamp()); self.sql_lock = threading.RLock(); self.lock_reads = []
        self.local = Row(site='test.local', request=Row(cookies={}, headers={'Origin':'https://test.local'}, remote_addr='10.0.0.10', path='/kanban-display'))
        self.frappe = Row(local=self.local, conf={'cfg_network_display_enabled':True}, cache=self.cache,
            session=Row(user='OFFICE'), PermissionError=PermissionError, RateLimitExceededError=ValueError,
            throw=self.throw, get_list=self.get_list, get_all=self.get_all, get_doc=self.get_doc,
            get_roles=lambda user=None:['Manufacturing Manager'] if (user or self.frappe.session.user)!='Guest' else [],
            only_for=self.only_for, _dict=Row, parse_json=json.loads)
        self.frappe.utils = Row(get_url=lambda:'https://test.local', now_datetime=lambda:self.tick)
        self.frappe.db = Row(get_value=self.get_value, exists=lambda d,f:self.get_value(d,f,'name'),sql=lambda *a:None,
            count=lambda d,f:len(self.get_all(d,filters=f,limit_page_length=10000)))
        self.local.cookie_manager = Row(set_cookie=self.set_cookie)
        common=dict(frappe=self.frappe,dt=dt,contextlib=contextlib,contextvars=contextvars,hashlib=hashlib,
            ipaddress=ipaddress,json=json,secrets=secrets,urlsplit=urlsplit,get_datetime=self.datetime,now_datetime=lambda:self.tick,
            flt=lambda v:float(v or 0),time=time,math=math,get_permitted_fields=self.permitted_fields,readable_rows=self.get_list)
        self.followups=Row(**load('services/workstation_followups.py',dict(common)))
        common['workstation_followups']=self.followups
        self.net=load('services/network_display.py',dict(common))
        self.dash=Row(**load('api/dashboard.py',dict(common)))
        dispatch=load('services/dispatch.py',dict(common))
        self.prod=load('services/display_production.py',dict(common,dashboard=self.dash,overlay_entries=dispatch['overlay_entries']))
        self.health=load('services/display_health.py',dict(common))
        self.scope=load('services/network_display_scope.py',dict(common))
        modules={}
        for name,ns in [('workstation_followups',self.followups),('display_production',self.prod),('network_display',self.net),('display_health',self.health),('network_display_scope',self.scope)]:
            mod=types.ModuleType('cfg_kanban.services.'+name);mod.__dict__.update(ns);modules[mod.__name__]=mod
        self.module_patch=patch.dict(sys.modules,modules);self.module_patch.start()
        self.add('User','OFFICE',enabled=1);self.add('User','OTHER',enabled=1)
        for company in ('A','B'): self.add('Company',company)
        self.add('Workstation','RINSE');self.add('Workstation','PACK')
        self.profile=self.add('CFG Kanban Dashboard Profile','PROD',company='A',profile_name='Production A',active=1,
            view_type='Station Display',access_mode='Supervisor',queue_depth=5,refresh_interval_seconds=30,column_count='2',
            show_completed=0,show_output_followups=0,show_alerts=1,show_statistics=1,warehouse=None,customer=None,item_group=None,production_line=None,
            modified='one',workstations=[Row(workstation='RINSE',enabled=1,display_order=1,idx=1),Row(workstation='PACK',enabled=1,display_order=2,idx=2)])
        self.add('CFG Kanban Master','MASTER',company='A')
        self.add('Item','RAW',item_name='Rice',item_group='Food')
        self.add('CFG Kanban Cycle','CYCLE',company='A',item_code='RAW',priority='Normal',status='In Progress',work_order='WO',
            planned_qty=10,kanban_card='CARD',sales_order=None,production_policy='Digital',source_warehouse='W',destination_warehouse='W')
        self.add('Work Order','WO',company='A')
        self.add('Job Card','JC',company='A',status='Work In Progress',docstatus=1,for_quantity=10,total_completed_qty=3)
        self.add('CFG Kanban Process Execution','EXEC',kanban_cycle='CYCLE',kanban_master='MASTER',job_card='JC',workstation='RINSE',runtime_allocation=None,
            status='In Progress',operation='Rinse',sequence=1,lane_sequence=1,target_qty=10,allocated_qty=10,input_available_qty=5,
            processed_qty=3,good_qty=3,reject_qty=0,released_qty=3,blocked=0,creation='2026-12-02',modified='one')
        self.add('CFG Kanban Dispatch Queue','QUEUE',process_execution='EXEC',queue_position=2,sequence_source='Supervisor',
            expedite=0,supervisor_priority='High',system_priority='Normal')
    def close(self): self.module_patch.stop()
    def datetime(self, value):return value if isinstance(value,dt.datetime) else dt.datetime.fromisoformat(str(value))
    def throw(self,message,*args):raise (args[0] if args else ValueError)(message)
    def only_for(self, roles):
        if self.frappe.session.user=='Guest':raise PermissionError('Office role required')
    def add(self,doctype,name,**values):
        r=Row(doctype=doctype,name=name,**values);self.data.setdefault(doctype,{})[name]=r;return r
    def match(self,row,filters):
        if isinstance(filters,str):return row.name==filters
        for k,v in filters.items():
            actual=row.get(k)
            if isinstance(v,(list,tuple)):
                op,expected=v
                if op=='in' and actual not in expected:return False
                if op=='not in' and actual in expected:return False
                if op=='<' and not actual<expected:return False
                if op=='is' and expected=='not set' and actual:return False
                if op=='>' and not actual>expected:return False
                if op=='like':
                    # Literal escaped contains pattern used by the fleet Location filter.
                    wanted=expected.strip('%').replace('\\%', '%').replace('\\_', '_').replace('\\\\','\\')
                    if wanted not in (actual or ''):return False
            elif actual!=v:return False
        return True
    def get_all(self,doctype,filters=None,fields=None,pluck=None,limit_page_length=1000,**kwargs):
        rows=[r for r in self.data.get(doctype,{}).values() if self.match(r,filters or {})]
        start=int(kwargs.get('limit_start',0));rows=rows[start:start+limit_page_length]
        return [r.get(pluck) for r in rows] if pluck else [Row(dict(r) if fields==['*'] else {k:r.get(k) for k in (fields or ['name'])}) for r in rows[:limit_page_length]]
    def get_list(self,doctype,filters=None,fields=None,user=None,**kwargs):
        self.queries.append((doctype,user,tuple(fields or [])))
        user=user or self.frappe.session.user
        return [r for r in self.get_all(doctype,filters,fields,**kwargs) if (doctype,r.name) not in self.hidden
            and not (self.data[doctype][r.name].company and self.data[doctype][r.name].company!=self.scopes.get(user))
            and not (doctype=='Company' and r.name!=self.scopes.get(user))]
    def permitted_fields(self,doctype,**kwargs):
        if doctype=='CFG Kanban Dispatch Queue': fields=self.prod.get('QUEUE_FIELDS',[])
        else: fields=set().union(*(r.keys() for r in self.data.get(doctype,{}).values())) if self.data.get(doctype) else {'name'}
        return [f for f in fields if (doctype,f) not in self.denied_fields]
    def get_value(self,doctype,filters,field):
        rows=self.get_all(doctype,filters,[field]);return rows[0].get(field) if rows else None
    def get_doc(self,doctype,name=None,**kwargs):
        if kwargs.get("for_update"): self.lock_reads.append((doctype,name))
        if isinstance(doctype,dict):
            row=Row(doctype);row.name='D'+str(sum(map(len,self.data.values()))+1)
        else: row=self.data[doctype][name]
        def persist(*args,**kwargs):
            self.net['guard_write']();self.data.setdefault(row.doctype,{})[row.name]=row
            self.writes.append((row.doctype,row.name));return row
        # Methods live as Python attributes, not persisted dictionary values.
        object.__setattr__(row,'is_new',lambda: row.name not in self.data.get(row.doctype,{}))
        object.__setattr__(row,'insert',persist);object.__setattr__(row,'save',persist)
        return row
    def set_cookie(self,name,value,**options): self.cookies[name]=(value,options)
    def pairing(self):
        self.frappe.session.user='Guest';result=self.net['begin_pairing']()
        self.local.request.cookies[self.net['PENDING_COOKIE']]=self.cookies[self.net['PENDING_COOKIE']][0]
        return result
    def approve(self,pair=None):
        pair=pair or self.pairing();self.frappe.session.user='OFFICE'
        result=self.net['register_display'](pair['pairing_code'],'TV','A','Rinse room','PROD')
        self.frappe.session.user='Guest';self.net['pairing_status']()
        self.local.request.cookies[self.net['DEVICE_COOKIE']]=self.cookies[self.net['DEVICE_COOKIE']][0]
        return self.data[self.net['DEVICE']][result['device']]


class NetworkDisplayTests(unittest.TestCase):
    def setUp(self): self.e=Env();self.addCleanup(self.e.close)
    def test_pairing_to_production_no_business_writes(self):
        pair=self.e.pairing();self.assertEqual(set(pair),{'state','pairing_code','expires_in'})
        self.assertRegex(pair['pairing_code'],r'^\d{6}$');self.assertLessEqual(pair['expires_in'],300)
        secret=self.e.cookies[self.e.net['PENDING_COOKIE']][0]
        self.assertNotIn(secret,str(self.e.data))
        device=self.e.approve(pair);before=list(self.e.writes)
        response=self.e.net['display_data']()
        self.assertEqual(response['stations'][0]['rows'][0]['good_qty'],3)
        self.assertEqual(response['stations'][0]['rows'][0]['effective_priority'],'High')
        self.assertNotIn('paused_by',str(response));self.assertEqual(before,self.e.writes)
        self.assertEqual(device.company,'A')
        for _,options in self.e.cookies.values():
            self.assertTrue(options['secure']);self.assertTrue(options['httponly']);self.assertEqual(options['samesite'],'Strict')
    def test_code_alone_never_claims_credential(self):
        pair=self.e.pairing();self.e.approve(pair)
        self.e.local.request.cookies={}
        self.assertEqual(self.e.net['pairing_status'](),{'state':'Unpaired'})
        self.assertEqual(self.e.net['display_data'](),{'state':'Unpaired'})
    def test_single_use_code_and_duplicate_claim_audit(self):
        pair=self.e.pairing();self.e.approve(pair)
        events=len(self.e.data[self.e.net['EVENT']]);self.e.net['pairing_status']()
        self.assertEqual(events,len(self.e.data[self.e.net['EVENT']]))
        self.e.frappe.session.user='OFFICE'
        with self.assertRaisesRegex(ValueError,'already been authorized'):
            self.e.net['register_display'](pair['pairing_code'],'TV2','A','Other','PROD')
        self.assertEqual(len(self.e.data[self.e.net['DEVICE']]),1)
    def test_pair_expiry_and_rate_limit(self):
        self.e.frappe.conf['cfg_display_pairing_ip_limit']=3
        pair=self.e.pairing();self.e.tick+=dt.timedelta(seconds=301)
        self.e.frappe.session.user='OFFICE'
        with self.assertRaisesRegex(ValueError,'expired'):self.e.net['register_display'](pair['pairing_code'],'TV','A','room','PROD')
        for _ in range(3):
            self.e.local.request.cookies={}
            try:self.e.pairing()
            except ValueError:pass
        self.e.local.request.cookies={}
        with self.assertRaisesRegex(ValueError,'limit'):self.e.pairing()
    def test_revocation_disable_expiry_and_manager_check(self):
        device=self.e.approve();self.e.frappe.session.user='OFFICE'
        self.e.net['configure_display'](device.name,'Disable','TV relocated')
        self.assertEqual(self.e.net['display_data']()['state'],'Disabled')
        self.e.net['configure_display'](device.name,'Enable','TV returned')
        self.e.net['configure_display'](device.name,'Revoke','Lost TV')
        self.assertEqual(self.e.net['display_data'](),{'state':'Revoked'})
        with self.assertRaisesRegex(ValueError,'Re-pair'):self.e.net['configure_display'](device.name,'Enable','undo')
        self.e.frappe.session.user='Guest'
        with self.assertRaises(PermissionError):self.e.net['configure_display'](device.name,'Enable','forged')
    def test_permission_revocation_on_warm_cache(self):
        self.e.approve();self.e.net['display_data']()
        self.e.hidden.add(('Job Card','JC'))
        self.assertEqual(self.e.net['display_data'](),{'state':'Authorization Required'})
    def test_field_permission_revocation_on_warm_cache(self):
        self.e.approve();self.e.net['display_data']();self.e.denied_fields.add(('CFG Kanban Process Execution','good_qty'))
        self.assertEqual(self.e.net['display_data'](),{'state':'Authorization Required'})
    def test_profile_company_and_parent_company_rechecked(self):
        self.e.approve();self.e.net['display_data']();self.e.profile.company='B'
        self.assertEqual(self.e.net['display_data'](),{'state':'Authorization Required'})
        self.e.profile.company='A';self.e.data['CFG Kanban Cycle']['CYCLE'].company='B'
        self.assertEqual(self.e.net['display_data'](),{'state':'Authorization Required'})
    def test_forged_origin_https_and_proxy_headers(self):
        self.e.local.request.headers['Origin']='https://attacker.local'
        with self.assertRaises(PermissionError):self.e.pairing()
        self.e.local.request.headers['Origin']='https://test.local'
        self.e.local.request.headers['X-Forwarded-For']='8.8.8.8, 10.0.0.20'
        self.assertEqual(self.e.net['_client_ip'](),'10.0.0.10')
        self.e.frappe.conf['cfg_display_trusted_proxies']='10.0.0.0/24'
        self.assertEqual(self.e.net['_client_ip'](),'8.8.8.8')
    def test_network_restriction_and_authority_disabled(self):
        d=self.e.approve();d.allowed_networks='192.168.0.0/16'
        self.assertEqual(self.e.net['display_data']()['state'],'Network Restricted')
        d.allowed_networks='';self.e.data['User']['OFFICE'].enabled=0
        self.assertEqual(self.e.net['display_data']()['state'],'Authorization Required')
    def test_controlled_record_writes_and_scope_parameter_rejection(self):
        with self.assertRaises(PermissionError):self.e.net['guard_write']()
        self.e.approve()
        with self.assertRaises(TypeError):self.e.net['display_data'](company='B')
        for name in ('cfg_kanban_display_pairing','cfg_kanban_display_credential'):
            schema=json.loads((ROOT/'cfg_kanban/doctype'/name/(name+'.json')).read_text())
            self.assertFalse(schema['permissions'])
    def test_cache_shared_including_simultaneous_clients(self):
        d=self.e.approve();build=self.e.prod['_build'];count=[]
        def counted(*args):count.append(1);return build(*args)
        self.e.prod['_build']=counted
        for clients in (1,10,25,50):
            self.e.cache.values.clear();count.clear();errors=[]
            self.e.queries.clear();started=time.perf_counter();cpu=time.process_time()
            def run():
                try:self.e.prod['snapshot'](d,self.e.profile)
                except Exception as e:errors.append(str(e))
            threads=[threading.Thread(target=run) for _ in range(clients)]
            for t in threads:t.start()
            for t in threads:t.join()
            self.assertFalse(errors);self.assertEqual(len(count),1)
            print('offline clients:',clients,'builds:',len(count),'read_calls:',len(self.e.queries),'elapsed_ms:',round((time.perf_counter()-started)*1000,2),'model_cpu_ms:',round((time.process_time()-cpu)*1000,2),'payload_bytes:',len(json.dumps(self.e.prod['snapshot'](d,self.e.profile))))
    def test_no_queue_creation_when_missing(self):
        self.e.approve();self.e.data['CFG Kanban Dispatch Queue'].clear();before=list(self.e.writes)
        result=self.e.net['display_data']()
        self.assertEqual(result['stations'][0]['rows'][0]['effective_priority'],'Normal')
        self.assertEqual(self.e.writes,before)

    def test_floor_and_tv_count_shared_job_card_once_without_closing_allocation(self):
        doctype = 'CFG Kanban Process Execution'
        mirror = self.e.data[doctype]['EXEC']
        mirror.update(target_qty=1800, good_qty=900)
        cycle = self.e.data['CFG Kanban Cycle']['CYCLE']
        self.e.add('CFG Kanban Cycle', 'RUNTIME-CYCLE', **{
            k: v for k, v in cycle.items() if k not in ('name', 'doctype')
        })
        template = {k: v for k, v in mirror.items() if k not in ('name', 'doctype')}
        runtime = self.e.add(doctype, 'RUNTIME', **dict(template, kanban_cycle='RUNTIME-CYCLE',
                                                     runtime_allocation='ALLOCATION'))
        self.e.add('Job Card', 'NEXT-JC', company='A', status='Open', docstatus=0,
                   for_quantity=1800, total_completed_qty=0)
        self.e.add(doctype, 'NEXT', **dict(template, job_card='NEXT-JC', status='Ready', good_qty=0))

        device = self.e.approve()
        before = list(self.e.writes)
        office = self.e.dash.get_dashboard
        office.__globals__['overlay_dispatch'] = lambda rows: rows
        object.__setattr__(self.e.profile, 'check_permission', lambda permission: None)
        self.e.frappe.session.user = 'OFFICE'
        data = office(self.e.profile.name)
        self.assertEqual([r.name for r in data['stations'][0]['current']], ['RUNTIME'])
        self.assertEqual([r.name for r in data['stations'][0]['queue']], ['NEXT'])
        tv = self.e.prod['snapshot'](device, self.e.profile)
        self.assertEqual([r['name'] for r in tv['stations'][0]['rows']], ['RUNTIME', 'NEXT'])
        self.assertEqual(tv['statistics'], data['statistics'])
        self.assertEqual(data['statistics']['running'], 1)
        self.assertEqual(data['statistics']['good_qty'], 900)
        self.assertEqual(data['statistics']['target_qty'], 3600)

        mirror.update(status='Completed', good_qty=1800)
        runtime.good_qty = 1800
        self.e.profile.show_completed = 1
        data = office(self.e.profile.name)
        self.assertEqual([r.name for r in data['stations'][0]['current']], ['RUNTIME'])
        self.assertEqual([r.name for r in data['stations'][0]['queue']], ['NEXT'])
        self.assertEqual(data['statistics']['running'], 1)
        self.assertEqual(data['statistics']['good_qty'], 1800)
        self.assertEqual(data['statistics']['target_qty'], 3600)
        tv = self.e.prod['snapshot'](device, self.e.profile)
        self.assertEqual([r['name'] for r in tv['stations'][0]['rows']], ['RUNTIME', 'NEXT'])
        self.assertEqual(tv['statistics'], data['statistics'])
        self.assertEqual(runtime.status, 'In Progress')
        self.assertEqual(self.e.writes, before)

    def test_projection_preserves_distinct_allocations_and_mirrored_cumulative_progress(self):
        shared = dict(job_card='JC', work_order='WO', operation='Rinse', workstation='RINSE',
                      status='In Progress', priority='Normal', blocked=0)
        mirror = Row(shared, name='MIRROR', runtime_allocation=None, target_qty=10, good_qty=8, reject_qty=1)
        first = Row(shared, name='RUNTIME1', runtime_allocation='ALLOC1', target_qty=3, good_qty=2, reject_qty=1)
        second = Row(shared, name='RUNTIME2', runtime_allocation='ALLOC2', target_qty=2, good_qty=1, reject_qty=0)
        other = Row(shared, name='OTHER', runtime_allocation='ALLOC3', workstation='PACK',
                    target_qty=10, good_qty=3, reject_qty=0)
        visible, stats = self.e.dash._station_projection([mirror, first, second, other])
        self.assertEqual([r.name for r in visible], ['RUNTIME1', 'RUNTIME2', 'OTHER'])
        self.assertEqual((stats['running'], stats['good_qty'], stats['target_qty'], stats['reject_qty']),
                         (3, 11, 20, 2))

        first.status = second.status = 'Completed'
        visible, stats = self.e.dash._station_projection([mirror, first, second])
        self.assertIn(mirror, visible)
        self.assertEqual((stats['running'], stats['good_qty'], stats['target_qty']), (1, 8, 10))

        first.status = 'Ready'
        visible, stats = self.e.dash._station_projection([mirror, first])
        self.assertEqual([r.name for r in visible], ['MIRROR', 'RUNTIME1'])
        self.assertEqual((stats['running'], stats['ready']), (1, 1))

    def test_refresh_new_data_profile_assignment_and_reload(self):
        d=self.e.approve();first=self.e.net['display_data']()
        self.e.cache.values.clear();self.e.data['CFG Kanban Process Execution']['EXEC'].good_qty=7
        self.assertEqual(self.e.net['display_data']()['statistics']['good_qty'],7)
        self.e.frappe.session.user='OFFICE';self.e.net['configure_display'](d.name,'Reload','asset update')
        self.assertEqual(self.e.net['display_data']()['device']['reload_revision'],1)
    def test_current_locking_read_and_credential_rotation(self):
        device=self.e.approve();old_cookie=self.e.local.request.cookies[self.e.net['DEVICE_COOKIE']]
        self.assertTrue(any(t==self.e.net['PAIR'] for t,n in self.e.lock_reads))
        self.e.local.request.cookies.pop(self.e.net['PENDING_COOKIE'],None)
        pair=self.e.pairing();self.e.frappe.session.user='OFFICE'
        self.e.net['register_display'](pair['pairing_code'],'TV','A','Rinse room','PROD',replace_device=device.name,reason='Rotate device secret',replace_confirmed=1)
        self.e.local.request.cookies[self.e.net['DEVICE_COOKIE']]=old_cookie
        self.assertEqual(self.e.net['display_data']()['state'],'Revoked')
        self.e.net['pairing_status']()
        self.e.local.request.cookies[self.e.net['DEVICE_COOKIE']]=self.e.cookies[self.e.net['DEVICE_COOKIE']][0]
        self.assertEqual(self.e.net['display_data']()['state'],'Active')
        self.assertEqual(len(self.e.data[self.e.net['DEVICE']]),1)
    def test_credential_expiry_and_denied_audit_coalescing(self):
        d=self.e.approve();self.e.tick+=dt.timedelta(days=31)
        for _ in range(3):self.assertEqual(self.e.net['display_data']()['state'],'Expired')
        denied=[r for r in self.e.data[self.e.net['EVENT']].values() if r.event_type=='Authorization Rejected']
        self.assertEqual(len(denied),1)
    def test_company_scope_rejected_before_authorization(self):
        pair=self.e.pairing();self.e.frappe.session.user='OTHER'
        before=list(self.e.writes)
        with self.assertRaises(PermissionError):self.e.net['register_display'](pair['pairing_code'],'TV','A','room','PROD')
        self.assertEqual(self.e.writes,before)
    def test_settings_cannot_change_company_state_or_authority(self):
        device=self.e.approve();self.e.frappe.session.user='OFFICE'
        self.e.net['configure_display'](device.name,'Configure','Layout change',
            {'company':'B','state':'Revoked','authorized_by':'OTHER','display_scale':125,'display_theme':'Light'})
        self.assertEqual(device.company,'A');self.assertEqual(device.state,'Active')
        self.assertEqual(device.authorized_by,'OFFICE');self.assertEqual(device.display_scale,125)
    def test_office_configuration_requires_reason_and_valid_scope(self):
        device=self.e.approve();self.e.frappe.session.user='OFFICE';before=list(self.e.writes)
        with self.assertRaises(ValueError):self.e.net['configure_display'](device.name,'Revoke','')
        self.assertEqual(self.e.writes,before)
    def test_page_and_workspace_contracts_are_unambiguous(self):
        template=(ROOT/'www/kanban-display.html').read_text()
        self.assertEqual(template.count('id="display-content"'),1)
        self.assertEqual(template.count('cfg_network_display.bundle.js'),1)
        workspace=json.loads((ROOT/'cfg_kanban/workspace/cfg_kanban/cfg_kanban.json').read_text())
        links=[x for x in workspace['links'] if x.get('link_to')=='kanban-display-manager']
        self.assertEqual(len(links),1)
        manager=(ROOT/'cfg_kanban/page/kanban_display_manager/kanban_display_manager.js').read_text()
        self.assertIn('configure_display',manager);self.assertNotIn('control_display',manager)
    def test_headers_apply_to_error_responses(self):
        response=Row(headers={});self.e.net['after_request'](response)
        self.assertIn('no-store',response.headers['Cache-Control']);self.assertIn("frame-ancestors 'none'",response.headers['Content-Security-Policy'])

if __name__=='__main__':unittest.main()
