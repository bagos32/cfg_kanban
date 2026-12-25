"""Validate the exact Repack owned by a Certificate Run without allocating stock twice."""
import frappe
from frappe.utils import cint, flt

from cfg_kanban.services import certificate_input_model as model

RUN = "CFG Process Certificate Run"
HU = "CFG Kanban Handling Unit"
LEDGER = "CFG Kanban Handling Unit Quantity Ledger"


def validate_owned_repack(entry):
    """Return False only for ordinary entries; a claimed but invalid Repack must fail."""
    name = frappe.db.get_value(RUN, {"repack_stock_entry": entry.name}, "name")
    if not name:
        if entry.get("cfg_kanban_cycle") and frappe.db.exists(RUN, {"kanban_cycle": entry.cfg_kanban_cycle}):
            frappe.throw("Use the exact Repack prepared by this Certificate Process")
        return False
    from cfg_kanban.services.certificate_inputs import _lock, validate_repack
    run = _lock(RUN, name)
    if (entry.get("purpose") != "Repack" or entry.company != run.company
            or entry.get("cfg_kanban_cycle") != run.kanban_cycle
            or not cint(entry.get("cfg_kanban_controlled")) or entry.get("work_order")):
        frappe.throw("Certificate Repack purpose, Company or Cycle changed")
    if run.status != "Awaiting ERP Submission" or run.repack_stock_entry != entry.name:
        frappe.throw("This Certificate Process is not ready to submit its Repack")
    if run.get("deferred_settlement"):
        from cfg_kanban.services.certificate_deferred import assert_stock_entry
        assert_stock_entry(entry, "submit")
    # Normal production trace lines would reserve the same inputs a second time;
    # their normal feedback is intentionally not used by Certificate Process.
    trace = frappe.db.get_value("CFG Kanban Material Trace", {"stock_entry": entry.name}, "name")
    if trace and frappe.db.exists("CFG Kanban Material Trace Line", {
            "parent": trace, "status": ["in", ["Pending", "Reserved", "Confirmed"]]}):
        frappe.throw("This Certificate Repack has separate production-tag allocations. Abandon that Draft Material Trace through its controlled action before submitting the Certificate Process")
    if run.get("unified_inputs"):
        # Exact pending-source binding, output groups, Batch/bundles, ERP stock and
        # immutable native rows remain enforced by the existing shared-input service.
        validate_repack(entry)
    else:
        _validate_single_source(entry, run)
    return True


def _validate_single_source(entry, run):
    from cfg_kanban.services import certificate_process as process
    from cfg_kanban.services.certificate_inputs import _lock, _row_snapshot
    from cfg_kanban.services.logistics_foundation import assert_erp_stock
    qty = flt(run.good_qty)
    if qty <= 0 or flt(run.reject_qty) < 0 or qty + flt(run.reject_qty) > flt(run.selected_qty) + model.EPS:
        frappe.throw("Certificate Repack quantity exceeds its recorded progress")
    source = _lock(HU, run.source_handling_unit)
    if (source.item_code, source.stock_uom, source.inventory_company, source.current_warehouse,
            source.batch_no or "", source.process_certificate_set or "") != (
            run.item_code, run.stock_uom, run.company, run.source_warehouse,
            run.source_batch or "", run.source_certificate_set or ""):
        frappe.throw("Certificate source tag identity changed; reconcile before submitting")
    if (source.identity_state != "Active" or source.quality_state != "Released"
            or flt(source.current_qty) + model.EPS < flt(run.selected_qty)
            or flt(source.reserved_qty) + model.EPS < flt(run.selected_qty)):
        frappe.throw("Certificate source tag or its reserved quantity is no longer eligible")
    # Current ledger read proves THIS Run owns the reservation, not another job.
    reservations = frappe.db.sql("""
        select source_reserved_delta from `tabCFG Kanban Handling Unit Quantity Ledger`
        where reference_doctype=%s and reference_name=%s and source_handling_unit=%s
        order by name for update
    """, (RUN, run.name, source.name), as_dict=True)
    if sum(flt(row.source_reserved_delta) for row in reservations) + model.EPS < flt(run.selected_qty):
        frappe.throw("The recorded Certificate Process source reservation is missing or released")
    origin_type, origin_name = source.get("origin_reference_doctype"), source.get("origin_reference_name")
    if origin_type in ("Stock Entry", "Purchase Receipt", "Delivery Note") and origin_name:
        if frappe.db.get_value(origin_type, origin_name, "docstatus") != 1:
            frappe.throw("The Certificate source stock document is not submitted")
    master = frappe.get_doc("CFG Kanban Master", run.kanban_master)
    master = process._capture_master(run, master) if run.get("certificate_data_schema_json") else master
    # _capture_master serializes nested requirements; restore attribute access for
    # the existing requirement evaluator without changing the immutable snapshot.
    if isinstance(master, dict):
        master.certificate_requirements = [frappe._dict(row) for row in master.certificate_requirements]
    process._validate_certificate_requirements(master, source)
    process._validate_retain_evidence(master, source)
    if process._result_certificate_set(master, source.process_certificate_set).name != run.result_certificate_set:
        frappe.throw("Certificate Repack result differs from its recorded certificate rules")
    assert_erp_stock(source, run.source_warehouse, qty)
    if run.output_tag_mode == "Reuse Source":
        if (run.output_handling_unit != source.name or flt(run.reject_qty) > model.EPS
                or abs(qty - flt(source.current_qty)) > model.EPS or run.output_claim_key != "HU:" + source.name):
            frappe.throw("Certificate source-tag reuse no longer matches the recorded full-tag output")
    else:
        if run.output_handling_unit == source.name:
            frappe.throw("Certificate input and output tags must be distinct unless full source reuse was recorded")
        process._validate_consolidated_output_at_close(run)
    detail = frappe.get_meta("Stock Entry Detail")
    dimension = "process_certificate_set" if detail.has_field("process_certificate_set") else "cfg_process_certificate_set"
    if not detail.has_field(dimension) or not detail.has_field("to_process_certificate_set"):
        frappe.throw("Process Certificate Set inventory dimensions are required for this Repack")
    common = dict(item_code=run.item_code, qty=qty, transfer_qty=qty, uom=run.stock_uom,
                  stock_uom=run.stock_uom, conversion_factor=1)
    expected = [dict(common, s_warehouse=run.source_warehouse, t_warehouse=None,
                     batch_no=run.source_batch, **{dimension: run.source_certificate_set, "to_process_certificate_set": None}),
                dict(common, s_warehouse=None, t_warehouse=run.output_warehouse,
                     batch_no=run.output_batch, **{dimension: None, "to_process_certificate_set": run.result_certificate_set})]
    try:
        model.require_manifest([_row_snapshot(row, dimension) for row in entry.items], expected)
    except ValueError as error:
        frappe.throw(str(error))
    if cint(run.item_batch_controlled):
        from cfg_kanban.services.production_trace import _row_batch_numbers
        for row, approved in zip(entry.items, expected):
            wanted = {approved["batch_no"]} if approved.get("batch_no") else set()
            if set(_row_batch_numbers(row)) != wanted:
                frappe.throw("Certificate Repack Batch or Serial and Batch Bundle changed")
