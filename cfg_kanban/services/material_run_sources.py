"""Released ERP material scope is authoritative; scan location is not a source override."""
import frappe


def component_scope(order, item_code, operation, job=None):
    """Resolve an exact operation component; never use the Master's general source."""
    if job and (job.work_order != order.name or job.operation != operation or job.docstatus == 2):
        frappe.throw('Material Run Job Card / Work Order / operation identity does not match')
    use_job = bool(job and order.transfer_material_against == 'Job Card' and job.get('items'))
    candidates = [row for row in (job.get('items') if use_job else order.required_items)
                  if row.item_code == item_code and (not row.get('operation') or row.operation == operation)]
    exact = [row for row in candidates if row.get('operation') == operation]
    candidates = exact or candidates
    # A blank native operation can be shared only when its BOM has one exact operation
    # for this Item. Never guess a component belonging to another operation.
    if candidates and not exact and not use_job:
        bom = frappe.get_doc('BOM', order.bom_no)
        operations = {row.get('operation') or '' for row in bom.items if row.item_code == item_code}
        if operations != {operation}:
            frappe.throw(f'Component {item_code} / {operation} has no unambiguous released ERP operation scope')
    sources = {(row.source_warehouse, row.get('stock_uom') or row.get('uom')) for row in candidates}
    if len(sources) != 1 or not next(iter(sources), (None,))[0]:
        frappe.throw(f'Component {item_code} / {operation} has missing or ambiguous ERP Source Warehouse in Work Order {order.name}')
    source, uom = next(iter(sources))
    return dict(item_code=item_code, operation=operation, source_warehouse=source, stock_uom=uom,
                component_rows=sorted(str(row.get('name') or '') for row in candidates), scope='Job Card' if use_job else 'Work Order')


def execution_source(execution, rule, lock=False):
    job = frappe.get_doc('Job Card', execution.job_card)
    order = frappe.get_doc('Work Order', job.work_order)
    if not order.skip_transfer:
        return None
    if rule.get('operation') != execution.operation:
        frappe.throw(f'Material Run rule for {rule.item_code} belongs to another operation')
    if lock:
        order = frappe.get_doc('Work Order', order.name, for_update=True)
        job = frappe.get_doc('Job Card', execution.job_card, for_update=True)
        # Parent locks alone do not make child reads current under repeatable-read.
        # Rebuild child Documents so metadata and linked-permission checks remain valid.
        order.set('required_items', frappe.db.sql(
            'select * from `tabWork Order Item` where parent=%s order by name for update',
            order.name, as_dict=True))
        if order.transfer_material_against == 'Job Card':
            job.set('items', frappe.db.sql(
                'select * from `tabJob Card Item` where parent=%s order by name for update',
                job.name, as_dict=True))
    cycle_order = frappe.db.get_value('CFG Kanban Cycle', execution.kanban_cycle, 'work_order')
    company = frappe.db.get_value('CFG Kanban Master', execution.kanban_master, 'company')
    if order.docstatus != 1 or cycle_order != order.name or company != order.company:
        frappe.throw('Material Run requires its exact submitted Company-scoped Work Order')
    if not order.skip_transfer:
        return None
    scope = component_scope(order, rule.item_code, execution.operation, job)
    if scope['stock_uom'] != rule.stock_uom:
        frappe.throw(f'Component {rule.item_code} / {execution.operation}: ERP UOM {scope["stock_uom"]} differs from Material Run UOM {rule.stock_uom}')
    return scope


def validate_scan_source(execution, rule, unit=None, lock=False):
    scope = execution_source(execution, rule, lock=lock)
    if not scope:
        return None
    expected = scope['source_warehouse']
    actual = unit.current_warehouse if unit else None
    if rule.scan_warehouse != expected or (unit and actual != expected):
        frappe.throw(f'Component {rule.item_code} / operation {execution.operation}: released ERP Source Warehouse is {expected}; '
                     f'Material Run Scan Warehouse is {rule.scan_warehouse or "not configured"}; '
                     f'tag inventory Warehouse is {actual or "not scanned"}. No material use was accepted. '
                     'Correct the setup or complete the real ERP stock transfer and tag genealogy workflow before scanning. '
                     'Changing a scanner location does not move ERP stock.')
    return scope


def validate_release(order, master):
    if not order.skip_transfer:
        return
    for rule in master.material_flow_rules:
        if rule.get('material_run_tracking_mode') != 'Source Tag Quantity':
            continue
        try:
            scope = component_scope(order, rule.item_code, rule.operation)
            if rule.material_run_scan_warehouse != scope['source_warehouse']:
                frappe.throw(f'Component {rule.item_code} / operation {rule.operation}: ERP Source Warehouse is '
                             f'{scope["source_warehouse"]}; Material Run Scan Warehouse is {rule.material_run_scan_warehouse or "not configured"}. '
                             'Align the scan source before releasing this Work Order; a scan location is not an ERP stock movement.')
        except frappe.ValidationError:
            from cfg_kanban.services.hidden_items import get_hidden_item_policy
            policy = get_hidden_item_policy()
            if not policy['can_view'] and rule.item_code in policy['items']:
                frappe.throw('A restricted production component has an invalid Material Run source. Ask an authorised material controller to align its released ERP and scan warehouses.')
            raise


def validate_recorded_source(execution, rule, draw, unit, lock=False):
    scope = validate_scan_source(execution, rule, unit, lock=lock)
    if scope and draw.source_warehouse != scope['source_warehouse']:
        frappe.throw(f'Original Material Draw {draw.name} records {draw.source_warehouse}; released component {draw.item_code} / {execution.operation} requires {scope["source_warehouse"]}. Recover the original evidence before recording more use.')
