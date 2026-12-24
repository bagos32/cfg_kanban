"""Fixed Supervisor Centre adapter; no native terminal roles are granted.

Queue reads project approved fields after scoped mirror AND executor checks.
Signal writes use a private worker and the existing approval/cancellation APIs.
Setup/admin endpoints and generic ERP forms never consume this authority.
"""
import json
import secrets
from contextlib import contextmanager

import frappe
from frappe.utils import cint, get_datetime, getdate, now_datetime
from cfg_kanban.services import permission_bridge_model as model

ACTOR = model.SUPERVISOR_ACTOR
BRIDGE = 'CFG Kanban Permission Bridge'
JOB = 'CFG Kanban Supervisor Bridge Job'
SIGNAL = 'CFG Kanban Signal'
MASTER = 'CFG Kanban Master'
CYCLE = 'CFG Kanban Cycle'
NATIVE_ROLES = frozenset(('Manufacturing Manager', 'Purchase Manager', 'Stock Manager', 'System Manager'))
ACTIONS = frozenset(('Approve Signal', 'Cancel Signal'))
TERMINAL = frozenset(('Completed', 'Denied', 'Failed'))
QUEUES = ('signals', 'service_verifications', 'process_verifications', 'action_recoveries',
          'production_cancellations', 'exceptions', 'route_changes')


def _deny(message):
    raise frappe.PermissionError(message)


def native_manager():
    return bool(set(frappe.get_roles()) & NATIVE_ROLES)


def _operator(token, interactive=False):
    if getattr(frappe.local, 'request', None) is None:
        _deny('Open the Supervisor Panel in an authenticated Kanban terminal browser')
    from cfg_kanban.services.operator_auth import require_operator
    profile, session = require_operator(token, action='override' if interactive else None, touch_activity=interactive)
    _identity(profile, session)
    return profile, session


def _identity(profile, session):
    if (getattr(frappe.local, 'cfg_mobile_actor', None) is not None
            or session.development_proxy or profile.kanban_role != 'Supervisor'
            or not profile.active or not session.active or not session.expires_on
            or get_datetime(session.expires_on) <= now_datetime()
            or profile.name != session.operator_profile or profile.employee != session.employee
            or not profile.employee or frappe.db.get_value('Employee', profile.employee, 'status') != 'Active'):
        _deny('Scan an active Supervisor operator credential for the Supervisor Panel')
    if not (cint(profile.can_override) or cint(profile.can_verify_tasks)):
        _deny('The Supervisor profile needs Override or Verify Tasks permission')
    from cfg_kanban.services.operator_auth import terminal_user_allowed
    if (not terminal_user_allowed(session.terminal_user)
            or not frappe.db.get_value('User', session.terminal_user, 'enabled')):
        _deny('The original ERP login no longer has Kanban terminal access')


def _company_allowed(company, user, doctype):
    allowed = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(user).get('Company', []), doctype)
    return not allowed or company in allowed


def _source(doc):
    """Resolve authoritative Company and scope, never request-supplied ACLs."""
    if doc.doctype == 'CFG Kanban DocType Action Run':
        if doc.source_doctype != 'CFG Kanban Task':
            _deny('This Action Run is outside the Service Task supervisor queue')
        return _source(frappe.get_doc(doc.source_doctype, doc.source_name))
    if doc.doctype == 'CFG Kanban Exception':
        for field, doctype in (('standalone_task', 'CFG Kanban Task'), ('process_task', 'CFG Kanban Process Task'),
                ('kanban_cycle', CYCLE), ('movement_manifest', 'CFG Kanban Movement Manifest'),
                ('delivery_session', 'CFG Kanban Delivery Session')):
            if doc.get(field):
                return _source(frappe.get_doc(doctype, doc.get(field)))
        _deny('This exception has no resolvable Company-scoped Kanban source')
    master = None
    if doc.doctype == MASTER:
        master = doc
    elif doc.get('kanban_master'):
        master = frappe.get_cached_doc(MASTER, doc.kanban_master)
    elif doc.get('kanban_cycle'):
        cycle = frappe.get_doc(CYCLE, doc.kanban_cycle)
        master = frappe.get_cached_doc(MASTER, cycle.kanban_master)
    company = master.company if master else doc.get('company') or doc.get('selling_company')
    if not company:
        _deny('This supervisor source has no authoritative Company')
    if doc.get('company') and doc.company != company:
        _deny('Supervisor source and Master Companies do not match')
    return dict(company=company, operation=doc.get('linked_operation') or doc.get('operation'),
        workstation=doc.get('workstation'), responsibility=doc.get('responsible_role')), master


def _scope(profile, context, strict=False):
    for table, field in (('allowed_operations', 'operation'), ('allowed_workstations', 'workstation')):
        allowed = {r.get(field) for r in profile.get(table) or [] if r.get(field)}
        if allowed and (context.get(field) or strict) and context.get(field) not in allowed:
            _deny('This supervisor action is outside the operator Operation or Workstation scope')
    responsibility = context.get('responsibility')
    assigned = {r.get('responsibility') for r in profile.get('responsibilities') or []}
    if responsibility and not profile.view_all_responsibilities and responsibility not in assigned:
        _deny('This supervisor source is outside the operator responsibility')


def _actor(profile, session, doc, validated_identity=False, setup_cache=None):
    if not validated_identity:
        _identity(profile, session)
    context, master = _source(doc)
    _scope(profile, context, strict=doc.doctype in (SIGNAL, MASTER, CYCLE))
    company = context['company']
    if setup_cache is not None and company in setup_cache:
        setup = setup_cache[company]
    else:
        name = frappe.db.get_value(BRIDGE,
            {'company': company, 'enabled': 1, 'allow_supervisor_panel': 1}, 'name')
        setup = frappe.get_doc(BRIDGE, name) if name else None
        if setup_cache is not None:
            setup_cache[company] = setup
    if not setup:
        _deny('Enable the Supervisor Panel Bridge for this Company')
    assignments = profile.get('erp_bridge_roles') or []
    active = {r.get('erp_role') for r in assignments if r.get('erp_role')
        and not frappe.get_cached_doc('Role', r.get('erp_role')).disabled}
    selected = model.selected_roles(assignments, context, active, getdate())
    if not selected:
        _deny('No current mirrored ERP Role covers this Company and supervisor scope')
    executor = frappe.get_cached_doc('User', setup.execution_user)
    if (not executor.enabled or executor.user_type != 'System User'
            or executor.name in ('Administrator', 'Guest', session.terminal_user)):
        _deny('The private Supervisor bridge execution user is unavailable')
    actor = dict(profile=profile, session=session, setup=setup, source=doc, master=master,
        context=context, roles=sorted(set(selected) | (set(frappe.get_roles(session.terminal_user)) & {'All', 'Desk User'})))
    require(actor, 'Company', 'read', frappe.get_cached_doc('Company', context['company']))
    if master:
        require(actor, MASTER, 'read', master)
    return actor


def require(actor, doctype, action, doc=None, fields=(), permission_meta=None, check_executor=True):
    """Both the mirror matrix and executor native rights are upper bounds."""
    meta = permission_meta or frappe.get_meta(doctype)
    company = actor['context']['company']
    if not _company_allowed(company, actor['session'].terminal_user, meta.name):
        _deny('Company is outside the terminal permissions for ' + meta.name)
    owner = bool(doc and doc.get('owner') == actor['session'].terminal_user)
    if not model.allowed(meta.permissions, actor['roles'], action, is_owner=owner):
        _deny('Mirrored ERP roles do not permit ' + action.title() + ' on ' + meta.name)
    if doc:
        for field in ('company', 'selling_company'):
            if doc.get(field) and doc.get(field) != company:
                _deny('Supervisor source belongs to another Company')
        if doc.doctype == 'Company' and doc.name != company:
            _deny('Supervisor bridge cannot use another Company')
        master = actor.get('master')
        if master and doc.doctype == MASTER and doc.name != master.name:
            _deny('Supervisor bridge cannot use another Master')
        if master and doc.get('kanban_master') and doc.kanban_master != master.name:
            _deny('Supervisor source belongs to another Master')
        if doc.doctype == SIGNAL and actor['source'].doctype == SIGNAL and doc.name != actor['source'].name:
            _deny('Supervisor bridge cannot act on another Signal')
        if actor['source'].doctype == SIGNAL and doc.doctype == CYCLE and doc.name != actor['source'].kanban_cycle:
            _deny('Supervisor bridge cannot act on another Cycle')
        if actor['source'].doctype == SIGNAL:
            for field in ('kanban_cycle', 'cfg_kanban_cycle'):
                if doc.get(field) and doc.get(field) != actor['source'].kanban_cycle:
                    _deny('Supervisor ERP source belongs to another Cycle')
    for fieldname in fields:
        field = frappe.get_meta(doctype).get_field(fieldname)
        if field and not model.field_allowed(meta.permissions, actor['roles'], field, action, is_owner=owner):
            _deny('Mirrored ERP roles do not permit ' + action.title() + ' for ' + doctype + '.' + fieldname)
    native_doc = doc if meta.name == doctype else None
    if check_executor and not frappe.has_permission(meta.name, action, doc=native_doc, user=actor['setup'].execution_user):
        _deny('The private execution user lacks ' + action.title() + ' on ' + meta.name)


def private_authorized(action, signal_name, token):
    actor = ACTOR.get()
    if actor is None:
        return False
    if (getattr(frappe.local, 'request', None) is not None
            or frappe.session.user != actor['setup'].execution_user
            or token != actor.get('token') or action != actor.get('action')
            or signal_name != actor['source'].name):
        _deny('Invalid private Supervisor action context')
    return True


def _signal_actor(profile, session, signal, action):
    if action not in ACTIONS:
        _deny('Unsupported Supervisor Panel action')
    if not cint(profile.can_override):
        _deny('Supervisor Override permission is required for signal decisions')
    actor = _actor(profile, session, signal)
    cycle = frappe.get_doc(CYCLE, signal.kanban_cycle)
    if cycle.kanban_master != signal.kanban_master:
        _deny('Signal and Cycle Master references do not match')
    # Stock Manager's native Signal matrix is Read-only. Its management authority
    # is Master/ Cycle Write, not a fabricated Signal Write grant or role-name alias.
    for doc, permission in ((signal, 'read'), (actor['master'], 'write'), (cycle, 'read'), (cycle, 'write')):
        fields = ()
        if doc.doctype == SIGNAL:
            fields = ('status', 'command', 'erp_reference_doctype', 'erp_reference_name')
        elif doc.doctype == CYCLE and permission == 'read':
            fields = ('status', 'work_order', 'material_request', 'purchase_order')
        require(actor, doc.doctype, permission, doc, fields)
    actor['action'] = action
    return actor


def _authorization(actor):
    names = (SIGNAL, MASTER, CYCLE, 'Company')
    return model.fingerprint(dict(company=actor['context'], roles=actor['roles'],
        setup=actor['setup'].name, revision=str(actor['setup'].modified), executor=actor['setup'].execution_user,
        profile=actor['profile'].name, employee=actor['profile'].employee,
        permissions={d: [{key: p.get(key) for key in ('role', 'permlevel', 'if_owner', *sorted(model.ACTIONS))}
            for p in frappe.get_meta(d).permissions] for d in names}))


def route_signal(action, signal_name, token, event_token=None, reason=None):
    # Native manager calls keep their existing ERP path. A private worker must
    # never recursively enqueue, and no bridge error falls back to native grants.
    if ACTOR.get() is not None or native_manager():
        return None
    request = getattr(frappe.local, 'request', None)
    if request is not None and getattr(request, 'method', None) != 'POST':
        _deny('Use POST for Supervisor signal decisions')
    if not token:
        _deny('Scan a Supervisor credential to use mirrored signal approval')
    if not event_token or not isinstance(event_token, str) or not 16 <= len(event_token) <= 128:
        frappe.throw('A stable Supervisor request token is required')
    if action == 'Cancel Signal' and not str(reason or '').strip():
        frappe.throw('Supervisor cancellation reason is required')
    profile, session = _operator(token, interactive=True)
    signal = frappe.get_doc(SIGNAL, signal_name)
    actor = _signal_actor(profile, session, signal, action)
    payload = dict(action=action, signal_name=signal.name, reason=str(reason or '').strip())
    key = model.fingerprint((session.name, action, signal.name, event_token))
    old = frappe.db.get_value(JOB, {'request_key': key}, 'name')
    if old:
        job = frappe.get_doc(JOB, old)
        if job.request_hash != model.fingerprint(payload):
            _deny('This Supervisor retry has different inputs; keep the original request')
        _job_actor(job, profile, session)
        return _public(job)
    job = frappe.get_doc(dict(doctype=JOB, state='Queued', action=action, source_signal=signal.name,
        company=actor['context']['company'], permission_bridge=actor['setup'].name,
        execution_user=actor['setup'].execution_user, operator_profile=profile.name,
        employee=profile.employee, operator_session=session.name, terminal_user=session.terminal_user,
        request_key=key, request_hash=model.fingerprint(payload), payload_json=json.dumps(payload),
        authorization_hash=_authorization(actor), role_snapshot=json.dumps(actor['roles']),
        context_json=json.dumps(actor['context']), requested_on=now_datetime(), message='Queued for Supervisor execution'))
    job.flags.cfg_supervisor_bridge = True
    try:
        job.insert(ignore_permissions=True)
    except frappe.UniqueValidationError:
        job = frappe.get_doc(JOB, frappe.db.get_value(JOB, {'request_key': key}, 'name'))
        if job.request_hash != model.fingerprint(payload):
            _deny('This Supervisor retry has different inputs')
        _job_actor(job, profile, session)
        return _public(job)
    frappe.enqueue('cfg_kanban.services.supervisor_bridge.execute_job', queue='short',
        enqueue_after_commit=True, job_name='cfg-supervisor-' + job.name, bridge_job=job.name)
    return _public(job)


def internal_command(doc):
    """An exact system command follows the authorised Signal decision, not CRUD.

    Native Command permissions are intentionally Read-only for managers. ERP
    target documents still use normal native checks plus the mirrored masks.
    """
    actor = ACTOR.get()
    if actor is None or doc.doctype != 'CFG ERP Command':
        return False
    if (getattr(frappe.local, 'request', None) is not None
            or frappe.session.user != actor['setup'].execution_user):
        _deny('Invalid private Supervisor command context')
    allowed = ({'Cancel Signal and Rollback'} if actor['action'] == 'Cancel Signal' else
        {'Create Material Request', 'Create Purchase Order'} if actor['master'].control_type == 'Purchase Replenishment'
        else {'Create Work Order'} if actor['master'].control_type == 'Production' else set())
    if (not doc.created_by_system or doc.command_type not in allowed
            or doc.kanban_cycle != actor['source'].kanban_cycle or doc.source_signal != actor['source'].name):
        _deny('Supervisor commands must belong to the exact authorised Signal and action')
    return True


def _public(job):
    return dict(supervisor_bridge_job=job.name, state=job.state,
        message=job.message, result=json.loads(job.result_json or '{}') if job.state == 'Completed' else None)


def _job_actor(job, profile=None, session=None):
    profile = profile or frappe.get_doc('CFG Kanban Operator Profile', job.operator_profile)
    session = session or frappe.get_doc('CFG Kanban Operator Session', job.operator_session)
    if (job.operator_profile != profile.name or job.employee != profile.employee
            or job.operator_session != session.name or job.terminal_user != session.terminal_user):
        _deny('Supervisor Job belongs to another operator or browser session')
    from cfg_kanban.services.production_short_close_model import ACTIONS as short_close_actions
    if job.action in short_close_actions:
        from cfg_kanban.services.production_short_close import _job_actor as short_close_actor
        return short_close_actor(job, profile, session)
    signal = frappe.get_doc(SIGNAL, job.source_signal)
    actor = _signal_actor(profile, session, signal, job.action)
    if (actor['setup'].name != job.permission_bridge or actor['setup'].execution_user != job.execution_user
            or _authorization(actor) != job.authorization_hash):
        _deny('Supervisor bridge permissions changed; refresh and review the Signal')
    return actor


@frappe.whitelist(methods=['POST'])
def get_job(job_name, operator_session_token):
    profile, session = _operator(operator_session_token)
    job = frappe.get_doc(JOB, job_name)
    _job_actor(job, profile, session)
    return _public(job)


@contextmanager
def _private(actor):
    if getattr(frappe.local, 'request', None) is not None:
        _deny('Supervisor execution is available only in a private worker')
    original = frappe.session.user
    actor['token'] = 'cfg-supervisor-worker-' + secrets.token_urlsafe(24)
    frappe.set_user(actor['setup'].execution_user)
    marker = ACTOR.set(actor)
    try:
        yield actor
    finally:
        ACTOR.reset(marker)
        frappe.set_user(original)


def execute_job(bridge_job):
    if getattr(frappe.local, 'request', None) is not None:
        _deny('Supervisor execution is available only in a private worker')
    job = frappe.get_doc(JOB, bridge_job, for_update=True)
    from cfg_kanban.services.production_short_close_model import ACTIONS as short_close_actions
    if job.action in short_close_actions:
        from cfg_kanban.services.production_short_close import execute_job as execute_short_close
        return execute_short_close(job)
    if job.state != 'Queued':
        return
    job.db_set(dict(state='Running', started_on=now_datetime()))
    savepoint = 'cfg_supervisor_' + secrets.token_hex(8)
    frappe.db.savepoint(savepoint)
    try:
        frappe.get_doc(SIGNAL, job.source_signal, for_update=True)
        actor = _job_actor(job)
        payload = json.loads(job.payload_json)
        if (model.fingerprint(payload) != job.request_hash or payload.get('action') != job.action
                or payload.get('signal_name') != job.source_signal):
            _deny('Supervisor Job input integrity check failed')
        from cfg_kanban.api import operator
        from cfg_kanban.services.events import record
        with _private(actor):
            value = (operator.approve_signal(job.source_signal, operator_session_token=actor['token']) if job.action == 'Approve Signal'
                else operator.cancel_signal(job.source_signal, payload['reason'], operator_session_token=actor['token']))
            # Return the existing workflow's fixed result, never an ERP document.
            result = {k: v for k, v in value.items() if k in ('signal', 'command', 'duplicate', 'cycle',
                'manifest', 'certificate_process_run', 'erp_document', 'purchase_execution')}
            if isinstance(result.get('purchase_execution'), dict):
                result['purchase_execution'] = {k: v for k, v in result['purchase_execution'].items()
                    if k in ('status', 'attention_required', 'material_request', 'purchase_order', 'docstatus', 'mode')}
            record('Supervisor Bridge ' + job.action, cycle=actor['source'].kanban_cycle,
                reference_doctype=SIGNAL, reference_name=job.source_signal,
                operator=job.employee, operator_session=job.operator_session, terminal_user=job.terminal_user,
                notes=payload.get('reason') or 'Approved through the Company Supervisor Panel Bridge',
                payload=dict(duplicate=bool(value.get('duplicate')), bridge_job=job.name, permission_mode='Mirrored ERP Roles'),
                idempotency_key='supervisor-bridge:' + job.name)
        job.db_set(dict(state='Completed', result_json=json.dumps(result, default=str),
            finished_on=now_datetime(), message='Supervisor action completed'))
    except Exception as error:
        diagnostic = frappe.get_traceback()
        frappe.db.rollback(save_point=savepoint)
        denied = isinstance(error, frappe.PermissionError)
        job.db_set(dict(state='Denied' if denied else 'Failed', finished_on=now_datetime(),
            private_error=diagnostic, message=('Supervisor action denied. Review Company, operator scope, '
                'mirrored rights and private executor permissions.' if denied else
                'Supervisor action was not completed. Review the Signal and this Job diagnostic.')))
