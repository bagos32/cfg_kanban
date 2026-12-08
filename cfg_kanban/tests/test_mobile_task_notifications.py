"""Offline notification authorization/outbox regressions; no real push or ERP writes."""
import base64
import copy
import datetime as dt
import json
from pathlib import Path
import secrets
import sys
import types
import unittest
from unittest.mock import patch
from cfg_kanban.tests.test_mobile_phase1 import Env
from cfg_kanban.tests.test_network_display import Row,load
from cfg_kanban.services import mobile_notification_model as model
from cfg_kanban.integrations import mobile_push_runtime as runtime

ROOT=Path(__file__).resolve().parents[1]


class AssignmentModelTests(unittest.TestCase):
    def task(self,**kw):return Row(company='A',status='Assigned',assigned_employee='AHMAD',assigned_supervisor='SARA',adhoc_helpers=[Row(employee='MEI')],**kw)
    def test_publish_draft_schedule_and_all_named_roles(self):
        draft=self.task(adhoc_card='CARD');draft.status='Ad Hoc Draft'
        self.assertIsNone(model.assignment_change(None,draft))
        published=Row(draft,status='Assigned',adhoc_published_on='2026-12-08')
        change=model.assignment_change(draft,published)
        self.assertEqual(change['kind'],'New Assignment');self.assertEqual(change['recipients'],{'AHMAD':['Operator'],'MEI':['Helper'],'SARA':['Supervisor']})
        self.assertEqual(model.assignment_change(None,self.task())['kind'],'New Assignment')
    def test_noop_progress_terminal_and_self_claim_do_not_alert(self):
        a=self.task();b=Row(a,status='In Progress',started_on='2026-12-08',progress_count=5)
        self.assertIsNone(model.assignment_change(a,b))
        for status in model.TERMINAL:self.assertIsNone(model.assignment_change(a,Row(a,status=status,assigned_employee='OTHER')))
        floating=Row(a,assigned_employee=None);claimed=Row(floating,assigned_employee='AHMAD',started_by='AHMAD',started_on='2026-12-08')
        self.assertIsNone(model.assignment_change(floating,claimed))
    def test_reassignment_dedup_helper_order_and_remove_previous_recipient(self):
        a=self.task();b=Row(a,assigned_employee='NEXT',adhoc_helpers=[Row(employee='SARA'),Row(employee='MEI')])
        c=model.assignment_change(a,b);self.assertNotIn('AHMAD',c['recipients']);self.assertEqual(c['recipients']['SARA'],['Helper','Supervisor'])
        self.assertEqual(model.assignment(b),model.assignment(Row(b,adhoc_helpers=list(reversed(b.adhoc_helpers)))))
    def test_endpoint_allowlist_encoding_and_generic_payload(self):
        sub={'endpoint':'https://fcm.googleapis.com/fcm/send/opaque','keys':{'p256dh':base64.urlsafe_b64encode(b'\x04'+b'x'*64).decode().rstrip('='),'auth':base64.urlsafe_b64encode(b'a'*16).decode().rstrip('=')}}
        self.assertEqual(model.subscription(sub),sub)
        for endpoint in ['http://fcm.googleapis.com/x','https://localhost/x','https://169.254.169.254/x','https://fcm.googleapis.com.evil.invalid/x','https://fcm.googleapis.com@127.0.0.1/x','https://fcm.googleapis.com:8443/x','https://fcm.googleapis.com/x#secret']:
            with self.assertRaises(ValueError):model.subscription(dict(sub,endpoint=endpoint))
        with self.assertRaises(ValueError):model.subscription(dict(sub,keys=dict(sub['keys'],auth='x')))
        self.assertEqual(set(model.push_payload('a'*32)),{'version','kind','notice_id'})
        with self.assertRaises(ValueError):model.push_payload('TASK-SECRET')


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.e=Env();self.addCleanup(self.e.close);f=self.e.f
        f.DoesNotExistError=KeyError;f.UniqueValidationError=type('Unique', (Exception,),{})
        f.db.get_single_value=lambda *a:self.e.settings.get(a[1]);f.db.savepoint=lambda *a:None;f.db.rollback=lambda **kw:None
        self.commits=0;self.after_commit=[]
        f.db.after_commit=Row(add=self.after_commit.append)
        def commit():
            self.commits+=1
            callbacks=self.after_commit[:];self.after_commit.clear()
            for callback in callbacks:callback()
        f.db.commit=commit;f.log_error=lambda *a:None
        self.e.settings.update(allow_task_notifications=1,task_notification_expiry_minutes=60)
        self.e.get_all=self.query;f.get_all=self.query;f.get_list=self.query;f.db.get_value=self.value
        self.sub={'endpoint':'https://fcm.googleapis.com/fcm/send/opaque','keys':{'p256dh':base64.urlsafe_b64encode(b'\x04'+b'x'*64).decode().rstrip('='),'auth':base64.urlsafe_b64encode(b'a'*16).decode().rstrip('=')}}
        password=types.ModuleType('frappe.utils.password');password.encrypt=lambda text:'ENCRYPTED:'+text;password.decrypt=lambda text:text.removeprefix('ENCRYPTED:')
        self.e.f.conf.public='PUBLIC';self.calls=[];self.outcome=dict(outcome='Accepted',code='PUSH_ACCEPTED')
        fake_runtime=Row(PushError=runtime.PushError,configuration=lambda conf:dict(public_key='PUBLIC'),validate_subscription=lambda *a:dict(valid=True),send=self.send,inspect=lambda *a:dict(isolated=True))
        ns=load('services/mobile_notifications.py',dict(frappe=f,identity=self.e.identity,model=model,runtime=fake_runtime,dt=dt,json=json,secrets=secrets,cint=self.e.util.cint,get_datetime=self.e.util.get_datetime,now_datetime=lambda:self.e.tick))
        self.n=types.ModuleType('cfg_kanban.services.mobile_notifications');self.n.__dict__.update(ns)
        self.ops=types.ModuleType('cfg_kanban.services.mobile_operations');self.ops.__dict__.update(self.e.op)
        # Notification access invokes the existing fixed mobile Task scope check.
        # Keep that path real; use the existing domain access model with Company
        # and workstation facts, rather than native ERP role grants.
        access=types.ModuleType('cfg_kanban.services.task_access')
        def assigned(t,p):
            station=not p.allowed_workstations or t.workstation in {r.workstation for r in p.allowed_workstations}
            named=t.assigned_employee==p.employee or any(r.employee==p.employee for r in t.adhoc_helpers or []) or t.assigned_supervisor==p.employee
            return station and named and self.e.fake_adhoc.company_allowed(p,t.company)
        access.can_access_service_task=assigned;access.can_view_service_task=assigned;access.can_assist_service_task=lambda *a:False;access.can_view_all_service_tasks=lambda p:False
        assignments=types.ModuleType('cfg_kanban.services.task_assignments');assignments.can_monitor=lambda *a:False
        self.patches=patch.dict(sys.modules,{password.__name__:password,self.n.__name__:self.n,self.ops.__name__:self.ops,access.__name__:access,assignments.__name__:assignments});self.patches.start();self.addCleanup(self.patches.stop)
        self.device=self.pair('AHMAD','PROFILE');self.cookies=dict(self.e.cookies)
        self.task=self.e.add(self.n.TASK,'TASK-A',company='A',responsible_role='Dispatch',workstation='BAY',status='Assigned',assigned_employee='AHMAD',assigned_supervisor='SARA',adhoc_helpers=[Row(employee='MEI')],modified=self.e.tick,adhoc_card='CARD',adhoc_published_on=self.e.tick)
        self.before=None;object.__setattr__(self.task,'get_doc_before_save',lambda:self.before)
    def pair(self,employee,profile):
        self.e.f.local.request=Row(method='POST',headers={'Origin':'https://test.invalid','X-CFG-Mobile':'1'},remote_addr='127.0.0.1',cookies=self.e.cookies)
        if employee!='AHMAD':
            self.e.add('Employee',employee,status='Active',employee_name=employee,company='A')
            p=copy.deepcopy(dict(self.e.rows['CFG Kanban Operator Profile']['PROFILE']));p.pop('name');p.pop('doctype');p['employee']=employee
            self.e.add('CFG Kanban Operator Profile',profile,**p)
        self.e.rows['CFG Kanban Operator Profile'][profile].mobile_task_notifications=1
        invitation=self.e.identity.issue_invitation(profile,['A'],employee+' phone');self.e.identity.pairing_preview(invitation['code']);self.e.identity.finish_pairing({'id':secrets.token_hex(8)},False)
        device=self.e.identity.authenticate()['device']
        device.update(task_notifications_allowed=1,task_notifications_enabled=1,push_subscription='ENCRYPTED:'+json.dumps(self.sub),push_endpoint_hash=model.digest(self.sub['endpoint']+device.name),push_generation=secrets.token_hex(16),push_key_id=model.digest('PUBLIC'))
        return device
    def query(self,doctype,filters=None,fields=None,**kw):
        rows=[]
        for row in self.e.rows.get(doctype,{}).values():
            ok=True
            if isinstance(filters,str):ok=row.name==filters
            else:
                for k,value in (filters or {}).items():
                    actual=row.get(k)
                    if isinstance(value,(list,tuple)):
                        op,v=value
                        if op=='in':matched=actual in v
                        elif op=='not in':matched=actual not in v
                        elif op=='!=':matched=actual!=v
                        else:
                            if actual is None:matched=False
                            else:matched={'<':lambda:actual<v,'<=':lambda:actual<=v,'>':lambda:actual>v,'>=':lambda:actual>=v}[op]()
                    else:matched=actual==value
                    if not matched:ok=False;break
            if ok:rows.append(row)
        order=kw.get('order_by','')
        for term in reversed(order.split(',')):
            parts=term.strip().split()
            if parts:rows.sort(key=lambda r:str(r.get(parts[0])or''),reverse=len(parts)>1 and parts[1]=='desc')
        start=kw.get('limit_start',0);limit=kw.get('limit_page_length',0)
        return rows[start:start+limit if limit else None]
    def value(self,doctype,filters,field,**kw):
        rows=self.query(doctype,filters,**kw)
        if not rows:return None
        return Row({k:rows[0].get(k)for k in field})if isinstance(field,list)else rows[0].get(field)
    def send(self,conf,value,id):self.calls.append((value,id));return self.outcome
    def capture(self):
        self.e.f.local.request=Row(method='POST');self.n.capture_task(self.task)
        return next(reversed(list(self.e.rows.get(self.n.EVENT,{}).values())),None)
    def worker(self):self.e.f.local.request=None
    def expanded(self):
        event=self.capture();self.worker();self.n.expand_event(event.name)
        return list(self.e.rows[self.n.NOTICE].values())
    def http(self):
        self.e.cookies.clear();self.e.cookies.update(self.cookies);self.e.f.local.request=Row(method='POST',headers={'Origin':'https://test.invalid','X-CFG-Mobile':'1'},remote_addr='127.0.0.1',cookies=self.e.cookies)
    def test_capture_is_durable_after_commit_and_duplicates_create_one_notice(self):
        event=self.capture();self.assertEqual(len(self.e.rows[self.n.EVENT]),1);self.assertFalse(self.calls)
        self.assertEqual(len(self.after_commit),1);self.assertEqual(self.commits,0)
        self.assertFalse(any('expand_event' in str(args) for args,kw in self.e.queue))
        self.e.f.db.commit();self.assertIn('expand_event',self.e.queue[-1][0][0])
        self.capture();self.assertEqual(len(self.e.rows[self.n.EVENT]),1)
        self.worker();self.n.expand_event(event.name);self.n.expand_event(event.name)
        self.assertEqual(len(self.e.rows[self.n.NOTICE]),1)
        notice=next(iter(self.e.rows[self.n.NOTICE].values()));self.n.deliver(notice.name);self.n.deliver(notice.name)
        self.assertEqual(len(self.calls),1);self.assertEqual(notice.state,'Accepted');self.assertIsNone(notice.opened_on)
    def test_each_named_recipient_and_two_paired_devices_get_separate_notice(self):
        self.pair('MEI','HELPER');self.pair('SARA','SUPERVISOR');self.pair('AHMAD','PROFILE');self.pair('OTHER','OTHER-P')
        rows=self.expanded();self.assertEqual(len(rows),4);self.assertEqual(sorted(r.employee for r in rows),['AHMAD','AHMAD','MEI','SARA'])
        self.assertNotIn('OTHER',[r.employee for r in rows]);self.assertEqual(len({r.notice_id for r in rows}),4)
    def test_all_four_controls_and_expiry_prevent_expansion(self):
        for field,target in [('allow_task_notifications',self.e.settings),('mobile_task_notifications',self.e.rows['CFG Kanban Operator Profile']['PROFILE']),('task_notifications_allowed',self.device),('task_notifications_enabled',self.device)]:
            original=target.get(field);target[field]=0;event=self.capture();self.worker();self.n.expand_event(event.name) if event else None
            self.assertFalse(self.e.rows.get(self.n.NOTICE));target[field]=original
            self.e.rows[self.n.EVENT]={};self.e.queue.clear()
        self.device.expires_on=self.e.tick-dt.timedelta(seconds=1);self.assertEqual(self.expanded(),[]) if self.e.rows.get(self.n.NOTICE) else self.assertFalse(self.n._actor(self.device,self.e.settings))
    def test_reassignment_before_send_suppresses_old_notice_and_reassigns(self):
        old=self.expanded()[0];self.before=Row(self.task);self.task.assigned_employee='NEXT';self.task.modified=self.e.tick+dt.timedelta(seconds=1)
        self.pair('NEXT','NEXT-P');new=self.capture();self.worker();self.n.deliver(old.name)
        self.assertEqual(old.state,'Suppressed');self.assertFalse(self.calls)
        self.n.expand_event(new.name);rows=list(self.e.rows[self.n.NOTICE].values());self.assertEqual(rows[-1].employee,'NEXT')
        self.http();actor=self.e.identity.authenticate()
        with self.assertRaises(PermissionError):self.n.notice_reference(actor,old.notice_id)
    def test_a_to_b_to_a_does_not_resurrect_old_notification(self):
        old=self.expanded()[0]
        for owner in ['OTHER','AHMAD']:
            self.before=Row(self.task);self.task.assigned_employee=owner;self.task.modified+=dt.timedelta(seconds=1);self.capture()
        self.worker();self.n.deliver(old.name);self.assertEqual(old.state,'Suppressed');self.assertFalse(self.calls)
    def test_company_profile_and_workstation_revocation_before_delivery(self):
        for revoke,restore in [(lambda:self.device.companies.clear(),lambda:self.device.update(companies=[dict(company='A')])),(lambda:setattr(self.e.rows['CFG Kanban Operator Profile']['PROFILE'],'active',0),lambda:setattr(self.e.rows['CFG Kanban Operator Profile']['PROFILE'],'active',1)),(lambda:setattr(self.e,'allowed_companies',[]),lambda:setattr(self.e,'allowed_companies',['A'])),(lambda:setattr(self.e.rows['CFG Kanban Operator Profile']['PROFILE'],'allowed_workstations',[Row(workstation='OTHER')]),lambda:setattr(self.e.rows['CFG Kanban Operator Profile']['PROFILE'],'allowed_workstations',[]))]:
            self.e.rows[self.n.EVENT]={};self.e.rows[self.n.NOTICE]={};notice=self.expanded()[0];revoke();self.n.deliver(notice.name);self.assertEqual(notice.state,'Suppressed');restore()
        self.assertFalse(self.calls)
    def test_locked_operating_session_can_receive_generic_alert_but_cannot_open_until_unlock(self):
        notice=self.expanded()[0];self.device.session_expires_on=self.e.tick-dt.timedelta(seconds=1)
        self.n.deliver(notice.name);self.assertEqual(notice.state,'Accepted')
        self.http()
        with self.assertRaises(PermissionError):self.e.identity.authenticate()
    def test_signout_revocation_and_subscription_generation_stop_sends(self):
        for field,value in [('state','Signed Out'),('state','Revoked'),('push_generation','replaced')]:
            self.e.rows[self.n.EVENT]={};self.e.rows[self.n.NOTICE]={};notice=self.expanded()[0];old=self.device.get(field);self.device[field]=value
            self.n.deliver(notice.name);self.assertEqual(notice.state,'Suppressed');self.device[field]=old
        self.assertFalse(self.calls)
    def test_open_only_exact_device_current_identity_and_notice_rechecks_in_http_and_worker(self):
        notice=self.expanded()[0];self.http();actor=self.e.identity.authenticate()
        self.assertEqual(self.n.notice_reference(actor,notice.notice_id)['task'],self.task.name);self.assertIsNone(notice.opened_on)
        self.worker();self.n.notice_reference(actor,notice.notice_id,opened=True);self.assertEqual(notice.opened_on,self.e.tick)
        other=self.pair('AHMAD','PROFILE');self.http();actor['device']=other
        with self.assertRaises(PermissionError):self.n.notice_reference(actor,notice.notice_id)
        self.task.status='Completed';self.worker()
        with self.assertRaises(PermissionError):self.n.notice_reference(dict(actor,device=self.device),notice.notice_id)
    def test_expired_notice_and_private_terminal_company_permission_are_rejected(self):
        notice=self.expanded()[0];notice.expires_on=self.e.tick;self.n.deliver(notice.name);self.assertEqual(notice.state,'Suppressed')
        notice.expires_on=self.e.tick+dt.timedelta(minutes=5);self.http();actor=self.e.identity.authenticate()
        self.e.f.permissions.get_user_permissions=lambda user:{'Company':['B']}
        self.e.f.permissions.get_allowed_docs_for_doctype=lambda docs,target:docs
        with self.assertRaises(PermissionError):self.e.op['authorize'](actor,'notification_open',{'notice_id':notice.notice_id})
    def test_known_provider_busy_bounded_retry_and_gone_subscription(self):
        notice=self.expanded()[0];self.outcome=dict(outcome='Retryable',code='PUSH_BUSY')
        for attempt in range(1,4):
            self.n.deliver(notice.name);self.assertEqual(notice.attempts,attempt);self.e.tick+=dt.timedelta(minutes=5)
        self.assertEqual(notice.state,'Failed');self.assertEqual(len(set(id for sub,id in self.calls)),1)
        self.e.rows[self.n.EVENT]={};self.e.rows[self.n.NOTICE]={};self.e.tick-=dt.timedelta(minutes=15)
        notice=self.expanded()[0];self.outcome=dict(outcome='Gone');self.n.deliver(notice.name)
        self.assertFalse(self.device.task_notifications_enabled);self.assertIsNone(self.device.push_subscription);self.assertEqual(notice.last_code,'SUBSCRIPTION_EXPIRED')
    def test_uncertain_outcome_never_retries_or_claims_delivery(self):
        notice=self.expanded()[0];self.outcome=dict(outcome='Unknown');self.n.deliver(notice.name);self.n.deliver(notice.name)
        self.assertEqual(notice.state,'Unknown');self.assertIsNone(notice.accepted_on);self.assertEqual(len(self.calls),1)
    def test_crashed_sender_is_unknown_and_not_reenqueued(self):
        notice=self.expanded()[0];notice.state='Sending';notice.sending_on=self.e.tick-dt.timedelta(minutes=3)
        self.e.queue.clear();self.n.dispatch_due();self.assertEqual(notice.state,'Unknown');self.assertFalse(self.e.queue)
    def test_settings_employee_and_device_admin_controls_do_not_opt_in(self):
        self.http();self.n.disable();self.assertFalse(self.device.task_notifications_enabled)
        self.n.set_device_allowed(self.device.name,1);self.assertFalse(self.device.task_notifications_enabled)
        self.n.set_device_allowed(self.device.name,0)
        with self.assertRaises(PermissionError):self.n.enable(self.sub)
        self.e.f.session.user='ordinary'
        with self.assertRaises(PermissionError):self.n.set_device_allowed(self.device.name,1)
    def test_enable_is_idempotent_encrypted_and_rejects_endpoint_theft(self):
        self.http();self.device.push_endpoint_hash=None;self.n.enable(self.sub);generation=self.device.push_generation
        self.n.enable(self.sub);self.assertEqual(generation,self.device.push_generation);self.assertTrue(self.device.push_subscription.startswith('ENCRYPTED:'))
        other=self.pair('OTHER','OTHER-P');other.push_endpoint_hash=None
        self.e.cookies.clear();self.e.cookies.update(self.cookies);self.http()
        # This browser cannot steal an endpoint assigned to another active pair.
        other.push_endpoint_hash=model.digest(self.sub['endpoint']);self.device.push_endpoint_hash=None
        with self.assertRaises(PermissionError):self.n.enable(self.sub)
    def test_runtime_failure_or_enqueue_failure_never_rolls_back_task(self):
        self.e.f.enqueue=lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('queue offline'))
        event=self.capture();self.e.f.db.commit();self.assertEqual(event.state,'Pending');self.assertEqual(self.task.status,'Assigned')
        self.e.f.db.after_commit.add(lambda:self.n._queue_event(event.name))
        with patch.dict(self.e.f.db,{'get_value':lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('DB temporarily unavailable'))}):self.e.f.db.commit()
    def test_employee_allowance_changes_require_system_manager(self):
        profile=self.e.rows['CFG Kanban Operator Profile']['PROFILE']
        before=Row(profile,mobile_task_notifications=0)
        object.__setattr__(profile,'get_doc_before_save',lambda:before)
        access=load('services/mobile_access.py',dict(frappe=self.e.f,cint=self.e.util.cint))
        self.e.f.session.user='ordinary'
        with self.assertRaises(PermissionError):access['validate_profile'](profile)
        self.e.f.session.user='Administrator';access['validate_profile'](profile)
    def test_preferences_never_return_endpoint_subscription_or_private_key(self):
        self.http();result=self.n.preferences();text=json.dumps(result,default=str)
        self.assertTrue(result['allowed']);self.assertIn('public_key',result)
        for secret in ['push_subscription','endpoint','ENCRYPTED','private_key','fcm.googleapis.com']:self.assertNotIn(secret,text)
    def test_unique_race_uses_current_read_for_original_notice(self):
        self.worker();key='race-key';real=self.e.f.db.get_value;seen=[]
        def get(doctype,filters,field,**kw):
            if doctype==self.n.NOTICE and filters=={'notice_key':key}:
                seen.append(kw.get('for_update',False))
                return None if len(seen)==1 else 'RACE-WINNER'
            return real(doctype,filters,field,**kw)
        def insert(*a,**kw):
            self.e.add(self.n.NOTICE,'RACE-WINNER',notice_key=key)
            raise self.e.f.UniqueValidationError()
        with patch.dict(self.e.f.db,{'get_value':get}),patch.object(self.e.identity,'new',insert):
            value=self.n._insert(self.n.NOTICE,'notice_key',key,{})
        self.assertEqual(value.name,'RACE-WINNER');self.assertEqual(seen,[False,True])
    def test_rolled_back_event_is_not_queued_from_a_later_outer_commit(self):
        event=self.capture();del self.e.rows[self.n.EVENT][event.name]
        self.e.queue.clear();self.e.f.db.commit();self.assertFalse(self.e.queue)
    def test_failed_capture_rolls_back_only_its_savepoint(self):
        rollbacks=[];self.e.f.db.rollback=lambda **kw:rollbacks.append(kw)
        with patch.object(self.e.identity,'new',side_effect=RuntimeError('event unavailable')):self.n.capture_task(self.task)
        self.assertEqual(len(rollbacks),1);self.assertIn('save_point',rollbacks[0]);self.assertEqual(self.task.status,'Assigned')
    def test_disabled_site_still_retires_crashed_sender_and_audit_is_preserved(self):
        notice=self.expanded()[0];notice.state='Sending';notice.sending_on=self.e.tick-dt.timedelta(minutes=3)
        self.e.settings.allow_task_notifications=0;self.n.dispatch_due();self.assertEqual(notice.state,'Unknown')
        self.assertIn(notice.name,self.e.rows[self.n.NOTICE])
        self.assertNotIn('db.delete',(ROOT/'services/mobile_notifications.py').read_text())
    def test_settings_bounds_keep_invalid_expiry_out(self):
        for key,values in [('task_notification_expiry_minutes',[0,1441,5.5])]:
            old=self.e.settings.get(key)
            for value in values:
                self.e.settings[key]=value
                with self.assertRaises(ValueError):self.e.identity.validate_settings(self.e.settings)
            self.e.settings[key]=old
    def test_metadata_and_worker_targets_expose_no_native_role_or_task_write(self):
        for name in ['event','notice']:
            meta=json.loads((ROOT/f'cfg_kanban/doctype/cfg_kanban_mobile_task_{name}/cfg_kanban_mobile_task_{name}.json').read_text())
            self.assertEqual([p['role'] for p in meta['permissions']],['System Manager'])
        self.assertNotIn('notification_open',self.e.op['WRITE'])
        source=(ROOT/'services/mobile_notifications.py').read_text()
        self.assertNotIn('set_value(TASK',source);self.assertNotIn('task.save',source);self.assertNotIn('post_stock',source)

if __name__=='__main__':unittest.main()
