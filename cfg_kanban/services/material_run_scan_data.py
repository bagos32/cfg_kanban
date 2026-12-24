"""Optional, Card-configured CMD data entry pinned to each Material Run.

Reuse the Certificate Type's approved typed identifiers. Values are operator
observations, not certificate issuance or authority to change a Stock Tag.
"""
from contextlib import contextmanager
from contextvars import ContextVar

import frappe

from cfg_kanban.services import certificate_data as capture
from cfg_kanban.services import certificate_data_model as model

NORMAL = "Normal Flow"
COMPOUND = "Normal and CMD"
DATA = "material_run_data_json"
CAPTURING = ContextVar("cfg_material_run_data_capture", default=False)


@contextmanager
def capturing():
    token = CAPTURING.set(True)
    try:
        yield
    finally:
        CAPTURING.reset(token)


def type_fields(doc):
    if doc.docstatus != 1 or not doc.active:
        frappe.throw("Material Run QR fields require an active approved Certificate Type revision")
    rows = [row.as_dict() for row in doc.get("capture_fields") or []]
    if not rows:
        rows = [dict(field_key=key, label=label, data_type=kind, scan_identifier=identifier)
                for key, label, kind, identifier in (
                    ("printed_expiry", "Printed Expiry", "Date", "DATE"),
                    ("first_output_serial", "First Printed Serial", "Data", "BOUNDARY"),
                    ("last_output_serial", "Last Printed Serial", "Data", "END"))]
    return capture.checked(model.definitions, rows)


@frappe.whitelist()
def configuration_options(card_name, certificate_type):
    card = frappe.get_doc("CFG Kanban Card", card_name)
    card.check_permission("write")
    doc = frappe.get_doc("CFG Process Certificate Type", certificate_type)
    doc.check_permission("read")
    return dict(fields=type_fields(doc))


def release_schema(master, card, profile):
    mode = card.get("material_run_data_input") or NORMAL
    if mode not in (NORMAL, COMPOUND):
        frappe.throw("Choose Normal Flow or Normal and CMD for Material Run Scan Commands")
    if mode == NORMAL:
        return None
    if master.control_type != "Production" or profile.material_run_control == "Disabled":
        frappe.throw("CMD data entry requires an enabled Production Material Run operation")
    name = card.get("material_run_data_certificate_type")
    if not name:
        frappe.throw("Select the approved Certificate Type that defines this operation's bag QR")
    doc = frappe.get_doc("CFG Process Certificate Type", name)
    fields = type_fields(doc)
    by_key = {field["field_key"]: field for field in fields}
    boundary = card.get("material_run_data_boundary_field") or None
    expiry = card.get("material_run_data_expiry_field") or None
    if not boundary and not expiry:
        frappe.throw("Map at least a Material Run boundary field or expiry field")
    if boundary:
        if boundary not in by_key or by_key[boundary]["data_type"] not in ("Data", "Integer"):
            frappe.throw("Material Run boundary must map to a Data or Integer certificate field")
    if expiry and (expiry not in by_key or by_key[expiry]["data_type"] != "Date"
                   or by_key[expiry]["value_scope"] != "Shared Value"):
        frappe.throw("Material Run expiry must map to a shared Date certificate field")
    schema = dict(version=1, master=master.name, card=card.name, company=master.company,
        operation=profile.operation, certificate_type=doc.name, revision=doc.revision,
        boundary_field=boundary if (profile.material_run_output_boundary or "None") != "None" else None,
        expiry_field=expiry, fields=fields)
    schema["schema_hash"] = model.signature(schema)
    return model.canonical(schema)


def validate_card(card):
    mode = card.get("material_run_data_input") or NORMAL
    if mode == NORMAL:
        return
    if card.card_type not in ("Physical Unit Card", "Physical Batch Card", "Process Kanban", "Station Kanban"):
        frappe.throw("Material Run scan commands belong to Production Cards only")
    master = frappe.get_doc("CFG Kanban Master", card.kanban_master)
    profiles = [p for p in master.get("operation_profiles") or []
        if p.material_run_control in ("Optional", "Required Before Progress")
        and (not card.operation or p.operation == card.operation)]
    if not profiles:
        frappe.throw("Enable Material Run Control on this Card's configured operation before enabling CMD scans")
    for profile in profiles:
        release_schema(master, card, profile)


def schema_for(execution, kanban_card=None):
    cycle = frappe.get_doc("CFG Kanban Cycle", execution.kanban_cycle)
    if kanban_card is not None and not isinstance(kanban_card, str):
        frappe.throw("Choose one saved Kanban Card identity")
    card = frappe.get_doc("CFG Kanban Card", kanban_card or cycle.kanban_card)
    if (card.get("material_run_data_input") or NORMAL) == NORMAL:
        return None
    if (not card.active or card.blocked or card.kanban_master != execution.kanban_master
            or card.card_type not in ("Physical Unit Card", "Physical Batch Card", "Process Kanban", "Station Kanban")):
        frappe.throw("The CMD scan Card is inactive, blocked or belongs to another production context")
    if card.card_type in ("Process Kanban", "Station Kanban"):
        if (card.active_cycle != execution.kanban_cycle or card.operation != execution.operation
                or (card.card_type == "Station Kanban" and card.workstation != execution.workstation)):
            frappe.throw("The CMD scan Card does not own this active operation or workstation")
    elif card.active_cycle != cycle.name:
        owner = frappe.get_doc("CFG Kanban Cycle", card.active_cycle) if card.active_cycle else None
        work_order = frappe.db.get_value("Job Card", execution.job_card, "work_order") if execution.job_card else None
        if not owner or not work_order or owner.work_order != work_order or cycle.work_order != work_order:
            frappe.throw("The CMD scan Card belongs to a different Work Order")
    master = frappe.get_doc("CFG Kanban Master", execution.kanban_master)
    if cycle.company != master.company or card.company != master.company:
        frappe.throw("The CMD scan Card Company differs from the production Company")
    profile = frappe._dict(operation=execution.operation,material_run_control=execution.material_run_control,
        material_run_output_boundary=execution.material_run_output_boundary)
    return capture.unpack(release_schema(master, card, profile))


def checked_schema(raw, run):
    schema = dict(raw)
    digest = schema.pop("schema_hash", None)
    if (schema.get("version") != 1 or not digest or model.signature(schema) != digest
            or schema.get("master") != run.kanban_master
            or schema.get("operation") != run.operation):
        frappe.throw("Material Run scan configuration changed; use controlled execution recovery")
    schema["schema_hash"] = digest
    return schema


def preview(execution, payload, staged=None, kanban_card=None):
    schema = schema_for(execution, kanban_card)
    if not schema:
        frappe.throw("CMD bag data is disabled on this Card. Set Material Run Scan Commands to Normal and CMD on the Card. Normal scanning remains available")
    staged = capture.unpack(staged)
    if not isinstance(staged, dict):
        frappe.throw("Staged Material Run data must be a field/value object")
    if staged and staged.get("schema_hash") != schema["schema_hash"]:
        frappe.throw("The Card's CMD settings changed; reopen the Material Run form and rescan")
    values = capture.checked(model.parse_scan, schema, payload, staged.get("values", {}))
    boundary = values.get(schema["boundary_field"]) if schema["boundary_field"] else None
    return dict(scan_type="Data", values=values, schema_hash=schema["schema_hash"],
        boundary=str(boundary) if boundary is not None else None,
        printed_expiry=values.get(schema["expiry_field"]) if schema["expiry_field"] else None)


def confirmed(execution, values, boundary, printed_expiry=None, kanban_card=None, replay=None):
    values = capture.unpack(values)
    if not values and not printed_expiry:
        return None
    if replay and replay.get(DATA):
        if replay.process_execution != execution.name:
            frappe.throw("The recorded Material Run belongs to another execution")
        schema = values_for(replay, execution)["schema"]
        if kanban_card and kanban_card != schema["card"]:
            frappe.throw("The original Material Run was confirmed from a different Card")
    else:
        schema = schema_for(execution, kanban_card)
    if not schema:
        frappe.throw("This execution uses Normal Flow; CMD data is not enabled")
    if not isinstance(values, dict):
        frappe.throw("Material Run data must be a field/value object")
    if values.get("schema_hash") != schema["schema_hash"]:
        frappe.throw("The Card's CMD settings changed; reopen the Material Run form and rescan")
    values = dict(values.get("values") or {})
    if printed_expiry:
        if not schema["expiry_field"]:
            frappe.throw("This operation has no configured CMD expiry field")
        field = next(f for f in schema["fields"] if f["field_key"] == schema["expiry_field"])
        date = capture.checked(model.typed_value, field, printed_expiry)
        if schema["expiry_field"] in values and values[schema["expiry_field"]] != date:
            frappe.throw("Material Run expiry differs from its reviewed label data")
        values[schema["expiry_field"]] = date
    values = capture.checked(model.validate, schema, values, partial=True)
    if schema["boundary_field"] in values:
        if str(values[schema["boundary_field"]]) != str(boundary if boundary is not None else ""):
            frappe.throw("Material Run boundary differs from its reviewed label data")
    return model.canonical(dict(schema=schema, schema_hash=schema["schema_hash"], values=values,
        input_source="Operator-confirmed scan/touch data; not certificate issuance"))


def values_for(run, execution=None):
    raw = run.get(DATA)
    if not raw:
        return None
    saved = capture.unpack(raw)
    schema = checked_schema(saved.get("schema") or {}, run)
    if saved.get("schema_hash") != schema["schema_hash"]:
        frappe.throw("Material Run label data differs from its released scan configuration")
    values = capture.checked(model.validate, schema, saved.get("values", {}), partial=True)
    return dict(schema=schema, values=values,
        printed_expiry=values.get(schema["expiry_field"]) if schema["expiry_field"] else None)


def summary(run, execution=None):
    saved = values_for(run, execution)
    if not saved:
        return None
    return dict(printed_expiry=saved["printed_expiry"], fields=[
        dict(label=field["label"], value=saved["values"][field["field_key"]])
        for field in saved["schema"]["fields"] if field["field_key"] in saved["values"]],
        status="Operator-confirmed label data")


def validate_source_expiry(execution, run):
    """Never let a scanned date contradict the exact certified packaging sources."""
    saved = values_for(run, execution)
    if not saved or not saved["printed_expiry"]:
        return
    from cfg_kanban.services.certificate_output_evidence import certificate_output_evidence
    filters = dict(process_execution=execution.name, status=["in", ["Open", "Partially Used", "Carry Forward"]],
        remaining_qty=[">", 0.000001])
    if not execution.allow_material_carry_forward:
        filters["material_run"] = run.name
    rows = frappe.get_all("CFG Kanban Operation Material Draw", filters=filters,
        fields=["source_handling_unit"], limit_page_length=0)
    for name in sorted({row.source_handling_unit for row in rows}):
        unit = frappe.get_doc("CFG Kanban Handling Unit", name)
        for output in certificate_output_evidence(unit.name, unit.process_certificate_set, unit.item_code, unit.stock_uom):
            if saved["schema"]["certificate_type"] not in output.get("certificate_types", []):
                continue
            for episode in output.get("progress") or [output]:
                values = capture.unpack(episode.get("certificate_data_json")).get("values", {})
                known = values.get(saved["schema"]["expiry_field"], episode.get(saved["schema"]["expiry_field"]))
                if known is not None and str(known)[:10] != saved["printed_expiry"]:
                    frappe.throw("Scanned bag expiry differs from the certified source material. Check the physical bag and source tag; neither date was overwritten")
