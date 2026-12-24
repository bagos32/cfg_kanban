import math

import frappe
from frappe.utils import flt, now_datetime

from cfg_kanban.services.events import record
from cfg_kanban.services.operation_summary import recalculate, refresh_destination
from cfg_kanban.services.wip import append_entry, releasable_increment
from cfg_kanban.services.process_tasks import assert_gate_open
from cfg_kanban.services.crew_authorization import release_execution_wip_if_authorized


def report(execution_name, good_qty, reject_qty=0, processed_qty=None, released_qty=None,
           values=None, notes=None, source="Operator", operator=None,
           operator_session=None, terminal_user=None, material_run=None, material_usage=None):
    if source == "Operator":
        from cfg_kanban.services.operation_hoppers import lock_execution
        execution = lock_execution(execution_name)
    else:
        execution = frappe.get_doc("CFG Kanban Process Execution", execution_name)
    material_run_doc = None
    if source == "Operator":
        from cfg_kanban.services.operation_material_runs import open_run_for_execution
        material_run_doc = (
            frappe.get_doc("CFG Kanban Operation Material Run", material_run)
            if material_run else open_run_for_execution(execution.name)
        )
        material_run = material_run_doc.name if material_run_doc else None
    good_qty, reject_qty = flt(good_qty), flt(reject_qty)
    processed_qty = flt(processed_qty) if processed_qty is not None else good_qty + reject_qty
    if not all(math.isfinite(qty) for qty in (good_qty, reject_qty, processed_qty)):
        frappe.throw("Progress quantities must be finite numbers")
    if min(good_qty, reject_qty, processed_qty) < 0:
        frappe.throw("Progress quantities cannot be negative; use an explicit adjustment workflow")
    if flt(execution.processed_qty) + processed_qty > flt(execution.target_qty) + 0.000001:
        frappe.throw(f"Progress exceeds this Cycle allocation of {execution.target_qty}")
    if good_qty + reject_qty > processed_qty + 0.000001:
        frappe.throw("Good plus Reject quantity cannot exceed Processed quantity in the output stock UOM")
    material_plan = []
    if source == "Operator":
        from cfg_kanban.services.operation_material_runs import validate_progress_materials
        material_plan = validate_progress_materials(
            execution, material_run_doc, processed_qty, material_usage=material_usage
        )
    if source == "Operator":
        from cfg_kanban.services.operation_hoppers import validate_run_hopper
        validate_run_hopper(execution, material_run_doc, good_qty, processed_qty)
    inherited = None
    if source == "Operator" and material_run_doc:
        from cfg_kanban.services.finished_certificate_data import progress_snapshot
        inherited = progress_snapshot(execution, material_run_doc, material_plan, good_qty, processed_qty)
    progress = frappe.get_doc({
        "doctype": "CFG Kanban Operation Progress", "process_execution": execution.name,
        "kanban_cycle": execution.kanban_cycle, "posting_datetime": now_datetime(),
        "operator": operator, "operator_session": operator_session,
        "terminal_user": terminal_user or frappe.session.user,
        "good_qty": good_qty, "reject_qty": reject_qty,
        "processed_qty": processed_qty, "source": source, "linked_job_card": execution.job_card,
        "material_run": material_run,
        "material_consumption_json": inherited,
        "notes": notes,
    })
    for value in values or []:
        progress.append("execution_values", value)
    if inherited:
        progress.flags.controlled_material_consumption = True
        from cfg_kanban.services.finished_certificate_data import progress_capture
        with progress_capture():
            progress.insert(ignore_permissions=bool(operator_session))
    else:
        progress.insert(ignore_permissions=bool(operator_session))
    if material_run_doc:
        from cfg_kanban.services.operation_material_runs import apply_progress_material_plan
        apply_progress_material_plan(material_plan, progress, material_run_doc)
    total_good = flt(execution.good_qty) + good_qty
    execution.db_set({"good_qty": total_good, "reject_qty": flt(execution.reject_qty) + reject_qty,
                      "processed_qty": flt(execution.processed_qty) + processed_qty,
                      "operator": operator or execution.operator}, update_modified=True)
    if execution.handoff_mode == "Digital Quantity Handoff":
        release = flt(released_qty) if released_qty is not None else releasable_increment(
            total_good, execution.released_qty, execution.transfer_multiple)
        if release:
            if not release_execution_wip_if_authorized(execution.name):
                recalculate(execution.kanban_cycle, execution.operation)
                return progress
            assert_gate_open(execution.kanban_cycle, "Before WIP Release", execution.operation)
            append_entry(execution.kanban_cycle, "Released", release, source_execution=execution.name,
                         source_operation=execution.operation,
                         destination_operation=execution.destination_operation,
                         source_progress=progress.name)
            execution.db_set("released_qty", flt(execution.released_qty) + release)
            progress.db_set("released_qty", release, update_modified=False)
            refresh_destination(execution.kanban_cycle, execution.operation,
                                execution.destination_operation)
    recalculate(execution.kanban_cycle, execution.operation)
    record("Operation Progress", cycle=execution.kanban_cycle, execution=execution.name,
           qty=good_qty, reference_doctype=progress.doctype, reference_name=progress.name,
           operator=operator, operator_session=operator_session, terminal_user=terminal_user,
           payload={"material_usage": material_usage, "material_plan": material_plan})
    if material_run_doc:
        from cfg_kanban.services.operation_hoppers import apply_run_hopper
        apply_run_hopper(execution, material_run_doc, progress)
    if material_run_doc:
        from cfg_kanban.services.operation_material_runs import close_run_with_progress
        close_run_with_progress(
            material_run_doc,
            progress,
            operator=operator,
            operator_session=operator_session,
            terminal_user=terminal_user,
        )
    return progress


def complete_execution_handoff(execution_name):
    execution = frappe.get_doc("CFG Kanban Process Execution", execution_name)
    if not execution.destination_operation:
        return
    if execution.handoff_mode in ("Full Batch Handoff", "Automatic Handoff"):
        release = max(0, flt(execution.good_qty) - flt(execution.released_qty))
        if release:
            if not release_execution_wip_if_authorized(execution.name):
                recalculate(execution.kanban_cycle, execution.operation)
                return
            assert_gate_open(execution.kanban_cycle, "Before WIP Release", execution.operation)
            append_entry(execution.kanban_cycle, "Released", release,
                source_execution=execution.name,
                source_operation=execution.operation,
                destination_operation=execution.destination_operation,
                notes=f"{execution.handoff_mode} on operation completion")
            execution.db_set("released_qty", flt(execution.released_qty) + release)
    recalculate(execution.kanban_cycle, execution.operation)
    refresh_destination(execution.kanban_cycle, execution.operation,
                        execution.destination_operation)
