"""Supervisor repair of tag identity against already-posted ERP stock; never ERP posting."""
from contextvars import ContextVar
from datetime import datetime
import hashlib
import json
import math

import frappe
from frappe.utils import cint, flt, get_datetime, now_datetime

from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.logistics_foundation import post_quantity_event, resolve_logistics_scan
from cfg_kanban.services.operator_auth import require_operator
from cfg_kanban.services import logistics_stock_identity as certificates

DOC = 'CFG Kanban Stock Tag Reconciliation'
LINE = 'CFG Kanban Stock Tag Reconciliation Line'
HU = 'CFG Kanban Handling Unit'
MAX_TAGS = 500
EPS = 0.000001
_WRITE = ContextVar('cfg_stock_tag_reconciliation_write', default=False)
SNAPSHOT = ('handling_unit_id', 'tag_kind', 'identity_state', 'item_code', 'batch_no', 'stock_uom',
    'inventory_company', 'current_warehouse', 'current_qty', 'reserved_qty', 'available_qty', 'original_qty',
    'expiry_date', 'packed_on', 'process_certificate_set', 'quality_state', 'movement_state',
    'physical_container', 'virtual_content', 'loose_tag', 'serial_count')
CONTROLLED = ('state', 'loaded_on', 'review_hash', 'review_json', 'reviewed_on', 'applied_on',
              'applied_by', 'applied_operator', 'balance_json')
DATETIME_FACTS = frozenset(('loaded_on', 'reviewed_on', 'applied_on'))


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()


def _quantity(value):
    if isinstance(value, bool):
        frappe.throw('Enter a finite non-negative stock quantity')
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        result = -1
    if not math.isfinite(result) or result < 0:
        frappe.throw('Enter a finite non-negative stock quantity')
    return result


def _read(doctype, name, permission='read', current=False):
    doc = frappe.get_doc(doctype, name, for_update=current)
    doc.check_permission(permission)
    return doc


def _auth(token):
    profile, session = require_operator(token, 'override')
    responsibilities = {r.responsibility for r in profile.responsibilities}
    if (profile.kanban_role not in ('Supervisor', 'Development Proxy')
            or profile.allowed_operations or profile.allowed_workstations
            or not (profile.get('view_all_responsibilities') or 'Logistics Reconciliation' in responsibilities)):
        frappe.throw('An unrestricted Supervisor with Logistics Reconciliation and Override permission is required', frappe.PermissionError)
    return profile, session


def _warehouse(name, company):
    if not name:
        frappe.throw('Select the verified Warehouse for every affected tag')
    doc = _read('Warehouse', name)
    if doc.company != company or doc.disabled or doc.is_group:
        frappe.throw('Select an active non-group Warehouse in the reconciliation Company')
    return doc


def _document(name):
    doc = _read(DOC, name, 'write', current=True)
    _read('Company', doc.company)
    _warehouse(doc.warehouse, doc.company)
    return doc


def _save(doc):
    token = _WRITE.set(True)
    try:
        doc.save()
    finally:
        _WRITE.reset(token)


def _inputs(doc):
    return dict(company=doc.company, warehouse=doc.warehouse, item_code=doc.get('item_code'),
        reason=str(doc.get('reason') or '').strip(),
        rows=sorted((r.handling_unit, cint(r.selected), _quantity(r.verified_qty), r.destination_warehouse,
                     r.transfer_stock_entry, r.transfer_detail) for r in doc.get('lines') or []))


def _controlled_value(field, value):
    if not value:
        return None
    if field in DATETIME_FACTS:
        # Desk JSON retains datetime text while the database returns datetime
        # objects. Compare the exact timestamp, preserving microseconds. This
        # does not authorize new/changed facts or alter any persisted audit data.
        try:
            if not isinstance(value, (str, datetime)):
                raise TypeError('Invalid datetime fact type')
            parsed = get_datetime(value)
            if not isinstance(parsed, datetime):
                raise ValueError('Invalid datetime fact')
            return parsed
        except (ValueError, TypeError, OverflowError):
            frappe.throw('Tag reconciliation facts are controlled; use Load, Review and Apply')
    return value


def validate_document(doc):
    """Native Desk/API saves cannot forge server snapshots or an applied receipt."""
    _read('Company', doc.company); _warehouse(doc.warehouse, doc.company)
    before = doc.get_doc_before_save()
    if _WRITE.get():
        return
    if before and before.state == 'Applied':
        frappe.throw('Applied tag reconciliations are immutable; prepare a new correction')
    for field in CONTROLLED:
        expected = before.get(field) if before else ('Draft' if field == 'state' else None)
        if _controlled_value(field, doc.get(field)) != _controlled_value(field, expected):
            frappe.throw('Tag reconciliation facts are controlled; use Load, Review and Apply')
    if before and before.get('lines'):
        if any(doc.get(f) != before.get(f) for f in ('company', 'warehouse', 'item_code')):
            frappe.throw('Create a new reconciliation for a different Company, Warehouse or Item filter')
        old = {r.name: r for r in before.lines}
        kept = {r.name for r in doc.lines}
        if len(kept) != len(doc.lines) or not kept.issubset(old):
            frappe.throw('Use Load Kanban Tags or Select Existing Stock Tag to add entries')
        for row in doc.lines:
            for field in ('handling_unit', 'tag_code', 'item_code', 'batch_no', 'stock_uom', 'before_qty',
                          'source_warehouse', 'snapshot_hash', 'process_certificate_set'):
                if row.get(field) != old[row.name].get(field):
                    frappe.throw('Loaded tag snapshots cannot be edited')
        if kept != set(old):
            # Deleting a draft row excludes it from this document, never from stock.
            scopes = {(r.item_code, r.batch_no or '') for r in doc.lines}
            balances = json.loads(before.balance_json or '[]')
            doc.balance_json = json.dumps([r for r in balances
                if (r['item_code'], r.get('batch_no') or '') in scopes], default=str) if scopes else None
            if not scopes:
                doc.loaded_on = None
    elif doc.get('lines'):
        frappe.throw('Load tags using the reconciliation controls')
    if before and _inputs(doc) != _inputs(before):
        doc.state = 'Draft'; doc.review_hash = None; doc.review_json = None; doc.reviewed_on = None


def _stamp(unit):
    # Numbers have one stable representation across native Desk/database saves.
    values = {f: unit.get(f) for f in SNAPSHOT}
    for f in ('current_qty', 'reserved_qty', 'available_qty', 'serial_count', 'virtual_content', 'original_qty'):
        values[f] = flt(values[f])
    return _hash(values)


def _append(doc, unit):
    _read(HU, unit.name, 'write')
    if unit.inventory_company != doc.company or unit.current_warehouse != doc.warehouse:
        frappe.throw('The scanned Stock Tag is outside this Company / Warehouse')
    if unit.tag_kind == 'Reusable Container' or unit.identity_state != 'Active' or flt(unit.current_qty) <= EPS:
        frappe.throw('Select an Active Stock Tag with a positive balance')
    if doc.get('item_code') and unit.item_code != doc.item_code:
        frappe.throw('The scanned tag does not match the Item filter')
    if any(r.handling_unit == unit.name for r in doc.lines):
        return
    if len(doc.lines) >= MAX_TAGS:
        frappe.throw('Limit this reconciliation to 500 tags; select an Item filter or use another record')
    _read('Item', unit.item_code)
    doc.append('lines', dict(handling_unit=unit.name, tag_code=unit.handling_unit_id,
        item_code=unit.item_code, batch_no=unit.batch_no, stock_uom=unit.stock_uom,
        process_certificate_set=unit.process_certificate_set, before_qty=unit.current_qty,
        verified_qty=unit.current_qty, source_warehouse=unit.current_warehouse,
        destination_warehouse=unit.current_warehouse, snapshot_hash=_stamp(unit), selected=0))


@frappe.whitelist(methods=['POST'])
def load_tags(name, operator_session_token, scan_value=None, tag_name=None):
    _auth(operator_session_token); doc = _document(name)
    if doc.state == 'Applied':
        frappe.throw('This reconciliation has already been applied')
    if scan_value and tag_name:
        frappe.throw('Select one Stock Tag or scan one code at a time')
    if tag_name:
        units = [_read(HU, tag_name, 'write')]
    elif scan_value:
        identity = resolve_logistics_scan(scan_value)
        if not identity or identity.get('identity_type') != 'Handling Unit':
            frappe.throw('Scan an existing Stock Tag')
        units = [_read(HU, identity['name'], 'write')]
    else:
        filters = dict(inventory_company=doc.company, current_warehouse=doc.warehouse,
                       tag_kind=['!=', 'Reusable Container'], identity_state='Active', current_qty=['>', EPS])
        if doc.get('item_code'):
            filters['item_code'] = doc.item_code
        names = frappe.get_list(HU, filters=filters, pluck='name', order_by='name', limit_page_length=MAX_TAGS + 1)
        if len(names) > MAX_TAGS:
            frappe.throw('More than 500 tags found; create a reconciliation with an Item filter')
        units = [_read(HU, value, 'write') for value in names]
        doc.set('lines', [])
    for unit in units:
        _append(doc, unit)
    doc.loaded_on = now_datetime(); doc.state = 'Draft'; doc.review_hash = None
    doc.review_json = None; doc.reviewed_on = None
    doc.balance_json = json.dumps(_loaded_balances(doc), default=str)
    _save(doc)
    return doc.as_dict()


def _guard(unit):
    item = _read('Item', unit.item_code)
    if (not cint(item.is_stock_item) or item.stock_uom != unit.stock_uom
            or unit.tag_kind == 'Reusable Container' or unit.identity_state != 'Active'
            or unit.get('virtual_content') or unit.get('loose_tag')):
        frappe.throw(f'{unit.handling_unit_id}: only physical ERP Stock Tags are eligible; use the controlled bin/WIP/Loose Tag workflow')
    if cint(item.has_serial_no) or unit.get('serial_count'):
        frappe.throw(f'{unit.handling_unit_id}: use exact-serial recovery for ERP serial-controlled stock')
    if flt(unit.reserved_qty) > EPS or unit.movement_state not in ('At Source', 'Packed', 'Received', 'Returned'):
        frappe.throw(f'{unit.handling_unit_id}: release reservations and resolve its active movement first')
    guards = (
        ('CFG Kanban Container Content', dict(content_handling_unit=unit.name, state='Loaded'), 'release the tag from its container first'),
        ('CFG Kanban Delivery Allocation', dict(handling_unit=unit.name, state=['in', ['Reserved','Delivery Pending','Exception']]), 'settle its Delivery Session first'),
        ('CFG Kanban Operation Material Draw', dict(source_handling_unit=unit.name, status=['in', ['Open','Partially Used','Carry Forward','Used']]), 'settle its Material Run first'),
        ('CFG Kanban Stock Adoption', dict(handling_unit=unit.name, status='Allocated to Cycle'), 'release its Cycle allocation first'),
    )
    for doctype, filters, message in guards:
        if _open_reference(doctype, filters):
            frappe.throw(f'{unit.handling_unit_id}: {message}')
    active = frappe.db.sql("""select allocation.name from `tabCFG Kanban Dispatch Allocation` allocation
        join `tabCFG Kanban Dispatch Plan` plan on plan.name=allocation.dispatch_plan
        where allocation.handling_unit=%s and allocation.state in ('Reserved','Loaded','In Fulfilment','Exception')
          and plan.state not in ('Reconciled','Cancelled') order by allocation.name for update""", unit.name)
    if active:
        frappe.throw(f'{unit.handling_unit_id}: settle its active Dispatch Plan first')
    from cfg_kanban.services.container_repacking import _current_transaction_guards
    _current_transaction_guards([unit.name])
    return item


def _open_reference(doctype, filters):
    # Table/column names are constants owned by _guard, never request input.
    conditions, values = [], []
    for field, value in filters.items():
        if isinstance(value, list):
            conditions.append('`' + field + '` in (' + ','.join(['%s']*len(value[1])) + ')')
            values.extend(value[1])
        else:
            conditions.append('`' + field + '`=%s'); values.append(value)
    return frappe.db.sql('select name from `tab' + doctype + '` where ' + ' and '.join(conditions) + ' for update', tuple(values))


def _scope_units(scope):
    rows = frappe.db.sql(f"""select {','.join(('name', *SNAPSHOT))} from `tabCFG Kanban Handling Unit`
        where inventory_company=%s and current_warehouse=%s and item_code=%s and ifnull(batch_no, '')=%s
          and identity_state='Active' and tag_kind!='Reusable Container' order by name for update""",
        scope, as_dict=True)
    for row in rows:
        current, reserved = _quantity(row.current_qty), _quantity(row.reserved_qty)
        if reserved > current + EPS or abs(_quantity(row.available_qty) - current + reserved) > EPS:
            frappe.throw(f'{row.handling_unit_id}: resolve its inconsistent tag ledger balance first')
    return rows


def _dimension():
    row = frappe.db.get_value('Inventory Dimension', {'reference_document': 'CFG Process Certificate Set'},
                              ['source_fieldname', 'target_fieldname', 'disabled'], as_dict=True)
    if not row or row.get('disabled'):
        return None
    if row.source_fieldname != 'process_certificate_set' or row.target_fieldname not in ('process_certificate_set','cfg_process_certificate_set'):
        frappe.throw('Resolve the Process Certificate Set inventory dimension configuration first')
    if not frappe.get_meta('Stock Ledger Entry').has_field(row.target_fieldname):
        frappe.throw('Complete the Process Certificate Set ledger migration first')
    return row.target_fieldname


def _unbatched_closing_balance(scope, meta, moment):
    """Native ledger closing quantity for genuinely unbatched, non-serial stock.

    Stock Reconciliation can set qty_after_transaction without an equivalent
    actual_qty delta. A lifetime movement sum is then not the stock balance.
    Never substitute the whole Item balance for a Batch/serial/legacy-bundle scope.
    """
    company, warehouse, item, batch = scope
    if batch:
        return None
    flags = frappe.db.get_value('Item', item, ['has_batch_no', 'has_serial_no'], as_dict=True)
    if not flags or cint(flags.has_batch_no) or cint(flags.has_serial_no):
        return None
    cancelled = ' and ifnull(sle.is_cancelled, 0)=0' if meta.has_field('is_cancelled') else ''
    where = '''sle.company=%s and sle.warehouse=%s and sle.item_code=%s
        and (sle.posting_date < %s or (sle.posting_date=%s and sle.posting_time <= %s))'''
    params = (company, warehouse, item, moment.date(), moment.date(), moment.time())
    legacy = []
    if meta.has_field('batch_no'):
        legacy.append("ifnull(sle.batch_no, '')!=''")
    if meta.has_field('serial_and_batch_bundle'):
        legacy.append("ifnull(sle.serial_and_batch_bundle, '')!=''")
    if legacy and frappe.db.sql(f'''select sle.name from `tabStock Ledger Entry` sle
            where {where}{cancelled} and ({' or '.join(legacy)}) limit 1 for update''', params):
        return None
    rows = frappe.db.sql(f'''select sle.qty_after_transaction
        from `tabStock Ledger Entry` sle where {where}{cancelled}
        order by sle.posting_date desc, sle.posting_time desc, sle.creation desc, sle.name desc
        limit 1 for update''', params, as_dict=True)
    if rows and rows[0].qty_after_transaction is None:
        frappe.throw('ERP closing quantity is missing; review the Stock Ledger before reconciling tags')
    balance = flt(rows[0].qty_after_transaction) if rows else 0.0
    if not math.isfinite(balance):
        frappe.throw('ERP closing quantity is invalid; review the Stock Ledger before reconciling tags')
    return balance


def _erp_comparison(scope, dimension):
    """Read stock facts without inventing certificate allocations after a reset."""
    company, warehouse, item, batch = scope
    meta = frappe.get_meta('Stock Ledger Entry')
    moment = get_datetime(now_datetime())
    closing = _unbatched_closing_balance(scope, meta, moment)
    if closing is not None and not dimension:
        return dict(quantities={'': closing},closing_qty=closing,allocation_warning=None)
    cert = 'ifnull(sle.' + dimension + ", '')" if dimension else "''"
    batch_field = "ifnull(sle.batch_no, '')" if meta.has_field('batch_no') else "''"
    cancelled = ' and ifnull(sle.is_cancelled, 0)=0' if meta.has_field('is_cancelled') else ''
    unbundled = " and ifnull(sle.serial_and_batch_bundle, '')=''" if meta.has_field('serial_and_batch_bundle') else ''
    window = ' and (sle.posting_date < %s or (sle.posting_date=%s and sle.posting_time <= %s))'
    params = (*scope, moment.date(), moment.date(), moment.time())
    rows = frappe.db.sql(f'''select {cert} as certificate, sle.actual_qty as qty
        from `tabStock Ledger Entry` sle
        where sle.company=%s and sle.warehouse=%s and sle.item_code=%s and {batch_field}=%s
        {cancelled}{unbundled}{window} order by sle.name for update''', params, as_dict=True)
    if meta.has_field('serial_and_batch_bundle'):
        rows += frappe.db.sql(f'''select {cert} as certificate, entry.qty
            from `tabStock Ledger Entry` sle
            join `tabSerial and Batch Entry` entry on entry.parent=sle.serial_and_batch_bundle
            where sle.company=%s and sle.warehouse=%s and sle.item_code=%s and ifnull(entry.batch_no, '')=%s
            {cancelled}{window} order by sle.name, entry.name for update''', params, as_dict=True)
    result = {}
    for row in rows:
        key = row.certificate or ''
        result[key] = result.get(key, 0) + flt(row.qty)
    if not all(math.isfinite(qty) for qty in result.values()):
        frappe.throw('ERP certificate movement quantity is invalid; review the Stock Ledger before reconciling tags')
    warning = None
    if closing is not None:
        if any(key and abs(qty) > EPS for key, qty in result.items()):
            # Keep explicit certificate quantities separate. A global reset
            # cannot tell us which certificate's contents were changed.
            if abs(sum(result.values()) - closing) > EPS:
                warning = (f'{warehouse} / {item}: ERP certificate movement totals differ from the '
                    'ERP closing balance; review the certificate allocation history before reconciling tags')
        else:
            result[''] = closing
    return dict(quantities=result,closing_qty=closing,allocation_warning=warning)

def _erp_quantities(scope, dimension):
    """Strict quantity lookup; unknown certificate stock is never a posting source."""
    comparison = _erp_comparison(scope, dimension)
    if comparison['allocation_warning']:
        frappe.throw(comparison['allocation_warning'])
    return comparison['quantities']


def _loaded_balances(doc):
    result = []
    scopes = sorted({(doc.company, doc.warehouse, r.item_code, r.batch_no or '') for r in doc.lines})
    dimension = _dimension()
    for scope in scopes:
        frappe.db.sql('select name from `tabBin` where item_code=%s and warehouse=%s for update', (scope[2],scope[1]))
        comparison = _erp_comparison(scope, dimension)
        erp = comparison['quantities']; unresolved = bool(comparison['allocation_warning'])
        tags = {}
        for unit in _scope_units(scope):
            key = (unit.process_certificate_set or '') if dimension else ''
            tags[key] = tags.get(key, 0) + flt(unit.current_qty)
        for key in sorted(set(erp) | set(tags)):
            balance, tagged = (None if unresolved else erp.get(key, 0)), tags.get(key, 0)
            result.append(dict(warehouse=scope[1],item_code=scope[2],batch_no=scope[3],certificate_set=key,
                allocation_unresolved=unresolved,erp_qty=balance,tagged_qty=tagged,
                tagged_excess=None if unresolved else max(tagged-balance,0),
                untagged_qty=None if unresolved else max(balance-tagged,0)))
        if unresolved:
            # This is an Item total, never a certificate bucket or an allocation.
            balance, tagged = comparison['closing_qty'], sum(tags.values())
            result.append(dict(warehouse=scope[1],item_code=scope[2],batch_no=scope[3],certificate_set='',
                is_scope_total=True,allocation_unresolved=True,allocation_warning=comparison['allocation_warning'],
                certificate_movement_quantities=erp,erp_qty=balance,tagged_qty=tagged,
                tagged_excess=max(tagged-balance,0),untagged_qty=max(balance-tagged,0)))
    return result


def _scope(unit, warehouse=None):
    return (unit.inventory_company, warehouse or unit.current_warehouse, unit.item_code, unit.batch_no or '')


def _increase(unit, quantity):
    if quantity <= flt(unit.current_qty) + EPS:
        return
    # Do not mint fresh lot/certificate coverage when correcting a count upwards.
    if quantity > max(flt(unit.original_qty), flt(unit.current_qty)) + EPS:
        frappe.throw(f'{unit.handling_unit_id}: increase exceeds its original trace quantity; use controlled receipt/retagging')
    grouped = {}
    for proof in certificates._certificate_sources(unit):
        grouped.setdefault(proof.certificate_type, []).append(proof)
    for kind, proofs in grouped.items():
        if sum(certificates._available_certificate_qty(p) for p in proofs) + EPS < quantity:
            frappe.throw(f'{unit.handling_unit_id}: issued {kind} coverage does not support the increased quantity')


def _transfer(doc, row, unit, quantity, dimension):
    if row.destination_warehouse == unit.current_warehouse:
        if row.transfer_stock_entry or row.transfer_detail:
            frappe.throw(f'{unit.handling_unit_id}: transfer evidence is only for a warehouse relocation')
        return None
    if quantity <= EPS or not row.transfer_stock_entry or not row.transfer_detail:
        frappe.throw(f'{unit.handling_unit_id}: relocation requires positive quantity and an exact submitted Material Transfer row')
    entry = _read('Stock Entry', row.transfer_stock_entry, current=True)
    if (entry.docstatus != 1 or entry.purpose != 'Material Transfer' or entry.company != doc.company
            or any(entry.get(f) for f in ('cfg_movement_manifest','cfg_withdrawal_cycle','cfg_return_case','work_order'))):
        frappe.throw('Use an already-submitted, same-company ERP Material Transfer outside a Kanban-controlled workflow')
    if frappe.db.exists('CFG Kanban Handling Unit Quantity Ledger', dict(reference_doctype='Stock Entry', reference_name=entry.name)):
        frappe.throw(f'{entry.name}: this transfer already has Kanban posting evidence; use its controlled recovery')
    details = [d for d in entry.get('items') if d.name == row.transfer_detail]
    if len(details) != 1:
        frappe.throw('Select the exact Stock Entry Detail row from the submitted transfer')
    detail = details[0]
    if (detail.item_code != unit.item_code or detail.stock_uom != unit.stock_uom
            or detail.s_warehouse != unit.current_warehouse or detail.t_warehouse != row.destination_warehouse
            or (dimension and (detail.get('process_certificate_set') or '') != (unit.process_certificate_set or ''))):
        frappe.throw(f'{entry.name} / {detail.name}: Item, UOM, warehouses or certificate identity does not match the tag')
    capacity = _quantity(detail.transfer_qty)
    if detail.get('serial_and_batch_bundle'):
        bundle = _read('Serial and Batch Bundle', detail.serial_and_batch_bundle)
        if bundle.item_code != unit.item_code:
            frappe.throw('Transfer batch bundle does not belong to this Item')
        capacity = sum(abs(flt(d.qty)) for d in bundle.entries if (d.batch_no or '') == (unit.batch_no or '') and not d.serial_no)
    elif (detail.get('batch_no') or '') != (unit.batch_no or ''):
        frappe.throw(f'{entry.name} / {detail.name}: transfer Batch does not match the tag')
    claims = frappe.db.sql(f'''select line.name, line.verified_qty
        from `tab{LINE}` line join `tab{DOC}` parent on parent.name=line.parent
        where parent.state='Applied' and line.selected=1 and line.transfer_stock_entry=%s and line.transfer_detail=%s
          and ifnull(line.batch_no, '')=%s order by line.name for update''',
        (entry.name, detail.name, unit.batch_no or ''), as_dict=True)
    key = (entry.name, detail.name, unit.batch_no or '')
    return dict(key=key, capacity=capacity, claimed=sum(flt(r.verified_qty) for r in claims),
                modified=str(entry.modified), quantity=quantity)


def _plan(doc):
    selected = [r for r in doc.lines if cint(r.selected)]
    if not selected or len(selected) > MAX_TAGS or not str(doc.reason or '').strip():
        frappe.throw('Select affected tags and enter a reconciliation reason')
    if len({r.handling_unit for r in selected}) != len(selected):
        frappe.throw('A Stock Tag may occur only once in a reconciliation')
    units = {r.handling_unit: _read(HU, r.handling_unit, 'write') for r in selected}
    # Serialize evidence claims before Bin/Handling Unit locks, in deterministic order.
    for entry in sorted({r.transfer_stock_entry for r in selected if r.transfer_stock_entry}):
        _read('Stock Entry', entry, current=True)
    scopes = set()
    for row in selected:
        unit = units[row.handling_unit]
        if unit.inventory_company != doc.company or unit.current_warehouse != doc.warehouse:
            frappe.throw('Reload tags: the selected tag is outside the source Company / Warehouse')
        _warehouse(row.destination_warehouse, doc.company)
        scopes.update((_scope(unit), _scope(unit, row.destination_warehouse)))
    # Native ERP stock updates serialize on Bin. Lock all touched scopes before tags.
    for company, warehouse, item, _batch in sorted(scopes):
        frappe.db.sql('select name from `tabBin` where item_code=%s and warehouse=%s for update', (item, warehouse))
    dimension = _dimension()
    members = {scope: _scope_units(scope) for scope in sorted(scopes)}
    totals = {}
    for scope, rows in members.items():
        totals[scope] = {}
        for unit in rows:
            certificate = (unit.process_certificate_set or '') if dimension else ''
            totals[scope][certificate] = totals[scope].get(certificate, 0) + flt(unit.current_qty)
    before_totals = {scope: dict(values) for scope, values in totals.items()}
    for name in sorted(units):
        units[name] = _read(HU, name, 'write', current=True)
    adjustments = []; claims = {}
    for row in selected:
        unit = units[row.handling_unit]
        _guard(unit)
        if row.snapshot_hash != _stamp(unit):
            frappe.throw(f'{unit.handling_unit_id}: tag changed since loading; reload tags and recount')
        qty = _quantity(row.verified_qty)
        if frappe.db.get_value('UOM', unit.stock_uom, 'must_be_whole_number') and qty != int(qty):
            frappe.throw(f'{unit.handling_unit_id}: {unit.stock_uom} requires a whole-number count')
        if unit.batch_no:
            batch = _read('Batch', unit.batch_no)
            if batch.item != unit.item_code:
                frappe.throw('Tag Batch does not belong to its Item')
        _increase(unit, qty)
        proof = _transfer(doc, row, unit, qty, dimension)
        if proof:
            claims.setdefault(proof['key'], 0); claims[proof['key']] += qty
            if proof['claimed'] + claims[proof['key']] > proof['capacity'] + EPS:
                frappe.throw(f'{proof["key"][0]} / {proof["key"][1]}: transfer quantity already used or insufficient for these tags')
        certificate = (unit.process_certificate_set or '') if dimension else ''
        old_scope, new_scope = _scope(unit), _scope(unit, row.destination_warehouse)
        totals[old_scope][certificate] = totals[old_scope].get(certificate, 0) - flt(unit.current_qty)
        totals[new_scope][certificate] = totals[new_scope].get(certificate, 0) + qty
        adjustments.append(dict(line=row.name, tag=unit.name, tag_code=unit.handling_unit_id,
            before=flt(unit.current_qty), after=qty, source=unit.current_warehouse,
            destination=row.destination_warehouse, item=unit.item_code, batch=unit.batch_no,
            uom=unit.stock_uom, stamp=_stamp(unit), transfer=proof))
    # Repair existing excess one tag at a time, without funding another tag or
    # moving unsupported quantities. Increases and relocations keep the full cap.
    reductions_only = (all(change['source'] == change['destination']
                           and change['after'] <= change['before'] + EPS for change in adjustments)
                       and any(change['after'] < change['before'] - EPS for change in adjustments))
    summary = []
    for scope in sorted(scopes):
        comparison = _erp_comparison(scope, dimension)
        erp = comparison['quantities']; unresolved = bool(comparison['allocation_warning'])
        uom = next(r['uom'] for r in adjustments if r['item']==scope[2])
        if unresolved:
            if not reductions_only:
                frappe.throw(comparison['allocation_warning'] +
                    '; only verified same-warehouse quantity decreases are allowed until certificate allocation is resolved')
            if comparison['closing_qty'] < -EPS:
                frappe.throw(f'{scope[1]} / {scope[2]}: negative ERP closing balance blocks tag reconciliation')
        for certificate in sorted(set(totals[scope]) | set(erp)):
            tagged = totals[scope].get(certificate, 0)
            before = before_totals[scope].get(certificate, 0)
            balance = None if unresolved else erp.get(certificate, 0)
            if unresolved:
                if tagged > before + EPS:
                    frappe.throw('An unresolved certificate allocation cannot fund any increased tag quantity')
            else:
                existing_excess_not_increased = (reductions_only and before > balance + EPS
                                                and tagged <= before + EPS)
                if balance < -EPS or (tagged > balance + EPS and not existing_excess_not_increased):
                    frappe.throw(f'{scope[1]} / {scope[2]} / {scope[3] or "No Batch"} / {certificate or "No certificate dimension"}: '
                        f'proposed tagged {tagged:g} exceeds ERP {balance:g}; quantity increases and warehouse moves require full ERP coverage; verify all affected tag counts or correct ERP first')
            summary.append(dict(warehouse=scope[1], item_code=scope[2], batch_no=scope[3],
                certificate_set=certificate, stock_uom=uom,allocation_unresolved=unresolved,
                erp_qty=balance, tagged_before=before, tagged_after=tagged,
                tag_excess_before=None if unresolved else max(0,before-balance),
                tag_excess_after=None if unresolved else max(0,tagged-balance),
                untagged_after=None if unresolved else max(0,balance-tagged)))
        if unresolved:
            before, tagged = sum(before_totals[scope].values()), sum(totals[scope].values())
            balance = comparison['closing_qty']
            summary.append(dict(warehouse=scope[1],item_code=scope[2],batch_no=scope[3],stock_uom=uom,
                certificate_set='',is_scope_total=True,allocation_unresolved=True,
                allocation_warning=comparison['allocation_warning'],certificate_movement_quantities=erp,
                erp_qty=balance,tagged_before=before,tagged_after=tagged,
                tag_excess_before=max(0,before-balance),tag_excess_after=max(0,tagged-balance),
                untagged_after=max(0,balance-tagged)))
    snapshots = [(scope, [(u.name,_stamp(u)) for u in members[scope]]) for scope in sorted(scopes)]
    result = dict(adjustments=adjustments, balances=summary, reductions_only=reductions_only,
                  has_remaining_excess=any(row['tag_excess_after'] is not None and row['tag_excess_after'] > EPS for row in summary),
                  has_unresolved_allocations=any(row.get('allocation_unresolved') for row in summary))
    return result, _hash(dict(inputs=_inputs(doc), result=result, scopes=snapshots))


@frappe.whitelist(methods=['POST'])
def review(name, operator_session_token):
    _auth(operator_session_token); doc = _document(name)
    if doc.state == 'Applied':
        frappe.throw('This reconciliation is already applied')
    result, fingerprint = _plan(doc)
    doc.state = 'Reviewed'; doc.review_hash = fingerprint; doc.review_json = json.dumps(result, default=str)
    doc.reviewed_on = now_datetime(); _save(doc)
    return doc.as_dict()


@frappe.whitelist(methods=['POST'])
def apply(name, expected_review_hash, operator_session_token):
    profile, session = _auth(operator_session_token); doc = _document(name)
    if not expected_review_hash or doc.review_hash != expected_review_hash:
        frappe.throw('Review the saved reconciliation before applying it')
    if doc.state == 'Applied':
        return dict(name=doc.name, state=doc.state, already_applied=True)
    if doc.state != 'Reviewed':
        frappe.throw('Review the saved reconciliation before applying it')
    result, fingerprint = _plan(doc)
    if fingerprint != doc.review_hash:
        frappe.throw('ERP stock, tag balances, transfer evidence or counts changed; review again before applying')
    for change in result['adjustments']:
        unit = _read(HU, change['tag'], 'write', current=True)
        delta = change['after'] - change['before']
        common = dict(stock_uom=unit.stock_uom, item_code=unit.item_code, batch_no=unit.batch_no,
            source_company=doc.company, destination_company=doc.company, source_warehouse=change['source'],
            destination_warehouse=change['destination'], reference_doctype=DOC, reference_name=doc.name,
            operator=profile.employee, operator_session=session.name, reason=doc.reason)
        if abs(delta) > EPS:
            post_quantity_event(event_type='Reconcile Increase' if delta > 0 else 'Reconcile Decrease', qty=abs(delta),
                source_handling_unit=unit.name if delta < 0 else None,
                destination_handling_unit=unit.name if delta > 0 else None,
                idempotency_key=canonical_key('tag-reconciliation-quantity',doc.name,unit.name), **common)
        if change['source'] != change['destination']:
            post_quantity_event(event_type='Location Transfer', qty=change['after'], source_handling_unit=unit.name,
                idempotency_key=canonical_key('tag-reconciliation-location',doc.name,unit.name), **common)
        values = dict(current_warehouse=change['destination'], last_reconciled_on=now_datetime())
        if change['after'] <= EPS:
            values.update(identity_state='Empty', movement_state='Empty')
        frappe.db.set_value(HU, unit.name, values, update_modified=False)
    doc.state = 'Applied'; doc.applied_on = now_datetime(); doc.applied_by = frappe.session.user
    doc.applied_operator = profile.employee; _save(doc)
    record('Stock Tags Reconciled', reference_doctype=DOC, reference_name=doc.name,
        idempotency_key=canonical_key('tag-reconciliation-applied',doc.name), operator=profile.employee,
        operator_session=session.name, terminal_user=session.terminal_user,
        notes=doc.reason, payload=result)
    return dict(name=doc.name, state=doc.state, already_applied=False)


def protect_transfer_cancellation(doc, method=None):
    if not frappe.db.table_exists(DOC):
        return
    rows = frappe.db.sql(f'''select parent.name from `tab{DOC}` parent join `tab{LINE}` line on line.parent=parent.name
        where parent.state='Applied' and line.selected=1 and line.transfer_stock_entry=%s limit 1''', doc.name)
    if rows:
        frappe.throw(f'Stock Entry {doc.name} supports tag relocation in {rows[0][0]}; use a new reviewed ERP correction and tag reconciliation instead of cancelling this evidence')


@frappe.whitelist()
def transfer_rows(name, stock_entry, item_code, destination_warehouse):
    doc = _read(DOC, name, 'write'); _read('Company', doc.company)
    _warehouse(doc.warehouse, doc.company); _warehouse(destination_warehouse, doc.company)
    _read('Item', item_code)
    entry = _read('Stock Entry', stock_entry)
    if entry.company != doc.company or entry.docstatus != 1 or entry.purpose != 'Material Transfer':
        frappe.throw('Select a submitted Material Transfer in this Company')
    return [dict(value=r.name, label=f'{r.idx}. {r.item_code} · {r.transfer_qty:g} {r.stock_uom} · {r.batch_no or "No Batch / bundle"}')
        for r in entry.get('items') if r.item_code == item_code and r.s_warehouse == doc.warehouse
        and r.t_warehouse == destination_warehouse]
