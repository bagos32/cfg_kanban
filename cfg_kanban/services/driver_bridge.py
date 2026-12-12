"""Company-scoped Driver Route adapter over the existing native workflows.

The terminal never changes identity. Writes and complex reads execute in a private
worker with current mirror-role denial gates and normal executor ERP permissions.
Only fixed route APIs are accepted; no raw operator token is persisted or queued.
"""
import hmac
import inspect
import json
import secrets
from contextlib import contextmanager

import frappe
from frappe.utils import cint, get_datetime, getdate, now_datetime
from cfg_kanban.services import driver_bridge_policy as policy
from cfg_kanban.services import driver_bridge_permissions as permissions
from cfg_kanban.services import permission_bridge as bridge
from cfg_kanban.services import permission_bridge_model as model

TTL = 300
TERMINAL = {'Completed', 'Denied', 'Failed', 'Needs Reconciliation'}
PRINT_FIELD_MESSAGE = ('Printing is blocked by field-level Read permissions in the mirrored ERP roles. '
    'Ask the office to review the restricted fields and permission levels in this Job diagnostic. '
    'This request did not prepare a new print job.')


class DriverPrintFieldPermissionError(frappe.PermissionError):
    """Fixed public guidance; restricted field definitions remain office-only."""
    def __init__(self, fields):
        super().__init__(PRINT_FIELD_MESSAGE)
        self.restricted_fields = tuple(sorted(set(fields)))


def _diagnostic(error):
    diagnostic = frappe.get_traceback()
    if isinstance(error, DriverPrintFieldPermissionError):
        diagnostic += '\nRestricted field definitions (no values):\n' + '\n'.join(
            f'{doctype}.{fieldname} (permission level {level})'
            for doctype, fieldname, level in error.restricted_fields)
    return diagnostic


def _deny(message):
    frappe.throw(message, frappe.PermissionError)


def terminal_user():
    actor = policy.ACTOR.get()
    return actor['session'].terminal_user if actor else frappe.session.user


def _setup(company):
    name = frappe.db.get_value(bridge.BRIDGE,
        {'company': company, 'enabled': 1, 'allow_driver_routes': 1}, 'name')
    return frappe.get_doc(bridge.BRIDGE, name) if name else None


def _native_read_allowed(trip, session):
    """A real HTTP terminal may use its own native workflow, never the executor.

    This is a routing decision before execution, not recovery from a failed
    mirror operation. Queued jobs, results and paired devices stay mirror-bound.
    Probe native permissions quietly so rejected optional checks do not emit an
    unrelated native permission popup.
    """
    if (policy.ACTOR.get() is not None or getattr(frappe.local, 'request', None) is None
            or frappe.session.user != session.terminal_user):
        return False
    company = frappe.get_doc('Company', trip.company)
    for doctype, doc in ((policy.TRIP, trip), ('Company', company)):
        if not frappe.permissions.has_permission(doctype, 'read', doc=doc,
                user=session.terminal_user, raise_exception=False):
            return False
    return True


def _actor(trip, profile, session, device=False, *, allow_native=False):
    setup = _setup(trip.company)
    if not setup:
        return None
    if (not profile.active or not profile.employee or profile.employee != session.employee
            or session.operator_profile != profile.name or session.development_proxy):
        _deny('Driver bridge operator identity is no longer active')
    expired = not session.expires_on or get_datetime(session.expires_on) <= now_datetime()
    if (not session.active or expired) and not (device and (session.active or session.end_reason == 'Inactive Timeout')):
        _deny('Operator session is not active; scan your operator QR again')
    if not frappe.db.get_value('User', session.terminal_user, 'enabled'):
        _deny('The terminal user is disabled')
    from cfg_kanban.services.operator_auth import terminal_user_allowed
    if not terminal_user_allowed(session.terminal_user):
        _deny('The ERP user no longer has native Kanban terminal access')
    if frappe.db.get_value('Employee', profile.employee, 'status') != 'Active':
        _deny('The driver Employee is inactive')
    from cfg_kanban.services import driver_routes as views
    if not (views.assigned(trip, profile) or views._all(profile)):
        _deny('This Delivery Trip is not assigned to this driver or assistant')
    views._delivery()._require_customer_delivery(profile)
    allowed = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(session.terminal_user).get('Company', []), policy.TRIP)
    if allowed and trip.company not in allowed:
        _deny('This Company is outside the terminal user Company permissions')
    context = dict(company=trip.company, operation=trip.get('operation'), workstation=trip.get('workstation'),
                   responsibility='Customer Delivery')
    rows = profile.get('erp_bridge_roles') or []
    active = {r.erp_role for r in rows if r.erp_role and not frappe.get_doc('Role', r.erp_role).disabled}
    selected = model.selected_roles(rows, context, active, getdate())
    if not selected:
        if allow_native and not device and _native_read_allowed(trip, session):
            return None
        _deny('Assign a current mirrored ERP Role for this Trip Company')
    implicit = set(frappe.get_roles(session.terminal_user)) & {'All', 'Desk User'}
    executor = frappe.get_doc('User', setup.execution_user)
    if (not executor.enabled or executor.user_type != 'System User'
            or executor.name in ('Administrator', 'Guest', session.terminal_user)):
        _deny('The private Driver Route execution user is unavailable')
    actor = dict(trip=trip, profile=profile, session=session, setup=setup,
                 roles=sorted(set(selected) | implicit), context=context, device=device)
    permissions.require(actor, policy.TRIP, 'read', trip, policy.READ_FIELDS[policy.TRIP])
    permissions.require_trip_projection(actor)
    company = frappe.get_doc('Company', trip.company)
    permissions.require(actor, 'Company', 'read', company)
    if not frappe.has_permission('Company', 'read', doc=company, user=executor.name):
        _deny('The private execution user cannot read this Company')
    return actor


def _fingerprint(actor):
    definitions = {}
    for doctype in sorted(policy.READ_TYPES):
        if not frappe.db.exists('DocType', doctype):
            continue
        meta = frappe.get_meta(doctype)
        definitions[doctype] = dict(permissions=[
            {key: row.get(key) for key in ('role', 'permlevel', 'if_owner', *sorted(model.ACTIONS))}
            for row in meta.permissions if row.role in actor['roles']],
            fields=[(field.fieldname, cint(field.get('permlevel'))) for field in meta.fields],
            children={field.fieldname:[(child.fieldname,cint(child.get('permlevel')))
                for child in frappe.get_meta(field.options).fields]
                for field in meta.fields if field.fieldtype=='Table'})
    return model.fingerprint(dict(version=policy.VERSION, company=actor['trip'].company,
        bridge=actor['setup'].name, modified=actor['setup'].modified, executor=actor['setup'].execution_user,
        roles=actor['roles'], permissions=definitions, employee=actor['profile'].employee,
        terminal_user=actor['session'].terminal_user))


def _device(arguments):
    """The existing GPS lease can outlive inactivity, never assignment revocation."""
    trip = frappe.get_doc(policy.TRIP, arguments.get('trip_name'))
    row = frappe.get_doc('CFG Kanban Trip GPS', trip.name)
    from cfg_kanban.services.operator_auth import credential_hash
    if (row.terminal_user != terminal_user() or row.lease_id != arguments.get('lease_id')
            or not hmac.compare_digest(row.publish_token_hash or '', credential_hash(arguments.get('publish_token')))):
        _deny('This GPS source belongs to another device or terminal')
    session = frappe.get_doc('CFG Kanban Operator Session', row.operator_session)
    profile = frappe.get_doc('CFG Kanban Operator Profile', row.operator_profile)
    if profile.employee != row.source_employee or session.employee != row.source_employee:
        _deny('GPS publisher identity changed')
    return trip, profile, session


def _source(method, arguments, token):
    if policy.OPERATIONS[method].startswith('device-'):
        return (*_device(arguments), True)
    from cfg_kanban.services.operator_auth import require_operator
    passive = method in ('cfg_kanban.services.driver_routes.get_driver_trip',
        'cfg_kanban.services.trip_gps.driver_context','cfg_kanban.services.journey_monitoring.journey_context')
    profile, session = require_operator(token, touch_activity=bool(cint(arguments.get('interactive'))) if passive else True)
    name = arguments.get('trip_name')
    if not name and method.startswith('cfg_kanban.api.media.'):
        proof = frappe.get_doc('CFG Kanban Delivery Proof', arguments.get('proof_name'))
        delivery = frappe.get_doc('CFG Kanban Delivery Session', proof.delivery_session)
        plan = frappe.get_doc('CFG Kanban Dispatch Plan', delivery.dispatch_plan) if delivery.dispatch_plan else None
        name = plan.get('office_delivery_trip') if plan else None
        if not name and plan:
            names = frappe.get_all('CFG Kanban Delivery Trip Plan', filters={'dispatch_plan': plan.name}, pluck='parent', limit_page_length=2)
            if len(set(names)) == 1:
                name = names[0]
    if not name and method.startswith('cfg_kanban.api.media.'):
        return None,profile,session,False
    if not name:
        _deny('A saved Delivery Trip is required for the Driver Route bridge')
    return frappe.get_doc(policy.TRIP, name), profile, session, False


def _intent_permission(actor, doctype, action, doc=None, fields=()):
    permissions.require(actor, doctype, action, doc, fields)
    # State-only native operations use db_set rather than Document.save. Check
    # their declared intent here as well as native Insert/Save/Submit boundaries.
    if not frappe.has_permission(doctype, action, doc=doc, user=actor['setup'].execution_user):
        _deny('The private execution user cannot '+action+' on '+doctype)


def _requirements(actor, method, arguments):
    kind = policy.OPERATIONS[method]
    if kind not in ('read', 'device-read'):
        _intent_permission(actor, policy.TRIP, 'write', actor['trip'])
    if kind == 'action':
        from cfg_kanban.services.driver_route_actions import ACTIONS, _request
        action = arguments.get('action')
        if action not in ACTIONS or action not in policy.INTENT_RIGHTS:
            _deny('This driver action is not registered for bridge execution')
        _request(actor['trip'].name, action, arguments.get('stop_key'), arguments.get('dispatch_plan'),
                 arguments.get('payload'), arguments.get('expected_revision'), arguments.get('scope_hash'), arguments.get('delivery_session'))
        if action == 'Add Assistant' and actor['trip'].driver != actor['profile'].employee:
            _deny('Only the Assigned Driver can add assistants')
        if action == 'Add Assistant':
            value = frappe.parse_json(arguments.get('payload')) if isinstance(arguments.get('payload'), str) else arguments.get('payload') or {}
            actor['assistant_candidate'] = value.get('employee')
        for doctype, right in policy.INTENT_RIGHTS[action]:
            _intent_permission(actor, doctype, right)
        if action in ('Prepare Mobile Print',):
            value = frappe.parse_json(arguments.get('payload')) if isinstance(arguments.get('payload'), str) else arguments.get('payload') or {}
            doctype = value.get('doctype')
            if doctype not in policy.READ_TYPES:
                _deny('This document cannot be printed through Driver Route')
            _intent_permission(actor, doctype, 'print')
    if kind.startswith('device-'):
        _intent_permission(actor, 'CFG Kanban Trip GPS', 'read' if kind == 'device-read' else 'write')
    if '.media.' in method:
        _intent_permission(actor, 'CFG Kanban Delivery Proof', 'read' if kind == 'read' else 'write')
        media_right='create' if method.endswith('.create_delivery_proof_upload_url') else 'write' if method.endswith(('.confirm_delivery_proof_upload','.archive_delivery_proof_media')) else 'read'
        _intent_permission(actor, 'CFG Kanban Media', media_right)
    if method.endswith('.scan_loose_tag'):
        _intent_permission(actor, 'CFG Kanban Loose Tag', 'write')
    if method.endswith('.record_stop_time'):
        _intent_permission(actor, 'CFG Kanban Journey Stop', 'write')
    if method.endswith('.request_eta'):
        _intent_permission(actor, 'CFG Kanban Journey ETA', 'create')
        _intent_permission(actor, 'CFG Kanban Journey ETA', 'write')


def _envelope(job):
    return dict(_cfg_driver_bridge=True, job_name=job.name, state=job.state, message=job.message)


def _cache_key(name):
    return 'cfg:driver-bridge:'+name


def dispatch(method, arguments=None, operator_session_token=None, request_token=None):
    if method not in policy.OPERATIONS:
        _deny('This API is not part of the Driver Route bridge')
    args = frappe.parse_json(arguments) if isinstance(arguments, str) else arguments or {}
    if not isinstance(args, dict) or len(frappe.as_json(args)) > 250000:
        _deny('Driver request is invalid or too large')
    # The API signature is the field allowlist. No arbitrary method or ERP fields.
    resolved = frappe.get_attr(method)
    function = getattr(resolved, '__cfg_driver_native__', resolved)
    allowed = inspect.signature(function).parameters
    if set(args) - set(allowed):
        _deny('Unexpected Driver Route API arguments')
    if not frappe.get_all(bridge.BRIDGE,filters={'enabled':1,'allow_driver_routes':1},pluck='name',limit_page_length=1):
        return function(**args)
    if operator_session_token and args.get('operator_session_token') and operator_session_token != args['operator_session_token']:
        _deny('Driver request operator identities differ')
    token = operator_session_token or args.get('operator_session_token')
    trip, profile, session, device = _source(method, args, token)
    actor = _actor(trip, profile, session, device, allow_native=True) if trip else None
    if actor is None:
        # Every source/action check now runs under the actual ERP login. Never
        # retry a failed private action through this path or combine role sets.
        if trip and policy.OPERATIONS[method] not in ('read', 'device-read'):
            frappe.db.sql('SELECT name FROM `tabCFG Kanban Delivery Trip` WHERE name=%s FOR UPDATE', (trip.name,))
            pending = frappe.db.get_value(policy.JOB, {'delivery_trip': trip.name,
                'state': ['in', ['Queued', 'Running', 'Needs Reconciliation']]}, 'name')
            if pending:
                _deny('Resolve the unfinished Driver bridge job ' + pending + ' before using a native Driver action')
        native_args = dict(args)
        if token and 'operator_session_token' in allowed:
            native_args['operator_session_token'] = token
        return function(**native_args)
    _requirements(actor, method, args)
    if not request_token or not 12 <= len(str(request_token)) <= 200:
        _deny('A stable Driver Route bridge request identity is required')
    clean = {key: value for key, value in args.items() if key != 'operator_session_token'}
    digest = model.fingerprint(dict(operation=method, arguments=clean))
    key = model.fingerprint(dict(version=policy.VERSION, trip=trip.name, employee=profile.employee,
                                 terminal_user=session.terminal_user, operation=method, request=request_token))
    if policy.OPERATIONS[method] in ('read', 'device-read', 'device-write'):
        return _enqueue_read(actor, method, clean, digest)
    # Serialize prepare/retry with normal Driver actions. Never return a previous
    # receipt before rechecking today's Company and assignment.
    frappe.db.sql('SELECT name FROM `tabCFG Kanban Delivery Trip` WHERE name=%s FOR UPDATE', (trip.name,))
    trip.reload()
    actor = _actor(trip, profile, session, device)
    existing = frappe.db.get_value(policy.JOB, {'request_key': key}, 'name')
    if existing:
        job = frappe.get_doc(policy.JOB, existing)
        if job.request_hash != digest:
            _deny('This request identity belongs to different Driver details')
        return _envelope(job)
    if method.endswith('.perform_driver_action'):
        pending=frappe.db.get_value(policy.JOB, {'delivery_trip':trip.name,'operation':method,
            'state':['in',['Queued','Running','Needs Reconciliation']]}, 'name')
        if pending:
            _deny('Resolve the unfinished Driver bridge action '+pending+' by Retry or Reconcile before another action')
    from frappe.utils.password import encrypt
    job = frappe.get_doc(dict(doctype=policy.JOB, state='Queued', delivery_trip=trip.name, company=trip.company,
        operation=method, intent=args.get('action'), event_hash=model.fingerprint(args.get('event_token')) if args.get('event_token') else None, operator_profile=profile.name, employee=profile.employee,
        operator_session=session.name, terminal_user=session.terminal_user, execution_user=actor['setup'].execution_user,
        bridge=actor['setup'].name, request_key=key, request_hash=digest, authorization_hash=_fingerprint(actor),
        browser_session_hash=model.fingerprint(getattr(frappe.session,'sid',None)),
        encrypted_request=encrypt(frappe.as_json(clean)), role_snapshot=frappe.as_json(actor['roles']),
        requested_on=now_datetime(), message='Queued for authorised Driver Route execution'))
    job.flags.cfg_driver_bridge_job = True
    job.insert(ignore_permissions=True)
    frappe.enqueue('cfg_kanban.services.driver_bridge.execute_job', queue='short', enqueue_after_commit=True,
                   job_name='cfg-driver-bridge-'+job.name, bridge_job=job.name)
    return _envelope(job)


def _recheck(job, device=False):
    trip = frappe.get_doc(policy.TRIP, job.delivery_trip)
    profile = frappe.get_doc('CFG Kanban Operator Profile', job.operator_profile)
    session = frappe.get_doc('CFG Kanban Operator Session', job.operator_session)
    if profile.employee != job.employee or session.terminal_user != job.terminal_user:
        _deny('The original Driver identity changed')
    actor = _actor(trip, profile, session, device)
    if not actor or actor['setup'].name != job.bridge or actor['setup'].execution_user != job.execution_user:
        _deny('The Driver Route bridge configuration changed')
    if _fingerprint(actor) != job.authorization_hash:
        _deny('Mirrored Driver permissions changed; refresh the route')
    actor['browser_session_hash']=job.get('browser_session_hash')
    actor['authorization_hash']=job.authorization_hash
    return actor


def worker_operator(token, action=None, execution=None, operation=None, workstation=None, **kwargs):
    actor = policy.ACTOR.get()
    if not actor:
        return None
    if (getattr(frappe.local, 'request', None) is not None
            or frappe.session.user != actor['setup'].execution_user or token != actor['token'] or execution):
        _deny('Invalid private Driver Route operator context')
    session = frappe.get_doc('CFG Kanban Operator Session', actor['session'].name)
    profile = frappe.get_doc('CFG Kanban Operator Profile', actor['profile'].name)
    fresh = _actor(frappe.get_doc(policy.TRIP, actor['trip'].name), profile, session, actor['device'])
    if (not fresh or fresh['session'].terminal_user != actor['session'].terminal_user
            or fresh['roles'] != actor['roles'] or fresh['setup'].modified != actor['setup'].modified):
        _deny('Driver bridge operator authority changed')
    from cfg_kanban.services.operator_auth import ACTION_FLAGS
    if action and not cint(profile.get(ACTION_FLAGS.get(action) or '')):
        _deny('Operator is not authorised for this Driver action')
    for values, key, value in ((profile.allowed_operations, 'operation', operation), (profile.allowed_workstations, 'workstation', workstation)):
        scope = {row.get(key) for row in values if row.get(key)}
        if scope and value and value not in scope:
            _deny('Driver action is outside the operator scope')
    return profile, session


@contextmanager
def _private(actor):
    if getattr(frappe.local, 'request', None) is not None:
        _deny('Driver execution is available only in a private worker')
    original = frappe.session.user
    actor['token'] = 'cfg-driver-worker-'+secrets.token_urlsafe(24)
    frappe.set_user(actor['setup'].execution_user)
    marker = policy.ACTOR.set(actor)
    try:
        yield actor
    finally:
        policy.ACTOR.reset(marker)
        frappe.set_user(original)


def execute_job(bridge_job):
    if getattr(frappe.local, 'request', None) is not None:
        _deny('Driver bridge jobs cannot run inside an HTTP request')
    if str(bridge_job).startswith('DRB-'):
        return _execute_read(bridge_job)
    initial = frappe.get_doc(policy.JOB, bridge_job)
    frappe.db.sql('SELECT name FROM `tabCFG Kanban Delivery Trip` WHERE name=%s FOR UPDATE', (initial.delivery_trip,))
    job = frappe.get_doc(policy.JOB, bridge_job, for_update=True)
    if job.state in TERMINAL:
        return _envelope(job)
    if job.state == 'Running':
        job.db_set(dict(state='Needs Reconciliation', message='Interrupted Driver execution: reconcile the original request', finished_on=now_datetime()))
        frappe.db.commit()
        return _envelope(job)
    try:
        from frappe.utils.password import decrypt
        args = frappe.parse_json(decrypt(job.encrypted_request))
        if model.fingerprint(dict(operation=job.operation, arguments=args)) != job.request_hash:
            _deny('Driver request integrity check failed')
        device = policy.OPERATIONS[job.operation].startswith('device-')
        actor = _recheck(job, device)
        _requirements(actor, job.operation, args)
        job.db_set(dict(state='Running', started_on=now_datetime(), message='Driver Route execution in progress'))
        frappe.db.commit()  # Durable uncertainty fence before any ERP/controller side effect.
        frappe.db.sql('SELECT name FROM `tabCFG Kanban Delivery Trip` WHERE name=%s FOR UPDATE', (job.delivery_trip,))
        job = frappe.get_doc(policy.JOB, job.name, for_update=True)
        if job.state != 'Running':
            return _envelope(job)
        actor = _recheck(job, device)
        actor['job_name'] = job.name
        _requirements(actor, job.operation, args)
        frappe.db.savepoint('cfg_driver_bridge')
        function = frappe.get_attr(job.operation)
        with _private(actor):
            if 'operator_session_token' in inspect.signature(function).parameters:
                args['operator_session_token'] = actor['token']
            value = function(**args)
            value = _safe_result(actor, value)
            _resolve_original_action(job, args, value, actor)
        # Results (including presigned URLs) are temporary, not audit payloads.
        # Store before commit; only a Completed Job releases this cache entry.
        frappe.cache.set_value(_cache_key(job.name), value, expires_in_sec=TTL)
        job.db_set(dict(state='Completed', finished_on=now_datetime(), message='Driver Route result recorded'))
        frappe.db.commit()
    except Exception as error:
        diagnostic = _diagnostic(error)
        frappe.db.rollback()
        frappe.db.sql('SELECT name FROM `tabCFG Kanban Delivery Trip` WHERE name=%s FOR UPDATE', (initial.delivery_trip,))
        job = frappe.get_doc(policy.JOB, bridge_job, for_update=True)
        if job.state not in TERMINAL:
            from cfg_kanban.services.driver_route_actions import DriverActionConflict
            state = ('Denied' if isinstance(error, frappe.PermissionError) else 'Needs Reconciliation'
                if isinstance(error, DriverActionConflict) or (job.operation.endswith('.perform_driver_action')
                    and not isinstance(error, frappe.ValidationError)) else 'Failed')
            message = 'Driver operation was not completed. Review Company, assignment, mirrored permissions and this Job.'
            if isinstance(error, DriverPrintFieldPermissionError):
                message = PRINT_FIELD_MESSAGE
            elif isinstance(error, frappe.ValidationError) and not isinstance(error, frappe.PermissionError):
                message = str(error)[:1000] or message
            job.db_set(dict(state=state,
                message=message,
                private_error=diagnostic, finished_on=now_datetime()))
            frappe.db.commit()
    return _envelope(job)


def _safe_result(actor, value):
    if isinstance(value, dict):
        value = _view_capabilities(actor, value)
        if isinstance(value.get('documents'),list):
            for entry in value['documents']:
                entry['driver_print_ticket']=_print_ticket(actor,entry.get('doctype'),entry.get('name'))
        if value.get('document_type') and value.get('document_name') and value.get('html'):
            value['driver_print_ticket']=_print_ticket(actor,value['document_type'],value['document_name'])
        output = {}
        doctype = value.get('doctype')
        meta = frappe.get_meta(doctype) if doctype and (doctype in policy.READ_TYPES or value.get('parenttype') in policy.READ_TYPES) else None
        if meta:
            permissions.require(actor, doctype, 'read', frappe._dict(value))
        permission_meta = frappe.get_meta(value['parenttype']) if meta and value.get('parenttype') else meta
        for key, item in value.items():
            field = meta.get_field(key) if meta else None
            if field and not model.field_allowed(permission_meta.permissions, actor['roles'], field, 'read',
                                               is_owner=value.get('owner') == actor['session'].terminal_user):
                continue
            output[key] = _safe_result(actor, item)
        return output
    if isinstance(value, (tuple, list)):
        return [_safe_result(actor, item) for item in value]
    return value


def result(job_name, operator_session_token=None, lease_id=None, publish_token=None):
    from cfg_kanban.services.operator_auth import require_operator
    job = _read_meta(job_name) if str(job_name).startswith('DRB-') else frappe.get_doc(policy.JOB, job_name)
    device = policy.OPERATIONS[job.operation].startswith('device-')
    if device:
        trip, profile, session = _device(dict(trip_name=job.delivery_trip, lease_id=lease_id, publish_token=publish_token))
    else:
        profile, session = require_operator(operator_session_token, touch_activity=False)
    if (job.terminal_user != frappe.session.user or job.employee != profile.employee
            or job.operator_profile != profile.name):
        _deny('This Driver bridge result belongs to another operator')
    trip = frappe.get_doc(policy.TRIP, job.delivery_trip)
    actor = _actor(trip, profile, session, device)
    if (not actor or actor['setup'].name != job.bridge
            or actor['setup'].execution_user != job.execution_user):
        _deny('The Driver bridge result permissions changed; refresh the route')
    # Waiting status contains no result data. _actor still rechecks current
    # identity, assignment, Company and Trip Read on every poll; the worker also
    # checks the full fingerprint before execution. Hash all document metadata
    # again only for terminal states, before releasing any value/error message.
    if job.state not in ('Queued', 'Running') and _fingerprint(actor) != job.authorization_hash:
        _deny('The Driver bridge result permissions changed; refresh the route')
    if job.state == 'Completed':
        value = frappe.cache.get_value(_cache_key(job.name))
        if value is None:
            return dict(_envelope(job), expired=True,
                message='Result expired. Resume the same recorded action or explicitly refresh this read.')
        return dict(_envelope(job), value=value)
    return _envelope(job)


def list_trips(operator, session, include_closed=0, start=0, page_length=30):
    """Minimal synchronous listing, under explicit native delegated Read rights.

    Company/assignment filters precede pagination. No HTTP identity switch or
    manager role is added to the terminal; child audit Employees are not ACLs.
    """
    setups = frappe.get_all(bridge.BRIDGE, filters={'enabled': 1, 'allow_driver_routes': 1}, fields=['name','company'])
    if not setups:
        return None
    from cfg_kanban.services import driver_routes as views
    from cfg_kanban.services.operator_auth import public_operator
    filters = {}
    choices = {}
    if not views._all(operator):
        assistants = frappe.get_all('CFG Kanban Trip Assistant', filters={'employee': operator.employee,
            'parenttype': policy.TRIP, 'parentfield': 'assistant_drivers'}, pluck='parent', limit_page_length=0)
        if assistants:
            choices['or_filters'] = {'driver': operator.employee, 'name': ['in', assistants]}
        else:
            filters['driver'] = operator.employee
    if not cint(include_closed):
        filters['state'] = ['in', ['Draft', 'Planned']]
    company_names = {r.company for r in setups}
    native = []
    if frappe.has_permission(policy.TRIP, 'read', user=session.terminal_user):
        native = frappe.get_list(policy.TRIP, filters=filters, fields=['name','company'],
            order_by='trip_date asc,name asc', limit_page_length=1000, **choices)
        native = [r.name for r in native if r.company not in company_names]
    bridge_filters = dict(filters, company=['in', sorted(company_names)])
    names = frappe.get_all(policy.TRIP, filters=bridge_filters, pluck='name',
        order_by='trip_date asc,name asc', limit_page_length=1000, **choices)
    if len(names) >= 1000 or len(native) >= 1000:
        frappe.throw('Driver listing scope is too large; close historical Trips or narrow Company assignments')
    rows = []
    for name in names:
        trip = frappe.get_doc(policy.TRIP, name)
        try:
            actor = _actor(trip, operator, session, allow_native=True)
            if actor is None:
                rows.append(views._header(views._trip(name, operator)))
                continue
            if not frappe.has_permission(policy.TRIP, 'read', doc=trip, user=actor['setup'].execution_user):
                continue
            rows.append(views._header(trip))
        except frappe.PermissionError:
            # An invisible Company/source is omitted, never returned as a partial record.
            continue
    for name in native:
        rows.append(views._header(views._trip(name, operator)))
    rows.sort(key=lambda row: (str(row.get('trip_date') or ''), row['name']))
    offset=max(0,cint(start));size=max(1,min(cint(page_length) or 30,100))
    identity=public_operator(operator,session)
    return dict(trips=rows[offset:offset+size], start=offset, page_length=size, has_more=len(rows)>offset+size,
        operator=dict({k:identity.get(k) for k in ('employee','employee_name','kanban_role','permission_bridge')},
                      can_override=bool(cint(operator.get('can_override')))),
        can_view_all=views._all(operator), refreshed_on=now_datetime(), permission_mode='Mirrored ERP Roles')


def recheck_eta(row):
    """Recheck current delegation before and after provider I/O."""
    if not row.get('driver_bridge_job'):
        _deny('An originating Driver bridge request is required')
    if getattr(frappe.local, 'request', None) is not None:
        _deny('ETA delegation is private worker only')
    job=frappe.get_doc(policy.JOB,row.driver_bridge_job)
    if (job.operation!='cfg_kanban.services.journey_monitoring.request_eta' or job.state!='Completed'
            or row.delivery_trip!=job.delivery_trip or row.operator_session!=job.operator_session
            or row.employee!=job.employee or row.requested_by!=job.terminal_user
            or frappe.session.user!=job.execution_user):
        _deny('ETA does not match its original Driver bridge request')
    from frappe.utils.password import decrypt
    args=frappe.parse_json(decrypt(job.encrypted_request))
    expected=model.fingerprint(dict(site=frappe.local.site,trip=job.delivery_trip,user=job.terminal_user,token=args.get('request_token')))
    if row.request_key!=expected:
        _deny('ETA request identity changed')
    actor=_recheck(job)
    _requirements(actor,job.operation,args)
    return actor


@contextmanager
def child_eta_context(row):
    """Keep a queued ETA worker bound to its originating authorised Driver Job."""
    if not row.get('driver_bridge_job'):
        yield
        return
    with _private(recheck_eta(row)):
        yield


def _view_capabilities(actor, value):
    result=dict(value)
    def allowed(doctype,action):
        return model.allowed(frappe.get_meta(doctype).permissions,actor['roles'],action,
            is_owner=actor['trip'].get('owner')==actor['session'].terminal_user)
    if 'next_step' in result and result.get('next_step') in policy.INTENT_RIGHTS:
        action=result['next_step']
        if not allowed(policy.TRIP,'write') or any(not allowed(d,right) for d,right in policy.INTENT_RIGHTS[action]):
            result.update(next_step='Blocked',message='Mirrored ERP Roles do not permit this next Driver action',can_start=False,can_complete=False)
    if 'invoice_sources' in result and not allowed('Sales Invoice','create'):
        result['invoice_sources']=[]
    if 'can_share' in result and not allowed('CFG Kanban Trip GPS','write'):
        result['can_share']=False
    if not allowed(policy.TRIP,'write'):
        for key in ('can_add_assistant','can_request_stop_cancellation','can_cancel_stop','can_start','can_complete'):
            if key in result:result[key]=False
    return result


def _meta_key(name):
    return 'cfg:driver-bridge-read:'+name


def _read_meta(name):
    value=frappe.cache.get_value(_meta_key(name))
    if not value:
        _deny('Driver read expired; refresh the route. Your operator login is retained.')
    return frappe._dict(value)


def _enqueue_read(actor, method, arguments, digest):
    from frappe.utils.password import encrypt
    from uuid import uuid4
    name='DRB-'+uuid4().hex
    row=frappe._dict(name=name,state='Queued',operation=method,delivery_trip=actor['trip'].name,
        company=actor['trip'].company,operator_profile=actor['profile'].name,employee=actor['profile'].employee,
        operator_session=actor['session'].name,terminal_user=actor['session'].terminal_user,
        execution_user=actor['setup'].execution_user,bridge=actor['setup'].name,
        browser_session_hash=model.fingerprint(getattr(frappe.session,'sid',None)),
        request_hash=digest,authorization_hash=_fingerprint(actor),encrypted_request=encrypt(frappe.as_json(arguments)),
        message='Queued for scoped Driver Route processing')
    frappe.cache.set_value(_meta_key(name),dict(row),expires_in_sec=TTL)
    frappe.enqueue('cfg_kanban.services.driver_bridge.execute_job',queue='short',enqueue_after_commit=True,
        job_name='cfg-driver-bridge-'+name,bridge_job=name)
    return _envelope(row)


def _execute_read(name):
    row=_read_meta(name)
    if row.state in TERMINAL or row.state=='Running':
        return _envelope(row)
    try:
        if policy.OPERATIONS.get(row.operation) not in ('read','device-read','device-write'):
            _deny('A read receipt cannot execute a mutating operation')
        from frappe.utils.password import decrypt
        args=frappe.parse_json(decrypt(row.encrypted_request))
        if model.fingerprint(dict(operation=row.operation,arguments=args))!=row.request_hash:
            _deny('Driver read integrity check failed')
        actor=_recheck(row,policy.OPERATIONS[row.operation].startswith('device-'))
        _requirements(actor,row.operation,args)
        actor['read_only']=policy.OPERATIONS[row.operation]!='device-write'
        row.state='Running'
        frappe.cache.set_value(_meta_key(name),dict(row),expires_in_sec=TTL)
        with _private(actor):
            function=frappe.get_attr(row.operation)
            if 'operator_session_token' in inspect.signature(function).parameters:
                args['operator_session_token']=actor['token']
            result=_safe_result(actor,function(**args))
        frappe.db.commit()  # Existing read audit / metadata repair, or idempotent GPS telemetry only.
        frappe.cache.set_value(_cache_key(name),result,expires_in_sec=TTL)
        row.update(state='Completed',message='Authorised Driver Route request completed')
    except Exception as error:
        frappe.db.rollback()
        row.update(state='Denied' if isinstance(error,frappe.PermissionError) else 'Failed',
            message=PRINT_FIELD_MESSAGE if isinstance(error,DriverPrintFieldPermissionError) else
                'Could not read this Driver Route. Check assignment, Company and mirrored Read permissions.',
            private_error=_diagnostic(error))
    frappe.cache.set_value(_meta_key(name),dict(row),expires_in_sec=TTL)
    return _envelope(row)


def _resolve_original_action(job, args, value, actor):
    if not job.operation.endswith('.reconcile_driver_action') or not isinstance(value,dict) or value.get('status') not in ('Recorded','Voided'):
        return
    original_actor=args.get('request_actor') or actor['profile'].employee
    names=frappe.get_all(policy.JOB,filters={'delivery_trip':job.delivery_trip,
        'operation':'cfg_kanban.services.driver_route_actions.perform_driver_action',
        'employee':original_actor,'event_hash':model.fingerprint(args.get('event_token')),
        'state':['in',['Queued','Running','Needs Reconciliation']]},pluck='name',limit_page_length=0)
    for name in names:
        original=frappe.get_doc(policy.JOB,name,for_update=True)
        # Native reconciliation proved/voided this exact immutable event token.
        # It creates no target or movement and never guesses the ERP outcome.
        original.db_set(dict(state='Completed',finished_on=now_datetime(),
            message='Original Driver request reconciled as '+value['status'],
            reconciled_by=actor['profile'].employee,reconciled_user=actor['session'].terminal_user,
            reconciled_on=now_datetime(),reconciliation_reason=args.get('void_reason') or 'Existing native receipt read back'))
        frappe.cache.set_value(_cache_key(name),value,expires_in_sec=TTL)


def _ticket_key(ticket):
    return 'cfg:driver-print-scope:'+model.fingerprint(ticket)


def _print_ticket(actor, doctype, name):
    if doctype not in policy.READ_TYPES or not name or not actor.get('browser_session_hash'):
        return None
    doc=frappe.get_doc(doctype,name)
    for right in ('read','print'):
        permissions.require(actor,doctype,right,doc)
        if not frappe.has_permission(doctype,right,doc=doc,user=actor['setup'].execution_user):
            return None
    ticket=secrets.token_urlsafe(32)
    value=dict(trip=actor['trip'].name,operator_profile=actor['profile'].name,operator_session=actor['session'].name,
        employee=actor['profile'].employee,user=actor['session'].terminal_user,
        browser_session_hash=actor['browser_session_hash'],authorization_hash=actor.get('authorization_hash') or _fingerprint(actor),
        doctype=doctype,name=name,modified=str(doc.get('modified') or ''))
    frappe.cache.set_value(_ticket_key(ticket),value,expires_in_sec=TTL)
    return ticket


def authorize_print_ticket(ticket, doctype, name):
    if not isinstance(ticket,str) or not 32<=len(ticket)<=128:
        _deny('Refresh Driver Documents before pairing this print browser')
    value=frappe.cache.get_value(_ticket_key(ticket))
    if (not value or value['user']!=frappe.session.user or value['doctype']!=doctype or value['name']!=name
            or value['browser_session_hash']!=model.fingerprint(getattr(frappe.session,'sid',None))):
        _deny('Driver print approval scope expired or belongs to another browser')
    profile=frappe.get_doc('CFG Kanban Operator Profile',value['operator_profile'])
    session=frappe.get_doc('CFG Kanban Operator Session',value['operator_session'])
    actor=_actor(frappe.get_doc(policy.TRIP,value['trip']),profile,session)
    if not actor or _fingerprint(actor)!=value['authorization_hash']:
        _deny('Driver print approval permissions changed')
    doc=frappe.get_doc(doctype,name)
    if str(doc.get('modified') or '')!=value['modified']:
        _deny('Print source changed; refresh Driver Documents')
    for right in ('read','print'):
        permissions.require(actor,doctype,right,doc)
        if not frappe.has_permission(doctype,right,doc=doc,user=actor['setup'].execution_user):
            _deny('The private execution user cannot authorise this print source')
    return doc


def assert_print_fields(doc):
    actor=policy.ACTOR.get()
    if not actor:
        return
    restricted = set()
    def check_fields(row,permission_meta):
        for field in frappe.get_meta(row.doctype).fields:
            if cint(field.get('permlevel')) and row.get(field.fieldname) not in (None,''):
                if not model.field_allowed(permission_meta.permissions,actor['roles'],field,'read',
                        is_owner=doc.get('owner')==actor['session'].terminal_user):
                    restricted.add((row.doctype, field.fieldname, cint(field.get('permlevel'))))
    meta=frappe.get_meta(doc.doctype)
    permissions.require(actor,doc.doctype,'print',doc)
    check_fields(doc,meta)
    for row in doc.get_all_children():
        check_fields(row,meta)
    if restricted:
        raise DriverPrintFieldPermissionError(restricted)
