"""Bounded traffic estimates in a fixed stop order; no map content or persistence."""
import datetime as dt
import math
import re
from cfg_kanban.services import route_planner_model as model

MAX_SECONDS = 36 * 3600

def _seconds(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]{1,9})?s', value):
        raise ValueError('Invalid travel duration')
    return _number(float(value[:-1]), MAX_SECONDS)

def _number(value, maximum):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= maximum:
        raise ValueError('Invalid traffic estimate')
    return value

def build_request(payload):
    fields = {'start_time', 'origin', 'return_location', 'stops', 'avoid_tolls', 'avoid_highways', 'avoid_ferries'}
    if not isinstance(payload, dict) or set(payload) != fields:
        raise ValueError('Use only opaque traffic ETA inputs')
    start = model.timestamp(payload['start_time'])
    end = start + dt.timedelta(seconds=MAX_SECONDS)
    stops = payload['stops']
    if not isinstance(stops, list) or not 1 <= len(stops) <= model.MAX_STOPS:
        raise ValueError('Use one to fifty remaining stops')
    shipments = []
    for index, row in enumerate(stops, 1):
        if not isinstance(row, dict) or set(row) != {'label', 'pin', 'service_seconds', 'opens_at'} or row['label'] != f'S{index:04d}':
            raise ValueError('Keep the fixed opaque stop order')
        seconds = _number(row['service_seconds'], 28800)
        if int(seconds) != seconds:
            raise ValueError('Use whole service seconds')
        opening = max(start, model.timestamp(row['opens_at']))
        if opening > end - dt.timedelta(seconds=seconds):
            raise ValueError('Receiving opens beyond the 36-hour ETA horizon')
        shipments.append(dict(label=row['label'], allowedVehicleIndices=[0], deliveries=[dict(
            arrivalLocation=model.point(row['pin'], row['label']), duration=f'{int(seconds)}s',
            timeWindows=[dict(startTime=opening.isoformat(), endTime=(end-dt.timedelta(seconds=seconds)).isoformat())])]))
    # Closing times are evaluated as risks after solving; late customers must not be skipped.
    modifiers = {}
    for key in ('avoid_tolls', 'avoid_highways', 'avoid_ferries'):
        if type(payload[key]) is not bool:
            raise ValueError('Specify explicit road preferences')
        modifiers[{'avoid_tolls':'avoidTolls','avoid_highways':'avoidHighways','avoid_ferries':'avoidFerries'}[key]] = payload[key]
    vehicle = dict(label='V0001', startLocation=model.point(payload['origin'], 'Current GPS'),
        endLocation=model.point(payload['return_location'], 'Return gate'), costPerKilometer=1,
        startTimeWindows=[dict(startTime=start.isoformat(), endTime=start.isoformat())], routeModifiers=modifiers)
    return dict(solvingMode='DEFAULT_SOLVE', timeout='20s', considerRoadTraffic=True,
        populatePolylines=False, populateTransitionPolylines=False, maxValidationErrors=10,
        model=dict(globalStartTime=start.isoformat(), globalEndTime=end.isoformat(), vehicles=[vehicle],
            shipments=shipments, precedenceRules=[dict(firstIndex=i,secondIndex=i+1,
                firstIsDelivery=True,secondIsDelivery=True) for i in range(len(stops)-1)]))

def validate_result(payload, result):
    build_request(payload)
    if not isinstance(result, dict) or set(result) != {'visits','return_at','distance_meters','drive_seconds','traffic_unavailable','traffic_infeasible'}:
        raise ValueError('Invalid traffic ETA response')
    start = model.timestamp(payload['start_time'])
    end = start + dt.timedelta(seconds=MAX_SECONDS)
    if type(result['traffic_unavailable']) is not bool or type(result['traffic_infeasible']) is not bool:
        raise ValueError('Invalid traffic flags')
    _number(result['distance_meters'], 10000000)
    _number(result['drive_seconds'], MAX_SECONDS)
    if not isinstance(result['visits'], list) or len(result['visits']) != len(payload['stops']):
        raise ValueError('Missing remaining stops')
    previous = start
    for source, row in zip(payload['stops'], result['visits']):
        if not isinstance(row, dict) or set(row) != {'label','start_time','end_time'} or row['label'] != source['label']:
            raise ValueError('Google changed the fixed stop order')
        arrival, departure = model.timestamp(row['start_time']), model.timestamp(row['end_time'])
        if arrival < previous or arrival < max(start,model.timestamp(source['opens_at'])) or departure != arrival + dt.timedelta(seconds=source['service_seconds']) or departure > end:
            raise ValueError('Inconsistent traffic timings')
        previous = departure
    if not previous <= model.timestamp(result['return_at']) <= end:
        raise ValueError('Inconsistent return time')
    return result

def parse_response(payload, response):
    build_request(payload)
    if not isinstance(response, dict) or response.get('validationErrors') or response.get('skippedShipments'):
        raise ValueError('Google could not estimate every remaining stop')
    routes = response.get('routes')
    if not isinstance(routes, list) or len(routes) != 1:
        raise ValueError('Expected one lorry route')
    route = routes[0]
    if type(route.get('vehicleIndex',0)) is not int or route.get('vehicleIndex', 0) != 0 or route.get('vehicleLabel') != 'V0001' or model.timestamp(route['vehicleStartTime']) != model.timestamp(payload['start_time']):
        raise ValueError('Wrong lorry or departure')
    visits, transitions = route.get('visits'), route.get('transitions')
    if not isinstance(visits,list) or len(visits) != len(payload['stops']) or not isinstance(transitions,list) or len(transitions)!=len(visits)+1:
        raise ValueError('Missing road estimates')
    normalized = []
    for index,(source,row) in enumerate(zip(payload['stops'],visits)):
        if type(row.get('shipmentIndex',0)) is not int or row.get('shipmentIndex',0)!=index or row.get('shipmentLabel')!=source['label'] or row.get('isPickup',False) or row.get('visitRequestIndex',0)!=0 or row.get('visitType','DELIVER_SHIPMENT')!='DELIVER_SHIPMENT':
            raise ValueError('Wrong visit order')
        stamp = model.timestamp(row['startTime'])
        normalized.append(dict(label=source['label'],start_time=stamp.isoformat(),
            end_time=(stamp+dt.timedelta(seconds=source['service_seconds'])).isoformat()))
    for row in transitions:
        if type(row.get('trafficInfoUnavailable',False)) is not bool:
            raise ValueError('Invalid traffic availability')
    if type(route.get('hasTrafficInfeasibilities',False)) is not bool:
        raise ValueError('Invalid traffic feasibility')
    result = dict(visits=normalized,return_at=route['vehicleEndTime'],
        distance_meters=sum(_number(row.get('travelDistanceMeters',0),10000000) for row in transitions),
        drive_seconds=sum(_seconds(row['travelDuration']) for row in transitions),
        traffic_unavailable=any(row.get('trafficInfoUnavailable',False) for row in transitions),
        traffic_infeasible=route.get('hasTrafficInfeasibilities',False))
    return validate_result(payload,result)
