"""Released printed-Item checks, bound to exact sources through existing audit events.

Barcode scans prove validated operator entry, not scanner hardware provenance.
No stock is reserved here. Start rechecks every proof against its locked source.
"""
import json

import frappe
from frappe.utils import cint

from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key

POLICY = "item_barcode_policy_json"
EVIDENCE = "item_barcode_evidence_json"
REQUIRE = "certificate_process_require_item_barcode"
SHARED = "certificate_process_shared_item_code"
ALLOWLIST = "certificate_item_barcode_allowlist"
VARIANT = "certificate_print_variant"
EVENT = "CFG Kanban Event"
RUN = "CFG Process Certificate Run"
SCANNED = "Certificate Printed Item Barcode Scanned"
VERIFIED = "Certificate Source Item Barcode Verified"
SETUP_ROLES = {"System Manager", "Manufacturing Manager", "Stock Manager", "Purchase Manager", "CFG Kanban System Maintenance"}


class CertificateItemBarcodeError(getattr(frappe, "ValidationError", ValueError)):
    """The selected lot needs a fresh printed barcode, rather than a quantity edit."""


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _barcode(value):
    if not isinstance(value, str):
        frappe.throw("Scan the exact printed Item Barcode as text, including its leading zeroes")
    code = value.strip(" \t\r\n")
    if not code or len(code) > 140 or any(ord(char) < 32 and char != "\x1d" for char in code) or code.upper().startswith(("CFG:CMD:", "CFG:QTY:", "CFG:SELECT:", "CMD:")):
        frappe.throw("Scan a printed ERPNext Item Barcode, not a command or compound data label")
    return code


def allowlist(card):
    raw = card.get(ALLOWLIST) or ""
    if not isinstance(raw, str):
        frappe.throw("Approved Printed Item Barcodes must contain one exact barcode per line")
    rows = [_barcode(line) for line in raw.replace("\r\n", "\n").split("\n") if line.strip(" \t\r\n")]
    if len(rows) > 100 or len(set(rows)) != len(rows):
        frappe.throw("Use at most 100 distinct Approved Printed Item Barcodes, one per line")
    return sorted(rows)


def _setup_permission():
    if frappe.session.user != "Administrator" and not SETUP_ROLES.intersection(frappe.get_roles()):
        frappe.throw("Only a Kanban setup manager may change Certificate printed-barcode rules", frappe.PermissionError)


def _registered(item):
    return {row.barcode for row in frappe.get_all("Item Barcode",
        filters={"parent": item, "parenttype": "Item", "parentfield": "barcodes"},
        fields=["barcode"], limit_page_length=0) if row.barcode}


def validate_master(master):
    current = (cint(master.get(REQUIRE)), cint(master.get(SHARED)))
    before = None if master.is_new() else master.get_doc_before_save()
    previous = (cint(before.get(REQUIRE)), cint(before.get(SHARED))) if before else (0, 0)
    if current != previous:
        _setup_permission()
    if not any(current):
        return
    if master.control_type != "Certificate Process":
        frappe.throw("Printed Item Barcode rules apply only to Certificate Process Masters")
    if current[0] and not _registered(master.item_code):
        frappe.throw("Printed Item Barcode setup is missing: register this Item's printed barcodes in ERPNext Item → Barcodes")


def validate_card(card):
    before = None if card.is_new() else card.get_doc_before_save()
    current = (card.get(ALLOWLIST) or "", card.get(VARIANT) or "")
    previous = (before.get(ALLOWLIST) or "", before.get(VARIANT) or "") if before else ("", "")
    if current != previous:
        _setup_permission()
    if not any(current):
        return
    master = frappe.get_doc("CFG Kanban Master", card.kanban_master) if card.kanban_master else None
    if not master or master.control_type != "Certificate Process" or card.card_type not in ("Physical Unit Card", "Physical Batch Card"):
        frappe.throw("Printed Item Barcode allowlists apply only to physical Certificate Process Cards")
    codes = allowlist(card)
    for code in codes:
        _match({"expected_item": master.item_code, "allowlist": []}, code)
    card.certificate_item_barcode_allowlist = "\n".join(codes)


def release_policy(master, card=None):
    required = bool(cint(master.get(REQUIRE)))
    facts = dict(version=1, required=required, expected_item=master.item_code)
    if required:
        if not card:
            frappe.throw("A physical Card is required to release the printed Item Barcode rules")
        if card.kanban_master != master.name:
            frappe.throw("Printed Item Barcode policy Card and Master do not match")
        codes = allowlist(card)
        if cint(master.get(SHARED)) and not codes:
            frappe.throw("This Item code is shared by brands/print variants. Configure Approved Printed Item Barcodes on this Card before release")
        if not _registered(master.item_code):
            frappe.throw("Printed Item Barcode setup is missing on ERPNext Item → Barcodes; this run cannot be released")
        for code in codes:
            _match(dict(expected_item=master.item_code, allowlist=[]), code)
        item = frappe.db.get_value("Item", master.item_code, ["item_name", "brand"], as_dict=True) or {}
        facts.update(shared_item_code=bool(cint(master.get(SHARED))), allowlist=codes,
                     card=card.name, variant=card.get(VARIANT) or "",
                     item_name=item.get("item_name") or master.item_code, brand=item.get("brand") or "")
    facts["policy_hash"] = canonical_key("certificate-item-barcode-policy", facts)
    return _json(facts)


def policy(run):
    raw = run.get(POLICY)
    if not raw:
        return dict(required=False, expected_item=run.get("item_code"))  # Historical runs retain their release rules.
    try:
        facts = json.loads(raw)
        digest = facts.pop("policy_hash")
        valid = facts.get("version") == 1 and facts.get("expected_item") == run.item_code and isinstance(facts.get("required"), bool)
        if facts.get("required"):
            codes = facts.get("allowlist")
            valid = valid and isinstance(codes, list) and len(codes) <= 100 and all(isinstance(code, str) for code in codes)
            valid = valid and (not facts.get("shared_item_code") or bool(codes))
        valid = valid and canonical_key("certificate-item-barcode-policy", facts) == digest
    except (TypeError, ValueError, KeyError, AttributeError):
        valid = False
    if not valid:
        frappe.throw("Released printed Item Barcode policy is invalid; request controlled recovery")
    facts["policy_hash"] = digest
    return facts


def required(run):
    return bool(policy(run)["required"])


def context(run):
    facts = policy(run)
    return {key: facts.get(key) for key in ("required", "expected_item", "item_name", "brand", "variant", "shared_item_code")}


def _match(facts, barcode):
    code = _barcode(barcode)
    # MariaDB's column collation may be case-insensitive. Compare the returned text
    # exactly rather than changing case, numeric type, leading zeroes, qty or UOM.
    matches = [row for row in frappe.get_all("Item Barcode",
        filters={"barcode": code, "parenttype": "Item", "parentfield": "barcodes"},
        fields=["name", "barcode", "parent", "uom"], limit_page_length=0) if row.barcode == code]
    if not matches:
        frappe.throw("Unknown printed Item Barcode. Register it in ERPNext Item → Barcodes and scan again")
    if len(matches) != 1:
        frappe.throw("Ambiguous printed Item Barcode. Correct the ERPNext Item Barcode records before starting")
    if matches[0].parent != facts["expected_item"]:
        frappe.throw("Printed Item Barcode does not match the released expected Item " + facts["expected_item"] + "; scan the correct pouch, pack or carton")
    if facts.get("allowlist") and code not in facts["allowlist"]:
        frappe.throw("This printed barcode is not approved for this Card's released brand/print variant; scan an allowed pack")
    return dict(barcode=code, matched_item=matches[0].parent, item_barcode_row=matches[0].name,
                packaging_uom=matches[0].uom)  # Informational only; never used as a quantity conversion.


def _ready(cycle, token):
    from cfg_kanban.services.certificate_process import _locked_run, _require_run_operator
    from cfg_kanban.services.certificate_inputs import assert_scope
    run = _locked_run(cycle)
    profile, session = _require_run_operator(run, token, "start")
    assert_scope(run, profile)
    if run.status != "Ready" or not required(run):
        frappe.throw("No released Certificate Process is waiting for a printed Item Barcode")
    return run, profile, session


@frappe.whitelist(methods=["POST"])
def scan_item_barcode(cycle_name, barcode, event_token, operator_session_token=None):
    run, profile, session = _ready(cycle_name, operator_session_token)
    if not isinstance(event_token, str) or not event_token.strip() or len(event_token) > 140:
        frappe.throw("A stable barcode scan token is required")
    facts = policy(run)
    match = _match(facts, barcode)
    event = record(SCANNED, card=run.kanban_card, cycle=run.kanban_cycle,
        reference_doctype=RUN, reference_name=run.name, operator=profile.employee,
        operator_session=session.name, terminal_user=session.terminal_user,
        material_item=run.item_code,
        idempotency_key=canonical_key("certificate-printed-item-scan", run.name, session.name, event_token),
        payload=dict(match, policy_hash=facts["policy_hash"], run=run.name,
                     entry_method="Scanner-led validated operator entry; hardware provenance not asserted"))
    saved = json.loads(event.payload_json)
    if saved.get("barcode") != match["barcode"] or saved.get("policy_hash") != facts["policy_hash"]:
        frappe.throw("This barcode scan token was already used for different evidence; scan again")
    return dict(scan_event=event.name, barcode=match["barcode"], matched_item=run.item_code)


def source_facts(run, source):
    unit, declaration = source.get("unit"), source.get("declaration")
    facts = dict(source_identity=source["source_identity"], source_kind=source["kind"],
        handling_unit=unit.name if unit else None, declaration=declaration.name if declaration else None,
        physical_container=source.get("physical_container"), batch=source.get("batch") or "",
        company=run.company, item_code=run.item_code, stock_uom=run.stock_uom,
        warehouse=run.source_warehouse)
    if unit:
        facts["origin"] = {key: str(unit.get(key) or "") for key in
                           ("origin_reference_doctype", "origin_reference_name", "origin_reference_row", "packed_on")}
    if source.get("physical_container") and unit:
        members = frappe.get_all("CFG Kanban Container Content",
            filters={"container_handling_unit": source["physical_container"], "state": "Loaded"},
            fields=["name", "content_handling_unit"], limit_page_length=2)
        if len(members) != 1 or members[0].content_handling_unit != unit.name:
            frappe.throw("The physical container now has different contents; rescan its printed barcode and source", CertificateItemBarcodeError)
        facts["container_membership"] = members[0].name
    return facts


def _audit_event(name, event_type, run, profile, session, lock=False):
    if not isinstance(name, str) or not name or len(name) > 140:
        frappe.throw("Scan the printed Item Barcode and then its exact source before starting", CertificateItemBarcodeError)
    if lock:
        frappe.db.sql("select name from `tabCFG Kanban Event` where name=%s for update", name)
    event = frappe.db.get_value(EVENT, name,
        ["name", "event_type", "reference_doctype", "reference_name", "operator", "operator_session", "user", "event_datetime", "payload_json"],
        as_dict=True)
    if (not event or event.event_type != event_type or event.reference_doctype != RUN
            or event.reference_name != run.name or event.operator != profile.employee
            or event.operator_session != session.name or event.user != session.terminal_user):
        frappe.throw("Printed Item Barcode evidence does not belong to this Run and current operator session; scan again", CertificateItemBarcodeError)
    try:
        payload = json.loads(event.payload_json)
    except (TypeError, ValueError):
        payload = None
    if not isinstance(payload, dict):
        frappe.throw("Printed Item Barcode evidence is invalid; scan again", CertificateItemBarcodeError)
    return event, payload


def validate_verification(run, source, verification, profile, session):
    if not required(run):
        return None
    event, payload = _audit_event(verification, VERIFIED, run, profile, session)
    facts = policy(run)
    if payload.get("policy_hash") != facts["policy_hash"] or payload.get("source") != source_facts(run, source):
        frappe.throw("The source lot, Batch or container contents changed after the barcode check; scan its printed Item Barcode again", CertificateItemBarcodeError)
    match = _match(facts, payload.get("barcode"))
    return dict(payload, **match, verification_event=event.name,
                operator=event.operator, operator_session=event.operator_session,
                terminal_user=event.user, verified_on=str(event.event_datetime))


def preview_verification(run, source, scan_event, verification, profile, session):
    if not required(run):
        return {}
    if verification:
        evidence = validate_verification(run, source, verification, profile, session)
        return dict(item_barcode=evidence["barcode"], barcode_verification=evidence["verification_event"])
    original, payload = _audit_event(scan_event, SCANNED, run, profile, session, lock=True)
    facts = policy(run)
    if payload.get("policy_hash") != facts["policy_hash"]:
        frappe.throw("Barcode evidence has a different released policy; scan again")
    match = _match(facts, payload.get("barcode"))
    source_snapshot = source_facts(run, source)
    key = canonical_key("certificate-printed-item-source", original.name)
    existing = frappe.db.get_value(EVENT, {"idempotency_key": key}, ["name", "payload_json"], as_dict=True)
    if existing:
        evidence = validate_verification(run, source, existing.name, profile, session)
        return dict(item_barcode=evidence["barcode"], barcode_verification=existing.name)
    event = record(VERIFIED, card=run.kanban_card, cycle=run.kanban_cycle,
        reference_doctype=RUN, reference_name=run.name, operator=profile.employee,
        operator_session=session.name, terminal_user=session.terminal_user,
        handling_unit=source_snapshot["handling_unit"], material_item=run.item_code,
        material_batch=source.get("batch"), source_event_id=original.name, idempotency_key=key,
        payload=dict(match, policy_hash=facts["policy_hash"], run=run.name, source=source_snapshot,
                     scanned_on=str(original.event_datetime)))
    return dict(item_barcode=match["barcode"], barcode_verification=event.name)


def resolve_legacy_source(run, scan, lock=False):
    from cfg_kanban.services.certificate_inputs import resolve_source
    source = resolve_source(run, scan, lock=lock)
    if source["kind"] != "ERP Stock":
        frappe.throw("This released Stock Tags Only run requires posted ERP stock")
    return source


def assert_progress_sources(run, claim_names=None):
    """Reuse immutable checks for the exact lot used by a new physical report.

    Quantity changes do not expire a check. A bin refill/changed Batch cannot turn
    a previous lot's proof into permission to use new material. Exact Manufacture
    binding of the original declaration is continuation, not another source lot.
    """
    if not required(run):
        return
    from cfg_kanban.services import certificate_inputs as material
    claims = material.inputs(run) if run.unified_inputs else [run]
    facts = policy(run)
    for claim in claims:
        if claim_names is not None and claim.name not in claim_names:
            continue
        try:
            evidence = json.loads(claim.get(EVIDENCE) or "{}")
            saved = evidence["source"]
            valid = isinstance(saved, dict) and evidence["policy_hash"] == facts["policy_hash"]
        except (TypeError, ValueError, KeyError):
            valid = False
        if not valid:
            frappe.throw("Saved printed Item Barcode evidence is missing or invalid; stop and request controlled source reconciliation", CertificateItemBarcodeError)
        if saved.get("declaration") and saved.get("source_kind") == "Declared Output":
            declaration = material._lock(material.DECLARATION, saved["declaration"])
            if declaration.status == "Posted":
                _, _, unit = material._binding_facts(claim)
                if claim.bound_handling_unit != unit.name:
                    frappe.throw("The claimed declaration bound to a different stock identity; reconcile before reporting", CertificateItemBarcodeError)
                current = dict(kind="Declared Output", declaration=declaration, unit=None,
                    source_identity=canonical_key("certificate-physical-source", material.DECLARATION, declaration.name),
                    batch=declaration.get("planned_batch"), physical_container=declaration.physical_container)
                if declaration.physical_container:
                    memberships = frappe.db.sql(
                        "select content_handling_unit from `tabCFG Kanban Container Content` "
                        "where container_handling_unit=%s and state='Loaded' for update",
                        declaration.physical_container, as_dict=True)
                    if len(memberships) != 1 or memberships[0].content_handling_unit != unit.name:
                        frappe.throw("The original bin now has different contents; do not reuse its previous barcode check", CertificateItemBarcodeError)
            else:
                scan = declaration.container_code or declaration.tag_code
                current = material.resolve_source(run, scan, lock=True)
        else:
            unit = frappe.get_doc(material.HU, saved.get("physical_container") or saved.get("handling_unit"))
            current = material.resolve_source(run, unit.handling_unit_id, lock=True)
        if source_facts(run, current) != saved:
            frappe.throw("The source lot, Batch or bin contents changed after Start; stop and reconcile this Run before certifying another lot", CertificateItemBarcodeError)


def validate_run(run, before):
    if before and any(run.get(key) != before.get(key) for key in (POLICY, EVIDENCE)):
        frappe.throw("Released printed Item Barcode rules and evidence are immutable; use Certificate Process actions")
    if run.is_new() and run.kanban_master:
        enabled = cint(frappe.db.get_value("CFG Kanban Master", run.kanban_master, REQUIRE))
        if enabled or required(run):
            from cfg_kanban.services.certificate_inputs import WRITING
            if not WRITING.get() or not required(run):
                frappe.throw("Release this barcode-controlled Run through its physical Certificate Process Card")
    if required(run):
        policy(run)  # Also protects the expected Item against later direct changes.


@frappe.whitelist(methods=["POST"])
def preview_certificate_source(cycle_name, scan_value, qty, barcode_scan_event=None,
                               barcode_verification=None, operator_session_token=None):
    run, profile, session = _ready(cycle_name, operator_session_token)
    if run.unified_inputs:
        frappe.throw("Use the shared Certificate Input preview for this Run")
    from cfg_kanban.services.certificate_input_model import positive
    try:
        quantity = positive(qty)
    except ValueError as error:
        frappe.throw(str(error))
    source = resolve_legacy_source(run, scan_value, lock=True)
    if quantity > source["available"] + 0.000001:
        frappe.throw("Requested quantity exceeds this exact source availability")
    evidence = preview_verification(run, source, barcode_scan_event, barcode_verification, profile, session)
    return dict(scan_value=scan_value, source_identity=source["source_identity"], source_code=source["code"],
                source_kind=source["kind"], qty=quantity, batch_no=source["batch"], stock_uom=run.stock_uom,
                available_qty=source["available"], **evidence)
