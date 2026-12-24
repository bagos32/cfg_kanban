"""Cycle-pinned, allowlisted certificate data inheritance from actual material use."""
import json
from html import escape

import frappe
from frappe.utils import cint, getdate, today, get_datetime, now_datetime

from cfg_kanban.services import certificate_data as capture
from cfg_kanban.services import certificate_data_model as model

TYPE_MAP = {"Date": "Date", "Data": "Data", "Int": "Integer", "Float": "Float"}
CUSTOM_PREFIX = "custom_cfg_certificate_"


def targets():
    """Explicit native expiry plus administrator-created, purpose-named custom metadata."""
    result = {"expiry_date": "Date"}
    for field in frappe.get_meta("Batch").fields:
        if (field.fieldname.startswith(CUSTOM_PREFIX) and field.fieldtype in TYPE_MAP
                and cint(field.get("is_custom_field")) and not cint(field.permlevel)
                and not cint(field.hidden) and not field.get("fetch_from")):
            result[field.fieldname] = TYPE_MAP[field.fieldtype]
    return result


def _master_scope(master):
    """Use the same BOM/profile scope for binding validation and setup choices."""
    items, bom_operations = set(), set()
    if master.get("bom"):
        bom = frappe.get_doc("BOM", master.bom)
        items.update(row.item_code for row in bom.items)
        bom_operations.update(row.operation for row in bom.get("operations") or [] if row.operation)
    items.update(row.item_code for row in master.get("material_flow_rules") or [])
    operations = bom_operations | {row.operation for row in master.get("operation_profiles") or [] if row.operation}
    return items, operations, bom_operations


def master_rules(master):
    rules = []
    rows = master.get("certificate_data_bindings") or []
    if not rows:
        return rules
    if master.control_type != "Production":
        frappe.throw("Certificate data bindings are supported on Production Masters only")
    allowed = targets()
    bom_items, operations, _bom_operations = _master_scope(master)
    seen = set()
    for row in rows:
        if not cint(row.get("enabled", 1)):
            continue
        if row.input_item not in bom_items:
            frappe.throw("Binding Input Item must be an actual BOM or configured material-flow component")
        if row.operation and row.operation not in operations:
            choices = ", ".join(escape(value) for value in sorted(operations)) or "none configured"
            frappe.throw("Binding Operation is outside this Master's configured operations. "
                f"Selected: {escape(row.operation)}. Master: {escape(master.name)}. Allowed consuming operations: {choices}. "
                "Choose the production step that consumes the certified input. "
                "Leave this optional restriction blank only when the binding should apply across operations.")
        certificate = frappe.get_doc("CFG Process Certificate Type", row.certificate_type)
        if certificate.docstatus != 1 or not certificate.active:
            frappe.throw("Binding source must use an active approved Certificate Type revision")
        fields = capture.checked(model.definitions, [r.as_dict() for r in certificate.get("capture_fields") or []])
        # Existing approved printing revisions may predate configurable fields.
        if not fields:
            fields = model.definitions([
                dict(field_key="printed_expiry", label="Printed Expiry", data_type="Date", scan_identifier="DATE"),
                dict(field_key="first_output_serial", label="First Printed Serial", data_type="Data", scan_identifier="BOUNDARY"),
                dict(field_key="last_output_serial", label="Last Printed Serial", data_type="Data", scan_identifier="END")])
        field = next((r for r in fields if r["field_key"] == row.source_field), None)
        if not field:
            frappe.throw("Binding source field does not exist in that certificate revision")
        context = row.target_context
        if context == "Finished Batch":
            if allowed.get(row.target_field) != field["data_type"]:
                frappe.throw("Binding target is unavailable or has an incompatible data type")
            if field["value_scope"] == "Per Report":
                frappe.throw("Per-report values belong to Source Trace, not a lot-wide Batch field")
            if not cint(frappe.db.get_value("Item", master.item_code, "has_batch_no")):
                frappe.throw("A Finished Batch binding requires Batch tracking on the finished Item")
        elif context == "Finished Stock Tag":
            if not cint(master.get("enable_station_output_declarations")):
                frappe.throw("Enable station output declarations for finished Stock Tag field inheritance")
            tracked = [flow for flow in master.get('material_flow_rules') or [] if flow.item_code == row.input_item
                and (not row.operation or flow.operation == row.operation)
                and flow.get('material_run_tracking_mode') == 'Source Tag Quantity']
            profiles = {profile.operation:profile for profile in master.get('operation_profiles') or []}
            if not tracked or any(flow.operation not in profiles or
                    profiles[flow.operation].get('material_run_control') != 'Required Before Progress' for flow in tracked):
                frappe.throw('Finished Stock Tag bindings require Source Tag Quantity tracking and Required Before Progress on the consuming operation')
            if row.target_field not in ("certificate_data", "expiry_date"):
                frappe.throw("Choose Certificate Data or the finished tag Expiry Date")
            if row.target_field == "expiry_date" and (field["data_type"] != "Date" or field["value_scope"] != "Shared Value"):
                frappe.throw("Finished tag expiry requires a shared Date certificate field")
            if cint(frappe.db.get_value("Item", master.item_code, "has_serial_no")):
                frappe.throw("Finished tag field inheritance requires non-serial-controlled output")
        elif context != "Source Trace" or row.target_field != "source_evidence":
            frappe.throw("Choose Finished Batch, Finished Stock Tag or Source Trace")
        if row.binding_mode not in ("Automatic", "Operator Verification"):
            frappe.throw("Choose Automatic or Operator Verification for a certificate binding")
        if row.multiple_source_policy not in (None, "", "Require Matching Values"):
            frappe.throw("Only Require Matching Values is supported")
        key = (row.input_item, row.operation or "", context,
               "certificate_data" if context == "Finished Stock Tag" else row.target_field, row.source_field)
        if key in seen:
            frappe.throw("Duplicate certificate data binding")
        seen.add(key)
        rules.append(dict(input_item=row.input_item, operation=row.operation or None,
            certificate_type=certificate.name, revision=cint(certificate.revision),
            source_field=row.source_field, data_type=field["data_type"], value_scope=field["value_scope"],
            target_context=context, target_field=row.target_field, binding_mode=row.binding_mode,
            required=bool(cint(row.required)), multiple_source_policy="Require Matching Values"))
        if context == "Finished Stock Tag":
            rules[-1]["capture_field"] = field
    return rules


def snapshot(master):
    data = dict(version=1, master=master.name, master_revision=cint(master.revision),
                company=master.company, output_item=master.item_code, rules=master_rules(master))
    data["snapshot_hash"] = model.signature(data)
    return model.canonical(data)


def policy(cycle):
    data = capture.unpack(cycle.get("certificate_bindings_json"))
    if not data:
        return None  # Historical Cycles never acquire today's mappings implicitly.
    digest = data.pop("snapshot_hash", None)
    if data.get("version") != 1 or model.signature(data) != digest or data.get("company") != cycle.company:
        frappe.throw("Certificate binding snapshot is invalid; reconcile the Cycle")
    data["snapshot_hash"] = digest
    return data


def consumed_sources(work_order, company):
    """Positive authoritative run usage and submitted native input traces, never reservations."""
    sources = []
    for draw in frappe.get_all("CFG Kanban Operation Material Draw", filters={
            "work_order": work_order, "used_qty": [">", 0],
            "status": ["in", ["Used", "Partially Used", "Carry Forward"]]},
            fields=["name", "source_handling_unit", "item_code", "stock_uom", "operation",
                    "used_qty", "material_trace_line", "material_run", "last_used_material_run", "material_rotation_evidence"], order_by="name asc", limit_page_length=0):
        frozen = capture.unpack(draw.material_rotation_evidence).get("certificate_source") or {}
        if frozen and (frozen.get("handling_unit"), frozen.get("company"), frozen.get("item_code"), frozen.get("stock_uom")) != (
                draw.source_handling_unit, company, draw.item_code, draw.stock_uom):
            frappe.throw("Consumed certificate source snapshot changed; reconcile the material draw")
        sources.append(dict(kind="Material Draw", reference=draw.name, handling_unit=draw.source_handling_unit,
            item_code=draw.item_code, stock_uom=draw.stock_uom, operation=draw.operation,
            used_qty=float(draw.used_qty or 0), trace_line=draw.material_trace_line,
            material_run=draw.material_run, last_used_material_run=draw.last_used_material_run,
            certificate_set=frozen.get("certificate_set"), batch_no=frozen.get("batch_no")))
    run_names = sorted({name for source in sources for name in
        (source.get("material_run"), source.get("last_used_material_run")) if name})
    runs = {row.name:dict(row) for row in frappe.get_all("CFG Kanban Operation Material Run",
        filters={"name":["in",run_names]}, fields=["name","process_execution","output_serial_boundary"],
        order_by="name asc", limit_page_length=0)} if run_names else {}
    for source in sources:
        source["material_run_boundaries"] = [runs[name] for name in sorted({source.get("material_run"),
            source.get("last_used_material_run")} - {None, ""}) if name in runs]
    meta = frappe.get_meta("Stock Entry Detail")
    dimension = "process_certificate_set" if meta.has_field("process_certificate_set") else "cfg_process_certificate_set"
    if meta.has_field(dimension):
        posted = frappe.db.sql("""
            select line.name, line.handling_unit, line.item_code, line.stock_uom, line.qty, line.batch_no,
                   sed.`""" + dimension + """` as certificate_set
            from `tabCFG Kanban Material Trace Line` line
            join `tabCFG Kanban Material Trace` trace on trace.name=line.parent
            join `tabStock Entry` se on se.name=trace.stock_entry
            join `tabStock Entry Detail` sed on sed.name=line.stock_entry_detail and sed.parent=se.name
            where se.work_order=%s and se.company=%s and se.docstatus=1
              and se.purpose in ('Material Consumption for Manufacture','Manufacture')
              and trace.status='Confirmed' and line.status='Confirmed' and line.direction='Input'
              and line.qty>0 and coalesce(line.handling_unit,'')!=''
              and sed.item_code=line.item_code and sed.stock_uom=line.stock_uom
            order by line.name
        """, (work_order, company), as_dict=True)
        linked = {r["trace_line"] for r in sources if r["trace_line"]}
        for row in posted:
            # Preserve the run's precise operation when native evidence refers to it.
            if row.name in linked:
                for source in sources:
                    if source["trace_line"] == row.name:
                        if (source["handling_unit"],source["item_code"],source["stock_uom"]) != (row.handling_unit,row.item_code,row.stock_uom):
                            frappe.throw("Submitted material trace differs from the original source draw")
                        source["certificate_set"] = row.certificate_set
                        source["batch_no"] = row.batch_no
                continue
            sources.append(dict(kind="Submitted Input", reference=row.name, handling_unit=row.handling_unit,
                item_code=row.item_code, stock_uom=row.stock_uom, used_qty=float(row.qty or 0),
                operation=None, certificate_set=row.certificate_set, batch_no=row.batch_no))
    return sources


def resolve(cycle, work_order, company, *, verified=False):
    saved = policy(cycle)
    if not saved or not saved.get("rules"):
        return None
    if company != saved["company"]:
        frappe.throw("Manufacture Company differs from its binding snapshot")
    order = frappe.get_doc("Work Order", work_order)
    if order.company != company or order.production_item != saved["output_item"]:
        frappe.throw("Work Order does not match certificate binding Company/finished Item")
    from cfg_kanban.services.certificate_output_evidence import certificate_output_evidence
    sources = consumed_sources(work_order, company)
    cache, resolved, values = {}, [], {}
    approved_targets = targets() if any(r["target_context"] == "Finished Batch" for r in saved["rules"]) else {}
    for rule in saved["rules"]:
        if rule["target_context"] == "Finished Stock Tag":
            # Exact Progress/declaration evidence owns tag fields, not the WO-wide Batch resolver.
            continue
        if rule["target_context"] == "Finished Batch" and approved_targets.get(rule["target_field"]) != rule["data_type"]:
            frappe.throw("A certificate binding target is no longer approved or type compatible")
        matches = []
        for source in sources:
            if float(source.get("used_qty") or 0) <= 0:
                continue
            if source["item_code"] != rule["input_item"] or (rule["operation"] and source["operation"] != rule["operation"]):
                continue
            unit = frappe.get_doc("CFG Kanban Handling Unit", source["handling_unit"])
            if (unit.inventory_company, unit.item_code, unit.stock_uom) != (company, source["item_code"], source["stock_uom"]):
                frappe.throw("Consumed source identity changed; reconcile before binding certificate data")
            certificate_set = source.get("certificate_set", unit.process_certificate_set)
            key = (unit.name, certificate_set, unit.item_code, unit.stock_uom)
            if key not in cache:
                cache[key] = certificate_output_evidence(*key)
            before = len(matches)
            for output in cache[key]:
                if rule["certificate_type"] not in output.get("certificate_types", []):
                    continue
                if any(p["status"] != "Active" or (p.get("valid_until") and get_datetime(p["valid_until"]) < now_datetime())
                       for p in output.get("certificate_provenance", [])):
                    frappe.throw("Consumed certificate evidence is revoked, expired or superseded")
                for episode in output.get("progress") or [output]:
                    captured = capture.unpack(episode.get("certificate_data_json"))
                    value = captured.get("values", {}).get(rule["source_field"], episode.get(rule["source_field"]))
                    if value is None:
                        continue
                    matches.append(dict(value=value, handling_unit=unit.name, certificate_set=certificate_set,
                        source_reference=source["reference"], source_kind=source["kind"], used_qty=source["used_qty"],
                        material_run_boundaries=source.get("material_run_boundaries", []),
                        stock_uom=unit.stock_uom, certificate_process_run=output["certificate_process_run"],
                        output_group=output.get("output_group"), progress=episode.get("name"),
                        repack_stock_entry=output["repack_stock_entry"], batch_no=source.get("batch_no", unit.batch_no),
                        schema_hash=captured.get("schema_hash", "legacy"),
                        certificate_provenance=output.get("certificate_provenance", []),
                        first_output_serial=episode.get("first_output_serial"), last_output_serial=episode.get("last_output_serial")))
            if rule["required"] and len(matches) == before:
                frappe.throw("A consumed source lacks required certificate data: " + rule["source_field"])
        if not matches:
            if rule["required"]:
                frappe.throw("Required certificate data is not proven by actual consumed material: " + rule["source_field"])
            continue
        distinct = {model.canonical(r["value"]) for r in matches}
        if rule["target_context"] == "Finished Batch":
            if len(distinct) != 1:
                frappe.throw("Consumed certificate values differ; finish this cohort and use a separate Cycle/Batch")
            value = matches[0]["value"]
            target = rule["target_field"]
            if target == "expiry_date" and getdate(value) < getdate(today()):
                frappe.throw("Consumed packaging's printed expiry has passed")
            if target in values and model.canonical(values[target]) != model.canonical(value):
                frappe.throw("Certificate mappings disagree on Finished Batch." + target)
            values[target] = value
        if rule["binding_mode"] == "Operator Verification" and not verified:
            frappe.throw("Review certificate data and confirm Operator Verification before preparing this receipt")
        resolved.append(dict(rule=rule, evidence=matches))
    return dict(version=1, snapshot_hash=saved["snapshot_hash"], batch_values=values, resolved=resolved)


def resolve_batch(item_code, requested, values):
    """The existing explicit Batch path, with additional approved metadata. No stock posting."""
    requested = str(requested or "").strip()
    if not requested:
        frappe.throw("Scan or enter an explicit Finished Batch for certificate data inheritance")
    existing = (frappe.db.get_value("Batch", requested, "name") or
                frappe.db.get_value("Batch", {"batch_id": requested}, "name"))
    if existing:
        batch = frappe.get_doc("Batch", existing)
        batch.check_permission("read")
        validate_batch(batch, item_code, values)
        return batch.name
    if not cint(frappe.db.get_value("Item", item_code, "has_batch_no")):
        frappe.throw("The finished Item must use ERPNext Batch tracking")
    allowed = targets()
    if any(key not in allowed for key in values):
        frappe.throw("A configured Batch target is no longer approved")
    batch = frappe.get_doc(dict(doctype="Batch", batch_id=requested, item=item_code,
        manufacturing_date=today(), **values)).insert(ignore_permissions=False)
    validate_batch(batch, item_code, values)
    return batch.name


@frappe.whitelist()
def preview_receipt_bindings(cycle_name, operator_session_token=None):
    from cfg_kanban.services.production_material_flow import _production_context
    from cfg_kanban.services.operator_auth import require_operator
    from cfg_kanban.services.adhoc_tasks import company_allowed
    cycle, _master, order = _production_context(cycle_name)
    profile, _session = require_operator(operator_session_token, "production_receipt")
    if not company_allowed(profile, order.company):
        frappe.throw("Company is outside this operator scope", frappe.PermissionError)
    result = resolve(cycle, order.name, order.company, verified=True)
    from cfg_kanban.services.finished_certificate_data import rules, receipt_review
    if rules(cycle):
        from cfg_kanban.services.output_declarations import _declarations
        result["finished_outputs"] = receipt_review(order, cycle,
            [row for row in _declarations(order.name) if row.status == "Declared"], verified=True)
    return result


def validate_batch(batch, item_code, values):
    if batch.item != item_code:
        frappe.throw("Finished Batch belongs to a different Item")
    allowed = targets()
    for key, value in values.items():
        if key not in allowed:
            frappe.throw("A configured Batch target is no longer approved: " + key)
        actual = batch.get(key)
        if allowed[key] == "Date":
            same = str(actual or "")[:10] == str(value)[:10]
        elif allowed[key] in ("Integer", "Float"):
            try:
                same = float(actual) == float(value)
            except (ValueError, TypeError, OverflowError):
                same = False
        else:
            same = actual == value
        if not same:
            frappe.throw("Existing Finished Batch has different or blank certificate data: " + key)


def validate_submission(doc):
    if doc.get("purpose") != "Manufacture" or not doc.get("cfg_kanban_cycle"):
        return
    cycle = frappe.get_doc("CFG Kanban Cycle", doc.cfg_kanban_cycle)
    saved = policy(cycle)
    if not saved or not saved.get("rules"):
        return
    # Match the established draw/report lock order before resolving mutable usage.
    frappe.db.sql("select name from `tabWork Order` where name=%s for update", doc.work_order)
    commands = frappe.get_all("CFG ERP Command", filters={"command_type": "Create Production Manufacture Receipt",
        "target_doctype": "Stock Entry", "target_document": doc.name}, fields=["request_payload"], limit_page_length=0)
    if len(commands) != 1:
        frappe.throw("Use the exact Manufacture Draft prepared by the certificate-bound Cycle")
    payload = capture.unpack(commands[0].request_payload)
    current = resolve(cycle, doc.work_order, doc.company, verified=bool(payload.get("certificate_binding_verified")))
    if current != payload.get("certificate_binding_result"):
        frappe.throw("Consumed certificate binding evidence changed after preparation; reconcile this Draft")
    if not current:
        return
    proven = {p["name"]:p for row in current["resolved"] for evidence in row["evidence"]
              for p in evidence.get("certificate_provenance", [])}
    if proven:
        locked = frappe.db.sql("select name,status,valid_until from `tabCFG Process Certificate` where name in (" +
            ",".join(["%s"]*len(proven)) + ") order by name for update", tuple(sorted(proven)), as_dict=True)
        if len(locked) != len(proven):
            frappe.throw("Consumed certificate provenance changed during submission")
        for proof in locked:
            expected = proven[proof.name]
            if (proof.status != "Active" or str(proof.valid_until or "") != str(expected.get("valid_until") or "")
                    or (proof.valid_until and get_datetime(proof.valid_until) < now_datetime())):
                frappe.throw("Consumed certificate provenance changed during submission")
    item_code = saved["output_item"]
    outputs = [r for r in doc.items if r.item_code == item_code and r.t_warehouse and not r.s_warehouse]
    if not outputs:
        frappe.throw("Manufacture has no bound finished output")
    for row in outputs:
        if current["batch_values"]:
            if not row.batch_no:
                frappe.throw("Select an explicit Finished Batch for the configured certificate binding")
            if row.get("serial_and_batch_bundle"):
                from cfg_kanban.services.production_trace import _row_batch_numbers
                if set(_row_batch_numbers(row)) != {row.batch_no}:
                    frappe.throw("Finished Batch bundle differs from the bound Batch identity")
            locked = frappe.db.sql("select * from `tabBatch` where name=%s for update", row.batch_no, as_dict=True)
            if not locked:
                frappe.throw("The bound Finished Batch no longer exists")
            validate_batch(locked[0], item_code, current["batch_values"])
    if any(rule["target_context"] == "Finished Stock Tag" for rule in saved["rules"]):
        from cfg_kanban.services.finished_certificate_data import validate_receipt
        validate_receipt(doc)


@frappe.whitelist()
def configuration_options(master_name, certificate_type=None):
    master = frappe.get_doc("CFG Kanban Master", master_name)
    master.check_permission("write")
    fields = []
    if certificate_type:
        doc = frappe.get_doc("CFG Process Certificate Type", certificate_type)
        doc.check_permission("read")
        fields = model.definitions([r.as_dict() for r in doc.get("capture_fields") or []])
        if not fields:
            fields = model.definitions([dict(field_key=k, label=k, data_type="Date" if k=="printed_expiry" else "Data", scan_identifier=i)
                for k, i in zip(model.LEGACY, ("DATE", "BOUNDARY", "END"))])
    _items, operations, bom_operations = _master_scope(master)
    return dict(fields=fields, targets=targets(), bom=master.get("bom"),
                operations=sorted(operations), bom_operations=sorted(bom_operations))
