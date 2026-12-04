"""Reviewed Draft-only Google acceptance and assigned-operator road access.

No Google solve, ERP posting or server-side provider archive occurs here. The
bounded, versioned S3 report is verified before a normal Trip save. Only first-party
decision metadata enters the application receipt; operational order remains on Trip.
"""
import copy
import datetime as dt
import gzip
import hashlib
import io
import json
import re

import frappe
from frappe.utils import cint, get_datetime, now_datetime

from cfg_kanban.services import route_planner as planner
from cfg_kanban.services import route_artifacts as artifacts
from cfg_kanban.services import google_road_preview as roads
from cfg_kanban.services import google_route_preview as previews
from cfg_kanban.services import route_planner_model as model
from cfg_kanban.services.customer_locations import delivery_pin
from cfg_kanban.services.events import record

DOC = 'CFG Kanban Google Application'
POLICY_FIELDS = ('google_operational_reviewed', 'google_operational_review_reference',
                 'google_apply_enabled', 'google_driver_map_enabled')
DISPATCH_WORKFLOW_FIELDS = ('auto_generate_dispatch', 'dispatch_profile', 'open_route_profile',
                           'open_route_plan', 'consolidated_customer_orders', 'allow_existing_lorry_sales')
WORKFLOW_CHECKS = ('auto_generate_dispatch', 'consolidated_customer_orders', 'allow_existing_lorry_sales')
MAX_BASIS_VERSIONS = 64


def validate_settings(doc):
    active = roads.enabled(doc.get('google_apply_enabled')) or roads.enabled(doc.get('google_driver_map_enabled'))
    if len(str(doc.get('google_operational_review_reference') or '')) > 2000:
        raise ValueError('Keep the Google operational review reference within 2000 characters')
    if active and (not roads.enabled(doc.get('google_operational_reviewed'))
                   or not str(doc.get('google_operational_review_reference') or '').strip()
                   or not roads.enabled(doc.get('google_road_storage_enabled'))):
        raise ValueError('Record the reviewed operational order/history, printing and driver Google Maps scope before enabling Google Apply or driver road views')


def _setup(company, current=False, driver=False):
    rows = planner._current_rows(planner.SETTINGS, {'company': company}, ['name'], current)
    if len(rows) != 1:
        frappe.throw('Select the Company Route Planner Settings first')
    # Drivers read policy internally; they never receive restricted settings fields.
    return (frappe.get_doc(planner.SETTINGS, rows[0].name) if driver
            else planner.office._read(planner.SETTINGS, rows[0].name, current=current))


def _policy(setup, driver=False):
    try:
        validate_settings(setup)
    except ValueError as exc:
        frappe.throw(str(exc))
    if not roads.enabled(frappe.conf.get('cfg_google_route_apply_enabled')):
        frappe.throw('The administrator has not enabled reviewed Google operational use on this site')
    if not roads.enabled(setup.get('google_apply_enabled')):
        frappe.throw('Company Planner Settings: enable reviewed Google Apply')
    if driver and not roads.enabled(setup.get('google_driver_map_enabled')):
        frappe.throw('Company Planner Settings: enable reviewed driver Google road views')
    approved = artifacts.policy(setup)
    if not approved:
        frappe.throw('Reviewed versioned route storage is required for Google Apply')
    return model.fingerprint(dict(company=setup.company, storage=approved['key'],
        review=setup.google_operational_review_reference))


def _basis_values(doc):
    """Own route inputs. Never include status, posting evidence, proof or GPS updates."""
    pins = []
    for row in doc.stops:
        site = planner.office._read('CFG Kanban Customer Scan Point', row.customer_scan_point)
        pins.append((row.stop_key, delivery_pin(site.get('delivery_location')),
                     bool(row.get('cancellation_request'))))
    business = planner.office._business(doc)
    business.pop('plans', None)  # Native driver projection checks generated links separately.
    return dict(business=business, planning=model.planning_metadata(doc), pins=pins)


def _blank_business(business, value):
    """Empty optional fields have the same meaning across Desk and database saves."""
    for field in ('region', 'direction', 'driver', 'vehicle_warehouse', 'source_warehouse',
                  'dispatch_profile', 'open_route_profile', 'open_route_plan'):
        if field in business and business[field] in (None, ''):
            business[field] = value
    business['stops'] = [tuple(value if index in (4, 5) and item in (None, '') else item
        for index, item in enumerate(row)) for row in business['stops']]


def _canonical_basis(values, doc):
    values = copy.deepcopy(values)
    _blank_business(values['business'], '')
    values['planning'] = model.canonical_planning_metadata(doc)
    return 'v2:' + model.fingerprint(values)


def basis(doc):
    """Versioned value-based fingerprint for new applications; never rewrite old receipts."""
    return _road_basis(_basis_values(doc), doc)


def _road_basis(values, doc):
    """Dispatch workflow settings do not change roads. Extra goods still change the load."""
    values = copy.deepcopy(values)
    for field in DISPATCH_WORKFLOW_FIELDS:
        values['business'].pop(field, None)
    # _business only includes route_stock when some dispatch option is configured.
    values['business'].setdefault('route_stock', [])
    return 'v3:' + _canonical_basis(values, doc)[3:]


def _legacy_number(text, style):
    if style == 'raw':
        return text
    value = model._planning_value(text, 'number')
    if not isinstance(value, model.Decimal):
        return text
    if not value:
        return ''  # Legacy metadata encoded a native zero/empty Float as empty text.
    if style == 'float':
        try:
            converted = float(value)
            if model._planning_value(converted, 'number') == value:
                return str(converted)
        except (OverflowError, ValueError):
            pass
    elif len(value.as_tuple().digits) + abs(value.as_tuple().exponent) <= 256:
        converted = format(value, 'f')
        return converted.rstrip('0').rstrip('.') if '.' in converted else converted
    return text


def _legacy_time(text, style):
    if style == 'raw':
        return text
    value = model._planning_value(text, 'time')
    if not isinstance(value, tuple) or value[0] != 'time':
        return text
    hours, remaining = divmod(value[1], 3600 * 1000000)
    minutes, remaining = divmod(remaining, 60 * 1000000)
    seconds, micros = divmod(remaining, 1000000)
    if style == 'minutes' and not seconds and not micros:
        return f'{hours:02d}:{minutes:02d}'
    hour = str(hours) if style == 'native' else f'{hours:02d}'
    return f'{hour}:{minutes:02d}:{seconds:02d}' + (f'.{micros:06d}' if micros else '')


def _matches_recorded_basis(recorded, values, doc):
    """Legacy compatibility proves an exact hash of equivalent field representations.

    No fuzzy quantities, unchecked field removal, S3 download or approval repair. A
    real route-input change cannot be transformed away. Unknown hashes fail closed.
    """
    if not isinstance(recorded, str):
        return False
    if recorded.startswith('v3:'):
        return recorded == _road_basis(values, doc)
    if recorded.startswith('v2:'):
        return recorded == _canonical_basis(values, doc)
    if not re.fullmatch('[a-f0-9]{64}', recorded):
        return False
    if recorded == model.fingerprint(values):
        return True
    # A bounded set of native Float and Time serialization profiles, not combinations
    # that alter per-line business values or try to reconstruct a different route.
    for number_style in ('raw', 'float', 'compact'):
        for time_style in ('raw', 'native', 'padded', 'minutes'):
            for blank_style in ('raw', 'empty', 'null'):
                candidate = copy.deepcopy(values)
                if blank_style != 'raw':
                    _blank_business(candidate['business'], '' if blank_style == 'empty' else None)
                metadata = candidate['planning']
                metadata['stops'] = [(key, _legacy_number(standard, number_style),
                    _legacy_number(assisted, number_style), _legacy_time(opens, time_style),
                    _legacy_time(closes, time_style), finish)
                    for key, standard, assisted, opens, closes, finish in metadata['stops']]
                metadata['lines'] = [(order, row, _legacy_number(weight, number_style))
                    for order, row, weight in metadata['lines']]
                if model.fingerprint(candidate) == recorded:
                    return True
    return False


def _workflow_value(field, value):
    if field in WORKFLOW_CHECKS:
        if value not in (None, '', 0, 1, '0', '1'):
            raise ValueError('Invalid workflow Check value')
        return int(value or 0)
    if value is not None and (not isinstance(value, str) or len(value) > 140):
        raise ValueError('Invalid workflow Link value')
    return value or ''


def _matches_dispatch_history(recorded, values, doc, application):
    """Prove a legacy receipt against post-Apply Version facts, without changing records.

    Only workflow fields are reconstructed on a private copy. Current route inputs,
    pins and quantities are never reversed. The original complete hash must match;
    missing, inconsistent or excessive history leaves access blocked.
    """
    if (application is None or application.name != doc.get('google_route_application')
            or application.delivery_trip != doc.name or application.company != doc.company
            or application.basis_hash != recorded or not application.applied_on
            or cint(application.resulting_revision) < 1):
        return False
    rows = frappe.get_all('Version', filters=dict(ref_doctype=doc.doctype, docname=doc.name,
        creation=['>=', application.applied_on]), fields=['name', 'data'],
        order_by='creation desc, name desc', limit_page_length=MAX_BASIS_VERSIONS + 1)
    if len(rows) > MAX_BASIS_VERSIONS:
        return False
    size = 0
    candidate = copy.deepcopy(doc)
    for row in rows:
        if not isinstance(row, dict):
            return False
        data = row.get('data')
        if not isinstance(data, str):
            return False
        size += len(data.encode('utf-8'))
        if size > 1024 * 1024:
            return False
        try:
            version = json.loads(data)
            if not isinstance(version, dict) or not isinstance(version.get('changed', []), list):
                return False
            changed = False
            for change in version.get('changed', []):
                if (not isinstance(change, list) or len(change) != 3
                        or not isinstance(change[0], str)):
                    return False
                field, before, after = change
                if field not in DISPATCH_WORKFLOW_FIELDS:
                    continue
                if _workflow_value(field, candidate.get(field)) != _workflow_value(field, after):
                    return False
                _workflow_value(field, before)
                setattr(candidate, field, before)
                changed = True
        except (ValueError, TypeError, RecursionError):
            return False
        if changed:
            previous = dict(values, business=planner.office._business(candidate))
            previous['business'].pop('plans', None)
            if _road_basis(previous, candidate) != _road_basis(values, doc):
                return False
            if _matches_recorded_basis(recorded, previous, candidate):
                return True
    return False


def _matches_basis(recorded, doc, application=None):
    values = _basis_values(doc)
    if _matches_recorded_basis(recorded, values, doc):
        return True
    if not isinstance(recorded, str) or not re.fullmatch(r'(?:v2:)?[a-f0-9]{64}', recorded):
        return False
    return _matches_dispatch_history(recorded, values, doc, application)


def _stamp(value):
    return planner._stamp(value)


def _reference(doc, trip, setup, current=False, driver=None):
    """Trusted metadata check shared by office and the narrowly scoped driver endpoint."""
    approved = artifacts.policy(setup)
    if (doc.delivery_trip != trip.name or doc.company != trip.company or not approved
            or doc.policy_key != approved['key'] or not artifacts._safe_key(doc)):
        frappe.throw('The route snapshot identity or approved storage policy changed')
    namespace = hashlib.sha256((frappe.local.site + '\0' + trip.company).encode()).hexdigest()[:32]
    expected = f"{doc.environment}/cfg-kanban/route-planning/{namespace}/{doc.artifact_id}/proposal.json.gz"
    if doc.object_key != expected or doc.status != 'Available' or get_datetime(doc.expires_on) <= now_datetime():
        frappe.throw('The route snapshot is expired, unavailable or has an invalid Company namespace')
    request = frappe.get_doc(previews.DOC, doc.preview_request, for_update=current)
    if (request.company != trip.company or request.delivery_trip != trip.name
            or request.route_artifact != doc.name or request.status != 'Preview Sent'
            or request.request_mode not in roads.MODES):
        frappe.throw('The snapshot is not linked to a successful detailed Google request')
    for doctype, name in json.loads(doc.source_references_json or '[]'):
        if driver is not None and doctype == planner.office.TRIP:
            if name != trip.name:
                frappe.throw('The road snapshot references another Trip', frappe.PermissionError)
            from cfg_kanban.services.driver_routes import _trip
            _trip(name, driver, current=current)
        else:
            planner.office._read(doctype, name)
    return request, approved['config']


def _load(doc, config):
    """One bounded S3 read, outside Trip locks. Never expose SDK exceptions or signed URLs."""
    body = None
    try:
        expected = int(doc.size_bytes)
        if not 0 < expected <= artifacts.MAX_FILE + 1024:
            raise ValueError('size')
        response = artifacts.media._s3_client(config).get_object(Bucket=doc.bucket,
            Key=doc.object_key, VersionId=doc.version_id)
        body = response['Body']
        compressed = body.read(artifacts.MAX_FILE + 1025)
        if len(compressed) != expected:
            raise ValueError('size')
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
            raw = stream.read(artifacts.MAX_FILE + 1)
        if (len(raw) != int(doc.uncompressed_size) or len(raw) > artifacts.MAX_FILE
                or hashlib.sha256(raw).hexdigest() != doc.content_sha256):
            raise ValueError('integrity')
        saved = json.loads(raw)
        if (saved.get('schema') != 1 or saved.get('request') != doc.preview_request
                or saved.get('trip') != doc.delivery_trip or saved.get('company') != doc.company):
            raise ValueError('identity')
        return saved
    except Exception:
        pass
    finally:
        if body is not None:
            try:
                body.close()
            except Exception:
                pass
    frappe.throw('Could not verify the versioned S3 route snapshot; no Trip was changed')


def _utc_now():
    return dt.datetime.now(dt.timezone.utc)


def _existing(trip, artifact, key, fingerprint, current=False):
    rows = planner._current_rows(DOC, {'request_key': key}, ['name'], current)
    if not rows:
        rows = planner._current_rows(DOC, {'route_artifact': artifact}, ['name'], current)
    if not rows:
        return None
    application = planner.office._read(DOC, rows[0].name, current=current)
    if application.delivery_trip != trip.name or application.company != trip.company:
        frappe.throw('Google application belongs to another Trip or Company', frappe.PermissionError)
    if application.route_artifact != artifact or application.payload_hash != fingerprint:
        frappe.throw('The original Google Apply decision has a different payload; inspect its recorded application')
    return _receipt(application, True)


def application_has_permission(doc, user=None, ptype=None, **kwargs):
    if ptype not in (None, 'read', 'select'):
        return False
    if previews.preview_has_permission(doc, user, ptype) is False:
        return False
    try:
        source = frappe.get_doc(artifacts.DOC, doc.route_artifact)
        return artifacts.artifact_has_permission(source, user, ptype)
    except Exception:
        return False


def application_query_conditions(user=None):
    return previews.preview_query_conditions(user).replace('tabCFG Kanban Google Preview', 'tab' + DOC)

@frappe.whitelist(methods=['POST'])
def get_apply_context(artifact_name):
    artifact = frappe.get_doc(artifacts.DOC, artifact_name)
    artifact.check_permission('read')
    trip = planner._authorize(artifact.delivery_trip)
    rows = planner._current_rows(DOC, {'route_artifact': artifact.name}, ['name'])
    if rows:
        return dict(ready=False, recorded=_receipt(planner.office._read(DOC, rows[0].name), True))
    setup = _setup(trip.company)
    _policy(setup)
    request, _ = _reference(artifact, trip, setup)
    request.check_permission('read')
    snapshot, ready, configuration, _limit, setup = previews._context(trip, request_mode=request.request_mode)
    if request.input_key != model.fingerprint(snapshot) or request.configuration_key != configuration['fingerprint']:
        frappe.throw('This snapshot has stale inputs or connection settings; calculate a fresh proposal')
    return dict(ready=True, trip=trip.name, artifact=artifact.name, mode=request.request_mode,
        expected_modified=_stamp(trip.modified), expires_on=artifact.expires_on,
        assisted_crew_required=request.request_mode in ('Road Assisted', 'Road Assisted Office Order'))


def _receipt(application, replay=False):
    application.check_permission('read')
    return dict(applied=True, already_recorded=replay, application=application.name,
        trip=application.delivery_trip, artifact=application.route_artifact,
        mode=application.mode, applied_by=application.applied_by,
        applied_on=str(application.applied_on), planning_revision=application.resulting_revision)



def _proposal(saved, snapshot, payload, mode):
    content = saved['content']; road = content['road']
    if (content.get('trip') != snapshot['trip']['name'] or content.get('company') != snapshot['trip']['company']
            or content.get('preview_name') != saved.get('request')):
        raise ValueError('Snapshot content identity differs from its request')
    if (road.get('mode') != mode or content.get('input_key') != model.fingerprint(snapshot)
            or content.get('source_modified') != snapshot['trip']['modified']):
        raise ValueError('Snapshot planning identity differs from the current Trip')
    mapping = {r['stop_key']: f'S{i:04d}' for i, r in enumerate(snapshot['stops'], 1)}
    fields = ('legs', 'summary', 'traffic_requested', 'traffic_infeasible', 'timing_warning',
        'operating_cost', 'objective_cost', 'objective_breakdown', 'start_time', 'calculated_return')
    original = {k: copy.deepcopy(road[k]) for k in fields}
    for leg in original['legs']:
        for field in ('from_label', 'to_label'):
            leg[field] = mapping.get(leg[field], leg[field])
    result = dict(vehicle_label=payload['vehicle_label'], skipped_shipments=[], end_time=content['end_time'],
        visits=[dict(shipment_label=mapping[r['stop_key']], start_time=r['start_time']) for r in content['proposed']],
        road=original)
    roads.details.validate(payload, result)
    if (road['traffic_infeasible'] or road['timing_warning']
            or any(r['traffic_unavailable'] for r in road['legs'])):
        raise ValueError('Resolve the traffic availability or timing warnings before applying this proposal')
    if roads.content(payload, result, snapshot, mode) != road:
        raise ValueError('The stored road report differs from its verified planning inputs')
    return [r['stop_key'] for r in content['proposed']]

@frappe.whitelist(methods=['POST'])
def apply_proposal(artifact_name, expected_modified, reason, event_token, assisted_crew_confirmed=0):
    if not isinstance(event_token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', event_token):
        frappe.throw('Keep the original Google Apply request identity')
    reason = planner._reason(reason)
    initial = frappe.get_doc(artifacts.DOC, artifact_name)
    initial.check_permission('read')
    trip = planner._authorize(initial.delivery_trip)
    values = dict(trip=trip.name, artifact=artifact_name, modified=_stamp(expected_modified),
        reason=reason, assisted_crew_confirmed=bool(cint(assisted_crew_confirmed)))
    fingerprint = model.fingerprint(values)
    key = model.fingerprint(dict(trip=trip.name, user=frappe.session.user, token=event_token))
    replay = _existing(trip, artifact_name, key, fingerprint)
    if replay:
        return replay
    setup = _setup(trip.company); _policy(setup)
    request, config = _reference(initial, trip, setup)
    request.check_permission('read')
    saved = _load(initial, config)
    # No explicit commit: the normal Frappe POST transaction owns Trip, receipt and event.
    trip = planner._locked(trip.name)
    replay = _existing(trip, artifact_name, key, fingerprint, True)
    if replay:
        return replay
    artifact = frappe.get_doc(artifacts.DOC, artifact_name, for_update=True)
    artifact.check_permission('read')
    if any(artifact.get(f) != initial.get(f) for f in ('version_id','content_sha256','object_key','policy_key')):
        frappe.throw('The route snapshot changed while it was being read')
    setup = _setup(trip.company, True); policy_key = _policy(setup)
    request, _ = _reference(artifact, trip, setup, True)
    if _stamp(trip.modified) != values['modified']:
        frappe.throw('The Trip changed; reload before applying a Google proposal')
    snapshot, ready, config, _limit, setup = previews._context(trip, current=True, request_mode=request.request_mode)
    if (request.input_key != model.fingerprint(snapshot)
            or request.source_modified != _stamp(trip.modified)
            or request.configuration_key != config['fingerprint']):
        frappe.throw('Source orders, balances, locations or planning configuration changed; calculate a new proposal')
    payload = roads.configure(ready['model'], setup, trip, request.request_mode)
    try:
        ordered = _proposal(saved, snapshot, payload, request.request_mode)
    except (ValueError, KeyError, TypeError):
        ordered = None
    if ordered is None:
        frappe.throw('The snapshot cannot be applied: review its exact stops, inputs, road metrics and traffic warnings')
    if request.request_mode in ('Road Assisted', 'Road Assisted Office Order') and not values['assisted_crew_confirmed']:
        frappe.throw('Confirm that the assisted staffing is arranged before applying an assisted proposal')
    if model.timestamp(payload['start_time']) <= _utc_now():
        frappe.throw('Apply a future departure proposal; this Trip planning date has already passed')
    remaining = (get_datetime(artifact.expires_on) - now_datetime()).total_seconds()
    required = (model.timestamp(saved['content']['end_time']) - _utc_now()).total_seconds() + 60
    if remaining < required:
        frappe.throw('The snapshot expires before the planned depot return; use permitted retention covering the Trip or calculate closer to departure')
    write_token = model._GOOGLE_APPLICATION_WRITE.set(True)
    try:
        return _persist(trip, artifact, request, key, fingerprint, policy_key, reason, values, ordered)
    finally:
        model._GOOGLE_APPLICATION_WRITE.reset(write_token)


def _persist(trip, artifact, request, key, fingerprint, policy_key, reason, values, ordered):
    application = frappe.get_doc(dict(doctype=DOC, delivery_trip=trip.name, company=trip.company,
        route_artifact=artifact.name, preview_request=request.name, mode=request.request_mode,
        reason=reason, assisted_crew_confirmed=values['assisted_crew_confirmed'],
        request_key=key, payload_hash=fingerprint, policy_key=policy_key,
        applied_by=frappe.session.user, applied_on=now_datetime()))
    application.insert(ignore_permissions=True)
    stops = {row.stop_key: row.as_dict() for row in trip.stops}
    trip.set('stops', [stops[key] for key in ordered])
    positions = {row.stop_key: index for index, row in enumerate(trip.stops, 1)}
    for row in trip.stops:
        row.idx = positions[row.stop_key]
    trip.set('orders', sorted([row.as_dict() for row in trip.orders], key=lambda row: positions[row['stop_key']]))
    for index, row in enumerate(trip.orders, 1):
        row.idx = index
    trip.google_route_application = application.name
    trip.google_route_applied_by = frappe.session.user
    trip.google_route_applied_on = application.applied_on
    planner._flag(trip, True).save()  # Native validation, exact SO assignments and LIFO.
    application.basis_hash, application.resulting_revision = basis(trip), trip.planning_revision
    application.save(ignore_permissions=True)
    record('Google Route Applied', reference_doctype=planner.office.TRIP, reference_name=trip.name,
        idempotency_key='google-apply:' + application.name,
        payload=dict(application=application.name, artifact=artifact.name, mode=request.request_mode,
            resulting_revision=trip.planning_revision, reason=reason))
    return _receipt(application)


@frappe.whitelist(methods=['POST'])
def driver_road_view(trip_name, operator_session_token):
    from cfg_kanban.services import driver_routes
    operator, _session = driver_routes._access(operator_session_token)
    trip = driver_routes._trip(trip_name, operator)
    # Full native business projection rechecks every current order/site/warehouse.
    detail = driver_routes.get_driver_trip(trip_name, operator_session_token)
    if not trip.get('google_route_application'):
        frappe.throw('This Trip has no applied Google road proposal')
    app = frappe.get_doc(DOC, trip.google_route_application)
    if app.delivery_trip != trip.name or app.company != trip.company:
        frappe.throw('The applied road decision belongs to another Trip', frappe.PermissionError)
    setup = _setup(trip.company, driver=True)
    if app.policy_key != _policy(setup, True):
        frappe.throw('The operational Google policy changed; ask the office to review this Trip')
    if not _matches_basis(app.basis_hash, trip, app):
        frappe.throw('The Trip order, quantities, dates, staffing or customer pins changed; the stored road route needs office review')
    expected = [r.stop_key for r in trip.stops]
    actual = [r['stop_key'] for r in detail['stops']]
    if actual != expected or detail.get('cancelled_stops'):
        frappe.throw('The active stop sequence differs from the applied road route; continue delivery controls and ask the office to replan')
    artifact = frappe.get_doc(artifacts.DOC, app.route_artifact)
    _request, config = _reference(artifact, trip, setup, driver=operator)
    if _request.request_mode != app.mode or _request.name != app.preview_request:
        frappe.throw('The applied road request identity changed')
    remaining = int((get_datetime(artifact.expires_on) - now_datetime()).total_seconds())
    if remaining < 1:
        frappe.throw('The approved road snapshot has expired')
    try:
        url = artifacts.media._s3_client(config).generate_presigned_url('get_object',
            Params=dict(Bucket=artifact.bucket, Key=artifact.object_key, VersionId=artifact.version_id,
                ResponseCacheControl='private, no-store'), ExpiresIn=min(60, remaining))
    except Exception:
        url = None
    if not url:
        frappe.throw('Could not authorize the private road download')
    return dict(trip=trip.name, company=trip.company, application=app.name, artifact=artifact.name,
        request=artifact.preview_request, mode=app.mode, applied_by=app.applied_by,
        applied_on=str(app.applied_on), expires_on=str(artifact.expires_on), display_seconds=min(300, remaining),
        sha256=artifact.content_sha256, uncompressed_size=artifact.uncompressed_size,
        url=url, browser_key=roads.map_key(trip.company), terms_url=setup.get('google_terms_url'),
        privacy_url=setup.get('google_privacy_url'))
