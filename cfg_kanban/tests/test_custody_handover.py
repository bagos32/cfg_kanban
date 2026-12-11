"""Exact-loan recipient handover, rollback and competing sessions; no live ERP writes."""
import copy
import datetime as dt
import json
import sys
import threading
import types
import unittest
from unittest.mock import patch
from cfg_kanban.tests.test_custody import Environment, Row, ValidationError


class CustodyHandoverTests(unittest.TestCase):
    def setUp(self):
        self.e=Environment();self.e.docs[self.e.custody.ITEM]['KEY'].allow_shift_handover=1
        authority=types.ModuleType('cfg_kanban.services.authority');authority.resolve_authorities=lambda *a,**kw:dict(roles=[])
        p=patch.dict(sys.modules,{authority.__name__:authority});p.start();self.addCleanup(p.stop)
        self.addCleanup(self.e.db.commit)
        self.e.add('Employee','Mei',company='C1',status='Active',employee_name='Mei')
        self.e.add('CFG Kanban Operator Profile','Mei',employee='Mei',active=1,kanban_role='Operator',can_start=1,can_complete=1,
                   can_override=0,responsibilities=[Row(responsibility='Borrowers')])
        self.e.tokens['Mei']=Row(name='SESSION-Mei',employee='Mei',operator_profile='Mei',active=1,development_proxy=0)

    def context(self,employee='Aina',item='KEY'):
        return self.e.custody.context(employee,item_name=item)

    def propose(self,recipient='Kumar',employee='Aina',item='KEY'):
        current=self.e.docs[self.e.custody.ITEM][item]
        if not current.current_loan:self.e.perform(employee,'take',item=item)
        return self.e.perform(employee,'propose_handover',item=item,recipient=recipient,condition_note='Good condition',handover_reference='Shift B')

    def accept(self,employee='Kumar',item='KEY',**extra):
        row=self.context(employee,item)
        values=dict(handover_request=row['handover']['name'],item_scan=self.e.docs[self.e.custody.ITEM][item].qr_payload,physical_verified=True)
        values.update(extra)
        return self.e.perform(employee,'accept_handover',item=item,**values)

    def test_proposal_keeps_holder_and_exposes_only_named_incoming_details(self):
        result,_=self.propose()
        self.assertEqual(result['current']['loan']['holder'],'Aina')
        self.assertEqual(result['receipt']['handover_status'],'Pending')
        incoming=self.context('Kumar');self.assertEqual(incoming['loan']['holder_name'],'Aina')
        self.assertTrue(incoming['actions']['accept_handover']);self.assertFalse(incoming['own_loan'])
        other=self.context('Mei');self.assertIsNone(other['loan']);self.assertNotIn('to_name',other['handover'])
        self.assertFalse(other['actions']['accept_handover'])
        rows=self.e.custody.list_items('Kumar',mode='Incoming Handovers')
        self.assertEqual(rows['incoming_count'],1);self.assertEqual(len(rows['rows']),1)
        self.assertFalse(self.e.custody.list_items('Kumar')['rows'])

    def test_acceptance_updates_same_loan_and_keeps_issue_deadline_and_snapshot(self):
        self.propose();before=copy.deepcopy(self.e.docs[self.e.custody.LOAN][self.context()['loan']['name']])
        result,_=self.accept();loan=self.e.docs[self.e.custody.LOAN][before.name]
        self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),1)
        self.assertEqual((loan.holder,loan.borrower,loan.issued_by),('Kumar','Aina','Aina'))
        for field in ('issued_on','due_on','initial_due_on','policy_json','return_policy','open_item_key'):self.assertEqual(loan[field],before[field],field)
        self.assertIsNone(loan.pending_handover);self.assertEqual(result['receipt']['handover_status'],'Accepted')
        self.assertFalse(self.e.custody.list_items('Aina')['rows'])
        self.assertEqual(len(self.e.custody.list_items('Kumar')['rows']),1)
        event=self.e.docs[self.e.custody.EVENT][result['event']]
        self.assertEqual((event.actor,event.previous_holder,event.new_holder),('Kumar','Aina','Kumar'))
        self.assertEqual(event.operator_session,'SESSION-Kumar')

    def test_only_recipient_can_accept_even_supervisor_and_custodian_cannot(self):
        result,_=self.propose();name=result['receipt']['handover_request']
        self.e.docs[self.e.custody.ITEM]['KEY'].supervisor_can_receive=1
        for employee in ('Aina','Farah','Lim','Mei','Outsider'):
            with self.assertRaises(PermissionError):self.e.perform(employee,'accept_handover',handover_request=name,item_scan=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload,physical_verified=True)
        self.assertEqual(self.context()['loan']['holder'],'Aina')

    def test_accept_requires_current_item_qr_and_physical_confirmation(self):
        self.propose()
        for values in ({'item_scan':''},{'item_scan':'KEY'},{'item_scan':'CFG:CUSTODY:ITEM:'+'0'*32},{'physical_verified':False}):
            with self.assertRaises(ValidationError):self.accept(**values)
        self.e.user=self.e.frappe.session.user='Administrator'
        old=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        self.e.setup.replace_identity('KEY','Replace test label');self.e.db.commit()
        with self.assertRaises(ValidationError):self.accept(item_scan=old)
        self.accept();self.assertEqual(self.context('Kumar')['loan']['holder'],'Kumar')

    def test_inactive_unqualified_self_and_other_company_recipients_are_rejected(self):
        self.e.perform('Aina','take')
        for employee in ('Aina','Outsider','OtherCompany'):
            with self.assertRaises((PermissionError,ValidationError)):self.e.perform('Aina','propose_handover',recipient=employee)
        self.e.docs['CFG Kanban Operator Profile']['Kumar'].can_start=0
        with self.assertRaises(PermissionError):self.e.perform('Aina','propose_handover',recipient='Kumar')
        self.e.docs['CFG Kanban Operator Profile']['Kumar'].can_start=1
        self.e.docs['Employee']['Kumar'].status='Left'
        with self.assertRaises(PermissionError):self.e.perform('Aina','propose_handover',recipient='Kumar')
        self.assertFalse(self.e.docs.get(self.e.model.HANDOVER_DOC))

    def test_proposal_replay_and_competing_proposals_do_not_create_duplicate_requests(self):
        first,args=self.propose();second=self.e.replay(args)
        self.assertEqual(first['receipt'],second['receipt'])
        self.assertEqual(len(self.e.docs[self.e.model.HANDOVER_DOC]),1)
        with self.assertRaises(PermissionError):self.e.perform('Aina','propose_handover',recipient='Mei')

    def test_acceptance_replay_after_later_handover_cannot_move_holder_again(self):
        first,_=self.propose();accepted,args=self.accept()
        self.propose('Mei','Kumar');self.accept('Mei')
        replay=self.e.replay(args)
        self.assertEqual(replay['receipt']['holder'],'Kumar')
        self.assertEqual(self.e.docs[self.e.custody.LOAN][first['receipt']['loan']].holder,'Mei')
        self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),1)

    def test_rejection_and_sender_or_custodian_cancellation_keep_original_holder(self):
        for employee,action in (('Kumar','reject_handover'),('Aina','cancel_handover'),('Farah','cancel_handover'),('Lim','cancel_handover')):
            result,_=self.propose();name=result['receipt']['handover_request']
            with self.assertRaises(ValidationError):self.e.perform(employee,action,handover_request=name)
            self.e.perform(employee,action,handover_request=name,reason='Not handed over')
            self.assertEqual(self.context()['loan']['holder'],'Aina')
            self.assertIsNone(self.context()['handover'])
        self.assertEqual(len(self.e.docs[self.e.model.HANDOVER_DOC]),4)

    def test_pending_request_blocks_normal_return_until_explicit_resolution(self):
        result,_=self.propose()
        with self.assertRaises(PermissionError):self.e.perform('Aina','report_return')
        with self.assertRaises(PermissionError):self.e.perform('Farah','return')
        self.e.perform('Farah','cancel_handover',handover_request=result['receipt']['handover_request'],reason='Received physically at office instead')
        self.e.perform('Farah','return');self.assertEqual(self.context()['availability'],'Available')

    def test_expiry_read_is_non_mutating_and_explicit_expiry_keeps_holder(self):
        result,_=self.propose();name=result['receipt']['handover_request']
        self.e.now+=dt.timedelta(minutes=31)
        incoming=self.context('Kumar');self.assertTrue(incoming['handover']['expired']);self.assertFalse(incoming['actions']['accept_handover'])
        self.assertEqual(self.e.docs[self.e.model.HANDOVER_DOC][name].status,'Pending')
        with self.assertRaises(PermissionError):self.accept()
        self.e.perform('Kumar','expire_handover',handover_request=name)
        self.assertEqual(self.e.docs[self.e.model.HANDOVER_DOC][name].status,'Expired')
        self.assertEqual(self.context()['loan']['holder'],'Aina');self.assertIsNone(self.context()['handover'])

    def test_scheduler_expiry_is_audited_without_accepting_or_returning(self):
        first,_=self.propose();self.e.now+=dt.timedelta(minutes=31)
        self.e.add_item('SECOND',allow_shift_handover=1);self.propose(item='SECOND')
        self.e.handover.expire_due()
        self.assertEqual(self.e.docs[self.e.model.HANDOVER_DOC][first['receipt']['handover_request']].status,'Expired')
        self.assertEqual(self.context()['loan']['holder'],'Aina')
        self.assertIsNotNone(self.context(item='SECOND')['handover'])
        self.assertTrue(any(args[0]=='Custody Shift Handover Expired' and kw['system_generated'] for args,kw in self.e.audit))
        self.e.frappe.local.request=Row(method='POST')
        with self.assertRaises(PermissionError):self.e.handover.expire_due()

    def test_lost_hold_atomically_cancels_pending_transfer_without_releasing_loan(self):
        result,_=self.propose();name=result['receipt']['handover_request']
        self.e.perform('Lim','lost',reason='Missing during exchange')
        self.assertEqual(self.e.docs[self.e.model.HANDOVER_DOC][name].status,'Cancelled')
        self.assertEqual(self.context()['loan']['holder'],'Aina');self.assertEqual(self.context()['availability'],'Unavailable')
        events=[r for r in self.e.docs[self.e.custody.EVENT].values() if r.handover_request==name]
        self.assertTrue(any(r.event_type=='Shift Handover Cancelled' and r.operator_session=='SESSION-Lim' for r in events))

    def test_failure_during_proposal_or_acceptance_rolls_back_all_records(self):
        self.e.perform('Aina','take');self.e.fail_audit=True
        with self.assertRaises(RuntimeError):self.e.perform('Aina','propose_handover',recipient='Kumar')
        self.assertFalse(self.e.docs.get(self.e.model.HANDOVER_DOC));self.assertIsNone(self.context()['handover'])
        self.e.fail_audit=False;result,_=self.propose();self.e.fail_audit=True
        with self.assertRaises(RuntimeError):self.accept()
        self.assertEqual(self.context()['loan']['holder'],'Aina')
        self.assertEqual(self.e.docs[self.e.model.HANDOVER_DOC][result['receipt']['handover_request']].status,'Pending')

    def test_concurrent_accept_and_cancel_resolve_once(self):
        result,_=self.propose();basis=self.context('Kumar');barrier=threading.Barrier(2);outcomes=[]
        def work(employee,action,values):
            barrier.wait()
            try:
                self.e.perform(employee,action,expected={'expected_revision':basis['state_revision'],'expected_loan':basis['loan']['name']},**values)
                outcomes.append('done')
            except ValidationError:outcomes.append('stale')
        values=dict(handover_request=result['receipt']['handover_request'])
        threads=[threading.Thread(target=work,args=('Kumar','accept_handover',dict(values,item_scan=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload,physical_verified=True))),
                 threading.Thread(target=work,args=('Aina','cancel_handover',dict(values,reason='Not passed over')))]
        for t in threads:t.start()
        for t in threads:t.join(5);self.assertFalse(t.is_alive())
        self.assertEqual(sorted(outcomes),['done','stale'])
        request=self.e.docs[self.e.model.HANDOVER_DOC][values['handover_request']]
        self.assertIn(request.status,('Accepted','Cancelled'));self.assertEqual(self.context()['availability'],'On Loan')

    def test_concurrent_proposals_create_only_one_pending_request(self):
        self.e.perform('Aina','take');basis=self.context();barrier=threading.Barrier(2);outcomes=[]
        def work(recipient):
            barrier.wait()
            try:
                self.e.perform('Aina','propose_handover',expected={'expected_revision':basis['state_revision'],'expected_loan':basis['loan']['name']},recipient=recipient)
                outcomes.append('done')
            except ValidationError:outcomes.append('stale')
        threads=[threading.Thread(target=work,args=(name,)) for name in ('Kumar','Mei')]
        for thread in threads:thread.start()
        for thread in threads:thread.join(5);self.assertFalse(thread.is_alive())
        self.assertEqual(sorted(outcomes),['done','stale'])
        self.assertEqual(len(self.e.docs[self.e.model.HANDOVER_DOC]),1)

    def test_current_lock_reads_find_pending_request_after_waiting_on_item(self):
        result,args=self.propose();self.e.simulate_old_snapshot=True
        replay=self.e.replay(args);self.assertTrue(replay['replayed'])
        self.assertEqual(replay['current']['handover']['name'],result['receipt']['handover_request'])

    def test_receipt_readback_locks_current_pending_request_after_old_snapshot(self):
        result,args=self.propose();self.e.simulate_old_snapshot=True
        receipt=self.e.custody.receipt('KEY',args['request_token'],'Aina')
        self.assertEqual(receipt['receipt'],result['receipt'])
        self.assertEqual(receipt['current']['handover']['name'],result['receipt']['handover_request'])

    def test_revoked_recipient_and_native_company_scope_block_cached_pending(self):
        self.propose();self.e.docs['CFG Kanban Operator Profile']['Kumar'].responsibilities=[]
        with self.assertRaises(PermissionError):self.context('Kumar')
        self.e.docs['CFG Kanban Operator Profile']['Kumar'].responsibilities=[Row(responsibility='Borrowers')]
        self.e.frappe.permissions.get_allowed_docs_for_doctype=lambda restrictions,dt:['C2'] if dt==self.e.model.HANDOVER_DOC else []
        with self.assertRaises(PermissionError):self.context('Kumar')

    def test_history_preserves_past_parties_without_future_unrelated_events_or_qr(self):
        self.propose();self.accept();self.propose('Mei','Kumar');self.accept('Mei')
        rows=self.e.custody.history('KEY','Aina')
        self.assertTrue(any(r['event_type']=='Accept Handover' and r['holder_name']=='Kumar' for r in rows))
        self.assertFalse(any(r['event_type']=='Accept Handover' and r['holder_name']=='Mei' for r in rows))
        self.assertNotIn(self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload,json.dumps(rows,default=str))
        self.assertTrue(any(r['details'].get('condition_note')=='Good condition' for r in rows))

    def test_former_holder_events_do_not_inherit_future_return_personnel(self):
        self.propose();self.accept();self.e.perform('Farah','return',handed_in_by='Kumar')
        rows=self.e.custody.history('KEY','Aina')
        self.assertFalse(any(r['event_type']=='Confirm Return' for r in rows))
        self.assertFalse(any(r['accepted_by_name']=='Farah' or r['handed_in_name']=='Kumar' for r in rows))
        self.assertTrue(any(r['event_type']=='Accept Handover' and r['accepted_by_name']=='Kumar' for r in rows))

    def test_primary_type_and_opt_in_snapshot_preserve_legacy_loans(self):
        self.e.docs[self.e.custody.ITEM]['KEY'].allow_shift_handover=0
        self.e.perform('Aina','take');self.e.docs[self.e.custody.ITEM]['KEY'].allow_shift_handover=1
        self.assertFalse(self.context()['actions']['propose_handover'])
        self.e.perform('Farah','return');self.e.perform('Aina','take')
        self.assertTrue(self.context()['actions']['propose_handover'])
        self.e.add_item('SHIFT',card_type=self.e.model.HANDOVER)
        self.e.perform('Aina','take',item='SHIFT')
        self.assertTrue(self.context(item='SHIFT')['actions']['propose_handover'])


if __name__=='__main__':unittest.main()
