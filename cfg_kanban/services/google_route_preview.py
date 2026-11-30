"""Office-only, map-free, transient Google comparison. Never apply a proposal.

The database and RQ contain our request metadata only. Provider content travels once
through a private realtime user event, never through a job result or a saved Run.
"""
import re

import frappe
from frappe.utils import get_datetime, now_datetime

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.services import google_route_connection as connection
from cfg_kanban.services import route_planner as planner
from cfg_kanban.services import route_planner_model as model

DOC = 'CFG Kanban Google Preview'
EVENT = 'cfg_google_route_preview'
METHOD = 'cfg_kanban.services.google_route_preview.run_preview'
ACTIVE = ('Queued', 'Running')
DISPLAY_SECONDS = 300
CODES = dict(OK='Preview sent once to the requesting user. Google results were not saved.',
    STALE='Trip, source data or connection changed. This result was discarded.',
    AUTHORITY='The requesting user no longer has the required access.',
    INTERRUPTED='Office marked this request interrupted. A provider request may already have been billed.',
    DELIVERY='The live preview could not be sent. Results were not saved; do not retry automatically.',
    UNEXPECTED='Preview did not complete. Review this request before explicitly starting another paid preview.')


def preview_has_permission(doc, user=None, ptype=None, **kwargs):
    if ptype not in (None, 'read', 'select', 'print', 'export'):
        return None
    try:
        trip = frappe.get_doc(planner.office.TRIP, doc.delivery_trip)
        if trip.company != doc.company:
            return False
        for source in (trip, frappe.get_doc('Company', doc.company)):
            if not frappe.has_permission(source.doctype, 'read', doc=source,
                    user=user or frappe.session.user, throw=False):
                return False
    except Exception:
        return False
    return None


def preview_query_conditions(user=None):
    try:
        names = frappe.get_list(planner.office.TRIP, user=user or frappe.session.user,
            pluck='name', limit_page_length=0)
    except frappe.PermissionError:
        return '1=0'
    if not names:
        return '1=0'
    return '`tabCFG Kanban Google Preview`.`delivery_trip` in (' + ','.join(frappe.db.escape(n) for n in names) + ')'


def _save(doc, insert=False):
    doc.flags.cfg_google_preview = True
    return doc.insert(ignore_permissions=True) if insert else doc.save(ignore_permissions=True)


def _settings(snapshot):
    name = snapshot['settings'].get('name')
    return planner.office._read(planner.SETTINGS, name) if name else None


def _setup_errors(setup):
    if setup is None:
        return ['Create Company Planner Settings before enabling Google previews']
    errors = []
    if setup.get('google_preview_enabled') not in (1, '1', True):
        errors.append('Company Planner Settings: enable Enable Google Trip Preview')
    if setup.get('google_preview_reviewed') not in (1, '1', True):
        errors.append('Company Planner Settings: complete the review, then select Preview Data Handling Reviewed')
    for field, label in (('google_terms_url', 'Public Application Terms URL'),
            ('google_privacy_url', 'Public Application Privacy URL'),
            ('google_review_reference', 'Agreement Review Reference')):
        if not setup.get(field):
            errors.append('Company Planner Settings: enter ' + label)
    if (setup.get('google_agreement_type') or 'Not Reviewed') == 'Not Reviewed':
        errors.append('Company Planner Settings: select the applicable Google Agreement Type')
    return errors


def _policy(trip, snapshot, setup=None):
    if frappe.conf.get('cfg_google_route_preview_enabled') not in (1, '1', True):
        raise ValueError('The administrator must explicitly enable site Google Trip previews')
    setup = setup if setup is not None else _settings(snapshot)
    errors = _setup_errors(setup)
    if errors:
        raise ValueError('\n'.join(errors))
    limit = int(model.number(setup.get('google_preview_limit'), 'Maximum Google previews per Trip', integer=True, maximum=20))
    # Reuse Company/settings access, explicit alias allowlist and isolated-runtime fencing.
    return connection._read_configuration(trip.company), limit, setup


def _context(trip, current=False):
    snapshot, ready = planner._ready(trip, current=current)
    planner._require_ready(snapshot, ready)
    config, limit, setup = _policy(trip, snapshot)
    return snapshot, ready, config, limit, setup


def _view(doc, input_key=None, configuration_key=None):
    result = {field: doc.get(field) for field in ('name', 'delivery_trip', 'company', 'status',
        'requested_by', 'requested_on', 'started_on', 'finished_on', 'source_modified',
        'source_revision', 'connection_profile', 'project_id', 'shipment_count', 'attempt_number', 'outcome_code')}
    result.update(message=CODES.get(doc.get('outcome_code'), google.MESSAGES.get(doc.get('outcome_code'), '')),
        live_trip_acceptance=False,
        stale=bool(input_key and doc.input_key != input_key or configuration_key and doc.configuration_key != configuration_key))
    if doc.requested_by == frappe.session.user:
        result['request_token'] = doc.request_token
    return result


@frappe.whitelist(methods=['POST'])
def get_preview_panel(trip_name):
    trip = planner._authorize(trip_name)
    snapshot, ready = planner._ready(trip)
    errors = list(ready['errors'])
    config, limit, setup = None, None, _settings(snapshot)
    if setup is not None:
        try:
            limit = int(model.number(setup.get('google_preview_limit'), 'Maximum Google previews per Trip', integer=True, maximum=20))
        except ValueError:
            pass  # Show an unset limit; policy still rejects an invalid limit before queueing.
    try:
        config, limit, setup = _policy(trip, snapshot, setup)
    except (google.RouteOptimizationError, ValueError) as exc:
        errors.extend(str(exc).splitlines())
    rows = planner._current_rows(DOC, {'delivery_trip': trip.name, 'company': trip.company}, ['name'])
    history = [_view(planner.office._read(DOC, row.name), model.fingerprint(snapshot),
        config['fingerprint'] if config else None) for row in rows]
    history.sort(key=lambda row: str(row.get('requested_on') or '') + row['name'], reverse=True)
    if limit and len(rows) >= limit:
        errors.append('Google preview attempt limit reached for this Trip; administrator review is required')
    return dict(trip=trip.name, company=trip.company, source_modified=planner._stamp(trip.modified),
        source_revision=trip.planning_revision, input_key=model.fingerprint(snapshot),
        planning_timezone=snapshot['settings'].get('planning_timezone') or model.DEFAULT_TIMEZONE,
        original=[dict(stop_key=row['stop_key'], customer=row['customer'], site_name=row['site_name']) for row in snapshot['stops']],
        history=history[:20], ready=not errors, errors=errors,
        warnings=[warning for warning in ready['warnings'] if warning != model.MOCK_NOTICE],
        shipment_count=len(snapshot['stops']), attempts_used=len(rows), attempts_limit=limit,
        settings=setup.name if setup is not None else None,
        terms_url=setup.get('google_terms_url') if setup else None,
        privacy_url=setup.get('google_privacy_url') if setup else None, display_seconds=DISPLAY_SECONDS,
        live_trip_acceptance=False)


def _token(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', value):
        frappe.throw('Use the original Google preview request token')
    return value


@frappe.whitelist(methods=['POST'])
def request_preview(trip_name, expected_modified, request_token):
    request_token = _token(request_token)
    trip = planner._locked(trip_name)
    key = model.fingerprint(dict(trip=trip.name, company=trip.company,
        user=frappe.session.user, request_token=request_token))
    rows = planner._current_rows(DOC, {'request_key': key}, ['name'], True)
    if rows:
        return _view(planner.office._read(DOC, rows[0].name, current=True))
    if getattr(frappe.flags, 'in_migrate', False):
        frappe.throw('Request Google previews after migration has finished')
    if planner._stamp(expected_modified) != planner._stamp(trip.modified):
        frappe.throw('The Trip changed; reload before requesting a Google preview')
    snapshot, ready, config, limit, _setup = _context(trip, current=True)
    rows = planner._current_rows(DOC, {'delivery_trip': trip.name, 'company': trip.company}, ['name', 'status'], True)
    if any(row.status in ACTIVE for row in rows):
        frappe.throw('A Google preview is already queued or running for this Trip; refresh its status')
    if len(rows) >= limit:
        frappe.throw('Google preview attempt limit reached for this Trip; administrator review is required')
    scope = config['scope']
    doc = frappe.get_doc(dict(doctype=DOC, delivery_trip=trip.name, company=trip.company,
        request_key=key, request_token=request_token, input_key=model.fingerprint(snapshot),
        configuration_key=config['fingerprint'], source_modified=planner._stamp(trip.modified),
        source_revision=trip.planning_revision, status='Queued', requested_by=frappe.session.user,
        requested_on=now_datetime(), connection_profile=scope['connection_profile'],
        project_id=config['project'], shipment_count=len(ready['model']['shipments']), attempt_number=len(rows) + 1))
    _save(doc, insert=True)
    frappe.enqueue(METHOD, queue='short', timeout=90, enqueue_after_commit=True, preview_name=doc.name)
    return _view(doc)


@frappe.whitelist(methods=['POST'])
def mark_interrupted(preview_name):
    initial = planner.office._read(DOC, preview_name)
    trip = planner._locked(initial.delivery_trip)
    doc = planner.office._read(DOC, preview_name, current=True)
    if doc.company != trip.company:
        frappe.throw('Preview belongs to another Company', frappe.PermissionError)
    if doc.status not in ACTIVE:
        return _view(doc)
    if (now_datetime() - get_datetime(doc.started_on or doc.requested_on)).total_seconds() <= 120:
        frappe.throw('Wait at least two minutes before marking a queued/running preview interrupted')
    doc.status, doc.outcome_code, doc.finished_on = 'Interrupted', 'INTERRUPTED', now_datetime()
    doc.interrupted_by = frappe.session.user
    _save(doc)
    return _view(doc)


def _worker_access(doc):
    if (frappe.session.user != doc.requested_by
            or not frappe.db.get_value('User', doc.requested_by, 'enabled')):
        raise frappe.PermissionError('Preview requester changed')
    trip = planner._locked(doc.delivery_trip)
    if doc.company != trip.company:
        raise frappe.PermissionError('Preview Company changed')
    return trip


def _matches(doc, snapshot, config):
    return doc.input_key == model.fingerprint(snapshot) and doc.configuration_key == config['fingerprint']


def _failed(preview_name, code, delivery_failed=False):
    """Worker-only best-effort metadata outcome; never propagate exception locals to RQ."""
    try:
        frappe.db.rollback()
        doc = frappe.get_doc(DOC, preview_name, for_update=True)
        if doc.status in ACTIVE or (delivery_failed and doc.status == 'Preview Sent'):
            doc.status, doc.outcome_code, doc.finished_on = 'Failed', code, now_datetime()
            _save(doc)
            frappe.db.commit()
    except Exception:
        try:
            frappe.db.rollback()
        except Exception:
            pass
    return dict(state='Failed', code=code, live_trip_acceptance=False)


def run_preview(preview_name):
    """After-commit worker. The sole result-content exit is private Redis pub/sub."""
    try:
        from rq import get_current_job
        job = get_current_job()
        if (not job or job.kwargs.get('site') != frappe.local.site or job.kwargs.get('method') != METHOD
                or (job.kwargs.get('kwargs') or {}) != dict(preview_name=preview_name)
                or job.kwargs.get('user') != frappe.session.user
                or getattr(getattr(frappe.local, 'job', None), 'method', None) != METHOD):
            return dict(state='Rejected', code='WORKER_REQUIRED', live_trip_acceptance=False)
        initial = planner.office._read(DOC, preview_name)
        trip = _worker_access(initial)
        doc = planner.office._read(DOC, preview_name, current=True)
        if doc.status != 'Queued':
            frappe.db.rollback()
            return dict(state=doc.status, live_trip_acceptance=False)
        snapshot, ready, config, _limit, _setup = _context(trip, current=True)
        if not _matches(doc, snapshot, config):
            return _failed(preview_name, 'STALE')
        doc.status, doc.started_on = 'Running', now_datetime()
        _save(doc)
        frappe.db.commit()  # Release every document lock before authentication or HTTP.
        response = runtime.preview(config, ready['model'])
        proposal = response['proposal']
        model.validate_proposal(ready['model'], proposal)
        frappe.db.rollback()  # Start fresh native reads after the external call.
        trip = _worker_access(doc)
        current = planner.office._read(DOC, preview_name, current=True)
        if current.status != 'Running':
            frappe.db.rollback()
            return dict(state=current.status, live_trip_acceptance=False)
        snapshot, fresh, config, _limit, _setup = _context(trip, current=True)
        if not _matches(current, snapshot, config):
            return _failed(preview_name, 'STALE')
        model.validate_proposal(fresh['model'], proposal)
        mapping = {f'S{i:04d}': row for i, row in enumerate(snapshot['stops'], 1)}
        proposed = [dict(stop_key=mapping[row['shipment_label']]['stop_key'],
            start_time=row['start_time']) for row in proposal['visits']]
        content = dict(preview_name=current.name, request_token=current.request_token,
            trip=trip.name, company=trip.company, requested_by=current.requested_by,
            source_modified=current.source_modified, input_key=current.input_key,
            planning_timezone=snapshot['settings'].get('planning_timezone') or model.DEFAULT_TIMEZONE,
            proposed=proposed, end_time=proposal['end_time'], display_seconds=DISPLAY_SECONDS,
            live_trip_acceptance=False)
        current.status, current.outcome_code, current.finished_on = 'Preview Sent', 'OK', now_datetime()
        _save(current)
        frappe.db.commit()  # Metadata only; no itinerary, estimates or route response are saved.
        try:
            # In v15 a worker's task_id takes precedence over user= unless room is explicit.
            frappe.publish_realtime(EVENT, content, room='user:' + current.requested_by,
                user=current.requested_by, after_commit=False)
        except Exception:
            return _failed(preview_name, 'DELIVERY', delivery_failed=True)
        return dict(state='Preview Sent', code='OK', live_trip_acceptance=False)
    except frappe.PermissionError:
        return _failed(preview_name, 'AUTHORITY')
    except google.RouteOptimizationError as exc:
        return _failed(preview_name, exc.code)
    except Exception:
        # Never send a provider exception/body, response local or customer label to RQ logs/results.
        return _failed(preview_name, 'UNEXPECTED')
