"""Reviewed, transient road-planner extension to the existing Google preview workflow."""
import copy
import datetime as dt
import re
import frappe
from cfg_kanban.integrations import google_road_details as details
from cfg_kanban.services import route_planner_model as model

MODES = ('Road Optimized', 'Road Office Order', 'Road Assisted', 'Road Assisted Office Order')
SETTING_FIELDS = details.SETTING_FIELDS

def enabled(value):
    return value in (1, '1', True)


def map_key(company):
    keys = frappe.conf.get('cfg_google_route_maps_browser_keys') or {}
    if not isinstance(keys, dict):
        raise ValueError('Configure Company-scoped Google Maps browser keys in private server configuration')
    key = keys.get(company)
    if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,200}', key):
        raise ValueError('Configure a restricted Google Maps JavaScript API browser key for this Company')
    return key


def policy(setup, trip):
    if setup is None or not enabled(setup.get('google_road_preview_enabled')):
        raise ValueError('Company Planner Settings: enable Road Geometry and Detailed Planning')
    if not enabled(setup.get('google_road_preview_reviewed')) or not str(setup.get('google_road_review_reference') or '').strip():
        raise ValueError('Review the expanded temporary road geometry, metrics, Google Maps display and input handling; record its review reference')
    costs = enabled(setup.get('google_road_costs_configured'))
    company = frappe.get_doc('Company', trip.company)
    company.check_permission('read')
    result = details.options(dict(traffic=enabled(setup.get('google_road_traffic')), costs_configured=costs,
        currency=(company.get('default_currency') or '') if costs else '',
        cost_per_km=setup.get('google_road_cost_per_km') or 0 if costs else 0,
        cost_per_hour=setup.get('google_road_cost_per_hour') or 0 if costs else 0,
        toll_allowance=setup.get('google_road_toll_allowance') or 0 if costs else 0,
        avoid_tolls=enabled(setup.get('google_road_avoid_tolls')),
        avoid_highways=enabled(setup.get('google_road_avoid_highways')),
        avoid_ferries=enabled(setup.get('google_road_avoid_ferries'))))
    map_key(trip.company)  # Don't charge for a geometry-only request with an unconfigured viewer.
    return result


def _utc_now():
    return dt.datetime.now(dt.timezone.utc)


def configure(payload, setup, trip, mode):
    if mode not in MODES:
        raise ValueError('Choose Road Optimized or Road Office Order')
    result = copy.deepcopy(payload)
    result['road_options'] = policy(setup, trip)
    if result['road_options']['traffic'] and model.timestamp(result['start_time']) < _utc_now():
        raise ValueError('Choose a future Draft Trip departure before requesting traffic-aware road planning')
    # A Planned Order always stays enforced, including during optimization.
    assisted = mode in ('Road Assisted','Road Assisted Office Order')
    if assisted and result['road_options']['costs_configured']:
        if not enabled(setup.get('google_road_assistant_cost_confirmed')):
            raise ValueError('Confirm the additional assistant crew hourly cost before a monetary assisted comparison')
        extra = details.number(setup.get('google_road_assistant_cost_per_hour') or 0, 'Additional assistant crew cost',1000000)
        result['road_options']['cost_per_hour'] += extra
    if mode in ('Road Office Order','Road Assisted Office Order'):
        result['preserve_order'] = True
    return result


def readiness(snapshot, mode):
    source = copy.deepcopy(snapshot)
    if mode in ('Road Assisted','Road Assisted Office Order'):
        for row in source['stops']:
            optional = row.get('planner_assisted_service_minutes')
            if optional not in (None, '', 0, '0', '0.0'):
                value = details.number(optional, 'Assisted service minutes',480)
                if value <= 0:
                    raise ValueError('Assisted service time must be positive when specified')
                row['planner_service_minutes'] = optional
    return model.readiness(source)


def panel(setup, trip, snapshot=None):
    try:
        values = policy(setup, trip)
        modes = {}
        if snapshot is not None:
            for mode in MODES:
                try:
                    result = readiness(snapshot, mode)
                    if result['ready']:
                        configure(result['model'],setup,trip,mode)
                    modes[mode] = dict(ready=result['ready'],errors=result['errors'])
                except ValueError as exc:
                    modes[mode] = dict(ready=False,errors=[str(exc)])
        return dict(ready=True, errors=[], options=values, modes=modes, storage_enabled=enabled(setup.get('google_road_storage_enabled')))
    except (ValueError, frappe.PermissionError) as exc:
        return dict(ready=False, errors=[str(exc)], options=None, modes={})


def content(payload, proposal, snapshot, mode):
    details.validate(payload, proposal)
    road = copy.deepcopy(proposal['road'])
    mapping = {f'S{i:04d}': row['stop_key'] for i,row in enumerate(snapshot['stops'],1)}
    for row in road['legs']:
        for field in ('from_label','to_label'):
            row[field] = mapping.get(row[field], row[field])
    base = copy.deepcopy(payload); base['preserve_order'] = False
    assisted = mode in ('Road Assisted','Road Assisted Office Order')
    road.update(mode=mode, crew_mode='Assisted' if assisted else 'Driver only',
        solve_kind='Office Order' if 'Office Order' in mode else 'Optimized',
        crew_comparison_key=model.fingerprint(dict(snapshot=snapshot,currency=payload['road_options']['currency'])),
        comparison_key=model.fingerprint(base),
        start_pin=payload['start_location'], end_pin=payload['end_location'], options=payload['road_options'],
        stops=[dict(stop_key=row['stop_key'],pin=row['pin'],service_seconds=payload['shipments'][i]['service_seconds'],standard_minutes=row.get('planner_service_minutes'),assisted_minutes=row.get('planner_assisted_service_minutes')) for i,row in enumerate(snapshot['stops'])])
    return road

