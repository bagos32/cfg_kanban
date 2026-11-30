"""Real road contract + synthetic provider data. No network, key or production records."""
import copy
import datetime as dt
import unittest
from cfg_kanban.integrations import google_road_details as road
from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.tests.test_google_route_optimizer import payload,response_for


def policy(**values):
    result=dict(traffic=True,costs_configured=True,currency='MYR',cost_per_km=1.5,
        cost_per_hour=24,toll_allowance=8,avoid_tolls=False,avoid_highways=False,avoid_ferries=True)
    result.update(values);return result


def response(source):
    raw=response_for(source);route=raw['routes'][0];rows=[]
    current=road.model.timestamp(source['start_time'])
    visits={r['label']:r for r in source['shipments']}
    service_total=0;wait_total=0
    for i in range(len(source['shipments'])+1):
        next_time=road.model.timestamp(route['visits'][i]['startTime'] if i<len(route['visits']) else route['vehicleEndTime'])
        total=(next_time-current).total_seconds();waiting=total-600;wait_total+=waiting
        rows.append(dict(startTime=current.isoformat(),travelDuration='600s',waitDuration=f'{waiting}s',totalDuration=f'{total}s',
            travelDistanceMeters=10000,routePolyline=dict(points='_p~iF~ps|U_ulLnnqC_mqNvxq`@')))
        current=next_time
        if i<len(source['shipments']):
            service=visits[route['visits'][i]['shipmentLabel']]['service_seconds'];service_total+=service
            current+=dt.timedelta(seconds=service)
    total_seconds=1800+wait_total+service_total
    options=source.get('road_options') or policy()
    km_rate=options['cost_per_km'] if options['costs_configured'] else 1
    hour_rate=options['cost_per_hour'] if options['costs_configured'] else 0
    route.update(transitions=rows,metrics=dict(travelDistanceMeters=30000,travelDuration='1800s',
        waitDuration=f'{wait_total}s',visitDuration=f'{service_total}s',totalDuration=f'{total_seconds}s'),
        routeTotalCost=30*km_rate+total_seconds/3600*hour_rate,
        routeCosts={'model.vehicles.cost_per_kilometer':30*km_rate,'model.vehicles.cost_per_hour':total_seconds/3600*hour_rate})
    return raw


class TestRoadDetails(unittest.TestCase):
    def setUp(self):self.source=payload();self.source['road_options']=policy()
    def test_geometry_traffic_cost_and_avoidance_are_requested_without_business_fields(self):
        request=google.build_request(self.source,'DEFAULT_SOLVE');vehicle=request['model']['vehicles'][0]
        self.assertTrue(request['considerRoadTraffic']);self.assertTrue(request['populateTransitionPolylines'])
        self.assertEqual(vehicle['costPerKilometer'],1.5);self.assertEqual(vehicle['costPerHour'],24)
        self.assertEqual(vehicle['routeModifiers'],dict(avoidTolls=False,avoidHighways=False,avoidFerries=True))
        self.assertNotIn('MYR',str(request));self.assertNotIn('toll_allowance',str(request))
    def test_complete_normalization_preserves_road_legs_and_real_cost_breakdown(self):
        raw=response(self.source);before=copy.deepcopy(raw);result=google.parse_response(self.source,raw)
        self.assertEqual(google.validate_proposal(self.source,result)['vehicle_label'],'V0001')
        self.assertEqual(raw,before);details=result['road'];self.assertEqual(len(details['legs']),3)
        self.assertEqual(details['summary']['distance_meters'],30000)
        self.assertEqual(details['operating_cost'],dict(currency='MYR',distance_cost=45,crew_time_cost=20,toll_allowance=8,estimated_total=73))
        self.assertEqual(details['objective_cost'],65);self.assertFalse(details['timing_warning'])
    def test_unconfigured_costs_are_unknown_and_distance_objective_is_explicit(self):
        self.source['road_options']=policy(costs_configured=False,currency='',cost_per_km=0,cost_per_hour=0,toll_allowance=0)
        self.assertEqual(google.build_request(self.source)['model']['vehicles'][0]['costPerKilometer'],1)
        self.assertIsNone(google.parse_response(self.source,response(self.source))['road']['operating_cost'])
    def test_polyline_decoder_rejects_truncation_non_ascii_impossible_coordinates_and_excess(self):
        self.assertEqual(road.points('_p~iF~ps|U_ulLnnqC_mqNvxq`@'),3)
        for value in ('_', '☃', '_p~iF~ps|U_' ,'z'*180001):
            with self.subTest(value=value[:20]),self.assertRaises(ValueError):road.points(value)
    def test_moving_leg_never_falls_back_to_a_straight_line(self):
        raw=response(self.source);raw['routes'][0]['transitions'][0]['routePolyline']={}
        with self.assertRaisesRegex(ValueError,'road path'):google.parse_response(self.source,raw)
    def test_bad_metrics_negative_values_missing_legs_and_unknown_costs_fail_closed(self):
        for mutate in (lambda r:r['transitions'].pop(),lambda r:r['metrics'].update(travelDistanceMeters=-1),
            lambda r:r['metrics'].update(travelDuration='9999s'),lambda r:r.update(routeTotalCost=float('nan')),
            lambda r:r['transitions'][0].update(travelDuration='-1s'),lambda r:r.update(routeCosts={'CUSTOM':2}),
            lambda r:r['transitions'][0].update(trafficInfoUnavailable='false')):
            raw=response(self.source);mutate(raw['routes'][0])
            with self.subTest(mutation=mutate),self.assertRaises(ValueError):google.parse_response(self.source,raw)
    def test_traffic_infeasibility_is_reported_without_pretending_schedule_is_safe(self):
        raw=response(self.source);route=raw['routes'][0];route['hasTrafficInfeasibilities']=True
        route['transitions'][0]['travelDuration']='900s';route['metrics']['travelDuration']='2100s'
        result=google.parse_response(self.source,raw)
        self.assertTrue(result['road']['traffic_infeasible']);self.assertTrue(result['road']['timing_warning'])
        google.validate_proposal(self.source,result)
    def test_missing_traffic_is_retained_per_leg(self):
        raw=response(self.source);raw['routes'][0]['transitions'][1]['trafficInfoUnavailable']=True
        self.assertTrue(google.parse_response(self.source,raw)['road']['legs'][1]['traffic_unavailable'])
    def test_tampered_normalized_geometry_summary_labels_or_cost_cannot_cross_pipe(self):
        for mutate in (lambda r:r['legs'][0].update(polyline='_'),lambda r:r['summary'].update(distance_meters=1),
            lambda r:r['legs'][0].update(to_label='PRIVATE'),lambda r:r['operating_cost'].update(estimated_total=0),
            lambda r:r.update(raw='SENSITIVE')):
            result=google.parse_response(self.source,response(self.source));mutate(result['road'])
            with self.assertRaises((ValueError,KeyError)):google.validate_proposal(self.source,result)
    def test_customer_service_defaults_validate_without_requiring_assistance_everywhere(self):
        road.validate_service_times(dict(planner_standard_service_minutes=20))
        road.validate_service_times(dict(planner_standard_service_minutes=20,planner_assisted_service_minutes=10))
        for values in (dict(planner_assisted_service_minutes=10),dict(planner_standard_service_minutes=-1),dict(planner_standard_service_minutes=10,planner_assisted_service_minutes=-5)):
            with self.assertRaises(ValueError):road.validate_service_times(values)
    def test_road_option_injection_invalid_costs_and_ambiguous_switches_are_rejected(self):
        for values in (dict(traffic='true'),dict(cost_per_km=-1),dict(currency='UNKNOWN'),dict(raw='private'),
            dict(cost_per_km=0,cost_per_hour=0),dict(cost_per_km=float('inf'))):
            self.source['road_options']=policy(**values)
            with self.assertRaises(ValueError):google.build_request(self.source)


if __name__=='__main__':unittest.main()
