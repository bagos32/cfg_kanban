"""Certificate fields on exact finished quantities, never on an Item or invented Batch.

Progress freezes the actual draw plan. Each existing Output Declaration is the
immutable evidence record for one accepted output increment. Native Manufacture
submission activates the tag/fill and publishes its approved field projection.
"""
from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
import json

import frappe
from frappe.utils import cint, flt, getdate, get_datetime, now_datetime, today

from cfg_kanban.services import certificate_data as capture
from cfg_kanban.services import certificate_data_model as typed
from cfg_kanban.services import finished_certificate_model as model

HU = "CFG Kanban Handling Unit"
DECLARATION = "CFG Kanban Output Declaration"
DATA = "inherited_certificate_data_json"
EPS = 0.000001
ACTIVATION = ContextVar('cfg_finished_certificate_activation', default=False)
CAPTURING = ContextVar('cfg_finished_consumption_capture', default=False)


@contextmanager
def activation():
    marker = ACTIVATION.set(True)
    try:
        yield
    finally:
        ACTIVATION.reset(marker)


@contextmanager
def progress_capture():
    marker = CAPTURING.set(True)
    try:
        yield
    finally:
        CAPTURING.reset(marker)


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _checked(value):
    return capture.checked(model.checked, capture.unpack(value))


def rules(cycle):
    if not cycle.get("certificate_bindings_json"):
        return []
    from cfg_kanban.services.certificate_bindings import policy
    return [row for row in policy(cycle)["rules"] if row["target_context"] == model.CONTEXT]


def order_rules(order):
    if not order.get("cfg_kanban_cycle"):
        return []
    return rules(frappe.get_doc("CFG Kanban Cycle", order.cfg_kanban_cycle))


def require_schema():
    for dt, name in ((HU, DATA), (DECLARATION, "output_certificate_data_json"),
                     ("CFG Kanban Operation Progress", "material_consumption_json")):
        if not frappe.get_meta(dt).has_field(name):
            frappe.throw("Migrate CFG Kanban before using finished Stock Tag certificate bindings")


def _source_fields(saved_rules, allocations, operation, company, work_order, used=False):
    from cfg_kanban.services.certificate_output_evidence import certificate_output_evidence
    cache, sources, result = {}, [], []
    for allocation in allocations:
        draw = frappe.get_doc("CFG Kanban Operation Material Draw", allocation["draw"])
        qty = flt(allocation["qty"])
        frozen = capture.unpack(draw.material_rotation_evidence).get("certificate_source") or {}
        if (qty <= EPS or draw.status == "Cancelled" or draw.work_order != work_order
                or draw.operation != operation or (used and flt(draw.used_qty) + EPS <
                    flt(allocation.get("cumulative_used_qty") or qty))
                or (frozen.get("handling_unit"), frozen.get("company"), frozen.get("item_code"), frozen.get("stock_uom"))
                    != (draw.source_handling_unit, company, draw.item_code, draw.stock_uom)):
            frappe.throw("Exact consumed packaging evidence is missing or changed; reconcile its Material Run")
        unit = frappe.get_doc(HU, draw.source_handling_unit)
        if (unit.inventory_company, unit.item_code, unit.stock_uom) != (company, draw.item_code, draw.stock_uom):
            frappe.throw("Consumed source Item, Company or Stock UOM changed")
        key = (unit.name, frozen.get("certificate_set"), unit.item_code, unit.stock_uom)
        if key not in cache:
            cache[key] = certificate_output_evidence(*key)
        sources.append(dict(draw=draw.name, qty=qty, item_code=draw.item_code,
                            stock_uom=draw.stock_uom, source=frozen, printing=cache[key]))
    for rule in saved_rules:
        if rule.get("operation") and rule["operation"] != operation:
            if rule["required"]:
                frappe.throw("Finished data requires Progress from its configured consuming operation")
            continue
        matches = []
        for source in sources:
            if source["item_code"] != rule["input_item"]:
                continue
            count = len(matches)
            for output in source["printing"]:
                if rule["certificate_type"] not in output.get("certificate_types", []):
                    continue
                proofs = output.get("certificate_provenance") or []
                if not proofs or any(p["status"] != "Active" or
                        (p.get("valid_until") and get_datetime(p["valid_until"]) < now_datetime()) for p in proofs):
                    frappe.throw("Consumed certificate evidence is revoked, expired or superseded")
                for episode in output.get("progress") or [output]:
                    values = capture.unpack(episode.get("certificate_data_json")).get("values", {})
                    value = values.get(rule["source_field"], episode.get(rule["source_field"]))
                    if value is None:
                        continue
                    definition = rule.get("capture_field") or dict(field_key=rule["source_field"],
                        label=rule["source_field"], data_type=rule["data_type"], max_length=140, decimal_places=6)
                    value = capture.checked(typed.typed_value, definition, value)
                    matches.append(dict(value=value, draw=source["draw"], source_draw_qty=source["qty"],
                        handling_unit=source["source"]["handling_unit"],
                        certificate_process_run=output["certificate_process_run"],
                        output_group=output.get("output_group"), certificate_progress=episode.get("name"),
                        repack_stock_entry=output["repack_stock_entry"], proofs=proofs))
            if rule["required"] and count == len(matches):
                frappe.throw("Consumed packaging lacks required certificate field: " + rule["source_field"])
        if not matches:
            if rule["required"]:
                frappe.throw("Actual consumption does not prove required field: " + rule["source_field"])
            continue
        field = dict(key=rule["certificate_type"] + ":" + rule["source_field"],
            certificate_type=rule["certificate_type"], field_key=rule["source_field"],
            label=(rule.get("capture_field") or {}).get("label") or rule["source_field"],
            data_type=rule["data_type"], value_scope=rule["value_scope"], target_field=rule["target_field"])
        if rule["value_scope"] == "Shared Value":
            if len({typed.canonical(row["value"]) for row in matches}) != 1:
                frappe.throw("Consumed certificate values differ for " + rule["source_field"] + "; report separate physical groups")
            field["value"] = matches[0]["value"]
            if field["target_field"] == "expiry_date" and getdate(field["value"]) < getdate(today()):
                frappe.throw("The packaging's inherited finished expiry has passed")
        else:
            # A draw quantity does not allocate individual printed serial intervals.
            # Preserve the source reports verbatim and label their scope explicitly.
            field["reports"] = [{key: row.get(key) for key in ("value", "handling_unit",
                "certificate_process_run", "output_group", "certificate_progress")} for row in matches]
            field["allocation_scope"] = "Source report provenance; not an allocated finished serial range"
        field["source_proofs"] = matches
        result.append(field)
    result = capture.checked(model.coalesce, result)
    projected = [{k: v for k, v in row.items() if k != "source_proofs"} for row in result]
    capture.checked(model.expiry, projected)
    return result


def progress_snapshot(execution, run, plan, good_qty, processed_qty):
    if not run or not run.get("work_order"):
        return None
    order = frappe.get_doc("Work Order", run.work_order)
    saved_rules = order_rules(order)
    if not saved_rules:
        return None
    if not any(not row.get("operation") or row["operation"] == execution.operation for row in saved_rules):
        return None
    require_schema()
    if not plan:
        frappe.throw("Finished certificate inheritance requires scanned, actually used Material Run sources")
    allocations = [dict(draw=row["draw"], qty=flt(row["qty"])) for row in plan]
    if len({row["draw"] for row in allocations}) != len(allocations):
        frappe.throw("Duplicate Material Draw in finished-output evidence")
    for row in allocations:
        draw = frappe.get_doc("CFG Kanban Operation Material Draw", row["draw"])
        if draw.process_execution != execution.name:
            frappe.throw("Material Draw belongs to a different production execution")
        row["cumulative_used_qty"] = flt(draw.used_qty) + row["qty"]
    fields = _source_fields(saved_rules, allocations, execution.operation, order.company, order.name)
    if run.get("material_run_data_json"):
        from cfg_kanban.services.material_run_scan_data import values_for
        observed = values_for(run, execution)["printed_expiry"]
        inherited = capture.checked(model.expiry, fields)
        if observed and inherited and observed != inherited:
            frappe.throw("The Material Run label expiry differs from the actual consumed certificate evidence; reconcile the physical bag and source")
    from cfg_kanban.services.certificate_bindings import policy
    saved = policy(frappe.get_doc("CFG Kanban Cycle", order.cfg_kanban_cycle))
    return _json(model.seal(dict(version=1, policy_hash=saved["snapshot_hash"], work_order=order.name,
        process_execution=execution.name, operation=execution.operation, material_run=run.name,
        good_qty=flt(good_qty), processed_qty=flt(processed_qty), allocations=allocations, fields=fields)))


def declaration_snapshot(order, cycle, progress_name, qty):
    saved_rules = rules(cycle)
    if not saved_rules:
        return None
    require_schema()
    if not progress_name:
        frappe.throw("Select exact Production Progress before inheriting finished Stock Tag fields")
    progress = frappe.get_doc("CFG Kanban Operation Progress", progress_name)
    if progress.get("cancelled") or not progress.get("material_consumption_json"):
        frappe.throw("This Progress has no immutable finished-data consumption evidence; use controlled recovery")
    data = _checked(progress.material_consumption_json)
    corrections = capture.unpack(progress.get('material_consumption_corrections_json')) or []
    if corrections:
        latest = corrections[-1]
        audit = frappe.get_doc('CFG Kanban Event', latest['event'])
        facts = capture.unpack(audit.payload_json)
        if (audit.event_type != 'Actual Material Use Corrected' or audit.work_order != order.name
                or audit.reference_name != latest['draw'] or facts.get('target') != 'DRAW:' + latest['draw']
                or flt(facts.get('after')) != flt(latest['actual_qty'])):
            frappe.throw('Finished consumption correction has no matching authorized audit event')
        corrected = _checked(latest['snapshot'])
        if corrected.get('base_progress_hash') != data['snapshot_hash']:
            frappe.throw('Finished consumption correction differs from the original Progress')
        data = corrected
    run = frappe.get_doc("CFG Kanban Operation Material Run", progress.material_run)
    if (data["work_order"] != order.name or data["process_execution"] != progress.process_execution
            or data["material_run"] != run.name or run.work_order != order.name
            or run.progress != progress.name or run.status != "Progress Posted"
            or flt(qty) <= EPS or flt(qty) > flt(progress.good_qty) + EPS
            or abs(data["good_qty"] - flt(progress.good_qty)) > EPS
            or abs(data["processed_qty"] - flt(progress.processed_qty)) > EPS):
        frappe.throw("Finished declaration no longer matches its exact Production Progress")
    from cfg_kanban.services.certificate_bindings import policy
    if data["policy_hash"] != policy(cycle)["snapshot_hash"]:
        frappe.throw("Output inheritance differs from the released Work Order policy")
    fields = _source_fields(saved_rules, data["allocations"], data["operation"], order.company, order.name, used=True)
    if typed.canonical(fields) != typed.canonical(data["fields"]):
        frappe.throw("Consumed certificate fields changed after Progress; reconcile before declaring finished output")
    return model.seal(dict(version=1, company=order.company, item_code=order.production_item,
        work_order=order.name, source_progress=progress.name, material_run=run.name,
        qty=flt(qty), policy_hash=data["policy_hash"], progress_hash=data["snapshot_hash"], fields=fields))



def bundle_snapshot(order,cycle,sources):
    """Keep every exact tranche snapshot while publishing one compatible field set."""
    if not rules(cycle):return None
    if not sources or any(not row.get('source_progress') for row in sources):
        frappe.throw('Finished field inheritance needs exact source allocations for the whole bundle')
    saved=[declaration_snapshot(order,cycle,row['source_progress'],row['qty']) for row in sources]
    if len(saved)==1:return saved[0]
    for current in saved[1:]:
        capture.checked(model.require_compatible,saved[0]['fields'],current['fields'])
        if current['policy_hash']!=saved[0]['policy_hash']:frappe.throw('Bundle tranches use different released inheritance policies')
    fields=capture.checked(model.coalesce,[field for data in saved for field in data['fields']])
    return model.seal(dict(version=1,company=order.company,item_code=order.production_item,
        work_order=order.name,source_progress=saved[0]['source_progress'],material_run=saved[0]['material_run'],
        qty=sum(flt(row['qty']) for row in sources),policy_hash=saved[0]['policy_hash'],
        progress_hash=typed.signature([data['snapshot_hash'] for data in saved]),fields=fields,sources=saved))


def prepare_use_correction(draw, actual_qty):
    """An aggregate carried draw cannot identify which report's usage changed."""
    rows = frappe.get_all('CFG Kanban Operation Progress',
        filters={'process_execution':draw.process_execution,'cancelled':0},
        fields=['name','material_consumption_json','material_consumption_corrections_json'],
        order_by='name asc',limit_page_length=0)
    affected = []
    for row in rows:
        if not row.material_consumption_json:continue
        original = _checked(row.material_consumption_json)
        if any(r['draw'] == draw.name for r in original['allocations']):
            affected.append((row,original))
    if not affected:return None
    if len(affected) != 1:
        frappe.throw('This carried Material Draw supplies several inherited-data Progress reports. '
            'Use controlled production recovery with an explicit per-report allocation; aggregate correction cannot guess their finished quantities')
    progress, original = affected[0]
    from cfg_kanban.services.output_declarations import source_has_declarations
    if source_has_declarations(draw.work_order,progress.name):
        frappe.throw('Cancel dependent certification claims and pending output declarations before correcting their inherited material evidence; posted output requires ERP recovery')
    history = capture.unpack(progress.get('material_consumption_corrections_json')) or []
    current = _checked(history[-1]['snapshot']) if history else deepcopy(original)
    allocations = [dict(r, qty=flt(actual_qty), cumulative_used_qty=flt(actual_qty))
                   if r['draw']==draw.name else dict(r) for r in current['allocations']]
    allocations = [r for r in allocations if r['qty'] > EPS]
    order = frappe.get_doc('Work Order',draw.work_order)
    fields = _source_fields(order_rules(order),allocations,current['operation'],order.company,order.name)
    current.update(allocations=allocations,fields=fields,base_progress_hash=original['snapshot_hash'])
    return dict(progress=progress.name,draw=draw.name,actual_qty=flt(actual_qty),history=history,snapshot=model.seal(current))


def finish_use_correction(prepared, audit):
    if not prepared:return
    row={key:prepared[key] for key in ('draw','actual_qty','snapshot')}
    row['event']=audit.name
    frappe.db.set_value('CFG Kanban Operation Progress',prepared['progress'],
        'material_consumption_corrections_json',_json([*prepared['history'],row]),update_modified=False)


def projection(data):
    return [{key: value for key, value in row.items() if key != "source_proofs"} for row in data.get("fields", [])]


def summary(payload):
    if not payload:
        return dict(expiry_date=None, fields=[])
    data = _checked(payload)
    return dict(expiry_date=capture.checked(model.expiry, data["fields"]), fields=projection(data))


def tag_data(unit):
    return _checked(unit.get(DATA)) if unit.get(DATA) else None


def scan_summary(unit):
    if unit.tag_kind == 'Reusable Container':
        if unit.get('reusable_container_role') != 'Production Output Container':
            return dict(expiry_date=None, fields=[])
        from cfg_kanban.services.container_contents import production_output_content, validate_production_container_location
        _container, unit, _membership = production_output_content(unit.name, require_content=False)
        if not unit:
            return dict(expiry_date=None, fields=[])
        validate_production_container_location(_container, unit)
    data = tag_data(unit)
    return dict(handling_unit=unit.name, expiry_date=str(unit.expiry_date)[:10] if unit.get('expiry_date') else None,
        fields=projection(data) if data else [], status=('ERP Posted · ' + str(unit.quality_state)) if unit.identity_state == 'Active' else unit.identity_state)


def validate_new_tag(unit):
    if not unit.get(DATA):
        return
    _checked(unit.get(DATA))
    if ACTIVATION.get():
        return
    source_name = unit.get("parent_handling_unit") or unit.get("replacement_of") or (
        unit.get("origin_reference_name") if unit.get("origin_reference_doctype") == HU else None)
    if source_name:
        source = frappe.get_doc(HU, source_name)
        if (source.item_code, source.stock_uom) == (unit.item_code, unit.stock_uom) and source.get(DATA) == unit.get(DATA):
            return
    frappe.throw("Inherited finished certificate fields require controlled output activation or stock identity inheritance")


def assert_compatible(unit, fields):
    previous = tag_data(unit)
    capture.checked(model.require_compatible, previous["fields"] if previous else [], fields)


def _lock_proofs(data):
    proofs = {p["name"]: p for field in data["fields"] for source in field["source_proofs"] for p in source["proofs"]}
    if not proofs:
        return
    rows = frappe.db.sql("select name,status,valid_until from `tabCFG Process Certificate` where name in (" +
        ",".join(["%s"] * len(proofs)) + ") order by name for update", tuple(sorted(proofs)), as_dict=True)
    if len(rows) != len(proofs):
        frappe.throw("Finished certificate evidence changed during submission")
    for row in rows:
        expected = proofs[row.name]
        if (row.status != "Active" or str(row.valid_until or "") != str(expected.get("valid_until") or "")
                or (row.valid_until and get_datetime(row.valid_until) < now_datetime())):
            frappe.throw("Finished certificate evidence is revoked, expired or superseded")


def validate_declaration(row, order, cycle, lock=False):
    data = _checked(row.get("output_certificate_data_json")) if row.get("output_certificate_data_json") else None
    if not rules(cycle):
        if data:
            frappe.throw("Unexpected finished certificate data on an unconfigured Cycle")
        return None
    if not data:
        frappe.throw("This output declaration has no finished certificate field snapshot")
    if lock:
        _lock_proofs(data)
    if row.get('bundle_increments_json'):
        from cfg_kanban.services.output_declarations import bundle_allocations
        current=bundle_snapshot(order,cycle,bundle_allocations(row))
    else:
        current = declaration_snapshot(order, cycle, row.source_progress, row.qty)
    if typed.canonical(current) != typed.canonical(data):
        frappe.throw("Finished output evidence changed after declaration; reconcile its original Progress")
    return data


def receipt_review(order, cycle, rows, verified=False):
    selected = rules(cycle)
    if not selected:
        return []
    if not rows:
        frappe.throw("Declare finished Stock Tags/container fills with exact Progress before preparing Manufacture")
    result = []
    for row in rows:
        data = validate_declaration(row, order, cycle)
        if not verified and any(r["binding_mode"] == "Operator Verification" for r in selected):
            frappe.throw("Review inherited finished fields and confirm Operator Verification before preparing this receipt")
        result.append(dict(declaration=row.name, source_progress=row.source_progress, qty=flt(row.qty),
            tag=row.tag_code or row.container_code, status="Pending ERP", **summary(_json(data))))
    return result


def validate_receipt(doc, method=None):
    if doc.get("purpose") != "Manufacture" or not doc.get("work_order"):
        return
    order = frappe.get_doc("Work Order", doc.work_order)
    if not order.get("cfg_kanban_cycle"):
        return
    cycle = frappe.get_doc("CFG Kanban Cycle", order.cfg_kanban_cycle)
    if not rules(cycle):
        return
    if doc.company != order.company or doc.get("cfg_kanban_cycle") != cycle.name:
        frappe.throw("Finished output Company/Work Order/Cycle changed")
    rows = frappe.get_all(DECLARATION, filters={"stock_entry": doc.name, "status": "Bound to Draft"},
        fields=["name", "source_progress", "qty", "work_order", "company", "item_code", "stock_uom", "warehouse",
                "material_trace_line", "output_certificate_data_json", "tag_code", "container_code", "bundle_increments_json"],
        order_by="name asc", limit_page_length=0)
    if not rows:
        frappe.throw("Use the exact declared finished output; native submission cannot bypass certificate inheritance")
    from cfg_kanban.services.production_trace import _get_trace
    trace = _get_trace(doc.name)
    lines = {line.name: line for line in trace.lines} if trace else {}
    for row in rows:
        data = validate_declaration(row, order, cycle, lock=True)
        line = lines.get(row.material_trace_line)
        native = next((r for r in doc.items if line and r.name == line.stock_entry_detail), None)
        if (not line or not native or line.direction != "Output" or line.status != "Pending"
                or abs(flt(line.qty) - flt(row.qty)) > EPS or line.output_declaration != row.name
                or (row.work_order, row.company, row.item_code, row.stock_uom, row.warehouse) !=
                    (order.name, doc.company, native.item_code, native.stock_uom, native.t_warehouse)):
            frappe.throw("Finished field evidence does not match its exact output trace and native row")
        if line.get("production_output_claim"):
            unit = frappe.get_doc(HU, frappe.db.get_value("CFG Kanban Production Output Claim", line.production_output_claim, "stock_tag"))
            assert_compatible(unit, projection(data))
    declared = {row.material_trace_line for row in rows}
    for line in lines.values():
        if line.direction == "Output" and line.item_code == order.production_item and line.status == "Pending" and line.name not in declared:
            frappe.throw("Every bound finished output tag needs its own exact inherited field evidence")


def for_line(doc, line):
    name = line.get("output_declaration")
    if not name:
        return {}
    declaration = frappe.get_doc(DECLARATION, name)
    if not declaration.get("output_certificate_data_json"):
        return {}
    data = _checked(declaration.output_certificate_data_json)
    if (declaration.stock_entry != doc.name or declaration.material_trace_line != line.name
            or declaration.status not in ("Bound to Draft", "Posted")
            or data["company"] != doc.company or data["work_order"] != doc.work_order
            or abs(data["qty"] - flt(line.qty)) > EPS):
        frappe.throw("Output field activation differs from its bound declaration")
    fields = projection(data)
    reference = dict(declaration=declaration.name, stock_entry=doc.name, stock_entry_detail=line.stock_entry_detail,
        trace_line=line.name, source_progress=data["source_progress"], received_qty=flt(line.qty),
        evidence_hash=data["snapshot_hash"],
        **({"source_allocations":[{k:r[k] for k in ("source_progress","material_run","qty","snapshot_hash")} for r in data["sources"]]} if data.get("sources") else {}))
    payload = capture.checked(model.combine, None, fields, reference)
    return dict(expiry_date=capture.checked(model.expiry, fields), **{DATA: _json(payload)})


def publish_receipt(doc, trace):
    if doc.get("purpose") != "Manufacture" or doc.docstatus != 1:
        return
    for line in trace.lines:
        if line.direction != "Output" or line.status != "Confirmed" or not line.handling_unit:
            continue
        incoming = for_line(doc, line)
        if not incoming:
            continue
        unit = frappe.get_doc(HU, line.handling_unit)
        addition = _checked(incoming[DATA])
        combined = capture.checked(model.combine, tag_data(unit), addition["fields"], addition["evidence"][0])
        if incoming["expiry_date"] and str(unit.expiry_date or "")[:10] != incoming["expiry_date"]:
            frappe.throw("Activated finished tag expiry differs from its exact submitted evidence")
        frappe.db.set_value(HU, unit.name, DATA, _json(combined), update_modified=False)


def reverse_receipt(doc):
    if doc.get("purpose") != "Manufacture":
        return
    for row in frappe.get_all(DECLARATION, filters={"stock_entry": doc.name, "status": "Posted"},
            fields=["handling_unit", "production_output_claim", "output_certificate_data_json"], limit_page_length=0):
        if not row.production_output_claim or not row.output_certificate_data_json or not row.handling_unit:
            continue  # A newly activated tag is voided; its historical evidence stays readable.
        unit = frappe.get_doc(HU, row.handling_unit)
        data = tag_data(unit)
        if data:
            remaining = [r for r in data["evidence"] if r["stock_entry"] != doc.name]
            rebuilt = None
            for reference in remaining:
                origin = frappe.get_doc(DECLARATION, reference["declaration"])
                original = _checked(origin.output_certificate_data_json)
                rebuilt = capture.checked(model.combine, rebuilt, projection(original), reference)
            frappe.db.set_value(HU, unit.name, DATA, _json(rebuilt) if rebuilt else None, update_modified=False)


def inherit(source, destination):
    data = tag_data(source)
    if not data:
        if tag_data(destination):
            frappe.throw("Cannot merge stock with missing inherited certificate evidence")
        return
    previous = tag_data(destination)
    if previous:
        capture.checked(model.require_compatible, previous["fields"], data["fields"])
        for reference in data["evidence"]:
            previous = capture.checked(model.combine, previous, data["fields"], reference)
        data = previous
    frappe.db.set_value(HU, destination.name, DATA, _json(data), update_modified=False)
    destination.set(DATA, _json(data))


def certified_sources(units):
    """Same-Item Repack preserves inherited manufacturing data independently of issuance."""
    payload, expiry_dates = None, []
    seen = set()
    for unit in units:
        if unit.name in seen:
            continue
        seen.add(unit.name)
        incoming = tag_data(unit)
        if incoming:
            if payload is None:
                payload = incoming
            else:
                capture.checked(model.require_compatible, payload["fields"], incoming["fields"])
                for reference in incoming["evidence"]:
                    payload = capture.checked(model.combine, payload, incoming["fields"], reference)
        elif payload is not None:
            frappe.throw("Certification cannot mix inherited and unproven manufacturing fields")
        if unit.get("expiry_date"):
            expiry_dates.append(str(unit.expiry_date)[:10])
    if payload and any(not unit.get(DATA) for unit in units):
        frappe.throw("Certification cannot mix inherited and unproven manufacturing fields")
    return {DATA: _json(payload) if payload else None,
            "inherited_expiry_date": min(expiry_dates) if expiry_dates else None}


def certificate_group_data(run, group, additional=None):
    from cfg_kanban.services.certificate_inputs import inputs, progress_allocations
    claims = {row.name: row for row in inputs(run)}
    allocations = [*progress_allocations(run), *(additional or [])]
    used = {row['input'] for row in allocations
            if row['output_group'] == group.name and flt(row['good_qty']) > EPS}
    if not used:return None
    proposed = []
    pending = False
    for name in sorted(used):
        claim = claims[name]
        if claim.bound_handling_unit:
            unit = frappe.get_doc(HU, claim.bound_handling_unit)
            data = tag_data(unit)
            proposed.append(data['fields'] if data else [])
        else:
            pending = True
            declaration = frappe.get_doc(DECLARATION, claim.source_declaration)
            data = _checked(declaration.output_certificate_data_json) if declaration.get('output_certificate_data_json') else None
            proposed.append(projection(data) if data else [])
    for fields in proposed[1:]:
        capture.checked(model.require_compatible, proposed[0], fields)
    if pending:
        return None  # Validate proposed cohorts now, publish nothing before native stock.
    units = [frappe.get_doc(HU, claims[name].bound_handling_unit) for name in sorted(used)]
    if not any(unit.get(DATA) for unit in units):
        return None
    result = certified_sources(units)
    if group.get('output_tag_mode') in ('Merge Existing', 'Pending Top-up'):
        destination_name = group.handling_unit
        if group.get('output_pool'):
            from cfg_kanban.services.certificate_output_pool import for_group
            destination_name = for_group(group).handling_unit
        if destination_name:
            destination = frappe.get_doc(HU, destination_name)
            assert_compatible(destination, _checked(result[DATA])['fields'])
    return result


@frappe.whitelist()
def get_finished_output_data(stock_entry=None, work_order=None):
    """Native Desk reference. Does not grant terminal users generic ERP access."""
    if bool(stock_entry) == bool(work_order):
        frappe.throw("Choose one Stock Entry or Work Order")
    doc = frappe.get_doc("Stock Entry" if stock_entry else "Work Order", stock_entry or work_order)
    doc.check_permission("read")
    filters = {"stock_entry": doc.name} if stock_entry else {"work_order": doc.name}
    rows = frappe.get_list(DECLARATION, filters=filters, fields=["name", "status", "handling_unit", "qty",
        "stock_uom", "tag_code", "container_code", "source_progress", "stock_entry", "output_certificate_data_json"],
        order_by="declared_on asc,name asc", limit_page_length=500)
    return [dict(declaration=row.name, status=row.status, handling_unit=row.handling_unit,
        tag=row.tag_code or row.container_code, qty=flt(row.qty), stock_uom=row.stock_uom,
        source_progress=row.source_progress, stock_entry=row.stock_entry,
        **summary(row.output_certificate_data_json)) for row in rows if row.output_certificate_data_json]
