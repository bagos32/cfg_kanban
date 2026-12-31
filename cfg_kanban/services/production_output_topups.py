"""Existing-tag Manufacture receipts, backed by separate station declarations.

A claim serializes one physical tag; declarations retain every reported increment.
Only submitted Manufacture feedback adds stock. No tag identity is activated again.
"""
import contextlib
import contextvars
import json

import frappe
from frappe.utils import cint, flt, getdate, now_datetime, today
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key

CLAIM = 'CFG Kanban Production Output Claim'
DECLARATION = 'CFG Kanban Output Declaration'
HU = 'CFG Kanban Handling Unit'
EPS = 0.000001
WRITING = contextvars.ContextVar('cfg_production_output_claim_write', default=False)
POSTING = contextvars.ContextVar('cfg_production_output_topup_posting', default=None)


def installed():
    return frappe.db.table_exists(CLAIM)


@contextlib.contextmanager
def writing():
    mark = WRITING.set(True)
    try:
        yield
    finally:
        WRITING.reset(mark)


def require_schema():
    required = {
        CLAIM: ('stock_tag', 'identity_snapshot', 'active_tag_key', 'physical_container'),
        DECLARATION: ('production_output_claim',),
        'CFG Kanban Material Trace Line': ('production_output_claim', 'output_declaration'),
        'CFG Process Certificate': ('posting_stock_entry', 'production_trace_line'),
    }
    for doctype, names in required.items():
        meta = frappe.get_meta(doctype)
        if any(not meta.has_field(name) for name in names):
            frappe.throw('Production top-up metadata is not current. Migrate, clear cache and restart CFG Kanban before retrying')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), default=str)


def _lock(doctype, name):
    rows = frappe.db.sql('select * from `tab' + doctype + '` where name=%s for update', name, as_dict=True)
    if not rows:
        frappe.throw('Production output identity no longer exists')
    doc = frappe.get_doc(doctype, name)
    doc.update(rows[0])
    return doc


def _locked_claim(name):
    # Stock-tag identity is immutable. Match the quantity ledger/claim creation
    # lock order so a competing Work Order never holds the tag behind its claim.
    unit = frappe.db.get_value(CLAIM, name, 'stock_tag')
    container = frappe.db.get_value(CLAIM,name,'physical_container')
    for identity in sorted({x for x in (unit,container) if x}):
        _lock(HU, identity)
    return _lock(CLAIM, name)


def _scope(order, master, batch, output_data=None):
    if order.docstatus != 1 or order.status in ('Closed', 'Stopped', 'Cancelled'):
        frappe.throw('Use a submitted, open production Work Order for a top-up')
    if not order.get('cfg_kanban_cycle') or master.control_type != 'Production':
        frappe.throw('Production top-ups require the existing Kanban production workflow')
    if (master.company, master.item_code) != (order.company, order.production_item):
        frappe.throw('Production Master and Work Order Item/Company differ')
    controlled = cint(frappe.db.get_value('Item', order.production_item, 'has_batch_no'))
    if controlled and (not batch or frappe.db.get_value('Batch', batch, 'item') != order.production_item):
        frappe.throw('Select the exact existing ERP Batch before topping up this tag')
    if not controlled and batch:
        frappe.throw('Do not enter a Batch for a non-Batch-controlled Item')
    result = None
    if master.get('certificate_requirements') or master.get('certificate_output_rules'):
        from cfg_kanban.services.production_certificates import _final_production_result_set
        cycle = frappe.get_doc('CFG Kanban Cycle', order.cfg_kanban_cycle)
        result = _final_production_result_set(cycle, master)
    expiry = frappe.db.get_value('Batch', batch, 'expiry_date') if batch else None
    if output_data:
        from cfg_kanban.services.finished_certificate_data import summary
        proposed = summary(output_data)['expiry_date']
        if expiry and proposed and str(expiry)[:10] != proposed:
            frappe.throw('Finished Batch and inherited output expiry differ')
        expiry = proposed or expiry
    return dict(work_order=order.name, kanban_cycle=order.cfg_kanban_cycle, company=order.company, item_code=order.production_item, stock_uom=master.stock_uom,
        warehouse=master.destination_warehouse or order.fg_warehouse, batch_no=batch or None,
        certificate_set=result, expiry_date=expiry)


def _snapshot(unit):
    from cfg_kanban.services.logistics_stock_identity import identity_snapshot
    value = identity_snapshot(unit)
    value['inventory_company'] = unit.inventory_company
    value['current_warehouse'] = unit.current_warehouse
    value['physical_container'] = unit.get('physical_container')
    # Moving a physical tag between bins must also invalidate its saved selection.
    memberships = frappe.get_all('CFG Kanban Container Content',
        filters={'content_handling_unit': unit.name, 'state': 'Loaded'},
        fields=['name', 'container_handling_unit'], order_by='name asc', limit_page_length=0)
    value['container_membership'] = [dict(row) for row in memberships]
    return value


def _check_stock(unit, scope, certificate_qty=None):
    from cfg_kanban.services.logistics_stock_identity import _expiry, certificate_requirement_covered
    actual = (unit.inventory_company, unit.item_code, unit.stock_uom, unit.current_warehouse,
              unit.batch_no or '', unit.get('process_certificate_set') or '')
    expected = tuple(scope.get(key) or '' for key in
        ('company', 'item_code', 'stock_uom', 'warehouse', 'batch_no', 'certificate_set'))
    if actual != expected:
        frappe.throw('Existing production output tag must match Item, Stock UOM, Company, Warehouse, Batch and resulting Certificate Set')
    if (unit.tag_kind != 'Main Stock Tag' or (unit.get('virtual_content') and not scope.get('physical_container')) or unit.get('rotation_excluded')
            or unit.get('production_resource') or unit.identity_state != 'Active'
            or unit.quality_state != 'Released' or flt(unit.current_qty) <= EPS):
        frappe.throw('Top-ups require an Active, Released main Stock Tag with eligible stock')
    if scope.get('physical_container'):
        _check_container(frappe.get_doc(HU,scope['physical_container']),unit,scope)
    if flt(unit.reserved_qty) > EPS:
        frappe.throw('This stock tag is reserved; finish or cancel its other allocation before topping up')
    if frappe.db.get_value('Item', unit.item_code, 'has_serial_no'):
        frappe.throw('Serial-controlled production requires separate exact serial tags')
    origin_type, origin = unit.get('origin_reference_doctype'), unit.get('origin_reference_name')
    if origin_type in ('Stock Entry', 'Purchase Receipt', 'Delivery Note') and origin:
        if frappe.db.get_value(origin_type, origin, 'docstatus') != 1:
            frappe.throw('The existing tag stock document is no longer submitted')
    old_cycle = unit.get('kanban_cycle') or (frappe.db.get_value('Work Order', unit.work_order, 'cfg_kanban_cycle') if unit.get('work_order') else None)
    for cycle in {scope.get('kanban_cycle'), old_cycle} - {None, ''}:
        if frappe.db.get_value('CFG Kanban Cycle', cycle, 'production_policy') in ('Customer Make-to-Order', 'Sales Order Exact Quantity'):
            if unit.get('work_order') != scope.get('work_order'):
                frappe.throw('Customer make-to-order stock must keep its original Work Order; use a separate output tag')
    snapshot = _snapshot(unit)
    old_expiry, new_expiry = _expiry(snapshot), str(scope.get('expiry_date') or '')[:10]
    if old_expiry != new_expiry:
        frappe.throw('Production top-up expiry differs from existing stock; use a separate output tag')
    if old_expiry and getdate(old_expiry) < getdate(today()):
        frappe.throw('Existing output tag has expired; use an eligible separate output tag')
    if scope.get('certificate_set'):
        certificate_set = frappe.get_doc('CFG Process Certificate Set', scope['certificate_set'])
        coverage_unit = unit
        if certificate_qty is not None:
            coverage_unit = frappe._dict(unit.as_dict())
            coverage_unit.current_qty = certificate_qty
        for member in certificate_set.members:
            if frappe.db.get_value('CFG Process Certificate Type', member.certificate_type, 'merge_policy') == 'Block Merge':
                frappe.throw('Certificate policy blocks production top-ups; use a separate tag')
            if not certificate_requirement_covered(coverage_unit, member.certificate_type, cint(member.revision_snapshot)):
                frappe.throw('Existing output certificate evidence is expired, revoked or undercovered')
    return snapshot


def _active(code):
    rows = frappe.db.sql('select name from `tabCFG Kanban Production Output Claim` where active_tag_key=%s for update',
        canonical_key('production-output-claim', code), as_dict=True)
    return _lock(CLAIM, rows[0].name) if rows else None


def assert_identity_available(code, stock_entry=None, claim_name=None):
    if not installed() or not code:
        return
    from cfg_kanban.services.output_declarations import canonical_output_code
    canonical=canonical_output_code(code)
    from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
    identity=resolve_logistics_scan(canonical)
    if identity and identity.get('identity_type')=='Handling Unit':
        scanned=frappe.get_doc(HU,identity['name'])
        if scanned.tag_kind=='Reusable Container' and scanned.reusable_container_role=='Production Output Container':
            from cfg_kanban.services.container_contents import production_output_content
            _container,content,_membership=production_output_content(scanned.name,require_content=False)
            if content:canonical=content.handling_unit_id
    claim = _active(canonical)
    if claim and claim.name != claim_name and not (stock_entry and claim.stock_entry == stock_entry):
        frappe.throw('This tag has pending production top-ups. Submit its Manufacture receipt before certification or other use')


def assert_no_pending_movement(names):
    if not names or not installed():
        return
    placeholders = ','.join(['%s'] * len(names))
    rows = frappe.db.sql('select name from `tabCFG Kanban Production Output Claim` where stock_tag in (' + placeholders +
        ") and status='Pending' and active_tag_key is not null for update", tuple(names), as_dict=True)
    if any(row.name != POSTING.get() for row in rows):
        frappe.throw('Stock tag is held for pending production output; submit Manufacture or cancel its declarations first')


def preview(order, master, code, batch=None):
    from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
    identity = resolve_logistics_scan(code)
    if not identity or identity.get('identity_type') != 'Handling Unit':
        return None
    container,unit=_destination(code,order)
    if not unit:return None
    if not installed():
        frappe.throw('Migrate and restart CFG Kanban before using production output top-ups')
    require_schema()
    scope = _scope(order, master, batch if batch is not None else unit.batch_no)
    if container:scope['physical_container']=container.name
    if unit.get('inherited_certificate_data_json'):
        # Preview eligibility only. Confirmation below requires exact incoming Progress.
        scope['expiry_date'] = unit.expiry_date
    _check_stock(unit, scope)
    claim = _active(unit.handling_unit_id)
    if claim and (claim.work_order != order.name or claim.stock_entry):
        frappe.throw('This tag is claimed by another Work Order or a prepared Manufacture receipt')
    fields=dict(fields=[],expiry_date=str(unit.expiry_date)[:10] if unit.get('expiry_date') else None)
    if unit.get('inherited_certificate_data_json'):
        from cfg_kanban.services.finished_certificate_data import summary
        fields=summary(unit.inherited_certificate_data_json)
    return dict(kind='bin' if container else 'tag',code=container.handling_unit_id if container else unit.handling_unit_id,
        output_mode='Merge Existing',stock_code=unit.handling_unit_id,
        batch_no=unit.batch_no,qty_before=flt(unit.current_qty),**fields)


def claim_output(order, master, code, batch, output_data=None):
    from cfg_kanban.services.output_declarations import lock_identity, reservation
    identity = lock_identity(code)
    if not identity or identity.get('identity_type') != 'Handling Unit':
        return None
    container,unit=_destination(code,order,current=True)
    if not unit:return None
    if not installed():
        frappe.throw('Migrate and restart CFG Kanban before using production output top-ups')
    require_schema()
    scope = _scope(order, master, batch, output_data)
    if container:scope['physical_container']=container.name
    if output_data or unit.get('inherited_certificate_data_json'):
        from cfg_kanban.services.finished_certificate_data import projection, assert_compatible
        if not output_data:
            frappe.throw('An inherited-data tag needs compatible fields from exact new Production Progress')
        assert_compatible(unit, projection(output_data))
    snapshot = _check_stock(unit, scope)
    claim = _active(unit.handling_unit_id)
    if claim:
        if claim.work_order != order.name or claim.stock_entry or claim.status != 'Pending':
            frappe.throw('This output tag is already claimed by another Work Order or prepared receipt')
        _validate_snapshot(claim, unit, snapshot)
    else:
        for physical_code in sorted({unit.handling_unit_id, *([container.handling_unit_id] if container else [])}):
            reservation(physical_code)
        claim = frappe.get_doc(dict(doctype=CLAIM, status='Pending', kanban_master=master.name, stock_tag=unit.name,
            tag_code=unit.handling_unit_id, qty_before=flt(unit.current_qty), posted_qty=0,
            active_tag_key=canonical_key('production-output-claim', unit.handling_unit_id),
            identity_snapshot=_json(snapshot), **scope))
        with writing():
            claim.insert(ignore_permissions=True)
    return claim


def _validate_snapshot(claim, unit, snapshot=None):
    if abs(flt(unit.current_qty)-(flt(claim.qty_before)+flt(claim.posted_qty))) > EPS:
        frappe.throw('Existing output quantity changed after selection; reconcile before posting')
    snapshot = snapshot if snapshot is not None else _snapshot(unit)
    if _json(snapshot) != claim.identity_snapshot:
        frappe.throw('Existing production output identity changed after selection; reconcile before posting')


def bind_declaration(declaration, entry):
    claim = _locked_claim(declaration.production_output_claim)
    if claim.status != 'Pending' or claim.work_order != entry.work_order or claim.company != entry.company:
        frappe.throw('Production output claim does not belong to this Manufacture')
    if claim.stock_entry and claim.stock_entry != entry.name:
        frappe.throw('This output claim is bound to another Manufacture')
    claim.db_set('stock_entry', entry.name)


def stage_declaration(doc, row, code, qty, declaration_name):
    if not declaration_name:
        frappe.throw('Declare active-tag top-ups through Bundle / Tag Finished Output at the station first')
    declaration = _lock(DECLARATION, declaration_name)
    claim = _locked_claim(declaration.production_output_claim)
    if (declaration.status != 'Bound to Draft' or declaration.stock_entry != doc.name
            or claim.stock_entry != doc.name or claim.status != 'Pending'
            or declaration.work_order != doc.work_order or declaration.company != doc.company
            or (declaration.tag_code or declaration.container_code) != code or abs(flt(declaration.qty)-flt(qty)) > EPS
            or (declaration.physical_container or None)!=(claim.get('physical_container') or None)):
        frappe.throw('Stage the exact declared production increment on its bound Manufacture only')
    validate_line_scope(doc, row, claim)
    unit = _lock(HU, claim.stock_tag)
    _check_stock(unit, claim.as_dict())
    _validate_snapshot(claim, unit)
    return claim


def validate_line_scope(doc, row, claim):
    from cfg_kanban.services.production_trace import _tag_batch_no, _submitted_output_batch_no
    batch = _submitted_output_batch_no(doc, row) if doc.docstatus == 1 else _tag_batch_no(row)
    if ((doc.get('purpose') or doc.stock_entry_type) != 'Manufacture' or doc.work_order != claim.work_order
            or doc.company != claim.company or row.s_warehouse or row.t_warehouse != claim.warehouse
            or row.item_code != claim.item_code or row.stock_uom != claim.stock_uom
            or (batch or '') != (claim.batch_no or '')):
        frappe.throw('Manufacture top-up Item, Company, Warehouse, UOM or Batch changed')
    # The production certificate hook writes the authoritative dimension before submit.
    if (row.get('to_process_certificate_set') or '') != (claim.certificate_set or ''):
        order = frappe.get_doc('Work Order', claim.work_order)
        master = frappe.get_doc('CFG Kanban Master', claim.kanban_master)
        expected = _scope(order, master, claim.batch_no)['certificate_set']
        if expected != claim.certificate_set or doc.docstatus == 1:
            frappe.throw('Manufacture top-up Certificate Set differs from its existing stock')
        # During initial staging the row may not yet have its output dimension applied.
        if row.get('to_process_certificate_set'):
            frappe.throw('Manufacture output Certificate Set differs from its approved production result')


def validate_receipt(doc, trace):
    if not installed() or not trace:
        return
    claims, declarations_by_name = {}, {}
    for name in sorted({line.production_output_claim for line in trace.lines if line.get('production_output_claim') and line.status == 'Pending'}):
        claim = _locked_claim(name)
        if claim.stock_entry != doc.name or claim.status != 'Pending':
            frappe.throw('Manufacture top-up claim changed; reconcile before posting')
        declarations = frappe.db.sql("select * from `tabCFG Kanban Output Declaration` where production_output_claim=%s and status in ('Declared','Bound to Draft') for update", name, as_dict=True)
        selected = {line.name: line for line in trace.lines if line.get('production_output_claim') == name and line.status == 'Pending'}
        if not declarations or any(row.status != 'Bound to Draft' or row.stock_entry != doc.name or row.material_trace_line not in selected for row in declarations):
            frappe.throw('Adopt every pending increment for this tag into the same Manufacture receipt')
        if abs(sum(flt(row.qty) for row in declarations)-sum(flt(line.qty) for line in selected.values())) > EPS:
            frappe.throw('Production top-up total differs from its exact declared increments')
        unit = _lock(HU, claim.stock_tag)
        _check_stock(unit, claim.as_dict())
        _validate_snapshot(claim, unit)
        claims[name] = claim
        declarations_by_name.update({row.name: row for row in declarations})
    rows = {row.name: row for row in doc.items}
    for line in trace.lines:
        if line.status != 'Pending' or not line.get('production_output_claim'):
            continue
        claim = claims[line.production_output_claim]
        row = rows.get(line.stock_entry_detail)
        if not row:
            frappe.throw('Manufacture output row is missing')
        validate_line_scope(doc, row, claim)
        declaration = declarations_by_name.get(line.output_declaration)
        if (not declaration or declaration.production_output_claim != claim.name
                or declaration.material_trace_line != line.name
                or abs(flt(declaration.qty)-flt(line.qty)) > EPS):
            frappe.throw('Top-up trace differs from its exact production declaration')


def confirm_line(doc, row, line):
    from cfg_kanban.services.logistics_foundation import post_quantity_event
    if doc.docstatus != 1:
        frappe.throw('Only submitted ERP Manufacture adds production output')
    claim = _locked_claim(line.production_output_claim)
    validate_line_scope(doc, row, claim)
    unit = _lock(HU, claim.stock_tag)
    token = canonical_key('production-output-topup', doc.name, line.name)
    if claim.stock_entry != doc.name:
        frappe.throw('This top-up belongs to a different Manufacture receipt')
    existing = frappe.db.get_value('CFG Kanban Handling Unit Quantity Ledger', {'idempotency_key': token}, 'name')
    if existing:
        return unit
    if claim.status != 'Pending':
        frappe.throw('This production output claim is no longer pending')
    _check_stock(unit, claim.as_dict(), certificate_qty=flt(claim.qty_before))
    _validate_snapshot(claim, unit)
    mark = POSTING.set(claim.name)
    try:
        post_quantity_event(event_type='Refill', qty=line.qty, stock_uom=claim.stock_uom,
            idempotency_key=token, destination_handling_unit=unit.name, item_code=claim.item_code,
            batch_no=claim.batch_no, destination_company=claim.company, destination_warehouse=claim.warehouse,
            reference_doctype='Stock Entry', reference_name=doc.name,
            reason='Incremental production output added by submitted Manufacture; existing tag retained')
        claim.db_set('posted_qty', flt(claim.posted_qty)+flt(line.qty))
    finally:
        POSTING.reset(mark)
    return _lock(HU, unit.name)


def finish_receipt(doc, trace):
    if not installed():
        return
    groups = {line.production_output_claim for line in trace.lines if line.get('production_output_claim') and line.status == 'Confirmed'}
    for name in sorted(groups):
        claim = _locked_claim(name)
        if claim.status == 'ERP Posted':
            continue
        quantity = sum(flt(line.qty) for line in trace.lines if line.get('production_output_claim') == name and line.status == 'Confirmed')
        if abs(quantity-flt(claim.posted_qty)) > EPS or doc.docstatus != 1:
            frappe.throw('Posted production top-up total does not match its Manufacture trace')
        claim.db_set(dict(status='ERP Posted', active_tag_key=None, posted_on=now_datetime()))
        record('Production Output Top-up Posted', cycle=claim.kanban_cycle, handling_unit=claim.stock_tag,
            reference_doctype=CLAIM, reference_name=claim.name, qty=quantity,
            payload={'stock_entry': doc.name, 'quantity_before': claim.qty_before, 'added_quantity': quantity})


def cancel_declaration(declaration):
    if not declaration.get('production_output_claim'):
        return
    claim = _locked_claim(declaration.production_output_claim)
    active = frappe.db.sql("select name from `tabCFG Kanban Output Declaration` where production_output_claim=%s and status in ('Declared','Bound to Draft') for update", claim.name)
    if not active and claim.status == 'Pending':
        claim.db_set(dict(status='Cancelled', active_tag_key=None))


def validate_reversal(doc, line):
    claim = _locked_claim(line.production_output_claim)
    unit = _lock(HU, claim.stock_tag)
    if claim.stock_entry != doc.name or claim.status != 'ERP Posted':
        frappe.throw('Production top-up is not ready for reversal')
    if (unit.identity_state != 'Active' or unit.quality_state != 'Released' or flt(unit.reserved_qty) > EPS
            or abs(flt(unit.current_qty)-(flt(claim.qty_before)+flt(claim.posted_qty))) > EPS):
        frappe.throw('Production top-up stock moved, changed or is reserved; reconcile later work before reversal')
    assert_no_pending_movement([unit.name])
    if claim.get('physical_container'):
        _check_container(frappe.get_doc(HU,claim.physical_container),unit,claim.as_dict())
    if frappe.db.table_exists('CFG Certificate Output'):
        from cfg_kanban.services.certificate_inputs import assert_output_available
        assert_output_available(unit.handling_unit_id)
    saved = frappe.parse_json(claim.identity_snapshot)
    current = _snapshot(unit)
    for field in ('item_code', 'stock_uom', 'batch_no', 'process_certificate_set', 'expiry_date',
                  'inventory_company', 'current_warehouse', 'physical_container', 'container_membership',
                  'work_order', 'kanban_cycle', 'kanban_card'):
        if _json(saved.get(field)) != _json(current.get(field)):
            frappe.throw('Production top-up identity changed; reconcile before reversal')
    later = frappe.db.sql("""select name,reference_doctype,reference_name from `tabCFG Kanban Handling Unit Quantity Ledger`
        where (source_handling_unit=%s or destination_handling_unit=%s) and creation>%s
          and not (reference_doctype='Stock Entry' and reference_name=%s) for update""",
        (unit.name, unit.name, claim.posted_on, doc.name), as_dict=True)
    reversed_receipts = {}
    for row in later:
        reference = row.reference_name
        if row.reference_doctype == 'Stock Entry' and reference not in reversed_receipts:
            reversed_receipts[reference] = bool(frappe.db.exists(CLAIM,
                {'stock_tag': unit.name, 'stock_entry': reference, 'status': 'Reversed'})) and (
                frappe.db.get_value('Stock Entry', reference, 'docstatus') == 2)
        if row.reference_doctype != 'Stock Entry' or not reversed_receipts.get(reference):
            frappe.throw('Later stock activity exists; reverse dependent work before this production top-up')


def finish_reversal(doc, trace):
    for name in sorted({line.production_output_claim for line in trace.lines if line.get('production_output_claim')}):
        claim = _locked_claim(name)
        unit = _lock(HU, claim.stock_tag)
        if abs(flt(unit.current_qty)-flt(claim.qty_before)) > EPS:
            frappe.throw('Production top-up reversal did not restore the original tag quantity')
        claim.db_set(dict(status='Reversed', active_tag_key=None))


def protect_receipt_cancellation(doc, method=None):
    if not installed():
        return
    own = frappe.get_all(CLAIM, filters={'stock_entry': doc.name, 'status': 'ERP Posted'}, fields=['name'], limit_page_length=0)
    if own:
        from cfg_kanban.services.production_trace import _get_trace
        trace = _get_trace(doc.name)
        if not trace:
            frappe.throw('Production top-up receipt has no trace; reconcile before cancellation')
        for line in trace.lines:
            if line.get('production_output_claim') and line.status == 'Confirmed':
                validate_reversal(doc, line)
    # An older receipt cannot be reversed through a tag that now includes later production.
    units = frappe.db.sql('select name from `tabCFG Kanban Handling Unit` where origin_reference_doctype=%s and origin_reference_name=%s order by name for update',
        ('Stock Entry', doc.name), as_dict=True)
    for unit in units:
        if frappe.db.exists(CLAIM, {'stock_tag': unit.name, 'status': ['in', ['Pending', 'ERP Posted']]}):
            frappe.throw('Reverse or cancel the later production top-ups before cancelling this tag original receipt')


def has_history(unit):
    return installed() and bool(frappe.db.exists(CLAIM, {'stock_tag': unit}))



def _destination(code,order,current=False):
    from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
    identity=resolve_logistics_scan(code)
    if not identity or identity.get('identity_type')!='Handling Unit':return None,None
    scanned=frappe.get_doc(HU,identity['name'])
    if scanned.tag_kind!='Reusable Container':return None,(_lock(HU,scanned.name) if current else scanned)
    if scanned.reusable_container_role!='Production Output Container':
        frappe.throw('Use a Production Output Container for a finished-output bin top-up')
    from cfg_kanban.services.container_contents import production_output_content
    container,unit,_membership=production_output_content(scanned.name,require_content=False)
    if not unit:return container,None
    original=unit.name
    if current:
        for name in sorted({container.name,unit.name}):_lock(HU,name)
        container,unit,_membership=production_output_content(scanned.name,require_content=False)
        if not unit or unit.name!=original:frappe.throw('The bin now has different contents; rescan its exact current fill')
        unit=_lock(HU,unit.name);container=_lock(HU,container.name)
    scope=dict(work_order=order.name,company=order.company,warehouse=unit.current_warehouse)
    _check_container(container,unit,scope)
    return container,unit


def _check_container(container,unit,scope):
    from cfg_kanban.services.container_contents import (production_output_content,
        validate_production_container_location,assert_container_not_in_open_delivery,assert_container_not_in_open_manifest)
    from cfg_kanban.services.operation_hoppers import assert_no_operation_fill
    if (container.tag_kind!='Reusable Container' or container.reusable_container_role!='Production Output Container'
            or container.identity_state!='Active' or container.quality_state!='Released'
            or container.movement_state not in ('Packed','At Source','Received','Returned')
            or container.get('rotation_excluded') or flt(container.reserved_qty)>EPS):
        frappe.throw('This production bin is not released and stationary for a top-up')
    if unit.get('work_order')!=scope.get('work_order'):
        frappe.throw('A filled production bin may be topped up only from its exact original Work Order')
    _current,content,_membership=production_output_content(container.name)
    if not content or content.name!=unit.name:frappe.throw('The production bin occupancy changed; rescan')
    if unit.get('virtual_content') and unit.physical_container!=container.name:
        frappe.throw('The internal fill identity does not belong to this exact bin')
    validate_production_container_location(container,unit)
    if (container.inventory_company,container.current_warehouse)!=(scope.get('company'),scope.get('warehouse')):
        frappe.throw('Production bin Company or Warehouse differs from this output')
    assert_no_operation_fill(container.name,'topping up finished output')
    assert_container_not_in_open_manifest(container.name,'topping up finished output')
    assert_container_not_in_open_delivery(container.name,'topping up finished output')
