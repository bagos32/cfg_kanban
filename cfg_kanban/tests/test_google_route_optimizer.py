"""Synthetic models and intercepted HTTP only; no Google project, token or live solve."""
import copy
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from cfg_kanban.integrations import google_route_optimizer as g
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.tests.test_route_planner_model import snapshot

try:
    import google.auth.aws as aws
    from google.auth.credentials import Credentials
    import google.auth.transport.requests as transport
    import requests
    SDK = True
except ImportError:
    SDK = False


def credential_info():
    return dict(type='external_account', universe_domain='googleapis.com',
        audience='//iam.googleapis.com/projects/123456789012/locations/global/workloadIdentityPools/cfg-route-test/providers/aws-test',
        subject_token_type='urn:ietf:params:aws:token-type:aws4_request', token_url='https://sts.googleapis.com/v1/token',
        credential_source=copy.deepcopy(g.AWS_SOURCE), service_account_impersonation_url=
        'https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/cfg-route-worker@cfg-route-test.iam.gserviceaccount.com:generateAccessToken')


def payload():
    return model.readiness(snapshot())['model']


def response_for(source):
    result = model.mock_solve(source)
    indexes = {row['label']: i for i,row in enumerate(source['shipments'])}
    visits = [dict(shipmentLabel=row['shipment_label'],startTime=row['start_time'],
        visitType='DELIVER_SHIPMENT', **({'shipmentIndex':indexes[row['shipment_label']]}
            if indexes[row['shipment_label']] else {})) for row in result['visits']]
    return dict(routes=[dict(vehicleLabel='V0001',vehicleStartTime=source['start_time'],
        vehicleEndTime=result['end_time'],visits=visits,metrics={'travelDistanceMeters':12345},
        routeTotalCost=123)],metrics={'performedShipmentCount':2})


class TestGoogleRouteModel(unittest.TestCase):
    def test_google_request_keeps_exact_dates_capacity_windows_and_nonzero_objective(self):
        source=payload();before=copy.deepcopy(source);request=g.build_request(source)
        self.assertEqual(request['solvingMode'],'VALIDATE_ONLY')
        self.assertEqual(request['timeout'],'20s');self.assertEqual(source,before)
        actual=request['model'];vehicle=actual['vehicles'][0]
        self.assertEqual(actual['globalStartTime'],'2026-11-22T08:00:00+08:00')
        self.assertEqual(actual['globalEndTime'],'2026-11-22T18:00:00+08:00')
        self.assertEqual(vehicle['costPerKilometer'],1)
        self.assertEqual(vehicle['loadLimits'],{'grams':{'maxLoad':'100000'}})
        self.assertEqual(vehicle['startTimeWindows'],[dict(startTime=source['start_time'],endTime=source['start_time'])])
        self.assertEqual(actual['shipments'][0]['loadDemands'],{'grams':{'amount':'4500'}})
        visit=actual['shipments'][0]['deliveries'][0]
        self.assertEqual(visit['duration'],'600s')
        self.assertEqual(visit['timeWindows'][0]['endTime'],'2026-11-22T17:20:00+08:00')
        for shipment in actual['shipments']:
            self.assertNotIn('penaltyCost',shipment);self.assertEqual(shipment['allowedVehicleIndices'],[0])
        for private in ('PRIVATE-SO','PRIVATE-SKU','Private shop','STOP_KEY','TRIP'):
            self.assertNotIn(private,model.encode(request))
        self.assertFalse(request['populatePolylines']);self.assertFalse(request['populateTransitionPolylines'])
    def test_planned_order_has_explicit_delivery_precedences(self):
        source=payload();source['preserve_order']=True
        self.assertEqual(g.build_request(source)['model']['precedenceRules'],[
            dict(firstIndex=0,secondIndex=1,firstIsDelivery=True,secondIsDelivery=True)])
        source['preserve_order']=False
        self.assertNotIn('precedenceRules',g.build_request(source)['model'])
    def test_shared_pin_keeps_two_distinct_mandatory_visits(self):
        source=payload();source['shipments'][1]['arrival_location']=source['shipments'][0]['arrival_location']
        self.assertEqual([r['label'] for r in g.build_request(source)['model']['shipments']],['S0001','S0002'])
    def test_business_fields_cannot_be_forwarded_as_model_or_visit_metadata(self):
        for where in ('model','visit'):
            source=payload()
            (source if where=='model' else source['shipments'][0])['customer_name']='PRIVATE CUSTOMER'
            with self.assertRaises(ValueError):g.build_request(source)
    def test_invalid_model_fields_fail_before_network(self):
        mutations=[lambda p:p.update(vehicle_label='REAL LORRY'),lambda p:p.update(preserve_order='false'),
            lambda p:p.update(end_time='2026-11-23T18:00:00+08:00'),
            lambda p:p.update(start_time='2026-11-22T08:00:00'),
            lambda p:p.update(capacity_grams=100),lambda p:p.update(capacity_grams=float('nan')),
            lambda p:p['start_location'].update(latitude=91),
            lambda p:p.update(shipments=[]),lambda p:p.update(shipments=p['shipments']*26),
            lambda p:p['shipments'][0].update(label='PRIVATE-SO'),
            lambda p:p['shipments'][0].update(service_seconds=True),
            lambda p:p['shipments'][0].update(load_grams=-1),
            lambda p:p['shipments'][0].update(latest_start='2026-11-22T18:00:00+08:00')]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                source=payload();mutate(source)
                with self.assertRaises(ValueError):g.build_request(source)
        with self.assertRaises(ValueError):g.build_request(payload(),'UNKNOWN')
    def test_response_handles_omitted_zero_index_and_drops_google_metrics(self):
        source=payload();raw=response_for(source);before=copy.deepcopy(raw)
        result=g.parse_response(source,raw)
        self.assertEqual(model.validate_proposal(source,result),['S0002','S0001'])
        self.assertEqual(set(result),{'vehicle_label','visits','skipped_shipments','end_time'})
        self.assertNotIn('travelDistanceMeters',model.encode(result));self.assertEqual(raw,before)
    def test_unknown_missing_duplicate_mismatched_indexes_or_pickups_are_rejected(self):
        mutations=[lambda r:r.update(routes=[]),lambda r:r['routes'].append(copy.deepcopy(r['routes'][0])),
            lambda r:r['routes'][0].update(vehicleLabel='V0002'),
            lambda r:r['routes'][0].update(vehicleIndex=True),
            lambda r:r['routes'][0]['visits'].pop(),
            lambda r:r['routes'][0]['visits'].__setitem__(1,copy.deepcopy(r['routes'][0]['visits'][0])),
            lambda r:r['routes'][0]['visits'][0].update(shipmentIndex=0),
            lambda r:r['routes'][0]['visits'][0].update(shipmentIndex=True),
            lambda r:r['routes'][0]['visits'][0].update(shipmentIndex=999),
            lambda r:r['routes'][0]['visits'][0].update(shipmentLabel='PRIVATE'),
            lambda r:r['routes'][0]['visits'][0].update(isPickup=True),
            lambda r:r['routes'][0]['visits'][0].update(visitType='PICKUP_SHIPMENT'),
            lambda r:r['routes'][0]['visits'][0].update(visitRequestIndex=1),
            lambda r:r.update(skippedShipments=[{'index':0}])]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                raw=response_for(payload());mutate(raw)
                with self.assertRaises(ValueError):g.parse_response(payload(),raw)
    def test_late_or_invalid_times_and_changed_planned_order_are_rejected(self):
        for field,value in [('startTime','2026-11-22T19:00:00+08:00'),('startTime',None)]:
            raw=response_for(payload());raw['routes'][0]['visits'][0][field]=value
            with self.assertRaises(ValueError):g.parse_response(payload(),raw)
        for field in ('vehicleStartTime','vehicleEndTime'):
            raw=response_for(payload());raw['routes'][0][field]='2026-11-23T08:00:00+08:00'
            with self.assertRaises(ValueError):g.parse_response(payload(),raw)
        source=payload();raw=response_for(source);source['preserve_order']=True
        with self.assertRaisesRegex(ValueError,'Planned Order'):g.parse_response(source,raw)
    def test_google_warning_920_is_not_silently_accepted_or_copied_to_an_error(self):
        raw=response_for(payload());raw['validationErrors']=[dict(code=920,errorMessage='SECRET TOKEN')]
        with self.assertRaises(g.RouteOptimizationError) as error:g.parse_response(payload(),raw)
        self.assertEqual(error.exception.code,'VALIDATION');self.assertNotIn('SECRET',str(error.exception))


class TestGoogleRouteConfiguration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'credentials.json'
        self.conf=dict(cfg_google_route_probe_enabled=1,cfg_google_route_project_id='cfg-route-test',
            cfg_google_route_credentials_file=str(self.path))
        self.write(credential_info())
    def write(self,info):
        self.path.write_text(json.dumps(info));self.path.chmod(0o600)
    def test_enabled_approved_aws_configuration_has_only_own_identity_fingerprint(self):
        config=g.read_configuration(self.conf)
        self.assertEqual(config['project'],'cfg-route-test')
        self.assertEqual(config['service_account'],'cfg-route-worker@cfg-route-test.iam.gserviceaccount.com')
        self.assertEqual(len(config['fingerprint']),64)
        self.assertNotIn('credentials_file',config)
    def test_default_off_requires_no_credential_file(self):
        for value in (None,0,'0',False,'true'):
            self.path.unlink(missing_ok=True)
            self.conf['cfg_google_route_probe_enabled']=value
            with self.assertRaises(g.RouteOptimizationError) as error:g.read_configuration(self.conf)
            self.assertEqual(error.exception.code,'DISABLED')
    def test_absolute_existing_bounded_owner_controlled_file_is_required(self):
        for value in ('relative.json','/missing/file.json',None):
            conf={**self.conf,'cfg_google_route_credentials_file':value}
            with self.assertRaises(g.RouteOptimizationError):g.read_configuration(conf)
        self.path.chmod(0o666)
        with self.assertRaises(g.RouteOptimizationError):g.read_configuration(self.conf)
        self.path.chmod(0o600);self.path.write_bytes(b'x'*(g.MAX_CREDENTIAL_BYTES+1))
        with self.assertRaises(g.RouteOptimizationError):g.read_configuration(self.conf)
    def test_untrusted_tokens_urls_universes_keys_or_executables_are_not_loadable(self):
        mutations=[lambda c:c.update(type='service_account',private_key='PRIVATE'),
            lambda c:c.update(token_url='https://attacker.invalid/token'),
            lambda c:c.update(universe_domain='attacker.invalid'),
            lambda c:c.update(audience='//iam.googleapis.com/projects/PROJECT_ID/locations/global/workloadIdentityPools/test/providers/test'),
            lambda c:c.update(service_account_impersonation_url=c['service_account_impersonation_url'].replace('cfg-route-test.iam','other-project.iam')),
            lambda c:c['credential_source'].update(url='http://attacker.invalid/credentials'),
            lambda c:c['credential_source'].update(executable={'command':'unsafe'}),
            lambda c:c['credential_source'].pop('imdsv2_session_token_url'),
            lambda c:c.update(client_secret='PRIVATE')]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                info=credential_info();mutate(info);self.write(info)
                with self.assertRaises(g.RouteOptimizationError) as error:g.read_configuration(self.conf)
                self.assertEqual(error.exception.code,'CONFIGURATION')
                self.assertNotIn('PRIVATE',str(error.exception))
    def test_fingerprint_changes_with_connection_identity_not_json_whitespace(self):
        first=g.read_configuration(self.conf)['fingerprint']
        self.path.write_text(json.dumps(credential_info(),indent=4))
        self.assertEqual(first,g.read_configuration(self.conf)['fingerprint'])
        info=credential_info();info['audience']=info['audience'].replace('aws-test','aws-other');self.write(info)
        self.assertNotEqual(first,g.read_configuration(self.conf)['fingerprint'])


@unittest.skipUnless(SDK,'Optional google_route SDK extra is needed for real transport contract tests')
class TestGoogleRouteHTTP(unittest.TestCase):
    def setUp(self):
        self.calls=[];self.auth_failure=None;self.http_failure=None;self.status=200;self.body=b'{}'
        self.transports=[]
        outer=self
        class FakeCredentials(Credentials):
            def refresh(self,request):
                if outer.auth_failure:raise outer.auth_failure
                self.token='SENSITIVE-TEST-TOKEN'
                self.expiry=dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)+dt.timedelta(hours=1)
        class NoNetworkAdapter(requests.adapters.BaseAdapter):
            def send(self,request,**kwargs):
                outer.calls.append((request,kwargs))
                if outer.http_failure:raise outer.http_failure
                result=requests.Response();result.status_code=outer.status;result._content=outer.body
                result._content_consumed=True;result.url=request.url
                return result
            def close(self):pass
        real_init=transport.AuthorizedSession.__init__
        def session(obj,credentials,*,auth_request,max_refresh_attempts):
            self.assertEqual(max_refresh_attempts,0)
            real_init(obj,credentials,auth_request=auth_request,max_refresh_attempts=max_refresh_attempts)
            obj.mount('https://',NoNetworkAdapter());obj.mount('http://',NoNetworkAdapter())
        def request():
            result=Mock();result.session=Mock();self.transports.append(result);return result
        patches=[patch.object(aws.Credentials,'from_info',return_value=FakeCredentials()),
            patch.object(transport.AuthorizedSession,'__init__',new=session),patch.object(transport,'Request',side_effect=request)]
        for item in patches:item.start();self.addCleanup(item.stop)
        config=dict(project='cfg-route-test',credentials=credential_info())
        self.client=g.GoogleRouteOptimizer(config)
    def test_real_authorized_session_sends_one_validation_request_with_no_erp_data(self):
        self.assertEqual(self.client.validate(payload()),{'validated':True})
        self.assertEqual(len(self.calls),1)
        request,options=self.calls[0]
        self.assertEqual(request.url,g.ENDPOINT.format(project='cfg-route-test'))
        self.assertEqual(request.headers['X-Goog-User-Project'],'cfg-route-test')
        self.assertEqual(request.headers['Authorization'],'Bearer SENSITIVE-TEST-TOKEN')
        self.assertEqual(json.loads(request.body)['solvingMode'],'VALIDATE_ONLY')
        self.assertLessEqual(options['timeout'],35)
        self.transports[0].session.close.assert_called_once()
    def test_solve_is_transient_and_uses_the_same_validated_mapping(self):
        self.body=json.dumps(response_for(payload())).encode()
        result=self.client.solve(payload())
        self.assertEqual(model.validate_proposal(payload(),result),['S0002','S0001'])
        self.assertEqual(json.loads(self.calls[0][0].body)['solvingMode'],'DEFAULT_SOLVE')
        self.assertNotIn('routeTotalCost',model.encode(result))
    def test_http_errors_and_redirects_never_retry_or_expose_provider_body(self):
        for status,code in ((302,'HTTP'),(400,'VALIDATION'),(401,'AUTHENTICATION'),(403,'PERMISSION'),
                (408,'TIMEOUT'),(429,'QUOTA'),(500,'HTTP'),(504,'TIMEOUT')):
            with self.subTest(status=status):
                self.calls.clear();self.status=status;self.body=b'SENSITIVE-TEST-TOKEN'
                with self.assertRaises(g.RouteOptimizationError) as error:self.client.validate(payload())
                self.assertEqual(error.exception.code,code);self.assertEqual(len(self.calls),1)
                self.assertNotIn('SENSITIVE',str(error.exception))
    def test_invalid_json_shape_oversize_and_warning_fail_closed(self):
        for body in (b'not json',b'[]',b'{"error":"SENSITIVE"}',b'{"validationErrors":{}}',b'x'*(g.MAX_RESPONSE_BYTES+1),
                json.dumps({'validationErrors':[{'code':920,'errorMessage':'SENSITIVE'}]}).encode(),
                json.dumps(response_for(payload())).encode()):
            self.body=body
            with self.assertRaises(g.RouteOptimizationError):self.client.validate(payload())
    def test_authentication_and_transport_failures_have_only_safe_messages(self):
        self.auth_failure=RuntimeError('SENSITIVE-TEST-TOKEN')
        with self.assertRaises(g.RouteOptimizationError) as error:self.client.validate(payload())
        self.assertEqual(error.exception.code,'AUTHENTICATION');self.assertNotIn('SENSITIVE',str(error.exception))
        self.transports[-1].session.close.assert_called_once();self.assertEqual(self.calls,[])
        self.auth_failure=None
        for failure,code in ((requests.exceptions.Timeout('SENSITIVE'),'TIMEOUT'),
                (requests.exceptions.ConnectionError('SENSITIVE'),'HTTP')):
            self.http_failure=failure
            with self.assertRaises(g.RouteOptimizationError) as error:self.client.validate(payload())
            self.assertEqual(error.exception.code,code);self.assertNotIn('SENSITIVE',str(error.exception))
    def test_elapsed_total_deadline_stops_before_a_request(self):
        with patch.object(g.time,'monotonic',side_effect=[0,61]):
            with self.assertRaises(g.RouteOptimizationError) as error:self.client.validate(payload())
        self.assertEqual(error.exception.code,'TIMEOUT');self.assertEqual(self.calls,[])
    def test_missing_sdk_is_reported_without_a_network_attempt(self):
        import builtins
        original=builtins.__import__
        def no_sdk(name,*args,**kwargs):
            if name=='google.auth':raise ImportError('missing')
            return original(name,*args,**kwargs)
        with patch.object(builtins,'__import__',side_effect=no_sdk):
            with self.assertRaises(g.RouteOptimizationError) as error:self.client.validate(payload())
        self.assertEqual(error.exception.code,'DEPENDENCY');self.assertEqual(self.calls,[])


@unittest.skipUnless(SDK,'Optional Google SDK is needed for credential-loader contract coverage')
class TestGoogleSDKCredentialContract(unittest.TestCase):
    def test_real_aws_loader_accepts_the_reviewed_imdsv2_format_without_discovery_or_network(self):
        with patch.object(requests.sessions.Session,'send',side_effect=AssertionError('No live network')):
            credentials=aws.Credentials.from_info(credential_info(),scopes=[g.SCOPE])
        self.assertEqual(credentials.service_account_email,'cfg-route-worker@cfg-route-test.iam.gserviceaccount.com')
        self.assertFalse(credentials.requires_scopes)
        self.assertIsNone(credentials.token)


if __name__=='__main__':unittest.main()
