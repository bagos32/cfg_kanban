"""Fixed shared-terminal outbound Material Transfer adapter.

The existing CFG ERP Command is the durable posting job and retry identity.
Only a private worker changes ERP identity. Native Stock Entry insert/submit and
Kanban stock feedback remain authoritative; no hook grants native permissions.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import uuid4

import frappe
from frappe.utils import flt, get_datetime, getdate, now_datetime
from cfg_kanban.services import permission_bridge_model as roles

ACTOR = ContextVar('cfg_dispatch_posting_actor', default=None)
BRIDGE = 'CFG Kanban Permission Bridge'
MANIFEST = 'CFG Kanban Movement Manifest'
COMMAND = 'CFG ERP Command'
BINDING = '_dispatch_posting_bridge'
TTL = 600


def _deny(message):
    raise frappe.PermissionError(message)


def _check(actor, doctype, right, doc=None, fields=(), parent_meta=None):
    meta = parent_meta or frappe.get_meta(doctype)
    allowed = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(actor['session'].terminal_user).get('Company', []), meta.name)
    if allowed and actor['manifest'].source_company not in allowed:
        _deny('Dispatch Company is outside the terminal user permissions for ' + meta.name)
    if doc and doc.get('company') and doc.company != actor['manifest'].source_company:
        _deny('Dispatch source belongs to another Company')
    if actor.get('native'):
        from cfg_kanban.services.dispatch_stock_bridge import _native_request, _require_read
        native_doc = actor['manifest'] if parent_meta else doc
        if (not _native_request(actor['session']) or not frappe.permissions.has_permission(meta.name,right,
                doc=native_doc,user=actor['session'].terminal_user,raise_exception=False)):
            _deny('Native ERP '+right.title()+' is unavailable for '+meta.name+' during Confirm Dispatch')
        if doc is not None and fields:
            _require_read(doc,dict(native=True,company=actor['manifest'].source_company,session=actor['session']),
                fields,permission_meta=parent_meta,permission_doc=native_doc)
        return
    owner = bool(doc and doc.get('owner') == actor['session'].terminal_user)
    if not roles.allowed(meta.permissions, actor['roles'], right, is_owner=owner):
        _deny('Mirrored roles need ' + right.title() + ' on ' + meta.name + ' for Confirm Dispatch')
    if not parent_meta and not frappe.has_permission(doctype, right, doc=doc, user=actor['executor']):
        _deny('Private execution user needs ' + right.title() + ' on ' + doctype + ' for Confirm Dispatch')
    field_meta = frappe.get_meta(doctype)
    executor_roles = frappe.get_roles(actor['executor'])
    for name in fields:
        field = field_meta.get_field(name)
        if (not field or not roles.field_allowed(meta.permissions, actor['roles'], field, right, is_owner=owner)
                or not roles.field_allowed(meta.permissions, executor_roles, field, right,
                    is_owner=bool(doc and doc.get('owner') == actor['executor']))):
            _deny('Dispatch roles cannot ' + right + ' the required ' + doctype + '.' + name + ' field')


def _scope(manifest):
    """Route/Plan source is saved server-side, never a client-selected Company."""
    if (manifest.manifest_type != 'Internal Warehouse Transfer'
            or manifest.source_company != manifest.destination_company
            or manifest.get('dispatch_recovery_review')):
        _deny('Dispatch posting bridge supports same-Company outbound transfers; use the dedicated recovery or intercompany workflow')
    route = frappe.get_doc('CFG Kanban Logistics Route', manifest.logistics_route)
    if (not route.active or route.source_company != manifest.source_company
            or route.source_warehouse != manifest.source_warehouse
            or route.destination_company != manifest.destination_company):
        _deny('Manifest no longer matches its authorised Logistics Route')
    if manifest.get('dispatch_plan'):
        plan = frappe.get_doc('CFG Kanban Dispatch Plan', manifest.dispatch_plan)
        if (plan.movement_manifest != manifest.name or plan.company != manifest.source_company
                or plan.source_warehouse != manifest.source_warehouse
                or plan.vehicle_warehouse != manifest.destination_warehouse
                or plan.logistics_route != route.name):
            _deny('Manifest is outside its current vehicle Dispatch Plan')
    elif route.destination_warehouse != manifest.destination_warehouse:
        _deny('Manifest destination no longer matches its Logistics Route')
    return route


def _authorize(manifest, profile, session, setup_name, *, allow_native=False):
    from cfg_kanban.services.operator_auth import terminal_user_allowed
    from cfg_kanban.api import logistics
    setup = frappe.get_doc(BRIDGE, setup_name)
    if (not setup.enabled or not setup.get('allow_dispatch_posting')
            or setup.company != manifest.source_company):
        _deny('Enable Internal Transfer Dispatch Posting Bridge for this source Company')
    if (not profile.active or not profile.can_complete or not session.active
            or profile.employee != session.employee or profile.name != session.operator_profile
            or session.get('development_proxy') or not session.expires_on
            or get_datetime(session.expires_on) <= now_datetime()
            or frappe.db.get_value('Employee', profile.employee, 'status') != 'Active'
            or not frappe.db.get_value('User', session.terminal_user, 'enabled')
            or not terminal_user_allowed(session.terminal_user)):
        _deny('Confirm Dispatch requires the current active operator and terminal identity with Complete permission')
    route = _scope(manifest)
    logistics._require_route_responsibility(profile, route.dispatch_responsibility, 'dispatch')
    context = dict(company=manifest.source_company, responsibility=route.dispatch_responsibility,
        operation=route.get('operation'), workstation=route.get('workstation'))
    assignments = profile.get('erp_bridge_roles') or []
    active = {r.get('erp_role') for r in assignments if r.get('erp_role')
        and not frappe.get_doc('Role', r.get('erp_role')).disabled}
    selected = roles.selected_roles(assignments, context, active, getdate())
    native = not selected and allow_native
    if not selected and not native:
        _deny('No current mirrored role covers the dispatch source Company and responsibility')
    if native:
        from cfg_kanban.services.dispatch_stock_bridge import _native_request
        if not _native_request(session):
            _deny('Native Confirm Dispatch is available only to the current ERP HTTP terminal')
        executor_name = session.terminal_user
    else:
        executor = frappe.get_doc('User', setup.execution_user)
        if (not executor.enabled or executor.user_type != 'System User'
                or executor.name in ('Administrator', 'Guest', session.terminal_user)):
            _deny('Configure an enabled dedicated private ERP execution user for dispatch')
        executor_name = executor.name
    actor = dict(manifest=manifest, route=route, profile=profile, session=session,
        setup=setup, executor=executor_name,native=native,
        roles=sorted(set(selected) | (set(frappe.get_roles(session.terminal_user)) & {'All', 'Desk User'})))
    _check(actor, 'Company', 'read', frappe.get_doc('Company', manifest.source_company))
    _check(actor, MANIFEST, 'read', manifest,
        ('source_company', 'source_warehouse', 'destination_warehouse', 'logistics_route', 'lines', 'state'))
    _check(actor, 'Stock Entry', 'read')
    _check(actor, 'Stock Entry', 'create')
    _check(actor, 'Stock Entry', 'write')
    if manifest.auto_submit_internal_dispatch:
        _check(actor, 'Stock Entry', 'submit')
    for warehouse_name in {manifest.source_warehouse, manifest.destination_warehouse} | ({manifest.transit_warehouse} if manifest.internal_transfer_mode == 'Goods in Transit' else set()):
        warehouse = frappe.get_doc('Warehouse', warehouse_name)
        if warehouse.company != manifest.source_company or warehouse.is_group or warehouse.disabled:
            _deny('Dispatch warehouses must be enabled leaf Warehouses in the source Company')
        _check(actor, 'Warehouse', 'read', warehouse, ('company',))
    for line in manifest.lines:
        _check(actor, line.doctype, 'read', line,
            ('item_code', 'batch_no', 'stock_uom', 'dispatch_qty', 'handling_unit'), frappe.get_meta(MANIFEST))
        item = frappe.get_doc('Item', line.item_code)
        _check(actor, 'Item', 'read', item, ('stock_uom', 'is_stock_item'))
        if item.stock_uom != line.stock_uom or not item.is_stock_item:
            _deny('Manifest Item must retain its stock Item and Stock UOM')
        if line.batch_no:
            batch = frappe.get_doc('Batch', line.batch_no)
            _check(actor, 'Batch', 'read', batch, ('item',))
            if batch.item != line.item_code:
                _deny('Dispatch Batch does not belong to this Item')
    if native:
        if manifest.get('dispatch_command'):
            payload = frappe.parse_json(frappe.db.get_value(COMMAND,manifest.dispatch_command,'request_payload') or '{}')
            if isinstance(payload,dict) and BINDING in payload:
                _deny('Resolve the existing mirrored dispatch request before switching this Manifest to native execution')
        return None  # Existing native gateway enforces actual insert/submit and fields.
    return actor


def select(manifest, profile, session):
    """Existing Driver/mobile workers retain their own reviewed adapters."""
    if frappe.session.user != session.terminal_user:
        return None
    if (manifest.manifest_type != 'Internal Warehouse Transfer'
            or manifest.get('dispatch_recovery_review')):
        return None
    name = frappe.db.get_value(BRIDGE,
        dict(company=manifest.source_company, enabled=1, allow_dispatch_posting=1), 'name')
    return _authorize(manifest, profile, session, name, allow_native=True) if name else None


def _facts(manifest):
    names = ('source_company', 'destination_company', 'source_warehouse', 'destination_warehouse',
        'transit_warehouse', 'logistics_route', 'dispatch_plan', 'internal_transfer_mode',
        'auto_submit_internal_dispatch', 'inventory_control_mode', 'kanban_cycle')
    lines = ('name', 'item_code', 'batch_no', 'stock_uom', 'dispatch_qty', 'handling_unit',
        'dispatch_allocation', 'line_kind', 'loading_confirmed')
    return roles.fingerprint(dict(source={k: manifest.get(k) for k in names},
        lines=[{k: r.get(k) for k in lines} for r in manifest.lines]))


def _binding(actor, payload):
    return dict(bridge=actor['setup'].name, executor=actor['executor'],
        profile=actor['profile'].name, session=actor['session'].name,
        employee=actor['profile'].employee, terminal_user=actor['session'].terminal_user,
        browser_hash=actor['session'].get('terminal_browser_hash'),
        source_hash=_facts(actor['manifest']), payload_hash=roles.fingerprint(payload))


def _recheck(manifest, binding):
    session = frappe.get_doc('CFG Kanban Operator Session', binding['session'])
    if (session.terminal_user != binding['terminal_user'] or session.employee != binding['employee']
            or session.operator_profile != binding['profile']
            or session.get('terminal_browser_hash') != binding.get('browser_hash')):
        _deny('Dispatch operator identity changed after the request')
    actor = _authorize(manifest, frappe.get_doc('CFG Kanban Operator Profile', binding['profile']), session, binding['bridge'])
    if actor['executor'] != binding['executor']:
        _deny('Dispatch private execution identity changed; explicitly review and retry')
    return actor


@contextmanager
def _private(actor):
    if getattr(frappe.local, 'request', None) is not None:
        _deny('ERP dispatch execution is worker-only')
    previous = frappe.session.user
    marker = ACTOR.set(actor)
    try:
        frappe.set_user(actor['executor'])
        yield
    finally:
        ACTOR.reset(marker)
        frappe.set_user(previous)


def _field_inputs(actor, descriptors, values=None):
    """Only native missing-required fields; protect both role/field ceilings."""
    values = frappe.parse_json(values) if isinstance(values, str) else values or {}
    if not isinstance(values, dict) or set(values) - {'parent', 'tables'}:
        _deny('Invalid required ERP input envelope')
    parent, tables = values.get('parent') or {}, values.get('tables') or {}
    if not isinstance(parent, dict) or not isinstance(tables, dict):
        _deny('Invalid required ERP inputs')
    permitted_parent = {r['fieldname'] for r in descriptors if r['scope'] == 'parent'}
    permitted_tables = {r['fieldname']: r for r in descriptors if r['scope'] == 'table'}
    if set(parent) - permitted_parent or set(tables) - set(permitted_tables):
        _deny('ERP inputs must be limited to the current missing required fields')
    for row in descriptors:
        name = row['fieldname']
        _check(actor, 'Stock Entry', 'read', fields=(name,))
        _check(actor, 'Stock Entry', 'create', fields=(name,))
        if row['scope'] == 'table':
            columns = {c['fieldname']: c for c in row['fields']}
            data = tables.get(name) or []
            if not isinstance(data, list) or len(data) > 100:
                _deny('Invalid required ERP table')
            for column in columns:
                for right in ('read', 'create'):
                    _check(actor, row['options'], right, fields=(column,), parent_meta=frappe.get_meta('Stock Entry'))
            for item in data + (row.get('default') or []):
                if not isinstance(item, dict) or set(item) - set(columns):
                    _deny('Invalid required ERP table columns')
                for column, value in item.items():
                    _link_input(actor, columns[column], value)
        else:
            _link_input(actor, row, parent.get(name) or row.get('default'))


def _link_input(actor, field, value):
    if field['fieldtype'] != 'Link' or not value:
        return
    if field['options'] in ('User', 'Employee', 'Role', 'DocType'):
        _deny('Configure this sensitive ERP Link through office defaults')
    doc = frappe.get_doc(field['options'], value)
    _check(actor, doc.doctype, 'read', doc)


def protect_stock_entry(doc, method=None):
    """Denial-only fence for all Stock Entries inside this one private context."""
    actor = ACTOR.get()
    if not actor:
        return
    if getattr(frappe.local, 'request', None) is not None or frappe.session.user != actor['executor']:
        _deny('Invalid private dispatch context')
    manifest = actor['manifest']
    from cfg_kanban.integrations.logistics_feedback import validate_internal_transfer_evidence
    if (doc.get('cfg_movement_manifest') != manifest.name or doc.company != manifest.source_company
            or doc.purpose != 'Material Transfer' or doc.get('cfg_transfer_stage') not in ('Direct', 'Outward')):
        _deny('Private dispatch worker cannot post outside its outbound Manifest')
    validate_internal_transfer_evidence(doc)
    _check(actor, 'Stock Entry', 'create' if doc.is_new() else 'write', doc)
    if method == 'before_submit':
        _check(actor, 'Stock Entry', 'submit', doc)


def _key(name):
    return 'cfg-dispatch-requirements:' + name


def _receipt(name, state, message=''):
    return dict(_cfg_dispatch_bridge=True, job_name=name, state=state, message=message)


def requirements(actor):
    name = 'DPR-' + uuid4().hex
    frappe.cache.set_value(_key(name), dict(manifest=actor['manifest'].name,
        binding=_binding(actor, {}), state='Queued'), expires_in_sec=TTL)
    frappe.enqueue('cfg_kanban.services.dispatch_posting_bridge._requirements_worker',
        queue='short', enqueue_after_commit=True, name=name)
    return _receipt(name, 'Queued', 'Checking dispatch requirements in the private ERP worker')


def _requirements_worker(name):
    meta = frappe.cache.get_value(_key(name))
    if not meta or meta['state'] != 'Queued':
        return
    try:
        manifest = frappe.get_doc(MANIFEST, meta['manifest'])
        actor = _recheck(manifest, meta['binding'])
        if _facts(manifest) != meta['binding']['source_hash']:
            _deny('Dispatch inputs changed; check requirements again')
        from cfg_kanban.integrations import erp_gateway as gateway
        from cfg_kanban.api.logistics import _dispatch_stage
        with _private(actor):
            entry = gateway.build_internal_transfer_stock_entry(manifest, dict(stage=_dispatch_stage(manifest)))
            fields = gateway.get_required_erp_inputs(entry)
            _field_inputs(actor, fields)
        # A preflight cannot persist controller side effects or allocate stock.
        frappe.db.rollback()
        meta.update(state='Completed', value=dict(doctype='Stock Entry', fields=fields))
    except Exception as error:
        frappe.db.rollback()
        meta.update(state='Failed', message=str(error)[:500], private_error=frappe.get_traceback())
    frappe.cache.set_value(_key(name), meta, expires_in_sec=TTL)


def queue(command, actor, payload):
    """Called in the existing manifest transaction after its stable command insert."""
    binding = _binding(actor, payload)
    command.db_set('request_payload', frappe.as_json(dict(payload, **{BINDING: binding})))
    from cfg_kanban.services.events import record
    record('Bridged Internal Transfer Dispatch Queued', movement_manifest=actor['manifest'].name,
        reference_doctype=COMMAND, reference_name=command.name, operator=actor['profile'].employee,
        operator_session=actor['session'].name, terminal_user=actor['session'].terminal_user,
        payload=dict(execution_user=actor['executor'], roles=actor['roles'],
                     next_attempt=(command.attempt_count or 0) + 1))
    frappe.enqueue('cfg_kanban.services.dispatch_posting_bridge.execute', queue='short',
        enqueue_after_commit=True, command_name=command.name)
    return _receipt(command.name, command.status, 'Dispatch recorded; waiting for the private ERP worker')


def pending(command, actor, payload):
    old = frappe.parse_json(command.request_payload or '{}')
    binding = old.get(BINDING) or {}
    if (binding.get('session') != actor['session'].name
            or binding.get('payload_hash') != roles.fingerprint(payload)):
        _deny('An existing dispatch command must be reviewed before another operator or changed inputs can retry it')
    return _receipt(command.name, command.status, 'Existing dispatch request retained; no second posting was queued')


def execute(command_name):
    """One DB-locked command, exact Manifest, native ERP gateway/savepoint."""
    command = frappe.get_doc(COMMAND, command_name)
    manifest = frappe.get_doc(MANIFEST, command.movement_manifest, for_update=True)
    command = frappe.get_doc(COMMAND, command_name, for_update=True)
    if command.status != 'Pending':
        return
    payload = frappe.parse_json(command.request_payload or '{}')
    binding = payload.pop(BINDING, None)
    if not binding:
        _deny('Not a bridged dispatch command')
    try:
        actor = _recheck(manifest, binding)
        if (command.command_type != 'Create Internal Transfer Dispatch'
                or command.target_doctype != 'Stock Entry' or manifest.dispatch_command != command.name
                or command.operator_session != binding['session'] or command.terminal_user != binding['terminal_user']
                or command.requested_by_operator != binding['employee']
                or manifest.state != 'Dispatch Document Pending'
                or _facts(manifest) != binding['source_hash']
                or roles.fingerprint(payload) != binding['payload_hash']):
            _deny('Dispatch command or source changed; review before explicitly retrying')
        from cfg_kanban.integrations import erp_gateway as gateway
        from cfg_kanban.api import logistics
        expected = logistics._internal_transfer_payload(manifest, logistics._dispatch_stage(manifest), payload.get('required_erp_inputs'))
        if payload != expected:
            _deny('Dispatch payload must match the current outbound Manifest policy')
        with _private(actor):
            entry = gateway.build_internal_transfer_stock_entry(manifest, dict(stage=payload['stage']))
            _field_inputs(actor, gateway.get_required_erp_inputs(entry), payload.get('required_erp_inputs'))
            existing = frappe.db.get_value('Stock Entry', {'cfg_movement_manifest': manifest.name,
                'cfg_transfer_stage': ['in', ['Direct', 'Outward']], 'docstatus': ['<', 2]}, 'name')
            if existing:
                saved = frappe.get_doc('Stock Entry', existing)
                protect_stock_entry(saved)
            posted = gateway.execute_command(command.name)
            protect_stock_entry(posted)
            manifest.reload()
            logistics._resolve_manifest_exception(manifest, 'Internal transfer dispatch retried successfully')
            if posted.docstatus == 0:
                manifest.db_set(dict(dispatch_stock_entry=posted.name, state='Dispatch Document Pending'), update_modified=True)
        from cfg_kanban.services.events import record
        record('Bridged Internal Transfer Dispatch', movement_manifest=manifest.name,
            reference_doctype=COMMAND, reference_name=command.name, operator=actor['profile'].employee,
            operator_session=actor['session'].name, terminal_user=actor['session'].terminal_user,
            payload=dict(execution_user=actor['executor'], roles=actor['roles']))
        frappe.db.commit()
    except Exception:
        diagnostic = frappe.get_traceback()
        frappe.db.rollback()
        # Everything in the native posting transaction rolled back. Preserve
        # Failed status and the original command identity for explicit retry.
        manifest = frappe.get_doc(MANIFEST, command.movement_manifest, for_update=True)
        command = frappe.get_doc(COMMAND, command_name, for_update=True)
        if command.status == 'Pending':
            command.db_set(dict(status='Failed', last_error=diagnostic))
            from cfg_kanban.api import logistics
            if manifest.dispatch_plan:
                from cfg_kanban.services.dispatch_planning import mark_plan_dispatch_exception
                mark_plan_dispatch_exception(manifest.name, 'Internal transfer dispatch failed; review the existing ERP Command')
            logistics._manifest_exception(manifest, 'Dispatch ERP Command Failed',
                'Internal transfer dispatch failed; review ERP Command ' + command.name, command.name)
        frappe.db.commit()


@frappe.whitelist(methods=['POST'])
def result(job_name, operator_session_token):
    from cfg_kanban.services.operator_auth import require_operator
    if not isinstance(job_name, str) or not job_name or len(job_name) > 140:
        _deny('Invalid dispatch request identifier')
    profile, session = require_operator(operator_session_token, 'complete')
    if str(job_name).startswith('DPR-'):
        meta = frappe.cache.get_value(_key(job_name))
        if not meta:
            return _receipt(job_name, 'Failed', 'Requirements expired; check again before dispatch')
        manifest = frappe.get_doc(MANIFEST, meta['manifest'])
        binding = meta['binding']
    else:
        command = frappe.get_doc(COMMAND, job_name)
        binding = (frappe.parse_json(command.request_payload or '{}')).get(BINDING) or {}
        manifest = frappe.get_doc(MANIFEST, command.movement_manifest)
    if binding.get('session') != session.name or binding.get('terminal_user') != frappe.session.user:
        _deny('Dispatch request belongs to another operator session')
    actor = _recheck(manifest, binding)
    if str(job_name).startswith('DPR-'):
        if _facts(manifest) != binding['source_hash']:
            _deny('Dispatch inputs changed; check requirements again')
        value = _receipt(job_name, meta['state'], meta.get('message', ''))
        if meta['state'] == 'Completed':
            value['value'] = meta['value']
        return value
    # ERP document contents, valuation and private traceback are never returned.
    value = _receipt(job_name, command.status,
        ('Dispatch failed. Ask the office to review ERP Command ' + command.name
         if command.status == 'Failed' else 'Dispatch request is ' + command.status))
    if command.status == 'Completed':
        value['value'] = dict(manifest_name=manifest.name)
    return value


def manifest_status(manifest, profile, session):
    """Small operational status for the existing Manifest refresh; no ERP data."""
    if not manifest.get('dispatch_command'):
        return None
    command = frappe.get_doc(COMMAND, manifest.dispatch_command)
    binding = (frappe.parse_json(command.request_payload or '{}')).get(BINDING) or {}
    if binding.get('session') != session.name:
        return None
    try:
        _recheck(manifest, binding)
    except frappe.PermissionError:
        return None
    return dict(command_name=command.name, state=command.status)
