"""Fixed, private mobile adapters over the existing Manifest/PO receipt workflows.

The mobile matrix is a channel gate, never an ERP grant. Every read, queued
execution and readback rechecks Company, responsibility and both bridge roles
and the native executor. No generic PO/warehouse/document RPC is exposed.
"""
from contextlib import contextmanager
import math

import frappe
from frappe.utils import cint, flt, getdate

from cfg_kanban.services import mobile_identity as identity
from cfg_kanban.services import permission_bridge as bridge, permission_bridge_model as model
from cfg_kanban.services.mobile_access import grant, can_operate

PANEL = 'Receive Stock'
MANIFEST = 'CFG Kanban Movement Manifest'
CYCLE = 'CFG Kanban Cycle'
SUPPLIER = 'Supplier Receiving'
POSTS = frozenset(('receive_transfer_confirm', 'receive_supplier_confirm'))
WRITES = POSTS | {'receive_transfer_scan'}
COMMON = frozenset(('company',))
ARGUMENTS = {
    'receive_list': COMMON | {'warehouse'},
    'receive_lookup': COMMON | {'scan_value'},
    'receive_transfer': COMMON | {'manifest_name'},
    'receive_transfer_scan': COMMON | {'manifest_name', 'scan_value'},
    'receive_transfer_confirm': COMMON | {'manifest_name', 'basis', 'loose_counts'},
    'receive_supplier': COMMON | {'cycle_name'},
    'receive_supplier_confirm': COMMON | {'cycle_name', 'basis', 'delivered_qty',
        'accepted_qty', 'rejected_qty', 'supplier_delivery_note'},
}
MANIFEST_FIELDS = ('logistics_route', 'manifest_type', 'internal_transfer_mode',
    'source_company', 'source_warehouse', 'destination_company', 'destination_warehouse',
    'state', 'lines', 'receipt_stock_entry', 'receipt_purchase_receipt')
LINE_FIELDS = ('handling_unit', 'item_code', 'batch_no', 'stock_uom', 'dispatch_qty',
    'received_qty', 'receipt_scanned', 'line_kind')
PO_FIELDS = ('company', 'supplier', 'items', 'status')
PO_LINE_FIELDS = ('item_code', 'qty', 'received_qty', 'stock_qty', 'stock_uom', 'uom', 'conversion_factor')
RECEIPT_STATES = ('Dispatched', 'Awaiting Receipt', 'Receipt Document Pending', 'Received')


def enabled(actor, company):
    row = grant(actor['profile'], company, PANEL)
    return bool(cint(actor['settings'].get('allow_receiving')) and row and
        (cint(row.get('receive_transfers')) or cint(row.get('receive_supplier'))))


def _gate(actor, company, kind=None, write=False, post=False):
    from cfg_kanban.services.mobile_operations import _company
    _company(actor, company)
    row = grant(actor['profile'], company, PANEL)
    if not enabled(actor, company):
        identity.deny('Receive Stock is disabled for this employee and Company')
    if kind and not cint(row.get('receive_' + kind)):
        identity.deny('This receipt type is disabled in the mobile access matrix')
    if write and not can_operate(actor['profile'], company, PANEL):
        identity.deny('Receive Stock permits viewing only')
    if post and not cint(row.get('post_receipts')):
        identity.deny('Post Stock Receipts is not enabled for this employee and Company')
    if write and not cint(actor['profile'].get('can_complete' if post else 'can_start')):
        identity.deny('The Operator Profile does not permit this receiving action')


def _authority(actor, company, responsibility, *, bridge_flag='allow_mobile_receiving'):
    from cfg_kanban.api.logistics import _can_view_all, _responsibilities
    if not _can_view_all(actor['profile']) and responsibility not in _responsibilities(actor['profile']):
        identity.deny('Operator is not assigned to ' + str(responsibility) + ' for logistics receipt')
    name = frappe.db.get_value(bridge.BRIDGE, {'company': company, 'enabled': 1,
        bridge_flag: 1}, 'name')
    if not name:
        identity.deny('Enable Mobile Receive Stock in this Company Permission Bridge'
            if bridge_flag == 'allow_mobile_receiving'
            else 'Enable Supplier Receiving Bridge in this Company Permission Bridge')
    setup = frappe.get_doc(bridge.BRIDGE, name)
    executor = frappe.get_doc('User', setup.execution_user)
    if (not executor.enabled or executor.user_type != 'System User' or
            executor.name in ('Administrator', 'Guest', actor['session'].terminal_user)):
        identity.deny('Use the dedicated enabled Company bridge execution user')
    context = dict(company=company, responsibility=responsibility, workstation=None, operation=None)
    assignments = actor['profile'].get('erp_bridge_roles') or []
    active = {r.erp_role for r in assignments if r.erp_role and not frappe.get_doc('Role', r.erp_role).disabled}
    roles = model.selected_roles(assignments, context, active, getdate())
    if not roles:
        identity.deny('No active mirrored ERP roles cover this Company receiving responsibility')
    permission = dict(context=context, terminal_user=actor['session'].terminal_user,
        roles=sorted(set(roles) | (set(frappe.get_roles(actor['session'].terminal_user)) & {'All', 'Desk User'})))
    return setup, permission


def _check(setup, permission, doctype, right='read', doc=None, fields=()):
    companies = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(permission['terminal_user']).get('Company', []), doctype)
    if companies and permission['context']['company'] not in companies:
        identity.deny('Receiving Company is outside the private terminal Company restrictions')
    bridge.check(permission, doctype, right, doc, fields)
    if not frappe.has_permission(doctype, right, doc=doc, user=setup.execution_user):
        identity.deny('The private receiving executor cannot ' + right + ' ' + doctype)


def _warehouse(setup, permission, name, company):
    doc = frappe.get_doc('Warehouse', name)
    if doc.company != company or doc.get('disabled') or doc.get('is_group'):
        identity.deny('Receiving needs an active leaf Warehouse in the selected Company')
    _check(setup, permission, 'Warehouse', doc=doc, fields=('company',))
    return doc


def _manifest(actor, args, lock=False):
    doc = frappe.get_doc(MANIFEST, args.get('manifest_name'), for_update=lock)
    company = args['company']
    if doc.destination_company != company:
        identity.deny('This Manifest is not arriving into the selected Company')
    route = frappe.get_doc('CFG Kanban Logistics Route', doc.logistics_route, for_update=lock)
    if (not route.active or route.source_company != doc.source_company or
            route.destination_company != company or route.source_warehouse != doc.source_warehouse or
            route.destination_warehouse != doc.destination_warehouse or
            route.route_type != doc.manifest_type):
        identity.deny('Manifest receipt route, Company or warehouse configuration changed')
    if doc.get('dispatch_recovery_review'):
        identity.deny('Recovery and reconciliation receipts remain in their controlled shared-terminal workflow')
    if doc.manifest_type == 'Internal Warehouse Transfer':
        if doc.source_company != company or doc.internal_transfer_mode != 'Goods in Transit':
            identity.deny('Direct transfers finish on dispatch; only Goods in Transit need a receipt')
    elif doc.manifest_type != 'Intercompany Handover':
        identity.deny('Unsupported incoming Manifest type')
    elif any(not line.handling_unit for line in doc.lines):
        identity.deny('Intercompany receipt requires the original tagged Manifest lines; review the source document at the shared terminal')
    if doc.state not in RECEIPT_STATES and doc.state != 'Exception':
        identity.deny('This Manifest is not awaiting a receipt')
    setup, permission = _authority(actor, company, route.receipt_responsibility)
    _warehouse(setup, permission, doc.destination_warehouse, company)
    _check(setup, permission, MANIFEST, doc=doc, fields=MANIFEST_FIELDS)
    for line in doc.lines:
        bridge.check(permission, line.doctype, 'read', doc, fields=LINE_FIELDS,
            permission_meta=frappe.get_meta(MANIFEST))
    return doc, setup, permission


def _supplier(actor, args, lock=False, *, bridge_flag='allow_mobile_receiving'):
    cycle = frappe.get_doc(CYCLE, args.get('cycle_name'), for_update=lock)
    master = frappe.get_doc('CFG Kanban Master', cycle.kanban_master, for_update=lock)
    if cycle.company != args['company'] or master.company != cycle.company:
        identity.deny('This Purchase Cycle belongs to another Company')
    if (master.control_type != 'Purchase Replenishment' or cycle.get('blocked') or
            cycle.status == 'Cancelled' or not cycle.purchase_order or
            cycle.destination_warehouse != master.destination_warehouse):
        identity.deny('Review the Purchase Cycle and its configured receiving warehouse at the shared terminal')
    setup, permission = _authority(actor, cycle.company, SUPPLIER, bridge_flag=bridge_flag)
    _check(setup, permission, master.doctype, doc=master, fields=('control_type',
        'destination_warehouse', 'rejected_warehouse', 'receipt_posting_mode',
        'allow_partial_receipt', 'over_receipt_tolerance_pct'))
    _warehouse(setup, permission, master.destination_warehouse, cycle.company)
    if master.get('rejected_warehouse'):
        _warehouse(setup, permission, master.rejected_warehouse, cycle.company)
    _check(setup, permission, CYCLE, doc=cycle,
        fields=('company', 'item_code', 'kanban_master', 'purchase_order', 'purchase_order_item', 'destination_warehouse', 'purchase_status'))
    po = frappe.get_doc('Purchase Order', cycle.purchase_order, for_update=lock)
    _check(setup, permission, 'Purchase Order', doc=po, fields=PO_FIELDS)
    if po.company != cycle.company or po.docstatus != 1 or po.status in ('Closed', 'Cancelled', 'On Hold'):
        identity.deny('Supplier receiving requires a submitted open Purchase Order in this Company')
    row = next((r for r in po.items if r.name == cycle.purchase_order_item), None)
    if not row or row.item_code != cycle.item_code:
        identity.deny('The Purchase Cycle no longer identifies this exact PO Item')
    if flt(row.conversion_factor) <= 0:
        frappe.throw('The Purchase Order Item needs a valid positive Stock UOM conversion factor')
    bridge.check(permission, row.doctype, 'read', po, fields=PO_LINE_FIELDS,
        permission_meta=frappe.get_meta('Purchase Order'))
    return cycle, master, po, row, setup, permission


def authorize(actor, operation, args):
    if operation not in ARGUMENTS or set(args) - ARGUMENTS[operation] or not args.get('company'):
        identity.deny('Invalid fixed mobile receiving request')
    kind = 'transfers' if operation.startswith('receive_transfer') else 'supplier' if operation.startswith('receive_supplier') else None
    _gate(actor, args['company'], kind, operation in WRITES, operation in POSTS)
    if kind == 'transfers':
        _manifest(actor, args)
    if kind == 'supplier':
        _supplier(actor, args)
    return args['company']


def _basis(doc, extra):
    return model.fingerprint(dict(document=doc.name, modified=doc.modified, extra=extra))


def _posted(setup, permission, doctype, name, lock=False):
    if not name:
        return None
    doc = frappe.get_doc(doctype, name, for_update=lock)
    _check(setup, permission, doctype, doc=doc)
    return dict(doctype=doctype, name=doc.name, docstatus=doc.docstatus)


def transfer_context(actor, args, lock=False):
    from cfg_kanban.api import logistics
    doc, setup, permission = _manifest(actor, args, lock=lock)
    from cfg_kanban.services.mobile_operations import private
    with private(actor, setup.execution_user):
        data = logistics.get_manifest(doc.name, None)
    posted = _posted(setup, permission, 'Stock Entry' if doc.manifest_type == 'Internal Warehouse Transfer'
        else 'Purchase Receipt', doc.receipt_stock_entry or doc.receipt_purchase_receipt, lock=lock)
    # The native feedback state, not a button tap, establishes receipt completion.
    result = {k: doc.get(k) for k in ('name', *MANIFEST_FIELDS) if k != 'lines'}
    result.update(kind='transfer', lines=[{k:r.get(k) for k in ('name', *LINE_FIELDS)} for r in doc.lines],
        document=posted, can_receive=bool(data['can_receive']),
        posting_mode='Submit on receiver confirmation' if (doc.auto_submit_internal_receipt
            if doc.manifest_type == 'Internal Warehouse Transfer' else doc.auto_submit_receipt_pr) else 'Create draft for ERP review')
    result['basis'] = _basis(doc, dict(lines=result['lines'], document=posted,
        route=frappe.get_doc('CFG Kanban Logistics Route', doc.logistics_route, for_update=lock).modified))
    return result


def supplier_context(actor, args, lock=False):
    # Build the display/basis from the very same locked rows. A non-locking
    # re-read after waiting can see an older Repeatable Read transaction snapshot.
    cycle, master, po, row, setup, permission = _supplier(actor, args, lock=lock)
    latest = _posted(setup, permission, 'Purchase Receipt', cycle.get('latest_purchase_receipt'), lock=lock)
    draft_name = frappe.db.get_value('Purchase Receipt', {'cfg_kanban_cycle':cycle.name, 'docstatus':0}, 'name', for_update=lock)
    draft = _posted(setup, permission, 'Purchase Receipt', draft_name, lock=lock)
    outstanding = max(flt(row.qty) - flt(row.received_qty), 0)
    result = dict(cycle=cycle.name, purchase_order=po.name, supplier=po.supplier, item_code=row.item_code,
        purchase_uom=row.uom, stock_uom=row.stock_uom, conversion_factor=flt(row.conversion_factor),
        ordered_qty=flt(row.qty), received_qty=flt(row.received_qty), outstanding_qty=outstanding,
        outstanding_stock_qty=max((flt(row.stock_qty) or flt(row.qty)*flt(row.conversion_factor)) -
            flt(row.received_qty)*flt(row.conversion_factor), 0),
        warehouse=master.destination_warehouse, rejected_warehouse=master.rejected_warehouse,
        receipt_posting_mode=master.receipt_posting_mode, allow_partial_receipt=bool(master.allow_partial_receipt))
    result.update(kind='supplier', name=cycle.name, document=draft or latest,
        can_receive=bool(outstanding > 0 and not draft and cycle.status not in ('Completed','Cancelled')),
        over_receipt_tolerance_pct=flt(master.get('over_receipt_tolerance_pct')))
    result['basis'] = _basis(cycle, dict(master=master.modified, po=po.modified,
        row={k:row.get(k) for k in ('name', *PO_LINE_FIELDS)}, draft=draft, latest=latest))
    return result


def list_work(actor, args):
    authorize(actor, 'receive_list', args)
    company = args['company']; warehouse = args.get('warehouse')
    row = grant(actor['profile'], company, PANEL); result = []
    if cint(row.get('receive_transfers')):
        filters = dict(destination_company=company, state=['in', list(RECEIPT_STATES[:-1]) + ['Exception']])
        if warehouse: filters['destination_warehouse'] = warehouse
        for candidate in frappe.get_all(MANIFEST, filters=filters, fields=['name'], order_by='modified desc', limit_page_length=40):
            try:
                doc, setup, permission = _manifest(actor, dict(company=company, manifest_name=candidate.name))
                result.append(dict(kind='transfer', name=doc.name, warehouse=doc.destination_warehouse,
                    source_warehouse=doc.source_warehouse, status=doc.state))
            except (frappe.PermissionError, frappe.DoesNotExistError):
                continue
    if cint(row.get('receive_supplier')):
        filters = dict(company=company, blocked=0,
            purchase_status=['in', ['Ordered', 'Partially Received', 'Receipt Exception']])
        if warehouse: filters['destination_warehouse'] = warehouse
        for candidate in frappe.get_all(CYCLE, filters=filters, fields=['name'], order_by='creation asc', limit_page_length=40):
            try:
                cycle, master, po, item, setup, permission = _supplier(actor, dict(company=company, cycle_name=candidate.name))
                if flt(item.qty) <= flt(item.received_qty): continue
                result.append(dict(kind='supplier', name=cycle.name, warehouse=master.destination_warehouse,
                    purchase_order=po.name, item_code=item.item_code, supplier=po.supplier,
                    status=cycle.purchase_status))
            except (frappe.PermissionError, frappe.DoesNotExistError):
                continue
    return dict(rows=result, limit_per_type=40)


def lookup(actor, args):
    scan = str(args.get('scan_value') or '').strip()
    if not scan: frappe.throw('Scan a receiving location, incoming Manifest, Purchase Kanban Card or PO number')
    company = args['company']
    if frappe.db.exists(MANIFEST, scan):
        selected = dict(company=company, manifest_name=scan)
        authorize(actor, 'receive_transfer', selected)
        return dict(kind='transfer', name=scan)
    if frappe.db.exists(CYCLE, scan):
        selected = dict(company=company, cycle_name=scan)
        authorize(actor, 'receive_supplier', selected)
        return dict(kind='supplier', name=scan)
    from cfg_kanban.api.logistics import _resolve_kanban_card_scan
    card_name = _resolve_kanban_card_scan(scan)
    if card_name:
        card = frappe.get_doc('CFG Kanban Card', card_name)
        if not card.active or card.blocked: identity.deny('This receiving Card is inactive or blocked')
        if card.card_type == 'Location Card' and card.location_purpose in ('Warehouse Operations', 'Supplier Receiving'):
            if frappe.db.get_value('Warehouse', card.current_warehouse, 'company') != company:
                identity.deny('The scanned receiving location belongs to another Company')
            return dict(kind='warehouse', warehouse=card.current_warehouse,
                **list_work(actor, dict(company=company, warehouse=card.current_warehouse)))
        if card.active_cycle:
            return lookup(actor, dict(company=company, scan_value=card.active_cycle))
    # Exact PO ID only; never reveal supplier prices or unrelated PO rows.
    matches = []
    if cint(grant(actor['profile'], company, PANEL).get('receive_supplier')):
        for candidate in frappe.get_all(CYCLE, filters=dict(company=company, purchase_order=scan,
                blocked=0, purchase_status=['in', ['Ordered', 'Partially Received', 'Receipt Exception']]),
                fields=['name'], order_by='creation asc', limit_page_length=100):
            try:
                cycle, master, po, item, setup, permission = _supplier(actor, dict(company=company, cycle_name=candidate.name))
                if flt(item.qty) <= flt(item.received_qty): continue
                matches.append(dict(kind='supplier', name=cycle.name, warehouse=master.destination_warehouse,
                    purchase_order=po.name, item_code=item.item_code, supplier=po.supplier, status=cycle.purchase_status))
            except (frappe.PermissionError, frappe.DoesNotExistError):
                continue
    if matches: return dict(kind='choices', rows=matches)
    frappe.throw('No authorised pending receipt matches this scan. Ordinary POs without a Kanban receiving Cycle remain in ERPNext; do not create another order.')


def _posting_rights(setup, permission, target, submit, doc=None):
    _check(setup, permission, target, 'read', doc)
    _check(setup, permission, target, 'write' if doc else 'create', doc)
    if submit:
        _check(setup, permission, target, 'submit', doc)


@contextmanager
def _posting(actor, setup, permission, facts):
    """Allow only the exact native receipt document during this worker call."""
    from cfg_kanban.services.mobile_operations import private
    previous = actor.get('receiving_scope')
    actor['receiving_scope'] = dict(facts, setup=setup, permission=permission)
    try:
        with private(actor, setup.execution_user): yield
    finally:
        if previous is None: actor.pop('receiving_scope', None)
        else: actor['receiving_scope'] = previous


def invoke(actor, operation, args, nonce):
    authorize(actor, operation, args)
    if operation == 'receive_list': return list_work(actor, args)
    if operation == 'receive_lookup': return lookup(actor, args)
    if operation == 'receive_transfer': return transfer_context(actor, args)
    if operation == 'receive_supplier': return supplier_context(actor, args)
    from cfg_kanban.api import logistics
    if operation.startswith('receive_transfer'):
        doc, setup, permission = _manifest(actor, args, lock=True)
        _check(setup, permission, MANIFEST, 'write', doc)
        for line in doc.lines:
            bridge.check(permission, line.doctype, 'write', doc,
                fields=('receipt_scanned', 'received_qty'), permission_meta=frappe.get_meta(MANIFEST))
        if operation == 'receive_transfer_scan':
            from cfg_kanban.services.mobile_operations import private
            with private(actor, setup.execution_user):
                logistics.scan_receipt_tag(doc.name, args.get('scan_value'), nonce, None)
            return transfer_context(actor, args)
        current = transfer_context(actor, args, lock=True)
        if doc.state == 'Received': return current
        if not args.get('basis') or args['basis'] != current['basis']:
            frappe.throw('This receipt changed. Refresh its saved outcome before confirming.')
        if not current['can_receive']: frappe.throw('This Manifest cannot be received; review its existing ERP document first')
        counts = args.get('loose_counts') or {}
        loose = {r.name:r for r in doc.lines if r.line_kind == 'ERP Stock without Physical Tag'}
        if not isinstance(counts, dict) or set(counts) != set(loose):
            frappe.throw('Confirm the physical quantity of every untagged Manifest line')
        for name, line in loose.items():
            if abs(_number(counts[name]) - flt(line.dispatch_qty)) > 0.000001:
                frappe.throw('Count mismatch for ' + line.item_code + ' / ' + name + '; use the controlled shared-terminal reconciliation before receiving')
        target = 'Stock Entry' if doc.manifest_type == 'Internal Warehouse Transfer' else 'Purchase Receipt'
        submitted = bool(doc.auto_submit_internal_receipt if target == 'Stock Entry' else doc.auto_submit_receipt_pr)
        existing = frappe.get_doc(target, current['document']['name'], for_update=True) if current['document'] else None
        _posting_rights(setup, permission, target, submitted, existing)
        for unit in {line.handling_unit for line in doc.lines if line.handling_unit}:
            _check(setup, permission, 'CFG Kanban Handling Unit', 'write',
                frappe.get_doc('CFG Kanban Handling Unit', unit))
        with _posting(actor, setup, permission, dict(kind='transfer', company=args['company'], manifest=doc.name,
                destination=doc.destination_warehouse, target=target)):
            logistics.confirm_receipt(doc.name, nonce, None)
            if loose:
                from cfg_kanban.services.events import record
                from cfg_kanban.services.idempotency import canonical_key
                record('Mobile Receipt Untagged Counts Confirmed', movement_manifest=doc.name,
                    operator=actor['profile'].employee, operator_session=actor['session'].name,
                    terminal_user=actor['session'].terminal_user, payload=dict(counts=counts),
                    idempotency_key=canonical_key('mobile-receipt-counts', doc.name, nonce))
        return transfer_context(actor, args)
    cycle, master, po, row, setup, permission = _supplier(actor, args, lock=True)
    current = supplier_context(actor, args, lock=True)
    if not args.get('basis') or args['basis'] != current['basis']:
        frappe.throw('The PO quantity or receipt changed. Refresh before receiving another delivery.')
    if not current['can_receive']: frappe.throw('Complete or cancel the existing draft receipt in ERPNext before receiving more')
    quantities = {k:_number(args.get(k)) for k in ('delivered_qty', 'accepted_qty', 'rejected_qty')}
    delivered, accepted, rejected = (quantities[k] for k in ('delivered_qty', 'accepted_qty', 'rejected_qty'))
    if delivered <= 0 or accepted < 0 or rejected < 0 or abs(delivered - accepted - rejected) > 0.000001:
        frappe.throw('Delivered Qty must equal nonnegative Accepted Qty plus Rejected Qty')
    if delivered > current['outstanding_qty'] * (1 + flt(master.over_receipt_tolerance_pct)/100) + 0.000001:
        frappe.throw('Delivered quantity exceeds the current permitted PO outstanding quantity')
    if not master.allow_partial_receipt and delivered + 0.000001 < current['outstanding_qty']:
        frappe.throw('This Kanban Master does not allow partial receipts')
    if rejected and not master.rejected_warehouse:
        frappe.throw('Rejected Warehouse is required when Rejected Qty is entered')
    submit = master.receipt_posting_mode == 'Submit After Receiver Confirmation'
    _posting_rights(setup, permission, 'Purchase Receipt', submit)
    _check(setup, permission, CYCLE, 'write', cycle)
    with _posting(actor, setup, permission, dict(kind='supplier', company=args['company'], cycle=cycle.name,
            purchase_order=po.name, purchase_order_item=row.name, item_code=row.item_code,
            uom=row.uom, stock_uom=row.stock_uom, conversion_factor=flt(row.conversion_factor),
            destination=master.destination_warehouse, rejected_warehouse=master.rejected_warehouse,
            target='Purchase Receipt', **quantities)):
        result = logistics.receive_supplier_purchase(cycle.name, **quantities,
            supplier_delivery_note=str(args.get('supplier_delivery_note') or '')[:140],
            event_token=nonce, operator_session_token=None)
    data = supplier_context(actor, args)
    data['document'] = _posted(setup, permission, 'Purchase Receipt', result['purchase_receipt'])
    return data


def _number(value):
    try: number = float(value or 0)
    except (ValueError, TypeError): frappe.throw('Receipt quantities must be finite numbers')
    if not math.isfinite(number): frappe.throw('Receipt quantities must be finite numbers')
    return number


def protect_document(actor, doc, method=None):
    """A scoped exception to the denial fence, never a native permission grant."""
    scope = actor.get('receiving_scope')
    if not scope:
        identity.deny('Stock receipt is outside the exact mobile receiving operation')
    _gate(actor, scope['company'], 'transfers' if scope['kind'] == 'transfer' else 'supplier', True, True)
    protect_receipt_scope(scope, doc, method)


def protect_receipt_scope(scope, doc, method=None):
    """Validate the exact ERP stock receipt for either authorized receiving channel."""
    if doc.doctype != scope['target'] or doc.company != scope['company'] or doc.get('is_return'):
        identity.deny('Stock receipt is outside the exact receiving operation')
    if scope['kind'] == 'transfer':
        manifest = frappe.get_doc(MANIFEST, scope['manifest'])
        if doc.get('cfg_movement_manifest') != manifest.name:
            identity.deny('Receipt document must belong to this exact Manifest')
        if doc.doctype == 'Stock Entry' and (doc.get('purpose') != 'Material Transfer' or
                doc.get('cfg_transfer_stage') != 'Receipt' or doc.get('outgoing_stock_entry') != manifest.dispatch_stock_entry):
            identity.deny('Only this Manifest transit receipt is permitted')
        expected = {r.name:r for r in manifest.lines}
        if len(doc.items) != len(expected): identity.deny('Receipt items do not match the Manifest')
        seen = set()
        for row in doc.items:
            line = expected.get(row.get('cfg_manifest_line'))
            if not line or line.name in seen: identity.deny('Receipt contains an unassigned or duplicate Manifest line')
            seen.add(line.name)
            destination = row.get('t_warehouse') if doc.doctype == 'Stock Entry' else row.get('warehouse')
            if (row.item_code != line.item_code or row.get('cfg_handling_unit') != line.handling_unit or
                    (row.get('batch_no') or '') != (line.batch_no or '') or
                    abs(flt(row.qty) - flt(line.dispatch_qty)) > 0.000001 or
                    destination != scope['destination'] or row.uom != line.stock_uom):
                identity.deny('Receipt item, tag, batch, UOM, quantity or warehouse changed')
            if doc.doctype == 'Stock Entry' and row.s_warehouse != manifest.transit_warehouse:
                identity.deny('Receipt must originate from this Manifest transit warehouse')
    else:
        if doc.get('cfg_kanban_cycle') != scope['cycle'] or len(doc.items) != 1:
            identity.deny('Supplier receipt must contain only this exact Purchase Cycle line')
        row = doc.items[0]
        if (row.item_code != scope['item_code'] or row.purchase_order != scope['purchase_order'] or
                row.purchase_order_item != scope['purchase_order_item'] or row.warehouse != scope['destination'] or
                row.uom != scope['uom'] or row.stock_uom != scope['stock_uom'] or
                abs(flt(row.conversion_factor) - scope['conversion_factor']) > 0.000001 or
                (flt(row.rejected_qty) and row.rejected_warehouse != scope['rejected_warehouse']) or
                any(abs(flt(row.get(k)) - scope[v]) > 0.000001 for k,v in
                    (('qty','accepted_qty'), ('received_qty','delivered_qty'), ('rejected_qty','rejected_qty')))):
            identity.deny('Supplier receipt item, PO line, quantities or warehouse changed')
    _posting_rights(scope['setup'], scope['permission'], doc.doctype, method == 'before_submit',
        None if doc.is_new() else doc)
