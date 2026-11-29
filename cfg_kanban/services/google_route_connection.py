"""Administrator-only, validation-only probe executed by an actual short-queue worker.

RQ retains our diagnostic metadata for its normal result TTL. Google response bodies,
tokens, credential files, route estimates and customer/stock data are never saved.
This does not enable the Google provider or acceptance on a Delivery Trip.
"""
import datetime as dt
import hashlib
from importlib.metadata import PackageNotFoundError, version
import os
import re
import socket

import frappe
from frappe.utils.background_jobs import get_job

from cfg_kanban.integrations import google_route_optimizer as google
from cfg_kanban.integrations import google_route_runtime as runtime
from cfg_kanban.services import route_planner_model as model

METHOD = 'cfg_kanban.services.google_route_connection._run_check'
ROLES = ('System Manager', 'CFG Kanban System Maintenance')


def _admin():
    frappe.only_for(ROLES)


def _request_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', value):
        frappe.throw('Use a connection check ID of 16 to 64 letters, digits, hyphens or underscores')
    return value


def _job_id(check_id):
    return 'cfg-google-route-check-' + hashlib.sha256(check_id.encode()).hexdigest()


def _configuration():
    try:
        return runtime.read_configuration(frappe.conf)
    except google.RouteOptimizationError as exc:
        frappe.throw(str(exc))


def _scoped_job(check_id):
    job = get_job(_job_id(check_id))
    if job is None:
        return None
    arguments = job.kwargs
    values = arguments.get('kwargs') or {}
    if (arguments.get('site') != frappe.local.site or arguments.get('method') != METHOD
            or values.get('check_id') != check_id or values.get('requested_by') != frappe.session.user):
        frappe.throw('This connection check does not belong to this site and administrator', frappe.PermissionError)
    return job


def _view(check_id, job):
    result = dict(check_id=check_id, mode='VALIDATE_ONLY', live_trip_acceptance=False)
    if job is None:
        return dict(result, state='Not Found',
            message='No retained job was found. Use a new check ID for an explicit fresh probe.')
    state = job.get_status()
    state = getattr(state, 'value', state)
    if state == 'finished':
        outcome = job.result
        allowed = {'state', 'code', 'message', 'project_id', 'service_account', 'worker',
            'queue', 'checked_on', 'google_auth_version', 'process_id', 'worker_google_auth_version',
            'requests_version', 'python_executable', 'python_prefix', 'helper_process_id',
            'isolated', 'system_site_packages', 'imdsv2_verified', 'credential_source'}
        if (not isinstance(outcome, dict) or set(outcome) - allowed
                or outcome.get('state') not in ('Passed', 'Failed')):
            return dict(result, state='Failed', code='RESULT', message='Unexpected worker check result.')
        return dict(result, **outcome)
    labels = {'queued': 'Queued', 'started': 'Running', 'deferred': 'Queued', 'scheduled': 'Queued'}
    return dict(result, state=labels.get(state, 'Failed'),
        **({} if state in labels else dict(code='WORKER',
            message='The worker did not complete this check. Review worker health; use a new check ID for an explicit retry.')))


@frappe.whitelist()
def get_check(check_id):
    _admin()
    check_id = _request_id(check_id)
    return _view(check_id, _scoped_job(check_id))


@frappe.whitelist(methods=['POST'])
def inspect_runtime():
    """Read-only package/path check. No metadata or Google HTTP and no ERP writes."""
    _admin()
    try:
        return dict(mode='INSPECT_ONLY', live_trip_acceptance=False,
            **runtime.inspect_runtime(_configuration()))
    except google.RouteOptimizationError as exc:
        frappe.throw(str(exc))


@frappe.whitelist(methods=['POST'])
def enqueue_check(check_id):
    _admin()
    check_id = _request_id(check_id)
    if getattr(frappe.flags, 'in_migrate', False) or getattr(getattr(frappe.local, 'flags', None), 'in_migrate', False):
        frappe.throw('Run the Google connection check after migration has finished')
    # Serialize the native get/enqueue pair. RQ job IDs alone do not close that race.
    key = frappe.cache.make_key('cfg_google_route_probe:' + _job_id(check_id))
    with frappe.cache.lock(key, timeout=15, blocking_timeout=3):
        existing = _scoped_job(check_id)
        if existing is not None:
            return _view(check_id, existing)  # Never resubmit a completed/failed retained check.
        configuration = _configuration()
        frappe.enqueue(METHOD, queue='short', timeout=90, is_async=True, now=False,
            enqueue_after_commit=False, job_id=_job_id(check_id), deduplicate=True,
            check_id=check_id, requested_by=frappe.session.user,
            configuration_fingerprint=configuration['fingerprint'])
        return dict(check_id=check_id, state='Queued', mode='VALIDATE_ONLY', live_trip_acceptance=False)


def _sample_model():
    """Two illustrative Klang Valley visits, no native Trip/customer/order/stock reads."""
    date = dt.datetime.now(model.MYT).date()
    clock = lambda hour: dt.datetime.combine(date, dt.time(hour), model.MYT).isoformat()
    return dict(vehicle_label='V0001', preserve_order=False, capacity_grams=100000,
        start_time=clock(8), end_time=clock(18), start_location=dict(latitude=3.004, longitude=101.394),
        end_location=dict(latitude=3.004, longitude=101.394), shipments=[dict(
            label=f'S{index:04d}', arrival_location=dict(latitude=lat, longitude=lon),
            service_seconds=600, earliest_start=clock(9), latest_start=clock(17), load_grams=4500)
            for index, (lat, lon) in enumerate([(3.073, 101.518), (3.104, 101.645)], 1)])


def _run_check(check_id, requested_by, configuration_fingerprint):
    """Called only by the fixed RQ method. No public synchronous/network bypass."""
    outcome = dict(state='Failed', code='UNEXPECTED', message='Connection check did not complete.',
        checked_on=dt.datetime.now(dt.timezone.utc).isoformat())
    try:
        _admin()  # Frappe restores the enqueuing User; revoked roles stop the worker too.
        _request_id(check_id)
        if frappe.session.user != requested_by:
            return dict(outcome, code='AUTHORITY', message='The requesting administrator changed.')
        from rq import get_current_job
        job = get_current_job()
        if (job is None or job.id != f'{frappe.local.site}::{_job_id(check_id)}'
                or job.kwargs.get('site') != frappe.local.site or job.kwargs.get('method') != METHOD
                or (job.kwargs.get('kwargs') or {}).get('requested_by') != requested_by
                or getattr(getattr(frappe.local, 'job', None), 'method', None) != METHOD):
            return dict(outcome, code='WORKER_REQUIRED', message='This check must run through its queued worker job.')
        configuration = runtime.read_configuration(frappe.conf)
        if configuration['fingerprint'] != configuration_fingerprint:
            raise google.RouteOptimizationError('CONFIGURATION_CHANGED')
        outcome.update(project_id=configuration['project'], service_account=configuration['service_account'],
            worker=socket.gethostname(), queue=job.origin, process_id=os.getpid())
        outcome.update(runtime.validate(configuration, _sample_model()))
        try:
            outcome['worker_google_auth_version'] = version('google-auth')
        except PackageNotFoundError:
            outcome['worker_google_auth_version'] = 'not installed'
        outcome.update(state='Passed', code='OK', message='Queued worker validation passed through the separate IMDSv2 Google runtime.')
    except google.RouteOptimizationError as exc:
        outcome.update(code=exc.code, message=str(exc))
    except frappe.PermissionError:
        outcome.update(code='AUTHORITY', message='The requesting administrator no longer has permission.')
    except Exception:
        # SDK/HTTP errors can contain tokens or signed AWS requests; never retain them in RQ.
        outcome.update(code='UNEXPECTED', message='Connection check failed; review the approved server configuration.')
    return outcome
