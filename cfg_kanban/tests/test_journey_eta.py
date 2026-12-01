"""Synthetic Google traffic contract. No external HTTP, billing or GPS."""
import copy
import datetime as dt
import json
import os
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
from cfg_kanban.integrations import google_journey_eta as eta
from cfg_kanban.integrations import google_route_helper as helper
from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.integrations import journey_policy
from cfg_kanban.tests import test_google_route_runtime as fixtures


def payload():
    return dict(start_time='2026-12-01T23:55:00+00:00',origin=dict(latitude=3.139,longitude=101.687),
        return_location=dict(latitude=3.14,longitude=101.68),avoid_tolls=False,avoid_highways=False,avoid_ferries=True,
        stops=[dict(label=f'S{i:04d}',pin=dict(latitude=3+i*.01,longitude=101.7),
            service_seconds=600,opens_at='2026-12-01T23:55:00+00:00') for i in (1,2)])


def response(p=None):
    p=p or payload();time=eta.model.timestamp(p['start_time']);visits=[];transitions=[]
    for i,s in enumerate(p['stops']):
        transitions.append(dict(startTime=time.isoformat(),travelDuration='300s',travelDistanceMeters=1200,totalDuration='300s'))
        time+=dt.timedelta(seconds=300)
        visits.append(dict(shipmentIndex=i,shipmentLabel=s['label'],startTime=time.isoformat()))
        time+=dt.timedelta(seconds=s['service_seconds'])
    transitions.append(dict(startTime=time.isoformat(),travelDuration='300s',travelDistanceMeters=1200,totalDuration='300s'))
    return dict(routes=[dict(vehicleLabel='V0001',vehicleStartTime=p['start_time'],vehicleEndTime=(time+dt.timedelta(seconds=300)).isoformat(),visits=visits,transitions=transitions)])


class TestJourneyETA(unittest.TestCase):
    def test_fixed_order_mandatory_traffic_no_geometry_crosses_utc_midnight(self):
        p=payload();b=eta.build_request(p)
        self.assertTrue(b['considerRoadTraffic']);self.assertFalse(b['populatePolylines']);self.assertFalse(b['populateTransitionPolylines'])
        self.assertEqual(b['model']['precedenceRules'],[dict(firstIndex=0,secondIndex=1,firstIsDelivery=True,secondIsDelivery=True)])
        self.assertTrue(all('penaltyCost' not in s for s in b['model']['shipments']))
        r=eta.parse_response(p,response(p));self.assertEqual(len(r['visits']),2);self.assertEqual(r['drive_seconds'],900);self.assertEqual(r['distance_meters'],3600)
        self.assertIn('2026-12-02',r['return_at'])
    def test_rejects_private_unbounded_and_nonfinite_input_before_network(self):
        for key,value in [('customer','SECRET'),('origin',dict(latitude=float('nan'),longitude=0)),('stops',[]),('avoid_tolls','yes')]:
            p=payload();p[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):eta.build_request(p)
        for seconds in [-1,True,600.1,28801,float('inf')]:
            p=payload();p['stops'][0]['service_seconds']=seconds
            with self.assertRaises(ValueError):eta.build_request(p)
    def test_rejects_skips_reordering_wrong_lorry_missing_and_false_times(self):
        mutations=[lambda r:r.update(skippedShipments=[{}]),lambda r:r['routes'][0]['visits'].reverse(),
            lambda r:r['routes'][0].update(vehicleLabel='V2'),lambda r:r['routes'][0]['transitions'].pop(),
            lambda r:r['routes'][0]['visits'][0].update(startTime='2026-12-01T12:00:00Z'),
            lambda r:r['routes'][0]['transitions'][0].update(travelDistanceMeters=float('nan'))]
        for fn in mutations:
            r=response();fn(r)
            with self.subTest(fn=fn),self.assertRaises((ValueError,KeyError)):eta.parse_response(payload(),r)
    def test_traffic_missing_or_infeasible_is_displayed_as_risk(self):
        r=response();r['routes'][0]['transitions'][0]['trafficInfoUnavailable']=True;r['routes'][0]['hasTrafficInfeasibilities']=True
        value=eta.parse_response(payload(),r);self.assertTrue(value['traffic_unavailable']);self.assertTrue(value['traffic_infeasible'])
    def test_normalized_protocol_is_allowlisted_and_revalidated(self):
        value=eta.parse_response(payload(),response());eta.validate_result(payload(),value)
        for fn in [lambda r:r.update(polyline='SECRET'),lambda r:r['visits'].reverse(),lambda r:r.update(traffic_unavailable='true'),lambda r:r['visits'][0].update(end_time=r['visits'][0]['start_time'])]:
            r=copy.deepcopy(value);fn(r)
            with self.assertRaises(ValueError):eta.validate_result(payload(),r)
    def test_policy_default_off_and_requires_distinct_live_gps_review(self):
        d={};self.assertEqual(journey_policy.validate(d)['journey_eta_interval'],300)
        d.update(journey_enabled=1,journey_eta_enabled=1)
        with self.assertRaisesRegex(ValueError,'live driver GPS'):journey_policy.validate(d)
        d.update(journey_eta_reviewed=1,journey_eta_review_reference='Synthetic scope',google_terms_url='https://example.test/terms',google_privacy_url='https://example.test/privacy')
        journey_policy.validate(d)
        d['journey_eta_interval']=299
        with self.assertRaises(ValueError):journey_policy.validate(d)


class TestJourneyRuntime(unittest.TestCase):
    def setUp(self):
        self.h=fixtures.TestGoogleRuntime();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.p=payload();self.value=eta.parse_response(self.p,response(self.p))
        self.message=dict(protocol=runtime.PROTOCOL,operation='eta',project='cfg-route-test',credentials_file=str(self.h.credentials),credential_fingerprint=self.h.configuration['credential_fingerprint'],model=self.p)
    def envelope(self):
        return dict(protocol=runtime.PROTOCOL,ok=True,operation='eta',runtime=self.h.runtime_info,estimate=self.value,imdsv2_verified=True)
    def test_real_helper_uses_one_bounded_post_and_verified_imdsv2(self):
        client=Mock(imdsv2_verified=True);client._post_body.return_value=response(self.p)
        with patch.object(helper,'_runtime_info',return_value=self.h.runtime_info),patch.object(google,'GoogleRouteOptimizer',return_value=client):
            result=helper.handle(self.message)
        self.assertEqual(result,self.envelope());client._post_body.assert_called_once_with(eta.build_request(self.p));client.solve.assert_not_called()
    def test_parent_revalidates_and_rejects_false_imdsv2_and_private_fields(self):
        with patch.object(runtime,'_exchange',return_value=self.envelope()):
            self.assertEqual(runtime.journey_eta(self.h.configuration,self.p)['estimate'],self.value)
        for field,value in [('imdsv2_verified',False),('raw','SECRET')]:
            envelope=copy.deepcopy(self.envelope());envelope[field]=value
            with patch.object(runtime,'_exchange',return_value=envelope),self.assertRaises(google.RouteOptimizationError):runtime.journey_eta(self.h.configuration,self.p)
        with patch.object(runtime,'_exchange') as call,self.assertRaises(ValueError):runtime.journey_eta(self.h.configuration,dict(self.p,customer='SECRET'))
        call.assert_not_called()
    @unittest.skipUnless(os.environ.get('CFG_GOOGLE_TEST_PYTHON'),'Requires separate pinned SDK fixture')
    def test_real_isolated_sdk_child_all_http_intercepted(self):
        root=Path(runtime.__file__).resolve().parents[2]
        self.h.script.write_text(f"import sys,json\nsys.path.insert(0,{str(root)!r})\n"
            "import requests\nfrom cfg_kanban.tests.test_google_route_runtime import TestIMDSv2SDK\n"
            "from cfg_kanban.tests.test_journey_eta import payload,response\n"
            "from cfg_kanban.integrations import google_route_optimizer as google\n"
            "from cfg_kanban.integrations.google_route_helper import main\n"
            "case=TestIMDSv2SDK();case.setUp()\n"
            "def send(session,request,**kwargs):\n"
            " if request.url==google.ENDPOINT.format(project='cfg-route-test'):\n"
            "  body=json.loads(request.body);assert body['considerRoadTraffic'];assert not body['populatePolylines']\n"
            "  result=requests.Response();result.status_code=200;result._content=json.dumps(response()).encode();result._content_consumed=True;return result\n"
            " return case.send(request,**kwargs)\n"
            "requests.sessions.Session.send=send\nmain()\n")
        config=runtime.read_configuration(dict(self.h.conf,cfg_google_route_python=os.environ['CFG_GOOGLE_TEST_PYTHON']))
        with patch.object(runtime,'HELPER',self.h.script):result=runtime.journey_eta(config,self.p)
        self.assertEqual(result['estimate'],self.value);self.assertTrue(result['imdsv2_verified']);self.assertNotIn('FAKE',json.dumps(result))

    def test_eta_preserves_safe_transport_error_codes_and_rejects_unverified_imdsv2(self):
        client=Mock(imdsv2_verified=True)
        with patch.object(helper,'_runtime_info',return_value=self.h.runtime_info),patch.object(google,'GoogleRouteOptimizer',return_value=client):
            for code in ('QUOTA','TIMEOUT','AUTHENTICATION'):
                client._post_body.side_effect=google.RouteOptimizationError(code)
                with self.assertRaises(google.RouteOptimizationError) as error:helper.handle(self.message)
                self.assertEqual(error.exception.code,code)
            client._post_body.side_effect=None;client._post_body.return_value=response(self.p);client.imdsv2_verified=False
            with self.assertRaises(google.RouteOptimizationError) as error:helper.handle(self.message)
            self.assertEqual(error.exception.code,'AUTHENTICATION')
