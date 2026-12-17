"""Exact Dispatch Plan/Manifest stock inputs, not a general Item/stock read API.

Native HTTP identity/permissions are never elevated. The owning workflow
retains its locks, mutations and audit. This adapter authorizes a quantity-only ERP
read; it cannot post ERP documents, return valuation or accept another source.
"""
import frappe
from frappe.utils import flt, get_datetime, getdate, now_datetime

from cfg_kanban.services import permission_bridge_model as roles

PLAN = 'CFG Kanban Dispatch Plan'
BRIDGE = 'CFG Kanban Permission Bridge'
HU = 'CFG Kanban Handling Unit'


def _deny(message):
    raise frappe.PermissionError(message)


def _native_request(session):
    """Only the authenticated HTTP terminal may use its native ERP authority."""
    from cfg_kanban.services.driver_bridge_policy import ACTOR as driver_actor
    authenticated = getattr(frappe.local, 'session_obj', None)
    return bool(roles.current_actor() is None and driver_actor.get() is None
        and getattr(frappe.local, 'request', None) is not None
        and getattr(frappe.local, 'cfg_mobile_actor', None) is None
        and (authenticated is None or authenticated.user == session.terminal_user)
        and frappe.session.user == session.terminal_user)


def _require_native_read(doc, actor, fields, meta, permission_doc):
    session = actor['session']
    if (not _native_request(session) or not frappe.permissions.has_permission(meta.name, 'read',
            doc=permission_doc, user=session.terminal_user, raise_exception=False)):
        _deny('Native ERP Read is unavailable for ' + meta.name +
            '; use an authorised ERP login or a current Company/responsibility mirror')
    if not fields:
        return
    from frappe.model import get_permitted_fields
    child = doc.doctype != meta.name
    allowed = set(get_permitted_fields(doc.doctype, user=session.terminal_user,
        parenttype=meta.name if child else None, permission_type='read', ignore_virtual=True))
    field_meta = frappe.get_meta(doc.doctype)
    for name in fields:
        field = field_meta.get_field(name)
        if not field:
            _deny('Native ERP Read cannot resolve a required Dispatch stock field')
        # Frappe's value-field catalogue deliberately excludes Table containers.
        if field.fieldtype in ('Table', 'Table MultiSelect'):
            level = int(field.permlevel or 0)
            if level and level not in meta.get_permlevel_access(permission_type='read',user=session.terminal_user):
                _deny('Native ERP roles cannot read the required Dispatch stock table')
        elif name not in allowed:
            _deny('Native ERP roles cannot read the required Dispatch stock fields')


def _require_read(doc, actor, fields=(), permission_meta=None, permission_doc=None):
    meta = permission_meta or frappe.get_meta(doc.doctype)
    allowed = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(actor['session'].terminal_user).get('Company', []), meta.name)
    if allowed and actor['company'] not in allowed:
        _deny('Dispatch reservation Company is outside the terminal user permissions')
    permission_doc = permission_doc or doc
    if actor.get('native'):
        _require_native_read(doc, actor, fields, meta, permission_doc)
        return
    owner = permission_doc.get('owner') == actor['session'].terminal_user
    if not roles.allowed(meta.permissions, actor['roles'], 'read', is_owner=owner):
        _deny('Mirrored ERP roles need Read on ' + meta.name + ' for Dispatch Stock Reservation')
    field_meta = frappe.get_meta(doc.doctype)
    for name in fields:
        field = field_meta.get_field(name)
        if not field or not roles.field_allowed(meta.permissions, actor['roles'], field, 'read', is_owner=owner):
            _deny('Mirrored ERP roles cannot read the required Dispatch Stock Reservation fields')
    if permission_meta is None:
        if not frappe.has_permission(doc.doctype, 'read', doc=doc, user=actor['executor']):
            _deny('The private execution user cannot read ' + doc.doctype + ' for Dispatch Stock Reservation')
    executor_roles = frappe.get_roles(actor['executor'])
    for name in fields:
        if not roles.field_allowed(meta.permissions, executor_roles, field_meta.get_field(name),
                                   'read', is_owner=permission_doc.get('owner') == actor['executor']):
            _deny('The private execution user cannot read the required reservation fields')


def _actor(setup_name, company, responsibility, operator, session, action='start'):
    setup = frappe.get_doc(BRIDGE, setup_name)
    if (not setup.enabled or not setup.get('allow_dispatch_reservations')
            or not company or setup.company != company):
        _deny('Enable the Dispatch Stock Reservation and Loading bridge for this Company')
    flag = {'start': 'can_start', 'complete': 'can_complete'}.get(action)
    if (not flag or not operator or not session or not operator.active or not operator.employee
            or not operator.get(flag) or operator.employee != session.employee
            or operator.name != session.operator_profile or session.get('development_proxy')
            or not session.active or not session.expires_on
            or get_datetime(session.expires_on) <= now_datetime()
            or session.terminal_user != frappe.session.user
            or frappe.db.get_value('Employee', operator.employee, 'status') != 'Active'):
        _deny('Dispatch stock checks require the current active operator identity and action permission')
    from cfg_kanban.services import dispatch_planning as planning
    if not (planning._view_all(operator) or responsibility in planning._responsibilities(operator)):
        _deny('Operator is outside this dispatch responsibility')
    context = dict(company=company, responsibility=responsibility, operation=None, workstation=None)
    assignments = operator.get('erp_bridge_roles') or []
    active = {row.get('erp_role') for row in assignments if row.get('erp_role')
              and not frappe.get_doc('Role', row.get('erp_role')).disabled}
    selected = roles.selected_roles(assignments, context, active, getdate())
    if not selected:
        if not _native_request(session):
            _deny('No current mirrored ERP Role covers this Dispatch Company/responsibility')
        actor = dict(company=company,session=session,native=True)
        _require_read(frappe.get_doc('Company',company),actor)
        return actor
    # A selected mirror retains its ceilings; a denial never retries as native.
    executor = frappe.get_doc('User', setup.execution_user)
    if (not executor.enabled or executor.user_type != 'System User'
            or executor.name in ('Administrator', 'Guest', session.terminal_user)):
        _deny('The private Dispatch stock execution user is unavailable')
    actor = dict(company=company, session=session, executor=executor.name,
                 roles=sorted(set(selected) | (set(frappe.get_roles(session.terminal_user)) & {'All', 'Desk User'})))
    _require_read(frappe.get_doc('Company', company), actor)
    return actor


def _inputs(actor, warehouse_name, item_code, stock_uom, batch, unit=None):
    warehouse = frappe.get_doc('Warehouse', warehouse_name)
    if warehouse.company != actor['company'] or warehouse.is_group or warehouse.disabled:
        _deny('Dispatch source must be an enabled leaf Warehouse in the source Company')
    _require_read(warehouse, actor, ('company',))
    item = frappe.get_doc('Item', item_code)
    _require_read(item, actor, ('is_stock_item', 'stock_uom', 'has_serial_no', 'has_batch_no'))
    if item.stock_uom != stock_uom:
        _deny('The Item Stock UOM changed; review this dispatch work before continuing')
    if batch:
        batch_doc = frappe.get_doc('Batch', batch)
        if batch_doc.item != item_code:
            _deny('The Batch does not belong to this dispatch Item')
        _require_read(batch_doc, actor, ('item',))
    if unit:
        if (unit.inventory_company != actor['company'] or unit.current_warehouse != warehouse_name
                or unit.item_code != item_code or unit.stock_uom != stock_uom
                or (unit.batch_no or '') != (batch or '')):
            _deny('The Stock Tag is outside this dispatch source Company, Warehouse, Item, UOM or Batch')
        _require_read(unit, actor, ('item_code', 'inventory_company', 'current_warehouse', 'batch_no',
            'stock_uom', 'current_qty', 'reserved_qty', 'available_qty', 'quality_state', 'identity_state'))


def _quantity_reader(company, warehouse, item_code, stock_uom, batch, unit=None):
    bound = (unit.name, item_code, batch or '', stock_uom, company, warehouse) if unit else None
    def balance(current_unit, current_warehouse):
        current = ((current_unit.name, current_unit.item_code, current_unit.batch_no or '',
                    current_unit.stock_uom, current_unit.inventory_company, current_unit.current_warehouse)
                   if current_unit else None)
        if current != bound or current_warehouse != warehouse:
            _deny('The ERP quantity read is outside this exact dispatch source')
        moment = now_datetime()
        if batch:
            from erpnext.stock.doctype.batch.batch import get_batch_qty
            return flt(get_batch_qty(batch_no=batch, warehouse=warehouse, item_code=item_code,
                                    posting_date=moment.date(), for_stock_levels=True))
        # Same ERPNext ledger quantity source; no valuation, HTTP elevation,
        # raw stock endpoint or public utility permission bypass.
        from erpnext.stock.stock_ledger import get_previous_sle
        entry = get_previous_sle(dict(item_code=item_code, warehouse=warehouse,
            posting_date=moment.date(), posting_time=moment.time()), for_update=True)
        return flt(entry.get('qty_after_transaction')) if entry else 0.0
    return balance


def reader(setup_name, plan, line, unit, operator, session, batch_no=None,
           action='start', allocation=None, manifest=None):
    """Exact Plan reservation or loading recheck inside its existing operation."""
    actor = _actor(setup_name, plan.company, plan.dispatch_responsibility, operator, session, action)
    if not any(row.name == line.name and row.item_code == line.item_code
               and row.stock_uom == line.stock_uom for row in plan.lines):
        _deny('The reservation line is outside this Dispatch Plan')
    batch = unit.batch_no if unit else batch_no
    if line.batch_no and (batch or line.batch_no) != line.batch_no:
        _deny('The Batch is outside this Dispatch Plan line')
    _require_read(plan, actor, ('company', 'source_warehouse', 'dispatch_responsibility', 'state', 'lines'))
    _require_read(line, actor, ('item_code', 'stock_uom', 'batch_no', 'requested_qty'), frappe.get_meta(PLAN), plan)
    if allocation is not None:
        if (allocation.dispatch_plan != plan.name or allocation.dispatch_plan_line != line.name
                or allocation.state != 'Reserved' or allocation.source_company != plan.company
                or allocation.source_warehouse != plan.source_warehouse
                or allocation.item_code != line.item_code or allocation.stock_uom != line.stock_uom
                or (allocation.batch_no or '') != (batch or '')
                or (allocation.handling_unit or None) != (unit.name if unit else None)):
            _deny('The loading allocation is outside this exact Plan source')
        _require_read(allocation, actor, ('dispatch_plan', 'dispatch_plan_line', 'handling_unit',
            'allocated_qty', 'item_code', 'batch_no', 'stock_uom', 'source_company', 'source_warehouse', 'state'))
    if manifest is not None:
        if (manifest.dispatch_plan != plan.name or plan.movement_manifest != manifest.name
                or manifest.source_company != plan.company or manifest.source_warehouse != plan.source_warehouse
                or (allocation is not None and allocation.movement_manifest != manifest.name)):
            _deny('The loading Manifest is outside this Dispatch Plan')
        _require_read(manifest, actor, ('dispatch_plan', 'source_company', 'source_warehouse', 'lines', 'state'))
    _inputs(actor, plan.source_warehouse, line.item_code, line.stock_uom, batch, unit)
    if actor.get('native') or (unit is None and allocation is None):
        # Native users retain the original ERP utility; untagged reservations
        # already use the owning workflow's locking current reader.
        return None
    return _quantity_reader(plan.company, plan.source_warehouse, line.item_code, line.stock_uom, batch, unit)


def manifest_reader(setup_name, manifest, unit, operator, session, action='start'):
    """Source-bound read for a non-Plan loading Manifest; never ERP posting."""
    if manifest.get('dispatch_plan') or manifest.get('dispatch_recovery_review'):
        _deny('This Manifest requires its dedicated Plan or recovery workflow')
    if manifest.state not in ('Draft', 'Prepared'):
        _deny('Stock checks require an editable loading Manifest')
    route = frappe.get_doc('CFG Kanban Logistics Route', manifest.logistics_route)
    if (not route.active or route.source_company != manifest.source_company
            or route.source_warehouse != manifest.source_warehouse
            or route.destination_company != manifest.destination_company
            or route.destination_warehouse != manifest.destination_warehouse):
        _deny('The loading Manifest no longer matches its authorised Logistics Route')
    actor = _actor(setup_name, manifest.source_company, route.dispatch_responsibility, operator, session, action)
    _require_read(manifest, actor, ('source_company', 'source_warehouse', 'destination_company',
        'destination_warehouse', 'logistics_route', 'lines', 'state'))
    _inputs(actor, manifest.source_warehouse, unit.item_code, unit.stock_uom, unit.batch_no, unit)
    if actor.get('native'):
        return None  # Validated native sources keep their normal ERP stock utility.
    return _quantity_reader(manifest.source_company, manifest.source_warehouse,
                            unit.item_code, unit.stock_uom, unit.batch_no, unit)
