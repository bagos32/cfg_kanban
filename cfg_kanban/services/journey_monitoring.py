"""Optional first-party stop timing and shared, bounded, transient Google traffic ETAs.

No stock posting or route mutation. RQ/SQL retain request metadata only; Google
results are short-lived Redis values, re-authorized on every read, never S3 archives.
"""

from cfg_kanban.services.driver_bridge_policy import eta_worker as driver_eta_worker
import datetime as dt
import json
import math
import re
import time

import frappe
from frappe.utils import get_datetime, now_datetime
from cfg_kanban.integrations import journey_policy as policy
from cfg_kanban.integrations import google_journey_eta as adapter
from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_profiles as profiles
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.services import driver_routes as views
from cfg_kanban.services import driver_route_actions as actions
from cfg_kanban.services import trip_gps
from cfg_kanban.services import route_planner as planner
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.services import operator_auth
from cfg_kanban.services.customer_locations import delivery_pin
from cfg_kanban.services.events import record

TIMING = 'CFG Kanban Journey Stop'
REQUEST = 'CFG Kanban Journey ETA'
METHOD = 'cfg_kanban.services.journey_monitoring.run_eta'
ACTIVE = ('Queued','Running')
TTL = 300
COOLDOWN = 60
CODES = dict(OK='Traffic estimates are temporary; the approved route and delivery workflow are unchanged.',
    STALE='Trip, GPS source, access or settings changed; this estimate was discarded.',
    FAILED='The estimate failed. No automatic retry was made; review before a new paid request.',
    INTERRUPTED='This request was interrupted; a Google request may have been billed. Start a new request explicitly.')


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _iso():
    return _now().isoformat()


def _rows(doctype, filters, fields, current=False):
    return planner._current_rows(doctype,filters,fields,current)


def _save(doc, insert=False):
    token = policy.WRITE.set(True)
    try:
        return doc.insert(ignore_permissions=True) if insert else doc.save(ignore_permissions=True)
    finally:
        policy.WRITE.reset(token)


def journey_has_permission(doc, user=None, ptype=None, **kwargs):
    if ptype not in (None,'read','select','print','export'):
        return None
    try:
        trip = frappe.get_doc(views.TRIP,doc.delivery_trip)
        return None if trip.company==doc.company and all(frappe.has_permission(d.doctype,'read',doc=d,
            user=user or frappe.session.user,throw=False) for d in (trip,frappe.get_doc('Company',trip.company))) else False
    except Exception:
        return False


def journey_query_conditions(doctype, user=None):
    try:
        names = frappe.get_list(views.TRIP,user=user or frappe.session.user,pluck='name',limit_page_length=0)
    except frappe.PermissionError:
        names = []
    return ('`tab'+doctype+'`.`delivery_trip` in ('+','.join(frappe.db.escape(n) for n in names)+')') if names else '1=0'


def timing_query_conditions(user=None):
    return journey_query_conditions(TIMING,user)


def eta_query_conditions(user=None):
    return journey_query_conditions(REQUEST,user)


def _setup(trip, current=False):
    rows = _rows(planner.SETTINGS,{'company':trip.company},['name'],current)
    if len(rows)!=1:
        frappe.throw('Create one Company Route Planner Settings record for Journey Monitoring')
    # Policy is internal, not a new right for drivers to read the Settings document.
    return frappe.get_doc(planner.SETTINGS,rows[0].name,**({'for_update':True} if current else {}))


def _access(trip_name, token, interactive=False):
    operator,session = views._access(token,interactive=int(interactive))
    trip = views._trip(trip_name,operator)
    detail = views.get_driver_trip(trip_name,token,interactive=0)
    return trip,operator,session,detail


def _timings(trip, current=False):
    return _rows(TIMING,{'delivery_trip':trip.name,'company':trip.company},
        ['name','stop_key','arrived_at','departed_at','arrival_operator','departure_operator'],current)


def _cache_key(name):
    return 'cfg:journey:eta:'+name


def _configuration(trip, setup):
    conf,_scope = profiles.company_configuration(frappe.conf,trip.company,setup)
    return runtime.read_configuration(conf)


def _state(trip, detail, setup, timings, gps):
    if trip.state!='Planned' or trip.get('driver_route_state')!='In Progress':
        raise ValueError('Start this active Trip before requesting traffic ETA')
    if gps.get('state')!='Live' or not gps.get('position') or gps.get('vehicle_warehouse')!=views.trip_vehicle_warehouse(trip):
        raise ValueError('Traffic ETA requires fresh GPS with accuracy of 100 metres or better from the active lorry')
    if not setup.get('gates_verified') or not delivery_pin(setup.get('end_location')):
        raise ValueError('Verify the Company return gate pin before requesting traffic ETA')
    remaining = [s for s in detail['stops'] if s['state'] not in views.TERMINAL]
    if not remaining or len(remaining)>50:
        raise ValueError('Traffic ETA needs one to fifty remaining stops')
    if detail.get('warnings'):
        raise ValueError('Resolve the Trip warnings before requesting traffic ETA: '+str(detail['warnings'][0]))
    source = {r.stop_key:r for r in trip.stops}
    points = []
    for stop in remaining:
        row = source[stop['stop_key']]
        site = views._read('CFG Kanban Customer Scan Point',row.customer_scan_point)
        pin = delivery_pin(site.get('delivery_location'))
        if not pin:
            raise ValueError('Set the verified location pin for '+str(stop.get('site_name') or row.customer_scan_point))
        minutes = row.get('planner_service_minutes')
        # Staffing must be confirmed through the applied scenario, never inferred from an assistant login.
        assisted = False
        if trip.get('google_route_application'):
            app = frappe.get_doc('CFG Kanban Google Application',trip.google_route_application)
            if app.company!=trip.company or app.delivery_trip!=trip.name:
                raise ValueError('Google application does not belong to this Trip')
            assisted = 'Assisted' in (app.get('mode') or '') and bool(app.get('assisted_crew_confirmed'))
        optional = row.get('planner_assisted_service_minutes')
        if assisted and optional not in (None,'',0,'0','0.0'):
            minutes = optional
        seconds = int(math.ceil(float(model.number(minutes,'Service minutes',maximum=480))*60))
        points.append(dict(key=row.stop_key,pin=pin,service_seconds=seconds,
            opens=str(row.get('planner_window_start') or ''),closes=str(row.get('planner_window_end') or ''),
            finish=bool(row.get('planner_finish_by_close'))))
    epoch = model.fingerprint(dict(company=trip.company,trip=trip.name,
        notices=[setup.get('google_terms_url'),setup.get('google_privacy_url')],
        application=trip.get('google_route_application'),driver=trip.driver,
        assistants=[r.employee for r in trip.get('assistant_drivers') or []],vehicle=gps['vehicle_warehouse'],
        lease=gps['lease_id'],points=points,states=[(s['stop_key'],s['state']) for s in detail['stops']],
        timings=[(r.stop_key,r.arrived_at,r.departed_at) for r in timings],
        policy=[setup.get(f) for f in policy.FIELDS],end=delivery_pin(setup.end_location),
        timezone=setup.get('planning_timezone'),date=str(trip.trip_date),
        roads=[setup.get(f) for f in ('google_road_avoid_tolls','google_road_avoid_highways','google_road_avoid_ferries')]))
    return remaining,points,epoch


def _ready(trip, detail, setup, timings):
    limits = policy.validate(setup)
    if not policy.enabled(setup.get('journey_enabled')):
        raise ValueError('Enable Journey Monitoring in Company Planner Settings')
    if not policy.enabled(frappe.conf.get('cfg_google_journey_eta_enabled')) or not policy.enabled(setup.get('journey_eta_enabled')):
        raise ValueError('Traffic ETA is disabled; enable the reviewed site and Company settings')
    gps = trip_gps.summary(trip)
    remaining,points,epoch = _state(trip,detail,setup,timings,gps)
    config = _configuration(trip,setup)
    return dict(remaining=remaining,points=points,epoch=epoch,gps=gps,config=config,limits=limits)


def _counts(trip, now=None, current=False):
    month = (now or _now()).strftime('%Y-%m')
    rows = _rows(REQUEST,{'company':trip.company,'period':month,'counts_budget':1},
        ['name','delivery_trip','shipment_count','requested_at','status'],current)
    own = _rows(REQUEST,{'delivery_trip':trip.name,'counts_budget':1},['name'],current)
    return dict(month=month,requests=len(rows),units=sum(r.shipment_count for r in rows),trip_requests=len(own)),rows


def _view(row):
    return {key:row.get(key) for key in ('name','status','shared_request','requested_at','finished_at','outcome_code','shipment_count')}


def _cached(trip, ready, current=False):
    rows = _rows(REQUEST,{'delivery_trip':trip.name,'company':trip.company,'status':'Ready'},
        ['name','epoch_key','configuration_key'],current)
    for row in reversed(rows):
        if row.epoch_key!=ready['epoch'] or row.configuration_key!=ready['config']['fingerprint']:
            continue
        result = frappe.cache.get_value(_cache_key(row.name))
        if isinstance(result,dict) and result.get('expires_ms',0)>int(time.time()*1000):
            return row,result
    return None,None


@frappe.whitelist()
def journey_context(trip_name, operator_session_token):
    trip,operator,_session,detail = _access(trip_name,operator_session_token)
    setup = _setup(trip)
    if not policy.enabled(setup.get('journey_enabled')):
        return dict(enabled=False,message='Journey Monitoring is disabled for this Company')
    timings = _timings(trip)
    timing_map = {r.stop_key:r for r in timings}
    rows = []
    for stop in detail['stops']:
        timing = timing_map.get(stop['stop_key'])
        arrived,departed = (timing.get('arrived_at'),timing.get('departed_at')) if timing else (None,None)
        rows.append(dict(stop_key=stop['stop_key'],customer=stop.get('site_name') or stop.get('customer'),state=stop['state'],
            arrived_at=arrived,departed_at=departed,service_seconds=((model.timestamp(departed)-model.timestamp(arrived)).total_seconds() if arrived and departed else None)))
    can_record = bool(views.assigned(trip,operator) and operator.get('can_start') and trip.state=='Planned')
    result = dict(enabled=True,trip=trip.name,company=trip.company,stops=rows,
        next_stop_key=detail.get('current_stop_key') or detail.get('next_stop_key'),can_record=can_record,
        timezone=model.planning_zone(setup.get('planning_timezone')).key,eta=None,eta_ready=False,
        automatic=False,interval=policy.values(setup)['journey_eta_interval'],requests=[],server_ms=int(time.time()*1000))
    result['limits']=policy.values(setup)
    result['usage'],_requests=_counts(trip)
    result['requests']=[_view(r) for r in _rows(REQUEST,{'delivery_trip':trip.name,'company':trip.company,'counts_budget':1},
        ['name','status','requested_at','finished_at','outcome_code','shipment_count'],False)][-10:]
    result['can_interrupt']=bool(views._all(operator) and operator.get('can_override'))
    try:
        ready = _ready(trip,detail,setup,timings)
        result.update(eta_ready=True,automatic=bool(policy.enabled(setup.get('journey_eta_auto')) and views.assigned(trip,operator)),
            gps_state=ready['gps']['state'])
        _row,result['eta'] = _cached(trip,ready)
        result['message']='Traffic ETA is available; a refresh may use Google API quota.'
    except (ValueError,frappe.ValidationError) as exc:
        result['message']=str(exc)
    result['terms_url']=setup.get('google_terms_url')
    result['privacy_url']=setup.get('google_privacy_url')
    return result


@frappe.whitelist(methods=['POST'])
def record_stop_time(trip_name, stop_key, action, operator_session_token):
    if action not in ('Arrived','Departed'):
        frappe.throw('Choose Arrived or Departed')
    trip,operator,session,detail = _access(trip_name,operator_session_token,True)
    trip = actions._root(trip.name)
    # Reproject after the Trip lock; timing cannot bypass current stop/sequence authority.
    detail = views.get_driver_trip(trip.name,operator_session_token,interactive=0)
    setup = _setup(trip)
    if not policy.enabled(setup.get('journey_enabled')) or not views.assigned(trip,operator) or not operator.get('can_start') or trip.state!='Planned':
        frappe.throw('Only an assigned driver or assistant can record optional stop times on this active Trip',frappe.PermissionError)
    stops = {s['stop_key']:s for s in detail['stops']}
    if stop_key not in stops:
        frappe.throw('Select a customer stop on this Trip')
    key = model.fingerprint(dict(site=frappe.local.site,trip=trip.name,stop=stop_key))
    existing = _rows(TIMING,{'delivery_trip':trip.name,'stop_key':stop_key},['name'],True)
    row = frappe.get_doc(TIMING,existing[0].name,for_update=True) if existing else None
    field = 'arrived_at' if action=='Arrived' else 'departed_at'
    if row and row.get(field):
        return dict(recorded=True,duplicate=True,action=action,stop_key=stop_key,at=row.get(field))
    if action=='Arrived':
        if trip.get('driver_route_state')!='In Progress' or stop_key!=(detail.get('current_stop_key') or detail.get('next_stop_key')):
            frappe.throw('Record arrival at the current next customer; use the existing route-change workflow for another stop')
    elif not row or not row.arrived_at:
        frappe.throw('Record Arrived before recording Departed; both actions are optional for delivery')
    if not row:
        row=frappe.get_doc(dict(doctype=TIMING,name=key,delivery_trip=trip.name,company=trip.company,stop_key=stop_key))
    setattr(row,field,_iso())
    setattr(row,'arrival_operator' if action=='Arrived' else 'departure_operator',operator.employee)
    _save(row,not existing)
    record('Journey Stop '+action,reference_doctype=trip.doctype,reference_name=trip.name,
        operator=operator.employee,operator_session=session.name,idempotency_key=key+':'+action,
        payload=dict(stop_key=stop_key,at=row.get(field),source='Driver confirmed'))
    return dict(recorded=True,duplicate=False,action=action,stop_key=stop_key,at=row.get(field))


def _locked(trip, setup):
    # Company before Trip serializes monthly budgets across all Trips, then receipts.
    frappe.get_doc(planner.SETTINGS,setup.name,for_update=True)
    return actions._root(trip.name)


@frappe.whitelist(methods=['POST'])
def request_eta(trip_name, request_token, operator_session_token, automatic=0):
    from cfg_kanban.services.driver_bridge_policy import requested_user, ACTOR as driver_bridge_actor
    if not isinstance(request_token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',request_token):
        frappe.throw('Use a stable traffic request identity')
    trip,operator,session,detail = _access(trip_name,operator_session_token,not bool(int(automatic)))
    setup = _setup(trip)
    trip = _locked(trip,setup)
    setup = _setup(trip,current=True)
    key = model.fingerprint(dict(site=frappe.local.site,trip=trip.name,user=requested_user(frappe),token=request_token))
    original = _rows(REQUEST,{'request_key':key},['name'],True)
    if original:
        return _view(frappe.get_doc(REQUEST,original[0].name))
    detail = views.get_driver_trip(trip.name,operator_session_token,interactive=0)
    ready = _ready(trip,detail,setup,_timings(trip,True))
    if int(automatic) and not (policy.enabled(setup.get('journey_eta_auto')) and views.assigned(trip,operator)):
        frappe.throw('Automatic traffic refresh is disabled for this operator')
    active = _rows(REQUEST,{'delivery_trip':trip.name,'status':['in',list(ACTIVE)],'counts_budget':1},['name','requested_at'],True)
    cached,_result = _cached(trip,ready,current=True)
    shared = active[0] if active else cached
    counts,requests = _counts(trip,current=True)
    now = _now()
    own = _rows(REQUEST,{'delivery_trip':trip.name,'counts_budget':1},['status','requested_at'],True)
    if int(automatic) and own and own[-1].status=='Failed':
        frappe.throw('Review the failed ETA request before an explicit manual refresh')
    if not shared:
        if counts['requests']>=ready['limits']['journey_eta_month_limit'] or counts['units']+len(ready['points'])>ready['limits']['journey_eta_unit_limit'] or counts['trip_requests']>=ready['limits']['journey_eta_trip_limit']:
            frappe.throw('Traffic ETA request or shipment-unit limit reached; office review required')
        interval = ready['limits']['journey_eta_interval'] if int(automatic) else COOLDOWN
        if own and any((now-model.timestamp(r.requested_at)).total_seconds()<interval for r in own):
            frappe.throw('Wait for the traffic refresh interval; check the recorded request instead')
    doc=frappe.get_doc(dict(doctype=REQUEST,delivery_trip=trip.name,company=trip.company,request_key=key,
        status='Shared' if shared else 'Queued',shared_request=shared.name if shared else None,
        counts_budget=0 if shared else 1,period=counts['month'],shipment_count=len(ready['points']),
        requested_by=requested_user(frappe),driver_bridge_job=(driver_bridge_actor.get() or {}).get('job_name'),operator_session=session.name,employee=operator.employee,
        requested_at=now.isoformat(),epoch_key=ready['epoch'],configuration_key=ready['config']['fingerprint']))
    _save(doc,True)
    if not shared:
        frappe.enqueue(METHOD,queue='short',timeout=100,enqueue_after_commit=True,eta_name=doc.name)
    return _view(doc)


def _worker_access(row):
    from cfg_kanban.services.driver_bridge_policy import requested_user, ACTOR as driver_bridge_actor
    if driver_bridge_actor.get() is None:
        operator_auth._require_terminal_user()
    else:
        from cfg_kanban.services.driver_bridge import recheck_eta
        recheck_eta(row)
    user=requested_user(frappe)
    if frappe.db.get_value('User',user,'enabled')==0:
        frappe.throw('The requesting terminal user is disabled',frappe.PermissionError)
    if row.requested_by!=user:
        frappe.throw('ETA request belongs to another terminal user',frappe.PermissionError)
    session=frappe.get_doc('CFG Kanban Operator Session',row.operator_session)
    if not session.active or session.terminal_user!=row.requested_by or session.employee!=row.employee or get_datetime(session.expires_on)<=now_datetime():
        frappe.throw('The requesting operator session is no longer active',frappe.PermissionError)
    if session.get('development_proxy'):
        if frappe.session.user!='Administrator' or not frappe.db.get_single_value('CFG Kanban Settings','enable_administrator_operator_bypass'):
            frappe.throw('Development operator bypass ended',frappe.PermissionError)
        operator=operator_auth._development_proxy_profile(session.employee)
    else:
        operator=frappe.get_doc('CFG Kanban Operator Profile',session.operator_profile)
        if not operator.active or operator.employee!=row.employee:
            frappe.throw('The requesting operator changed',frappe.PermissionError)
    status=frappe.db.get_value('Employee',row.employee,'status')
    if status and status!='Active':
        frappe.throw('The requesting employee is inactive',frappe.PermissionError)
    views._delivery()._require_customer_delivery(operator)
    trip=views._trip(row.delivery_trip,operator)
    if trip.company!=row.company:
        frappe.throw('ETA request belongs to another Company',frappe.PermissionError)
    # Full business projection after reference-based session validation; never store a raw token.
    return trip,operator,session


def _worker_detail(trip,operator):
    # Reuse the exact authorized business projection after reference-based session checks.
    # Never synthesize or retain a raw operator credential.
    return views._project_driver_trip(trip,operator)


def _failed(name, code):
    frappe.db.rollback()
    row=frappe.get_doc(REQUEST,name,for_update=True)
    if row.status in ACTIVE:
        row.status='Failed';row.outcome_code=code;row.finished_at=_iso();_save(row)
        frappe.db.commit()
    return dict(name=row.name,state=row.status,code=row.get('outcome_code'))


def _payload(trip,setup,ready,timings):
    now=_now()
    start=now+dt.timedelta(seconds=5)
    zone=model.planning_zone(setup.get('planning_timezone'))
    date=now.astimezone(zone).date()
    timing_map={r.stop_key:r for r in timings}
    stops=[]
    for index,point in enumerate(ready['points'],1):
        seconds=point['service_seconds']
        timing=timing_map.get(point['key'])
        if index==1 and timing and timing.arrived_at and not timing.departed_at:
            seconds=max(0,seconds-int(max(0,(now-model.timestamp(timing.arrived_at)).total_seconds())))
        opening=model.clock(point['opens'],date,zone.key) if point['opens'] else now
        stops.append(dict(label=f'S{index:04d}',pin=point['pin'],service_seconds=seconds,opens_at=max(start,opening).isoformat()))
    pos=ready['gps']['position']
    payload=dict(start_time=start.isoformat(),origin=dict(latitude=pos['latitude'],longitude=pos['longitude']),
        return_location=delivery_pin(setup.end_location),stops=stops,
        **{k:policy.enabled(setup.get('google_road_'+k)) for k in ('avoid_tolls','avoid_highways','avoid_ferries')})
    adapter.build_request(payload)
    return payload


def _display(trip,setup,ready,payload,estimate):
    visits=[]
    zone=model.planning_zone(setup.get('planning_timezone'))
    for point,stop,value in zip(ready['points'],ready['remaining'],estimate['visits']):
        arrival=model.timestamp(value['start_time'])
        close=model.clock(point['closes'],model.timestamp(payload['start_time']).astimezone(zone).date(),zone.key) if point['closes'] else None
        next_day=arrival.astimezone(zone).date()!=model.timestamp(payload['start_time']).astimezone(zone).date()
        risk_at=model.timestamp(value['end_time']) if point['finish'] else arrival
        late=max(0,int((risk_at-close).total_seconds())) if close else None
        visits.append(dict(stop_key=point['key'],start_time=value['start_time'],end_time=value['end_time'],
            next_day=next_day,late_seconds=late,late_alert=late is not None and late>=ready['limits']['journey_late_minutes']*60))
    now=int(time.time()*1000)
    return dict(visits=visits,return_at=estimate['return_at'],distance_meters=estimate['distance_meters'],
        drive_seconds=estimate['drive_seconds'],traffic_unavailable=estimate['traffic_unavailable'],
        traffic_infeasible=estimate['traffic_infeasible'],calculated_ms=now,expires_ms=now+TTL*1000,
        origin_captured_ms=ready['gps']['position']['captured_ms'],departure_at=payload['start_time'])


@driver_eta_worker
def run_eta(eta_name):
    """One paid call at most per receipt; never return provider data to RQ."""
    from rq import get_current_job
    job=get_current_job()
    if (not job or job.kwargs.get('site')!=frappe.local.site or job.kwargs.get('method')!=METHOD
            or (job.kwargs.get('kwargs') or {})!=dict(eta_name=eta_name) or job.kwargs.get('user')!=frappe.session.user
            or getattr(getattr(frappe.local,'job',None),'method',None)!=METHOD):
        return dict(state='Rejected',code='WORKER_REQUIRED')
    try:
        initial=frappe.get_doc(REQUEST,eta_name)
        trip,operator,session=_worker_access(initial)
        setup=_setup(trip)
        trip=_locked(trip,setup)
        row=frappe.get_doc(REQUEST,eta_name,for_update=True)
        if row.status!='Queued':
            frappe.db.rollback();return dict(name=row.name,state=row.status)
        detail=_worker_detail(trip,operator)
        timings=_timings(trip,True)
        setup=_setup(trip,True)
        ready=_ready(trip,detail,setup,timings)
        if row.period!=_now().strftime('%Y-%m') or row.epoch_key!=ready['epoch'] or row.configuration_key!=ready['config']['fingerprint']:
            return _failed(eta_name,'STALE')
        if (_now()-model.timestamp(row.requested_at)).total_seconds()>180:
            return _failed(eta_name,'INTERRUPTED')
        payload=_payload(trip,setup,ready,timings)
        row.status='Running';row.started_at=_iso();_save(row)
        frappe.db.commit()  # No native locks held during OAuth/Google I/O.
        result=runtime.journey_eta(ready['config'],payload)['estimate']
        adapter.validate_result(payload,result)
        content=_display(trip,setup,ready,payload,result)
        frappe.db.rollback()
        trip,operator,session=_worker_access(row)
        setup=_setup(trip);trip=_locked(trip,setup);setup=_setup(trip,True)
        row=frappe.get_doc(REQUEST,eta_name,for_update=True)
        fresh=_ready(trip,_worker_detail(trip,operator),setup,_timings(trip,True))
        if row.status!='Running' or fresh['epoch']!=row.epoch_key or fresh['config']['fingerprint']!=row.configuration_key:
            return _failed(eta_name,'STALE')
        # Site-keyed Redis cache. No content in SQL, S3, RQ arguments/results or logs.
        frappe.cache.set_value(_cache_key(row.name),content,expires_in_sec=TTL)
        row.status='Ready';row.outcome_code='OK';row.finished_at=_iso();_save(row)
        frappe.db.commit()
        return dict(name=row.name,state='Ready',code='OK')
    except google.RouteOptimizationError as exc:
        return _failed(eta_name,exc.code)
    except Exception:
        return _failed(eta_name,'STALE')


@frappe.whitelist(methods=['POST'])
def close_interrupted_eta(trip_name, eta_name, reason, operator_session_token):
    trip,operator,session,_detail=_access(trip_name,operator_session_token,True)
    frappe.only_for(('Stock Manager','System Manager'))
    if not views._all(operator) or not operator.get('can_override') or not str(reason or '').strip():
        frappe.throw('A Supervisor with Override must give an interruption reason',frappe.PermissionError)
    trip=actions._root(trip.name)
    row=frappe.get_doc(REQUEST,eta_name,for_update=True)
    if row.delivery_trip!=trip.name or row.company!=trip.company:
        frappe.throw('ETA request belongs to another Trip',frappe.PermissionError)
    if row.status in ACTIVE:
        if (_now()-model.timestamp(row.requested_at)).total_seconds()<180:
            frappe.throw('Wait three minutes before closing an interrupted ETA request')
        row.status='Failed';row.outcome_code='INTERRUPTED';row.finished_at=_iso();_save(row)
        record('Journey ETA Interrupted',reference_doctype=trip.doctype,reference_name=trip.name,
            operator=operator.employee,operator_session=session.name,idempotency_key='journey-interrupted:'+row.name,
            notes=str(reason).strip(),payload=dict(request=row.name))
    return _view(row)
