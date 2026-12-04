"""Assignment-scoped driver RPCs; native Office/Company/source permissions remain.

Offline documents reproduce the Employee User Permission denial. No live Shah
session, Trip, ERP document, User Permission or stock record is changed.
"""
import ast
import copy
import json
import sys
import types
import unittest
from unittest.mock import patch

from cfg_kanban.services.driver_route_scope import current_operator, driver_scoped
from cfg_kanban.tests import test_office_delivery_trip as office
from cfg_kanban.tests import test_trip_team as team
from cfg_kanban.tests import test_trip_sales as sales
from cfg_kanban.tests import test_trip_continuation as continuation


class TestDriverRouteAssignmentAccess(unittest.TestCase):
    def setUp(self):
        self.h=team.TestTripTeam();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.a=self.h.a;self.v=self.a.v;self.b=self.a.b;self.trip=self.a.trip;self.op=self.a.operator
        self.b.frappe.session.user='shah@fzd.alz-group.com'
        self.trip._denied=True;self.trip._hidden=True
        self.trip.office_only_fact='PRIVATE OFFICE VALUE'
        self.rpc={name:driver_scoped(self.a.ns[name]) for name in (
            'driver_action_context','perform_driver_action','reconcile_driver_action',
            'preview_driver_collection','preview_driver_quantities')}
        self.addCleanup(self.assert_scope_closed)

    def assert_scope_closed(self):
        self.assertIsNone(current_operator())

    def request(self, action='Start Route', **payload):
        return self.a.request(action, **payload)

    def perform(self, request):
        return self.rpc['perform_driver_action'](**request)

    def test_reported_assistant_session_can_list_open_and_start_despite_lead_employee_denial(self):
        old=self.trip.name;self.trip.name='KTRIP-2026-00003'
        self.b.data[office.TRIP][self.trip.name]=self.b.data[office.TRIP].pop(old)
        self.trip.driver='HR-EMP-00063';self.op.employee='HR-EMP-00089'
        self.trip.assistant_drivers=[office.Doc(employee='HR-EMP-00089',employee_name='Assistant Driver')]
        self.b.add('CFG Kanban Trip Assistant','ASSISTANT',employee='HR-EMP-00089',parent=self.trip.name,
            parenttype=office.TRIP,parentfield='assistant_drivers')
        self.b.add('Employee','HR-EMP-00063',employee_name='Assigned Driver',status='Active')
        # Native Trip access still fails, as it does with the reported Employee grant.
        with self.assertRaises(PermissionError):self.trip.check_permission('read')
        self.assertEqual([r['name'] for r in self.v.queue()['trips']],[self.trip.name])
        detail=self.v.read();self.assertEqual(detail['trip']['driver'],'HR-EMP-00063')
        self.assertNotIn('office_only_fact',detail['trip'])
        receipt=self.perform(self.request());self.assertEqual(receipt['status'],'Recorded')
        self.assertEqual(self.trip.driver_route_started_by,'HR-EMP-00089')
        self.assertEqual(self.b.data.get('User Permission',{}),{})
        self.assertFalse(self.b.data.get('Delivery Note'));self.assertFalse(self.a.calls)

    def test_assistant_lists_opens_and_starts_but_cannot_add_an_assistant(self):
        self.h.add('HELP1');self.op.employee='HELP1'
        self.assertEqual(self.v.queue()['trips'][0]['name'],self.trip.name)
        self.assertFalse(self.v.read()['can_add_assistant'])
        with self.assertRaisesRegex(PermissionError,'Only the Assigned Driver'):
            self.rpc['driver_action_context'](self.trip.name,'TOKEN',operation='Add Assistant')
        with self.assertRaisesRegex(PermissionError,'Only the Assigned Driver'):
            self.perform(self.request('Add Assistant',employee='HELP2'))
        self.perform(self.request());self.assertEqual(self.trip.driver_route_started_by,'HELP1')
        self.assertEqual(self.trip.driver,'EMP')

    def test_assistant_can_continue_exact_native_session_and_proof_without_trip_read_grant(self):
        self.a.start();self.a.deliver_to_proof()
        delivery=self.b.data['CFG Kanban Delivery Session'][self.v.p1.delivery_session]
        self.h.office_rows('HELP1');self.op.employee='HELP1'
        self.assertTrue(self.a.engine._can_view_delivery(self.op,delivery))
        request=self.request('Submit Proof',proof_name=self.a.context()['proof']['name'],disposition='Attended',recipient_name='Recipient')
        self.perform(request)
        self.assertEqual(delivery.state,'Closed');self.assertEqual(delivery.started_by_operator,'EMP')
        self.assertEqual(self.trip.stops[0].driver_completed_by,'HELP1')

    def test_unassigned_driver_cannot_list_open_preview_execute_or_read_receipts(self):
        request=self.request();self.op.employee='UNASSIGNED'
        self.assertEqual(self.v.queue()['trips'],[])
        calls=[lambda:self.v.read(),
            lambda:self.rpc['driver_action_context'](self.trip.name,'TOKEN'),
            lambda:self.perform(request),
            lambda:self.rpc['reconcile_driver_action'](**request),
            lambda:self.rpc['preview_driver_collection'](self.trip.name,self.v.keys[0],{},'TOKEN'),
            lambda:self.rpc['preview_driver_quantities'](self.trip.name,self.v.keys[0],'PLAN1',[],'TOKEN')]
        for call in calls:
            with self.assertRaisesRegex(PermissionError,'not assigned'):call()
        self.assertFalse(self.a.events);self.assertFalse(self.a.calls)

    def test_replaced_driver_loses_existing_page_action_and_recorded_receipt_access_immediately(self):
        request=self.request();self.perform(request)
        before=copy.deepcopy(self.a.events);self.trip.driver='REPLACEMENT'
        self.assertEqual(self.v.queue()['trips'],[])
        for call in [lambda:self.v.read(),lambda:self.perform(request),
            lambda:self.rpc['reconcile_driver_action'](**request),
            lambda:self.rpc['driver_action_context'](self.trip.name,'TOKEN')]:
            with self.assertRaisesRegex(PermissionError,'not assigned'):call()
        self.assertEqual(self.a.events,before)
        self.op.employee='REPLACEMENT'
        self.assertEqual(self.v.queue()['trips'][0]['name'],self.trip.name)
        self.assertEqual(self.v.read()['trip']['driver'],'REPLACEMENT')

    def test_removed_assistant_loses_access_without_changing_native_user_permissions(self):
        self.h.office_rows('HELP1');self.h.office_team();self.op.employee='HELP1'
        request=self.request();self.perform(request)
        self.trip.assistant_drivers=[];self.b.data['CFG Kanban Trip Assistant']={}
        self.assertEqual(self.v.queue()['trips'],[])
        with self.assertRaisesRegex(PermissionError,'not assigned'):self.v.read()
        with self.assertRaisesRegex(PermissionError,'not assigned'):self.perform(request)
        self.assertEqual(self.b.data.get('User Permission',{}),{})

    def test_session_employee_must_match_validated_profile_not_terminal_email_or_browser_input(self):
        self.v.auth.side_effect=lambda *a,**k:(self.op,office.Doc(employee='OTHER'))
        with self.assertRaisesRegex(PermissionError,'Profile Employee changed'):self.v.queue()
        with self.assertRaisesRegex(PermissionError,'Profile Employee changed'):self.v.read()
        with self.assertRaisesRegex(PermissionError,'Profile Employee changed'):
            self.rpc['driver_action_context'](self.trip.name,'TOKEN')
        self.v.auth.side_effect=self.v.require_operator
        with self.assertRaises(ValueError):self.v.ns['get_driver_trip'](self.trip.name,'INVALID')

    def test_company_and_source_denials_are_still_authoritative(self):
        request=self.request();self.b.data['Company']['A']._denied=True
        self.assertEqual(self.v.queue()['trips'],[])
        with self.assertRaises(PermissionError):self.v.read()
        with self.assertRaises(PermissionError):self.perform(request)
        self.b.data['Company']['A']._denied=False
        self.b.data['CFG Kanban Dispatch Allocation']['ALLOC1']._denied=True
        with self.assertRaises(PermissionError):self.v.read()
        self.assertFalse(self.a.events)

    def test_company_permission_applicable_only_to_trip_is_not_lost_by_company_document_read(self):
        request=self.request()
        rules={'Company':[dict(doc='B',applicable_for=office.TRIP)]}
        self.b.frappe.permissions.get_user_permissions=lambda user:rules
        # Native Company read itself is allowed; the Trip-context rule still denies A.
        self.b.data['Company']['A'].check_permission('read')
        self.assertEqual(self.v.queue()['trips'],[])
        with self.assertRaisesRegex(PermissionError,'permitted Companies'):self.v.read()
        with self.assertRaisesRegex(PermissionError,'permitted Companies'):self.perform(request)
        rules['Company'].append(dict(doc='A',applicable_for=office.TRIP))
        self.assertEqual(self.v.queue()['trips'][0]['name'],self.trip.name)
        self.assertEqual(self.v.read()['trip']['company'],'A')
        rules['Company']=[dict(doc='B',applicable_for='Sales Invoice')]
        self.assertEqual(self.v.read()['trip']['company'],'A')
        self.assertFalse(self.a.events)

    def test_empty_employee_never_matches_a_trip_without_a_driver(self):
        self.trip.driver=None;self.op.employee=None
        self.assertFalse(self.v.ns['assigned'](self.trip,self.op))
        with self.assertRaises(PermissionError):self.v.read()

    def test_supervisor_own_assignment_survives_native_overview_denial(self):
        self.op.update(kanban_role='Supervisor',view_all_responsibilities=1)
        self.assertEqual(self.v.queue()['trips'][0]['name'],self.trip.name)
        self.assertEqual(self.v.read()['trip']['driver'],'EMP')

    def test_native_office_and_generic_trip_access_stay_denied_even_inside_driver_scope(self):
        module=types.ModuleType('cfg_kanban.services.mobile_printing')
        def action(doc,*args):
            self.assertEqual(self.a.ns['_root'](doc.name).name,doc.name)
            with self.assertRaises(PermissionError):doc.check_permission('read')
            with self.assertRaises(PermissionError):self.b.ns['_read'](office.TRIP,doc.name)
            other=office.document(doc.as_dict());other.name='UNASSIGNED-TRIP';other.driver='OTHER';other.assistant_drivers=[]
            self.b.data[office.TRIP][other.name]=other
            with self.assertRaises(PermissionError):self.a.ns['_root'](other.name)
            return dict(checked=True)
        module.action=action
        with patch.dict(sys.modules,{module.__name__:module}):
            receipt=self.perform(self.request('Close Mobile Print',print_job='JOB',reason='Unused'))
        self.assertTrue(receipt['result']['checked']);self.assert_scope_closed()
        with self.assertRaises(PermissionError):self.a.ns['_root'](self.trip.name)

    def test_driver_scope_is_cleared_after_failure_and_never_grants_source_or_stock_authority(self):
        module=types.ModuleType('cfg_kanban.services.mobile_printing')
        def fail(*args):
            self.assertEqual(current_operator().employee,'EMP')
            raise ValueError('Printer unavailable')
        module.action=fail
        with patch.dict(sys.modules,{module.__name__:module}):
            with self.assertRaisesRegex(ValueError,'Printer unavailable'):
                self.perform(self.request('Close Mobile Print',print_job='JOB',reason='Unused'))
        self.assert_scope_closed();self.assertFalse(self.a.events)
        with self.assertRaises(PermissionError):self.a.ns['_root'](self.trip.name)

    def test_action_flags_and_unassigned_supervisor_native_overview_are_preserved(self):
        request=self.request();self.op.can_start=0
        with self.assertRaisesRegex(PermissionError,'Action flag'):self.perform(request)
        self.op.update(can_start=1,employee='SUP',kanban_role='Supervisor',view_all_responsibilities=1,can_override=1)
        self.assertEqual(self.v.queue()['trips'],[])
        with self.assertRaises(PermissionError):self.v.read()
        with self.assertRaises(PermissionError):self.perform(request)

    def test_every_driver_action_rpc_installs_the_validated_and_finally_reset_scope(self):
        tree=ast.parse((office.ROOT/'services/driver_route_actions.py').read_text())
        decorated={n.name for n in tree.body if isinstance(n,ast.FunctionDef) and any(
            isinstance(d,ast.Name) and d.id=='driver_scoped' for d in n.decorator_list)}
        self.assertEqual(decorated,set(self.rpc))
        self.assertIsNone(current_operator())


class TestOpenRouteAssignmentAccess(unittest.TestCase):
    def setUp(self):
        h=sales.TestTripSales();h.setUp();self.addCleanup(h.doCleanups)
        # Use the real assignment reader and scoped action wrappers rather than the
        # small original Trip-sales view seam. Native sale/DN functions stay in use.
        from cfg_kanban.tests.test_vehicle_overview import load
        real=load('services/driver_routes.py',dict(frappe=h.b.frappe))
        real['_delivery']=lambda:h.b.engine
        h.views._trip=real['_trip'];h.views.get_driver_trip=h.actual_view
        h.trip._denied=True
        for name in ('driver_action_context','perform_driver_action','reconcile_driver_action'):
            setattr(h.act,name,driver_scoped(getattr(h.act,name)))
        for name in ('start_route_stop','route_stock_context','allocate_route_stock','reconcile_route_action','void_unrecorded_route_action'):
            setattr(h.r.route,name,driver_scoped(getattr(h.r.route,name)))
        self.h=h
    def test_nested_open_sale_delivery_and_confirm_use_driver_scope_without_native_trip_read(self):
        h=self.h
        h.start();h.begin()
        delivery=h.delivery()
        h.r.route.allocate_route_stock(delivery.name,'ALLOC',2,'STOCK','TOKEN','TAG1')
        h.run_action('Confirm Allocations');h.run_action('Create Delivery Note')
        self.assertEqual(delivery.state,'Closed')
        self.assertEqual(len(h.data['Delivery Note']),1)
        self.assertIsNone(current_operator())
    def test_removed_driver_cannot_use_stock_picker_or_recover_native_stock_receipts(self):
        h=self.h;h.start();h.begin();delivery=h.delivery()
        h.r.route.allocate_route_stock(delivery.name,'ALLOC',2,'STOCK','TOKEN','TAG1')
        count=len(h.data['CFG Kanban Delivery Allocation']);qty=h.r.unit.current_qty
        h.trip.driver='REPLACEMENT'
        for call in [lambda:h.r.route.route_stock_context(delivery.name,'TOKEN'),
            lambda:h.r.route.allocate_route_stock(delivery.name,'ALLOC',2,'STOCK','TOKEN','TAG1'),
            lambda:h.r.route.reconcile_route_action('stock','STOCK','TOKEN',delivery_session=delivery.name)]:
            with self.assertRaisesRegex((PermissionError,ValueError),'not assigned'):call()
        self.assertEqual(len(h.data['CFG Kanban Delivery Allocation']),count)
        self.assertEqual(h.r.unit.current_qty,qty);self.assertFalse(h.data.get('Delivery Note'))
        self.assertIsNone(current_operator())


class TestFollowOnAssignmentAccess(unittest.TestCase):
    def test_follow_on_driver_validates_closed_receipt_without_access_to_other_driver_employee(self):
        h=continuation.TestFollowOn();h.setUp();self.addCleanup(h.doCleanups)
        result=h.create();child=h.data[office.TRIP][result['trip']]
        plan=h.data[office.PLAN][child.dispatch_plans[0].dispatch_plan]
        child._denied=True;h.source._denied=True
        from cfg_kanban.tests.test_vehicle_overview import load
        driver=types.ModuleType('cfg_kanban.services.driver_routes')
        driver.frappe=h.b.frappe;load('services/driver_routes.py',driver.__dict__)
        driver._delivery=lambda:types.SimpleNamespace(_require_customer_delivery=lambda operator:None)
        actor=office.Doc(employee=child.driver,kanban_role='Operator')
        with patch.dict(sys.modules,{driver.__name__:driver}):
            self.assertEqual(h.carry.validate_loading(plan,operator=actor).name,child.name)
            with self.assertRaises(PermissionError):h.carry.validate_loading(plan)
            actor.employee='UNASSIGNED'
            with self.assertRaises((PermissionError,ValueError)):h.carry.validate_loading(plan,operator=actor)
            actor.employee=child.driver;h.source.company='B'
            with self.assertRaisesRegex(ValueError,'original Trip'):h.carry.validate_loading(plan,operator=actor)


if __name__=='__main__':unittest.main()
