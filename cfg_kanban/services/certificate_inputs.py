"""Identified pending/posted inputs for the existing Certificate Process runtime.

Declarations are not stock. Binding runs inside exact Manufacture feedback, before
its transaction commits. Final Repack guards also run on native ERP submission.
"""
import contextlib
import contextvars
import json

import frappe
from frappe.utils import cint, flt, now_datetime

from cfg_kanban.services import certificate_input_model as model
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.logistics_foundation import assert_erp_stock, post_quantity_event

INPUT = 'CFG Certificate Input'
OUTPUT = 'CFG Certificate Output'
RUN = 'CFG Process Certificate Run'
PROGRESS = 'CFG Certificate Process Progress'
DECLARATION = 'CFG Kanban Output Declaration'
HU = 'CFG Kanban Handling Unit'
ACTIVE = ('Pending ERP', 'Reserved', 'Consumed')
ACTIVATING = contextvars.ContextVar('cfg_certificate_output_activation', default=None)
WRITING = contextvars.ContextVar('cfg_certificate_controlled_write', default=False)


@contextlib.contextmanager
def writing():
    mark=WRITING.set(True)
    try:yield
    finally:WRITING.reset(mark)


def enabled(run):
    return bool(getattr(run, 'unified_inputs', 0))


def _checked(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as error:
        frappe.throw(str(error))


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), default=str)


def _lock(doctype, name):
    rows = frappe.db.sql('select * from `tab' + doctype + '` where name=%s for update', name, as_dict=True)
    if not rows:
        frappe.throw('The selected material identity no longer exists')
    doc=frappe.get_doc(doctype,name)
    doc.update(rows[0])
    return doc


def inputs(run):
    return frappe.get_all(INPUT, filters={'certificate_process_run': run.name}, fields=['*'],
                          order_by='sequence asc, name asc', limit_page_length=0)


def outputs(run):
    return frappe.get_all(OUTPUT, filters={'certificate_process_run': run.name, 'status': ['!=', 'Cancelled']},
                          fields=['*'], order_by='creation asc, name asc', limit_page_length=0)


def progress_allocations(run):
    result = []
    for row in frappe.get_all(PROGRESS, filters={'certificate_process_run': run.name, 'status': ['!=', 'Cancelled']},
                              fields=['input_allocations_json', 'output_group'], order_by='sequence asc', limit_page_length=0):
        for allocation in frappe.parse_json(row.input_allocations_json or '[]'):
            result.append(dict(allocation, output_group=row.output_group))
    return result


def assert_scope(run, profile):
    from cfg_kanban.services.adhoc_tasks import company_allowed
    if not company_allowed(profile, run.company):
        frappe.throw('Certificate Company is outside this operator scope', frappe.PermissionError)
    from cfg_kanban.services.production_cancellation import assert_cycle_not_under_cancellation
    assert_cycle_not_under_cancellation(run.kanban_cycle)


def _pending_source(run, scan, lock=False):
    from cfg_kanban.services.output_declarations import canonical_output_code, identity_key
    code = canonical_output_code(scan)
    if frappe.db.table_exists('CFG Kanban Production Output Claim'):
        from cfg_kanban.services.production_output_topups import assert_identity_available
        assert_identity_available(code)
    names = frappe.get_all(DECLARATION, filters={'status': ['in', ['Declared', 'Bound to Draft']]},
        or_filters={'active_tag_key': identity_key(code), 'active_container_key': identity_key(code)}, pluck='name', limit_page_length=2)
    if len(names) > 1:
        frappe.throw('This identity matches several declarations; reconcile before selecting it')
    if not names:
        return None
    declaration = _lock(DECLARATION, names[0]) if lock else frappe.get_doc(DECLARATION, names[0])
    if declaration.status not in ('Declared', 'Bound to Draft'):
        frappe.throw('Declared source changed; rescan its current stock identity')
    source_master = frappe.get_doc('CFG Kanban Master', declaration.kanban_master)
    if not cint(source_master.get('enable_certification_output_handoff')) or not declaration.get('source_progress'):
        frappe.throw('This declaration has no approved exact production handoff. Configure and declare its production Progress first')
    expected = (run.company, run.item_code, run.stock_uom, run.source_warehouse)
    actual = (declaration.company, declaration.item_code, declaration.stock_uom, declaration.warehouse)
    if actual != expected:
        frappe.throw('Declared source does not match this Company, Item, Stock UOM or Warehouse')
    order = frappe.get_doc('Work Order', declaration.work_order)
    from cfg_kanban.services.output_declarations import validate_bundle_sources
    evidence=validate_bundle_sources(declaration,order,current=lock)
    production=evidence[0]['progress']
    if order.docstatus!=1 or order.status in ('Cancelled','Stopped'):
        frappe.throw('Original production evidence is not valid for this handoff')
    if cint(run.item_batch_controlled) and not declaration.get('planned_batch'):
        frappe.throw('Declare the planned Batch before certifying this Batch-controlled output')
    claimed = sum(flt(row.qty) for row in frappe.db.sql(
        'select qty-released_qty as qty from `tabCFG Certificate Input` where source_declaration=%s and status in (%s,%s,%s) for update',
        (declaration.name, *ACTIVE), as_dict=True)) if lock else sum(flt(row.qty)-flt(row.released_qty) for row in frappe.get_all(
            INPUT, filters={'source_declaration': declaration.name, 'status': ['in', ACTIVE]}, fields=['qty','released_qty'], limit_page_length=0))
    return dict(kind='Declared Output', declaration=declaration, source_identity=canonical_key('certificate-physical-source',DECLARATION,declaration.name), code=code, available=max(0, flt(declaration.qty)-claimed),
                unit=None, batch=declaration.get('planned_batch'), certificate_set=None,
                source_progress=production.name, source_material_run=production.material_run,
                physical_container=declaration.physical_container)


def resolve_source(run, scan, lock=False):
    pending = _pending_source(run, scan, lock)
    if pending:
        return pending
    from cfg_kanban.services.operation_material_runs import _resolve_material_source, _operationally_available_source_qty
    from cfg_kanban.services.certificate_process import _validate_source_unit
    unit, container = _resolve_material_source(scan)
    if lock:
        original = unit.name
        locked={name:_lock(HU,name) for name in sorted({original,*([container.name] if container else [])})}
        unit, resolved_container = _resolve_material_source(scan)
        if unit.name != original:
            frappe.throw('The container occupancy changed during confirmation; rescan')
        unit=locked[original]
        if container:
            container=locked[container.name]
            # Membership uses Loaded/Unloaded; Active belongs to the stock identity.
            # Keep a current locking read so a stale preview cannot substitute a fill.
            memberships=frappe.db.sql(
                "select content_handling_unit from `tabCFG Kanban Container Content` "
                "where container_handling_unit=%s and state='Loaded' for update",
                container.name,as_dict=True)
            if len(memberships)!=1 or memberships[0].content_handling_unit!=unit.name:
                frappe.throw('The physical container now has different contents; rescan')
            from cfg_kanban.services.container_contents import validate_production_container_location
            validate_production_container_location(container,unit)
        if unit.identity_state!='Active' or unit.quality_state!='Released':
            frappe.throw('The locked source is no longer Active and Released')
    _validate_source_unit(run, unit)
    declaration=frappe.db.get_value(DECLARATION,{'handling_unit':unit.name,'status':'Posted'},'name')
    if frappe.db.table_exists('CFG Kanban Production Output Claim'):
        from cfg_kanban.services.production_output_topups import has_history
        if has_history(unit.name):declaration=None
    source_identity=canonical_key('certificate-physical-source',DECLARATION,declaration) if declaration else canonical_key('certificate-physical-source',HU,unit.name)
    return dict(kind='ERP Stock', declaration=None, source_identity=source_identity, code=unit.handling_unit_id,
                available=_operationally_available_source_qty(unit), unit=unit,
                batch=unit.batch_no, certificate_set=unit.get('process_certificate_set'),
                physical_container=container.name if container else None)


@frappe.whitelist(methods=["POST"])
def preview_certificate_input(cycle_name, scan_value, qty, operator_session_token=None,
                              barcode_scan_event=None, barcode_verification=None):
    from cfg_kanban.services.certificate_process import _locked_run, _require_run_operator
    run = _locked_run(cycle_name)
    profile, session = _require_run_operator(run, operator_session_token, 'start')
    assert_scope(run, profile)
    if not enabled(run) or run.status != 'Ready':
        frappe.throw('This Certificate Process is not ready to select shared inputs')
    quantity = _checked(model.positive, qty)
    source = resolve_source(run, scan_value)
    if quantity > source['available'] + model.EPS:
        frappe.throw('Requested quantity exceeds this exact source availability')
    from cfg_kanban.services.certificate_item_barcode import preview_verification
    barcode_evidence = preview_verification(run, source, barcode_scan_event, barcode_verification, profile, session)
    return dict(scan_value=scan_value, source_identity=source['source_identity'], source_code=source['code'], source_kind=source['kind'], qty=quantity,
                expiry_date=str(source['unit'].expiry_date)[:10] if source['unit'] and source['unit'].get('expiry_date') else None,
                available_qty=source['available'], batch_no=source['batch'], stock_uom=run.stock_uom,
                source_declaration=source['declaration'].name if source['declaration'] else None, **barcode_evidence)


def start_inputs(run, master, rows, event_token, profile, session, output_destination=None):
    from cfg_kanban.services import certificate_process as process
    assert_scope(run, profile)
    if not isinstance(event_token, str) or not event_token.strip():
        frappe.throw('A stable Start token is required')
    rows = _checked(model.normalise_sources, frappe.parse_json(rows) if isinstance(rows, str) else rows)
    fingerprint = canonical_key('certificate-shared-inputs', rows)
    if output_destination:
        fingerprint = canonical_key(fingerprint, frappe.parse_json(output_destination))
    if run.status != 'Ready':
        if run.start_fingerprint == fingerprint and run.status not in ('Cancelled', 'Exception'):
            return
        frappe.throw('This Run already started with different material selections; review its saved inputs')
    total = sum(row['qty'] for row in rows)
    if frappe.db.get_value('UOM',run.stock_uom,'must_be_whole_number') and any(abs(row['qty']-round(row['qty']))>model.EPS for row in rows):
        frappe.throw('Use whole quantities for this Stock UOM')
    if total > flt(run.planned_qty) + model.EPS or (not cint(master.certificate_process_allow_partial_qty) and abs(total-flt(run.planned_qty)) > model.EPS):
        frappe.throw('Selected quantities must fit this Card quantity and partial-quantity policy')
    # Lock canonical source identities in deterministic order, regardless of UI order.
    previews = {row['scan_value']: resolve_source(run,row['scan_value']) for row in rows}
    from cfg_kanban.services.exact_sales_identity import validate_previews
    validate_previews(previews.values())
    def order_key(row):
        source=previews[row['scan_value']]
        return (source['kind'],source['declaration'].name if source['declaration'] else source['unit'].name)
    resolved = {}
    for row in sorted(rows,key=order_key):
        current=resolve_source(run,row['scan_value'],lock=True)
        previous=previews[row['scan_value']]
        old_identity=(previous['kind'],previous['declaration'].name if previous['declaration'] else previous['unit'].name)
        new_identity=(current['kind'],current['declaration'].name if current['declaration'] else current['unit'].name)
        if old_identity!=new_identity:frappe.throw('The source changed during selection; rescan its current identity')
        resolved[row['scan_value']]=current
    # Check EVERY selected physical lot before creating any claim or reservation.
    from cfg_kanban.services import certificate_item_barcode
    barcode_evidence = {row['scan_value']: certificate_item_barcode.validate_verification(
        run, resolved[row['scan_value']], row.get('barcode_verification'), profile, session
    ) for row in rows}
    identities, batches, result_sets = set(), set(), set()
    selected = []
    for index, row in enumerate(rows, 1):
        source = resolved[row['scan_value']]
        if row.get('source_identity') and row['source_identity']!=source['source_identity']:
            frappe.throw('The scanned container/tag has different contents now; remove the stale input and rescan')
        identity = (source['kind'], source['declaration'].name if source['declaration'] else source['unit'].name)
        if identity in identities:
            frappe.throw('Two scans identify the same physical material; use one total quantity')
        identities.add(identity)
        if row['qty'] > source['available'] + model.EPS:
            frappe.throw('This source was claimed elsewhere; rescan its current available quantity')
        batches.add(source['batch'] or '')
        if source['unit']:
            process._validate_certificate_requirements(master, source['unit'])
            process._validate_retain_evidence(master, source['unit'])
            assert_erp_stock(source['unit'], run.source_warehouse, row['qty'])
        else:
            if process._requirement_rows(master) or any(value.action == 'Retain' for value in master.certificate_output_rules):
                frappe.throw('Pending output cannot prove source certificate gates/Retain rules. Post that source first')
        result = process._result_certificate_set(master, source['certificate_set'])
        result_sets.add(result.name)
        selected.append((index, row, source, result.name))
    if len(batches) != 1 or len(result_sets) != 1:
        frappe.throw('One certification work requires compatible source Batches and resulting Certificate Sets. Do not pool incompatible sources')
    if len(selected) > 1 and any(value.action == 'Retain' for value in master.certificate_output_rules):
        frappe.throw('Retain rules require one exact source certificate identity in this work')
    from cfg_kanban.services.certificate_output_preview import accept_start
    destination_review = accept_start(run, rows, resolved, output_destination, profile, session)
    for index, row, source, result_set in selected:
        doc = dict(doctype=INPUT, status='Reserved' if source['unit'] else 'Pending ERP',
            certificate_process_run=run.name, company=run.company, item_code=run.item_code, stock_uom=run.stock_uom,
            source_kind=source['kind'], source_code=source['code'], qty=row['qty'], sequence=index,
            source_declaration=source['declaration'].name if source['declaration'] else None,
            source_progress=source.get('source_progress'), source_material_run=source.get('source_material_run'),
            source_handling_unit=source['unit'].name if source['unit'] else None,
            physical_container=source['physical_container'], source_warehouse=run.source_warehouse,
            source_batch=source['batch'], source_certificate_set=source['certificate_set'], result_certificate_set=result_set,
            bound_handling_unit=source['unit'].name if source['unit'] else None,
            bound_stock_entry=(source['unit'].get('origin_reference_name') if source['unit'] and source['unit'].get('origin_reference_doctype')=='Stock Entry' else None),
            bound_stock_entry_detail=source['unit'].get('origin_reference_row') if source['unit'] else None,
            bound_certificate_set=source['certificate_set'], picked_on=now_datetime(), operator=profile.employee,
            operator_session=session.name, terminal_user=session.terminal_user,
            idempotency_key=canonical_key('certificate-input', run.name, index),
            item_barcode_evidence_json=_json(barcode_evidence[row['scan_value']]) if barcode_evidence[row['scan_value']] else None,
            source_snapshot_json=_json(source['declaration'].as_dict() if source['declaration'] else source['unit'].as_dict()))
        claim = frappe.get_doc(doc)
        with writing():
            claim.insert(ignore_permissions=True)
        if source['unit']:
            _quantity_event('Reserve', claim, row['qty'], 'pick', profile=profile, session=session)
        record('Certificate Material Claimed', cycle=run.kanban_cycle, card=run.kanban_card,
               qty=row['qty'], reference_doctype=INPUT, reference_name=claim.name,
               operator=profile.employee, operator_session=session.name,
               payload={'source_kind': source['kind'], 'source_declaration': claim.source_declaration,
                        'source_handling_unit': claim.source_handling_unit})
    if destination_review:
        run.db_set('output_destination_json', _json(destination_review))
    run.db_set(dict(status='In Progress', selected_qty=total, source_batch=next(iter(batches)) or None,
        source_handling_unit=selected[0][2]['unit'].name if selected[0][2]['unit'] else None,
        source_certificate_set=selected[0][2]['certificate_set'], result_certificate_set=next(iter(result_sets)),
        start_fingerprint=fingerprint, started_on=now_datetime(), started_by_operator=profile.employee, operator_session=session.name))
    cycle = frappe.get_doc('CFG Kanban Cycle', run.kanban_cycle)
    process.set_cycle_state(cycle, 'In Production', event_type='Certificate Process Started', reference_doctype=RUN, reference_name=run.name)
    process.transition_card(frappe.get_doc('CFG Kanban Card', run.kanban_card), 'In Production', event_type='Certificate Process Started', cycle=run.kanban_cycle)


def _quantity_event(kind, claim, qty, suffix, profile=None, session=None, destination=None):
    return post_quantity_event(event_type=kind, qty=qty, stock_uom=claim.stock_uom,
        idempotency_key=canonical_key('certificate-input-'+suffix, claim.name),
        source_handling_unit=claim.bound_handling_unit, destination_handling_unit=destination,
        item_code=claim.item_code, batch_no=claim.source_batch, source_company=claim.company,
        destination_company=claim.company if destination else None, source_warehouse=claim.source_warehouse,
        reference_doctype=INPUT, reference_name=claim.name, operator=profile.employee if profile else claim.operator,
        operator_session=session.name if session else claim.operator_session,
        reason='Certificate Process '+claim.certificate_process_run+' '+suffix)


def _binding_facts(claim):
    declaration = _lock(DECLARATION, claim.source_declaration)
    entry = frappe.get_doc('Stock Entry', declaration.stock_entry) if declaration.stock_entry else frappe._dict()
    from cfg_kanban.services.production_trace import _get_trace
    trace = _get_trace(entry.name) if entry.get('name') else None
    line = next((row for row in trace.lines if row.name == declaration.material_trace_line), None) if trace else None
    unit = _lock(HU, declaration.handling_unit) if declaration.handling_unit else frappe._dict()
    _checked(model.validate_binding, claim, declaration, entry, line or {}, unit)
    if unit.origin_reference_row != line.stock_entry_detail:
        frappe.throw('The exact Manufacture output detail changed')
    snapshot = frappe.parse_json(claim.source_snapshot_json)
    if any((declaration.get(field) or '') != (snapshot.get(field) or '') for field in
           ('work_order', 'kanban_cycle', 'company', 'item_code', 'stock_uom', 'warehouse', 'qty', 'source_progress', 'planned_batch', 'physical_container', 'tag_code', 'container_code')):
        frappe.throw('Original declared source changed; reconcile the physical certification evidence')
    if (declaration.get('bundle_increments_json') or '') != (snapshot.get('bundle_increments_json') or ''):
        frappe.throw('Original bundle tranche allocations changed; reconcile provisional certification')
    from cfg_kanban.services.output_declarations import validate_bundle_sources
    evidence=validate_bundle_sources(declaration,frappe.get_doc('Work Order',declaration.work_order),current=True)
    if not any(row['source_progress']==claim.source_progress and row['material_run']==claim.source_material_run for row in evidence):
        frappe.throw('The original claimed production source is no longer part of this exact bundle')
    return entry, line, unit


def bind_declared_inputs(entry):
    if entry.get('purpose') != 'Manufacture' or not frappe.db.table_exists(INPUT):
        return
    claims = frappe.get_all(INPUT, filters={'source_declaration': ['in', frappe.get_all(DECLARATION,
        filters={'stock_entry': entry.name, 'status': 'Posted'}, pluck='name', limit_page_length=0) or ['__none__']],
        'status': 'Pending ERP'}, fields=['name'], order_by='name asc', limit_page_length=0)
    for row in claims:
        claim = _lock(INPUT, row.name)
        if claim.status!='Pending ERP':continue
        _, line, unit = _binding_facts(claim)
        _lock(HU, unit.name)
        from cfg_kanban.services import certificate_process as process
        run = frappe.get_doc(RUN, claim.certificate_process_run)
        master = frappe.get_doc('CFG Kanban Master', run.kanban_master)
        process._validate_certificate_requirements(master, unit)
        process._validate_retain_evidence(master, unit)
        result = process._result_certificate_set(master, unit.get('process_certificate_set'))
        if result.name != claim.result_certificate_set:
            frappe.throw('Source certificate state changed; reconcile pending certification before posting')
        claim.bound_handling_unit = unit.name
        claim.bound_certificate_set = unit.get('process_certificate_set')
        _quantity_event('Reserve', claim, flt(claim.qty)-flt(claim.released_qty), 'bind')
        claim.db_set(dict(status='Reserved', bound_handling_unit=unit.name, bound_certificate_set=unit.get('process_certificate_set'),
            bound_stock_entry=entry.name, bound_stock_entry_detail=line.stock_entry_detail,
            bound_on=now_datetime(), binding_fingerprint=canonical_key('certificate-binding', claim.name, entry.name, line.name, unit.name)))
        record('Certificate Source ERP Bound', cycle=run.kanban_cycle, qty=claim.qty,
            reference_doctype=INPUT, reference_name=claim.name, handling_unit=unit.name,
            payload={'declaration': claim.source_declaration, 'stock_entry': entry.name, 'detail': line.stock_entry_detail})
        if run.get('deferred_settlement') and run.get('physical_finished_on'):
            from cfg_kanban.services.certificate_deferred import schedule
            schedule(run.name)


def progress_source(run):
    rows = inputs(run)
    first = rows[0]
    if len(rows) == 1 and first.bound_handling_unit:
        return frappe.get_doc(HU, first.bound_handling_unit)
    return frappe._dict(name=None, current_qty=run.selected_qty, process_certificate_set=first.source_certificate_set,
                        batch_no=run.source_batch, item_code=run.item_code, stock_uom=run.stock_uom)


def allocate_progress(run, good, reject):
    good=_checked(model.positive,good,'Good quantity')
    reject=_checked(model.positive,reject,'Reject quantity',zero=True)
    if frappe.db.get_value('UOM',run.stock_uom,'must_be_whole_number') and any(abs(float(qty)-round(float(qty)))>model.EPS for qty in (good,reject)):
        frappe.throw('Use whole quantities for this Stock UOM')
    return _checked(model.plan_progress, inputs(run), progress_allocations(run), good, reject)


def _merge_output(run, group, *, check_snapshot=True):
    from cfg_kanban.services.exact_sales_identity import certification_destination
    certification_destination(run, group.get('handling_unit'))
    """Lock the exact existing destination; a top-up never replaces its stock history."""
    from cfg_kanban.services.logistics_stock_identity import (
        identity_snapshot, _expiry, certificate_requirement_covered,
    )
    unit = _lock(HU, group.handling_unit)
    expected = (run.item_code, run.stock_uom, run.company, run.output_warehouse,
                group.output_batch or '', group.result_certificate_set)
    actual = (unit.item_code, unit.stock_uom, unit.inventory_company, unit.current_warehouse,
              unit.batch_no or '', unit.process_certificate_set or '')
    if actual != expected:
        frappe.throw('Existing output tag must match Item, UOM, Company, Output Warehouse, Batch and resulting Certificate Set')
    if (unit.get('tag_kind') != 'Main Stock Tag' or cint(unit.get('virtual_content'))
            or cint(unit.get('rotation_excluded')) or unit.identity_state != 'Active'
            or unit.quality_state != 'Released' or flt(unit.current_qty) <= model.EPS):
        frappe.throw('Existing output must be an Active, Released main Stock Tag with eligible stock')
    if flt(unit.reserved_qty) > model.EPS:
        frappe.throw('Existing output tag is reserved; finish or cancel its other allocation first')
    if frappe.db.get_value('Item', run.item_code, 'has_serial_no'):
        frappe.throw('Serial-controlled output requires exact serial staging; use a separate output tag')
    if unit.name in {row.bound_handling_unit for row in inputs(run)}:
        frappe.throw('A selected certification source cannot also be its output tag')
    certificate_set = frappe.get_doc('CFG Process Certificate Set', group.result_certificate_set)
    for member in certificate_set.members:
        if frappe.db.get_value('CFG Process Certificate Type', member.certificate_type, 'merge_policy') == 'Block Merge':
            frappe.throw('Certificate policy blocks this top-up; use a separate output tag')
        if not certificate_requirement_covered(unit, member.certificate_type, cint(member.revision_snapshot)):
            frappe.throw('Existing output tag certificate evidence is expired, revoked or does not cover its existing quantity')
    origin_type, origin_name = unit.get('origin_reference_doctype'), unit.get('origin_reference_name')
    if origin_type in ('Stock Entry', 'Purchase Receipt', 'Delivery Note') and origin_name:
        if frappe.db.get_value(origin_type, origin_name, 'docstatus') != 1:
            frappe.throw('Existing output stock document is not submitted; reconcile before topping up')
    snapshot = identity_snapshot(unit)
    # A shared Run can have several output groups. Preserve each tag's own
    # printed expiry even when it was not the Run's first output HUT.
    prior = frappe.get_all(OUTPUT, filters={'handling_unit': unit.name, 'status': 'ERP Posted',
        'result_certificate_set': group.result_certificate_set},
        fields=['name', 'certificate_process_run', 'printed_expiry', 'good_qty'], order_by='name asc', limit_page_length=0)
    snapshot['certificate_output_groups'] = sorted([dict(row) for row in prior], key=lambda row: row['name'])
    expiry = str(group.printed_expiry or '')[:10]
    known_dates = {str(row.printed_expiry)[:10] for row in prior if row.printed_expiry}
    effective_expiry = _expiry(snapshot)
    if effective_expiry:
        known_dates.add(effective_expiry)
    if expiry and known_dates != {expiry}:
        frappe.throw('Printed Expiry must match the existing output tag; use a separate tag for different expiry')
    if run.get('certificate_data_schema_json') and group.get('certificate_data_json'):
        from cfg_kanban.services.certificate_data import assert_existing_tag, unpack
        assert_existing_tag(run, unit.name, unpack(group.certificate_data_json).get('values', {}))
    if check_snapshot and (abs(flt(unit.current_qty)-flt(group.output_tag_qty_before)) > model.EPS
            or _json(snapshot) != group.output_identity_snapshot):
        frappe.throw('Existing output tag changed after progress was recorded; reconcile its stock before closing')
    return unit, snapshot


def has_inherited_data(run):
    return any((row.bound_handling_unit and frappe.db.get_value(HU,row.bound_handling_unit,'inherited_certificate_data_json')) or
        (row.source_declaration and frappe.db.get_value(DECLARATION,row.source_declaration,'output_certificate_data_json'))
        for row in inputs(run))


def validate_inherited_progress(run, group_name, allocations):
    from cfg_kanban.services.exact_sales_identity import certification_inputs
    certification_inputs(run)
    if not has_inherited_data(run):return
    from cfg_kanban.services.finished_certificate_data import certificate_group_data
    group=frappe.get_doc(OUTPUT,group_name)
    certificate_group_data(run,group,[dict(row,output_group=group_name) for row in allocations])


def _validate_outputs(run):
    from cfg_kanban.services import certificate_process as process
    from cfg_kanban.services.output_declarations import lock_identity
    for original in outputs(run):
        lock_identity(original.tag_code)
        group = _lock(OUTPUT, original.name)
        from cfg_kanban.services import certificate_output_pool as pool
        expected = canonical_key('certificate-output-member', run.name, group.tag_code) if group.get('output_pool') else canonical_key('certificate-output-tag', group.tag_code)
        if group.status != 'Pending' or group.active_tag_key != expected:
            frappe.throw('Certificate output claim changed; reconcile before posting')
        if group.get('output_tag_mode') == pool.MODE:
            pool.validate_destination(run, group)
        elif group.get('output_tag_mode') == 'Merge Existing':
            _merge_output(run, group)
        else:
            process._validate_pending_unused_output_tag(group.tag_code)
        if pool.for_group(group) and group.get('certificate_data_json'):
            pool.assert_values(run, group, frappe.parse_json(group.certificate_data_json).get('values', {}))
        if has_inherited_data(run):
            from cfg_kanban.services.finished_certificate_data import certificate_group_data
            certificate_group_data(run, group)


def output_identity(run, scan, result_set, batch, expiry, profile=None, session=None, destination_acknowledgement=None):
    from cfg_kanban.services import certificate_process as process
    from cfg_kanban.services.output_declarations import canonical_output_code, reservation, lock_identity
    code = canonical_output_code(scan)
    lock_identity(code)
    key = canonical_key('certificate-output-tag', code)
    # Current locking read: a repeat scan can follow another transaction's commit.
    from cfg_kanban.services import certificate_output_pool as pool
    rows = pool.pending(code)
    own = [row for row in rows if row.certificate_process_run == run.name]
    if len(own) > 1:
        frappe.throw('This Run has ambiguous output claims; reconcile before continuing')
    destination_review = None
    if rows and not own:
        if destination_acknowledgement or run.get('output_destination_json'):
            from cfg_kanban.services.certificate_output_preview import accept_claim
            destination_review = accept_claim(run, code, destination_acknowledgement)
        group = pool.join(run, code, result_set, batch, expiry, rows, profile=profile, session=session, destination_review=destination_review)
        return _output_identity(group)
    existing = own[0].name if own else None
    if existing:
        group = _lock(OUTPUT, existing)
        if group.certificate_process_run != run.name or group.status != 'Pending':
            frappe.throw('This output tag is claimed by another certification work')
        if (group.result_certificate_set, group.output_batch or '', str(group.printed_expiry or '')) != (result_set, batch or '', str(expiry or '')):
            frappe.throw('Output tag certificate/Batch/expiry must remain unchanged across its micro-lots')
        if group.get('output_tag_mode') == pool.MODE:
            pool.validate_destination(run, group)
        elif group.get('output_tag_mode') == 'Merge Existing':
            _merge_output(run, group)
        else:
            process._validate_pending_unused_output_tag(code)
    else:
        reservation(code)
        identity = process.resolve_logistics_scan(code)
        destination = identity.get('name') if identity and identity.get('identity_type') == 'Handling Unit' else None
        claim_key = 'HU:'+destination if destination else 'NEW:'+code
        if frappe.db.sql('select name from `tabCFG Process Certificate Run` where output_claim_key=%s for update', claim_key):
            frappe.throw('Output tag is already claimed by an open Certificate Process')
        group = frappe.get_doc(dict(doctype=OUTPUT, status='Pending', certificate_process_run=run.name,
            company=run.company, tag_code=code, active_tag_key=key, result_certificate_set=result_set,
            output_batch=batch, printed_expiry=expiry, claimed_on=now_datetime(),
            output_tag_mode='Merge Existing' if destination else 'New Tag', handling_unit=destination,
            destination_acknowledgement_json=_json(destination_review) if destination_review else None))
        if destination:
            unit, snapshot = _merge_output(run, group, check_snapshot=False)
            group.output_tag_qty_before = flt(unit.current_qty)
            group.output_identity_snapshot = _json(snapshot)
        else:
            process._validate_pending_unused_output_tag(code)
            if identity.get('issued_company') and identity['issued_company']!=run.company:
                frappe.throw('Output tag was issued to another Company')
        from cfg_kanban.services.certificate_output_preview import accept_claim
        destination_review = accept_claim(run, code, destination_acknowledgement)
        group.destination_acknowledgement_json = _json(destination_review) if destination_review else None
        with writing():
            group.insert(ignore_permissions=True)
    return _output_identity(group)


def _output_identity(group):
    merging = group.get('output_tag_mode') == 'Merge Existing'
    return dict(mode=group.output_tag_mode, pending_code=None if merging else group.tag_code,
        handling_unit=group.handling_unit, qty_before=flt(group.get('output_tag_qty_before')),
        visible_code=group.tag_code, group=group.name)


def assert_output_available(code):
    if not frappe.db.table_exists(OUTPUT):
        return
    from cfg_kanban.services import certificate_output_pool as pool
    held = pool.active(code)
    if held and not pool.allows_activation(held, ACTIVATING.get()):
        frappe.throw('This tag has pending Certificate Process increments; stock remains blocked until all settle')
    rows = pool.pending(code)
    if rows and not ((held and pool.allows_activation(held, ACTIVATING.get())) or
            (len(rows) == 1 and rows[0].name == ACTIVATING.get())):
        frappe.throw('This tag is pending Certificate Process settlement; it cannot be activated or used as other stock')


def assert_no_pending_output_movement(handling_units):
    """Hold mixed physical contents until settlement; never expose provisional top-ups."""
    if not handling_units or not frappe.db.table_exists(OUTPUT):
        return
    # One indexed current read after the ledger's sorted HU locks, including
    # when this transaction established its repeatable-read snapshot earlier.
    placeholders = ', '.join(['%s'] * len(handling_units))
    rows = frappe.db.sql("select name from `tabCFG Certificate Output` where handling_unit in (" + placeholders +
        ") and status='Pending' and output_tag_mode='Merge Existing' and active_tag_key is not null for update",
        tuple(handling_units), as_dict=True)
    from cfg_kanban.services import certificate_output_pool as pool
    held = pool.held_units(handling_units)
    allowed = {row.name for item in held if pool.allows_activation(item, ACTIVATING.get()) for row in pool.members(item)}
    if any(not pool.allows_activation(item, ACTIVATING.get()) for item in held) or any(row.name != ACTIVATING.get() and row.name not in allowed for row in rows):
        frappe.throw('This tag is pending Certificate Process settlement; it cannot be reserved or moved until settlement or controlled cancellation')


def ready(run, check_stock=True):
    _validate_outputs(run)
    from cfg_kanban.services import certificate_output_pool as pool
    if pool.waiting(run):
        return False
    rows = [row for row in inputs(run) if flt(row.qty)-flt(row.released_qty)>model.EPS]
    if not rows or any(row.status not in ('Reserved', 'Consumed') for row in rows):
        return False
    totals = model.totals(progress_allocations(run))
    aggregate = {}
    for row in rows:
        if row.status != 'Reserved':
            frappe.throw('This source allocation is already consumed; reconcile before posting again')
        if row.source_declaration:
            _, line, unit = _binding_facts(row)
            if (unit.name, unit.origin_reference_name, line.stock_entry_detail) != (row.bound_handling_unit, row.bound_stock_entry, row.bound_stock_entry_detail):
                frappe.throw('The source binding differs from its recorded Manufacture')
        else:
            unit = _lock(HU, row.bound_handling_unit)
            origin_type=unit.get('origin_reference_doctype')
            origin_name=unit.get('origin_reference_name')
            if origin_type in ('Stock Entry','Purchase Receipt','Delivery Note') and origin_name:
                if frappe.db.get_value(origin_type,origin_name,'docstatus')!=1:
                    frappe.throw('The posted source document was cancelled or is no longer submitted')
        if (unit.item_code, unit.stock_uom, unit.inventory_company, unit.current_warehouse, unit.batch_no or '', unit.process_certificate_set or '') != (
                row.item_code, row.stock_uom, row.company, row.source_warehouse, row.source_batch or '', row.bound_certificate_set or ''):
            frappe.throw('Reserved material identity changed; reconcile before certification closes')
        if unit.identity_state != 'Active' or unit.quality_state != 'Released' or flt(unit.reserved_qty) + model.EPS < flt(row.qty)-flt(row.released_qty):
            frappe.throw('Exact source stock or reservation is no longer eligible')
        from cfg_kanban.services import certificate_process as process
        master = frappe.get_doc('CFG Kanban Master', run.kanban_master)
        process._validate_certificate_requirements(master, unit)
        process._validate_retain_evidence(master, unit)
        if process._result_certificate_set(master, unit.process_certificate_set).name != row.result_certificate_set:
            frappe.throw('Certificate configuration changed; use controlled reconciliation')
        key = (unit.item_code, unit.batch_no or '', unit.current_warehouse)
        aggregate.setdefault(key, [unit, 0])[1] += totals.get(row.name, {}).get('good_qty', 0)
    if check_stock:
        for unit, qty in aggregate.values():
            if qty > model.EPS:
                assert_erp_stock(unit, unit.current_warehouse, qty)
    return True


def _row_snapshot(row, dimension):
    result={field: row.get(field) for field in ('name', 'item_code', 's_warehouse', 't_warehouse', 'qty', 'uom',
        'stock_uom', 'conversion_factor', 'batch_no', dimension, 'to_process_certificate_set')}
    result['transfer_qty']=flt(row.get('transfer_qty') or flt(row.qty)*flt(row.get('conversion_factor') or 1))
    return result


def create_repack(run):
    if not ready(run):
        frappe.throw('Awaiting Source ERP Stock: the exact original Manufacture must be submitted first')
    detail_meta = frappe.get_meta('Stock Entry Detail')
    dimension = 'process_certificate_set' if detail_meta.has_field('process_certificate_set') else 'cfg_process_certificate_set'
    if not detail_meta.has_field(dimension) or not detail_meta.has_field('to_process_certificate_set'):
        frappe.throw('Process Certificate Set inventory dimension is not installed')
    used = model.totals(progress_allocations(run))
    entry = frappe.get_doc(dict(doctype='Stock Entry', stock_entry_type='Repack', purpose='Repack',
        company=run.company, cfg_kanban_controlled=1, cfg_kanban_cycle=run.kanban_cycle))
    source_map, output_map = [], []
    for source in inputs(run):
        qty = used.get(source.name, {}).get('good_qty', 0)
        if qty <= model.EPS:
            continue
        entry.append('items', dict(item_code=run.item_code, s_warehouse=run.source_warehouse, qty=qty,
            uom=run.stock_uom, stock_uom=run.stock_uom, conversion_factor=1,
            batch_no=source.source_batch, **{dimension: source.bound_certificate_set}))
        source_map.append(source.name)
    for group in outputs(run):
        qty = sum(flt(row.good_qty) for row in frappe.get_all(PROGRESS,
            filters={'output_group': group.name, 'status': 'Recorded'}, fields=['good_qty'], limit_page_length=0))
        if qty <= model.EPS:
            frappe.throw('Pending output has no positive recorded evidence')
        entry.append('items', dict(item_code=run.item_code, t_warehouse=run.output_warehouse, qty=qty,
            uom=run.stock_uom, stock_uom=run.stock_uom, conversion_factor=1, batch_no=group.output_batch,
            to_process_certificate_set=group.result_certificate_set, allow_zero_valuation_rate=1))
        output_map.append(group.name)
    expected=[{key:value for key,value in _row_snapshot(row,dimension).items() if key!='name'} for row in entry.items]
    if run.get('deferred_settlement'):
        from cfg_kanban.services.certificate_deferred import ACTOR, assert_stock_entry
        if ACTOR.get() is None:
            frappe.throw('Deferred Repack preparation requires its private settlement worker')
        entry.owner = ACTOR.get()['session'].terminal_user
        assert_stock_entry(entry, 'create')
    entry.insert(ignore_permissions=False)
    if run.get('deferred_settlement'):
        assert_stock_entry(entry, 'create')
    _checked(model.require_manifest,[{key:value for key,value in _row_snapshot(row,dimension).items() if key!='name'} for row in entry.items],expected)
    manifest = dict(dimension=dimension, rows=[_row_snapshot(row, dimension) for row in entry.items],
                    sources=source_map, outputs=output_map)
    run.db_set('repack_manifest_json', _json(manifest))
    return entry


def validate_repack(entry, method=None, after_submit=False):
    if not frappe.db.table_exists(INPUT) or entry.get('purpose') != 'Repack':
        return
    name = frappe.db.get_value(RUN, {'repack_stock_entry': entry.name}, 'name')
    if not name:
        if entry.get('cfg_kanban_cycle') and frappe.db.exists(RUN, {'kanban_cycle': entry.cfg_kanban_cycle, 'unified_inputs': 1}):
            frappe.throw('Use the exact Repack prepared by this Certificate Run')
        return
    run = _lock(RUN, name)
    if not enabled(run):
        return
    if run.get('deferred_settlement'):
        from cfg_kanban.services.certificate_deferred import assert_finished_evidence
        assert_finished_evidence(run)
    if run.status != 'Awaiting ERP Submission':
        frappe.throw('This Certificate Run is not authorized for Repack submission')
    if entry.company != run.company or entry.cfg_kanban_cycle != run.kanban_cycle:
        frappe.throw('Certificate Repack Company/Cycle changed')
    approved = frappe.parse_json(run.repack_manifest_json or '{}')
    if not approved.get('rows') or not ready(run, check_stock=not after_submit):
        frappe.throw('Awaiting Source ERP Stock; certification cannot complete or release output')
    _checked(model.require_manifest, [_row_snapshot(row, approved['dimension']) for row in entry.items], approved['rows'])
    if cint(run.item_batch_controlled):
        from cfg_kanban.services.production_trace import _row_batch_numbers, _stock_ledger_batch_numbers, _submitted_bundle_batch_numbers
        for row,expected in zip(entry.items,approved['rows']):
            wanted={expected['batch_no']} if expected.get('batch_no') else set()
            if set(_row_batch_numbers(row))!=wanted:
                frappe.throw('Certificate Repack Batch identity changed, including its Serial and Batch Bundle')
            if after_submit:
                posted=set(_stock_ledger_batch_numbers(entry.name,row.name)) or set(_submitted_bundle_batch_numbers(entry.name,row.name))
                if posted!=wanted:frappe.throw('Submitted ERP stock evidence does not match the exact certified Batch')


def release_outputs(run, entry):
    from cfg_kanban.services import certificate_process as process
    validate_repack(entry, after_submit=True)
    claims = {row.name: row for row in inputs(run)}
    allocations = progress_allocations(run)
    for claim in claims.values():
        if claim.status == 'Reserved':
            _quantity_event('Unreserve', claim, flt(claim.qty)-flt(claim.released_qty), 'settled-unreserve')
    first_output = None
    for group in outputs(run):
        quantity = sum(flt(row['good_qty']) for row in allocations if row['output_group'] == group.name)
        projection = frappe._dict(run.as_dict())
        projection.update(good_qty=quantity, pending_output_tag_code=group.tag_code, output_batch=group.output_batch,
                          result_certificate_set=group.result_certificate_set)
        inherited = None
        if has_inherited_data(run):
            from cfg_kanban.services.finished_certificate_data import certificate_group_data
            inherited = certificate_group_data(run, group)
            if inherited:
                projection.update(inherited)
        mark = ACTIVATING.set(group.name)
        try:
            from cfg_kanban.services import certificate_output_pool as pool
            pooled = group.get('output_tag_mode') == pool.MODE
            merging = group.get('output_tag_mode') == 'Merge Existing' or pooled
            if merging:
                output = pool.validate_destination(run, group) if pooled else _merge_output(run, group)[0]
                if output is None:
                    frappe.throw('The first physical output increment must activate this tag before its top-ups')
                if inherited:
                    from cfg_kanban.services.finished_certificate_data import tag_data, DATA
                    previous = tag_data(output)
                    from cfg_kanban.services import finished_certificate_model as finished_model
                    incoming = frappe.parse_json(inherited[DATA])
                    for reference in incoming['evidence']:
                        previous = finished_model.combine(previous, incoming['fields'], reference)
                    frappe.db.set_value(HU, output.name, DATA, _json(previous), update_modified=False)
            else:
                output = process._activate_output_unit(projection, None)
            per_source = {}
            for allocation in allocations:
                if allocation['output_group'] == group.name:
                    per_source[allocation['input']] = per_source.get(allocation['input'], 0) + flt(allocation['good_qty'])
            for input_name, qty in per_source.items():
                if qty <= model.EPS:
                    continue
                claim = claims[input_name]
                post_quantity_event(event_type='Merge' if merging else 'Split', qty=qty, stock_uom=run.stock_uom,
                    idempotency_key=canonical_key('certificate-input-output', claim.name, group.name),
                    source_handling_unit=claim.bound_handling_unit, destination_handling_unit=output.name,
                    item_code=run.item_code, batch_no=group.output_batch, source_company=run.company,
                    destination_company=run.company, source_warehouse=run.source_warehouse,
                    destination_warehouse=run.output_warehouse, reference_doctype=RUN, reference_name=run.name,
                    reason='Exact source allocation after submitted Certificate Repack')
            process._issue_output_certificates(projection, output)
            frappe.db.set_value(OUTPUT, group.name, dict(status='ERP Posted', handling_unit=output.name,
                good_qty=quantity, active_tag_key=None, posted_on=now_datetime()))
            first_output = first_output or output.name
        finally:
            ACTIVATING.reset(mark)
    for claim in claims.values():
        if claim.status != 'Cancelled':
            frappe.db.set_value(INPUT, claim.name, 'status', 'Consumed')
        if claim.physical_container and claim.bound_handling_unit:
            unit = frappe.get_doc(HU, claim.bound_handling_unit)
            if flt(unit.current_qty) <= model.EPS and flt(unit.reserved_qty) <= model.EPS:
                from cfg_kanban.services.container_contents import unload_production_output_content
                unload_production_output_content(unit.name, reference_name=entry.name, reason='Certificate source fully consumed')
    return first_output


def cancel_inputs(run, reason, profile, session):
    from cfg_kanban.services import certificate_output_pool as pool
    blocker = pool.cancellation_blocker(run)
    if blocker:
        frappe.throw(blocker)
    rows = _locked_inputs(run)
    for row in rows:
        if row.status == 'Reserved':
            _quantity_event('Unreserve', row, flt(row.qty)-flt(row.released_qty), 'cancel', profile=profile, session=session)
        elif row.status not in ('Pending ERP', 'Cancelled'):
            frappe.throw('Use controlled ERP/physical recovery for consumed certification inputs')
        frappe.db.set_value(INPUT, row.name, dict(status='Cancelled', cancellation_reason=reason))
    for row in outputs(run):
        frappe.db.set_value(OUTPUT, row.name, dict(status='Cancelled', active_tag_key=None))
        pool.cancelled(row)


def protect_source_cancellation(doc, method=None):
    if not frappe.db.table_exists(INPUT):
        return
    if frappe.db.exists(INPUT, {'bound_stock_entry': doc.name, 'status': ['in', ['Reserved', 'Consumed']]}):
        frappe.throw('This Manufacture supplies certification claims. Reconcile/cancel the dependent certification before reversing its source')


def protect_declaration(declaration):
    if not frappe.db.table_exists(INPUT):return
    current=_lock(DECLARATION,declaration.name)
    declaration.update(current.as_dict())
    active=frappe.db.sql('select name from `tabCFG Certificate Input` where source_declaration=%s and status in (%s,%s,%s) for update',
        (declaration.name,*ACTIVE),as_dict=True)
    if active:
        frappe.throw('This declaration supplies certification work. Reconcile/cancel its physical claims before changing or cancelling it')


def context(run):
    from cfg_kanban.services.certificate_output_pool import display
    return dict(input_rows=[{key: row.get(key) for key in ('name', 'status', 'source_kind', 'source_code', 'source_declaration',
        'source_handling_unit', 'bound_handling_unit', 'source_batch', 'qty', 'released_qty', 'sequence', 'item_barcode_evidence_json')} for row in inputs(run)],
        output_rows=[{key: row.get(key) for key in ('name', 'status', 'tag_code', 'handling_unit', 'output_batch', 'output_tag_mode', 'output_tag_qty_before', 'output_pool', 'pool_sequence')} | display(row) for row in outputs(run)])


def finalize_input_usage(run):
    if run.get('inputs_closed'):return
    used=model.totals(progress_allocations(run))
    for row in _locked_inputs(run):
        actual=used.get(row.name,{}).get('good_qty',0)+used.get(row.name,{}).get('reject_qty',0)
        unused=max(0,flt(row.qty)-actual)
        if unused>model.EPS:
            if row.status=='Reserved':_quantity_event('Unreserve',row,unused,'unused-return')
            frappe.db.set_value(INPUT,row.name,dict(released_qty=unused,
                status='Cancelled' if actual<=model.EPS else row.status,
                cancellation_reason='Unprocessed quantity explicitly returned at physical Close'))
            record('Certificate Unused Input Returned',cycle=run.kanban_cycle,qty=unused,
                reference_doctype=INPUT,reference_name=row.name,
                payload={'used_qty':actual,'original_claim_qty':row.qty})
    run.db_set('inputs_closed',1)


def protect_repack_cancellation(doc,method=None):
    if not frappe.db.table_exists(INPUT):return
    name=frappe.db.get_value(RUN,{'repack_stock_entry':doc.name,'unified_inputs':1},'name')
    if name:
        from cfg_kanban.services.certificate_output_pool import cancellation_blocker
        blocker=cancellation_blocker(frappe.get_doc(RUN,name))
        if blocker:frappe.throw(blocker)
    if name and not frappe.db.exists('CFG Process Certificate Recovery',
            {'certificate_process_run':name,'status':'Pending ERP Reversal'}):
        frappe.throw('Request controlled Certificate Process recovery before cancelling this Repack')


def recovery_blocker(run):
    from cfg_kanban.services import certificate_output_pool as pool
    blocker = pool.cancellation_blocker(run)
    if blocker:return blocker
    if not run.get('completed_on'):return None
    units=[]
    for group in outputs(run):
        if not group.handling_unit:return 'A certified output identity is missing; reconcile before reversal'
        unit=frappe.get_doc(HU,group.handling_unit)
        if (unit.identity_state!='Active' or flt(unit.reserved_qty)>model.EPS or
                abs(flt(unit.current_qty)-(flt(group.good_qty)+flt(group.get('settlement_qty_before') if group.get('output_pool') else group.get('output_tag_qty_before'))))>model.EPS or
                unit.current_warehouse!=run.output_warehouse or (unit.batch_no or '')!=(group.output_batch or '') or
                unit.process_certificate_set!=group.result_certificate_set):
            return 'A certified output moved, changed or was reserved; reconcile downstream activity first'
        units.append(unit.name)
    for claim in inputs(run):
        if claim.status=='Cancelled':continue
        unit=frappe.get_doc(HU,claim.bound_handling_unit)
        if unit.current_warehouse!=run.source_warehouse or (unit.batch_no or '')!=(claim.source_batch or '') or (unit.process_certificate_set or '')!=(claim.bound_certificate_set or ''):
            return 'A source identity changed after certification; reconcile before reversal'
        units.append(unit.name)
        if claim.physical_container and frappe.db.exists('CFG Kanban Container Content',
                {'container_handling_unit':claim.physical_container,'creation':['>',run.completed_on]}):
            return 'The original mesh/container was reused; reconcile physical identities before reversal'
    for field in ('source_handling_unit','destination_handling_unit'):
        if units and frappe.db.exists('CFG Kanban Handling Unit Quantity Ledger',
                {field:['in',units],'creation':['>',run.completed_on]}):
            return 'Source/output tags have later quantity activity; reconcile dependent work before reversal'
    return None


def recover_projection(recovery,run):
    blocker=recovery_blocker(run)
    if blocker:frappe.throw(blocker)
    if recovery.previous_run_status!='Completed':
        cancel_inputs(run,'Controlled recovery '+recovery.name,frappe._dict(employee=None),frappe._dict(name=None))
        return
    claims={row.name:row for row in inputs(run)}
    allocations=progress_allocations(run)
    for group in outputs(run):
        for input_name,value in model.totals([row for row in allocations if row['output_group']==group.name]).items():
            qty=value['good_qty']
            if qty<=model.EPS:continue
            claim=claims[input_name]
            post_quantity_event(event_type='Merge',qty=qty,stock_uom=run.stock_uom,
                idempotency_key=canonical_key('certificate-shared-recovery',recovery.name,group.name,input_name),
                source_handling_unit=group.handling_unit,destination_handling_unit=claim.bound_handling_unit,
                item_code=run.item_code,batch_no=run.source_batch,source_company=run.company,destination_company=run.company,
                source_warehouse=run.output_warehouse,destination_warehouse=run.source_warehouse,
                reference_doctype='CFG Process Certificate Recovery',reference_name=recovery.name,
                reason='Controlled native ERP reversal and exact physical source reconciliation')
        if group.get('output_tag_mode') not in ('Merge Existing', 'Pending Top-up'):
            frappe.db.set_value(HU,group.handling_unit,dict(identity_state='Void',movement_state='Empty'))
        frappe.db.set_value(OUTPUT,group.name,dict(status='Cancelled',active_tag_key=None))
        from cfg_kanban.services import certificate_output_pool as pool
        pool.cancelled(group, reversed_stock=True)
    for claim in claims.values():
        if claim.status=='Cancelled':continue
        frappe.db.set_value(INPUT,claim.name,dict(status='Cancelled',cancellation_reason='Controlled recovery '+recovery.name))
        frappe.db.set_value(HU,claim.bound_handling_unit,dict(identity_state='Active',movement_state='Received'))
        if claim.physical_container:
            from cfg_kanban.services.container_contents import load_production_output_content,active_container_membership
            if not active_container_membership(claim.bound_handling_unit):
                load_production_output_content(claim.physical_container,claim.bound_handling_unit,
                    reference_name=recovery.name,reason='Supervisor reconciled original certification source',allow_physical_stock=True)


def _locked_inputs(run):
    """Match receipt lock order and refresh claim state after any in-flight binding."""
    rows=inputs(run)
    declarations=sorted({row.source_declaration for row in rows if row.source_declaration})
    orders=sorted({frappe.db.get_value(DECLARATION,name,'work_order') for name in declarations})
    for order in orders:
        if order:_lock('Work Order',order)
    for name in declarations:_lock(DECLARATION,name)
    current={row.name:_lock(INPUT,row.name) for row in sorted(rows,key=lambda value:value.name)}
    return [current[row.name] for row in rows]
