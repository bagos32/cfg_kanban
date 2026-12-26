"""Scoped reservation owners and pending physical consumption; never an inventory reset.

The only releases are an exact Draft input trace line or the existing unused-run
recovery. Recorded use, posted ERP stock and certificate/dispatch gates stay intact.
"""
import frappe
from frappe.utils import cint, flt

from cfg_kanban.services import permission_bridge_model as permissions
from cfg_kanban.services.operator_auth import require_operator
from cfg_kanban.services.stock_certificate_view import Reader, HU, RUN, OUTPUT

CARD = 'CFG Kanban Card'
CYCLE = 'CFG Kanban Cycle'
DRAW = 'CFG Kanban Operation Material Draw'
MATERIAL_RUN = 'CFG Kanban Operation Material Run'
TRACE = 'CFG Kanban Material Trace'
LINE = 'CFG Kanban Material Trace Line'
WIP = 'CFG Kanban WIP Bin Load'
INPUT = 'CFG Certificate Input'
LEDGER = 'CFG Kanban Handling Unit Quantity Ledger'
LIMIT = 1000
PAGE_SIZE = 8
EPS = 0.000001


def _deny(message='This reservation is outside your current Company or operation permissions'):
    raise frappe.PermissionError(message)


def _rows(doctype, filters, fields, or_filters=None):
    if not frappe.db.table_exists(doctype):
        return []
    rows = frappe.get_all(doctype, filters=filters, or_filters=or_filters,
        fields=list(dict.fromkeys(['name', 'owner', *fields])),
        order_by='name asc', limit_page_length=LIMIT + 1)
    if len(rows) > LIMIT:
        frappe.throw('Too many reservation records in this scope. Scan the exact Stock Tag or bin to narrow the review.')
    return rows


def _scope(profile, row):
    for table, key in (('allowed_operations', 'operation'), ('allowed_workstations', 'workstation')):
        allowed = {r.get(key) for r in profile.get(table) or [] if r.get(key)}
        if allowed and row.get(key) not in allowed:
            return False
    return True


def _visible(reader, doctype, row, company, fields=()):
    if doctype in (LINE, 'CFG Kanban Manifest Line'):
        # Child rows inherit their owning trace's permission matrix. They do
        # not have an independent DocPerm table in Frappe.
        parent_dt = TRACE if doctype == LINE else 'CFG Kanban Movement Manifest'
        company_field = 'company' if doctype == LINE else 'source_company'
        parent = frappe.db.get_value(parent_dt, row.get('parent'), ['name', 'owner', company_field], as_dict=True)
        if not parent or parent.get(company_field) != company or not reader.read(parent_dt, parent, company):
            return False
        roles = set(reader.selected(company)) | reader.native
        meta = reader.meta(doctype)
        return reader.session.terminal_user == 'Administrator' or all(
            meta.get_field(key) and permissions.field_allowed(reader.meta(parent_dt).permissions,
                roles, meta.get_field(key), 'read', is_owner=parent.owner == reader.session.terminal_user) for key in fields)
    return reader.read(doctype, row, company) and all(
        reader.read(doctype, row, company, key) for key in fields)


def _user_values_allowed(reader, doctype, field_doctype, values):
    rules = frappe.permissions.get_user_permissions(reader.session.terminal_user).get(field_doctype, [])
    allowed = frappe.permissions.get_allowed_docs_for_doctype(rules, doctype)
    return not allowed or all(value in allowed for value in values if value)


def _subject(scan, profile, session):
    scan = str(scan or '').strip()
    if not scan or len(scan) > 200:
        frappe.throw('Scan a Card, bin or Stock Tag to inspect its reservations')
    cards = frappe.get_all(CARD, or_filters={'name': scan, 'qr_code': scan, 'card_number': scan},
        fields=['name', 'owner', 'card_number', 'active_cycle', 'operation', 'workstation'], limit_page_length=2)
    if len(cards) > 1:
        frappe.throw('Ambiguous Card identity; scan the exact Card QR')
    if cards:
        card = cards[0]
        if not card.active_cycle:
            frappe.throw('This Card has no active Cycle. Scan the exact reserved tag or bin to inspect historical work.')
        cycle = frappe.get_doc(CYCLE, card.active_cycle)
        context = dict(company=cycle.company, operation=card.operation, workstation=card.workstation)
        reader = Reader(profile, session, context)
        if (cycle.kanban_card != card.name or not _scope(profile, context)
                or not _visible(reader, CARD, card, cycle.company, ['active_cycle'])
                or not _visible(reader, CYCLE, cycle, cycle.company, ['work_order'])):
            _deny()
        return dict(kind='Card', name=card.name, label=card.card_number or card.name,
            company=cycle.company, work_order=cycle.work_order, cycle=cycle.name), reader, []
    # Internal HUT names are accepted for inspection as well as printed identities.
    name = frappe.db.exists(HU, scan)
    if not name:
        from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
        identity = resolve_logistics_scan(scan)
        if identity and identity.get('identity_type') in ('Registered Tag Identity', 'Tag Range Candidate'):
            code = identity.get('visible_code') or scan
            pending = _rows(OUTPUT, {'tag_code': code, 'status': 'Pending'}, ['company', 'tag_code', 'certificate_process_run'])
            declarations = _rows('CFG Kanban Output Declaration', {'tag_code': code,
                'status': ['in', ['Declared', 'Bound to Draft']]}, ['company', 'tag_code'])
            companies = {row.company for row in [*pending, *declarations]}
            if len(companies) != 1:
                frappe.throw('This unactivated tag has no unambiguous current reservation Company. Scan its owning Card or source bin.')
            company = next(iter(companies))
            reader = Reader(profile, session)
            if (not reader.allowed_company(company)
                    or any(not _visible(reader, OUTPUT, row, company, ['tag_code', 'certificate_process_run']) for row in pending)
                    or any(not _visible(reader, 'CFG Kanban Output Declaration', row, company, ['tag_code']) for row in declarations)):
                _deny()
            return dict(kind='Stock', name=code, label=code, company=company, pending_code=code), reader, []
        if not identity or identity.get('identity_type') != 'Handling Unit':
            frappe.throw('Scan an active Stock Tag, reusable bin or activated Kanban Card')
        name = identity['name']
    unit = frappe.get_doc(HU, name)
    reader = Reader(profile, session)
    required = ['handling_unit_id', 'tag_kind', 'item_code', 'stock_uom', 'inventory_company', 'current_warehouse', 'current_qty', 'reserved_qty', 'available_qty']
    if not _visible(reader, HU, unit, unit.inventory_company, required):
        _deny()
    units = [unit]
    if unit.tag_kind == 'Reusable Container':
        contents = _rows('CFG Kanban Container Content',
            {'container_handling_unit': unit.name, 'state': 'Loaded'}, ['content_handling_unit'])
        names = sorted({row.content_handling_unit for row in contents})
        units += _rows(HU, {'name': ['in', names]}, [*required, 'tag_kind', 'item_code', 'stock_uom']) if names else []
        if len(units) != len(names) + 1:
            _deny('Current bin contents need reconciliation before reservation review')
    for item in units:
        if (item.inventory_company != unit.inventory_company
                or item.current_warehouse != unit.current_warehouse
                or not _visible(reader, HU, item, item.inventory_company, required)):
            _deny('Current bin contents need Company/location or permission review before inspecting reservations')
    return dict(kind='Stock', name=unit.name, label=unit.handling_unit_id,
        company=unit.inventory_company), reader, units


def _owner_reader(reader, row, company):
    context = dict(operation=row.get('operation'), workstation=row.get('workstation'),
        responsibility=row.get('responsible_role'), company=company)
    if not _scope(reader.profile, context):
        return None
    cache = getattr(reader, '_reservation_readers', {})
    reader._reservation_readers = cache
    key = tuple(sorted(context.items()))
    if key not in cache:
        cache[key] = Reader(reader.profile, reader.session, context)
    return cache[key]


def _manager(reader, company, stock=None):
    profile = reader.profile
    if profile.get('kanban_role') != 'Supervisor' or not cint(profile.get('can_override')):
        return False
    roles = set(reader.selected(company)) | reader.native
    if reader.session.terminal_user == 'Administrator':
        return True
    # Kanban-only mirrors use exactly the current ERP matrix; native access also
    # observes document User Permissions. No native roles are assigned here.
    mirror = set(reader.selected(company))
    if frappe.has_permission('Stock Entry', 'write', doc=stock.name if stock else None,
            user=reader.session.terminal_user):
        return True
    meta = reader.meta('Stock Entry')
    return bool(mirror and permissions.allowed(meta.permissions, mirror, 'write')
        and reader.allowed_company(company) and roles)


def _cycle_card(reader, cycle_name, company):
    if not cycle_name:
        return None
    cache = getattr(reader, '_reservation_cycles', {})
    reader._reservation_cycles = cache
    if cycle_name not in cache:
        cache[cycle_name] = frappe.db.get_value(CYCLE, cycle_name, ['name', 'company', 'kanban_card'], as_dict=True)
    cycle = cache[cycle_name]
    return cycle.kanban_card if cycle and cycle.company == company else None


def _stock(reader, name, company):
    if not name:
        return None
    row = frappe.db.get_value('Stock Entry', name,
        ['name', 'owner', 'company', 'docstatus', 'purpose', 'work_order'], as_dict=True)
    return row if row and row.company == company and _visible(reader, 'Stock Entry', row, company,
        ['purpose', 'work_order']) else None


def _build(subject, reader, units):
    """Batch queries by actual source identities or the current Card's exact WO."""
    ids = [unit.name for unit in units]
    wo = subject.get('work_order')
    cert_runs = _rows(RUN, {'kanban_cycle': subject.get('cycle')},
        ['company', 'kanban_cycle', 'status', 'item_code', 'stock_uom']) if subject['kind'] == 'Card' else []
    cert_runs = [r for r in cert_runs if _visible(reader, RUN, r, r.company)]
    cert_ids = [r.name for r in cert_runs]
    from cfg_kanban.services.hidden_items import hidden_item_codes
    hidden = hidden_item_codes(reader.session.terminal_user)
    rows, notices = [], []
    draw_fields = ['material_run', 'process_execution', 'work_order', 'job_card', 'kanban_cycle',
        'operation', 'workstation', 'item_code', 'stock_uom', 'source_warehouse', 'source_handling_unit',
        'used_qty', 'remaining_qty', 'material_trace', 'material_trace_line', 'status']
    draws = _rows(DRAW, dict({'work_order': wo} if wo else {'source_handling_unit': ['in', ids]},
        status=['in', ['Open', 'Partially Used', 'Carry Forward', 'Used']]), draw_fields) if wo or ids else []
    # Settled Draw history must not grow this operational list. Preserve any
    # exceptional remaining unused quantity on a posted/bound Draw separately.
    if wo or ids:
        draws += _rows(DRAW, dict({'work_order': wo} if wo else {'source_handling_unit': ['in', ids]},
            status='Bound to ERP', remaining_qty=['>', EPS]), draw_fields)
    # Card lookup includes all operation occurrences of this WO, never another WO
    # that happens to have reused the same permanent Card.
    traces = _rows(TRACE, {'work_order': wo}, ['company', 'stock_entry', 'status', 'work_order', 'kanban_cycle']) if wo else []
    lines = _rows(LINE, {'direction': 'Input', 'status': 'Reserved',
        **({'parent': ['in', [r.name for r in traces]]} if wo else {'handling_unit': ['in', ids]})},
        ['parent', 'handling_unit', 'qty', 'stock_uom', 'item_code', 'batch_no', 'warehouse', 'status']) if wo or ids else []
    missing = list(({line.parent for line in lines} | {d.material_trace for d in draws if d.material_trace}) - {row.name for row in traces})
    if missing:
        traces += _rows(TRACE, {'name': ['in', missing]}, ['company', 'stock_entry', 'status', 'work_order', 'kanban_cycle'])
    trace_map = {row.name: row for row in traces}
    work_orders = sorted({draw.work_order for draw in draws if draw.work_order})
    companies = {row.name: row.company for row in _rows('Work Order', {'name': ['in', work_orders]}, ['company'])} if work_orders else {}
    runs = {row.name: row for row in _rows(MATERIAL_RUN, {'name': ['in', sorted({d.material_run for d in draws if d.material_run})]},
        ['work_order', 'operation', 'workstation', 'process_execution'])} if draws else {}
    stock_names = sorted({t.stock_entry for t in traces if t.stock_entry})
    stocks = {r.name: r for r in _rows('Stock Entry', {'name': ['in', stock_names]},
        ['company', 'docstatus', 'purpose', 'work_order', 'cfg_kanban_cycle', 'cfg_kanban_job_card'])} if stock_names else {}
    trace_totals, held, consumption = {}, {}, {}
    for draw in draws:
        # Operational quantity holds must remain conservative even if this
        # employee cannot read the identifying production records.
        unused = flt(draw.remaining_qty)
        used = flt(draw.used_qty) if not draw.material_trace else 0
        held[draw.source_handling_unit] = held.get(draw.source_handling_unit, 0) + unused + used
        consumption[draw.source_handling_unit] = consumption.get(draw.source_handling_unit, 0) + used
        if draw.item_code in hidden:
            notices.append('Some restricted production materials are omitted.'); continue
        company = companies.get(draw.work_order)
        actor = _owner_reader(reader, draw, company)
        if not actor or not _visible(actor, DRAW, draw, company, draw_fields):
            notices.append('Some reservation owners are outside your current read or operation scope.'); continue
        bound_trace = trace_map.get(draw.material_trace)
        if unused <= EPS and used <= EPS and (not draw.material_trace or (bound_trace and bound_trace.status == 'Confirmed')):
            continue
        pending_trace = bool(draw.material_trace and not (bound_trace and bound_trace.status == 'Confirmed'))
        can_release = unused > EPS and _manager(actor, company)
        run = runs.get(draw.material_run)
        can_release = bool(can_release and run and _visible(actor, MATERIAL_RUN, run, company))
        rows.append(dict(key='draw:' + draw.name, kind='Consume Pending' if used > EPS else
            ('Use staged in Draft Trace' if pending_trace else 'Unused Material Run hold'),
            name=draw.name, source=draw.source_handling_unit, company=company, item_code=draw.item_code,
            stock_uom=draw.stock_uom, warehouse=draw.source_warehouse, quantity=unused + (flt(draw.used_qty) if pending_trace else used),
            used_qty=flt(draw.used_qty), unused_qty=unused, counted=not bool(draw.material_trace),
            material_run=draw.material_run, process_execution=draw.process_execution,
            work_order=draw.work_order, job_card=draw.job_card, cycle=draw.kanban_cycle,
            card=_cycle_card(reader, draw.kanban_cycle, company), trace=draw.material_trace, status=draw.status,
            stock_entry=bound_trace.stock_entry if bound_trace and _stock(actor, bound_trace.stock_entry, company) else None,
            action='Release unused Material Run' if can_release else None,
            action_name=draw.material_run if can_release else None,
            note='Release unused affects this entire Material Run. Its full unused draw list must be reviewed; recorded use is preserved.' if can_release else
                'Physical use is already recorded. Settle the exact original draws or use controlled actual-use correction; this quantity cannot be unreserved.' if used > EPS else
                'Already staged use is included in the trace reservation; it is not a second stock hold.' if pending_trace else 'Supervisor Override is required to release unused material.'))
    for line in lines:
        if line.item_code in hidden:
            notices.append('Some restricted production materials are omitted.'); continue
        trace = trace_map.get(line.parent); stock = stocks.get(trace.stock_entry) if trace else None
        scope_draw = next((r for r in draws if r.material_trace_line == line.name), None)
        context = scope_draw or (frappe.db.get_value('Job Card', stock.cfg_kanban_job_card,
            ['operation', 'workstation'], as_dict=True) if stock and stock.cfg_kanban_job_card else {}) or {}
        actor = _owner_reader(reader, context, trace.company if trace else None)
        if (not trace or not stock or stock.company != trace.company or not actor
                or not _visible(actor, TRACE, trace, trace.company, ['stock_entry', 'status'])
                or not _visible(actor, LINE, line, trace.company, ['handling_unit', 'qty', 'item_code', 'stock_uom', 'warehouse'])
                or not _visible(actor, 'Stock Entry', stock, trace.company, ['purpose', 'work_order'])):
            notices.append('Some reservation owners are outside your current read or operation scope.'); continue
        trace_totals[line.handling_unit] = trace_totals.get(line.handling_unit, 0) + flt(line.qty)
        allowed = stock.docstatus == 0 and trace.status == 'Draft' and _manager(actor, trace.company, stock)
        rows.append(dict(key='trace:' + line.name, kind='Draft trace reservation', name=line.name,
            source=line.handling_unit, company=trace.company, item_code=line.item_code, stock_uom=line.stock_uom,
            warehouse=line.warehouse, quantity=flt(line.qty), counted=True, status=trace.status,
            trace=trace.name, stock_entry=stock.name, work_order=stock.work_order,
            cycle=trace.kanban_cycle, card=_cycle_card(reader, trace.kanban_cycle, trace.company),
            action='Cancel Draft reservation' if allowed else None, action_name=line.name if allowed else None,
            note='Cancels only this input reservation; the ERP entry remains Draft. Any already-used Material Run quantity remains Consume Pending.' if allowed else
                'Only an authorized Supervisor may cancel a Draft reservation. Submitted stock requires the existing ERP recovery workflow.'))
    # Include native Standard Quantity WIP Bin use, including the exact source tag
    # and transfer which supplied it. These are not extra ERP stock reservations.
    wip_fields = ['company', 'status', 'reusable_bin', 'source_handling_unit', 'item_code', 'stock_uom',
        'source_warehouse', 'wip_warehouse', 'work_order', 'job_card', 'kanban_cycle', 'operation', 'workstation',
        'process_execution', 'actual_qty', 'consumed_qty', 'transfer_stock_entry', 'consumption_stock_entry']
    wips = _rows(WIP, {'work_order': wo} if wo else {}, wip_fields,
        or_filters=None if wo else {'reusable_bin': ['in', ids], 'source_handling_unit': ['in', ids]}) if wo or ids else []
    for load in wips:
        if load.item_code in hidden:
            notices.append('Some restricted production materials are omitted.'); continue
        if load.status not in ('Consumption Pending ERP', 'Consumption Draft'):
            continue
        actor = _owner_reader(reader, load, load.company)
        if not actor or not _visible(actor, WIP, load, load.company, wip_fields):
            notices.append('Some Consume Pending WIP loads require additional read permission.'); continue
        rows.append(dict(key='wip:' + load.name, name=load.name, kind='Consume Pending WIP Bin',
            quantity=flt(load.consumed_qty), item_code=load.item_code, stock_uom=load.stock_uom,
            source=load.source_handling_unit, bin=load.reusable_bin, warehouse=load.source_warehouse,
            wip_warehouse=load.wip_warehouse, work_order=load.work_order, job_card=load.job_card,
            cycle=load.kanban_cycle, card=_cycle_card(reader, load.kanban_cycle, load.company), status=load.status,
            transfer_stock_entry=load.transfer_stock_entry, stock_entry=load.consumption_stock_entry,
            action=None, counted=False, note='Physical WIP use is recorded. Continue the owning Job Card consumption/ERP settlement workflow; do not release it as unused.'))
    # Exact certification input claims and pending output stock remain controlled
    # by the Certificate Card / finished settlement queue, never a generic release.
    cert_fields = ['company', 'certificate_process_run', 'status', 'item_code', 'stock_uom',
        'qty', 'released_qty', 'source_code', 'source_handling_unit', 'bound_handling_unit',
        'source_declaration', 'source_warehouse']
    certs = _rows(INPUT, {'status': ['in', ['Reserved', 'Pending ERP']]}, cert_fields,
        or_filters={'source_handling_unit': ['in', ids], 'bound_handling_unit': ['in', ids],
            'certificate_process_run': ['in', cert_ids]}) if ids or cert_ids else []
    for claim in certs:
        if not _visible(reader, INPUT, claim, claim.company, cert_fields):
            notices.append('Some certification claims require additional read permission.'); continue
        rows.append(dict(key='certificate:' + claim.name, name=claim.name, kind='Certification source claim',
            source=claim.bound_handling_unit or claim.source_handling_unit, item_code=claim.item_code,
            stock_uom=claim.stock_uom, quantity=max(0, flt(claim.qty)-flt(claim.released_qty)),
            certificate_run=claim.certificate_process_run, declaration=claim.source_declaration,
            source_code=claim.source_code, warehouse=claim.source_warehouse, status=claim.status,
            counted=False, action=None, note='Use the owning Certificate Process or finished settlement review. Recorded certification work and source-stock gates remain intact.'))
    codes = [u.handling_unit_id for u in units] + ([subject['pending_code']] if subject.get('pending_code') else [])
    outputs = _rows(OUTPUT, {'status': 'Pending'}, ['company', 'certificate_process_run', 'tag_code', 'good_qty', 'handling_unit'],
        or_filters={'tag_code': ['in', codes], 'handling_unit': ['in', ids], 'certificate_process_run': ['in', cert_ids]}) if codes or ids or cert_ids else []
    output_runs = {r.name: r for r in _rows(RUN, {'name': ['in', sorted({o.certificate_process_run for o in outputs})]},
        ['company', 'item_code', 'stock_uom', 'kanban_cycle'])} if outputs else {}
    for output in outputs:
        run = output_runs.get(output.certificate_process_run)
        if not run or not _visible(reader, RUN, run, output.company, ['item_code', 'stock_uom']):
            notices.append('Pending certification run details require additional read permission.'); continue
        if not _visible(reader, OUTPUT, output, output.company, ['certificate_process_run', 'tag_code', 'good_qty']):
            notices.append('Pending certification output details require additional read permission.'); continue
        rows.append(dict(key='output:' + output.name, name=output.name, kind='Pending certified output',
            quantity=flt(output.good_qty), source=output.handling_unit, source_code=output.tag_code,
            item_code=run.item_code, stock_uom=run.stock_uom,
            certificate_run=output.certificate_process_run, status='Pending ERP', action=None, counted=False,
            note='The output tag stays blocked until every pending increment settles. Use Finished Certificate Settlements; cancellation/retry preserves original claims and evidence.'))
    hopper_runs = _rows(MATERIAL_RUN, {'hopper_reserved_qty': ['>', 0]},
        ['work_order', 'job_card', 'kanban_cycle', 'operation', 'workstation', 'operation_hopper', 'hopper_reserved_qty', 'status'],
        or_filters={'operation_hopper': ['in', ids], **({'work_order': wo} if wo else {})}) if ids or wo else []
    for run in hopper_runs:
        company = frappe.db.get_value('Work Order', run.work_order, 'company')
        actor = _owner_reader(reader, run, company)
        if not actor or not _visible(actor, MATERIAL_RUN, run, company):
            notices.append('Some Hopper reservation owners require additional read permission.'); continue
        rows.append(dict(key='hopper:' + run.name, name=run.name, kind='Operation Hopper reservation',
            quantity=flt(run.hopper_reserved_qty), source=run.operation_hopper, work_order=run.work_order,
            job_card=run.job_card, cycle=run.kanban_cycle, material_run=run.name, status=run.status,
            action=None, counted=False, note='Use the exact Material Run cancellation/unused recovery. Intermediate Hopper WIP is separate from ERP-posted container stock.'))
    declarations = _rows('CFG Kanban Output Declaration', {'status': ['in', ['Declared', 'Bound to Draft']]},
        ['company', 'qty', 'item_code', 'stock_uom', 'warehouse', 'work_order', 'source_progress', 'stock_entry',
            'tag_code', 'physical_container', 'status'],
        or_filters={'tag_code': ['in', codes], 'physical_container': ['in', ids], **({'work_order': wo} if wo else {})}) if codes or ids or wo else []
    for declaration in declarations:
        fields = ['qty', 'item_code', 'stock_uom', 'warehouse', 'work_order', 'source_progress', 'stock_entry', 'tag_code', 'physical_container', 'status']
        if declaration.item_code in hidden or not _visible(reader, 'CFG Kanban Output Declaration', declaration, declaration.company, fields):
            notices.append('Some pending output declarations require additional read permission.'); continue
        rows.append(dict(key='declaration:' + declaration.name, name=declaration.name, kind='Pending production output',
            source_code=declaration.tag_code, bin=declaration.physical_container, item_code=declaration.item_code,
            stock_uom=declaration.stock_uom, quantity=flt(declaration.qty), warehouse=declaration.warehouse,
            work_order=declaration.work_order, declaration=declaration.name, source_progress=declaration.source_progress,
            stock_entry=declaration.stock_entry, status=declaration.status, counted=False, action=None,
            note='Declared physical output awaiting its exact Manufacture receipt. This is not ERP-posted stock and cannot be freed through reservation release.'))
    # Logistics ownership remains in its existing Plan/Manifest/Delivery workflow.
    # These commitments may move through stages; quantities are not added again
    # to the tag's authoritative reserved_qty or Material Run hold totals.
    if ids:
        allocation_specs = [
            ('CFG Kanban Dispatch Allocation', ['state', 'source_company', 'source_warehouse', 'handling_unit',
                'item_code', 'stock_uom', 'allocated_qty', 'dispatch_plan', 'movement_manifest'], ['Reserved']),
            ('CFG Kanban Delivery Allocation', ['state', 'source_warehouse', 'handling_unit', 'item_code',
                'stock_uom', 'allocated_qty', 'delivery_session'], ['Reserved', 'Delivery Pending'])]
        for dt, fields, states in allocation_specs:
            for allocation in _rows(dt, {'handling_unit': ['in', ids], 'state': ['in', states]}, fields):
                delivery = None
                if dt == 'CFG Kanban Delivery Allocation':
                    delivery = frappe.db.get_value('CFG Kanban Delivery Session', allocation.delivery_session,
                        ['name', 'owner', 'selling_company'], as_dict=True)
                    company = delivery.selling_company if delivery else None
                else:
                    company = allocation.source_company
                if (allocation.item_code in hidden or not _visible(reader, dt, allocation, company, fields)
                        or (delivery and not _visible(reader, 'CFG Kanban Delivery Session', delivery, company, ['selling_company']))):
                    notices.append('Some logistics commitments require additional read permission.'); continue
                rows.append(dict(key='allocation:' + allocation.name, name=allocation.name, kind='Logistics reservation',
                    source=allocation.handling_unit, item_code=allocation.item_code, stock_uom=allocation.stock_uom,
                    quantity=flt(allocation.allocated_qty), warehouse=allocation.source_warehouse, status=allocation.state,
                    dispatch_plan=allocation.get('dispatch_plan'), manifest=allocation.get('movement_manifest'),
                    delivery_session=allocation.get('delivery_session'), action=None, counted=False,
                    note='Continue or release this commitment through its original Dispatch Plan/Manifest/Delivery Session. This row is included in tag reserved quantity, not an additional hold.'))
        for line in _rows('CFG Kanban Manifest Line', {'handling_unit': ['in', ids],
                'state': ['in', ['Prepared', 'Dispatch Pending']]}, ['parent', 'state', 'source_company',
                    'source_warehouse', 'handling_unit', 'item_code', 'stock_uom', 'dispatch_qty']):
            if line.item_code in hidden or not _visible(reader, 'CFG Kanban Manifest Line', line, line.source_company,
                    ['handling_unit', 'item_code', 'stock_uom', 'dispatch_qty', 'state', 'source_warehouse']):
                notices.append('Some Manifest commitments require additional read permission.'); continue
            rows.append(dict(key='manifest:' + line.name, name=line.name, kind='Manifest commitment',
                source=line.handling_unit, item_code=line.item_code, stock_uom=line.stock_uom,
                quantity=flt(line.dispatch_qty), warehouse=line.source_warehouse, status=line.state,
                manifest=line.parent, action=None, counted=False,
                note='Prepared/dispatch-pending commitment. Follow its original Manifest; do not add this row again to tag reserved quantity.'))
    balances = []
    for unit in units:
        if unit.item_code in hidden:
            notices.append('Some restricted stock quantities are omitted.'); continue
        if unit.tag_kind == 'Reusable Container':
            continue
        balances.append(dict(source=unit.name, tag=unit.handling_unit_id, item_code=unit.item_code,
            stock_uom=unit.stock_uom, warehouse=unit.current_warehouse, posted_qty=flt(unit.current_qty),
            reserved_qty=flt(unit.reserved_qty), material_hold=held.get(unit.name, 0),
            consume_pending=consumption.get(unit.name, 0),
            after_quantity_holds=max(0, flt(unit.available_qty)-held.get(unit.name, 0)),
            note='Quantity calculation only. Quality, lifecycle, pending certification and ERP posting gates can still block use.'))
    # Reservation history is separate from current hold totals. A release or
    # consumption may cite a different document; never sum per-reference history
    # and misrepresent it as a live owner balance.
    events = []
    if ids:
        ledgers = frappe.get_all(LEDGER, or_filters={'source_handling_unit': ['in', ids], 'destination_handling_unit': ['in', ids]},
            fields=['name', 'owner', 'posting_datetime', 'event_type', 'source_handling_unit', 'destination_handling_unit',
                'source_company', 'destination_company', 'source_reserved_delta', 'destination_reserved_delta',
                'reference_doctype', 'reference_name', 'stock_uom'],
            order_by='posting_datetime desc, name desc', limit_page_length=20)
        reference_fields = {'CFG Kanban Movement Manifest': ['source_company', 'state'],
            'CFG Kanban Delivery Allocation': ['delivery_session', 'state'],
            'CFG Kanban Dispatch Allocation': ['source_company', 'dispatch_plan', 'state'],
            'CFG Certificate Input': ['company', 'certificate_process_run', 'status'],
            TRACE: ['company', 'stock_entry', 'status']}
        for ledger in ledgers:
            company = ledger.source_company if ledger.source_handling_unit in ids else ledger.destination_company
            delta = flt(ledger.source_reserved_delta) if ledger.source_handling_unit in ids else flt(ledger.destination_reserved_delta)
            if not delta or not _visible(reader, LEDGER, ledger, company,
                    ['posting_datetime', 'event_type', 'source_reserved_delta', 'destination_reserved_delta', 'stock_uom']):
                continue
            event = dict(name=ledger.name, event_type=ledger.event_type, on=ledger.posting_datetime,
                delta=delta, stock_uom=ledger.stock_uom)
            dt = ledger.reference_doctype
            if dt in reference_fields and ledger.reference_name and _visible(reader, LEDGER, ledger, company, ['reference_doctype', 'reference_name']):
                fields = reference_fields[dt]
                owner = frappe.db.get_value(dt, ledger.reference_name, ['name', 'owner', *fields], as_dict=True)
                if owner and _visible(reader, dt, owner, company, fields):
                    event['reference_doctype'] = dt
                    event['reference_name'] = owner.name
                    event['details'] = {key: owner.get(key) for key in fields}
            events.append(event)
        if any(b['reserved_qty'] > trace_totals.get(b['source'], 0) + EPS for b in balances):
            notices.append('The tag also has reservations outside editable production traces. Review certification/manifest/delivery owners through their original workflow. Reservation ledger events are history, not additional holds.')
    card_cache = {}
    for row in rows:
        card_name = row.get('card')
        if card_name:
            if card_name not in card_cache:
                card_cache[card_name] = frappe.db.get_value(CARD, card_name,
                    ['name', 'owner', 'active_cycle', 'qr_code'], as_dict=True)
            card = card_cache[card_name]
            if (card and card.active_cycle == row.get('cycle')
                    and _visible(reader, CARD, card, row.get('company') or subject['company'], ['qr_code'])):
                row['owner_scan'] = card.qr_code
    return rows, balances, sorted(set(notices)), events


@frappe.whitelist()
def inspect(scan_value, operator_session_token, page=0, view="All"):
    profile, session = require_operator(operator_session_token, touch_activity=False)
    subject, reader, units = _subject(scan_value, profile, session)
    rows, balances, notices, events = _build(subject, reader, units)
    if view not in ('All', 'Consume Pending'):
        frappe.throw('Choose All or Consume Pending')
    if view == 'Consume Pending':
        rows = [row for row in rows if row['kind'] in ('Consume Pending', 'Use staged in Draft Trace', 'Consume Pending WIP Bin')]
    page = cint(page)
    if page < 0 or page > 10000:
        frappe.throw('Invalid reservation page')
    start = page * PAGE_SIZE
    return dict(subject=subject, balances=balances, rows=rows[start:start+PAGE_SIZE], total=len(rows),
        page=page, has_next=start+PAGE_SIZE < len(rows), notices=notices, events=events)


def _release_facts(scan_value, kind, name, token, lock=False, recorded=None):
    profile, session = require_operator(token, 'override')
    if (profile.get('kanban_role') != 'Supervisor'
            or frappe.db.get_value('Employee', profile.employee, 'status') != 'Active'):
        _deny('Scan an active authorized Supervisor QR to release reservations')
    # A confirmed original event may be read after a bin/Card is reused. That
    # path never releases again and still rechecks current owner permissions.
    subject, reader, units = (dict(kind='Recorded', company=None), Reader(profile, session), []) if recorded else _subject(scan_value, profile, session)
    if kind == 'Release unused Material Run':
        from cfg_kanban.services.material_run_recovery import _context
        if recorded:
            run = frappe.get_doc(MATERIAL_RUN, name)
            execution = frappe.get_doc('CFG Kanban Process Execution', run.process_execution)
        else:
            run, execution, _profile, _session = _context(name, token, lock=lock)
        company = frappe.db.get_value('Work Order', run.work_order, 'company')
        actor = _owner_reader(reader, execution, company)
        affected = (frappe.db.sql('''select name, owner, source_handling_unit, item_code, source_warehouse,
            stock_uom, used_qty, remaining_qty, operation, workstation, status
            from `tabCFG Kanban Operation Material Draw` where material_run=%s
            order by name limit 1001 for update''', name, as_dict=True) if lock else
            _rows(DRAW, {'material_run': name}, ['source_handling_unit', 'item_code', 'source_warehouse',
                'stock_uom', 'used_qty', 'remaining_qty', 'operation', 'workstation', 'status']))
        if len(affected) > LIMIT:
            frappe.throw('Too many affected Material Draws; use the controlled recovery review')
        matching = bool(recorded) or (any(d.source_handling_unit in [u.name for u in units] for d in affected) if subject['kind'] == 'Stock' else run.work_order == subject.get('work_order'))
        if (not matching or not actor or (not recorded and company != subject['company'])
                or not _visible(actor, MATERIAL_RUN, run, company) or not _manager(actor, company)
                or any(not _scope(profile, d) or not _visible(actor, DRAW, d, company,
                    ['source_handling_unit', 'item_code', 'source_warehouse', 'stock_uom', 'used_qty', 'remaining_qty']) for d in affected)):
            _deny('The full Material Run recovery is outside the scanned or authorized scope')
        facts = [dict(name=d.name, source=d.source_handling_unit, item_code=d.item_code,
            warehouse=d.source_warehouse, stock_uom=d.stock_uom, used_qty=flt(d.used_qty),
            quantity=flt(d.remaining_qty)) for d in affected]
    elif kind == 'Cancel Draft reservation':
        line = frappe.db.get_value(LINE, name, ['name', 'parent', 'handling_unit'], as_dict=True)
        if not line:
            frappe.throw('Reservation was not found')
        trace = frappe.get_doc(TRACE, line.parent)
        stock_name = trace.stock_entry or (recorded['affected'][0].get('stock_entry') if recorded else None)
        if not stock_name:
            frappe.throw('This trace no longer owns an ERP Draft. Refresh its reservation history.')
        from cfg_kanban.services import production_trace as trace_service
        if lock:
            trace_service._lock_stock_entry(stock_name)
            trace = trace_service._get_trace(stock_name, for_update=True)
            if not trace or trace.name != line.parent:
                _deny('The original reservation no longer belongs to this ERP Draft')
        stock = frappe.get_doc('Stock Entry', stock_name, for_update=lock)
        matching = bool(recorded) or (line.handling_unit in [u.name for u in units] if subject['kind'] == 'Stock' else stock.work_order == subject.get('work_order'))
        context = frappe.db.get_value(DRAW, {'material_trace_line': name}, ['operation', 'workstation'], as_dict=True)
        if not context and stock.get('cfg_kanban_job_card'):
            context = frappe.db.get_value('Job Card', stock.cfg_kanban_job_card, ['operation', 'workstation'], as_dict=True)
        actor = _owner_reader(reader, context or {}, stock.company)
        line = next((l for l in trace.lines if l.name == name), None)
        if (not matching or not line or line.direction != 'Input' or trace.company != stock.company
                or (not recorded and subject['company'] != stock.company) or not actor
                or not _visible(actor, TRACE, trace, stock.company, ['stock_entry', 'status'])
                or not _visible(actor, LINE, line, stock.company, ['handling_unit', 'qty', 'stock_uom', 'item_code', 'warehouse'])
                or not _stock(actor, stock.name, stock.company) or not _manager(actor, stock.company, stock)):
            _deny()
        facts = [dict(name=line.name, source=line.handling_unit, item_code=line.item_code,
            warehouse=line.warehouse, stock_uom=line.stock_uom, quantity=flt(line.qty),
            stock_entry=stock.name, trace=trace.name, status=line.status, docstatus=stock.docstatus)]
    else:
        _deny('Recorded consumption and posted stock cannot be released with this action')
    if (not _user_values_allowed(reader, 'Stock Entry', 'Warehouse', [f['warehouse'] for f in facts])
            or not _user_values_allowed(reader, 'Stock Entry', 'Item', [f['item_code'] for f in facts])):
        _deny('This material or warehouse is outside the terminal User Permissions')
    from cfg_kanban.services.hidden_items import hidden_item_codes
    if any(f['item_code'] in hidden_item_codes(session.terminal_user) for f in facts):
        _deny('A restricted material requires an authorized material controller')
    from cfg_kanban.services.idempotency import canonical_key
    return dict(subject=subject, action=kind, name=name, affected=facts,
        expected=canonical_key('reservation-preview', kind, name, facts))


@frappe.whitelist()
def preview_release(scan_value, kind, name, operator_session_token):
    result = _release_facts(scan_value, kind, name, operator_session_token)
    if kind == 'Cancel Draft reservation' and (result['affected'][0]['docstatus'] != 0
            or result['affected'][0]['status'] != 'Reserved'):
        frappe.throw('Only a currently reserved Draft input line can be released; Refresh first')
    if kind == 'Release unused Material Run' and not any(f['quantity'] > EPS for f in result['affected']):
        frappe.throw('This Material Run has no unused quantity to release')
    return result


@frappe.whitelist(methods=['POST'])
def release(scan_value, kind, name, reason, event_token, expected, operator_session_token):
    """Explicit supervisor action, revalidated under owning workflow locks."""
    reason = str(reason or '').strip()
    if not reason or len(reason) > 1000 or not event_token or len(str(event_token)) > 100 or not expected:
        frappe.throw('A reason (up to 1000 characters), reviewed quantities and stable request token are required')
    profile, session = require_operator(operator_session_token, 'override')
    from cfg_kanban.services.idempotency import canonical_key
    key = canonical_key('floor-reservation-release', kind, name, event_token)
    fingerprint = canonical_key('floor-reservation-release-details', scan_value, kind, name, reason, expected, profile.employee)
    existing = frappe.db.get_value('CFG Kanban Event', {'idempotency_key': key}, 'payload_json')
    if existing:
        saved = frappe.parse_json(existing)
        if saved.get('fingerprint') != fingerprint:
            frappe.throw('Retry must keep the original reservation, operator and reason')
        _release_facts(scan_value, kind, name, operator_session_token, recorded=saved)
        return dict(status='Released', duplicate=True)
    facts = _release_facts(scan_value, kind, name, operator_session_token, lock=True)
    # Another request may have completed while this request waited for its
    # owning workflow lock. Recheck the event before the changed-state gate.
    events = frappe.db.sql('select payload_json from `tabCFG Kanban Event` where idempotency_key=%s for update', key)
    existing = events[0][0] if events else None
    if existing:
        if frappe.parse_json(existing).get('fingerprint') != fingerprint:
            frappe.throw('Retry must keep the original reservation, operator and reason')
        return dict(status='Released', duplicate=True)
    if facts['expected'] != expected:
        frappe.throw('Reservation quantities or state changed. Refresh and review them again before releasing.')
    if kind == 'Release unused Material Run':
        if not any(row['quantity'] > EPS for row in facts['affected']):
            frappe.throw('This Material Run has no unused quantity to release')
        from cfg_kanban.services.material_run_recovery import recover_material_run, RELEASE
        result = recover_material_run(name, RELEASE, reason, event_token, operator_session_token=operator_session_token)
    else:
        from cfg_kanban.services import production_trace as trace_service
        if facts['affected'][0]['docstatus'] != 0 or facts['affected'][0]['status'] != 'Reserved':
            frappe.throw('Only a currently reserved Draft input line can be released')
        stock_name = facts['affected'][0]['stock_entry']
        stock = frappe.get_doc('Stock Entry', stock_name, for_update=True)
        from cfg_kanban.services.production_cancellation import assert_cycle_not_under_cancellation
        if stock.get('cfg_kanban_cycle'):
            assert_cycle_not_under_cancellation(stock.cfg_kanban_cycle)
        trace_service._cancel_trace_line(stock, name, (profile, session), reason=reason)
        result = dict(status='Released', trace_line=name, stock_entry=stock.name)
    from cfg_kanban.services.events import record
    record('Floor Reservation Released', reference_doctype=LINE if kind == 'Cancel Draft reservation' else MATERIAL_RUN,
        reference_name=name, notes=reason, idempotency_key=key,
        operator=profile.employee, operator_session=session.name, terminal_user=session.terminal_user,
        payload=dict(fingerprint=fingerprint, affected=facts['affected'], action=kind))
    return result
