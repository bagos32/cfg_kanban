"""Approved capture snapshots and exact certificate-output data ownership."""
import json

import frappe
from frappe.utils import cint, now_datetime

from cfg_kanban.services import certificate_data_model as model


def checked(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except (ValueError, TypeError, OverflowError) as error:
        frappe.throw(str(error))


def unpack(value):
    if not value:
        return {}
    return json.loads(value) if isinstance(value, str) else value


def validate_type(doc):
    fields = checked(model.definitions, [row.as_dict() for row in doc.get("capture_fields") or []])
    for row, field in zip(doc.get("capture_fields") or [], fields):
        row.value_scope = field["value_scope"]
        if field.get("default_value") not in (None, ""):
            row.default_value = str(field["default_value"])


def legacy_fields(master):
    rows = []
    if cint(master.get("certificate_process_capture_expiry")):
        rows.append(dict(field_key="printed_expiry", label="Printed Expiry", data_type="Date", scan_identifier="DATE"))
    if cint(master.get("certificate_process_capture_serial_boundary")):
        rows += [dict(field_key=key, label=label, data_type="Data", scan_identifier=identifier)
                 for key, label, identifier in (("first_output_serial", "First Printed Serial", "BOUNDARY"),
                                                ("last_output_serial", "Last Printed Serial", "END"))]
    return rows


def release_schema(master):
    rules = [row.as_dict() for row in master.get("certificate_output_rules") or []
             if row.operation == master.certificate_process_operation]
    rows = []
    types = {}
    for rule in rules:
        if rule["action"] != "Issue":
            continue
        certificate = frappe.get_doc("CFG Process Certificate Type", rule["certificate_type"])
        if certificate.docstatus != 1 or not certificate.active:
            frappe.throw("Capture requires an active approved Certificate Type revision")
        types[certificate.name] = dict(revision=cint(certificate.revision),
                                      validity_days=cint(certificate.validity_days))
        rows += [dict(row.as_dict(), certificate_type=certificate.name, revision=cint(certificate.revision))
                 for row in certificate.get("capture_fields") or []]
    configured = {row["field_key"] for row in rows}
    rows += [row for row in legacy_fields(master) if row["field_key"] not in configured]
    schema = dict(version=1, fields=checked(model.definitions, rows), certificate_types=types,
                  output_rules=[{key: row.get(key) for key in ("operation", "certificate_type", "action", "validity_days_override", "issue_scope")}
                                for row in rules])
    schema["schema_hash"] = model.signature(schema)
    return model.canonical(schema)


def schema_for(run, master=None):
    saved = unpack(run.get("certificate_data_schema_json"))
    if saved:
        digest = saved.pop("schema_hash", None)
        if saved.get("version") != 1 or model.signature(saved) != digest:
            frappe.throw("Certificate capture schema snapshot is invalid; use controlled recovery")
        saved["schema_hash"] = digest
        return saved
    # Historical runs are never silently assigned newly configured required fields.
    master = master or frappe.get_doc("CFG Kanban Master", run.kanban_master)
    return dict(version=0, schema_hash="legacy", fields=checked(model.definitions, legacy_fields(master)))


def values_for(run, captured_data=None, legacy=None, master=None):
    schema = schema_for(run, master)
    values = unpack(captured_data)
    if not isinstance(values, dict):
        frappe.throw("Certificate data must be a field/value object")
    values = dict(values)
    for key, value in (legacy or {}).items():
        if value not in (None, ""):
            if key in values and str(values[key]) != str(value):
                frappe.throw("Legacy and configured certificate values disagree: " + key)
            values[key] = value
    return checked(model.validate, schema, values, defaults=True)


def evidence(run, values, profile, session, event_token):
    return model.canonical(dict(schema_hash=schema_for(run)["schema_hash"], values=values,
        operator=profile.employee, operator_session=session.name, terminal_user=session.terminal_user,
        recorded_on=str(now_datetime()), event_token=event_token,
        input_source="Validated operator entry (scanner or touch)"))


def rules_for(run, master):
    schema = schema_for(run, master)
    return [frappe._dict(row) for row in schema["output_rules"]] if schema.get("version") else master.certificate_output_rules


def assert_output_values(run, identity, values):
    schema = schema_for(run)
    group_name = identity.get("group")
    if group_name:
        group = frappe.get_doc("CFG Certificate Output", group_name)
        from cfg_kanban.services.certificate_output_pool import assert_values
        assert_values(run, group, values)
        saved = unpack(group.get("certificate_data_json"))
        if saved:
            checked(model.require_compatible, schema, saved.get("values", {}), values)
        else:
            group.db_set("certificate_data_json", model.canonical(dict(schema_hash=schema["schema_hash"], values=values)))
    elif run.get("certificate_data_json"):
        saved = unpack(run.certificate_data_json)
        checked(model.require_compatible, schema, saved.get("values", {}), values)
    if identity.get("mode") == "Merge Existing":
        assert_existing_tag(run, identity["handling_unit"], values)


def assert_existing_tag(run, handling_unit, values):
    from cfg_kanban.services.certificate_output_evidence import certificate_output_evidence
    unit = frappe.get_doc("CFG Kanban Handling Unit", handling_unit)
    proof = certificate_output_evidence(unit.name, unit.process_certificate_set, unit.item_code, unit.stock_uom)
    schema = schema_for(run)
    keys = [f["field_key"] for f in schema["fields"] if f["value_scope"] == "Shared Value"]
    for key in keys:
        if key not in values:
            continue
        known = set()
        for output in proof:
            episodes = output.get("progress") or [output]
            for episode in episodes:
                captured = unpack(episode.get("certificate_data_json"))
                value = captured.get("values", {}).get(key, episode.get(key))
                if value is not None:
                    known.add(model.canonical(value))
        if known != {model.canonical(values[key])}:
            frappe.throw(f"{key} is missing or different on the existing tag; use a separate output tag")


def validate_repack_capture(doc, method=None):
    """A native Desk submit must not bypass the capture or output compatibility gate."""
    if doc.get("purpose") != "Repack":
        return
    name = frappe.db.get_value("CFG Process Certificate Run", {"repack_stock_entry": doc.name}, "name")
    if not name:
        return
    run = frappe.get_doc("CFG Process Certificate Run", name)
    if not run.get("certificate_data_schema_json"):
        return
    schema = schema_for(run)
    if run.status != "Awaiting ERP Submission" or run.company != doc.company:
        frappe.throw("Certificate capture does not authorize this Repack")
    rows = frappe.get_all("CFG Certificate Process Progress", filters={"certificate_process_run":run.name,
        "status":"Recorded"}, fields=["name","certificate_data_json","output_group"], limit_page_length=0)
    captured = [unpack(row.certificate_data_json) for row in rows] or [unpack(run.certificate_data_json)]
    for saved in captured:
        if saved.get("schema_hash") != schema["schema_hash"]:
            frappe.throw("Certificate output evidence does not match its released schema")
        checked(model.validate, schema, saved.get("values", {}))
    if run.get("unified_inputs"):
        # The unified Repack validator separately locks and verifies every exact source,
        # output group and native row. Here we verify each group's data agreement.
        for row in rows:
            group = frappe.get_doc("CFG Certificate Output", row.output_group)
            saved = unpack(group.certificate_data_json)
            checked(model.require_compatible, schema, saved.get("values", {}), unpack(row.certificate_data_json).get("values", {}))
    elif run.output_tag_mode == "Merge Existing":
        assert_existing_tag(run, run.output_handling_unit, unpack(run.certificate_data_json).get("values", {}))


@frappe.whitelist()
def preview_capture(cycle_name, payload, staged=None, operator_session_token=None):
    from cfg_kanban.services.certificate_process import _require_run_operator
    name = frappe.db.get_value("CFG Process Certificate Run", {"kanban_cycle": cycle_name}, "name")
    if not name:
        frappe.throw("Open a released Certificate Process before scanning certificate data")
    run = frappe.get_doc("CFG Process Certificate Run", name)
    profile, _session = _require_run_operator(run, operator_session_token, "complete")
    from cfg_kanban.services.certificate_inputs import assert_scope
    assert_scope(run, profile)
    if run.status != "In Progress":
        frappe.throw("Certificate data can only be scanned for an In Progress run")
    return checked(model.parse_scan, schema_for(run), payload, unpack(staged))


@frappe.whitelist()
def label_preview(certificate_type, values, delimiter=0):
    """Non-secret data labels; ordinary approved configuration permissions apply."""
    doc = frappe.get_doc("CFG Process Certificate Type", certificate_type)
    doc.check_permission("write")
    if doc.docstatus != 1 or not doc.active:
        frappe.throw("Select an approved active Certificate Type")
    schema = dict(fields=checked(model.definitions, [row.as_dict() for row in doc.capture_fields]))
    payload = checked(model.encode_scan, schema, unpack(values), bool(cint(delimiter)))
    from cfg_kanban.services.printing import get_qr_svg
    return dict(payload=payload, values=checked(model.parse_scan, schema, payload), svg=get_qr_svg(payload))
