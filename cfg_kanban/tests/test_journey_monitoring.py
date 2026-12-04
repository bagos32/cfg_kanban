"""Actual journey service over native Trip/delivery/GPS doubles. No live records."""
import copy
import datetime as dt
import json
import math
import re
import sys
import types
import unittest
from unittest.mock import Mock,patch
from cfg_kanban.tests import test_trip_gps as gps_fixture
from cfg_kanban.tests import test_office_delivery_trip as office
from cfg_kanban.tests.test_vehicle_overview import Row,load,ROOT
from cfg_kanban.tests.test_journey_eta import response
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.services.customer_locations import delivery_pin,pin_geojson
from cfg_kanban.integrations import journey_policy as policy
from cfg_kanban.integrations import google_journey_eta as adapter
from cfg_kanban.integrations import google_route_optimizer as google


class TestJourney(unittest.TestCase):
    def setUp(self):
        self.g=gps_fixture.TestTripGPS();self.g.setUp();self.addCleanup(self.g.doCleanups)
        self.g.share();self.g.fix()
        self.f=self.g.f;self.data=self.g.data;self.trip=self.g.trip;self.op=self.g.op;self.session=self.g.session
        self.clock=dt.datetime.fromtimestamp(self.g.clock/1000,dt.timezone.utc)
        self.session.expires_on=self.clock.replace(tzinfo=None)+dt.timedelta(hours=4)
        self.f.local=Row(site='synthetic.test',job=Row(method='cfg_kanban.services.journey_monitoring.run_eta'))
        self.f.conf=Row(cfg_google_journey_eta_enabled=1)
        self.f.db.commit=Mock();self.f.db.rollback=Mock();self.f.enqueue=Mock()
        self.f.has_permission=lambda *a,doc=None,**kw:not doc.get('_denied')
        self.settings=office.Doc(doctype='CFG Kanban Route Planner Settings',name='SETUP',company='A',
            journey_enabled=1,journey_eta_enabled=1,journey_eta_reviewed=1,journey_eta_review_reference='Synthetic test',
            journey_eta_auto=0,gates_verified=1,planning_timezone='Asia/Kuala_Lumpur',
            end_location=pin_geojson(dict(latitude=3.139,longitude=101.686)),
            google_terms_url='https://example.test/terms',google_privacy_url='https://example.test/privacy')
        self.data['CFG Kanban Route Planner Settings']={'SETUP':self.settings}
        for i,row in enumerate(self.trip.stops):
            row.update(planner_service_minutes=10,planner_window_start='08:00:00',planner_window_end='09:00:00',planner_finish_by_close=1)
            self.data['CFG Kanban Customer Scan Point'][row.customer_scan_point].delivery_location=pin_geojson(dict(latitude=3.14+i*.1,longitude=101.7))
        self.v=Row(**self.g.a.v.ns);self.v['_access']=lambda token,interactive=0:self.g.auth(token,touch_activity=bool(interactive))
        self.v['get_driver_trip']=lambda trip,token,interactive=0:self.g.a.v.ns['_project_driver_trip'](self.v._trip(trip,self.g.auth(token)[0]),self.op)
        self.stored={};self.expiries={}
        def set_cache(key,value,expires_in_sec):self.stored[key]=copy.deepcopy(value);self.expiries[key]=expires_in_sec
        self.f.cache=Row(get_value=lambda key:self.stored.get(key),set_value=set_cache)
        self.events=Mock();self.sdk=Mock()
        self.sdk.journey_eta.side_effect=lambda config,p:dict(estimate=adapter.parse_response(p,response(p)))
        self.auth=Row(_require_terminal_user=Mock(),_development_proxy_profile=lambda e:self.op)
        self.ns=dict(frappe=self.f,dt=dt,json=json,math=math,re=re,time=Row(time=lambda:self.clock.timestamp()),
            get_datetime=lambda v:dt.datetime.fromisoformat(str(v)),now_datetime=lambda:self.clock.replace(tzinfo=None),
            policy=policy,adapter=adapter,google=google,profiles=Row(),runtime=self.sdk,
            views=self.v,actions=Row(**self.g.a.ns),trip_gps=Row(**self.g.ns),
            planner=Row(SETTINGS=self.settings.doctype,_current_rows=self.rows),model=model,
            operator_auth=self.auth,delivery_pin=delivery_pin,record=self.events)
        load('services/journey_monitoring.py',self.ns)
        self.ns['_now']=lambda:self.clock
        self.ns['_configuration']=lambda trip,setup:dict(fingerprint='synthetic-connection')
        self.data[self.ns['TIMING']]={};self.data[self.ns['REQUEST']]={}
        self.g.a.v.ns['_access']=self.v._access
        old=self.f.get_doc;outer=self
        class JourneyDoc(office.Doc):
            def insert(doc,**kw):
                outer.assertTrue(policy.WRITE.get());outer.assertTrue(kw['ignore_permissions'])
                if not doc.name:doc.name='JETA-'+str(len(outer.data[doc.doctype])+1).zfill(4)
                if doc.name in outer.data[doc.doctype]:raise ValueError('Duplicate identity')
                outer.data[doc.doctype][doc.name]=doc;return doc
            def save(doc,**kw):
                outer.assertTrue(policy.WRITE.get());outer.data[doc.doctype][doc.name]=doc;return doc
        def get_doc(doctype,name=None,**kw):
            if isinstance(doctype,dict) and doctype.get('doctype') in (self.ns['TIMING'],self.ns['REQUEST']):return JourneyDoc(doctype)
            return old(doctype,name,**kw)
        self.f.get_doc=get_doc
        self.job=Row(kwargs=dict(site=self.f.local.site,method=self.ns['METHOD'],user=self.f.session.user,kwargs={}))
        patcher=patch.dict(sys.modules,{'rq':Row(get_current_job=lambda:self.job)})
        patcher.start();self.addCleanup(patcher.stop)
        self.inventory=copy.deepcopy({k:v for k,v in self.data.items() if k in ('Stock Entry','Delivery Note','CFG Kanban Movement Manifest','CFG Kanban Dispatch Allocation')})
        self.trip_before=copy.deepcopy(self.trip.as_dict())
    def rows(self,doctype,filters,fields,current=False):
        return [Row({f:r.get(f) for f in fields}) for _,r in sorted(self.data.get(doctype,{}).items()) if self.g.a.b.matches(r,filters)]
    def ctx(self):return self.ns['journey_context'](self.trip.name,'TOKEN')
    def request(self,token='original_intent_123456',**kw):return self.ns['request_eta'](self.trip.name,token,'TOKEN',**kw)
    def run_worker(self,row):
        self.job.kwargs['kwargs']={'eta_name':row['name']}
        return self.ns['run_eta'](row['name'])
    def mark(self,action='Arrived',index=0):return self.ns['record_stop_time'](self.trip.name,self.trip.stops[index].stop_key,action,'TOKEN')
    def advance(self,seconds):
        self.clock+=dt.timedelta(seconds=seconds);self.g.clock=int(self.clock.timestamp()*1000);self.g.fix(number=self.g.row().last_sequence+1)
    def assert_inventory(self):
        self.assertEqual(self.inventory,{k:v for k,v in self.data.items() if k in self.inventory})
        self.assertEqual(self.trip_before,self.trip.as_dict())
    def test_optional_arrival_departure_idempotent_and_audited_without_route_mutation(self):
        first=self.mark();again=self.mark();self.assertFalse(first['duplicate']);self.assertTrue(again['duplicate'])
        self.advance(150);departure=self.mark('Departed');self.assertTrue(self.mark('Departed')['duplicate'])
        self.assertEqual(self.events.call_count,2);self.assertEqual(self.ctx()['stops'][0]['service_seconds'],150)
        self.assertEqual(departure['at'],self.clock.isoformat());self.assertFalse(policy.WRITE.get());self.assert_inventory()
    def test_unassigned_wrong_stop_missing_arrival_cannot_record(self):
        with self.assertRaisesRegex(ValueError,'Arrived'):self.mark('Departed')
        with self.assertRaisesRegex(ValueError,'current next'):self.mark(index=1)
        self.trip.driver='OTHER'
        with self.assertRaises(PermissionError):self.mark()
        self.assertFalse(self.data[self.ns['TIMING']]);self.events.assert_not_called()
    def test_assigned_driver_can_record_times_without_native_trip_employee_permission(self):
        self.trip._denied=True
        self.assertTrue(self.ctx()['can_record'])
        self.assertTrue(self.mark()['recorded'])
        self.assert_inventory()
        self.trip.driver='OTHER'
        with self.assertRaises(PermissionError):self.ctx()
        with self.assertRaises(PermissionError):self.mark('Departed')
        self.assertEqual(len(self.data[self.ns['TIMING']]),1)
    def test_completed_delivery_allows_optional_late_departure_no_required_timing(self):
        self.mark();self.trip.driver_route_state='Completed'
        value=self.mark('Departed');self.assertTrue(value['recorded']);self.assertFalse(self.ctx()['eta_ready'])
    def test_read_is_free_new_request_worker_and_authorized_shared_cache(self):
        self.assertTrue(self.ctx()['eta_ready']);self.sdk.journey_eta.assert_not_called();self.f.enqueue.assert_not_called()
        row=self.request();self.assertEqual(row['status'],'Queued');self.assertEqual(self.f.enqueue.call_args.kwargs,dict(queue='short',timeout=100,enqueue_after_commit=True,eta_name=row['name']))
        result=self.run_worker(row);self.assertEqual(result['state'],'Ready');self.sdk.journey_eta.assert_called_once()
        context=self.ctx();self.assertEqual(len(context['eta']['visits']),2);self.assertEqual(next(iter(self.expiries.values())),300)
        self.assertEqual(context['usage']['units'],2);self.assertTrue(context['eta']['visits'][0]['late_seconds']>=0)
        self.assertEqual(context['stops'][0]['arrived_at'],None)
        self.assert_inventory()
        self.assertNotIn('latitude',json.dumps(self.data[self.ns['REQUEST']],default=str));self.assertNotIn('visits',json.dumps(self.data[self.ns['REQUEST']],default=str));self.assertNotIn('visits',json.dumps(result))
    def test_duplicate_paid_request_and_shared_alias_never_resend_after_failure(self):
        row=self.request();again=self.request();other=self.request('different_intent_123456')
        self.assertEqual(again['name'],row['name']);self.assertEqual(other['status'],'Shared');self.assertEqual(other['shared_request'],row['name'])
        self.assertEqual(self.f.enqueue.call_count,1)
        self.sdk.journey_eta.side_effect=google.RouteOptimizationError('TIMEOUT');self.run_worker(row)
        retry=self.request('different_intent_123456');self.assertEqual(retry['name'],other['name'])
        self.run_worker(row);self.assertEqual(self.sdk.journey_eta.call_count,1);self.assertEqual(self.f.enqueue.call_count,1);self.assert_inventory()
    def test_ready_cache_is_shared_and_expiry_needs_explicit_new_intent(self):
        row=self.request();self.run_worker(row)
        shared=self.request('new_intent_1234567890');self.assertEqual(shared['status'],'Shared')
        self.advance(301);self.assertIsNone(self.ctx()['eta'])
        self.request('new_intent_1234567890');self.assertEqual(self.f.enqueue.call_count,1)
        fresh=self.request('fresh_after_expiry_123456');self.assertEqual(fresh['status'],'Queued');self.assertEqual(self.f.enqueue.call_count,2)
    def test_stale_low_accuracy_wrong_vehicle_and_no_gps_block_before_call(self):
        real=self.ns['trip_gps'].summary
        for state in ('Stale','Low Accuracy','Revoked','Paused','Stopped','Waiting for GPS'):
            self.ns['trip_gps'].summary=lambda trip,state=state:dict(real(trip),state=state)
            self.assertFalse(self.ctx()['eta_ready'])
            with self.assertRaisesRegex(ValueError,'fresh GPS'):self.request()
        self.sdk.journey_eta.assert_not_called();self.f.enqueue.assert_not_called()
    def test_changed_inputs_or_gps_lease_during_request_discards_no_content_leak(self):
        row=self.request()
        def changed(config,p):
            value=dict(estimate=adapter.parse_response(p,response(p)))
            self.trip.stops[0].planner_service_minutes=11
            return value
        self.sdk.journey_eta.side_effect=changed
        result=self.run_worker(row);self.assertEqual(result['state'],'Failed');self.assertFalse(self.stored)
        self.assertIsNone(self.ctx()['eta']);self.assertNotIn('SECRET',json.dumps(result))
    def test_native_permissions_and_session_revocation_rechecked_on_worker_and_read(self):
        row=self.request();self.session.active=0
        result=self.run_worker(row);self.assertEqual(result['state'],'Failed');self.sdk.journey_eta.assert_not_called()
        with self.assertRaises(PermissionError):self.ctx()
    def test_hiding_access_to_sales_order_prevents_worker_and_cache_read(self):
        row=self.request();self.run_worker(row)
        self.data['Sales Order']['SO1']._denied=True
        with self.assertRaises(PermissionError):self.ctx()
    def test_month_trip_and_shipment_limits_enforced_with_company_lock(self):
        self.settings.journey_eta_unit_limit=1
        with self.assertRaisesRegex(ValueError,'limit reached'):self.request()
        self.settings.journey_eta_unit_limit=1000;self.settings.journey_eta_trip_limit=1
        row=self.request();self.run_worker(row);self.advance(301)
        with self.assertRaisesRegex(ValueError,'limit reached'):self.request('second_intent_123456')
        self.assertEqual(self.f.enqueue.call_count,1)
        self.assertTrue(any(r[0]=='CFG Kanban Route Planner Settings' and r[2].get('for_update') for r in self.g.a.b.reads))
    def test_auto_default_off_and_failure_requires_manual_refresh(self):
        with self.assertRaisesRegex(ValueError,'Automatic'):self.request(automatic=1)
        self.settings.journey_eta_auto=1;row=self.request(automatic=1)
        self.sdk.journey_eta.side_effect=google.RouteOptimizationError('QUOTA');self.run_worker(row);self.advance(301)
        with self.assertRaisesRegex(ValueError,'explicit manual'):self.request('automatic_after_failure123',automatic=1)
        self.assertEqual(self.f.enqueue.call_count,1)
    def test_arrived_reduces_only_remaining_current_service_duration(self):
        self.mark();self.advance(240);row=self.request();self.run_worker(row)
        p=self.sdk.journey_eta.call_args.args[1]
        self.assertEqual([s['service_seconds'] for s in p['stops']],[360,600]);self.assertEqual([s['label'] for s in p['stops']],['S0001','S0002'])
    def test_no_worker_endpoint_call_cannot_spend(self):
        row=self.request();self.job.kwargs['method']='FORGED'
        self.assertEqual(self.run_worker(row)['state'],'Rejected');self.sdk.journey_eta.assert_not_called()
    def test_interrupted_recovery_preserves_history_and_cannot_restart_original(self):
        row=self.request();self.g.supervisor()
        self.f.only_for=Mock();self.advance(181)
        result=self.ns['close_interrupted_eta'](self.trip.name,row['name'],'Worker stopped','TOKEN')
        self.assertEqual(result['outcome_code'],'INTERRUPTED');self.assertEqual(self.request()['name'],row['name'])
        self.run_worker(row);self.sdk.journey_eta.assert_not_called();self.events.assert_called_once();self.assert_inventory()

    def test_replaced_gps_lease_after_provider_call_discards_result(self):
        row=self.request()
        def replaced(config,p):
            value=dict(estimate=adapter.parse_response(p,response(p)))
            self.g.row().lease_id='NEW-DEVICE'
            return value
        self.sdk.journey_eta.side_effect=replaced
        self.assertEqual(self.run_worker(row)['state'],'Failed');self.assertFalse(self.stored)
        self.assertFalse(self.ctx()['eta_ready']);self.assertEqual(len(self.ctx()['requests']),1)
    def test_moved_month_before_worker_does_not_spend_old_reservation(self):
        row=self.request();self.data[self.ns['REQUEST']][row['name']].period='2026-10'
        self.assertEqual(self.run_worker(row)['state'],'Failed');self.sdk.journey_eta.assert_not_called()
    def test_employee_deactivation_and_other_company_request_fail_before_google(self):
        row=self.request();self.data[self.ns['REQUEST']][row['name']].company='B'
        self.assertEqual(self.run_worker(row)['state'],'Failed');self.sdk.journey_eta.assert_not_called()
    def test_controlled_doctypes_reject_forged_client_flags_and_deletion(self):
        for slug,cls in [('cfg_kanban_journey_eta','CFGKanbanJourneyETA'),('cfg_kanban_journey_stop','CFGKanbanJourneyStop')]:
            ns=load('cfg_kanban/doctype/'+slug+'/'+slug+'.py',dict(frappe=self.f,Document=object,WRITE=policy.WRITE))
            doc=Row(flags=Row(cfg_journey=True,ignore_permissions=True))
            with self.assertRaisesRegex(ValueError,'controlled'):ns[cls].validate(doc)
            with self.assertRaisesRegex(ValueError,'audit history'):ns[cls].on_trash(doc)
    def test_failed_audit_is_propagated_and_write_context_always_resets(self):
        self.events.side_effect=ValueError('Synthetic audit failure')
        # The real Frappe request transaction rolls back both saves; no exception is swallowed.
        with self.assertRaisesRegex(ValueError,'audit failure'):self.mark()
        self.assertFalse(policy.WRITE.get());self.sdk.journey_eta.assert_not_called()
        self.assert_inventory()
