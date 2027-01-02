"""Read-only station follow-ups, separate from execution/dispatch and output KPIs.

Both Floor and paired TVs supply a native, authority-bound reader. No operator
API, stock eligibility function, queue maintenance, reservation or posting runs.
"""
import frappe
from frappe.utils import flt
from cfg_kanban.services.display_read_access import readable_rows

VIEWS = ('Station Display', 'Plant Queue', 'Supervisor Sequence Control')
EPS = 0.000001


def snapshot(profile, stations, user):
    def read(doctype, fields, filters, **kwargs):
        return readable_rows(doctype, fields=fields, filters=filters, user=user,
                             limit_page_length=1001, **kwargs)
    return project(profile, stations, read)


def project(profile, stations, reader):
    """Return pending next actions without creating synthetic Process Executions."""
    result = {station: [] for station in stations}
    if profile.view_type not in VIEWS or profile.get('show_output_followups') == 0:
        return result
    company = {'company': profile.company} if profile.company else {}

    def read(doctype, fields, filters, parent=None):
        rows = reader(doctype, fields, filters, **({'parent_doctype': parent} if parent else {}))
        if len(rows) >= 1000:
            frappe.throw('Workstation follow-up scope is too large; narrow the Dashboard Profile')
        return {r.name: r for r in rows}

    masters = read('CFG Kanban Master', ['name', 'company', 'control_type', 'item_code', 'stock_uom',
        'enable_station_output_declarations', 'output_packing_workstation'],
        dict(company, control_type=['in', ['Production']]))
    production = {n: m for n, m in masters.items() if m.control_type == 'Production'}
    enabled = [n for n, m in production.items() if m.enable_station_output_declarations]
    if not production:
        return result
    cycle_fields = ['name', 'company', 'kanban_master', 'work_order', 'item_code', 'status',
                    'source_warehouse', 'destination_warehouse', 'sales_order']
    cycles = read('CFG Kanban Cycle', cycle_fields, dict(company,
        kanban_master=['in', enabled], status=['not in', ['Completed', 'Cancelled']])) if enabled else {}
    declaration_fields = ['name', 'company', 'kanban_master', 'kanban_cycle', 'work_order', 'workstation',
                          'item_code', 'stock_uom', 'warehouse', 'qty', 'status', 'stock_entry', 'tag_code', 'container_code']
    declarations = read('CFG Kanban Output Declaration', declaration_fields, dict(company,
        kanban_master=['in', list(production)], workstation=['in', stations],
        status=['in', ['Declared', 'Bound to Draft']])) if production else {}
    order_names = {r.work_order for r in cycles.values()} | {r.work_order for r in declarations.values()}
    orders = read('Work Order', ['name', 'company', 'production_item', 'qty', 'produced_qty', 'status',
        'docstatus', 'cfg_kanban_cycle'], {'name': ['in', sorted(n for n in order_names if n)], 'docstatus': 1}) if any(order_names) else {}
    if orders:
        # Read all authorized declarations for these WOs, not only the displayed
        # station: otherwise another station's bundle could be offered twice.
        declarations.update(read('CFG Kanban Output Declaration', declaration_fields,
            {'work_order': ['in', list(orders)], 'status': ['in', ['Declared', 'Bound to Draft', 'Posted']]}))
        owners = {r.cfg_kanban_cycle for r in orders.values() if r.cfg_kanban_cycle}
        cycles.update(read('CFG Kanban Cycle', cycle_fields, {'name': ['in', sorted(owners)]}))
    items = read('Item', ['name', 'item_name', 'item_group', 'stock_uom'],
        {'name': ['in', sorted({r.production_item for r in orders.values()})]}) if orders else {}
    sales = {}
    if profile.customer or profile.production_line:
        names = {r.sales_order for r in cycles.values() if r.sales_order}
        if names:
            sales = read('Sales Order', ['name', 'customer', 'cfg_production_line'], {'name': ['in', sorted(names)]})

    def scoped(cycle, master, item, owner_company, warehouses=()):
        if not cycle or not master or not item or cycle.status == 'Cancelled':
            return False
        if owner_company != master.company or owner_company != cycle.company or master.item_code != item.name or cycle.item_code != item.name:
            return False
        if profile.company and owner_company != profile.company:
            return False
        if profile.item_group and item.item_group != profile.item_group:
            return False
        if profile.warehouse and profile.warehouse not in (cycle.source_warehouse, cycle.destination_warehouse, *warehouses):
            return False
        order = sales.get(cycle.sales_order)
        if profile.customer and (not order or order.customer != profile.customer):
            return False
        if profile.production_line and (not order or order.cfg_production_line != profile.production_line):
            return False
        return True

    def add(station, key, stage, action, qty, uom, item, owner_company, reference, work_order='', tag='', tone='warning', **extra):
        result.setdefault(station, []).append(dict(name=key, kind='followup', status=stage, next_action=action,
            qty=qty, stock_uom=uom, item_code=item.name, item_name=item.item_name, company=owner_company,
            reference=reference, work_order=work_order, tag_code=tag, tone=tone, workstation=station, **extra))

    entries = {r.stock_entry for r in declarations.values() if r.stock_entry}
    entries = read('Stock Entry', ['name', 'company', 'docstatus', 'purpose', 'work_order'],
        {'name': ['in', sorted(entries)]}) if entries else {}
    if orders:
        operation_fields = ['name', 'parent', 'idx', 'operation']
        if frappe.get_meta('Work Order Operation').has_field('sequence_id'):
            operation_fields.append('sequence_id')
        operations = read('Work Order Operation', operation_fields, {'parent': ['in', list(orders)]}, 'Work Order')
        job_fields = ['name', 'work_order', 'operation', 'workstation', 'total_completed_qty']
        has_id = frappe.get_meta('Job Card').has_field('operation_id')
        if has_id:
            job_fields.append('operation_id')
        jobs = read('Job Card', job_fields, {'work_order': ['in', list(orders)], 'docstatus': ['<', 2]})
        for order in orders.values():
            cycle = cycles.get(order.cfg_kanban_cycle)
            master = production.get(cycle.kanban_master) if cycle else None
            item = items.get(order.production_item)
            if not scoped(cycle, master, item, order.company) or master.item_code != order.production_item or master.stock_uom != item.stock_uom:
                continue
            route = sorted((r for r in operations.values() if r.parent == order.name), key=lambda r: (r.get('sequence_id') or r.idx, r.idx))
            declared = [r for r in declarations.values() if r.work_order == order.name and r.company == order.company]
            final = route[-1] if route else None
            repeated = final and sum(r.operation == final.operation for r in route) > 1
            candidates = [r for r in jobs.values() if r.work_order == order.name and final and r.operation == final.operation]
            verified = bool(final) and not (repeated and any(not r.get('operation_id') for r in candidates))
            final_jobs = [r for r in candidates if not r.get('operation_id') or r.operation_id == final.name] if verified else []
            destination = master.output_packing_workstation
            local_stations = [destination] if destination in stations else ([] if destination else
                sorted({r.workstation for r in final_jobs} & set(stations)))
            pending = sum(flt(r.qty) for r in declared if r.status in ('Declared', 'Bound to Draft'))
            posted = sum(flt(r.qty) for r in declared if r.status == 'Posted')
            total = sum(max(0, flt(r.total_completed_qty)) for r in final_jobs)
            for station in local_stations:
                if not verified:
                    add(station, 'scope:'+order.name, 'Output evidence unavailable', 'Review the exact final Work Order operation',
                        None, master.stock_uom, item, order.company, order.name, order.name, tone='error')
                    continue
                local = total if destination else sum(max(0, flt(r.total_completed_qty)) for r in final_jobs if r.workstation == station)
                taken = sum(flt(r.qty) for r in declared if r.workstation == station)
                available = max(0, min(total-flt(order.produced_qty)-pending,
                    local-taken-max(0, flt(order.produced_qty)-posted), flt(order.qty)-flt(order.produced_qty)-pending))
                if master.enable_station_output_declarations and available > EPS and order.status not in ('Completed', 'Closed', 'Stopped') and cycle.status != 'Completed':
                    add(station, 'bundle:'+order.name, 'Waiting to bundle / tag', 'Scan the Workstation Queue Card → Bundle / Tag Finished Output',
                        available, master.stock_uom, item, order.company, order.name, order.name,
                        reported_qty=total,received_qty=flt(order.produced_qty),pending_declared_qty=pending)
            for declaration in declared:
                if declaration.workstation not in stations or declaration.status == 'Posted':
                    continue
                entry = entries.get(declaration.stock_entry)
                stage, action, tone = 'Waiting for Manufacture receipt', 'Prepare the exact source Manufacture receipt', 'warning'
                if declaration.stock_entry:
                    valid = entry and entry.company == order.company and entry.work_order == order.name and entry.purpose == 'Manufacture'
                    if not valid or entry.docstatus == 2:
                        stage, action, tone = 'Receipt evidence needs review', 'Review the original receipt and declaration', 'error'
                    elif entry.docstatus == 0:
                        stage, action = 'Manufacture Draft awaiting submission', 'Review / submit the exact Manufacture Draft'
                    else:
                        stage, action, tone = 'Receipt feedback pending', 'Review Kanban feedback for the submitted Manufacture; do not post again', 'error'
                add(declaration.workstation, declaration.name, stage, action, flt(declaration.qty), master.stock_uom,
                    item, order.company, declaration.name + (' · '+declaration.stock_entry if declaration.stock_entry else ''),
                    order.name, declaration.tag_code or declaration.container_code, tone)

    for rows in result.values():
        rows.sort(key=lambda r: ({'error': 0, 'warning': 1, 'info': 2}.get(r['tone'], 9), r['name']))
    return result
