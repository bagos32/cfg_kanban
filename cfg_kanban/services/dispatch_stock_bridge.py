"""Exact Dispatch Plan reservation inputs, not a general Item/stock read API.

Native HTTP identity/permissions are never elevated. The existing reservation
owns all locks, mutations and audit. This adapter authorizes a quantity-only ERP
read; it cannot post ERP documents, return valuation or accept another source.
"""
import frappe
from frappe.utils import cint, flt, get_datetime, getdate, now_datetime

from cfg_kanban.services import permission_bridge_model as roles

PLAN = 'CFG Kanban Dispatch Plan'
BRIDGE = 'CFG Kanban Permission Bridge'
HU = 'CFG Kanban Handling Unit'


def _deny(message):
    raise frappe.PermissionError(message)


def _require_read(doc, actor, fields=(), permission_meta=None, permission_doc=None):
    meta = permission_meta or frappe.get_meta(doc.doctype)
    allowed = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(actor['session'].terminal_user).get('Company', []), meta.name)
    if allowed and actor['company'] not in allowed:
        _deny('Dispatch reservation Company is outside the terminal user permissions')
    permission_doc = permission_doc or doc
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


def reader(setup_name, plan, line, unit, operator, session, batch_no=None):
    """Called only inside the locked, start-authorized reservation endpoints."""
    setup = frappe.get_doc(BRIDGE, setup_name)
    if (not setup.enabled or not setup.get('allow_dispatch_reservations')
            or not plan.company or setup.company != plan.company):
        _deny('Enable the Dispatch Stock Reservation bridge for this Company')
    if (not operator.active or not operator.employee or not operator.get('can_start')
            or operator.employee != session.employee or operator.name != session.operator_profile
            or session.get('development_proxy') or not session.active
            or not session.expires_on or get_datetime(session.expires_on) <= now_datetime()
            or session.terminal_user != frappe.session.user
            or frappe.db.get_value('Employee', operator.employee, 'status') != 'Active'):
        _deny('Dispatch reservation requires the current active operator identity and Start permission')
    from cfg_kanban.services import dispatch_planning as planning
    planning._assert_plan_authorized(plan, operator)
    if not any(row.name == line.name and row.item_code == line.item_code
               and row.stock_uom == line.stock_uom for row in plan.lines):
        _deny('The reservation line is outside this Dispatch Plan')
    if unit and (unit.inventory_company != plan.company or unit.current_warehouse != plan.source_warehouse
                 or unit.item_code != line.item_code or unit.stock_uom != line.stock_uom
                 or (line.batch_no and unit.batch_no != line.batch_no)):
        _deny('The Stock Tag is outside this Plan Company, source, Item, UOM or Batch')
    if not unit and line.batch_no and (batch_no or line.batch_no) != line.batch_no:
        _deny('The reservation Batch is outside this Dispatch Plan line')
    company = frappe.get_doc('Company', plan.company)
    warehouse = frappe.get_doc('Warehouse', plan.source_warehouse)
    if warehouse.company != plan.company or warehouse.is_group or warehouse.disabled:
        _deny('Dispatch reservation source must be an enabled leaf Warehouse in the Plan Company')
    context = dict(company=plan.company, responsibility=plan.dispatch_responsibility,
                   operation=None, workstation=None)
    assignments = operator.get('erp_bridge_roles') or []
    active = {row.get('erp_role') for row in assignments if row.get('erp_role')
              and not frappe.get_doc('Role', row.get('erp_role')).disabled}
    selected = roles.selected_roles(assignments, context, active, getdate())
    if not selected:
        _deny('No current mirrored ERP Role covers this Dispatch reservation Company/responsibility')
    executor = frappe.get_doc('User', setup.execution_user)
    if (not executor.enabled or executor.user_type != 'System User'
            or executor.name in ('Administrator', 'Guest', session.terminal_user)):
        _deny('The private Dispatch reservation execution user is unavailable')
    actor = dict(company=plan.company, session=session, executor=executor.name,
                 roles=sorted(set(selected) | (set(frappe.get_roles(session.terminal_user)) & {'All', 'Desk User'})))
    _require_read(plan, actor, ('company', 'source_warehouse', 'dispatch_responsibility', 'state', 'lines'))
    _require_read(line, actor, ('item_code', 'stock_uom', 'batch_no', 'requested_qty'), frappe.get_meta(PLAN), plan)
    _require_read(company, actor)
    _require_read(warehouse, actor, ('company',))
    item = frappe.get_doc('Item', line.item_code)
    _require_read(item, actor, ('is_stock_item', 'stock_uom', 'has_serial_no', 'has_batch_no'))
    if item.stock_uom != line.stock_uom:
        _deny('The Item Stock UOM changed; review this Dispatch Plan before reserving')
    batch = unit.batch_no if unit else batch_no
    if batch:
        batch_doc = frappe.get_doc('Batch', batch)
        if batch_doc.item != line.item_code:
            _deny('The reservation Batch does not belong to this Plan Item')
        _require_read(batch_doc, actor, ('item',))
    if unit:
        _require_read(unit, actor, ('item_code', 'inventory_company', 'current_warehouse', 'batch_no',
            'stock_uom', 'current_qty', 'reserved_qty', 'available_qty', 'quality_state', 'identity_state'))
    else:
        # Untagged reservations retain their existing locking ERP/bundle balance
        # reader, but receive the same current mirror permission gates.
        return None
    bound = (unit.name, unit.item_code, unit.batch_no or '', unit.stock_uom,
             unit.inventory_company, unit.current_warehouse)

    def balance(current_unit, current_warehouse):
        if ((current_unit.name, current_unit.item_code, current_unit.batch_no or '', current_unit.stock_uom,
             current_unit.inventory_company, current_unit.current_warehouse) != bound
                or current_warehouse != plan.source_warehouse):
            _deny('The ERP quantity read is outside this exact Dispatch reservation')
        moment = now_datetime()
        if batch:
            from erpnext.stock.doctype.batch.batch import get_batch_qty
            return flt(get_batch_qty(batch_no=batch, warehouse=current_warehouse, item_code=line.item_code,
                                    posting_date=moment.date(), for_stock_levels=True))
        # ERPNext v15 get_stock_balance uses this same ledger reader. Select
        # only its quantity result; no public utility permission bypass, raw
        # stock endpoint, valuation, set_user or permission hook is introduced.
        from erpnext.stock.stock_ledger import get_previous_sle
        entry = get_previous_sle(dict(item_code=line.item_code, warehouse=current_warehouse,
            posting_date=moment.date(), posting_time=moment.time()), for_update=True)
        return flt(entry.get('qty_after_transaction')) if entry else 0.0

    return balance
