"""Named Employee issue, receipt, review and physical recovery on the existing Loan."""
import copy
import datetime as dt
import json
import sys
import threading
import types
import unittest
from unittest.mock import patch
from cfg_kanban.tests.test_custody import Environment, Row, ValidationError


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        self.e=Environment();self.addCleanup(self.e.db.commit)
        authority=types.ModuleType('cfg_kanban.services.authority');authority.resolve_authorities=lambda *a,**kw:dict(roles=[])
        p=patch.dict(sys.modules,{authority.__name__:authority});p.start();self.addCleanup(p.stop)
        self.e.add_item('PHONE',card_type=self.e.model.ASSIGNMENT)

    def context(self,employee='Farah'):
        return self.e.custody.context(employee,item_name='PHONE')

    def issue(self,employee='Aina',**values):
        args=dict(recipient=employee,review_on=str(self.e.now+dt.timedelta(days=30)),planned_return_on='',condition_note='Working; charger included')
        args.update(values)
        return self.e.perform('Farah','issue_assignment',item='PHONE',**args)

    def accept(self,employee='Aina',**values):
        args=dict(item_scan=self.e.docs[self.e.custody.ITEM]['PHONE'].qr_payload,physical_verified=True);args.update(values)
        return self.e.perform(employee,'accept_assignment',item='PHONE',**args)

    def test_custodian_issue_reserves_exact_item_and_only_target_has_pending_details(self):
        result,_=self.issue();loan=self.e.docs[self.e.custody.LOAN][result['receipt']['loan']]
        self.assertEqual((loan.status,loan.holder,loan.borrower),(self.e.model.ASSIGNMENT_PENDING,'Farah','Aina'))
        self.assertEqual(loan.assignment_decision,'Pending');self.assertEqual(loan.open_item_key,'PHONE')
        self.assertTrue(self.context('Aina')['actions']['accept_assignment']);self.assertIsNone(self.context('Kumar')['loan'])
        self.assertEqual(self.e.custody.list_items('Aina',mode='Assignments Awaiting Me')['assignment_count'],1)
        self.assertEqual(len(self.e.custody.list_items('Farah',mode='Active Assignments')['rows']),1)
        self.assertFalse(self.e.custody.list_items('Aina',mode='My Assigned Items')['rows'])
        with self.assertRaises(PermissionError):self.issue('Kumar')
        for action in ('take','report_return','return','correct_due'):
            with self.assertRaises(PermissionError):self.e.perform('Farah',action,item='PHONE',**({'reason':'Wrong flow'} if action=='correct_due' else {}))

    def test_only_custodian_can_issue_to_eligible_active_recipient(self):
        for actor in ('Aina','Kumar','Lim','Outsider','OtherCompany'):
            with self.assertRaises(PermissionError):self.e.perform(actor,'issue_assignment',item='PHONE',recipient='Aina',review_on=str(self.e.now+dt.timedelta(days=30)),condition_note='Good')
        for recipient in ('Outsider','OtherCompany','missing'):
            with self.assertRaises(PermissionError):self.issue(recipient)
        self.e.docs['CFG Kanban Operator Profile']['Aina'].can_start=0
        with self.assertRaises(PermissionError):self.issue()
        self.assertFalse(self.e.docs.get(self.e.custody.LOAN))

    def test_issue_requires_condition_and_future_review_and_optional_return(self):
        for values in (dict(condition_note=''),dict(review_on=''),dict(review_on='invalid'),dict(review_on=str(self.e.now)),dict(review_on='2027-01-01T10:00:00+08:00'),dict(planned_return_on=str(self.e.now-dt.timedelta(days=1)))):
            with self.assertRaises(ValidationError):self.issue(**values)
        result,_=self.issue();self.assertIsNone(result['current']['assignment']['assignment_planned_return_on'])
        self.assertIsNone(result['current']['due_on'])

    def test_recipient_accepts_same_loan_with_qr_and_physical_receipt(self):
        result,_=self.issue();before=copy.deepcopy(self.e.docs[self.e.custody.LOAN][result['receipt']['loan']])
        for actor in ('Farah','Kumar','Lim','OtherCompany'):
            with self.assertRaises(PermissionError):self.accept(actor)
        for values in (dict(item_scan=''),dict(item_scan='PHONE'),dict(physical_verified=False)):
            with self.assertRaises(ValidationError):self.accept(**values)
        accepted,_=self.accept();after=self.e.docs[self.e.custody.LOAN][before.name]
        self.assertEqual((after.status,after.holder,after.assignment_accepted_by),('Assigned','Aina','Aina'))
        self.assertEqual(after.assignment_decision,'Accepted')
        for field in ('name','borrower','issued_by','issued_on','assignment_review_on','assignment_initial_review_on','assignment_acceptance_due_on','policy_json'):
            self.assertEqual(after[field],before[field],field)
        self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),1)
        self.assertEqual(len(self.e.custody.list_items('Aina',mode='My Assigned Items')['rows']),1)
        self.assertFalse(self.e.custody.list_items('Aina',mode='My Open Loans')['rows'])
        self.assertEqual(accepted['receipt']['loan'],before.name)

    def test_rejected_issue_stays_reserved_until_physical_recovery(self):
        self.issue()
        with self.assertRaises(ValidationError):self.e.perform('Aina','reject_assignment',item='PHONE')
        self.e.perform('Aina','reject_assignment',item='PHONE',reason='Not the requested phone')
        self.assertEqual(self.context()['availability'],self.e.model.ASSIGNMENT_RECOVERY)
        with self.assertRaises(PermissionError):self.issue('Kumar')
        for values in (dict(physical_verified=False,unaccepted_disposition='Physically Received Back'),dict(physical_verified=True,unaccepted_disposition='')):
            with self.assertRaises(ValidationError):self.e.perform('Farah','clear_assignment',item='PHONE',reason='Back at desk',condition_note='Good',**values)
        with self.assertRaises(PermissionError):self.e.perform('Aina','clear_assignment',item='PHONE',reason='Cannot clear as recipient',condition_note='Good',physical_verified=True,unaccepted_disposition='Physically Received Back')
        receipt,_=self.e.perform('Farah','clear_assignment',item='PHONE',reason='Received back at desk',condition_note='Good',physical_verified=True,unaccepted_disposition='Physically Received Back')
        self.assertEqual(receipt['receipt']['assignment_decision'],'Rejected')
        self.assertEqual(self.context()['availability'],'Available');self.issue('Kumar')

    def test_pending_cancel_and_never_handed_out_recovery_are_audited(self):
        result,_=self.issue();loan=result['receipt']['loan']
        self.e.perform('Lim','cancel_assignment',item='PHONE',reason='Wrong employee selected')
        self.assertEqual(self.context()['loan']['holder'],'Farah')
        self.assertFalse(self.context('Aina')['actions']['accept_assignment'])
        self.e.perform('Farah','clear_assignment',item='PHONE',reason='Stayed in drawer',condition_note='Sealed',physical_verified=True,unaccepted_disposition='Never Handed Out')
        self.assertEqual(self.e.docs[self.e.custody.LOAN][loan].assignment_decision,'Cancelled')
        rows=self.e.custody.history('PHONE','Aina')
        self.assertTrue(any(row['event_type']=='Cancel Assignment Issue' for row in rows))
        self.assertTrue(any(row['details'].get('unaccepted_disposition')=='Never Handed Out' for row in rows))

    def test_expiry_blocks_acceptance_without_releasing_item_even_if_scheduler_delayed(self):
        self.issue();self.e.now+=dt.timedelta(days=2)
        before=len(self.e.docs[self.e.custody.EVENT]);c=self.context('Aina')
        self.assertTrue(c['assignment']['acceptance_expired']);self.assertFalse(c['actions']['accept_assignment'])
        self.assertEqual(before,len(self.e.docs[self.e.custody.EVENT]))
        with self.assertRaisesRegex(ValidationError,'issue expired'):self.accept()
        self.e.perform('Aina','expire_assignment',item='PHONE')
        self.assertEqual(self.context()['loan']['status'],self.e.model.ASSIGNMENT_RECOVERY)
        self.assertEqual(self.context()['loan']['holder'],'Farah')
        self.e.perform('Farah','clear_assignment',item='PHONE',reason='Never issued',condition_note='Good',physical_verified=True,unaccepted_disposition='Never Handed Out')
        self.assertEqual(self.context()['availability'],'Available')

    def test_scheduler_marks_recovery_and_system_audit_and_never_returns(self):
        result,_=self.issue();self.e.now+=dt.timedelta(days=2);self.e.assignment.expire_due()
        self.assertEqual(self.e.docs[self.e.custody.LOAN][result['receipt']['loan']].assignment_decision,'Expired')
        self.assertEqual(self.context()['availability'],self.e.model.ASSIGNMENT_RECOVERY)
        self.assertEqual(self.context()['loan']['holder'],'Farah')
        self.assertTrue(any(args[0]=='Custody Expire Assignment Issue' and kw['system_generated'] for args,kw in self.e.audit))
        self.e.frappe.local.request=Row(method='POST')
        with self.assertRaises(PermissionError):self.e.assignment.expire_due()

    def test_review_due_and_return_overdue_are_distinct_from_shared_loan_overdue(self):
        self.issue(planned_return_on=str(self.e.now+dt.timedelta(days=40)));self.accept();self.e.now+=dt.timedelta(days=31)
        value=self.context('Aina');self.assertTrue(value['assignment']['review_due']);self.assertFalse(value['assignment']['return_overdue']);self.assertFalse(value['overdue'])
        self.assertEqual(len(self.e.custody.list_items('Farah',mode='Review Due')['rows']),1)
        self.assertFalse(self.e.custody.list_items('Farah',mode='Overdue')['rows'])
        self.e.now+=dt.timedelta(days=10)
        self.assertTrue(self.context()['assignment']['return_overdue'])
        self.assertEqual(len(self.e.custody.list_items('Lim',mode='Return Overdue')['rows']),1)
        self.assertEqual(self.context()['loan']['status'],'Assigned')

    def test_record_review_and_date_correction_preserve_original_dates_and_actor(self):
        result,_=self.issue();self.accept();before=copy.deepcopy(self.e.docs[self.e.custody.LOAN][result['receipt']['loan']])
        self.e.now+=dt.timedelta(days=31)
        self.assertGreater(self.context()['assignment']['next_review_default_on'],self.e.now)
        self.e.perform('Farah','review_assignment',item='PHONE',reason='Checked screen and battery',review_on=str(self.e.now+dt.timedelta(days=30)))
        loan=self.e.docs[self.e.custody.LOAN][before.name]
        self.assertEqual(loan.assignment_last_review_by,'Farah');self.assertFalse(self.context()['assignment']['review_due'])
        with self.assertRaises(PermissionError):self.e.perform('Aina','review_assignment',item='PHONE',reason='Own review denied',review_on=str(self.e.now+dt.timedelta(days=30)))
        with self.assertRaises(PermissionError):self.e.perform('Farah','change_assignment_dates',item='PHONE',reason='Needs supervisor',review_on=str(self.e.now))
        self.e.perform('Lim','change_assignment_dates',item='PHONE',reason='Correct planned recall',review_on=str(self.e.now-dt.timedelta(days=1)),planned_return_on=str(self.e.now-dt.timedelta(hours=1)))
        loan=self.e.docs[self.e.custody.LOAN][before.name]
        self.assertEqual(loan.assignment_initial_review_on,before.assignment_initial_review_on)
        self.assertIsNone(loan.assignment_initial_return_on)
        self.assertTrue(self.context()['assignment']['review_due']);self.assertTrue(self.context()['assignment']['return_overdue'])
        self.assertTrue(any(r['details'].get('previous_review_on') for r in self.e.custody.history('PHONE','Farah')))

    def test_request_return_keeps_holder_until_custodian_physical_receipt(self):
        result,_=self.issue();self.accept()
        self.e.perform('Aina','request_assignment_return',item='PHONE',reason='Returning to office')
        self.assertEqual(self.context('Aina')['loan']['status'],'Return Requested')
        self.assertEqual(self.context()['loan']['holder'],'Aina')
        for actor in ('Aina','Kumar','Lim'):
            with self.assertRaises(PermissionError):self.e.perform(actor,'receive_assignment',item='PHONE',condition_note='Good',physical_verified=True)
        with self.assertRaises(ValidationError):self.e.perform('Farah','receive_assignment',item='PHONE',condition_note='Good',physical_verified=False)
        self.e.perform('Farah','receive_assignment',item='PHONE',condition_note='Good; charger returned',physical_verified=True,handed_in_by='Aina')
        loan=self.e.docs[self.e.custody.LOAN][result['receipt']['loan']]
        self.assertEqual((loan.status,loan.accepted_by,loan.handed_in_by),('Returned','Farah','Aina'))
        self.assertEqual(self.context()['availability'],'Available')
        self.assertEqual(loan.assignment_return_condition,'Good; charger returned')

    def test_shift_handover_preserves_assignment_review_and_return_policy(self):
        self.e.docs[self.e.custody.ITEM]['PHONE'].allow_shift_handover=1
        result,_=self.issue(planned_return_on=str(self.e.now+dt.timedelta(days=60)));self.accept()
        loan=copy.deepcopy(self.e.docs[self.e.custody.LOAN][result['receipt']['loan']])
        handover,_=self.e.perform('Aina','propose_handover',item='PHONE',recipient='Kumar')
        with self.assertRaises(PermissionError):self.e.perform('Farah','receive_assignment',item='PHONE',physical_verified=True,condition_note='Good')
        self.e.perform('Kumar','accept_handover',item='PHONE',handover_request=handover['receipt']['handover_request'],item_scan=self.e.docs[self.e.custody.ITEM]['PHONE'].qr_payload,physical_verified=True)
        after=self.e.docs[self.e.custody.LOAN][loan.name]
        self.assertEqual(after.holder,'Kumar');self.assertEqual(after.borrower,'Aina')
        for field in ('assignment_review_on','assignment_initial_review_on','assignment_planned_return_on','assignment_initial_return_on','policy_json','issued_on'):
            self.assertEqual(loan[field],after[field])
        self.assertFalse(self.e.custody.list_items('Aina',mode='My Assigned Items')['rows'])
        self.assertEqual(len(self.e.custody.list_items('Kumar',mode='My Assigned Items')['rows']),1)

    def test_open_issue_blocks_retirement_type_change_and_direct_loan_edits(self):
        self.issue();self.e.user=self.e.frappe.session.user='Administrator'
        for values in (dict(active=0),dict(card_type=self.e.model.TYPE)):
            item=self.e.get_doc(self.e.custody.ITEM,'PHONE');item.update(values)
            with self.assertRaises(ValidationError):self.e.setup.validate_item(item)
            self.e.db.commit()
        loan=self.e.get_doc(self.e.custody.LOAN,self.context()['loan']['name']);loan.holder='Kumar'
        with self.assertRaises(PermissionError):self.e.setup.guard_transaction(loan)

    def test_replay_and_stale_acceptance_do_not_touch_later_issue(self):
        issue,issued_args=self.issue();same=self.e.replay(issued_args);self.assertEqual(issue['receipt'],same['receipt'])
        accepted,args=self.accept();replay=self.e.replay(args);self.assertEqual(accepted['receipt'],replay['receipt'])
        self.e.perform('Farah','receive_assignment',item='PHONE',condition_note='Good',physical_verified=True)
        next_issue,_=self.issue('Kumar');again=self.e.replay(args)
        self.assertEqual(again['receipt']['loan'],issue['receipt']['loan']);self.assertIsNone(again['current']['loan'])
        self.assertEqual(self.e.docs[self.e.custody.LOAN][next_issue['receipt']['loan']].holder,'Farah')

    def test_audit_failure_rolls_back_issue_acceptance_and_physical_release(self):
        self.e.fail_audit=True
        with self.assertRaises(RuntimeError):self.issue()
        self.assertFalse(self.e.docs.get(self.e.custody.LOAN));self.e.fail_audit=False
        self.issue();self.e.fail_audit=True
        with self.assertRaises(RuntimeError):self.accept()
        self.assertEqual(self.context()['loan']['status'],self.e.model.ASSIGNMENT_PENDING);self.e.fail_audit=False
        self.accept();self.e.fail_audit=True
        with self.assertRaises(RuntimeError):self.e.perform('Farah','receive_assignment',item='PHONE',condition_note='Good',physical_verified=True)
        self.assertEqual(self.context()['loan']['status'],'Assigned')

    def test_concurrent_issue_or_accept_cancel_commits_one_result(self):
        barrier=threading.Barrier(2);outcomes=[];version=self.context()['state_revision']
        def issue(recipient):
            barrier.wait()
            try:self.issue(recipient,**{});outcomes.append('done')
            except (ValidationError,PermissionError):outcomes.append('denied')
        threads=[threading.Thread(target=issue,args=(p,)) for p in ('Aina','Kumar')]
        for t in threads:t.start()
        for t in threads:t.join(5);self.assertFalse(t.is_alive())
        self.assertEqual(sorted(outcomes),['denied','done']);self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),1)
        recipient=self.context()['assignment']['recipient'];basis=self.context();outcomes=[];barrier=threading.Barrier(2)
        def resolve(actor,action,values):
            barrier.wait()
            try:self.e.perform(actor,action,item='PHONE',expected=dict(expected_revision=basis['state_revision'],expected_loan=basis['loan']['name']),**values);outcomes.append('done')
            except (ValidationError,PermissionError):outcomes.append('denied')
        threads=[threading.Thread(target=resolve,args=(recipient,'accept_assignment',dict(item_scan=self.e.docs[self.e.custody.ITEM]['PHONE'].qr_payload,physical_verified=True))),threading.Thread(target=resolve,args=('Farah','cancel_assignment',dict(reason='Not issued')))]
        for t in threads:t.start()
        for t in threads:t.join(5);self.assertFalse(t.is_alive())
        self.assertEqual(sorted(outcomes),['denied','done'])

    def test_revocation_rechecks_company_profile_and_pending_recipient(self):
        self.issue();self.e.docs['CFG Kanban Operator Profile']['Aina'].active=0
        with self.assertRaises(PermissionError):self.accept()
        self.assertFalse(self.context()['assignment']['holder_profile_active'] is False)
        self.e.docs['Employee']['Farah'].status='Left'
        self.e.docs['CFG Kanban Operator Profile']['Aina'].active=1
        self.e.allowed_companies=['C2']
        with self.assertRaises(PermissionError):self.context('Aina')

    def test_history_redacts_other_people_and_records_conditions_without_qr(self):
        self.issue();self.accept();self.e.perform('Aina','request_assignment_return',item='PHONE',reason='End of use')
        self.e.perform('Farah','receive_assignment',item='PHONE',condition_note='Good',physical_verified=True,handed_in_by='Aina')
        rows=self.e.custody.history('PHONE','Aina')
        self.assertTrue(any(r['event_type']=='Issue Employee Assignment' and r['details']['condition_note']=='Working; charger included' for r in rows))
        self.assertTrue(any(r['event_type']=='Receive Assigned Item' and r['accepted_by_name']=='Farah' for r in rows))
        self.assertEqual(self.e.custody.history('PHONE','Kumar'),[])
        self.assertNotIn(self.e.docs[self.e.custody.ITEM]['PHONE'].qr_payload,json.dumps(rows,default=str))

    def test_departed_holder_remains_visible_to_custodian_for_controlled_return(self):
        self.issue();self.accept();self.e.docs['Employee']['Aina'].status='Left'
        self.e.docs['CFG Kanban Operator Profile']['Aina'].active=0
        self.assertFalse(self.context()['assignment']['holder_profile_active'])
        people=self.e.custody._people(self.e.get_doc('CFG Kanban Operator Profile','Farah'),'PHONE','handed_in_by')
        self.assertTrue(any(row['value']=='Aina' for row in people))
        with self.assertRaises(PermissionError):self.context('Aina')
        self.e.perform('Farah','receive_assignment',item='PHONE',condition_note='Received on departure',physical_verified=True,handed_in_by='Aina')
        self.assertEqual(self.context()['availability'],'Available')

    def test_assignment_list_batches_minimal_holder_status_and_names(self):
        self.issue();self.accept();self.e.add_item('PHONE2',card_type=self.e.model.ASSIGNMENT)
        self.e.perform('Farah','issue_assignment',item='PHONE2',recipient='Kumar',review_on=str(self.e.now+dt.timedelta(days=5)),condition_note='Good')
        self.e.perform('Kumar','accept_assignment',item='PHONE2',item_scan=self.e.docs[self.e.custody.ITEM]['PHONE2'].qr_payload,physical_verified=True)
        calls=[];original=self.e.get_all
        def count(kind,*args,**kwargs):
            calls.append(kind);return original(kind,*args,**kwargs)
        self.e.frappe.get_all=count;self.e.get_all=count
        rows=self.e.custody.list_items('Farah',mode='Active Assignments')['rows']
        self.assertEqual([r['item'] for r in rows],['PHONE2','PHONE'])
        self.assertEqual(calls.count('Employee'),1)
        self.assertEqual(calls.count('CFG Kanban Operator Profile'),1)

    def test_assignment_setup_validates_defaults_and_does_not_rewrite_existing_issue(self):
        self.e.user=self.e.frappe.session.user='Administrator'
        for field,wrong in [('assignment_review_days',0),('assignment_review_days',1.5),('assignment_acceptance_minutes',10081)]:
            item=self.e.get_doc(self.e.custody.ITEM,'PHONE');item[field]=wrong
            with self.assertRaises(ValidationError):self.e.setup.validate_item(item)
            self.e.db.commit()
        result,_=self.issue();loan=copy.deepcopy(self.e.docs[self.e.custody.LOAN][result['receipt']['loan']])
        item=self.e.get_doc(self.e.custody.ITEM,'PHONE');item.assignment_review_days=180;item.assignment_acceptance_minutes=60
        item.save(ignore_permissions=True);self.e.db.commit()
        saved=self.e.docs[self.e.custody.LOAN][loan.name]
        self.assertEqual(saved.assignment_review_on,loan.assignment_review_on)
        self.assertEqual(saved.assignment_acceptance_due_on,loan.assignment_acceptance_due_on)
        self.assertEqual(self.e.docs[self.e.custody.ITEM]['PHONE'].assignment_review_days,180)

    def test_assignment_setup_normalizes_hidden_shared_return_fields(self):
        self.e.user=self.e.frappe.session.user='Administrator'
        item=self.e.get_doc(self.e.custody.ITEM,'PHONE')
        item.return_policy='Self-service Return';item.require_home_scan=1;item.home_location_card='Old disabled location'
        item.save(ignore_permissions=True)
        self.assertEqual(item.return_policy,'Custodian Confirmation');self.assertEqual(item.due_policy,'No Deadline')
        self.assertEqual(item.require_home_scan,0);self.assertIsNone(item.home_location_card)


if __name__=='__main__':unittest.main()
