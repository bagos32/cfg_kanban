"""Paired custody over real custody transitions with isolated native/queue doubles.

Actual device cookies, SQL races, camera and ERP deployment remain site checks.
"""
import contextlib
import contextvars
import copy
import json
import sys
import types
import unittest
from unittest.mock import patch
from cfg_kanban.services.permission_bridge_model import fingerprint
from cfg_kanban.tests.test_custody import Environment, Row, ValidationError, load


class MobileCustodyTests(unittest.TestCase):
    def setUp(self):
        self.e=Environment();self.e.frappe.session.user='Guest';self.employee='Aina'
        self.native_companies={'Guest':['not-this-company'],'mobile-worker':[]}
        self.e.frappe.permissions.get_user_permissions=lambda user:{'Company':self.native_companies[user]}
        self.e.frappe.permissions.get_allowed_docs_for_doctype=lambda restrictions,doctype:restrictions
        self.channel=load('services/mobile_access.py',dict(frappe=self.e.frappe,cint=lambda n:int(n or 0)))
        for profile in self.e.docs['CFG Kanban Operator Profile'].values():
            profile.mobile_enabled=1;profile.mobile_access=[Row(company='C1',panel='My Tasks',view_enabled=1,operate_enabled=1)]
        self.mobile=types.ModuleType('cfg_kanban.services.mobile_operations')
        self.mobile._company=lambda actor,company:self.company(actor,company)
        self.mobile.panels=lambda actor,company=None:['My Tasks'] if actor['settings'].allow_tasks and self.channel.grant(actor['profile'],company or 'C1','My Tasks') else []
        self.identity=types.ModuleType('cfg_kanban.services.mobile_identity');self.identity.JOB='CFG Kanban Mobile Operation'
        self.identity.ACTOR=contextvars.ContextVar('test_mobile_custody_actor',default=None)
        authority=types.ModuleType('cfg_kanban.services.authority');authority.resolve_authorities=lambda *a,**kw:dict(roles=[])
        scans=types.ModuleType('cfg_kanban.services.doctype_action_runs');scans._scan_identity=lambda raw:raw
        password=types.ModuleType('frappe.utils.password');password.decrypt=lambda raw:raw
        modules={self.mobile.__name__:self.mobile,self.identity.__name__:self.identity,authority.__name__:authority,scans.__name__:scans,password.__name__:password}
        patcher=patch.dict(sys.modules,modules);patcher.start();self.addCleanup(patcher.stop)
        import cfg_kanban.services as package
        p=patch.object(package,'mobile_operations',self.mobile,create=True);p.start();self.addCleanup(p.stop)
        self.adapter=load('services/mobile_custody.py',dict(frappe=self.e.frappe,custody=self.e.custody,access=self.e.access,mobile_access=self.channel,fingerprint=fingerprint))
        self.e.custody.require_operator=lambda token=None,**kw:self.e.operator(self.employee)
        self.actor=self.actor_for('Aina')
        self.addCleanup(self.e.db.commit)

    def actor_for(self,employee,device='PHONE-A'):
        return dict(profile=self.e.get_doc('CFG Kanban Operator Profile',employee),session=Row(name='SESSION-'+employee,terminal_user='mobile-worker'),
                    device=Row(name=device),companies=['C1'],settings=Row(allow_tasks=1))

    def company(self,actor,company):
        if company not in actor['companies'] or not actor['profile'].active:raise PermissionError('Pairing Company denied')

    def invoke(self,operation,args,request='MOBILE-REQUEST-00001',actor=None):
        actor=actor or self.actor
        self.employee=actor['profile'].employee
        mark=self.identity.ACTOR.set(actor)
        try:
            with self.e.access.company_permissions('mobile-worker'):
                result=self.adapter.invoke(actor,operation,args,self.adapter.request_key(actor,request))
            self.e.db.commit();return result
        except Exception:
            self.e.db.rollback();raise
        finally:
            self.identity.ACTOR.reset(mark)

    def context(self,actor=None,item='KEY'):
        return self.invoke('custody_context',dict(company='C1',item_name=item),actor=actor)

    def perform(self,action,values=None,actor=None,request='MOBILE-REQUEST-00001',item='KEY',basis=None):
        actor=actor or self.actor;current=basis or self.context(actor,item)
        args=dict(company='C1',item_name=item,action=action,expected_revision=current['state_revision'],
                  expected_loan=current['loan']['name'] if current['loan'] else '',values=values or {})
        self.adapter.authorize(actor,'custody_perform',args)
        return self.invoke('custody_perform',args,request,actor),args

    def test_paired_borrower_uses_same_loan_and_terminal_can_receive_it(self):
        before=self.context();self.assertEqual(before['availability'],'Available')
        result,_=self.perform('take')
        self.assertEqual(result['current']['loan']['holder'],'Aina')
        self.employee='Farah'
        self.perform('return',actor=self.actor_for('Farah'),request='RETURN-REQUEST-00001')
        self.assertEqual(self.context()['availability'],'Available')
        self.assertEqual(self.e.frappe.session.user,'Guest')

    def test_custodian_issue_to_other_person_and_borrower_cannot_impersonate(self):
        with self.assertRaises(PermissionError):self.perform('take',{'borrower':'Kumar'})
        issued,_=self.perform('take',{'borrower':'Kumar'},actor=self.actor_for('Farah'))
        self.assertEqual((issued['current']['loan']['holder'],issued['current']['loan']['issued_by']),('Kumar','Farah'))
        with self.assertRaises(PermissionError):self.perform('return',actor=self.actor_for('Aina'),request='WRONG-RETURN-000001',basis=issued['current'])

    def test_mobile_and_shared_terminal_compete_for_one_active_item(self):
        stale=self.context()
        self.e.frappe.session.user='mobile-worker'
        self.e.perform('Kumar','take')
        self.e.frappe.session.user='Guest'
        with self.assertRaisesRegex(ValidationError,'changed since'):
            self.perform('take',basis=stale)
        self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),1)

    def test_read_only_my_tasks_masks_actions_and_rejects_people_and_write(self):
        self.actor['profile'].mobile_access[0].operate_enabled=0
        row=self.context();self.assertFalse(any(row['actions'].values()));self.assertFalse(row['can_issue'])
        with self.assertRaises(PermissionError):self.perform('take')
        with self.assertRaises(PermissionError):self.invoke('custody_people',dict(company='C1',item_name='KEY',purpose='borrower'))

    def test_company_panel_and_feature_revocation_apply_on_every_result_read(self):
        for actor in (self.actor_for('Outsider'),self.actor_for('OtherCompany')):
            with self.assertRaises(PermissionError):self.context(actor)
        for change in ('view','mobile','site','custody','company'):
            actor=self.actor_for('Aina')
            if change=='view':actor['profile'].mobile_access[0].view_enabled=0
            if change=='mobile':actor['profile'].mobile_enabled=0
            if change=='site':actor['settings'].allow_tasks=0
            if change=='custody':self.e.settings['enable_take_return']=0
            if change=='company':actor['companies']=[]
            with self.assertRaises(PermissionError):self.context(actor)
            self.e.settings['enable_take_return']=1

    def test_private_terminal_company_permissions_never_come_from_guest(self):
        self.assertEqual(self.context()['company'],'C1')
        self.native_companies['mobile-worker']=['C2']
        with self.assertRaises(PermissionError):self.context()
        self.assertIsNone(self.e.access.COMPANY_USER.get())
        self.assertEqual(self.e.frappe.session.user,'Guest')

    def test_qr_is_resolved_to_native_reference_before_job_storage(self):
        scan=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        args=dict(company='C1',scan_value=scan)
        self.adapter.authorize(self.actor,'custody_context',args)
        self.assertEqual(args,dict(company='C1',item_name='KEY'))
        self.assertNotIn(scan,json.dumps(args))

    def test_request_identity_is_device_bound_and_replay_does_not_close_new_loan(self):
        first,take=self.perform('take');same=self.invoke('custody_perform',take)
        self.assertTrue(same['replayed'])
        farah=self.actor_for('Farah')
        old,returned=self.perform('return',actor=farah,request='RETURN-REQUEST-00001')
        second,_=self.perform('take',actor=self.actor_for('Kumar'),request='NEXT-REQUEST-000001')
        replay=self.invoke('custody_perform',returned,'RETURN-REQUEST-00001',farah)
        self.assertEqual(replay['receipt']['loan'],first['receipt']['loan'])
        self.assertEqual(replay['current']['loan']['name'],second['receipt']['loan'])
        self.assertNotEqual(self.adapter.request_key(self.actor,'MOBILE-REQUEST-00001'),self.adapter.request_key(self.actor_for('Aina','PHONE-B'),'MOBILE-REQUEST-00001'))

    def test_receipt_rebuilds_after_cache_expiry_without_posting(self):
        first,args=self.perform('take')
        count=len(self.e.docs[self.e.custody.EVENT])
        with self.e.access.company_permissions('mobile-worker'):
            result=self.adapter.current_result(self.actor,'custody_perform',args,self.adapter.request_key(self.actor,'MOBILE-REQUEST-00001'))
        self.assertEqual(first['receipt'],result['receipt']);self.assertEqual(len(self.e.docs[self.e.custody.EVENT]),count)
        other=self.actor_for('Aina','PHONE-B')
        value=self.invoke('custody_receipt',dict(company='C1',item_name='KEY',mobile_request_id='MOBILE-REQUEST-00001'),actor=other)
        self.assertEqual(value['state'],'Not Recorded')

    def test_current_projection_revokes_roster_and_loan_details_after_scope_change(self):
        self.perform('take');self.actor['profile'].responsibilities=[]
        with self.assertRaises(PermissionError):self.context()
        self.e.docs['CFG Kanban Responsibility']['Borrowers'].active=0
        self.actor=self.actor_for('Aina')
        with self.assertRaises(PermissionError):self.context()

    def test_self_service_location_scans_are_normalized_but_still_native_gated(self):
        self.e.add_item('RADIO',return_policy='Self-service Return',require_home_scan=1,home_location_card='HOME')
        self.perform('take',item='RADIO')
        with self.assertRaises(ValidationError):self.perform('return',{'location_scan':'WRONG'},request='RETURN-REQUEST-00001',item='RADIO')
        result,args=self.perform('return',{'location_scan':'Office-QR'},request='RETURN-REQUEST-00001',item='RADIO')
        self.assertEqual(args['values']['location_scan'],'HOME');self.assertEqual(result['receipt']['loan_status'],'Returned')

    def test_recovery_uses_same_supervisor_and_explicit_receive_authority(self):
        self.perform('take');lim=self.actor_for('Lim')
        self.perform('lost',{'reason':'Missing'},actor=lim,request='HOLD-REQUEST-000001')
        with self.assertRaises(PermissionError):self.perform('recover',{'reason':'Found','physical_verified':1,'loan_disposition':'Confirm Physical Return'},actor=lim,request='RECOVER-REQUEST-0001')
        result,_=self.perform('recover',{'reason':'Found with owner','physical_verified':1,'loan_disposition':'Keep Current Loan'},actor=lim,request='RECOVER-REQUEST-0002')
        self.assertEqual(result['current']['availability'],'On Loan')

    def test_mobile_rejects_actor_tokens_setup_fields_and_unreleased_workflows(self):
        for extra in ({'employee':'Farah'},{'operator_session_token':'not-accepted'},{'method':'frappe.client.get'},{'doctype':self.e.custody.ITEM}):
            with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'custody_context',dict(company='C1',item_name='KEY',**extra))
        for action,values in (('handover',{}),('take',{'card_type':'Shift Handover'})):
            with self.assertRaises((PermissionError,ValidationError)):self.perform(action,values)
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'custody_print',dict(company='C1',item_name='KEY'))
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'custody_perform',dict(company='C1',item_name='KEY',action='take',expected_revision=1,expected_loan=[]))

    def test_recent_requests_return_only_own_device_and_scoped_safe_fields(self):
        args=dict(company='C1',item_name='KEY',action='take')
        for device,name in (('PHONE-A','M1'),('PHONE-B','M2')):
            self.e.add(self.identity.JOB,name,device=device,employee='Aina',company='C1',operation='custody_perform',state='Completed',requested_on=self.e.now,encrypted_request=json.dumps(args))
        rows=self.invoke('custody_requests',dict(company='C1'))
        self.assertEqual([r['name']for r in rows],['M1'])
        self.assertFalse(any('encrypted_request' in r or 'request_key' in r for r in rows))
        self.actor['profile'].responsibilities=[]
        self.assertEqual(self.invoke('custody_requests',dict(company='C1')),[])


class MobileCustodyHandoverTests(unittest.TestCase):
    setUp=MobileCustodyTests.setUp
    actor_for=MobileCustodyTests.actor_for
    company=MobileCustodyTests.company
    invoke=MobileCustodyTests.invoke
    context=MobileCustodyTests.context
    perform=MobileCustodyTests.perform

    def propose(self):
        self.e.docs[self.e.custody.ITEM]['KEY'].allow_shift_handover=1
        self.perform('take')
        value,_=self.perform('propose_handover',dict(recipient='Kumar',condition_note='Checked battery'),request='PROPOSE-REQUEST-001')
        return value['current']['handover']['name']

    def test_recipient_scans_and_accepts_same_loan_without_storing_qr(self):
        name=self.propose();old=self.context()['loan'];qr=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        result,args=self.perform('accept_handover',dict(handover_request=name,item_scan=qr,physical_verified=1),
            actor=self.actor_for('Kumar'),request='ACCEPT-REQUEST-0001')
        self.assertNotIn(qr,json.dumps(args));self.assertNotIn('item_scan',args['values'])
        self.assertEqual(args['verified_item_scan'],result['current']['state_revision']-1)
        self.assertEqual(result['current']['loan']['holder'],'Kumar')
        for field in ('name','issued_by','issued_on','due_on','initial_due_on'):
            self.assertEqual(result['current']['loan'][field],old[field])
        self.assertEqual(result['receipt']['handover_status'],'Accepted')

    def test_client_cannot_forge_worker_marker_or_supply_wrong_item_scan(self):
        name=self.propose();basis=self.context(self.actor_for('Kumar'))
        args=dict(company='C1',item_name='KEY',action='accept_handover',expected_revision=basis['state_revision'],
            expected_loan=basis['loan']['name'],values=dict(handover_request=name,physical_verified=True))
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor_for('Kumar'),'custody_perform',dict(args,verified_item_scan=basis['state_revision']))
        with self.assertRaises(ValidationError):self.adapter.authorize(self.actor_for('Kumar'),'custody_perform',dict(args,values=dict(args['values'],item_scan='WRONG')))
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor_for('Kumar'),'custody_perform',dict(args,verified_item_scan=True),from_storage=True)
        with self.assertRaises(PermissionError):
            with self.e.handover.mobile_scan('KEY',basis['state_revision'],name):pass
        self.assertEqual(self.context()['loan']['holder'],'Aina')

    def test_pending_inbox_is_scoped_and_only_recipient_can_accept(self):
        name=self.propose();kumar=self.actor_for('Kumar')
        result=self.invoke('custody_list',dict(company='C1',mode='Incoming Handovers'),actor=kumar)
        self.assertEqual(result['incoming_count'],1);self.assertEqual(result['rows'][0]['handover']['name'],name)
        qr=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        with self.assertRaises(PermissionError):self.perform('accept_handover',dict(handover_request=name,item_scan=qr,physical_verified=True),request='WRONG-ACCEPT-00001')
        kumar['profile'].mobile_access[0].operate_enabled=0
        self.assertFalse(self.context(kumar)['actions']['accept_handover'])
        with self.assertRaises(PermissionError):self.perform('accept_handover',dict(handover_request=name,item_scan=qr,physical_verified=True),actor=kumar,request='READONLY-ACCEPT-001')

    def test_original_acceptance_receipt_rebuilds_after_holder_changes_again(self):
        name=self.propose();kumar=self.actor_for('Kumar');qr=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        first,args=self.perform('accept_handover',dict(handover_request=name,item_scan=qr,physical_verified=True),actor=kumar,request='ACCEPT-REQUEST-0001')
        proposal,_=self.perform('propose_handover',dict(recipient='Aina'),actor=kumar,request='PROPOSE-REQUEST-002')
        self.perform('accept_handover',dict(handover_request=proposal['current']['handover']['name'],item_scan=qr,physical_verified=True),request='ACCEPT-REQUEST-0002')
        before=len(self.e.docs[self.e.custody.EVENT])
        result=self.adapter.current_result(kumar,'custody_perform',args,self.adapter.request_key(kumar,'ACCEPT-REQUEST-0001'))
        self.assertEqual(result['receipt'],first['receipt']);self.assertEqual(result['receipt']['holder'],'Kumar')
        self.assertIsNone(result['current']['loan']);self.assertEqual(before,len(self.e.docs[self.e.custody.EVENT]))

    def test_queued_acceptance_is_denied_after_cancel_or_company_revocation(self):
        name=self.propose();kumar=self.actor_for('Kumar');qr=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        basis=self.context(kumar)
        args=dict(company='C1',item_name='KEY',action='accept_handover',expected_revision=basis['state_revision'],expected_loan=basis['loan']['name'],values=dict(handover_request=name,item_scan=qr,physical_verified=True))
        self.adapter.authorize(kumar,'custody_perform',args)
        self.perform('cancel_handover',dict(handover_request=name,reason='Shift cancelled'),request='CANCEL-REQUEST-001')
        with self.assertRaisesRegex(ValidationError,'changed since'):self.invoke('custody_perform',args,'ACCEPT-REQUEST-0001',kumar)
        self.native_companies['mobile-worker']=['C2']
        with self.assertRaises(PermissionError):self.invoke('custody_perform',args,'ACCEPT-REQUEST-0001',kumar)


class MobileCustodyRPCTests(unittest.TestCase):
    def setUp(self):
        from cfg_kanban.tests.test_mobile_phase1 import Env
        self.e=Env();self.addCleanup(self.e.close);self.device=self.e.pair();self.calls=[]
        self.adapter=types.ModuleType('cfg_kanban.services.mobile_custody')
        def authorize(actor,operation,args,**kwargs):
            if args.get('company') not in self.e.identity._companies(actor['device']):raise PermissionError('Wrong paired Company')
            if args.get('scan_value'):
                args.pop('scan_value');args['item_name']='KEY'
            return args['company']
        def result(actor,operation,args,nonce=None):
            self.calls.append((operation,copy.deepcopy(args),nonce))
            return dict(current=dict(availability='On Loan'),receipt=dict(loan='ONE-LOAN',action='take'),fresh=True)
        def invoke(actor,operation,args,nonce):
            self.assertEqual(self.e.f.session.user,'mobile-worker')
            self.assertIs(self.e.identity.ACTOR.get(),actor)
            return result(actor,operation,args,nonce)
        self.adapter.authorize=authorize;self.adapter.current_result=result;self.adapter.invoke=invoke
        password=types.ModuleType('frappe.utils.password');password.encrypt=lambda raw:raw;password.decrypt=lambda raw:raw
        p=patch.dict(sys.modules,{self.adapter.__name__:self.adapter,password.__name__:password});p.start();self.addCleanup(p.stop)
        self.e.f.db.get_single_value=lambda dt,field:1

    def submit(self,operation='custody_perform',**args):
        return self.e.op['submit'](operation,dict(company='A',item_name='KEY',**args),'MOBILE-UNIQUE-REQUEST-0001')

    def test_fixed_queue_sanitizes_qr_and_never_sets_http_user(self):
        receipt=self.submit('custody_context',scan_value='CFG:CUSTODY:ITEM:opaque')
        job=self.e.rows[self.e.identity.JOB][receipt['job']]
        self.assertNotIn('CFG:CUSTODY',job.encrypted_request)
        self.assertEqual(json.loads(job.encrypted_request),dict(company='A',item_name='KEY'))
        self.assertEqual(self.e.f.session.user,'Administrator')
        self.assertEqual(len(self.e.queue),1)

    def test_worker_uses_private_actor_and_completed_receipts_rebuild_without_cache(self):
        queued=self.submit();self.e.f.local.request=None
        self.assertEqual(self.e.op['execute'](queued['job'])['state'],'Completed')
        row=self.e.rows[self.e.identity.JOB][queued['job']]
        self.assertEqual(self.calls[-1][2],row.request_key)
        self.e.cache_rows.clear()
        self.e.f.local.request=Row(method='POST',headers={'Origin':'https://test.invalid','X-CFG-Mobile':'1'},cookies=self.e.cookies)
        result=self.e.op['receipt'](row.name)
        self.assertTrue(result['value']['fresh']);self.assertNotIn('expired',result)
        self.assertEqual(result['value']['receipt']['loan'],'ONE-LOAN')
        self.assertEqual(self.e.f.session.user,'Administrator')
        self.assertIsNone(self.e.identity.ACTOR.get())

    def test_cached_result_is_not_returned_after_device_or_panel_revocation(self):
        queued=self.submit();row=self.e.rows[self.e.identity.JOB][queued['job']];row.state='Completed'
        self.e.cache_rows['cfg-mobile-result:'+row.name]={'STALE-PRIVATE-HOLDER':'Must not be returned'}
        self.e.settings.allow_tasks=0
        with self.assertRaises(PermissionError):self.e.op['receipt'](row.name)
        self.assertEqual(self.calls,[])
        self.e.settings.allow_tasks=1;self.device.state='Revoked'
        with self.assertRaises(PermissionError):self.e.op['receipt'](row.name)
        self.assertEqual(self.calls,[])

    def test_revoked_device_is_denied_before_private_worker_invocation(self):
        queued=self.submit();self.device.state='Revoked';self.e.f.local.request=None
        result=self.e.op['execute'](queued['job'])
        self.assertEqual(result['state'],'Denied');self.assertEqual(self.calls,[])

    def test_only_fixed_operations_and_server_owned_identity_are_accepted(self):
        for operation,args in (('custody_setup',{}),('custody_perform',{'operator_session_token':'forged'}),('custody_context',{'employee':'OTHER'})):
            with self.assertRaises(PermissionError):self.e.op['submit'](operation,dict(company='A',item_name='KEY',**args),'MOBILE-UNIQUE-REQUEST-0002')

    def test_bootstrap_advertises_custody_only_for_enabled_my_tasks_company(self):
        operations=types.ModuleType('cfg_kanban.services.mobile_operations');operations.__dict__.update(self.e.op)
        adhoc=types.ModuleType('cfg_kanban.services.mobile_adhoc');adhoc.can_launch=lambda *a:False
        with patch.dict(sys.modules,{operations.__name__:operations,adhoc.__name__:adhoc}):
            self.assertEqual(self.e.identity.bootstrap()['take_return_by_company'],{'A':True})
            self.e.f.db.get_single_value=lambda dt,field:0 if field=='enable_take_return'else 1
            self.assertEqual(self.e.identity.bootstrap()['take_return_by_company'],{'A':False})
            self.e.f.db.get_single_value=lambda *a:1
            self.e.rows['CFG Kanban Operator Profile']['PROFILE'].mobile_access[0].view_enabled=0
            self.assertEqual(self.e.identity.bootstrap()['take_return_by_company'],{'A':False})


if __name__=='__main__':unittest.main()
