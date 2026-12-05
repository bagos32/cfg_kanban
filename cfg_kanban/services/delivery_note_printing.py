"""Native DN tag identities and acknowledgement; signature bytes travel directly from S3."""
from urllib.parse import urlencode

import frappe
from frappe.utils import cint
from werkzeug.utils import redirect

from cfg_kanban.services.idempotency import canonical_key

PROOF = 'CFG Kanban Delivery Proof'
SESSION = 'CFG Kanban Delivery Session'
IMAGE_METHOD = 'cfg_kanban.services.delivery_note_printing.signature_image'
IMAGE_TYPES = ('image/png', 'image/jpeg', 'image/webp')
IMAGE_LIMIT = 512 * 1024


def _read(doctype, name):
    doc = frappe.get_doc(doctype, name)
    doc.check_permission('read')
    return doc


def delivery_note_item_tags(doc):
    """Project the physical codes behind saved DN rows, without reading current stock."""
    if doc.doctype != 'Delivery Note':
        frappe.throw('Tag printing requires a Delivery Note')
    note = _read('Delivery Note', doc.name)
    note.check_permission('print')
    _read('Company', note.company)
    result, units, codes = {}, {}, {}
    for row in note.get('items') or []:
        name = row.get('cfg_handling_unit')
        if not name:
            continue
        # The saved, authorised DN owns this reference. Project only its printed identity;
        # ordinary DN users need no new permission to browse Handling Unit documents.
        if name not in units:
            units[name] = frappe.db.get_value('CFG Kanban Handling Unit', name,
                ['handling_unit_id', 'item_code', 'tag_kind', 'loose_tag',
                 'virtual_content', 'physical_container'], as_dict=True)
        unit = units[name]
        if not unit or (unit.item_code and unit.item_code != row.item_code):
            frappe.throw(f'Delivery Note row {row.idx}: linked tag does not match its Item or is unavailable')
        if name not in codes:
            if unit.get('loose_tag'):
                identity = dict(label='Loose Tag', code=unit.loose_tag)
            elif cint(unit.get('virtual_content')):
                container = frappe.db.get_value('CFG Kanban Handling Unit', unit.physical_container,
                    ['handling_unit_id', 'tag_kind'], as_dict=True) if unit.get('physical_container') else None
                identity = dict(label='Container', code=container.handling_unit_id
                    if container and container.tag_kind == 'Reusable Container' else None)
            else:
                identity = dict(label='Container' if unit.get('tag_kind') == 'Reusable Container'
                    else 'Stock Tag', code=unit.handling_unit_id)
            if not identity['code']:
                frappe.throw(f'Delivery Note row {row.idx}: printable tag code is unavailable; check its linked identity')
            codes[name] = identity
        result[row.name] = dict(codes[name])
    return result


def delivery_note_acknowledgement(doc):
    from cfg_kanban.services import media
    if doc.doctype != 'Delivery Note':
        frappe.throw('Acknowledgement printing requires a Delivery Note')
    note = _read('Delivery Note', doc.name)
    note.check_permission('print')
    _read('Company', note.company)
    if note.docstatus != 1 or cint(note.is_return):
        return None
    names = frappe.get_list(PROOF, filters={'delivery_note': note.name,
        'selling_company': note.company, 'customer': note.customer, 'state': 'Submitted'},
        pluck='name', limit_page_length=0)
    if not names:
        return None
    if len(names) != 1:
        frappe.throw('Delivery Note has multiple submitted proofs; reconcile its acknowledgement before printing')
    proof = _read(PROOF, names[0])
    delivery = _read(SESSION, proof.delivery_session)
    if (proof.delivery_note != note.name or proof.selling_company != note.company
            or proof.customer != note.customer or proof.state != 'Submitted'
            or delivery.delivery_note != note.name or delivery.delivery_proof != proof.name
            or delivery.selling_company != note.company or delivery.customer != note.customer
            or delivery.state != 'Closed'):
        frappe.throw('Delivery proof does not match this submitted Delivery Note', frappe.PermissionError)
    images = []
    for row in media.list_reference_media(PROOF, proof.name):
        if row.get('evidence_kind') != 'signature':
            continue
        image = media._get(row.media_id)
        if (image.reference_doctype != PROOF or image.reference_name != proof.name
                or image.media_class != 'delivery-proof-evidence' or image.status != 'available'):
            frappe.throw('Signature does not belong to this available delivery proof', frappe.PermissionError)
        if image.content_type not in IMAGE_TYPES or not 0 < cint(image.size_bytes) <= IMAGE_LIMIT:
            frappe.throw('Delivery signature must be a PNG, JPEG or WebP image up to 512 KB')
        version = canonical_key('dn-signature-image', image.media_id, image.get('version_id'),
            image.get('checksum_value'), image.size_bytes, str(image.get('confirmed_at')),
            str(image.modified))
        images.append(dict(media_id=image.media_id, version=version,
            src='/api/method/' + IMAGE_METHOD + '?' + urlencode(dict(
                delivery_note=note.name, proof_name=proof.name, media_id=image.media_id, version=version))))
    if cint(proof.signature_count) and not images:
        frappe.throw('Submitted delivery signature is unavailable; restore its evidence before printing acknowledgement')
    return dict(proof_name=proof.name, recipient_name=proof.recipient_name,
        captured_on=proof.get('captured_on') or proof.get('submitted_on'),
        disposition=proof.disposition, signatures=images)


def _signature_view(note, proof_name, media_id, version):
    from cfg_kanban.services import media
    context = delivery_note_acknowledgement(note)
    if not context or context['proof_name'] != proof_name or not any(
            row['media_id'] == media_id and row['version'] == version for row in context['signatures']):
        frappe.throw('Signature reference changed or is not available for this Delivery Note', frappe.PermissionError)
    return media.create_view_url(media_id, disposition='inline')


@frappe.whitelist(methods=['POST'])
def driver_signature_view_url(trip_name, print_job, delivery_note, proof_name,
                              media_id, version, operator_session_token):
    """Existing native checks run in the private bridge worker, never an elevated HTTP user."""
    from cfg_kanban.services import driver_routes, mobile_printing, media
    operator, _session = driver_routes._access(operator_session_token, 0)
    trip = driver_routes._trip(trip_name, operator)
    job = mobile_printing._job(trip, print_job, operator)
    if (job.document_type != 'Delivery Note' or job.document_name != delivery_note
            or job.status not in ('Prepared', 'Awaiting Confirmation')):
        frappe.throw('Signature preview requires this active Delivery Note print job', frappe.PermissionError)
    mobile_printing.get_profile(trip.company)
    note = mobile_printing._source(trip, job.stop_key or None, operator, job.document_type, job.document_name)
    if str(note.modified) != job.source_modified:
        frappe.throw('Print source changed; refresh and review the original print job', frappe.PermissionError)
    image = media._get(media_id)
    image.check_permission('read')
    return _signature_view(note, proof_name, media_id, version)


@frappe.whitelist(methods=['GET'])
def signature_image(delivery_note, proof_name, media_id, version):
    note = _read('Delivery Note', delivery_note)
    # No image proxy, persistence, public S3 access or caller-supplied redirect destination.
    target = _signature_view(note, proof_name, media_id, version)['url']
    response = redirect(target, code=302)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response
