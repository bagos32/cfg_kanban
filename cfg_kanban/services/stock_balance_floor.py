"""Saved-scope Desk Stock Balance. ERP Bin quantities only; no stock or tag writes."""
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import time

import frappe
from frappe.model import get_permitted_fields
from frappe.utils import now_datetime
from cfg_kanban.services import dashboard_lists as lists
from cfg_kanban.services.display_read_access import readable_rows

VIEW, MODE, PROFILE = 'Stock Balance', 'stock_balance', 'CFG Kanban Dashboard Profile'
SELECTED, ALL = 'Selected Warehouses', 'All Eligible Warehouses'
MAX_COMPANIES, MAX_WAREHOUSES, MAX_BINS = 8, 2000, 50000
WAREHOUSE_FIELDS = ['name', 'company', 'warehouse_type', 'disabled', 'is_group']
ITEM_FIELDS = ['name', 'item_name', 'stock_uom', 'item_group', 'is_stock_item', 'disabled']
BIN_FIELDS = ['name', 'item_code', 'warehouse', 'stock_uom', 'actual_qty']
COLUMNS = {
    'item_code': ('Item', 'text'), 'item_name': ('Item Name', 'text'),
    'stock_uom': ('Stock UOM', 'text'), 'company_balances': ('Company Balances', 'quantity'),
    'combined_on_hand': ('Combined On Hand', 'quantity'), 'safety_stock': ('Safety Stock', 'quantity'),
}
DEFAULT_COLUMNS = [('item_code', 18), ('item_name', 22), ('stock_uom', 8),
                   ('company_balances', 28), ('combined_on_hand', 14), ('safety_stock', 10)]


def _deny():
    frappe.throw('Stock Balance cannot read its complete saved scope. Review Profile, Company, '
                 'Warehouse, Item and Bin Read permissions.', frappe.PermissionError)


def _fields(doctype, fields, user, parent=None):
    allowed = set(get_permitted_fields(doctype, user=user, parenttype=parent,
        permission_type='read', ignore_virtual=True))
    if not set(fields).issubset(allowed):
        _deny()


def _profile_tables(user):
    # Native get_permitted_fields lists database value fields, never Table
    # containers. Check each container's actual metadata/Read level separately;
    # its child value fields still use the native parent-aware catalogue below.
    meta = frappe.get_meta(PROFILE)
    for name, child, kind in (('stock_companies', 'CFG Kanban Stock Company', 'Table'),
                             ('stock_warehouses', 'CFG Kanban Stock Warehouse', 'Table'),
                             ('stock_columns', 'CFG Kanban Dashboard Column', 'Table'),
                             ('stock_items', 'CFG Kanban Stock Item', 'Table MultiSelect')):
        field = meta.get_field(name)
        if not field or field.fieldtype != kind or field.options != child:
            _deny()
        level = int(field.permlevel or 0)
        if level and level not in meta.get_permlevel_access(permission_type='read', user=user):
            _deny()


def _read(doctype, fields, filters, user, limit):
    _fields(doctype, fields, user)
    rows = readable_rows(doctype, user=user, fields=fields, filters=filters, limit_page_length=limit+1)
    if len(rows) > limit:
        frappe.throw('Stock Balance scope is too large; narrow its Items or selected Warehouses')
    return rows


def _raw(doctype, fields, filters, limit):
    # Private metadata-only completeness checks. Quantities always use native
    # readable_rows. Never return names/counts from an inaccessible source scope.
    rows = frappe.get_all(doctype, fields=fields, filters=filters, limit_page_length=limit+1)
    if len(rows) > limit:
        frappe.throw('Stock Balance scope is too large; narrow its Items or selected Warehouses')
    return rows


def configuration(profile):
    if profile.view_type != VIEW or profile.access_mode != 'Read Only':
        frappe.throw('Stock Balance requires a read-only Stock Balance Profile')
    companies = []
    for row in profile.get('stock_companies') or []:
        company, mode = row.get('company'), row.get('warehouse_scope') or SELECTED
        if not company or company in [r['company'] for r in companies] or mode not in (SELECTED, ALL):
            frappe.throw('Choose distinct Stock Companies and an explicit Warehouse scope for each')
        companies.append(dict(company=company, mode=mode, warehouses=[]))
    if not 1 <= len(companies) <= MAX_COMPANIES:
        frappe.throw('Choose between 1 and 8 ordered Stock Companies')
    by_company, seen = {r['company']: r for r in companies}, set()
    for row in profile.get('stock_warehouses') or []:
        company, warehouse = row.get('company'), row.get('warehouse')
        if company not in by_company or not warehouse or warehouse in seen:
            frappe.throw('Choose unique Warehouses belonging to a selected Stock Company')
        if by_company[company]['mode'] != SELECTED:
            frappe.throw('Remove explicit Warehouses for a Company using All Eligible Warehouses')
        seen.add(warehouse)
        by_company[company]['warehouses'].append(warehouse)
    for company in companies:
        if company['mode'] == SELECTED and not company['warehouses']:
            frappe.throw('Select at least one Warehouse for each Selected Warehouses Company')
    columns = lists.columns(profile.get('stock_columns'), COLUMNS, DEFAULT_COLUMNS, 'Stock Balance', maximum=len(COLUMNS))
    highlight_safety = profile.get('stock_highlight_safety') not in (0, '0')
    items = []
    for row in profile.get('stock_items') or []:
        item = row.get('item_code')
        if not isinstance(item, str) or not item.strip() or item in items:
            frappe.throw('Choose distinct Items in Stock Items')
        items.append(item)
    # Backwards-compatible read until the post-model-sync migration moves the
    # original single selection into stock_items and clears the legacy field.
    if not items and profile.get('stock_item'):
        items = [profile.stock_item]
    max_items = lists.integer(profile.get('stock_max_items'), 500, 1, 2000, 'Maximum Stock Items')
    if len(items) > max_items:
        frappe.throw('Stock Balance scope is too large; increase Maximum Stock Items or narrow its selection')
    return dict(companies=companies, columns=columns, highlight_safety=highlight_safety,
        company_abbreviations=profile.get('stock_company_abbreviations') in (1, '1'),
        read_safety=highlight_safety or any(c['key'] == 'safety_stock' for c in columns),
        page_rows=lists.integer(profile.get('stock_page_rows'), 25, 5, 100, 'Stock rows per page'),
        max_items=max_items,
        refresh=lists.integer(profile.get('refresh_interval_seconds'), 30, 10, 300, 'Stock refresh interval'),
        include_zero=profile.get('stock_include_zero_items') not in (0, '0'),
        items=items, item_group=profile.get('item_group') or None)


def _warehouses(config):
    all_companies = [r['company'] for r in config['companies'] if r['mode'] == ALL]
    explicit = [name for r in config['companies'] for name in r['warehouses']]
    candidates = []
    if all_companies:
        candidates.extend(_raw('Warehouse', WAREHOUSE_FIELDS,
            dict(company=['in', all_companies], disabled=0, is_group=0), MAX_WAREHOUSES))
    if explicit:
        candidates.extend(_raw('Warehouse', WAREHOUSE_FIELDS,
            dict(name=['in', explicit], disabled=0, is_group=0), MAX_WAREHOUSES))
    if len(candidates) > MAX_WAREHOUSES:
        frappe.throw('Stock Balance scope is too large; narrow its selected Warehouses')
    available = {r.name: r for r in candidates}
    result = []
    for company in config['companies']:
        selected = company['warehouses'] if company['mode'] == SELECTED else sorted(
            r.name for r in candidates if r.company == company['company'] and r.warehouse_type != 'Transit')
        if not selected:
            frappe.throw('Each Stock Company needs at least one eligible non-Transit leaf Warehouse')
        for name in selected:
            row = available.get(name)
            if not row or row.company != company['company'] or row.warehouse_type == 'Transit':
                frappe.throw('Stock scopes require active, non-group, non-Transit Warehouses in the selected Company')
            result.append(row)
    return result


def validate_configuration(profile):
    config = configuration(profile)
    _warehouses(config)
    if config['items']:
        items = _raw('Item', ['name', 'is_stock_item', 'disabled', 'item_group'], {'name': ['in', config['items']]}, config['max_items'])
        if {r.name for r in items} != set(config['items']) or any(not r.is_stock_item or r.disabled for r in items):
            frappe.throw('Stock Balance currently supports existing active ERP stock Items only')
        if config['item_group']:
            group = frappe.get_doc('Item Group', config['item_group'])
            groups = _raw('Item Group', ['name'], dict(lft=['>=', group.lft], rgt=['<=', group.rgt]), 10000)
            allowed_groups = {r.name for r in groups}
            if any(item.item_group not in allowed_groups for item in items):
                frappe.throw('Selected Stock Items must match the Item Group or its subgroups; '
                             'clear Item Group to select Items across groups')
    return config


def _scope(profile, user, *, display=False):
    if not profile.active or user in (None, '', 'Guest') or (not display and user != frappe.session.user):
        _deny()
    config = configuration(profile)
    _fields(PROFILE, ['name', 'item_group', 'stock_highlight_safety', 'stock_company_abbreviations'], user)
    if not profile.get('stock_items') and profile.get('stock_item'):
        _fields(PROFILE, ['stock_item'], user)
    _profile_tables(user)
    _fields('CFG Kanban Stock Company', ['company', 'warehouse_scope'], user, PROFILE)
    _fields('CFG Kanban Stock Warehouse', ['company', 'warehouse'], user, PROFILE)
    _fields('CFG Kanban Dashboard Column', ['column', 'enabled', 'width_weight', 'alignment', 'display_format'], user, PROFILE)
    _fields('CFG Kanban Stock Item', ['item_code'], user, PROFILE)
    if not _read(PROFILE, ['name'], {'name': profile.name}, user, 1):
        _deny()
    company_names = [r['company'] for r in config['companies']]
    company_fields = ['name', 'abbr'] if config['company_abbreviations'] else ['name']
    companies = _read('Company', company_fields, {'name': ['in', company_names]}, user, MAX_COMPANIES)
    if set(company_names) != {r.name for r in companies}:
        _deny()
    labels = {r.name: (r.get('abbr') or '').strip() or r.name for r in companies} if config['company_abbreviations'] else {r.name:r.name for r in companies}
    for company in config['companies']:
        label = labels[company['company']]
        company['label'] = label if list(labels.values()).count(label) == 1 else label+' ('+company['company']+')'
    warehouses = _warehouses(config)
    warehouse_names = [r.name for r in warehouses]
    visible = _read('Warehouse', WAREHOUSE_FIELDS, {'name': ['in', warehouse_names]}, user, MAX_WAREHOUSES)
    if set(warehouse_names) != {r.name for r in visible}:
        _deny()
    filters = dict(is_stock_item=1, disabled=0)
    if config['item_group']:
        group = _read('Item Group', ['name', 'lft', 'rgt'], {'name': config['item_group']}, user, 1)
        if not group:
            _deny()
        descendants = _raw('Item Group', ['name'],
            dict(lft=['>=', group[0].lft], rgt=['<=', group[0].rgt]), 10000)
        filters['item_group'] = ['in', [r.name for r in descendants]]
    if config['items']:
        filters['name'] = ['in', config['items']]
    item_fields = ITEM_FIELDS + (['safety_stock'] if config['read_safety'] else [])
    items = _read('Item', item_fields, filters, user, config['max_items'])
    items.sort(key=lambda r: (r.name.casefold(), r.name, r.stock_uom or ''))
    if config['items'] and {r.name for r in items} != set(config['items']):
        # No saved explicit selection may quietly disappear through permissions,
        # inactive Item flags or the optional Item Group intersection.
        _deny()
    if any(not r.stock_uom for r in items):
        frappe.throw('Stock data unavailable: resolve the Item Stock UOM before displaying balances')
    if len(items) * len(warehouses) > MAX_BINS:
        frappe.throw('Stock Balance scope is too large; narrow its Items or selected Warehouses')
    source_filter = dict(warehouse=['in', warehouse_names], item_code=['in', [r.name for r in items] or ['__none__']])
    _fields('Bin', BIN_FIELDS, user)
    expected = _raw('Bin', ['name', 'item_code', 'warehouse'], source_filter, MAX_BINS) if items else []
    visible = _read('Bin', ['name'], source_filter, user, MAX_BINS) if items else []
    if {r.name for r in expected} != {r.name for r in visible}:
        _deny()
    # Bin is the native latest posted balance, including future-dated entries.
    # Refuse that ambiguous date scope rather than calling it today's On Hand.
    future = dict(source_filter, posting_date=['>', str(now_datetime().date())], is_cancelled=0)
    if items and frappe.get_all('Stock Ledger Entry', filters=future, fields=['name'], limit_page_length=1):
        frappe.throw('Stock data unavailable: the selected scope has future-dated stock postings. '
                     'Review them before comparing current On Hand with Stock Balance.')
    return config, warehouses, items, expected, source_filter


def _decimal(value):
    try:
        number = Decimal(str(value if value is not None else 0))
        if not number.is_finite() or not math.isfinite(float(number)):
            raise InvalidOperation()
        return number
    except (InvalidOperation, TypeError, ValueError):
        frappe.throw('Stock data unavailable: an ERP quantity is invalid')


def _build(profile, user, config, warehouses, items, expected, source_filter):
    bins = _read('Bin', BIN_FIELDS, source_filter, user, MAX_BINS) if items else []
    if {r.name for r in bins} != {r.name for r in expected}:
        _deny()
    by_item, seen = {r.name: r for r in items}, set()
    quantities = {}
    for row in bins:
        key = (row.item_code, row.warehouse)
        if key in seen or row.item_code not in by_item or (row.stock_uom and row.stock_uom != by_item[row.item_code].stock_uom):
            frappe.throw('Stock data unavailable: inconsistent ERP Item / Warehouse / UOM balance')
        seen.add(key)
        quantities[key] = _decimal(row.actual_qty)
    members = {c['company']: sorted((w for w in warehouses if w.company == c['company']), key=lambda w: w.name)
               for c in config['companies']}
    rows, details = [], {}
    for item in items:
        row = dict(name=item.name, item_code=item.name, item_name=item.item_name,
            item=item.name + (' · '+item.item_name if item.item_name and item.item_name != item.name else ''),
            stock_uom=item.stock_uom, uom=item.stock_uom)
        details[item.name] = {}
        combined = Decimal(0)
        nonzero = False
        for index, company in enumerate(config['companies']):
            company_warehouses = members[company['company']]
            breakdown = [dict(warehouse=w.name, qty=float(quantities.get((item.name, w.name), Decimal(0)))) for w in company_warehouses]
            total = sum((quantities.get((item.name, w.name), Decimal(0)) for w in company_warehouses), Decimal(0))
            nonzero = nonzero or any(quantities.get((item.name, w.name), Decimal(0)) != 0 for w in company_warehouses)
            row['company_'+str(index)] = float(total)
            details[item.name][company['company']] = dict(qty=float(total), warehouses=breakdown)
            combined += total
        row['combined_on_hand'] = float(combined)
        if config['read_safety']:
            safety = _decimal(item.get('safety_stock'))
            if safety < 0:
                frappe.throw('Stock data unavailable: Item Safety Stock must not be negative')
            # Item-level reference in Stock UOM, once across the selected scope.
            # A zero/blank native default has no positive safety threshold.
            row['safety_stock'] = float(safety)
            row['below_safety'] = safety > 0 and combined < safety
        if config['include_zero'] or nonzero:
            rows.append(row)
        else:
            del details[item.name]
    if any(not math.isfinite(value) for row in rows for key, value in row.items() if key.startswith('company_') or key == 'combined_on_hand'):
        frappe.throw('Stock data unavailable: ERP totals exceed the supported quantity range')
    created = time.time()
    return dict(rows=rows, details=details, created=created, updated_at=str(now_datetime()),
        token=hashlib.sha256(json.dumps([profile.name, user, created, rows, details], sort_keys=True, default=str).encode()).hexdigest())


def _precision():
    field = frappe.get_meta('Bin').get_field('actual_qty')
    value = field.precision if field.precision not in (None, '') else frappe.db.get_single_value('System Settings', 'float_precision')
    if value in (None, ''):
        value = 3
    return lists.integer(value, 3, 0, 9, 'ERP stock quantity precision')


def _data(profile, user, *, display=False):
    config, warehouses, items, expected, source_filter = _scope(profile, user, display=display)
    # Membership and source permissions are refreshed BEFORE every cache hit,
    # including newly created Warehouses/Bins and access revocations.
    basis = dict(site=frappe.local.site, user=user, profile=profile.as_dict(),
        warehouses=[dict(r) for r in warehouses], items=[dict(r) for r in items],
        bins=sorted((r.name, r.item_code, r.warehouse) for r in expected), version=3)
    key = 'cfg-stock-floor:'+hashlib.sha256(json.dumps(basis, sort_keys=True, default=str).encode()).hexdigest()
    cached = lists.cached(key, lambda: _build(profile, user, config, warehouses, items, expected, source_filter),
                          ttl=min(30, config['refresh']))
    return config, warehouses, dict(cached, read_scope=key)


def _columns(config):
    precision = _precision()
    columns = []
    for selected in config['columns']:
        col = dict(selected)
        if col['kind'] == 'quantity':
            col.update(kind='stock_quantity', precision=precision)
            if col['alignment'] == 'auto':
                col['alignment'] = 'right'
        if col['key'] == 'company_balances':
            columns.extend(dict(col, key='company_'+str(i), label=r.get('label') or r['company'], company=r['company'],
                weight=col['weight']/len(config['companies'])) for i, r in enumerate(config['companies']))
        else:
            columns.append(col)
    return columns


def snapshot(profile, user):
    return _snapshot(profile, user)


def _display_snapshot(profile, user):
    """Private delegated projection; only the cookie-authenticated TV API uses it.

    No identity switch, generic document access or warehouse drill API is granted.
    All source field, row, Company and membership checks still run on cache hits.
    """
    return _snapshot(profile, user, display=True)


def _snapshot(profile, user, *, display=False):
    config, warehouses, cached = _data(profile, user, display=display)
    statistics = dict(items=len(cached['rows']), companies=len(config['companies']), warehouses=len(warehouses))
    if config['read_safety']:
        statistics['below_safety'] = sum(bool(row.get('below_safety')) for row in cached['rows'])
    columns = _columns(config)
    result = dict(mode=MODE, stations=[], rows=cached['rows'], columns=columns, snapshot_token=cached['token'],
        statistics=statistics,
        statistics_labels=dict(items='Items', companies='Companies', warehouses='Warehouses', below_safety='Below Safety Stock'),
        total_matching=len(cached['rows']), warnings=[], today=str(now_datetime().date()),
        group_by='None', updated_at=cached['updated_at'], data_age_seconds=max(0, time.time()-cached['created']),
        profile=dict(title=profile.profile_name, profile_name=profile.profile_name, view_type=VIEW,
            access_mode='Read Only', page_rows=config['page_rows'], show_statistics=bool(profile.show_statistics),
            highlight_safety=config['highlight_safety'],
            refresh_interval_seconds=config['refresh'], stale_seconds=min(300, max(30, config['refresh']*2)),
            can_control_dispatch=False))
    if display:
        result['_display_scope'] = cached['read_scope']
    return result


def breakdown(profile, user, item_code, company, snapshot_token):
    config, _warehouses_scope, cached = _data(profile, user)
    if company not in [r['company'] for r in config['companies']] or item_code not in cached['details']:
        _deny()
    if not isinstance(snapshot_token, str) or snapshot_token != cached['token']:
        frappe.throw('Stock snapshot changed or expired. Refresh the board before opening its warehouse breakdown.')
    detail = cached['details'][item_code][company]
    row = next(r for r in cached['rows'] if r['item_code'] == item_code)
    return dict(item_code=item_code, item_name=row['item_name'], stock_uom=row['stock_uom'], company=company,
        qty=detail['qty'], warehouses=detail['warehouses'], updated_at=cached['updated_at'],
        snapshot_token=cached['token'], quantity_precision=_precision())
