"""Read-only Sales Order Item provider shared by Desk and paired displays.

Only explicit ERP/CFG relationships contribute posted production. No queue,
reservation, stock or document mutation occurs here. SQL remains native scoped Read.
"""
import datetime as dt
import hashlib
import json
import math
import time

import frappe
from frappe.utils import getdate, now_datetime, today
from frappe.model import get_permitted_fields
from cfg_kanban.services.display_read_access import readable_rows

class QueueScopeTooLarge(frappe.ValidationError):
    pass


VIEW = 'Sales Order Delivery Queue'
MODE = 'sales_order_delivery'
MAX_ORDERS = 1000
MAX_LINES = 5000
COLUMNS = {
    'sales_order': ('Sales Order', 'text'), 'customer': ('Customer', 'text'),
    'item': ('Item', 'text'), 'delivery_date': ('Delivery Date', 'date'),
    'ordered_qty': ('Ordered', 'quantity'), 'delivered_qty': ('Delivered', 'quantity'),
    'outstanding_qty': ('Outstanding', 'quantity'), 'uom': ('UOM', 'text'),
    'delivery_progress': ('Delivered %', 'percent'), 'production_progress': ('Posted Production %', 'percent'),
    'work_orders': ('Linked Work Orders', 'text'), 'supply': ('Production / Dispatch Supply', 'supply'),
    'in_making_qty': ('In Production', 'quantity'), 'ready_qty': ('Allocated Ready', 'quantity'), 'warehouse': ('Warehouse', 'text'),
    'order_status': ('Order Status', 'text'),
}
DEFAULT_COLUMNS = [('sales_order', 12), ('customer', 18), ('item', 20), ('delivery_date', 12),
                   ('ordered_qty', 8), ('delivered_qty', 8), ('outstanding_qty', 10), ('supply', 16)]
ORDER_FIELDS = ['name', 'company', 'customer', 'customer_name', 'delivery_date', 'status', 'docstatus', 'skip_delivery_note', 'cfg_production_line']
LINE_FIELDS = ['name', 'parent', 'parenttype', 'parentfield', 'idx', 'item_code', 'item_name', 'item_group',
               'delivery_date', 'qty', 'delivered_qty', 'stock_qty', 'conversion_factor', 'uom', 'stock_uom',
               'warehouse', 'is_stock_item', 'delivered_by_supplier']
CYCLE_FIELDS = ['name', 'company', 'sales_order', 'sales_order_item_row', 'production_policy',
                'work_order', 'item_code', 'stock_uom', 'status']
WO_FIELDS = ['name', 'company', 'docstatus', 'status', 'sales_order', 'sales_order_item',
             'production_item', 'qty', 'produced_qty', 'stock_uom', 'cfg_kanban_cycle']


def integer(value, default, low, high, label):
    try:
        result = int(default if value in (None, '') else value)
        if float(value if value not in (None, '') else default) != result:
            raise ValueError()
    except (TypeError, ValueError, OverflowError):
        frappe.throw(label + ' must be a whole number')
    if not low <= result <= high:
        frappe.throw(f'{label} must be between {low} and {high}')
    return result


def columns(profile):
    rows = profile.get('delivery_columns') or [dict(column=COLUMNS[k][0], width_weight=w, enabled=1) for k, w in DEFAULT_COLUMNS]
    enabled, seen = [], set()
    for row in rows:
        value = row.get('column')
        key = value if value in COLUMNS else next((k for k,v in COLUMNS.items() if v[0] == value), None)
        if key not in COLUMNS or key in seen:
            frappe.throw('Choose unique supported Sales Order Queue columns')
        seen.add(key)
        weight = integer(row.get('width_weight'), 10, 1, 100, 'Column width weight')
        if row.get('enabled'):
            label, kind = COLUMNS[key]
            enabled.append(dict(key=key, label=label, kind=kind, weight=weight))
    if not 1 <= len(enabled) <= 10:
        frappe.throw('Enable between 1 and 10 Sales Order Queue columns')
    return enabled


def configuration(profile):
    if not profile.company:
        frappe.throw('Sales Order Delivery Queue requires a Company')
    result = dict(horizon=integer(profile.get('delivery_horizon_days'), 14, 0, 365, 'Delivery horizon'),
        page_rows=integer(profile.get('delivery_page_rows'), 8, 1, 15, 'Rows per page'),
        max_rows=integer(profile.get('delivery_max_rows'), 200, 10, 500, 'Maximum queue lines'),
        group=profile.get('delivery_group_by') or 'Delivery Date',
        sort=profile.get('delivery_sort_by') or 'Delivery Date',
        direction=profile.get('delivery_sort_direction') or 'Ascending', columns=columns(profile))
    if result['group'] not in ('Delivery Date', 'Customer', 'None') or result['sort'] not in ('Delivery Date', 'Customer', 'Sales Order') or result['direction'] not in ('Ascending', 'Descending'):
        frappe.throw('Choose a supported Sales Order Queue grouping and sort')
    return result


def _fields(doctype, fields, user, parent=None):
    allowed = set(get_permitted_fields(doctype, user=user, parenttype=parent, permission_type='read', ignore_virtual=True))
    if not set(fields).issubset(allowed):
        frappe.throw('The profile reader cannot read required Sales Order Queue fields', frappe.PermissionError)


def _read(doctype, fields, filters, user, dependencies, limit, parent=None, or_filters=None):
    _fields(doctype, fields, user, parent)
    rows = readable_rows(doctype, fields=fields, filters=filters, user=user,
        limit_page_length=limit + 1, parent_doctype=parent, or_filters=or_filters, distinct=doctype == 'Sales Order')
    if len(rows) > limit:
        frappe.throw('Sales Order Queue scope is too large; narrow its Customer, Warehouse, Item Group or horizon', QueueScopeTooLarge)
    dependencies.append(dict(doctype=doctype, fields=fields, names=[r.name for r in rows], parent=parent))
    return rows


def validate_scope(profile, user):
    configuration(profile)
    for doctype, name in [('Company', profile.company), ('Customer', profile.customer),
                           ('Item Group', profile.item_group), ('Warehouse', profile.warehouse)]:
        if name and not readable_rows(doctype, user=user, fields=['name'], filters={'name': name}, limit_page_length=1):
            frappe.throw('Sales Order Queue profile scope is not readable', frappe.PermissionError)
    if profile.warehouse and frappe.db.get_value('Warehouse', profile.warehouse, 'company') != profile.company:
        frappe.throw('Sales Order Queue Warehouse must belong to its Company')


def _number(value):
    try:
        value = float(value or 0)
    except (ValueError, TypeError, OverflowError):
        frappe.throw('Invalid Sales Order delivery quantity')
    if not math.isfinite(value):
        frappe.throw('Invalid Sales Order delivery quantity')
    return value


def _production(profile, orders, user, dependencies):
    cycles = _read('CFG Kanban Cycle', CYCLE_FIELDS,
        {'company': profile.company, 'sales_order': ['in', list(orders)], 'status': ['!=', 'Cancelled']}, user, dependencies, 2000)
    cycle_map = {r.name: r for r in cycles}
    # Query direct ERP order-line links and CFG cycle links separately, then dedup.
    direct = _read('Work Order', WO_FIELDS, {'company': profile.company, 'docstatus': 1,
        'sales_order': ['in', list(orders)]}, user, dependencies, 2000)
    linked = _read('Work Order', WO_FIELDS, {'company': profile.company, 'docstatus': 1,
        'name': ['in', [r.work_order for r in cycles if r.work_order] or ['__none__']]}, user, dependencies, 2000)
    result = {}
    for row in {r.name: r for r in direct + linked}.values():
        order, line = row.sales_order, row.sales_order_item
        cycle = cycle_map.get(row.cfg_kanban_cycle)
        if cycle and order and line and (order,line)!=(cycle.sales_order,cycle.sales_order_item_row):
            continue
        if cycle and cycle.production_policy != 'Customer Make-to-Order':
            continue
        if not (order and line):
            if not cycle or cycle.production_policy != 'Customer Make-to-Order' or cycle.work_order != row.name:
                continue
            order, line = cycle.sales_order, cycle.sales_order_item_row
        if order in orders and line:
            result.setdefault((order, line, row.production_item, row.stock_uom), []).append(row)
    controlled = {(r.sales_order, r.sales_order_item_row) for r in cycles if r.sales_order_item_row}
    mto = {(r.sales_order, r.sales_order_item_row) for r in cycles if r.sales_order_item_row and r.production_policy == 'Customer Make-to-Order'}
    return result, controlled, mto


def _build(profile, user, config, day):
    dependencies, warnings = [], []
    cutoff = day + dt.timedelta(days=config['horizon'])
    filters = [['Sales Order', 'company', '=', profile.company], ['Sales Order', 'docstatus', '=', 1],
        ['Sales Order', 'skip_delivery_note', '=', 0], ['Sales Order', 'status', 'not in', ['Closed', 'Cancelled']]]
    if not profile.get('delivery_include_fully_delivered'):
        filters.append(['Sales Order', 'status', 'not in', ['Completed', 'To Bill']])
    if not profile.get('delivery_include_on_hold'):
        filters.append(['Sales Order', 'status', '!=', 'On Hold'])
    for field in ('customer', 'cfg_production_line'):
        value = profile.customer if field == 'customer' else profile.production_line
        if value:
            filters.append(['Sales Order', field, '=', value])
    if profile.warehouse:
        filters.append(['Sales Order Item', 'warehouse', '=', profile.warehouse])
    if profile.item_group:
        filters.append(['Sales Order Item', 'item_group', '=', profile.item_group])
    parents = _read('Sales Order', ORDER_FIELDS, filters, user, dependencies, MAX_ORDERS,
        or_filters=[['Sales Order Item', 'delivery_date', '<=', str(cutoff)], ['Sales Order Item', 'delivery_date', 'is', 'not set']])
    orders = {r.name: r for r in parents}
    items = _read('Sales Order Item', LINE_FIELDS,
        {'parent': ['in', list(orders) or ['__none__']], 'parenttype': 'Sales Order', 'parentfield': 'items'},
        user, dependencies, MAX_LINES, parent='Sales Order') if orders else []
    eligible = []
    for item in items:
        order = orders.get(item.parent)
        if not order or item.parenttype != 'Sales Order' or item.parentfield != 'items' or item.delivered_by_supplier:
            continue
        qty, delivered, factor = _number(item.qty), _number(item.delivered_qty), _number(item.conversion_factor)
        if qty <= 0:
            continue
        if factor <= 0 or not item.stock_uom or not item.uom:
            frappe.throw('Sales Order Queue needs a valid UOM conversion on every delivery line')
        remaining = max(0, qty - delivered)
        if not profile.get('delivery_include_fully_delivered') and remaining <= 0.000001:
            continue
        if profile.warehouse and item.warehouse != profile.warehouse or profile.item_group and item.item_group != profile.item_group:
            continue
        date = getdate(item.delivery_date or order.delivery_date) if item.delivery_date or order.delivery_date else None
        if date and (date > cutoff or date < day and not profile.get('delivery_include_overdue')):
            continue
        eligible.append((item, order, qty, delivered, factor, remaining, date))
    production, controlled, mto, production_denied = {}, set(), set(), False
    needs_production = profile.get('delivery_show_production') and any(c['key'] in ('production_progress', 'work_orders', 'supply', 'in_making_qty') for c in config['columns'])
    if eligible and (needs_production or profile.get('delivery_kanban_only')):
        try:
            production, controlled, mto = _production(profile, orders, user, dependencies)
        except (frappe.PermissionError, QueueScopeTooLarge):
            if profile.get('delivery_kanban_only'):
                raise
            production_denied = True
            warnings.append('Linked production is unavailable within this reader’s permissions or bounded scope.')
    rows = []
    for item, order, qty, delivered, factor, remaining, date in eligible:
        if profile.get('delivery_kanban_only') and (order.name, item.name) not in controlled:
            continue
        linked = production.get((order.name, item.name, item.item_code, item.stock_uom), [])
        produced = sum(max(0, _number(wo.produced_qty)) for wo in linked)
        in_making = sum(max(0, _number(wo.qty) - _number(wo.produced_qty)) for wo in linked if wo.status == 'In Process')
        planned = sum(max(0, _number(wo.qty) - _number(wo.produced_qty)) for wo in linked if wo.status in ('Submitted', 'Not Started'))
        band = 'Delivered' if remaining <= 0.000001 else 'Missing Date' if not date else 'Overdue' if date < day else 'Due Today' if date == day else 'Due Tomorrow' if date == day + dt.timedelta(days=1) else 'Upcoming'
        rows.append(dict(name=item.name, sales_order=order.name, customer=order.customer_name or order.customer, item_code=item.item_code,
            item_name=item.item_name, item=item.item_code + (' · ' + item.item_name if item.item_name != item.item_code else ''),
            delivery_date=str(date) if date else '', date_source='Item' if item.delivery_date else 'Order fallback' if date else 'Missing',
            due_band=band, ordered_qty=qty, delivered_qty=delivered, outstanding_qty=remaining,
            uom=item.uom, stock_uom=item.stock_uom, conversion_factor=factor, stock_outstanding_qty=remaining * factor,
            delivery_progress=max(0, min(100, delivered / qty * 100)),
            production_progress=round(min(100, produced / (qty * factor) * 100), 2) if linked else None,
            production_state='Not shown' if not needs_production else 'Not permitted' if production_denied else 'Posted receipts only' if linked else 'No linked production',
            supply_mode='Make to Order' if linked or (order.name,item.name) in mto else 'Unknown' if production_denied else 'Stock Fulfilment', in_making_qty=in_making/factor if linked or (order.name,item.name) in mto else None,
            posted_qty=produced/factor if linked or (order.name,item.name) in mto else None, planned_production_qty=planned/factor if linked or (order.name,item.name) in mto else None, ready_qty=None, unallocated_qty=None,
            work_orders=', '.join(sorted(wo.name for wo in linked)), warehouse=item.warehouse or '', order_status=order.status, idx=item.idx))
    if rows and any(c['key'] in ('supply', 'ready_qty') for c in config['columns']):
        from cfg_kanban.services.sales_queue_supply import enrich
        enrich(rows, profile, user, dependencies, warnings, day, _read, item_lines=items)
    sort_keys = {'Delivery Date': lambda r: (r['delivery_date'] or '9999-12-31', r['sales_order'], r['idx']),
                 'Customer': lambda r: (r['customer'], r['delivery_date'] or '9999-12-31', r['sales_order'], r['idx']),
                 'Sales Order': lambda r: (r['sales_order'], r['idx'])}
    rows.sort(key=sort_keys[config['sort']], reverse=config['direction'] == 'Descending')
    if config['group'] != 'None':
        key = 'delivery_date' if config['group'] == 'Delivery Date' else 'customer'
        rows.sort(key=lambda r: r[key] or '9999-12-31', reverse=config['direction'] == 'Descending')
    counts = {band: sum(r['due_band'] == band for r in rows) for band in ('Overdue', 'Due Today', 'Due Tomorrow', 'Upcoming', 'Missing Date', 'Delivered')}
    counts['On Hold'] = sum(r['order_status'] == 'On Hold' for r in rows)
    if len(rows) > config['max_rows']:
        warnings.append(f"Showing the first {config['max_rows']} of {len(rows)} matching lines; narrow the profile to see the rest.")
    return dict(rows=rows[:config['max_rows']], total_matching=len(rows), statistics=counts,
                dependencies=dependencies, warnings=warnings, created=time.time(), updated_at=str(now_datetime()))


def _revalidate(cached, profile, user):
    parents = next((set(d['names']) for d in cached['dependencies'] if d['doctype'] == 'Sales Order'), set())
    for scope in cached['dependencies']:
        _fields(scope['doctype'], scope['fields'], user, scope['parent'])
        if not scope['names']:
            continue
        filters = {'name': ['in', scope['names']]}
        if scope['doctype'] in ('Sales Order', 'CFG Kanban Cycle', 'Work Order'):
            filters['company'] = profile.company
        if scope['doctype'] == 'Sales Order Item':
            filters.update(parent=['in', list(parents)], parenttype='Sales Order', parentfield='items')
        rows = readable_rows(scope['doctype'], fields=['name'], filters=filters, user=user,
                             limit_page_length=len(scope['names']) + 1, parent_doctype=scope['parent'])
        if {r.name for r in rows} != set(scope['names']):
            frappe.throw('Sales Order Queue source access changed; review the profile reader', frappe.PermissionError)


def snapshot(profile, user):
    validate_scope(profile, user)
    config, day = configuration(profile), getdate(today())
    basis = json.dumps(dict(site=frappe.local.site, company=profile.company, user=user,
        profile=profile.as_dict(), day=str(day), version=1), sort_keys=True, default=str)
    key = 'cfg-sales-delivery:'+hashlib.sha256(basis.encode()).hexdigest()
    cached = frappe.cache.get_value(key, expires=True)
    if not cached:
        with frappe.cache.lock(frappe.cache.make_key(key + ':build'), timeout=15, blocking_timeout=2):
            cached = frappe.cache.get_value(key, expires=True)
            if not cached:
                cached = _build(profile, user, config, day)
                frappe.cache.set_value(key, cached, expires_in_sec=30)
    _revalidate(cached, profile, user)
    return dict(mode=MODE, stations=[], rows=cached['rows'], columns=config['columns'], statistics=cached['statistics'],
        total_matching=cached['total_matching'], warnings=cached['warnings'], updated_at=cached['updated_at'],
        data_age_seconds=max(0,time.time()-cached['created']), group_by=config['group'], today=str(day),
        profile=dict(title=profile.profile_name, profile_name=profile.profile_name, view_type=VIEW, access_mode='Read Only',
            refresh_seconds=max(10,int(profile.refresh_interval_seconds or 30)), refresh_interval_seconds=max(10,int(profile.refresh_interval_seconds or 30)),
            show_statistics=bool(profile.show_statistics), page_rows=config['page_rows'], can_control_dispatch=False))
