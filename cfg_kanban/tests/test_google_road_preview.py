"""Actual reviewed preview orchestration, synthetic Google/queue/S3 boundaries."""
import copy
import datetime as dt
import unittest
from unittest.mock import Mock
from cfg_kanban.tests import test_google_route_preview as fixtures
from cfg_kanban.tests.test_google_road_details import response
from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.tests.test_vehicle_overview import Row


class TestRoadPreview(unittest.TestCase):
    def setUp(self):
        self.h=fixtures.TestGooglePreview();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.h.h.settings.update(google_road_preview_enabled=1,google_road_preview_reviewed=1,
            google_road_review_reference='Fixture review - not live approval',google_road_traffic=1,
            google_road_costs_configured=1,google_road_cost_per_km=1.5,google_road_cost_per_hour=24,google_road_toll_allowance=8)
        self.h.data['Company']['A'].default_currency='MYR'
        self.h.frappe.conf.cfg_google_route_maps_browser_keys={'A':'synthetic-public-browser-key-not-real'}
        self.h.roads._utc_now.__globals__['_utc_now']=lambda:dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
        self.storage=Mock();self.storage.policy.return_value=None;self.storage.store.return_value=None
        self.h.ns['artifacts']=self.storage
        self.h.runtime.preview.side_effect=lambda config,payload:dict(proposal=google.parse_response(payload,response(payload)))
    def request(self,mode='Road Optimized',token=None):
        return self.h.ns['request_preview']('TRIP1',self.h.data[self.h.h.office.TRIP]['TRIP1'].modified,token or self.h.token,mode)
    def test_road_mode_delivers_geometry_and_costs_only_to_the_original_authorized_user(self):
        before=copy.deepcopy({k:v for k,v in self.h.data.items() if k!=self.h.ns['DOC']})
        self.request();self.assertEqual(self.h.worker()['code'],'OK')
        content=self.h.published[0][0][1]
        self.assertEqual(len(content['road']['legs']),3);self.assertTrue(content['road']['traffic_requested'])
        self.assertEqual(content['road']['operating_cost']['estimated_total'],73)
        self.assertEqual(content['road']['legs'][0]['to_label'],content['proposed'][0]['stop_key'])
        self.h.assert_no_business_changes(before)
        for row in self.h.data[self.h.ns['DOC']].values():
            self.assertFalse(any(k in str(row) for k in ('polyline','distance_meters','start_time','estimated_total')))
    def test_saved_order_evaluation_enforces_sequence_and_counts_one_separate_request(self):
        self.request('Road Office Order');self.assertEqual(self.h.worker()['code'],'OK')
        args=self.h.runtime.preview.call_args.args[1];self.assertTrue(args['preserve_order'])
        self.assertEqual(self.h.panel()['attempts_used'],1)
    def test_different_mode_cannot_reuse_one_request_identity(self):
        self.request()
        with self.assertRaisesRegex(ValueError,'different planning mode'):self.request('Road Office Order')
        self.assertEqual(len(self.h.jobs),1)
    def test_review_map_setup_invalid_rates_and_past_traffic_are_blocked_before_paid_queue(self):
        for key,value in [('google_road_preview_reviewed',0),('google_road_review_reference',''),('google_road_cost_per_km',-1)]:
            previous=self.h.h.settings[key];self.h.h.settings[key]=value
            with self.assertRaises(ValueError):self.request()
            self.h.h.settings[key]=previous
        self.h.frappe.conf.cfg_google_route_maps_browser_keys={}
        with self.assertRaisesRegex(ValueError,'browser key'):self.request()
        self.assertFalse(self.h.jobs)
    def test_lost_reply_and_worker_retry_do_not_duplicate_google_requests_or_storage(self):
        self.request();self.request();self.h.worker();self.h.worker()
        self.h.runtime.preview.assert_called_once();self.storage.store.assert_called_once()
    def test_storage_upload_is_followed_by_fresh_source_checks(self):
        def changed(*args):
            self.h.data[self.h.h.office.TRIP]['TRIP1'].modified='2026-11-21 13:00:00'
            return 'ART1'
        self.storage.store.side_effect=changed
        self.request();self.assertEqual(self.h.worker()['code'],'STALE');self.assertFalse(self.h.published)
    def test_no_storage_failure_can_report_a_success_or_retry_google_automatically(self):
        self.storage.store.side_effect=ValueError('Synthetic storage failure')
        self.request();self.assertEqual(self.h.worker()['code'],'STORAGE')
        self.assertFalse(self.h.published);self.h.runtime.preview.assert_called_once()
    def test_storage_metadata_reference_is_linked_only_after_success(self):
        self.storage.store.return_value='ART1';self.request();self.assertEqual(self.h.worker()['code'],'OK')
        self.assertEqual(self.h.panel()['history'][0]['route_artifact'],'ART1')
        self.assertEqual(self.h.published[0][0][1]['route_artifact'],'ART1')
    def test_assisted_time_changes_only_configured_customers_and_charges_whole_route(self):
        trip=self.h.data[self.h.h.office.TRIP]['TRIP1']
        trip.stops[0].planner_service_minutes=30;trip.stops[0].planner_assisted_service_minutes=15
        self.h.h.settings.update(google_road_assistant_cost_confirmed=1,google_road_assistant_cost_per_hour=12)
        self.request('Road Assisted');self.assertEqual(self.h.worker()['code'],'OK')
        sent=self.h.runtime.preview.call_args.args[1]
        self.assertEqual([r['service_seconds'] for r in sent['shipments']],[900,600])
        self.assertEqual(sent['road_options']['cost_per_hour'],36)
        content=self.h.published[0][0][1];road=content['road']
        self.assertEqual(road['crew_mode'],'Assisted');self.assertEqual(road['summary']['service_seconds'],1500)
        self.assertEqual(road['operating_cost']['crew_time_cost'],33)
        self.assertEqual(trip.stops[0].planner_service_minutes,30)
    def test_driver_and_assisted_cost_comparison_keeps_same_stops_and_shows_tradeoff(self):
        trip=self.h.data[self.h.h.office.TRIP]['TRIP1'];trip.stops[0].planner_service_minutes=30;trip.stops[0].planner_assisted_service_minutes=15
        self.h.h.settings.update(google_road_assistant_cost_confirmed=1,google_road_assistant_cost_per_hour=12)
        self.request();self.h.worker();standard=self.h.published[-1][0][1]['road']
        self.request('Road Assisted','assisted-comparison-token-0001');self.h.worker();assisted=self.h.published[-1][0][1]['road']
        self.assertEqual(standard['crew_comparison_key'],assisted['crew_comparison_key'])
        self.assertEqual(standard['summary']['total_seconds']-assisted['summary']['total_seconds'],900)
        self.assertEqual(assisted['operating_cost']['estimated_total']-standard['operating_cost']['estimated_total'],5)
        self.assertEqual(self.h.panel()['attempts_used'],2)
    def test_assistant_time_is_optional_and_never_globally_reduces_every_stop(self):
        self.h.h.settings.update(google_road_assistant_cost_confirmed=1,google_road_assistant_cost_per_hour=12)
        self.request('Road Assisted');self.assertEqual(self.h.worker()['code'],'OK')
        self.assertEqual([r['service_seconds'] for r in self.h.runtime.preview.call_args.args[1]['shipments']],[600,600])
    def test_short_window_can_block_driver_only_but_allow_assisted_scenario(self):
        trip=self.h.data[self.h.h.office.TRIP]['TRIP1'];row=trip.stops[0]
        row.update(planner_service_minutes=40,planner_assisted_service_minutes=10,planner_window_start='08:00',planner_window_end='08:30',planner_finish_by_close=1)
        self.h.h.settings.update(google_road_assistant_cost_confirmed=1,google_road_assistant_cost_per_hour=12)
        panel=self.h.panel();self.assertFalse(panel['ready']);self.assertFalse(panel['road_planning']['modes']['Road Optimized']['ready'])
        self.assertTrue(panel['road_planning']['modes']['Road Assisted']['ready'])
        def feasible(config,payload):
            source=copy.deepcopy(payload);source['preserve_order']=True
            return dict(proposal=google.parse_response(payload,response(source)))
        self.h.runtime.preview.side_effect=feasible
        self.request('Road Assisted');self.assertEqual(self.h.worker()['code'],'OK')
    def test_assistant_rate_requires_explicit_confirmation_before_monetary_comparison(self):
        with self.assertRaisesRegex(ValueError,'assistant crew hourly'):self.request('Road Assisted')
        self.assertFalse(self.h.jobs)
    def test_assisted_time_change_during_solve_invalidates_result(self):
        original=self.h.runtime.preview.side_effect
        def changed(config,payload):
            result=original(config,payload)
            self.h.data[self.h.h.office.TRIP]['TRIP1'].stops[0].planner_assisted_service_minutes=5
            return result
        self.h.runtime.preview.side_effect=changed
        self.request();self.assertEqual(self.h.worker()['code'],'STALE');self.assertFalse(self.h.published)
    def test_stock_manager_can_adjust_reviewed_operating_rates_but_not_privacy_controls(self):
        self.h.h.b.add('Country','Malaysia')
        self.h.h.settings.update(google_connection_profile='company-test',google_billing_country='Malaysia')
        setup=self.h.h.get_doc(self.h.planner.SETTINGS,'SETTINGS');setup._before=Row(copy.deepcopy(setup.as_dict()))
        setup.google_road_cost_per_km=2;self.h.planner.validate_settings(setup)
        setup.google_road_storage_review_reference='Changed policy'
        with self.assertRaises(PermissionError):self.h.planner.validate_settings(setup)
    def test_map_key_is_authorized_separately_and_not_in_normal_panel_or_google_model(self):
        panel=self.h.panel();self.assertTrue(panel['road_planning']['ready'])
        self.assertNotIn('synthetic-public-browser-key',str(panel))
        self.assertEqual(self.h.ns['get_road_map_access']('TRIP1')['company'],'A')
        self.h.data['Company']['A']._denied=True
        with self.assertRaises(PermissionError):self.h.ns['get_road_map_access']('TRIP1')


if __name__=='__main__':unittest.main()
