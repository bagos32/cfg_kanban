"""Related request audit Employees do not grant or deny assigned driver access.

Fixture records only. Standard Request/Trip DocType permissions and workflow
decision authority remain independent of the private Driver Route projection.
"""
import copy
import unittest

from cfg_kanban.tests import test_office_delivery_trip as office
from cfg_kanban.tests import test_trip_sequence as sequence
from cfg_kanban.tests import test_trip_stop_cancellation as cancellation

REQUEST=sequence.REQUEST


class TestDriverRouteRequestAccess(unittest.TestCase):
    def setUp(self):
        self.h=sequence.TestTripSequence();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.a=self.h.a;self.v=self.a.v;self.trip=self.h.trip;self.op=self.h.op;self.data=self.h.data
        self.trip.driver='HR-EMP-00063';self.op.employee='HR-EMP-00089'
        self.trip.assistant_drivers=[office.Doc(employee=self.op.employee)]
        self.h.b.frappe.session.user='shah@fzd.alz-group.com'
        self.h.start();self.row=self.h.submit()
        old=self.row.name;self.row.name='KRC-2026-00003'
        self.data[REQUEST][self.row.name]=self.data[REQUEST].pop(old)
        self.trip.route_change_request=self.row.name
        self.row.requested_by='HR-EMP-00001';self.row._denied=True

    def test_assistant_opens_route_and_request_summary_despite_native_requested_by_denial(self):
        before=copy.deepcopy(self.a.events)
        with self.assertRaises(PermissionError):self.h.seq._read(REQUEST,self.row.name)
        view=self.v.read();summary=view['route_sequence']['request']
        self.assertEqual(summary['name'],'KRC-2026-00003')
        self.assertEqual(summary['requested_by'],'HR-EMP-00001')
        self.assertFalse(summary['can_cancel'])
        self.assertNotIn('operator_session',summary);self.assertNotIn('source_fingerprint',summary)
        self.assertNotIn('cancellation_preview_json',summary)
        self.assertEqual(self.a.events,before)
        self.assertEqual(self.h.context()['setup']['request']['name'],self.row.name)
        self.assertFalse(self.data.get('Delivery Note'));self.assertFalse(self.a.calls)

    def test_foreign_request_trip_or_company_never_appears_in_driver_projection(self):
        for field,value in [('company','B'),('delivery_trip','ANOTHER-TRIP')]:
            old=self.row[field];self.row[field]=value
            with self.assertRaisesRegex(PermissionError,'another Trip or Company'):self.v.read()
            self.row[field]=old

    def test_request_specific_company_permission_remains_effective(self):
        permissions={'Company':[dict(doc='B',applicable_for=REQUEST)]}
        self.h.b.frappe.permissions.get_user_permissions=lambda user:permissions
        with self.assertRaisesRegex(PermissionError,'permitted Companies'):self.v.read()
        permissions['Company'].append(dict(doc='A',applicable_for=REQUEST))
        self.assertEqual(self.v.read()['route_sequence']['request']['name'],self.row.name)

    def test_removing_assistant_revokes_request_access_even_with_an_old_trip_object(self):
        self.assertEqual(self.v.read()['route_sequence']['request']['name'],self.row.name)
        stale=office.document(self.trip.as_dict());self.trip.assistant_drivers=[]
        with self.assertRaisesRegex(PermissionError,'not assigned'):
            self.h.seq._read_request(stale,self.row.name,self.op)
        with self.assertRaises(PermissionError):self.v.read()

    def test_an_assistant_can_view_but_cannot_withdraw_another_operators_request(self):
        c=self.a.ns['driver_action_context'](self.trip.name,'TOKEN',operation='Cancel Route Change')
        with self.assertRaisesRegex(PermissionError,'requester or lead'):
            self.a.perform(self.h.request('Cancel Route Change',dict(request_name=self.row.name,reason='Changed'),c))
        self.assertEqual(self.row.state,'Pending')

    def test_lead_can_withdraw_without_an_employee_grant_and_retry_creates_no_duplicate_audit(self):
        self.op.employee=self.trip.driver
        c=self.a.ns['driver_action_context'](self.trip.name,'TOKEN',operation='Cancel Route Change')
        args=self.h.request('Cancel Route Change',dict(request_name=self.row.name,reason='Office called'),c)
        first=self.a.perform(args);events=copy.deepcopy(self.a.events)
        self.assertEqual(self.a.perform(args),first);self.assertEqual(self.a.events,events)
        self.assertEqual(self.row.state,'Cancelled');self.assertFalse(self.data.get('Delivery Note'))

    def test_read_access_does_not_allow_assistant_to_approve(self):
        with self.assertRaisesRegex(PermissionError,'Supervisor'):
            self.h.context('Review Route Change',self.row.name)
        c=dict(revision=self.trip.driver_route_revision,scope_hash=self.a.ns['_core'](self.trip))
        args=self.h.request('Decide Route Change',dict(request_name=self.row.name,decision='Approve',
            approval_mode=self.h.seq.NEXT,reason='Not authorized'),c)
        with self.assertRaisesRegex(PermissionError,'Supervisor'):self.a.perform(args)
        self.assertEqual(self.row.state,'Pending')

    def test_authorized_supervisor_can_review_and_approve_with_all_existing_gates(self):
        self.h.supervisor()
        for field,value in [('can_override',0),('can_complete',0),('view_all_responsibilities',0)]:
            old=self.op[field];self.op[field]=value
            with self.assertRaises(PermissionError):self.h.context('Review Route Change',self.row.name)
            self.op[field]=old
        self.assertTrue(self.h.context('Review Route Change',self.row.name)['setup']['approvable'])
        self.h.decide(self.row);self.assertEqual(self.row.state,'Approved')
        self.op.update(employee='HR-EMP-00089',kanban_role='Operator',view_all_responsibilities=0,can_override=0)
        self.assertEqual(self.v.read()['route_sequence']['request']['state'],'Approved')
        with self.assertRaises(PermissionError):self.row.check_permission('read')

    def test_generic_office_and_unscoped_request_read_stay_native(self):
        self.assertEqual(self.v.read()['route_sequence']['request']['name'],self.row.name)
        with self.assertRaises(PermissionError):self.h.b.ns['_read'](REQUEST,self.row.name)
        with self.assertRaises(PermissionError):self.h.seq._request(self.trip)
        self.assertEqual(self.data.get('User Permission',{}),{})


class TestDriverCancellationHistoryAccess(unittest.TestCase):
    def setUp(self):
        self.h=cancellation.TestStopCancellation();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.a=self.h.a;self.trip=self.h.trip;self.op=self.h.op;self.data=self.h.data

    def test_cancelled_stop_history_uses_trip_access_without_request_creator_employee_permission(self):
        self.h.supervisor();self.h.direct()
        row=self.data[REQUEST][self.trip.stops[0].cancellation_request]
        row.requested_by='HR-EMP-00001';row._denied=True
        self.op.update(employee='HELP',kanban_role='Operator',view_all_responsibilities=0,can_override=0)
        self.trip.assistant_drivers=[office.Doc(employee='HELP')]
        before=len(self.h.ledgers);view=self.a.v.read()
        self.assertEqual(view['cancelled_stops'][0]['cancellation_request'],row.name)
        self.assertEqual(len(self.h.ledgers),before)
        with self.assertRaises(PermissionError):row.check_permission('read')
        self.trip.assistant_drivers=[]
        with self.assertRaises(PermissionError):self.a.v.read()

    def test_draft_cancellation_request_withdrawal_uses_scoped_read_in_both_context_and_action(self):
        self.trip.update(state='Draft',driver_route_state='Not Started',driver_route_snapshot_json=None)
        row=self.h.request();row.requested_by='OTHER';row._denied=True
        c=self.a.ns['driver_action_context'](self.trip.name,'TOKEN',operation='Cancel Route Change')
        self.a.perform(self.h.request_args('Cancel Route Change',c,request_name=row.name,reason='Visit required'))
        self.assertEqual(row.state,'Cancelled');self.assertFalse(self.h.ledgers)


if __name__=='__main__':unittest.main()
