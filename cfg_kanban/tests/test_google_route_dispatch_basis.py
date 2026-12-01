"""Dispatch setup after Google Apply; synthetic Trip, Version and S3 records only."""
import copy
import datetime as dt
import json
import unittest
from cfg_kanban.tests import test_google_route_basis as fixtures
from cfg_kanban.tests.test_vehicle_overview import Row


class TestGoogleDispatchBasis(unittest.TestCase):
    def setUp(self):
        self.h=fixtures.fixtures.TestGoogleApplication();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.result=self.h.apply();self.trip=self.h.data[self.h.triptype]['TRIP1']
        self.app=self.h.data[self.h.ns['DOC']][self.result['application']]
        self.original=copy.deepcopy(self.trip);self.h.driver_module()
        self.history=[];self.reads=[];old=self.h.frappe.get_all
        def get_all(doctype,**kwargs):
            if doctype!='Version':return old(doctype,**kwargs)
            self.reads.append(kwargs);return copy.deepcopy(self.history)
        self.h.frappe.get_all=get_all
    def view(self):return self.h.ns['driver_road_view']('TRIP1','synthetic-session')
    def old_hash(self,version):
        return (fixtures.legacy_hash(self.h,self.original) if version=='legacy' else
                self.h.ns['_canonical_basis'](self.h.ns['_basis_values'](self.original),self.original))
    def prepare(self,version='legacy'):
        self.app.basis_hash=self.old_hash(version)
        changes=[['auto_generate_dispatch',0,1],['dispatch_profile','','KNOWN-CUSTOMER'],
                 ['open_route_profile','','OPEN ROUTE']]
        for field,_old,new in changes:setattr(self.trip,field,new)
        self.trip.state='Planned';self.trip.planning_revision=self.app.resulting_revision+3
        self.history=[Row(name='DERIVED',data=json.dumps(dict(added=[['dispatch_plans',dict(dispatch_plan='PLAN1')]],removed=[]))),
            Row(name='MARK',data=json.dumps(dict(changed=[['state','Draft','Planned'],['planning_revision',10,11]]))),
            Row(name='GENERATE',data=json.dumps(dict(changed=[['planning_revision',9,10],['dispatch_generated_on',None,'2026-11-21 12:00:00']]))),
            Row(name='SETUP',data=json.dumps(dict(changed=[['planning_revision',8,9]]+changes)))]
        for row in self.trip.stops:
            row.planner_service_minutes=float(row.planner_service_minutes)
            row.planner_window_start=dt.timedelta(hours=8);row.planner_window_end=dt.timedelta(hours=17,minutes=30)
        for row in self.trip.orders:row.planner_grams_per_stock_uom=float(row.planner_grams_per_stock_uom)
    def assert_blocked(self):
        self.h.f.client.generate_presigned_url.reset_mock()
        with self.assertRaises((ValueError,PermissionError)):self.view()
        self.h.f.client.generate_presigned_url.assert_not_called()
    def test_reported_post_apply_setup_and_mark_planned_open_existing_legacy_snapshot(self):
        self.prepare();receipt=copy.deepcopy(self.app);trip=copy.deepcopy(self.trip);stock=self.h.core.inventory()
        self.assertEqual(self.view()['application'],self.app.name)
        self.assertEqual(self.app,receipt);self.assertEqual(self.trip,trip);self.assertEqual(self.h.core.inventory(),stock)
        self.assertEqual(self.h.h.runtime.preview.call_count,1);self.assertEqual(self.h.f.client.put_object.call_count,1)
        self.assertEqual(self.h.f.client.get_object.call_count,1);self.h.events.assert_called_once()
        query=self.reads[0];self.assertEqual(query['filters']['docname'],self.trip.name)
        self.assertEqual(query['filters']['ref_doctype'],self.trip.doctype)
        self.assertEqual(query['filters']['creation'],['>=',self.app.applied_on])
        self.assertEqual(query['limit_page_length'],65)
    def test_v2_approval_uses_same_exact_history_proof(self):
        self.prepare('v2');self.assertEqual(self.view()['application'],self.app.name)
        self.assertTrue(self.app.basis_hash.startswith('v2:'))
    def test_new_approval_ignores_only_dispatch_workflow_and_needs_no_history(self):
        expected=self.app.basis_hash
        self.trip.update(auto_generate_dispatch=1,dispatch_profile='KNOWN-CUSTOMER',open_route_profile='OPEN ROUTE',
                         open_route_plan='POOL',consolidated_customer_orders=1,allow_existing_lorry_sales=1)
        self.assertEqual(self.h.ns['basis'](self.trip),expected)
        # This fixture projects individual customer Plans; consolidated projection
        # has its own integration suite. All workflow fields above affect no roads.
        self.trip.consolidated_customer_orders=0;self.trip.open_route_plan=None
        self.assertEqual(self.view()['application'],self.app.name);self.assertFalse(self.reads)
    def test_missing_or_incorrect_history_never_repairs_old_approval(self):
        for history in ([],[Row(data=json.dumps(dict(changed=[['dispatch_profile','WRONG','KNOWN-CUSTOMER']])))]):
            with self.subTest(history=history):
                self.prepare();self.history=history;self.assert_blocked()
    def test_history_chain_new_value_must_match_current_value(self):
        self.prepare();self.trip.dispatch_profile='OTHER-PROFILE';self.assert_blocked()
    def test_multiple_dispatch_profile_edits_are_proved_in_reverse_order(self):
        self.prepare();self.trip.dispatch_profile='SECOND-PROFILE'
        self.history.insert(0,Row(data=json.dumps(dict(changed=[['dispatch_profile','KNOWN-CUSTOMER','SECOND-PROFILE']]))))
        self.assertEqual(self.view()['application'],self.app.name)
        self.history.reverse();self.assert_blocked()
    def test_real_changes_cannot_be_reversed_by_history_even_if_history_records_them(self):
        for version in ('legacy','v2'):
            for field,value in [('trip_date','2026-11-23'),('driver','OTHER'),('vehicle_warehouse','SOURCE'),
                                ('source_warehouse','LORRY'),('sequence_policy','Planned Order')]:
                with self.subTest(version=version,field=field):
                    self.h.data[self.h.triptype]['TRIP1']=copy.deepcopy(self.original);self.trip=self.h.data[self.h.triptype]['TRIP1']
                    self.prepare(version);old=self.trip.get(field);setattr(self.trip,field,value)
                    self.history.insert(0,Row(data=json.dumps(dict(changed=[[field,old,value]]))))
                    self.assert_blocked()
    def test_real_line_and_planner_edits_still_block_with_valid_setup_history(self):
        mutations=[lambda t:setattr(t.orders[0],'planned_qty',4.000001),
            lambda t:setattr(t.orders[0],'planner_grams_per_stock_uom','1500.00000000000001'),
            lambda t:setattr(t.stops[0],'planner_service_minutes',11),
            lambda t:setattr(t.stops[0],'planner_assisted_service_minutes',5),
            lambda t:setattr(t.stops[0],'planner_window_start','08:00:00.000001'),
            lambda t:setattr(t.stops[0],'instructions','New entrance')]
        for change in mutations:
            with self.subTest(change=change):
                self.h.data[self.h.triptype]['TRIP1']=copy.deepcopy(self.original);self.trip=self.h.data[self.h.triptype]['TRIP1']
                self.prepare();change(self.trip);self.assert_blocked()
    def test_new_and_old_approvals_reject_extra_route_stock(self):
        for version in ('new','legacy','v2'):
            with self.subTest(version=version):
                self.h.data[self.h.triptype]['TRIP1']=copy.deepcopy(self.original);self.trip=self.h.data[self.h.triptype]['TRIP1']
                self.app.basis_hash=self.h.ns['basis'](self.original)
                if version!='new':self.prepare(version)
                self.trip.route_stock=[Row(item_code='EXTRA',batch_no=None,qty=2,stock_uom='Nos')]
                self.assert_blocked()
    def test_malformed_oversized_or_truncated_history_fails_closed(self):
        for history in ([Row(data='{')],[Row(data='[]')],[Row(data=' '*(1024*1024+1))],
                        [Row(data='{}')]*65,[Row(data=json.dumps(dict(changed=[['dispatch_profile']])))]):
            with self.subTest(length=len(history)):
                self.prepare();self.history=history;self.assert_blocked()
    def test_same_trip_and_application_binding_is_required_for_history_fallback(self):
        self.prepare();other=copy.deepcopy(self.app);other.delivery_trip='OTHER'
        self.assertFalse(self.h.ns['_matches_basis'](self.app.basis_hash,self.trip,other))
        self.assertFalse(self.h.ns['_matches_basis'](self.app.basis_hash,self.trip))
    def test_repeat_map_access_does_not_write_or_duplicate_approval(self):
        self.prepare();before=copy.deepcopy(self.h.data)
        self.assertEqual(self.view()['application'],self.view()['application'])
        self.assertEqual(self.h.data,before);self.h.events.assert_called_once()
        self.assertEqual(self.h.f.client.get_object.call_count,1);self.assertEqual(self.h.h.runtime.preview.call_count,1)
    def test_history_fallback_keeps_native_permissions_policy_and_expiry(self):
        self.prepare();self.h.data['Sales Order']['SO1']._denied=True;self.assert_blocked()
        self.h.data['Sales Order']['SO1']._denied=False;self.h.core.settings.google_driver_map_enabled=0;self.assert_blocked()
        self.h.core.settings.google_driver_map_enabled=1
        self.h.f.records[self.h.artifact]['expires_on']=self.h.core.clock-dt.timedelta(seconds=1);self.assert_blocked()
    def test_history_fallback_blocks_changed_customer_pin(self):
        self.prepare();site=self.h.data['CFG Kanban Customer Scan Point'][self.trip.stops[0].customer_scan_point]
        site.delivery_location=fixtures.pin_geojson(dict(latitude=4,longitude=102));self.assert_blocked()
    def test_actual_stop_resequencing_is_not_reconstructed_from_version_rows(self):
        self.prepare();self.trip.stops.reverse()
        for i,row in enumerate(self.trip.stops,1):row.idx=i
        self.history.insert(0,Row(data=json.dumps(dict(row_changed=[['stops',1,'STOP',[['idx',1,2]]]]))))
        self.assert_blocked()
    def test_old_approval_with_no_changes_does_not_read_history(self):
        for version in ('legacy','v2'):
            with self.subTest(version=version):
                self.app.basis_hash=self.old_hash(version)
                self.assertEqual(self.view()['application'],self.app.name)
        self.assertFalse(self.reads)

if __name__=='__main__':unittest.main()
