"""Paired Employee Assignment uses the same locked custody transitions and identity."""
import datetime as dt
import json
import unittest
from cfg_kanban.tests import test_mobile_custody as mobile_tests
from cfg_kanban.tests.test_custody import ValidationError


class MobileAssignmentTests(unittest.TestCase):
    setUp=mobile_tests.MobileCustodyTests.setUp
    actor_for=mobile_tests.MobileCustodyTests.actor_for
    company=mobile_tests.MobileCustodyTests.company
    invoke=mobile_tests.MobileCustodyTests.invoke
    context=mobile_tests.MobileCustodyTests.context
    perform=mobile_tests.MobileCustodyTests.perform

    def issue(self,**overrides):
        if 'PHONE' not in self.e.docs[self.e.custody.ITEM]:self.e.add_item('PHONE',card_type=self.e.model.ASSIGNMENT)
        values=dict(recipient='Aina',review_on=str(self.e.now+dt.timedelta(days=30)),condition_note='Good; charger supplied')
        values.update(overrides)
        return self.perform('issue_assignment',values,actor=self.actor_for('Farah'),item='PHONE',request='ASSIGN-ISSUE-000001')

    def accept(self,**overrides):
        values=dict(item_scan=self.e.docs[self.e.custody.ITEM]['PHONE'].qr_payload,physical_verified=True);values.update(overrides)
        return self.perform('accept_assignment',values,item='PHONE',request='ASSIGN-ACCEPT-00001')

    def test_paired_issue_reserves_item_then_recipient_accepts_same_native_loan(self):
        first,_=self.issue()
        inbox=self.invoke('custody_list',dict(company='C1',mode='Assignments Awaiting Me'))
        self.assertEqual(inbox['assignment_count'],1)
        self.assertEqual(first['current']['loan']['holder'],'Farah')
        accepted,args=self.accept()
        self.assertEqual(first['receipt']['loan'],accepted['receipt']['loan'])
        self.assertEqual(accepted['current']['loan']['holder'],'Aina')
        self.assertNotIn('item_scan',args['values']);self.assertNotIn('CFG:CUSTODY:ITEM:',json.dumps(args))
        self.assertEqual(self.e.frappe.session.user,'Guest')
        self.assertEqual(len(self.invoke('custody_list',dict(company='C1',mode='My Assigned Items'))['rows']),1)

    def test_acceptance_requires_scan_physical_receipt_and_non_forgeable_worker_marker(self):
        self.issue()
        with self.assertRaises(ValidationError):self.accept(item_scan='WRONG')
        with self.assertRaises(ValidationError):self.accept(physical_verified=False)
        current=self.context(item='PHONE')
        args=dict(company='C1',item_name='PHONE',action='accept_assignment',expected_revision=current['state_revision'],expected_loan=current['loan']['name'],values=dict(physical_verified=True),verified_item_scan=current['state_revision'])
        with self.assertRaises(PermissionError):self.adapter.authorize(self.actor,'custody_perform',args)
        self.assertEqual(self.context(item='PHONE')['loan']['holder'],'Farah')

    def test_read_only_or_revoked_native_company_scope_cannot_accept(self):
        self.issue();self.actor['profile'].mobile_access[0].operate_enabled=0
        self.assertFalse(self.context(item='PHONE')['actions']['accept_assignment'])
        with self.assertRaises(PermissionError):self.accept()
        self.actor['profile'].mobile_access[0].operate_enabled=1;self.native_companies['mobile-worker']=['C2']
        with self.assertRaises(PermissionError):self.context(item='PHONE')

    def test_rejection_is_not_a_return_and_custodian_must_recover_the_object(self):
        self.issue();self.perform('reject_assignment',dict(reason='Wrong handset'),item='PHONE',request='ASSIGN-REJECT-00001')
        current=self.context(item='PHONE');self.assertEqual(current['availability'],self.e.model.ASSIGNMENT_RECOVERY)
        self.assertFalse(current['actions']['clear_assignment'])
        result,_=self.perform('clear_assignment',dict(reason='Never handed out',condition_note='Good',physical_verified=True,unaccepted_disposition='Never Handed Out'),actor=self.actor_for('Farah'),item='PHONE',request='ASSIGN-CLEAR-000001')
        self.assertEqual(result['current']['availability'],'Available')
        self.assertEqual(result['receipt']['assignment_decision'],'Rejected')

    def test_old_device_receipt_rebuilds_without_reaccepting_or_leaking_next_recipient(self):
        first,_=self.issue();accepted,args=self.accept()
        self.perform('receive_assignment',dict(condition_note='Good',physical_verified=True),actor=self.actor_for('Farah'),item='PHONE',request='ASSIGN-RECEIVE-0001')
        self.perform('issue_assignment',dict(recipient='Kumar',review_on=str(self.e.now+dt.timedelta(days=90)),condition_note='Good'),actor=self.actor_for('Farah'),item='PHONE',request='ASSIGN-ISSUE-000002')
        before=len(self.e.docs[self.e.custody.EVENT])
        result=self.adapter.current_result(self.actor,'custody_perform',args,self.adapter.request_key(self.actor,'ASSIGN-ACCEPT-00001'))
        self.assertEqual(first['receipt']['loan'],result['receipt']['loan']);self.assertEqual(result['receipt'],accepted['receipt'])
        self.assertIsNone(result['current']['loan']);self.assertNotIn('recipient',result['current']['assignment'])
        self.assertEqual(before,len(self.e.docs[self.e.custody.EVENT]))

    def test_mobile_can_request_return_and_receiver_retains_condition_audit(self):
        self.issue();self.accept()
        self.perform('request_assignment_return',dict(reason='End of employment'),item='PHONE',request='ASSIGN-REQUEST-0001')
        self.assertEqual(self.context(item='PHONE')['loan']['holder'],'Aina')
        result,_=self.perform('receive_assignment',dict(condition_note='Working; charger returned',physical_verified=True,handed_in_by='Aina'),actor=self.actor_for('Farah'),item='PHONE',request='ASSIGN-RECEIVE-0001')
        self.assertEqual(result['receipt']['loan_status'],'Returned')
        self.assertEqual(result['current']['availability'],'Available')


if __name__=='__main__':unittest.main()
