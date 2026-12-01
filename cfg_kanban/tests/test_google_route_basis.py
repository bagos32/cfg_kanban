"""Applied road basis across normal DB/Desk saves; synthetic records only."""
import copy
import datetime as dt
import unittest
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.services.customer_locations import delivery_pin, pin_geojson
from cfg_kanban.tests import test_google_route_application as fixtures
from cfg_kanban.tests.test_planner_mark_planned import browser_values


def legacy_hash(h, doc):
    """The unversioned fingerprint stored by 1557d73 / b2b2e57."""
    business=h.h.planner.office._business(doc);business.pop('plans',None)
    pins=[(row.stop_key,delivery_pin(h.data['CFG Kanban Customer Scan Point'][row.customer_scan_point].get('delivery_location')),
           bool(row.get('cancellation_request'))) for row in doc.stops]
    return model.fingerprint(dict(business=business,planning=model.planning_metadata(doc),pins=pins))


class TestGoogleRoadBasis(unittest.TestCase):
    def setUp(self):
        self.h=fixtures.TestGoogleApplication();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.receipt=self.h.apply();self.app=self.h.data[self.h.ns['DOC']][self.receipt['application']]
        self.trip=self.h.data[self.h.triptype]['TRIP1'];self.original=copy.deepcopy(self.trip)
        self.h.driver_module()
    def view(self):return self.h.ns['driver_road_view']('TRIP1','synthetic-session')
    def equivalent_db_save(self):
        self.trip.state='Planned'
        for row in self.trip.stops:
            row.planner_service_minutes=float(row.planner_service_minutes)
            row.planner_assisted_service_minutes=0.0
            row.planner_window_start=dt.timedelta(hours=8);row.planner_window_end=dt.timedelta(hours=17,minutes=30)
        for row in self.trip.orders:row.planner_grams_per_stock_uom=float(row.planner_grams_per_stock_uom)
    def test_new_approval_survives_mark_planned_and_native_float_time_reload(self):
        before=copy.deepcopy(self.app);stock=self.h.core.inventory();calls=self.h.h.runtime.preview.call_count
        self.equivalent_db_save();self.assertEqual(self.view()['application'],self.receipt['application'])
        self.assertEqual(self.app,before);self.assertEqual(self.h.core.inventory(),stock)
        self.assertEqual(self.h.h.runtime.preview.call_count,calls);self.h.events.assert_called_once()
    def test_old_unversioned_approval_survives_equivalent_db_save_without_rewriting_it(self):
        self.app.basis_hash=legacy_hash(self.h,self.trip);before=copy.deepcopy(self.app)
        self.equivalent_db_save();self.assertEqual(self.view()['application'],self.receipt['application'])
        self.assertEqual(self.app,before);self.assertEqual(len(self.app.basis_hash),64)
        self.assertEqual(self.h.f.client.get_object.call_count,1)  # Apply only; no S3 read just to compare.
    def test_legacy_frappe_float_and_padded_time_profiles_are_supported(self):
        for time_style in ('minutes','padded','native'):
            for number_style in ('int','float'):
                with self.subTest(time_style=time_style,number_style=number_style):
                    applied=copy.deepcopy(self.original)
                    for row in applied.stops:
                        row.planner_service_minutes=10.0 if number_style=='float' else 10
                        row.planner_window_start={'minutes':'08:00','padded':'08:00:00','native':dt.timedelta(hours=8)}[time_style]
                        row.planner_window_end={'minutes':'17:30','padded':'17:30:00','native':dt.timedelta(hours=17,minutes=30)}[time_style]
                    for row in applied.orders:row.planner_grams_per_stock_uom=1500.0 if number_style=='float' else 1500
                    self.app.basis_hash=legacy_hash(self.h,applied)
                    self.equivalent_db_save();self.assertEqual(self.view()['application'],self.receipt['application'])
    def test_real_input_edits_remain_blocked_for_new_and_legacy_approvals(self):
        changes=[lambda t:setattr(t,'trip_date','2026-11-23'),lambda t:setattr(t,'driver','OTHER'),
            lambda t:setattr(t,'vehicle_warehouse','SOURCE'),lambda t:setattr(t.orders[0],'planned_qty',4.000001),
            lambda t:setattr(t.orders[0],'planner_grams_per_stock_uom',1500.000001),
            lambda t:setattr(t.stops[0],'planner_service_minutes',10.01),
            lambda t:setattr(t.stops[0],'planner_assisted_service_minutes',5),
            lambda t:setattr(t.stops[0],'planner_window_start','08:00:00.000001'),
            lambda t:setattr(t.stops[0],'instructions','Different access instructions'),
            lambda t:setattr(t,'planner_enabled',0),lambda t:setattr(t,'planner_load_verified',0),
            lambda t:setattr(t.stops[0],'planner_finish_by_close',0)]
        new_hash=self.app.basis_hash
        for stored in (new_hash,legacy_hash(self.h,self.original)):
            for change in changes:
                with self.subTest(hash=stored[:3],change=change):
                    current=copy.deepcopy(self.original)
                    self.h.data[self.h.triptype]['TRIP1']=current;self.trip=current;self.app.basis_hash=stored
                    change(current);self.h.f.client.generate_presigned_url.reset_mock()
                    with self.assertRaises((ValueError,PermissionError)):self.view()
                    self.h.f.client.generate_presigned_url.assert_not_called()
        self.assertEqual(self.h.h.runtime.preview.call_count,1)
    def test_changed_order_and_pin_are_blocked_even_with_legacy_compatibility(self):
        self.app.basis_hash=legacy_hash(self.h,self.trip)
        self.trip.stops.reverse()
        for i,row in enumerate(self.trip.stops,1):row.idx=i
        with self.assertRaisesRegex(ValueError,'changed|sequence'):self.view()
        self.h.data[self.h.triptype]['TRIP1']=copy.deepcopy(self.original)
        site=self.h.data['CFG Kanban Customer Scan Point'][self.original.stops[0].customer_scan_point]
        site.delivery_location=pin_geojson(dict(latitude=4,longitude=102))
        with self.assertRaises(ValueError):self.view()
    def test_unknown_fingerprint_version_and_malformed_hash_never_unlock_geometry(self):
        for value in ('v99:'+'a'*64,'v3:bad','v2:bad','a'*64,'a'*63,'',None):
            with self.subTest(value=value):
                self.app.basis_hash=value
                with self.assertRaisesRegex(ValueError,'changed'):self.view()
    def test_equivalent_optional_blank_instructions_do_not_invalidate_approved_route(self):
        self.app.basis_hash=legacy_hash(self.h,self.trip)
        for row in self.trip.stops:row.instructions=''
        self.assertEqual(self.view()['application'],self.receipt['application'])
    def test_real_desk_mark_planned_save_keeps_existing_map_for_both_hash_versions(self):
        for old in (False,True):
            with self.subTest(legacy=old):
                self.h.data[self.h.triptype]['TRIP1']=copy.deepcopy(self.original)
                self.app.basis_hash=legacy_hash(self.h,self.original) if old else self.h.ns['basis'](self.original)
                fingerprint=self.app.basis_hash;before=copy.deepcopy(self.app);stock=self.h.core.inventory()
                doc=self.h.core.get_doc(browser_values(self.h.core.get_doc(self.h.triptype,'TRIP1')))
                doc.state='Planned'
                for row in doc.stops:
                    row.planner_service_minutes=float(row.planner_service_minutes)
                    row.planner_window_start='08:00:00';row.planner_window_end='17:30:00'
                for row in doc.orders:row.planner_grams_per_stock_uom=float(row.planner_grams_per_stock_uom)
                doc.save()
                self.assertEqual(self.view()['application'],self.receipt['application'])
                self.assertEqual(self.app.basis_hash,fingerprint);self.assertEqual(self.app,before)
                self.assertEqual(self.h.core.inventory(),stock)
        self.h.events.assert_called_once();self.assertEqual(self.h.h.runtime.preview.call_count,1)
    def test_new_fingerprint_is_versioned_and_semantically_stable_without_changing_legacy_metadata(self):
        before=copy.deepcopy(self.trip);raw=model.planning_metadata(before)
        self.assertTrue(self.app.basis_hash.startswith('v3:'));self.assertLess(len(self.app.basis_hash),140)
        self.equivalent_db_save()
        self.assertEqual(self.h.ns['basis'](self.trip),self.app.basis_hash)
        self.assertEqual(model.planning_metadata(before),raw)
        self.trip.orders[0].planner_grams_per_stock_uom='1500.00000000000001'
        self.assertNotEqual(self.h.ns['basis'](self.trip),self.app.basis_hash)
    def test_expiry_policy_and_native_permissions_still_apply_to_legacy_approvals(self):
        self.app.basis_hash=legacy_hash(self.h,self.trip);self.equivalent_db_save()
        self.h.data['Sales Order']['SO1']._denied=True
        with self.assertRaises(PermissionError):self.view()
        self.h.data['Sales Order']['SO1']._denied=False
        self.h.f.records[self.h.artifact]['expires_on']=self.h.core.clock-dt.timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError,'expired'):self.view()
        self.h.f.client.generate_presigned_url.assert_not_called()
    def test_no_rounding_of_fractional_weights_into_legacy_integer_profile(self):
        self.app.basis_hash=legacy_hash(self.h,self.trip)
        self.trip.orders[0].planner_grams_per_stock_uom='1500.00000000000001'
        with self.assertRaisesRegex(ValueError,'changed'):self.view()

if __name__=='__main__':unittest.main()
