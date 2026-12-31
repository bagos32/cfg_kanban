"""One held physical destination, separate immutable certification increments.

The original output group is never rewritten to enroll it. Its signed finish
evidence remains valid. Later groups retain their own claims, reports and Repack;
only an ERP-derived pool projection advances after submitted feedback.
"""
import json

import frappe
from frappe.utils import cint, flt

from cfg_kanban.services import certificate_inputs as material
from cfg_kanban.services.idempotency import canonical_key

POOL = 'CFG Certificate Output Pool'
MODE = 'Pending Top-up'
MAX_MEMBERS = 1000


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), default=str)


def _group_projection(group):
    """Copy either a locked Frappe Document or a query row without mutating it."""
    as_dict = getattr(group, 'as_dict', None)
    return frappe._dict(as_dict() if callable(as_dict) else dict(group))


def installed():
    return frappe.db.table_exists(POOL)


def pending(code):
    # The canonical tag/HUT lock must be held by the caller. Keep historical
    # canonical claims and new per-Run claims visible in the same current read.
    return frappe.db.sql("select * from `tabCFG Certificate Output` where tag_code=%s "
        "and status='Pending' and active_tag_key is not null order by claimed_on,name for update",
        code, as_dict=True)


def active(code):
    if not installed():
        return None
    rows = frappe.db.sql('select * from `tabCFG Certificate Output Pool` where active_tag_key=%s for update',
        canonical_key('certificate-output-pool', code), as_dict=True)
    return material._lock(POOL, rows[0].name) if rows else None


def for_group(group):
    if not installed():
        return None
    name = group.get('output_pool')
    if not name:
        # The first Run can have established its repeatable-read snapshot before
        # a later cycle enrolled the destination. A stale plain lookup here could
        # omit its new hold during submitted feedback. Use the unique current read.
        rows = frappe.db.sql('select name from `tabCFG Certificate Output Pool` where root_output=%s for update',
            group.name, as_dict=True)
        name = rows[0].name if rows else None
    return material._lock(POOL, name) if name else None


def members(pool):
    return frappe.db.sql('select * from `tabCFG Certificate Output` where name=%s or output_pool=%s '
        'order by pool_sequence,name for update', (pool.root_output, pool.name), as_dict=True)


class CertificateGenealogyBusyError(frappe.ValidationError):
    """A current contribution read cannot safely wait behind another writer."""


def _genealogy_rows(doctype, filters, fields, current=False):
    if not current:
        return frappe.get_all(doctype, filters=filters, fields=fields, order_by='name asc', limit_page_length=0)
    # A progress request may already have a repeatable-read snapshot before it
    # obtains the physical tag lock. Use current reads for contribution rows so
    # a newly posted genealogy increment cannot hide behind that old snapshot.
    # Do not lock another Certificate Run behind this tag (workers lock Run first).
    clauses, values = [], []
    for field, value in filters.items():
        operator = '='
        if isinstance(value, (list, tuple)):
            operator, value = value
            if operator != '>':
                frappe.throw('Unsupported genealogy comparison')
        clauses.append('`'+field+'`'+operator+'%s')
        values.append(value)
    try:
        return frappe.db.sql('select '+','.join('`'+field+'`' for field in fields)+
            ' from `tab'+doctype+'` where '+' and '.join(clauses)+
            ' order by name /* certificate genealogy current */ for update nowait', tuple(values), as_dict=True)
    except Exception as error:
        # MariaDB/MySQL report NOWAIT contention as 1205/3572. Frappe can wrap
        # the driver error; keep unrelated database/programming failures intact.
        cause = error
        for _ in range(4):
            args = getattr(cause, 'args', ())
            if args and args[0] in (1205, 3572):
                raise CertificateGenealogyBusyError(
                    'Receiving stock genealogy is being updated. Review the tag again before confirming.') from error
            nested = args[0] if args and isinstance(args[0], BaseException) else None
            cause = getattr(cause, '__cause__', None) or nested
            if cause is None:
                break
        raise


def _source_orders(unit, seen=None, evidence=None, current=False):
    """Use actual genealogy; never infer a WO from Item or a similar tag."""
    seen = set(seen or ())
    if unit.name in seen or len(seen) >= 32:
        frappe.throw('Source Work Order genealogy is ambiguous; use a separate output tag')
    seen.add(unit.name)
    if evidence is not None:
        evidence.append(dict(kind='stock', **{key: unit.get(key) for key in (
            'name', 'handling_unit_id', 'inventory_company', 'item_code', 'stock_uom', 'current_warehouse',
            'current_qty', 'reserved_qty', 'identity_state', 'quality_state', 'batch_no', 'expiry_date',
            'process_certificate_set', 'parent_handling_unit', 'origin_reference_doctype',
            'origin_reference_name', 'origin_reference_row', 'work_order', 'modified')}))
    # work_order on a Handling Unit is an editable context hint. It cannot be
    # the sole authority for sharing physical material across certification Runs.
    orders = set()
    origin_type, origin = unit.get('origin_reference_doctype'), unit.get('origin_reference_name')
    if origin and origin_type == 'Stock Entry':
        entry = frappe.get_doc('Stock Entry', origin)
        if entry.docstatus != 1:
            frappe.throw('Source stock document is not submitted')
        if evidence is not None:
            evidence.append(dict(kind='stock-entry', name=entry.name, docstatus=entry.docstatus,
                work_order=entry.get('work_order'), modified=entry.get('modified')))
        if entry.get('work_order'):
            orders.add(entry.work_order)
    elif origin and origin_type == material.RUN:
        source_run = frappe.get_doc(material.RUN, origin)
        for claim in material.inputs(source_run):
            if claim.status != 'Cancelled':
                orders.update(_claim_orders(claim, seen, evidence, current))
    parents = {unit.get('parent_handling_unit')}
    if origin_type == material.HU:
        parents.add(origin)
    for parent in sorted(parents - {None, '', unit.name}):
        orders.update(_source_orders(frappe.get_doc(material.HU, parent), seen, evidence, current))
    # A tag's original WO is not proof that later top-ups came from that WO.
    # Include every retained production/certification contribution. Ambiguous
    # mixed-origin stock is deliberately ineligible for this same-WO feature.
    for row in _genealogy_rows(material.DECLARATION, {'handling_unit': unit.name, 'status': 'Posted'},
            ['name', 'work_order'], current):
        if evidence is not None:
            evidence.append(dict(row))
        if row.work_order:
            orders.add(row.work_order)
    if frappe.db.table_exists('CFG Kanban Production Output Claim'):
        for row in _genealogy_rows('CFG Kanban Production Output Claim', {'stock_tag': unit.name, 'status': 'ERP Posted'},
                ['name', 'work_order'], current):
            if evidence is not None:
                evidence.append(dict(row))
            if row.work_order:
                orders.add(row.work_order)
    runs = {row.certificate_process_run for row in _genealogy_rows(material.OUTPUT,
        {'handling_unit': unit.name, 'status': 'ERP Posted'}, ['certificate_process_run'], current)}
    runs.discard(origin if origin_type == material.RUN else None)
    for name in sorted(runs):
        for claim in material.inputs(frappe.get_doc(material.RUN, name)):
            if claim.status != 'Cancelled':
                orders.update(_claim_orders(claim, seen, evidence, current))
    if frappe.db.table_exists('CFG Kanban Handling Unit Quantity Ledger'):
        for row in _genealogy_rows('CFG Kanban Handling Unit Quantity Ledger',
                {'destination_handling_unit': unit.name, 'destination_qty_delta': ['>', 0]},
                ['name', 'source_handling_unit', 'destination_qty_delta', 'reference_doctype', 'reference_name'], current):
            if evidence is not None:
                evidence.append(dict(row))
            if row.source_handling_unit and row.source_handling_unit != unit.name:
                orders.update(_source_orders(frappe.get_doc(material.HU, row.source_handling_unit), seen, evidence, current))
    if unit.get('work_order') and orders and unit.work_order not in orders:
        frappe.throw('Tag Work Order differs from its actual stock genealogy; reconcile first')
    return orders


def _claim_orders(claim, seen=None, evidence=None, current=False):
    if claim.source_declaration:
        declaration = frappe.get_doc(material.DECLARATION, claim.source_declaration)
        if evidence is not None:
            evidence.append(dict(kind='declaration', **{key: declaration.get(key) for key in (
                'name', 'work_order', 'company', 'item_code', 'stock_uom', 'warehouse', 'qty',
                'planned_batch', 'source_progress', 'source_material_run', 'physical_container',
                'tag_code', 'container_code', 'bundle_increments_json', 'output_certificate_data_json')}))
        return {declaration.work_order} - {None, ''}
    name = claim.source_handling_unit or claim.bound_handling_unit
    if not name:
        return set()
    unit = frappe.get_doc(material.HU, name)
    orders = _source_orders(unit, seen, evidence, current)
    snapshot = frappe.parse_json(claim.source_snapshot_json or '{}')
    if snapshot.get('work_order') and snapshot['work_order'] not in orders:
        frappe.throw('Source Work Order differs from its captured genealogy; reconcile first')
    return orders


def _scope(run, result_set, batch, expiry):
    from cfg_kanban.services import certificate_data as capture
    from cfg_kanban.services import finished_certificate_model as finished
    orders, inherited = set(), []
    claims = [row for row in material.inputs(run) if row.status != 'Cancelled'
        and flt(row.qty)-flt(row.released_qty) > material.model.EPS]
    if not claims:
        frappe.throw('A shared pending output requires exact source claims')
    for claim in claims:
        found = _claim_orders(claim)
        if len(found) != 1:
            frappe.throw('Every source must prove the same original Work Order; use a separate output tag')
        orders.update(found)
        source = (frappe.get_doc(material.DECLARATION, claim.source_declaration) if claim.source_declaration
            else frappe.get_doc(material.HU, claim.source_handling_unit or claim.bound_handling_unit))
        payload = source.get('output_certificate_data_json') if claim.source_declaration else source.get('inherited_certificate_data_json')
        inherited.append(capture.checked(finished.checked, frappe.parse_json(payload))['fields'] if payload else [])
    if len(orders) != 1:
        frappe.throw('Pending output top-ups require the same original production Work Order')
    order = frappe.get_doc('Work Order', next(iter(orders)))
    if order.docstatus != 1 or (order.company, order.production_item) != (run.company, run.item_code):
        frappe.throw('Original production Work Order must be submitted for this exact Company and Item')
    for fields in inherited[1:]:
        capture.checked(finished.require_compatible, inherited[0], fields)
    return dict(work_order=next(iter(orders)), company=run.company, item_code=run.item_code,
        stock_uom=run.stock_uom, kanban_master=run.kanban_master, operation=run.operation,
        posting_mode=run.posting_mode,
        source_warehouse=run.source_warehouse, output_warehouse=run.output_warehouse,
        result_certificate_set=result_set, output_batch=batch or '', printed_expiry=str(expiry or '')[:10],
        schema=capture.schema_for(run), inherited_fields=finished.shared(inherited[0]))


def _assert_scope(pool, run, result_set, batch, expiry):
    if _json(_scope(run, result_set, batch, expiry)) != pool.scope_json:
        frappe.throw('Pending tag requires the same WO, Company, Item, UOM, operation, warehouses, '
            'Batch, certificate revision, shared inherited fields and expiry; use a separate output tag')


def join(run, code, result_set, batch, expiry, prior, profile=None, session=None, destination_review=None):
    """Called only under the existing canonical identity lock, before any report."""
    if not installed():
        frappe.throw('This output tag is claimed by another certification work. Migrate CFG Kanban before sharing it')
    master = frappe.get_doc('CFG Kanban Master', run.kanban_master)
    if not (run.unified_inputs and cint(master.get('certificate_process_finish_once'))):
        frappe.throw('This output tag is claimed by another certification work. Enable Finish Once before sharing it')
    if run.posting_mode != master.certificate_process_posting_mode:
        frappe.throw('Restore the saved Certificate posting policy before sharing this pending tag')
    if cint(frappe.db.get_value('Item', run.item_code, 'has_serial_no')):
        frappe.throw('Serial-controlled output needs separate exact serial tags; pending tag sharing is not supported')
    # A second physical writer must not append until every earlier writer has
    # finished. Do not lock other Runs behind the physical identity lock.
    from cfg_kanban.services.certificate_deferred import assert_finished_evidence
    names = {row.certificate_process_run for row in prior}
    states = frappe.get_all(material.RUN, filters={'name': ['in', sorted(names)]},
        fields=['name', 'status', 'deferred_settlement', 'physical_finished_on', 'inputs_closed', 'settlement_state'],
        limit_page_length=0)
    if len(states) != len(names):
        frappe.throw('An earlier certification Run is missing; reconcile this tag')
    for previous in states:
        if not (previous.get('deferred_settlement') and previous.get('physical_finished_on') and previous.inputs_closed):
            frappe.throw('Finish Physical Certification on the earlier Run before adding another cycle to this tag')
        if previous.status not in ('Awaiting Source ERP Stock', 'Awaiting ERP Settlement', 'Awaiting ERP Submission') or previous.get('settlement_state') == 'Failed':
            frappe.throw('Resolve the earlier certification settlement failure or recovery before adding to this tag')
    # Enrollment already proved earlier members finished in sequence. Batch-read
    # their current states, then verify only the latest writer's signed evidence
    # instead of re-reading every historical report on each floor scan.
    tail = max(prior, key=lambda row: (cint(row.pool_sequence), row.name))
    assert_finished_evidence(frappe.get_doc(material.RUN, tail.certificate_process_run))
    pool = active(code)
    if not pool:
        if len(prior) != 1:
            frappe.throw('Pending tag claims are ambiguous; reconcile before adding output')
        root = material._lock(material.OUTPUT, prior[0].name)
        first = frappe.get_doc(material.RUN, root.certificate_process_run)
        scope = _scope(first, root.result_certificate_set, root.output_batch, root.printed_expiry)
        if _json(_scope(run, result_set, batch, expiry)) != _json(scope):
            frappe.throw('Pending output top-ups require compatible contents from the same original Work Order')
        if root.handling_unit and _source_orders(frappe.get_doc(material.HU, root.handling_unit)) != {scope['work_order']}:
            frappe.throw('Existing destination stock must prove the same original Work Order before sharing its pending tag')
        certificate_set = frappe.get_doc('CFG Process Certificate Set', result_set)
        for member in certificate_set.members:
            if frappe.db.get_value('CFG Process Certificate Type', member.certificate_type, 'merge_policy') == 'Block Merge':
                frappe.throw('Certificate policy blocks this top-up; use a separate output tag')
        # Verify the root's saved unused-tag or existing-stock projection before
        # creating coordination state. This does not change its signed evidence.
        material._validate_outputs(first)
        pool = frappe.get_doc(dict(doctype=POOL, status='Held', tag_code=code,
            active_tag_key=canonical_key('certificate-output-pool', code), root_output=root.name,
            work_order=scope['work_order'], company=run.company, scope_json=_json(scope),
            handling_unit=root.handling_unit, current_qty=flt(root.output_tag_qty_before),
            current_identity_json=root.output_identity_snapshot))
        with material.writing():
            pool.insert(ignore_permissions=True)
    _assert_scope(pool, run, result_set, batch, expiry)
    rows = members(pool)
    if len(rows) >= MAX_MEMBERS:
        frappe.throw('This pending tag has reached its increment limit; settle it or use a separate tag')
    sequence = max([cint(row.pool_sequence) for row in rows] or [0])+1
    group = frappe.get_doc(dict(doctype=material.OUTPUT, status='Pending', certificate_process_run=run.name,
        company=run.company, tag_code=code, active_tag_key=canonical_key('certificate-output-member', run.name, code),
        output_pool=pool.name, pool_sequence=sequence, output_tag_mode=MODE,
        result_certificate_set=result_set, output_batch=batch, printed_expiry=expiry,
        handling_unit=pool.handling_unit, output_tag_qty_before=pool.current_qty,
        output_identity_snapshot=pool.current_identity_json,
        destination_acknowledgement_json=_json(destination_review) if destination_review else None))
    from frappe.utils import now_datetime
    group.claimed_on = now_datetime()
    validate_destination(run, group, pool)
    with material.writing():
        group.insert(ignore_permissions=True)
    material.record('Certificate Pending Output Joined', cycle=run.kanban_cycle, card=run.kanban_card,
        reference_doctype=material.OUTPUT, reference_name=group.name,
        operator=profile.employee if profile else run.get('started_by_operator'),
        operator_session=session.name if session else run.get('operator_session'),
        terminal_user=session.terminal_user if session else None,
        payload=dict(pool=pool.name, sequence=sequence, work_order=pool.work_order, tag_code=code))
    return group


def assert_values(run, group, values):
    pool = for_group(group)
    if not pool:
        return
    from cfg_kanban.services import certificate_data as capture
    root = frappe.get_doc(material.OUTPUT, pool.root_output)
    saved = capture.unpack(root.get('certificate_data_json'))
    capture.checked(capture.model.require_compatible, capture.schema_for(run), saved.get('values', {}), values)


def validate_destination(run, group, pool=None):
    pool = pool or for_group(group)
    if not pool:
        frappe.throw('Shared pending output coordination is missing; reconcile before continuing')
    if pool.status != 'Held' or pool.tag_code != group.tag_code or pool.company != run.company:
        frappe.throw('Shared pending output hold changed; reconcile before continuing')
    _assert_scope(pool, run, group.result_certificate_set, group.output_batch, group.printed_expiry)
    if pool.handling_unit:
        if group.handling_unit and group.handling_unit != pool.handling_unit:
            frappe.throw('Shared output HUT differs from the original physical destination')
        projection = _group_projection(group)
        projection.update(handling_unit=pool.handling_unit, output_tag_mode='Merge Existing',
            output_tag_qty_before=pool.current_qty, output_identity_snapshot=pool.current_identity_json)
        return material._merge_output(run, projection)[0]
    from cfg_kanban.services.certificate_process import _validate_pending_unused_output_tag
    _validate_pending_unused_output_tag(group.tag_code)
    return None


def waiting(run):
    for group in material.outputs(run):
        pool = for_group(group)
        if not pool or group.name == pool.root_output:
            continue
        for row in members(pool):
            if row.name != group.name and cint(row.pool_sequence) < cint(group.pool_sequence) and row.status != 'ERP Posted':
                if row.status != 'Cancelled':
                    return 'Waiting for earlier certification increment ' + row.certificate_process_run + ' on tag ' + pool.tag_code + '. The whole tag remains blocked.'
    return None


def allows_activation(pool, group_name):
    if not group_name:
        return False
    rows = members(pool)
    selected = next((row for row in rows if row.name == group_name and row.status == 'Pending'), None)
    return bool(selected and not any(row.status == 'Pending' and cint(row.pool_sequence) < cint(selected.pool_sequence) for row in rows))


def held_units(names):
    if not installed() or not names:
        return []
    return frappe.db.sql('select * from `tabCFG Certificate Output Pool` where handling_unit in ('+
        ','.join(['%s']*len(names))+") and status='Held' and active_tag_key is not null for update",
        tuple(names), as_dict=True)


def released(run, group, output, quantity):
    pool = for_group(group)
    if not pool:
        return
    if pool.status != 'Held' or not any(row.name == group.name for row in members(pool)):
        frappe.throw('Shared output settlement no longer owns its pending destination')
    if not allows_activation(pool, group.name):
        # release_outputs has already marked this exact group ERP Posted.
        rows = members(pool)
        if any(row.status == 'Pending' and cint(row.pool_sequence) < cint(group.pool_sequence) for row in rows):
            frappe.throw('An earlier physical increment must settle first')
    before = flt(pool.current_qty)
    output.reload()
    if (pool.handling_unit and pool.handling_unit != output.name) or abs(flt(output.current_qty)-before-flt(quantity)) > material.model.EPS:
        frappe.throw('Shared tag settlement quantity differs from its exact posted increment')
    projection = _group_projection(group)
    projection.update(handling_unit=output.name)
    _, snapshot = material._merge_output(run, projection, check_snapshot=False)
    frappe.db.set_value(material.OUTPUT, group.name, 'settlement_qty_before', before)
    pool.db_set(dict(handling_unit=output.name, current_qty=output.current_qty, current_identity_json=_json(snapshot)))
    remaining = [row for row in members(pool) if row.status == 'Pending']
    if not remaining:
        pool.db_set(dict(status='Settled', active_tag_key=None))
    else:
        next_run = frappe.get_doc(material.RUN, remaining[0].certificate_process_run)
        if next_run.get('physical_finished_on') and next_run.get('deferred_settlement'):
            from cfg_kanban.services.certificate_deferred import schedule
            schedule(next_run.name)


def cancellation_blocker(run):
    from cfg_kanban.services.output_declarations import lock_identity
    for code in sorted({row.tag_code for row in material.outputs(run)}):
        lock_identity(code)
    for group in material.outputs(run):
        pool = for_group(group)
        if pool and any(row.status != 'Cancelled' and cint(row.pool_sequence) > cint(group.pool_sequence) for row in members(pool)):
            return 'This output has later physical increments on tag ' + pool.tag_code + '. Reconcile/cancel those later increments first.'
    return None


def cancelled(group, reversed_stock=False):
    pool = for_group(group)
    if not pool:
        return
    rows = members(pool)
    if reversed_stock:
        unit = frappe.get_doc(material.HU, pool.handling_unit) if pool.handling_unit else None
        pool.db_set(dict(status='Reconciled', active_tag_key=None,
            current_qty=flt(unit.current_qty) if unit else 0, current_identity_json=None))
    elif not any(row.status == 'Pending' for row in rows):
        pool.db_set(dict(status='Settled' if any(row.status == 'ERP Posted' for row in rows) else 'Cancelled', active_tag_key=None))


def display(group):
    """Read-only, scoped by the already-authorized Run; no private pool data."""
    if not installed():
        return {}
    facts = frappe.db.get_value(POOL, group.get('output_pool') or {'root_output': group.name},
        ['name', 'status'], as_dict=True)
    return dict(shared_pending_output=facts.name, tag_held=facts.status == 'Held') if facts else {}
