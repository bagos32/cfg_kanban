"""Bounded road-planning fields. No SDK, database, logging or persistence."""
import datetime as dt
import math
import re
from cfg_kanban.services import route_planner_model as model

MAX_GEOMETRY = 180000
MAX_POINTS = 24000
FIELDS = {'traffic', 'costs_configured', 'currency', 'cost_per_km', 'cost_per_hour', 'toll_allowance', 'avoid_tolls', 'avoid_highways', 'avoid_ferries'}


def number(value, label, maximum=100000000):
    if isinstance(value, bool):
        raise ValueError(label + ' must be a finite nonnegative number')
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError(label + ' must be a finite nonnegative number') from None
    if not math.isfinite(result) or not 0 <= result <= maximum:
        raise ValueError(label + ' must be a finite nonnegative number')
    return result


def options(value):
    if not isinstance(value, dict) or set(value) != FIELDS:
        raise ValueError('Use the approved road-planning options')
    result = dict(value)
    for key in ('traffic', 'costs_configured', 'avoid_tolls', 'avoid_highways', 'avoid_ferries'):
        if type(result[key]) is not bool:
            raise ValueError('Specify road-planning switches explicitly')
    for key in ('cost_per_km', 'cost_per_hour', 'toll_allowance'):
        result[key] = number(result[key], key, 1000000)
    if not isinstance(result['currency'], str) or (result['costs_configured'] and not re.fullmatch('[A-Z]{3}', result['currency'])):
        raise ValueError('Use the Company currency for configured operating costs')
    if result['costs_configured'] and result['cost_per_km'] + result['cost_per_hour'] <= 0:
        raise ValueError('Configure a positive kilometre or hourly rate')
    if not result['costs_configured'] and (result['currency'] or any(result[k] for k in ('cost_per_km', 'cost_per_hour', 'toll_allowance'))):
        raise ValueError('Unconfigured operating costs must remain unknown')
    return result


def seconds(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+(?:\.\d{1,9})?s', value):
        raise ValueError('Google returned an invalid duration')
    return number(value[:-1], 'Duration', 172800)


def points(encoded):
    """Validate geometry without silently simplifying or joining stops with straight lines."""
    if not isinstance(encoded, str) or len(encoded) > MAX_GEOMETRY:
        raise ValueError('Road geometry exceeds the supported limit')
    index, lat, lng, count = 0, 0, 0, 0
    while index < len(encoded):
        values = []
        for _ in range(2):
            result, shift = 0, 0
            while True:
                if index >= len(encoded) or shift > 30:
                    raise ValueError('Google returned malformed road geometry')
                value = ord(encoded[index]) - 63
                index += 1
                if not 0 <= value <= 63:
                    raise ValueError('Google returned malformed road geometry')
                result |= (value & 31) << shift
                shift += 5
                if value < 32:
                    break
            values.append(~(result >> 1) if result & 1 else result >> 1)
        lat += values[0]; lng += values[1]; count += 1
        if abs(lat) > 9000000 or abs(lng) > 18000000 or count > MAX_POINTS:
            raise ValueError('Google returned invalid or excessive road coordinates')
    return count


def extract(payload, route):
    policy = options(payload['road_options'])
    rows = route.get('transitions')
    if not isinstance(rows, list) or len(rows) != len(route['visits']) + 1:
        raise ValueError('Google must return one road leg between every stop and both depot gates')
    traffic = route.get('hasTrafficInfeasibilities', False)
    if type(traffic) is not bool:
        raise ValueError('Google returned an invalid traffic warning')
    inconsistent = False
    labels = [row['shipmentLabel'] for row in route['visits']]
    legs, geometry_size, point_count = [], 0, 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError('Google returned an invalid road leg')
        durations = {target: seconds(row.get(source, '0s')) for source, target in (
            ('travelDuration', 'drive_seconds'), ('waitDuration', 'wait_seconds'),
            ('delayDuration', 'delay_seconds'), ('breakDuration', 'break_seconds'), ('totalDuration', 'total_seconds'))}
        if abs(sum(v for k, v in durations.items() if k != 'total_seconds') - durations['total_seconds']) > 1:
            if not traffic:
                raise ValueError('Google road-leg durations are inconsistent')
            inconsistent = True
        distance = number(row.get('travelDistanceMeters', 0), 'Road distance', 10000000)
        encoded = (row.get('routePolyline') or {}).get('points', '')
        point_count += points(encoded); geometry_size += len(encoded)
        if geometry_size > MAX_GEOMETRY or point_count > MAX_POINTS:
            raise ValueError('Road geometry exceeds the supported limit')
        if distance > 0 and not encoded:
            raise ValueError('Google omitted the calculated road path for a moving leg')
        missing_traffic = row.get('trafficInfoUnavailable',False)
        if type(missing_traffic) is not bool:
            raise ValueError('Google returned an invalid traffic availability flag')
        start = model.timestamp(row.get('startTime'))
        leg = dict(index=index, from_label=labels[index-1] if index else 'DEPOT_START',
            to_label=labels[index] if index < len(labels) else 'DEPOT_END',
            start_time=start.isoformat(), distance_meters=distance, polyline=encoded, traffic_unavailable=missing_traffic, **durations)
        legs.append(leg)
    metrics = route.get('metrics')
    if not isinstance(metrics, dict):
        raise ValueError('Google omitted road metrics')
    summary = {target: seconds(metrics.get(source, '0s')) for source, target in (
        ('travelDuration','drive_seconds'),('waitDuration','wait_seconds'),('delayDuration','delay_seconds'),
        ('breakDuration','break_seconds'),('visitDuration','service_seconds'),('totalDuration','total_seconds'))}
    summary['distance_meters'] = number(metrics.get('travelDistanceMeters', 0), 'Trip distance', 10000000)
    for key in ('drive_seconds','wait_seconds','delay_seconds','break_seconds','distance_meters'):
        if abs(summary[key] - sum(row[key] for row in legs)) > max(1, len(legs) * .01):
            raise ValueError('Google trip metrics do not match its road legs')
    visits = {row['label']: row for row in payload['shipments']}
    if abs(summary['service_seconds'] - sum(v['service_seconds'] for v in visits.values())) > 1:
        raise ValueError('Google service duration does not match the requested stops')
    if abs(summary['total_seconds'] - sum(summary[k] for k in ('drive_seconds','wait_seconds','delay_seconds','break_seconds','service_seconds'))) > 1:
        if not traffic:
            raise ValueError('Google trip durations are inconsistent')
        inconsistent = True
    start, end = model.timestamp(route['vehicleStartTime']), model.timestamp(route['vehicleEndTime'])
    if abs((end - start).total_seconds() - summary['total_seconds']) > 1:
        raise ValueError('Google route span does not match its durations')
    traffic = route.get('hasTrafficInfeasibilities', False)
    if type(traffic) is not bool:
        raise ValueError('Google returned an invalid traffic warning')
    timing_warning = inconsistent
    for index, leg in enumerate(legs):
        expected_start = start if index == 0 else model.timestamp(route['visits'][index-1]['startTime']) + dt.timedelta(seconds=visits[labels[index-1]]['service_seconds'])
        expected_end = end if index == len(labels) else model.timestamp(route['visits'][index]['startTime'])
        if abs((model.timestamp(leg['start_time']) - expected_start).total_seconds()) > 1 or abs((expected_end - expected_start).total_seconds() - leg['total_seconds']) > 1:
            timing_warning = True
    costs = None
    if policy['costs_configured']:
        distance_cost = summary['distance_meters'] / 1000 * policy['cost_per_km']
        time_cost = summary['total_seconds'] / 3600 * policy['cost_per_hour']
        costs = dict(currency=policy['currency'], distance_cost=round(distance_cost, 2),
            crew_time_cost=round(time_cost, 2), toll_allowance=policy['toll_allowance'],
            estimated_total=round(distance_cost + time_cost + policy['toll_allowance'], 2))
    objective_cost = number(route.get('routeTotalCost', 0), 'Optimizer objective cost', 1000000000)
    breakdown = route.get('routeCosts', {})
    allowed_costs = {'model.vehicles.cost_per_kilometer', 'model.vehicles.cost_per_hour'}
    if not isinstance(breakdown, dict) or set(breakdown) - allowed_costs:
        raise ValueError('Google returned an unexpected cost component')
    breakdown = {key: number(value, 'Objective cost', 1000000000) for key,value in breakdown.items()}
    return dict(legs=legs, summary=summary, traffic_requested=policy['traffic'], traffic_infeasible=traffic,
        timing_warning=timing_warning, operating_cost=costs, objective_cost=objective_cost,
        objective_breakdown=breakdown, start_time=start.isoformat(), calculated_return=end.isoformat())


def validate(payload, proposal):
    """Revalidate normalized pipe data as well as the original Google response."""
    road = proposal.get('road')
    base = {k:v for k,v in proposal.items() if k != 'road'}
    model.validate_proposal(payload, base)
    if not isinstance(road, dict) or set(road) != {'legs','summary','traffic_requested','traffic_infeasible','timing_warning','operating_cost','objective_cost','objective_breakdown','start_time','calculated_return'}:
        raise ValueError('Google road proposal is incomplete')
    if any(type(road[key]) is not bool for key in ('traffic_requested','traffic_infeasible','timing_warning')):
        raise ValueError('Google road flags must be explicit booleans')
    # Rebuild the provider-shaped subset and pass through the same numeric/geometry checks.
    inverse = {'drive_seconds':'travelDuration','wait_seconds':'waitDuration','delay_seconds':'delayDuration',
        'break_seconds':'breakDuration','total_seconds':'totalDuration','service_seconds':'visitDuration'}
    def durations(row):
        return {name: f"{number(row[key], key, 172800):.9f}s" for key,name in inverse.items() if key in row}
    route = dict(vehicleStartTime=road['start_time'],vehicleEndTime=proposal['end_time'],
        visits=[dict(shipmentLabel=v['shipment_label'],startTime=v['start_time']) for v in proposal['visits']],
        transitions=[dict(startTime=row['start_time'],travelDistanceMeters=row['distance_meters'],
            routePolyline=dict(points=row['polyline']),trafficInfoUnavailable=row['traffic_unavailable'],**durations(row)) for row in road['legs']],
        metrics=dict(travelDistanceMeters=road['summary']['distance_meters'],**durations(road['summary'])),
        hasTrafficInfeasibilities=road['traffic_infeasible'],routeTotalCost=road['objective_cost'],routeCosts=road['objective_breakdown'])
    if extract(payload, route) != road:
        raise ValueError('Google road proposal was changed or contains unsupported fields')
    return base


SETTING_FIELDS = ('google_road_preview_enabled', 'google_road_preview_reviewed', 'google_road_review_reference',
    'google_road_traffic', 'google_road_costs_configured', 'google_road_cost_per_km',
    'google_road_cost_per_hour', 'google_road_toll_allowance', 'google_road_avoid_tolls',
    'google_road_avoid_highways', 'google_road_avoid_ferries', 'google_road_assistant_cost_confirmed', 'google_road_assistant_cost_per_hour', 'google_road_storage_enabled',
    'google_road_storage_reviewed', 'google_road_storage_review_reference', 'google_road_retention_days', 'google_operational_reviewed', 'google_operational_review_reference', 'google_apply_enabled', 'google_driver_map_enabled')

def validate_settings(doc):
    on = lambda key: doc.get(key) in (1, '1', True)
    for key in ('google_road_review_reference','google_road_storage_review_reference','google_operational_review_reference'):
        if len(str(doc.get(key) or ''))>2000:
            raise ValueError('Keep route review references within 2000 characters')
    if on('google_road_preview_enabled'):
        if not on('google_preview_enabled'):
            raise ValueError('Enable the reviewed Google Trip Preview before detailed road planning')
        if not on('google_road_preview_reviewed') or not str(doc.get('google_road_review_reference') or '').strip():
            raise ValueError('Complete the expanded road-planning review and record its reference before enabling it')
        if on('google_road_costs_configured'):
            km = number(doc.get('google_road_cost_per_km') or 0, 'Vehicle cost per kilometre',1000000)
            hour = number(doc.get('google_road_cost_per_hour') or 0, 'Crew cost per hour',1000000)
            number(doc.get('google_road_toll_allowance') or 0, 'Trip toll allowance',1000000)
            if km + hour <= 0:
                raise ValueError('Configure a positive kilometre or hourly rate')
    if on('google_road_assistant_cost_confirmed'):
        number(doc.get('google_road_assistant_cost_per_hour') or 0, 'Additional assistant crew hourly cost',1000000)
    if on('google_road_storage_enabled'):
        if not on('google_road_preview_enabled') or not on('google_road_storage_reviewed') or not str(doc.get('google_road_storage_review_reference') or '').strip():
            raise ValueError('Review Google result retention, S3 versions, cleanup and backup use before enabling route storage')
        value = number(doc.get('google_road_retention_days') or 0, 'Approved route retention days',365)
        if value < 1 or value != int(value):
            raise ValueError('Enter the reviewed whole-day retention (1 to 365); this is not a Google licence allowance')

    if on('google_apply_enabled') or on('google_driver_map_enabled'):
        if (not on('google_road_storage_enabled') or not on('google_operational_reviewed')
                or not str(doc.get('google_operational_review_reference') or '').strip()):
            raise ValueError('Complete the Google operational order, driver-map and downstream-use review before enabling Apply or driver road views')
        if on('google_driver_map_enabled') and not on('google_apply_enabled'):
            raise ValueError('Enable reviewed Google Apply before enabling driver road views')


def validate_service_times(source):
    for field in ('planner_standard_service_minutes', 'planner_assisted_service_minutes'):
        value = source.get(field)
        if value not in (None, '', 0, '0'):
            minutes = number(value, field.replace('_',' '),480)
            if minutes <= 0 or abs(minutes*60-round(minutes*60))>0.000001:
                raise ValueError('Service minutes must be positive and resolve to whole seconds')
    if source.get('planner_assisted_service_minutes') and not source.get('planner_standard_service_minutes'):
        raise ValueError('Set standard service time before optional assisted service time')


POLICY_FIELDS = ('google_road_preview_enabled','google_road_preview_reviewed','google_road_review_reference',
    'google_road_storage_enabled','google_road_storage_reviewed','google_road_storage_review_reference','google_road_retention_days',
    'google_operational_reviewed','google_operational_review_reference','google_apply_enabled','google_driver_map_enabled')
