"""Read-only receiving-tag review; acknowledgement never grants stock authority.

Ready Runs resolve the actual selected physical sources without creating claims.
At output claim time the same review runs under the existing canonical tag/HUT
locks. Existing Batch, certificate, expiry, pool and ERP checks remain mandatory.
"""
import frappe
from frappe.utils import flt, now_datetime

from cfg_kanban.services import certificate_inputs as material
from cfg_kanban.services import certificate_output_pool as pool
from cfg_kanban.services.idempotency import canonical_key


def _claims(run, sources=None, resolved=None):
    if run.status != 'Ready':
        return [row for row in material.inputs(run) if row.status != 'Cancelled'
                and flt(row.qty) - flt(row.released_qty) > material.model.EPS]
    rows = material._checked(material.model.normalise_sources,
        frappe.parse_json(sources) if isinstance(sources, str) else sources)
    claims = []
    for row in rows:
        source = (resolved or {}).get(row['scan_value']) or material.resolve_source(run, row['scan_value'])
        if row.get('source_identity') and row['source_identity'] != source['source_identity']:
            frappe.throw('Selected source contents changed; remove the stale input and rescan')
        if row['qty'] > source['available'] + material.model.EPS:
            frappe.throw('Requested quantity exceeds this exact source availability')
        claims.append(frappe._dict(source_declaration=source['declaration'].name if source['declaration'] else None,
            source_handling_unit=source['unit'].name if source['unit'] else None,
            bound_handling_unit=source['unit'].name if source['unit'] else None,
            source_snapshot_json='{}', source_identity=source['source_identity'],
            source_certificate_set=source['certificate_set'], qty=row['qty'], released_qty=0))
    if sum(flt(row.qty) for row in claims) > flt(run.planned_qty) + material.model.EPS:
        frappe.throw('Combined inputs exceed this Card quantity')
    return claims


def _standalone_policy(run, unit, claims):
    """Check known merge rules without creating a Certificate Set during preview."""
    from cfg_kanban.services import certificate_process as process
    from cfg_kanban.services.logistics_stock_identity import certificate_requirement_covered
    master = frappe.get_doc('CFG Kanban Master', run.kanban_master)
    if run.get('certificate_data_schema_json'):
        master = process._capture_master(run, master)
    results = [process._result_certificate_set(master, row.source_certificate_set, create=False) for row in claims]
    if not results or any(not result or result.name != unit.process_certificate_set for result in results):
        frappe.throw('Receiving tag must have the resulting Certificate Set; use a separate receiving tag')
    certificate_set = frappe.get_doc('CFG Process Certificate Set', unit.process_certificate_set)
    for member in certificate_set.members:
        if frappe.db.get_value('CFG Process Certificate Type', member.certificate_type, 'merge_policy') == 'Block Merge':
            frappe.throw('Certificate policy blocks this top-up; use a separate receiving tag')
        if not certificate_requirement_covered(unit, member.certificate_type, member.revision_snapshot):
            frappe.throw('Receiving tag certificate evidence is not eligible; use a separate receiving tag')


def _genealogy(reader, *args, **kwargs):
    log = getattr(getattr(frappe, 'local', None), 'message_log', None)
    size = len(log) if isinstance(log, list) else None
    try:
        return reader(*args, **kwargs)
    except pool.CertificateGenealogyBusyError:
        raise
    except frappe.ValidationError:
        # Helpers throw for ambiguous/inconsistent history. The successful
        # preview reports that inline; do not leave a caught throw's modal in
        # the response and steal the keyboard-wedge scanner focus.
        if size is not None:
            del log[size:]
        return None


def _orders(claims, current=False):
    orders, evidence, verified = set(), [], True
    for claim in claims:
        evidence.append(dict(source_declaration=claim.source_declaration,
            source_handling_unit=claim.source_handling_unit, bound_handling_unit=claim.bound_handling_unit,
            qty=flt(claim.qty), released_qty=flt(claim.released_qty)))
        found = _genealogy(pool._claim_orders, claim, evidence=evidence, current=current)
        verified = verified and found is not None and len(found) == 1
        orders.update(found or ())
    # Start itself reserves posted inputs. Its own reservation/quantity counters
    # are not a change to their immutable genealogy; destination counters remain
    # part of the review so another top-up invalidates the acknowledgement.
    for item in evidence:
        if item.get('kind') == 'stock':
            for field in ('current_qty', 'reserved_qty', 'modified'):
                item.pop(field, None)
    return orders, evidence, bool(claims) and verified and len(orders) == 1


def review(run, scan, *, sources=None, resolved=None, locked=False):
    """No inserts, reservations, certificate issuance, or ERP commands."""
    from cfg_kanban.services.output_declarations import canonical_output_code
    from cfg_kanban.services.certificate_process import resolve_logistics_scan, _validate_pending_unused_output_tag
    if not (frappe.get_meta(material.RUN).has_field('output_destination_json')
            and frappe.get_meta(material.OUTPUT).has_field('destination_acknowledgement_json')):
        frappe.throw('Migrate CFG Kanban, clear cache and reload before using the receiving-tag review')
    code = canonical_output_code(scan)
    identity = resolve_logistics_scan(code) or {}
    unit = None
    if identity.get('identity_type') == 'Handling Unit':
        unit = material._lock(material.HU, identity['name']) if locked else frappe.get_doc(material.HU, identity['name'])
        # Check operational scope BEFORE reading/disclosing either WO genealogy.
        if (unit.inventory_company, unit.item_code, unit.stock_uom, unit.current_warehouse) != (
                run.company, run.item_code, run.stock_uom, run.output_warehouse):
            frappe.throw('Receiving tag must match this Company, Item, Stock UOM and Output Warehouse')
        if (unit.tag_kind != 'Main Stock Tag' or unit.get('virtual_content') or unit.get('rotation_excluded')
                or unit.identity_state != 'Active' or unit.quality_state != 'Released'
                or flt(unit.current_qty) <= material.model.EPS):
            frappe.throw('Receiving tag must be an Active, Released main Stock Tag with eligible stock')
        if flt(unit.reserved_qty) > material.model.EPS:
            frappe.throw('Receiving tag is reserved; finish or cancel its other allocation first')
        if frappe.db.get_value('Item', run.item_code, 'has_serial_no'):
            frappe.throw('Serial-controlled output requires a separate exact output tag')
        code = unit.handling_unit_id
    else:
        _validate_pending_unused_output_tag(code)
        if identity.get('issued_company') and identity['issued_company'] != run.company:
            frappe.throw('Receiving tag was issued to another Company')

    claims = _claims(run, sources, resolved)
    if unit and unit.name in {row.source_handling_unit or row.bound_handling_unit for row in claims}:
        frappe.throw('A selected certification source cannot also be its output tag')
    incoming, source_evidence, incoming_known = _orders(claims, current=locked)
    existing, destination_evidence, existing_known = set(), [], False
    if unit:
        found = _genealogy(pool._source_orders, unit, evidence=destination_evidence, current=locked)
        existing = found or set()
        existing_known = found is not None and len(found) == 1
    # A local stock identity does not grant access to a foreign Company's WO.
    visible_incoming = {name for name in incoming if frappe.db.get_value('Work Order', name, 'company') == run.company}
    visible_existing = {name for name in existing if frappe.db.get_value('Work Order', name, 'company') == run.company}
    incoming_known = incoming_known and visible_incoming == incoming
    existing_known = existing_known and visible_existing == existing
    for item in destination_evidence:
        if item.get('kind') == 'stock' and unit and item.get('name') != unit.name:
            # Unrelated use/reservation of a historical ancestor is not a
            # genealogy change on this receiving tag.
            for field in ('current_qty', 'reserved_qty', 'modified'):
                item.pop(field, None)
    pending = [row for row in frappe.get_all(material.OUTPUT,
        filters={'tag_code': code, 'status': 'Pending'},
        fields=['name', 'certificate_process_run', 'active_tag_key', 'destination_acknowledgement_json'], limit_page_length=0) if row.active_tag_key]
    foreign = [row for row in pending if row.certificate_process_run != run.name]
    status, message, standalone = 'normal', '', False
    if unit and not (incoming_known and existing_known):
        status = 'unverified'
        message = ('Shared use of tag ' + code + ' cannot be verified from a single original Work Order '
            'for both selected sources and existing stock. Use Separate Tag and keep the output physically separate.')
    elif unit and incoming != existing:
        status = 'work_order_mismatch'
        message = (f'Tag {code} already holds {flt(unit.current_qty):g} {run.stock_uom} from Work Order '
            f'{next(iter(existing))}. This run uses stock from {next(iter(incoming))}. Later cycles from '
            'this Work Order cannot join a pending top-up on this tag. Scan a separate receiving tag '
            'if you plan to add output from more cycles.')
        standalone = not foreign
        if standalone:
            _standalone_policy(run, unit, claims)
        if foreign:
            message += ' Another cycle already claims this tag; a standalone top-up is not available.'
    result = dict(version=1, tag_code=code, handling_unit=unit.name if unit else None,
        status=status, warning=message, can_standalone=standalone,
        incoming_work_orders=sorted(visible_incoming), existing_work_orders=sorted(visible_existing),
        existing_qty=flt(unit.current_qty) if unit else 0, stock_uom=run.stock_uom)
    result['fingerprint'] = canonical_key('certificate-receiving-review-v1', run.name, result,
        source_evidence, destination_evidence, sorted((row.name, row.certificate_process_run) for row in foreign))
    # Own Start/claim acknowledgements remain usable for later micro-lots while
    # the exact destination/source genealogy is unchanged. Creating this Run's
    # own pending group is not a competing claim or a new warning.
    accepted = [frappe.parse_json(run.get('output_destination_json') or '{}')]
    accepted.extend(frappe.parse_json(row.destination_acknowledgement_json or '{}')
        for row in pending if row.certificate_process_run == run.name)
    result['acknowledged_choice'] = next((value.get('choice') for value in accepted
        if value.get('tag_code') == code and value.get('fingerprint') == result['fingerprint']
        and value.get('choice') == 'standalone' and standalone), None)
    return result


@frappe.whitelist(methods=['POST'])
def preview_certificate_destination(cycle_name, scan_value, sources=None, operator_session_token=None):
    name = frappe.db.get_value(material.RUN, {'kanban_cycle': cycle_name}, 'name')
    if not name:
        frappe.throw('Certificate Process Run was not released')
    run = frappe.get_doc(material.RUN, name)
    from cfg_kanban.services.certificate_process import _require_run_operator
    _require_run_operator(run, operator_session_token, 'start' if run.status == 'Ready' else 'complete')
    if not material.enabled(run) or run.status not in ('Ready', 'In Progress'):
        frappe.throw('This Certificate Process is not ready to select a receiving tag')
    return review(run, scan_value, sources=sources)


def _accepted(result, acknowledgement):
    acknowledgement = frappe.parse_json(acknowledgement) if isinstance(acknowledgement, str) else acknowledgement
    if not isinstance(acknowledgement, dict) or (
            acknowledgement.get('tag_code'), acknowledgement.get('fingerprint')) != (
            result['tag_code'], result['fingerprint']):
        frappe.throw((result['warning'] + ' ' if result['warning'] else '') +
            'Receiving tag or source genealogy changed. Review the receiving tag again before confirming.')
    if result['status'] == 'unverified':
        frappe.throw(result['warning'])
    if result['status'] == 'work_order_mismatch':
        if not result['can_standalone'] or acknowledgement.get('choice') != 'standalone':
            frappe.throw(result['warning'] + ' Choose Use Separate Tag or explicitly confirm the permitted standalone top-up.')
    elif acknowledgement.get('choice') != 'normal':
        frappe.throw('Receiving tag review changed; review and confirm its current result')
    return dict(result, choice=acknowledgement['choice'])


def accept_start(run, sources, resolved, acknowledgement, profile, session):
    saved = frappe.parse_json(run.get('output_destination_json') or '{}')
    if not acknowledgement:
        if saved.get('required'):
            frappe.throw('Scan the intended receiving tag with Certificate Output Tag before Start')
        # Previously released Runs retain their original Start contract. All
        # first active-tag claims still have the claim-time gate below.
        return None
    value = frappe.parse_json(acknowledgement) if isinstance(acknowledgement, str) else acknowledgement
    if not isinstance(value, dict) or not value.get('tag_code'):
        frappe.throw('Scan the intended receiving tag before Start')
    from cfg_kanban.services.output_declarations import lock_identity
    lock_identity(value['tag_code'])
    result = _accepted(review(run, value['tag_code'], sources=sources, resolved=resolved, locked=True), value)
    return dict(result, required=True, reviewed_on=str(now_datetime()),
        operator=profile.employee, operator_session=session.name, terminal_user=session.terminal_user)


def accept_claim(run, code, acknowledgement=None):
    """Caller holds canonical identity lock; no claim exists for this Run yet."""
    saved = frappe.parse_json(run.get('output_destination_json') or '{}')
    candidate = acknowledgement or (saved if saved.get('tag_code') == code else None)
    result = review(run, code, locked=True)
    # A previously released Run can claim a normal destination through its old
    # API. Cross-WO or unverified active stock always requires the new review.
    if not candidate and not saved.get('required') and result['status'] == 'normal':
        return None
    return _accepted(result, candidate)
