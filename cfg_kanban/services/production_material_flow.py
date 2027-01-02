import frappe
from frappe.utils import cint, cstr, flt, now_datetime
from erpnext.stock.utils import get_stock_balance

from cfg_kanban.integrations.erp_gateway import execute_command
from cfg_kanban.services.events import record
from cfg_kanban.services.hidden_items import get_hidden_item_policy
from cfg_kanban.services.idempotency import canonical_key, insert_once
from cfg_kanban.services.operator_auth import require_operator


def apply_master_material_flow(work_order, master):
    """Apply the approved Master material policy before the Work Order is inserted."""
    mode = master.get("production_material_mode") or "Follow ERPNext BOM / Work Order"
    if mode == "Transfer to WIP by Work Order":
        work_order.skip_transfer = 0
        work_order.transfer_material_against = "Work Order"
    elif mode == "Transfer to WIP by Job Card":
        work_order.skip_transfer = 0
        work_order.transfer_material_against = "Job Card"
    elif mode == "Skip WIP Transfer":
        work_order.skip_transfer = 1

    rules = {(row.item_code, row.operation or ""): row for row in master.material_flow_rules}
    for row in work_order.required_items:
        rule = rules.get((row.item_code, row.operation or ""))
        if rule:
            row.source_warehouse = rule.source_warehouse

    from cfg_kanban.services.material_run_sources import validate_release
    validate_release(work_order, master)

    hidden_policy = get_hidden_item_policy()
    restricted_items = (hidden_policy["items"]
                        if not hidden_policy["can_view"] else set())
    if work_order.transfer_material_against == "Job Card":
        missing = [row.item_code for row in work_order.required_items
                   if not row.operation and row.item_code not in restricted_items]
        restricted_missing = any(
            not row.operation and row.item_code in restricted_items
            for row in work_order.required_items
        )
        if missing:
            frappe.throw(
                "Job Card material control requires Item Operation on every BOM component: "
                + ", ".join(missing)
            )
        if restricted_missing:
            frappe.throw(
                "A restricted production component has no Item Operation. Contact an "
                "authorized material controller."
            )
    # The default mode preserves ERPNext's own Work Order behaviour for existing Masters.
    # Explicit Kanban modes (or an explicit component map) require deterministic sources.
    if mode == "Follow ERPNext BOM / Work Order" and not rules:
        return
    missing_warehouses = [row.item_code for row in work_order.required_items
                          if not row.source_warehouse
                          and row.item_code not in restricted_items]
    restricted_missing_warehouse = any(
        not row.source_warehouse and row.item_code in restricted_items
        for row in work_order.required_items
    )
    if missing_warehouses:
        frappe.throw(
            "Source Warehouse is missing for required material: "
            + ", ".join(missing_warehouses)
        )
    if restricted_missing_warehouse:
        frappe.throw(
            "A restricted production component has no Source Warehouse. Contact an "
            "authorized material controller."
        )


@frappe.whitelist()
def get_cycle_material_flow(cycle_name, operator_session_token=None):
    profile, _session = require_operator(operator_session_token)
    cycle, master, work_order = _production_context(cycle_name)
    mode = _effective_mode(master, work_order)
    hidden_policy = get_hidden_item_policy()
    restricted_items = (hidden_policy["items"]
                        if not hidden_policy["can_view"] else set())
    returned_wip_qty = _resolved_wip_bin_return_quantities(cycle.name, work_order.name)
    all_rows = [
        _work_order_material_row(
            row, work_order.wip_warehouse, mode,
            returned_wip_qty.get(
                (row.item_code, row.operation or "", row.source_warehouse or ""), 0
            ),
        )
        for row in work_order.required_items
    ]
    restricted_rows = [row for row in all_rows if row["item_code"] in restricted_items]
    rows = [row for row in all_rows if row["item_code"] not in restricted_items]
    material_rules = {
        (row.item_code, row.operation or ""): row for row in master.material_flow_rules
    }
    jobs = []
    for job in frappe.get_all(
        "Job Card",
        filters={"work_order": work_order.name, "docstatus": ["<", 2]},
        fields=["name", "operation", "workstation", "status", "docstatus",
                "for_quantity"],
        order_by="creation asc",
    ):
        items = frappe.get_all(
            "Job Card Item", filters={"parent": job.name},
            fields=["item_code", "source_warehouse", "required_qty", "transferred_qty", "uom"],
            order_by="idx asc",
        )
        consumed_by_item = (_job_consumed_quantities(job.name)
                            if mode == "Skip WIP Transfer" else {})
        all_material_rows = [
            _job_material_row(
                row, work_order.wip_warehouse, mode,
                consumed_by_item.get((row.item_code, row.source_warehouse), 0),
            )
            for row in items
        ]
        for material_row in all_material_rows:
            rule = material_rules.get((material_row["item_code"], job.operation or ""))
            material_row["wip_presentation_method"] = (
                (rule.wip_presentation_method if rule else None)
                or "Standard ERP / Tag Flow"
            )
            material_row["standard_bin_qty"] = flt(
                rule.standard_bin_qty if rule else 0
            )
            material_row["wip_bin_pool"] = rule.wip_bin_pool if rule else None
            material_row["loose_wip_release_policy"] = (
                (rule.loose_wip_release_policy if rule else None)
                or "Full Job Card Quantity Before Start"
            )
            material_row["loose_wip_usage_timing"] = (
                (rule.loose_wip_usage_timing if rule else None)
                or "Every Operation Cycle"
            )
        restricted_job_rows = [row for row in all_material_rows
                               if row["item_code"] in restricted_items]
        material_rows = [row for row in all_material_rows
                         if row["item_code"] not in restricted_items]
        wip_loads = frappe.get_all(
            "CFG Kanban WIP Bin Load",
            {"kanban_cycle": cycle.name, "job_card": job.name,
             "status": ["in", ["Ready", "In Use", "Consumption Pending ERP",
                               "Consumption Draft", "Return Draft"]]},
            ["name", "status", "bin_mode", "item_code", "actual_qty", "consumed_qty", "return_qty",
             "stock_uom", "reusable_bin", "return_stock_entry"],
            order_by="creation asc",
        )
        loose_usage = frappe.get_all(
            "CFG Kanban Loose WIP Usage",
            {"material_owner_cycle": cycle.name, "job_card": job.name,
             "status": ["in", ["Recorded", "Consumption Draft", "Posted"]]},
            ["name", "status", "requesting_cycle", "reusable_bin", "item_code",
             "batch_no", "qty", "stock_uom", "reported_on",
             "consumption_stock_entry"],
            order_by="reported_on asc", limit_page_length=0,
        )
        physical_bins = {
            row.name: row.handling_unit_id for row in frappe.get_all(
                "CFG Kanban Handling Unit",
                {"name": ["in", sorted({
                    row.reusable_bin for row in [*wip_loads, *loose_usage]
                    if row.reusable_bin
                })]},
                ["name", "handling_unit_id"], limit_page_length=0,
            )
        } if any(row.reusable_bin for row in [*wip_loads, *loose_usage]) else {}
        for row in [*wip_loads, *loose_usage]:
            row["visible_bin_code"] = physical_bins.get(row.reusable_bin, row.reusable_bin)
        open_wip_consumption = frappe.db.get_value("Stock Entry", {
            "cfg_kanban_cycle": cycle.name,
            "work_order": work_order.name,
            "cfg_kanban_job_card": job.name,
            "purpose": "Material Consumption for Manufacture",
            "docstatus": 0,
        }, "name")
        operation_readiness = operation_consumption_submission_readiness(
            work_order.name, job.name
        )
        from cfg_kanban.services.operation_material_runs import (
            material_run_settlement_context,
            material_run_settlement_lines,
        )
        run_settlement = material_run_settlement_context(work_order.name, job.name)
        job_end_draws = run_settlement["At Job Card End"]
        receipt_draws = run_settlement["At Work Order Manufacture Receipt"]
        jobs.append({**job, "materials": material_rows,
                     "pending_material_qty": sum(row["pending_qty"] for row in material_rows),
                     "has_pending_materials": any(
                         row["pending_qty"] > 0.000001 for row in all_material_rows
                     ),
                     "restricted_materials_present": bool(restricted_job_rows),
                     "restricted_material_attention": any(
                         row["shortage_qty"] > 0.000001 for row in restricted_job_rows
                     ),
                     "has_shortage": any(
                         row["shortage_qty"] > 0.000001 for row in all_material_rows
                     ),
                     "wip_bin_ready_count": sum(
                         1 for row in wip_loads if row.status == "Ready"
                         and (row.bin_mode or "Standard Quantity") != "Loose Multi-Item"
                     ),
                     "wip_bin_ready_qty": sum(
                         flt(row.actual_qty) for row in wip_loads if row.status == "Ready"
                         and (row.bin_mode or "Standard Quantity") != "Loose Multi-Item"
                     ),
                     "wip_bin_pending_erp_count": sum(
                         1 for row in wip_loads if row.status == "Consumption Pending ERP"
                     ),
                     "wip_bin_pending_erp_qty": sum(
                         flt(row.consumed_qty)
                         for row in wip_loads if row.status == "Consumption Pending ERP"
                     ),
                     "wip_bin_pending_erp_loads": [
                         {"name": row.name, "reusable_bin": row.reusable_bin,
                          "item_code": row.item_code, "consumed_qty": flt(row.consumed_qty),
                          "return_qty": flt(row.return_qty), "stock_uom": row.stock_uom}
                         for row in wip_loads if row.status == "Consumption Pending ERP"
                     ],
                     "wip_bin_consumption_draft": open_wip_consumption,
                     "has_loose_wip": any(
                         row["wip_presentation_method"] == "Loose Multi-Item WIP Bin"
                         for row in all_material_rows
                     ) or any(
                         (row.bin_mode or "Standard Quantity") == "Loose Multi-Item"
                         for row in wip_loads
                     ),
                     "loose_wip_cycle_use_required": any(
                         row["wip_presentation_method"] == "Loose Multi-Item WIP Bin"
                         and row["loose_wip_release_policy"] == "Incremental by Operation Cycle"
                         and row["loose_wip_usage_timing"] == "Every Operation Cycle"
                         for row in all_material_rows
                     ),
                     "loose_wip_job_end_use": any(
                         row["wip_presentation_method"] == "Loose Multi-Item WIP Bin"
                         and row["loose_wip_release_policy"] == "Incremental by Operation Cycle"
                         and row["loose_wip_usage_timing"] == "At Job Card End"
                         for row in all_material_rows
                     ),
                     "loose_wip_active_bins": sorted({
                         row.visible_bin_code for row in wip_loads
                         if (row.bin_mode or "Standard Quantity") == "Loose Multi-Item"
                     }),
                     "loose_wip_loaded_qty": sum(
                         flt(row.actual_qty) for row in wip_loads
                         if (row.bin_mode or "Standard Quantity") == "Loose Multi-Item"
                     ),
                     "loose_wip_recorded_qty": sum(
                         flt(row.qty) for row in loose_usage if row.status == "Recorded"
                     ),
                     "loose_wip_recorded_count": sum(
                         1 for row in loose_usage if row.status == "Recorded"
                     ),
                     "loose_wip_usage_rows": [dict(row) for row in loose_usage],
                     "material_run_job_end_pending_count": len(job_end_draws),
                     "material_run_job_end_settlement_ready": (
                         job.status == "Completed" and job.docstatus == 1
                     ),
                     "material_run_job_end_pending_qty": sum(
                         flt(row.used_qty) for row in job_end_draws
                     ),
                     "material_run_job_end_lines": material_run_settlement_lines(
                         work_order.name, job.name, "At Job Card End"
                     ),
                     "material_run_receipt_pending_count": len(receipt_draws),
                     "material_run_receipt_pending_qty": sum(
                         flt(row.used_qty) for row in receipt_draws
                     ),
                     "erp_consumption_submission_ready": operation_readiness["ready"],
                     "erp_consumption_submission_reason": operation_readiness["reason"]})

    route_readiness = erp_consumption_submission_readiness(work_order.name, jobs=jobs)
    incomplete_jobs = route_readiness["incomplete_job_cards"]
    all_job_cards_completed = not incomplete_jobs and bool(jobs)
    remaining_output = max(0, flt(work_order.qty) - flt(work_order.produced_qty))
    reject_completion = None
    reject_completion_reason = None
    if all_job_cards_completed:
        from cfg_kanban.services.production_completion import order_balance
        try:
            outcome = order_balance(work_order)
            if outcome["enabled"]:
                reject_completion = {key:outcome[key] for key in ("target_qty","good_qty","loss_qty")}
                remaining_output = max(0, outcome["good_qty"] - flt(work_order.produced_qty))
        except frappe.ValidationError as error:
            reject_completion_reason = str(error)
    wip_bin_reconciliations = frappe.get_all(
        "CFG Kanban WIP Bin Reconciliation",
        {"kanban_cycle": cycle.name, "work_order": work_order.name, "status": "Open"},
        ["name", "reversal_context", "wip_bin_load", "reusable_bin",
         "source_handling_unit", "item_code", "batch_no", "qty",
         "stock_uom", "job_card", "operation", "workstation",
         "cancelled_stock_entry", "exception", "raised_on"],
        order_by="raised_on asc",
    )
    for reconciliation in wip_bin_reconciliations:
        reconciliation.reversal_context = (
            reconciliation.reversal_context or "Consumption Cancellation"
        )
    from cfg_kanban.services.wip_bin_loads import manufacture_receipt_wip_bin_readiness
    receipt_wip_readiness = manufacture_receipt_wip_bin_readiness(
        work_order.name, cycle.name
    )
    loose_wip_recorded = frappe.get_all(
        "CFG Kanban Loose WIP Usage",
        {"material_owner_cycle": cycle.name, "work_order": work_order.name,
         "status": "Recorded"},
        ["name", "qty", "stock_uom"], limit_page_length=0,
    )
    loose_wip_consumption_draft = frappe.db.get_value("Stock Entry", {
        "cfg_kanban_cycle": cycle.name,
        "work_order": work_order.name,
        "cfg_loose_wip_consolidated": 1,
        "purpose": "Material Consumption for Manufacture",
        "docstatus": 0,
    }, "name")
    open_pre_receipt_drafts = frappe.get_all(
        "Stock Entry",
        filters={
            "cfg_kanban_cycle": cycle.name,
            "work_order": work_order.name,
            "docstatus": 0,
            "purpose": ["in", [
                "Material Transfer for Manufacture",
                "Material Consumption for Manufacture",
            ]],
        },
        pluck="name",
        order_by="creation asc",
    )
    from cfg_kanban.services.material_run_receipts import material_run_receipt_summary
    receipt_actuals = material_run_receipt_summary(work_order)
    from cfg_kanban.services.manufacture_expiry import manufacture_printed_expiry_sources
    printed_dates = manufacture_printed_expiry_sources(work_order.name,work_order.company,strict=False)["dates"] if all_job_cards_completed else []
    from cfg_kanban.services.output_declarations import installed, _declarations
    output_declarations=[row for row in _declarations(work_order.name) if row.status=="Declared"] if installed() else []
    return {
        "short_close_enabled": bool(cint(frappe.db.get_single_value(
            "CFG Kanban Settings", "enable_production_short_close"))),
        "station_output_declarations_enabled":bool(master.get("enable_station_output_declarations") or output_declarations),
        "pending_output_declarations":[dict(row) for row in output_declarations],
        "declared_output_qty":sum(flt(row.qty) for row in output_declarations),
        "finished_batch_controlled": bool(frappe.db.get_value("Item",work_order.production_item,"has_batch_no")),
        "manufacture_printed_expiry_dates": printed_dates,
        "certificate_binding_policy": frappe.parse_json(cycle.get("certificate_bindings_json") or "null"),
        "material_run_receipt_actuals": [row for row in receipt_actuals
            if row["item_code"] not in restricted_items],
        "cycle": cycle.name,
        "work_order": work_order.name,
        "work_order_status": work_order.status,
        "work_order_docstatus": work_order.docstatus,
        "mode": mode,
        "transfer_material_against": work_order.transfer_material_against,
        "skip_transfer": bool(work_order.skip_transfer),
        "wip_warehouse": work_order.wip_warehouse,
        "output_warehouse": work_order.fg_warehouse,
        "stock_uom": cycle.stock_uom,
        "production_item": work_order.production_item,
        "company": work_order.company,
        "planned_batch": cycle.get("batch_no"),
        "planned_output_qty": flt(cycle.planned_qty),
        "remaining_output_qty": remaining_output,
        "reject_completion": reject_completion,
        "reject_completion_block_reason": reject_completion_reason,
        "materials": rows,
        "jobs": jobs,
        "wip_bin_reconciliations": wip_bin_reconciliations,
        "can_reconcile_wip_bins": bool(
            profile.kanban_role in ("Supervisor", "Development Proxy")
            and cint(profile.get("can_override"))
        ),
        "has_pending_materials": any(row["pending_qty"] > 0.000001 for row in all_rows),
        "restricted_materials_present": bool(restricted_rows),
        "restricted_material_attention": any(
            row["shortage_qty"] > 0.000001 for row in restricted_rows
        ),
        "has_shortage": any(row["shortage_qty"] > 0 for row in all_rows),
        "all_job_cards_completed": all_job_cards_completed,
        "erp_consumption_submission_ready": route_readiness["ready"],
        "erp_consumption_submission_reason": route_readiness["reason"],
        "erp_consumption_operation_gaps": route_readiness["operation_gaps"],
        "incomplete_job_cards": incomplete_jobs,
        "wip_bin_receipt_ready": receipt_wip_readiness["ready"],
        "wip_bin_receipt_block_reason": receipt_wip_readiness["reason"],
        "active_wip_bin_loads": receipt_wip_readiness["active_loads"],
        "loose_wip_recorded_count": len(loose_wip_recorded),
        "loose_wip_recorded_qty": sum(flt(row.qty) for row in loose_wip_recorded),
        "loose_wip_consumption_draft": loose_wip_consumption_draft,
        "open_pre_receipt_drafts": open_pre_receipt_drafts,
        "material_run_job_end_pending_count": sum(
            row["material_run_job_end_pending_count"] for row in jobs
        ),
        "material_run_receipt_pending_count": sum(
            row["material_run_receipt_pending_count"] for row in jobs
        ),
        "material_run_receipt_pending_qty": sum(
            row["material_run_receipt_pending_qty"] for row in jobs
        ),
        "material_transfer_posting_mode": master.get("material_transfer_posting_mode")
            or "Create Draft for Review",
        "material_consumption_posting_mode": "Create Draft for Review",
        "manufacture_posting_mode": master.get("manufacture_posting_mode")
            or "Create Draft for Tag / Batch Review",
    }


@frappe.whitelist()
def prepare_material_transfer(cycle_name, lines, job_card=None, event_token=None,
                              confirmation=None, operator_session_token=None,
                              defer_submit_for_scanning=0, requesting_cycle=None):
    cycle, master, work_order = _production_context(cycle_name)
    if work_order.docstatus != 1:
        frappe.throw("Submit the effective Work Order before preparing production materials")
    mode = _effective_mode(master, work_order)
    if mode == "Skip WIP Transfer":
        frappe.throw("This Work Order uses Skip WIP Transfer; inputs are consumed by Manufacture")
    execution = None
    operation = None
    workstation = None
    if mode == "Transfer to WIP by Job Card":
        if not job_card:
            frappe.throw("Select the Job Card whose operation materials are being prepared")
        job = frappe.db.get_value(
            "Job Card", {"name": job_card, "work_order": work_order.name},
            ["name", "operation", "workstation"], as_dict=True,
        )
        if not job:
            frappe.throw("Job Card does not belong to the effective Work Order")
        operation, workstation = job.operation, job.workstation
        execution = frappe.db.get_value(
            "CFG Kanban Process Execution",
            {"kanban_cycle": cycle.name, "job_card": job.name}, "name",
        )
    elif job_card:
        frappe.throw("This Master transfers materials against the Work Order, not a Job Card")
    operation_cycle = _validated_operation_requesting_cycle(
        requesting_cycle, cycle, work_order, job_card
    )
    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=execution,
        operation=operation, workstation=workstation,
    )
    hidden_policy = get_hidden_item_policy()
    server_manage_restricted = bool(
        hidden_policy["items"] and not hidden_policy["can_view"]
    )
    normalized = _validated_confirmation_lines(
        lines, allow_empty=server_manage_restricted
    )
    if server_manage_restricted and any(
            row["item_code"] in hidden_policy["items"] for row in normalized):
        frappe.throw("Restricted production components are managed server-side")
    confirmation = _validated_confirmation(confirmation)
    if not normalized and not _has_pending_restricted_material(
            work_order, hidden_policy["items"], job_card=job_card):
        frappe.throw("At least one positive material quantity is required")
    for row in normalized:
        _assert_warehouse_company(row["source_warehouse"], work_order.company)
    _assert_no_open_production_entry(
        cycle.name, work_order.name, "Material Transfer for Manufacture", job_card
    )
    submit = (master.get("material_transfer_posting_mode") ==
              "Submit on Operator Confirmation" and not cint(defer_submit_for_scanning))
    identity = event_token or frappe.as_json(normalized)
    key = canonical_key("production-material-transfer", cycle.name,
                        job_card or work_order.name, identity)
    command, created = insert_once(frappe.get_doc({
        "doctype": "CFG ERP Command",
        "command_type": "Create Production Material Transfer",
        "source_signal": cycle.signal,
        "kanban_cycle": cycle.name,
        "process_execution": execution,
        "status": "Pending",
        "target_doctype": "Stock Entry",
        "request_payload": frappe.as_json({
            "work_order": work_order.name,
            "job_card": job_card,
            "lines": normalized,
            "submit": submit,
            "operator": profile.employee,
            "confirmation": confirmation,
            "server_manage_restricted_items": server_manage_restricted,
        }),
        "requested_on": now_datetime(),
        "created_by_system": 1,
        "requested_by_operator": profile.employee,
        "operator_session": session.name,
        "terminal_user": session.terminal_user,
    }), key, ignore_permissions=True)
    entry = execute_command(command.name)
    record("Production Material Transfer Prepared", card=cycle.kanban_card,
           cycle=cycle.name, execution=execution, qty=sum(row["qty"] for row in normalized),
           reference_doctype="Stock Entry", reference_name=entry.name,
           operator=profile.employee, operator_session=session.name,
           terminal_user=session.terminal_user,
           notes=(f"{mode}; {'Submitted' if entry.docstatus == 1 else 'Draft'}; "
                  f"Operator confirmation: {confirmation}"))
    if operation_cycle:
        record(
            "Operation Card Material Transfer Prepared",
            card=operation_cycle.kanban_card,
            cycle=operation_cycle.name,
            execution=frappe.db.get_value(
                "CFG Kanban Process Execution",
                {"kanban_cycle": operation_cycle.name, "job_card": job_card}, "name",
            ),
            qty=sum(row["qty"] for row in normalized),
            reference_doctype="Stock Entry", reference_name=entry.name,
            operator=profile.employee, operator_session=session.name,
            terminal_user=session.terminal_user,
            notes=f"ERP material owner Cycle {cycle.name}; Job Card {job_card}",
        )
    return {"command": command.name, "stock_entry": entry.name,
            "docstatus": entry.docstatus, "duplicate": not created}


@frappe.whitelist()
def record_wip_bin_consumption(cycle_name, job_card, reusable_bin_scan,
                               actual_qty=None, consumption_reason=None,
                               confirmation=None, operator_session_token=None,
                               event_token=None, requesting_cycle=None):
    """Scan and record one operation-owned Ready bin without creating an ERP draft."""
    cycle, master, work_order = _production_context(cycle_name)
    if work_order.docstatus != 1:
        frappe.throw("Submit the effective Work Order before consuming WIP-bin materials")
    if (_effective_mode(master, work_order) != "Transfer to WIP by Job Card"
            or work_order.transfer_material_against != "Job Card"):
        frappe.throw("Ready WIP Bin consumption requires Transfer to WIP by Job Card")
    job = frappe.db.get_value(
        "Job Card", {"name": job_card, "work_order": work_order.name,
                     "docstatus": ["<", 2]},
        ["name", "operation", "workstation"], as_dict=True,
    )
    if not job:
        frappe.throw("Job Card does not belong to the effective Work Order")
    _validated_operation_requesting_cycle(
        requesting_cycle, cycle, work_order, job_card
    )
    execution = frappe.db.get_value(
        "CFG Kanban Process Execution",
        {"kanban_cycle": cycle.name, "job_card": job.name}, "name",
    )
    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=execution,
        operation=job.operation, workstation=job.workstation,
    )
    _validated_confirmation(confirmation)
    from cfg_kanban.services.wip_bin_loads import record_pending_consumption
    result = record_pending_consumption(
        kanban_cycle=cycle.name, work_order=work_order.name, job_card=job.name,
        reusable_bin_scan=reusable_bin_scan, actual_qty=actual_qty,
        consumption_reason=consumption_reason, operator=profile.employee,
        operator_session=session.name, event_token=event_token, profile=profile,
    )
    result["ready_remaining"] = frappe.db.count(
        "CFG Kanban WIP Bin Load",
        {"kanban_cycle": cycle.name, "work_order": work_order.name,
         "job_card": job.name, "status": "Ready"},
    )
    return result


@frappe.whitelist()
def cancel_recorded_wip_bin_consumption(load_name, operator_session_token=None):
    context = frappe.db.get_value(
        "CFG Kanban WIP Bin Load", load_name,
        ["name", "operation", "workstation", "process_execution"], as_dict=True,
    )
    if not context:
        frappe.throw("WIP Bin Load was not found")
    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=context.process_execution,
        operation=context.operation, workstation=context.workstation,
    )
    from cfg_kanban.services.wip_bin_loads import cancel_pending_consumption
    return cancel_pending_consumption(
        load_name, operator=profile.employee, operator_session=session.name
    )


@frappe.whitelist()
def get_loose_wip_bin_balance(cycle_name, job_card, reusable_bin_scan,
                              operator_session_token=None, requesting_cycle=None):
    """Resolve one permanent Loose WIP QR into its live Job Card material choices."""
    cycle, master, work_order = _production_context(cycle_name)
    job = frappe.db.get_value(
        "Job Card", {"name": job_card, "work_order": work_order.name,
                     "docstatus": ["<", 2]},
        ["name", "operation", "workstation"], as_dict=True,
    )
    if not job:
        frappe.throw("Job Card does not belong to the effective Work Order")
    _validated_operation_requesting_cycle(
        requesting_cycle, cycle, work_order, job_card
    )
    execution = frappe.db.get_value(
        "CFG Kanban Process Execution",
        {"kanban_cycle": cycle.name, "job_card": job.name}, "name",
    )
    require_operator(
        operator_session_token, "material_transfer", execution=execution,
        operation=job.operation, workstation=job.workstation,
    )
    from cfg_kanban.services.loose_wip import loose_bin_balance
    return loose_bin_balance(
        material_owner_cycle=cycle.name, work_order=work_order.name,
        job_card=job.name, reusable_bin_scan=reusable_bin_scan,
        requesting_cycle=requesting_cycle,
    )


@frappe.whitelist()
def record_loose_wip_usage(cycle_name, job_card, reusable_bin_scan, qty,
                           item_code=None, batch_no=None, confirmation=None,
                           operator_session_token=None, event_token=None,
                           requesting_cycle=None):
    """Record one cumulative Loose WIP use contribution without posting ERP stock."""
    cycle, master, work_order = _production_context(cycle_name)
    if work_order.docstatus != 1:
        frappe.throw("Submit the effective Work Order before recording Loose WIP use")
    job = frappe.db.get_value(
        "Job Card", {"name": job_card, "work_order": work_order.name,
                     "docstatus": ["<", 2]},
        ["name", "operation", "workstation"], as_dict=True,
    )
    if not job:
        frappe.throw("Job Card does not belong to the effective Work Order")
    operation_cycle = _validated_operation_requesting_cycle(
        requesting_cycle, cycle, work_order, job_card
    )
    execution = frappe.db.get_value(
        "CFG Kanban Process Execution",
        {"kanban_cycle": cycle.name, "job_card": job.name}, "name",
    )
    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=execution,
        operation=job.operation, workstation=job.workstation,
    )
    confirmation = _validated_confirmation(confirmation)
    from cfg_kanban.services.loose_wip import record_loose_usage
    result = record_loose_usage(
        material_owner_cycle=cycle.name, work_order=work_order.name,
        job_card=job.name, reusable_bin_scan=reusable_bin_scan,
        qty=qty, item_code=item_code, batch_no=batch_no,
        requesting_cycle=operation_cycle.name if operation_cycle else None,
        process_execution=execution, operator=profile.employee,
        operator_session=session.name, notes=confirmation,
        event_token=event_token,
    )
    return result


@frappe.whitelist()
def cancel_recorded_loose_wip_usage(usage_name, reason,
                                    operator_session_token=None):
    context = frappe.db.get_value(
        "CFG Kanban Loose WIP Usage", usage_name,
        ["name", "operation", "workstation", "process_execution"], as_dict=True,
    )
    if not context:
        frappe.throw("Loose WIP Usage was not found")
    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=context.process_execution,
        operation=context.operation, workstation=context.workstation,
    )
    from cfg_kanban.services.loose_wip import reverse_recorded_usage
    return reverse_recorded_usage(
        usage_name, reason=reason, operator=profile.employee,
        operator_session=session.name,
    )


@frappe.whitelist()
def prepare_consolidated_loose_wip_consumption(cycle_name, confirmation, job_card=None,
                                                operator_session_token=None,
                                                event_token=None):
    """Create an operation-scoped (or legacy Work Order-scoped) Loose WIP consumption."""
    cycle, master, work_order = _production_context(cycle_name)
    if work_order.docstatus != 1:
        frappe.throw("Submit the effective Work Order before posting Loose WIP consumption")
    profile, session = require_operator(operator_session_token, "material_transfer")
    confirmation = _validated_confirmation(confirmation)
    if job_card:
        if frappe.db.get_value("Job Card", job_card, "work_order") != work_order.name:
            frappe.throw("Selected Job Card does not belong to this Work Order")
        route_readiness = operation_consumption_submission_readiness(
            work_order.name, job_card
        )
    else:
        route_readiness = erp_consumption_submission_readiness(work_order.name)
    if not route_readiness["ready"]:
        frappe.throw(route_readiness["reason"])
    _assert_no_open_production_entry(
        cycle.name, work_order.name, "Material Consumption for Manufacture"
    )
    usage_filters = {
        "material_owner_cycle": cycle.name, "work_order": work_order.name,
        "status": "Recorded",
    }
    if job_card:
        usage_filters["job_card"] = job_card
    usages = frappe.get_all(
        "CFG Kanban Loose WIP Usage",
        usage_filters,
        ["name", "item_code", "batch_no", "qty", "stock_uom", "wip_warehouse"],
        order_by="reported_on asc", limit_page_length=0,
    )
    if not usages:
        frappe.throw("No recorded Loose WIP usage is awaiting consolidated ERP posting")
    grouped = {}
    for usage in usages:
        key = (usage.item_code, usage.wip_warehouse, usage.batch_no or "", usage.stock_uom)
        grouped[key] = grouped.get(key, 0) + flt(usage.qty)
    lines = [{
        "item_code": item_code,
        "source_warehouse": warehouse,
        "batch_no": batch_no or None,
        "stock_uom": stock_uom,
        "qty": qty,
    } for (item_code, warehouse, batch_no, stock_uom), qty in grouped.items()]
    key = canonical_key(
        "loose-wip-consolidated-consumption", cycle.name, job_card or "work-order",
        event_token or frappe.as_json(lines),
    )
    command, created = insert_once(frappe.get_doc({
        "doctype": "CFG ERP Command",
        "command_type": "Create Production Material Consumption",
        "source_signal": cycle.signal,
        "kanban_cycle": cycle.name,
        "status": "Pending",
        "target_doctype": "Stock Entry",
        "request_payload": frappe.as_json({
            "work_order": work_order.name,
            "job_card": job_card,
            "lines": lines,
            "wip_bin_consumption": 1,
            "loose_wip_consolidated": 1,
            "submit": False,
            "operator": profile.employee,
            "confirmation": confirmation,
        }),
        "requested_on": now_datetime(),
        "created_by_system": 1,
        "requested_by_operator": profile.employee,
        "operator_session": session.name,
        "terminal_user": session.terminal_user,
    }), key, ignore_permissions=True)
    entry = execute_command(command.name)
    from cfg_kanban.services.loose_wip import bind_consolidated_consumption
    bind_consolidated_consumption(entry.name, [usage.name for usage in usages])
    record(
        "Consolidated Loose WIP Consumption Prepared", card=cycle.kanban_card,
        cycle=cycle.name, qty=sum(row["qty"] for row in lines),
        reference_doctype="Stock Entry", reference_name=entry.name,
        operator=profile.employee, operator_session=session.name,
        terminal_user=session.terminal_user,
        notes=(f"Scope: {job_card or 'Work Order'}; {len(usages)} usage contribution(s); "
               f"Operator confirmation: "
               f"{confirmation}"),
    )
    return {"command": command.name, "stock_entry": entry.name,
            "docstatus": entry.docstatus, "duplicate": not created,
            "usage_count": len(usages), "job_card": job_card}


@frappe.whitelist()
def prepare_wip_bin_consumption(cycle_name, job_card, confirmation,
                                operator_session_token=None, event_token=None,
                                requesting_cycle=None):
    """Create the native ERP draft from physical WIP-bin use recorded earlier."""
    cycle, master, work_order = _production_context(cycle_name)
    if work_order.docstatus != 1:
        frappe.throw("Submit the effective Work Order before consuming WIP-bin materials")
    if (_effective_mode(master, work_order) != "Transfer to WIP by Job Card"
            or work_order.transfer_material_against != "Job Card"):
        frappe.throw("Ready WIP Bin consumption requires Transfer to WIP by Job Card")
    job = frappe.db.get_value(
        "Job Card", {"name": job_card, "work_order": work_order.name,
                     "docstatus": ["<", 2]},
        ["name", "operation", "workstation"], as_dict=True,
    )
    if not job:
        frappe.throw("Job Card does not belong to the effective Work Order")
    operation_cycle = _validated_operation_requesting_cycle(
        requesting_cycle, cycle, work_order, job_card
    )
    execution = frappe.db.get_value(
        "CFG Kanban Process Execution",
        {"kanban_cycle": cycle.name, "job_card": job.name}, "name",
    )
    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=execution,
        operation=job.operation, workstation=job.workstation,
    )
    confirmation = _validated_confirmation(confirmation)
    operation_readiness = operation_consumption_submission_readiness(
        work_order.name, job.name
    )
    if not operation_readiness["ready"]:
        frappe.throw(operation_readiness["reason"])
    _assert_no_open_production_entry(
        cycle.name, work_order.name, "Material Consumption for Manufacture", job.name
    )
    ready = frappe.get_all(
        "CFG Kanban WIP Bin Load",
        {"kanban_cycle": cycle.name, "work_order": work_order.name,
         "job_card": job.name, "status": "Ready"},
        ["name"], order_by="creation asc",
    )
    if ready:
        frappe.throw(
            f"Scan every Ready WIP Bin for Job Card {job.name} before preparing ERP posting"
        )
    pending = frappe.get_all(
        "CFG Kanban WIP Bin Load",
        {"kanban_cycle": cycle.name, "work_order": work_order.name,
         "job_card": job.name, "status": "Consumption Pending ERP"},
        ["name", "item_code", "batch_no", "consumed_qty", "stock_uom",
         "wip_warehouse"], order_by="creation asc",
    )
    if not pending:
        frappe.throw(f"Job Card {job.name} has no WIP Bin use awaiting ERP posting")
    grouped = {}
    for load in pending:
        key = (load.item_code, load.wip_warehouse, load.batch_no or "", load.stock_uom)
        grouped[key] = grouped.get(key, 0) + flt(load.consumed_qty)
    lines = [{
        "item_code": item_code,
        "source_warehouse": warehouse,
        "batch_no": batch_no or None,
        "stock_uom": stock_uom,
        "qty": qty,
    } for (item_code, warehouse, batch_no, stock_uom), qty in grouped.items()]
    identity = event_token or frappe.as_json(lines)
    key = canonical_key("wip-bin-material-consumption", cycle.name, job.name, identity)
    command, created = insert_once(frappe.get_doc({
        "doctype": "CFG ERP Command",
        "command_type": "Create Production Material Consumption",
        "source_signal": cycle.signal,
        "kanban_cycle": cycle.name,
        "process_execution": execution,
        "status": "Pending",
        "target_doctype": "Stock Entry",
        "request_payload": frappe.as_json({
            "work_order": work_order.name,
            "job_card": job.name,
            "lines": lines,
            "wip_bin_consumption": 1,
            "submit": False,
            "operator": profile.employee,
            "confirmation": confirmation,
        }),
        "requested_on": now_datetime(),
        "created_by_system": 1,
        "requested_by_operator": profile.employee,
        "operator_session": session.name,
        "terminal_user": session.terminal_user,
    }), key, ignore_permissions=True)
    entry = execute_command(command.name)
    from cfg_kanban.services.wip_bin_loads import bind_pending_consumption_loads
    bind_pending_consumption_loads(entry.name, [row.name for row in pending])
    record(
        "WIP Bin Material Consumption Prepared", card=cycle.kanban_card,
        cycle=cycle.name, execution=execution,
        qty=sum(row["qty"] for row in lines),
        reference_doctype="Stock Entry", reference_name=entry.name,
        operator=profile.employee, operator_session=session.name,
        terminal_user=session.terminal_user,
        notes=(f"Job Card {job.name}; {len(pending)} recorded bin use(s); "
               f"Operator confirmation: {confirmation}"),
    )
    if operation_cycle:
        record(
            "Operation Card WIP Bin Consumption Prepared",
            card=operation_cycle.kanban_card, cycle=operation_cycle.name,
            execution=frappe.db.get_value(
                "CFG Kanban Process Execution",
                {"kanban_cycle": operation_cycle.name, "job_card": job.name}, "name",
            ),
            qty=sum(row["qty"] for row in lines),
            reference_doctype="Stock Entry", reference_name=entry.name,
            operator=profile.employee, operator_session=session.name,
            terminal_user=session.terminal_user,
            notes=f"ERP material owner Cycle {cycle.name}; Job Card {job.name}",
        )
    return {"command": command.name, "stock_entry": entry.name,
            "docstatus": entry.docstatus, "duplicate": not created,
            "ready_bin_count": 0, "pending_bin_count": len(pending)}


@frappe.whitelist()
def prepare_material_consumption(cycle_name, lines, job_card=None, event_token=None,
                                 confirmation=None, operator_session_token=None,
                                 defer_submit_for_scanning=0, requesting_cycle=None):
    """Create native ERPNext consumption for actual Skip-WIP operation usage.

    Draft creation gives the scanner native ERP rows against which physical tag quantities
    can be reserved. Only ERPNext submission consumes stock and confirms genealogy.
    """
    cycle, master, work_order = _production_context(cycle_name)
    if work_order.docstatus != 1:
        frappe.throw("Submit the effective Work Order before consuming production materials")
    if _effective_mode(master, work_order) != "Skip WIP Transfer":
        frappe.throw(
            "Operation material consumption is available only when the Work Order uses "
            "Skip WIP Transfer"
        )

    work_order = frappe.get_doc("Work Order", work_order.name, for_update=True)
    execution = None
    operation = None
    workstation = None
    if not job_card:
        frappe.throw("Select the Job Card whose Material Runs are being settled")
    job = frappe.db.get_value(
        "Job Card", {"name": job_card, "work_order": work_order.name,
                     "docstatus": ["<", 2]},
        ["name", "operation", "workstation", "status", "docstatus"], as_dict=True,
    )
    if not job:
        frappe.throw("Job Card does not belong to the effective Work Order")
    if job.status != "Completed" or job.docstatus != 1:
        frappe.throw(
            f"Complete and submit Job Card {job.name} before its At Job Card End "
            "Material Runs are settled to ERPNext"
        )
    operation, workstation = job.operation, job.workstation
    execution = frappe.db.get_value(
        "CFG Kanban Process Execution",
        {"kanban_cycle": cycle.name, "job_card": job.name}, "name",
    )

    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=execution,
        operation=operation, workstation=workstation,
    )
    if event_token:
        previous_key = canonical_key("production-material-consumption", cycle.name, job_card, event_token)
        previous = frappe.db.get_value("CFG ERP Command", {"idempotency_key": previous_key}, "name")
        if previous:
            command = frappe.get_doc("CFG ERP Command", previous)
            saved = frappe.parse_json(command.request_payload or "{}")
            if (command.kanban_cycle != cycle.name or saved.get("work_order") != work_order.name
                    or saved.get("job_card") != job_card or saved.get("operator") != profile.employee
                    or command.operator_session != session.name
                    or saved.get("confirmation") != _validated_confirmation(confirmation)):
                frappe.throw("Retry must keep the original operator, Work Order, Job Card and confirmation")
            if command.status == "Completed" and command.target_document:
                entry = frappe.get_doc("Stock Entry", command.target_document)
                entry.check_permission("read")
                return {"command":command.name,"stock_entry":entry.name,"docstatus":entry.docstatus,
                        "duplicate":True,"tag_scan_required":True,"material_draws_adopted":0}

    # Ordinary Skip-WIP production consumes its inputs in the final Manufacture entry.
    # A separate Material Consumption entry exists only for scanner Material Runs whose
    # immutable execution policy explicitly settles at Job Card end.
    if not job_card:
        frappe.throw(
            "Skip-WIP Work Order material is consumed by the final Manufacture entry. "
            "A separate consumption entry is available only for Material Runs configured "
            "for At Job Card End settlement."
        )
    from cfg_kanban.services.operation_material_runs import (
        material_run_settlement_lines,
    )
    settlement_lines = material_run_settlement_lines(
        work_order.name, job_card, "At Job Card End"
    )
    if not settlement_lines:
        frappe.throw(
            f"Job Card {job_card} has no used, unbound Material Runs configured for "
            "At Job Card End settlement. Its remaining inputs belong in the final "
            "Manufacture entry."
        )

    operation_cycle = _validated_operation_requesting_cycle(
        requesting_cycle, cycle, work_order, job_card
    )
    profile, session = require_operator(
        operator_session_token, "material_transfer", execution=execution,
        operation=operation, workstation=workstation,
    )
    hidden_policy = get_hidden_item_policy()
    server_manage_restricted = bool(
        hidden_policy["items"] and not hidden_policy["can_view"]
    )
    normalized = _validated_confirmation_lines(settlement_lines, allow_empty=False)
    if lines is not None:
        _assert_reviewed_settlement(normalized, _validated_confirmation_lines(lines, allow_empty=False))
    if server_manage_restricted and any(
            row["item_code"] in hidden_policy["items"] for row in normalized):
        frappe.throw("Restricted production components are managed server-side")
    _validate_consumption_scope(
        work_order, normalized, hidden_policy["items"], job_card=job_card
    )
    confirmation = _validated_confirmation(confirmation)
    for row in normalized:
        _assert_warehouse_company(row["source_warehouse"], work_order.company)
    _assert_no_open_production_entry(
        cycle.name, work_order.name, "Material Consumption for Manufacture", job_card
    )

    required_tag_scan = _requires_input_tag_scan(normalized, work_order.company)
    # Consumption remains Draft until the operator has had a chance to scan the exact
    # physical quantity used. This is intentionally independent of WIP-transfer posting.
    submit = False
    identity = event_token or frappe.as_json(normalized)
    key = canonical_key(
        "production-material-consumption", cycle.name,
        job_card or work_order.name, identity,
    )
    command, created = insert_once(frappe.get_doc({
        "doctype": "CFG ERP Command",
        "command_type": "Create Production Material Consumption",
        "source_signal": cycle.signal,
        "kanban_cycle": cycle.name,
        "process_execution": execution,
        "status": "Pending",
        "target_doctype": "Stock Entry",
        "request_payload": frappe.as_json({
            "work_order": work_order.name,
            "job_card": job_card,
            "lines": normalized,
            "submit": submit,
            "operator": profile.employee,
            "confirmation": confirmation,
            "server_manage_restricted_items": server_manage_restricted,
        }),
        "requested_on": now_datetime(),
        "created_by_system": 1,
        "requested_by_operator": profile.employee,
        "operator_session": session.name,
        "terminal_user": session.terminal_user,
    }), key, ignore_permissions=True)
    entry = execute_command(command.name)
    from cfg_kanban.services.operation_material_runs import adopt_material_run_draws
    adopted = adopt_material_run_draws(
        entry.name,
        "At Job Card End",
        operator_session_token,
        cycle.kanban_card,
        job_card=job_card,
    )
    record(
        "Production Material Consumption Prepared", card=cycle.kanban_card,
        cycle=cycle.name, execution=execution,
        qty=sum(row["qty"] for row in normalized),
        reference_doctype="Stock Entry", reference_name=entry.name,
        operator=profile.employee, operator_session=session.name,
        terminal_user=session.terminal_user,
        notes=(f"Skip WIP Transfer; {'Submitted' if entry.docstatus == 1 else 'Draft'}; "
               f"Job Card {job_card or 'Work Order scope'}; "
               f"Operator confirmation: {confirmation}"),
    )
    if operation_cycle:
        record(
            "Operation Card Material Consumption Prepared",
            card=operation_cycle.kanban_card,
            cycle=operation_cycle.name,
            execution=frappe.db.get_value(
                "CFG Kanban Process Execution",
                {"kanban_cycle": operation_cycle.name, "job_card": job_card}, "name",
            ),
            qty=sum(row["qty"] for row in normalized),
            reference_doctype="Stock Entry", reference_name=entry.name,
            operator=profile.employee, operator_session=session.name,
            terminal_user=session.terminal_user,
            notes=f"ERP material owner Cycle {cycle.name}; Job Card {job_card}",
        )
    return {
        "command": command.name,
        "stock_entry": entry.name,
        "docstatus": entry.docstatus,
        "duplicate": not created,
        "tag_scan_required": required_tag_scan,
        "material_draws_adopted": adopted["adopted"],
    }


@frappe.whitelist()
def prepare_manufacture_receipt(cycle_name, output_qty, lines=None,
                                target_warehouse=None, batch_no=None, event_token=None,
                                confirmation=None, operator_session_token=None,
                                defer_submit_for_scanning=0, use_printed_expiry=0,
                                certificate_binding_verified=0):
    cycle, master, work_order = _production_context(cycle_name)
    if work_order.docstatus != 1:
        frappe.throw("Submit the effective Work Order before preparing Manufacture receipt")
    profile, session = require_operator(operator_session_token, "production_receipt")
    from cfg_kanban.services.output_declarations import receipt_plan,adopt,installed
    # The Work Order lock serializes declarations, receipt preparation and capacity.
    if installed():
        locked_order=frappe.db.sql("select * from `tabWork Order` where name=%s for update",work_order.name,as_dict=True)
        if not locked_order:frappe.throw("Work Order no longer exists")
        work_order.update(locked_order[0])
    qty = flt(output_qty)
    from cfg_kanban.services.production_completion import receipt_quantities
    completion_quantities = receipt_quantities(work_order, qty)
    output_declarations=receipt_plan(work_order,master,qty,profile)
    if cycle.get('certificate_bindings_json') and any(row.get('target_context') == 'Finished Stock Tag'
            for row in frappe.parse_json(cycle.certificate_bindings_json).get('rules', [])):
        from cfg_kanban.services.finished_certificate_data import receipt_review
        receipt_review(work_order, cycle, output_declarations, verified=bool(cint(certificate_binding_verified)))
    remaining = max(0, flt(work_order.qty) - flt(work_order.produced_qty))
    if qty <= 0 or qty > remaining + 0.000001:
        frappe.throw(f"Manufacture quantity must be greater than zero and not exceed {remaining}")
    incomplete = frappe.get_all(
        "Job Card", filters={"work_order": work_order.name, "docstatus": ["<", 2],
                             "status": ["!=", "Completed"]}, pluck="name",
    )
    if incomplete:
        frappe.throw("Complete the ERPNext Job Card(s) before receiving output: "
                     + ", ".join(incomplete))
    open_pre_receipt = frappe.get_all(
        "Stock Entry",
        filters={
            "work_order": work_order.name,
            "cfg_kanban_cycle": cycle.name,
            "docstatus": 0,
            "purpose": ["in", [
                "Material Transfer for Manufacture",
                "Material Consumption for Manufacture",
            ]],
        },
        pluck="name",
        order_by="creation asc",
    )
    if open_pre_receipt:
        frappe.throw(
            "Submit or abandon the earlier production Draft(s) before preparing the "
            "Manufacture receipt: " + ", ".join(open_pre_receipt)
        )
    from cfg_kanban.services.operation_material_runs import (
        material_run_settlement_context,
    )
    pending_run_settlement = material_run_settlement_context(work_order.name)
    job_end_pending = pending_run_settlement["At Job Card End"]
    if job_end_pending:
        frappe.throw(
            "Settle the Job Card-end Material Runs before preparing the Manufacture receipt: "
            + ", ".join(row.name for row in job_end_pending)
        )
    from cfg_kanban.services.wip_bin_loads import manufacture_receipt_wip_bin_readiness
    receipt_wip_readiness = manufacture_receipt_wip_bin_readiness(
        work_order.name, cycle.name
    )
    if not receipt_wip_readiness["ready"]:
        frappe.throw(receipt_wip_readiness["reason"])
    hidden_policy = get_hidden_item_policy()
    server_manage_restricted = bool(
        hidden_policy["items"] and not hidden_policy["can_view"]
    )
    normalized = _validated_confirmation_lines(lines or [], allow_empty=True)
    if server_manage_restricted and any(
            row["item_code"] in hidden_policy["items"] for row in normalized):
        frappe.throw("Restricted production components are managed server-side")
    confirmation = _validated_confirmation(confirmation)
    for row in normalized:
        _assert_warehouse_company(row["source_warehouse"], work_order.company)
    target = target_warehouse or master.destination_warehouse or work_order.fg_warehouse
    _assert_warehouse_company(target, work_order.company)
    batch_no = _validated_finished_batch(cycle, work_order, batch_no)
    binding_result = None
    if cycle.get("certificate_bindings_json"):
        from cfg_kanban.services.certificate_bindings import resolve
        binding_result = resolve(cycle, work_order.name, work_order.company,
                                 verified=bool(cint(certificate_binding_verified)))
        if binding_result and binding_result["batch_values"] and not batch_no:
            frappe.throw("Scan or enter an explicit Finished Batch for the configured certificate bindings")
    printed_expiry, printed_evidence = None, []
    use_printed_expiry = cint(use_printed_expiry)
    if use_printed_expiry:
        if not cint(frappe.db.get_value("Item",work_order.production_item,"has_batch_no")):
            frappe.throw("Use printed expiry requires ERPNext Batch tracking on the finished Item")
        if not batch_no:
            frappe.throw("Scan or enter a Finished Batch before selecting printed expiry")
        from cfg_kanban.services.manufacture_expiry import selected_manufacture_printed_expiry
        printed_expiry, printed_evidence = selected_manufacture_printed_expiry(work_order.name,work_order.company)
    _assert_no_open_production_entry(
        cycle.name, work_order.name, "Manufacture"
    )
    receipt_draws = pending_run_settlement["At Work Order Manufacture Receipt"]
    # Material Run scans must be adopted into the Draft Material Trace before ERPNext
    # submission. Even an auto-submit Master therefore pauses at Draft when such evidence
    # exists; the ordinary Submit Materials scanner action remains the posting authority.
    submit = (master.get("manufacture_posting_mode") == "Submit on Operator Confirmation"
              and not cint(defer_submit_for_scanning) and not receipt_draws and not output_declarations
              and not binding_result)
    identity = event_token or f"{qty}:{target}:{batch_no or ''}:{use_printed_expiry}:{printed_expiry or ''}:{frappe.as_json(normalized)}"
    key = canonical_key("production-manufacture-receipt", cycle.name, identity)
    command, created = insert_once(frappe.get_doc({
        "doctype": "CFG ERP Command",
        "command_type": "Create Production Manufacture Receipt",
        "source_signal": cycle.signal,
        "kanban_cycle": cycle.name,
        "status": "Pending",
        "target_doctype": "Stock Entry",
        "request_payload": frappe.as_json({
            "work_order": work_order.name,
            "output_qty": qty,
            "completion_quantities": completion_quantities,
            "use_printed_expiry": use_printed_expiry,
            "printed_expiry": printed_expiry,
            "printed_expiry_evidence": printed_evidence,
            "certificate_binding_verified": bool(cint(certificate_binding_verified)),
            "certificate_binding_result": binding_result,
            "target_warehouse": target,
            "batch_no": batch_no,
            "lines": normalized,
            "submit": submit,
            "operator": profile.employee,
            "confirmation": confirmation,
            "server_manage_restricted_items": server_manage_restricted,
        }),
        "requested_on": now_datetime(),
        "created_by_system": 1,
        "requested_by_operator": profile.employee,
        "operator_session": session.name,
        "terminal_user": session.terminal_user,
    }), key, ignore_permissions=True)
    entry = execute_command(command.name)
    from cfg_kanban.services.operation_material_runs import adopt_material_run_draws
    adopted = adopt_material_run_draws(
        entry.name,
        "At Work Order Manufacture Receipt",
        operator_session_token,
        cycle.kanban_card,
    )
    declarations_adopted=adopt(entry.name,output_declarations,operator_session_token,cycle.kanban_card)
    record("Production Manufacture Receipt Prepared", card=cycle.kanban_card,
           cycle=cycle.name, qty=qty, reference_doctype="Stock Entry",
           reference_name=entry.name, operator=profile.employee,
           operator_session=session.name, terminal_user=session.terminal_user,
           notes=(f"Target {target}; {'Submitted' if entry.docstatus == 1 else 'Draft'}; "
                  f"Operator confirmation: {confirmation}"))
    return {"command": command.name, "stock_entry": entry.name,
            "docstatus": entry.docstatus, "duplicate": not created,
            "material_draws_adopted": adopted["adopted"],"output_declarations_adopted":declarations_adopted}


@frappe.whitelist()
def discard_premature_manufacture_draft(stock_entry, reason,
                                        operator_session_token=None):
    """Discard only a clean, Kanban-created Manufacture draft blocked by WIP bins.

    The Stock Entry never posted stock. Its command and event remain as audit evidence, while
    the operator can complete WIP-bin consumption and create a fresh ERPNext-mapped receipt.
    """
    explanation = (reason or "").strip()
    if not explanation:
        frappe.throw("A discard reason is required")
    frappe.db.sql(
        "select name from `tabStock Entry` where name=%s for update", stock_entry
    )
    entry = frappe.get_doc("Stock Entry", stock_entry)
    if (entry.docstatus != 0 or entry.purpose != "Manufacture"
            or not entry.get("cfg_kanban_controlled")
            or not entry.get("cfg_kanban_cycle")):
        frappe.throw("Only a Kanban-controlled Draft Manufacture entry can be discarded here")
    cycle = frappe.get_doc("CFG Kanban Cycle", entry.cfg_kanban_cycle)
    if cycle.work_order != entry.work_order:
        frappe.throw("Manufacture draft does not match its Kanban Cycle Work Order")
    profile, session = require_operator(operator_session_token, "production_receipt")
    from cfg_kanban.services.wip_bin_loads import manufacture_receipt_wip_bin_readiness
    readiness = manufacture_receipt_wip_bin_readiness(
        entry.work_order, entry.cfg_kanban_cycle
    )
    if readiness["ready"]:
        frappe.throw(
            "This Manufacture draft is no longer blocked by an active WIP Bin; review it "
            "instead of discarding it through premature-draft recovery"
        )
    trace = frappe.db.get_value(
        "CFG Kanban Material Trace", {"stock_entry": entry.name}, ["name", "status"],
        as_dict=True,
    )
    if trace:
        frappe.throw(
            f"Material Trace {trace.name} is already attached. Discard its Draft trace first, "
            "then discard this premature Manufacture draft."
        )
    command_names = frappe.get_all(
        "CFG ERP Command",
        filters={"target_doctype": "Stock Entry", "target_document": entry.name},
        pluck="name",
    )
    for command_name in command_names:
        frappe.db.set_value("CFG ERP Command", command_name, {
            "status": "Cancelled",
            "target_document": None,
            "last_error": f"Premature Draft {entry.name} discarded: {explanation}",
        }, update_modified=False)
    entry_name = entry.name
    audit_reference = command_names[0] if command_names else None
    _detach_discarded_stock_entry_events(
        entry_name, explanation, audit_reference=audit_reference
    )
    frappe.delete_doc("Stock Entry", entry_name, ignore_permissions=True)
    record(
        "Premature Manufacture Draft Discarded", card=cycle.kanban_card,
        cycle=cycle.name,
        reference_doctype="CFG ERP Command" if audit_reference else None,
        reference_name=audit_reference,
        operator=profile.employee, operator_session=session.name,
        terminal_user=session.terminal_user,
        notes=(f"Discarded Draft Stock Entry {entry_name}; blocked by active WIP Bin "
               f"material; {explanation}"),
    )
    return {"discarded_stock_entry": entry_name, "cycle": cycle.name}


def _detach_discarded_stock_entry_events(stock_entry, reason, audit_reference=None):
    """Preserve immutable Events without leaving a Dynamic Link to a deleted ERP draft."""
    events = frappe.get_all(
        "CFG Kanban Event",
        filters={"reference_doctype": "Stock Entry", "reference_name": stock_entry},
        fields=["name", "notes"],
    )
    suffix = f"Discarded Draft Stock Entry reference: {stock_entry}. Reason: {reason}"
    for event in events:
        notes = cstr(event.notes).strip()
        if suffix not in notes:
            notes = f"{notes}\n{suffix}".strip()
        frappe.db.set_value("CFG Kanban Event", event.name, {
            "reference_doctype": "CFG ERP Command" if audit_reference else None,
            "reference_name": audit_reference,
            "notes": notes,
        }, update_modified=False)


def _validated_finished_batch(cycle, work_order, batch_no):
    """Accept an existing/new operator Batch, or leave ERPNext to generate one."""
    requested = cstr(batch_no).strip()
    planned = cstr(cycle.get("batch_no")).strip()
    if planned:
        if requested and requested != planned:
            frappe.throw(
                f"Finished Batch must use the Cycle planned Batch {planned}"
            )
        return planned
    if not requested:
        # A blank value is intentional. ERPNext may create the Batch during submission
        # according to the finished Item's native Batch settings.
        return None

    item = frappe.db.get_value(
        "Item", work_order.production_item, ["has_batch_no"], as_dict=True
    )
    if not item or not cint(item.has_batch_no):
        frappe.throw(
            f"Finished Item {work_order.production_item} is not Batch-controlled; "
            "leave Finished Batch blank"
        )
    existing = (
        frappe.db.get_value("Batch", requested, ["name", "item"], as_dict=True)
        or frappe.db.get_value(
            "Batch", {"batch_id": requested}, ["name", "item"], as_dict=True
        )
    )
    if existing and existing.item != work_order.production_item:
        frappe.throw(
            f"Batch {requested} belongs to a different Item and cannot receive "
            f"{work_order.production_item}"
        )
    return existing.name if existing else requested


@frappe.whitelist()
def submit_production_stock_entry(stock_entry, event_token=None,
                                  operator_session_token=None):
    entry = frappe.get_doc("Stock Entry", stock_entry)
    cycle_name = entry.get("cfg_kanban_cycle")
    if not cycle_name:
        frappe.throw("Stock Entry is not controlled by a CFG Kanban production Cycle")
    cycle, _master, work_order = _production_context(cycle_name)
    wip_return_load = entry.get("cfg_wip_bin_return_load")
    if entry.docstatus != 0 or (
            entry.work_order != work_order.name and not wip_return_load):
        frappe.throw("Only a Draft Stock Entry for the effective Work Order can be submitted")
    if wip_return_load:
        return_context = frappe.db.get_value(
            "CFG Kanban WIP Bin Load", wip_return_load,
            ["kanban_cycle", "work_order", "status"], as_dict=True,
        )
        if (not return_context or return_context.kanban_cycle != cycle.name
                or return_context.work_order != work_order.name
                or return_context.status != "Return Draft"):
            frappe.throw("Unused-material return does not match the active WIP Bin load")
    elif entry.purpose == "Material Consumption for Manufacture":
        required_operation_qty = (
            flt(entry.get("fg_completed_qty")) + flt(work_order.produced_qty)
        )
        owning_job_card = entry.get("cfg_kanban_job_card")
        if not owning_job_card and not entry.get("cfg_loose_wip_consolidated"):
            frappe.throw(
                "Operation-owned WIP-bin consumption is missing its audited Job Card"
            )
        if owning_job_card:
            operation_readiness = operation_consumption_submission_readiness(
                work_order.name, owning_job_card, required_qty=required_operation_qty
            )
            if not operation_readiness["ready"]:
                frappe.throw(operation_readiness["reason"])
        else:
            route_readiness = erp_consumption_submission_readiness(
                work_order.name, required_qty=required_operation_qty
            )
            if not route_readiness["ready"]:
                frappe.throw(route_readiness["reason"])
        from cfg_kanban.services.wip_bin_loads import finalize_wip_bin_consumption_entry
        entry = finalize_wip_bin_consumption_entry(entry.name)
    action = ("material_transfer" if entry.purpose in (
        "Material Transfer", "Material Transfer for Manufacture",
        "Material Consumption for Manufacture",
    ) else "production_receipt")
    profile, session = require_operator(operator_session_token, action)
    from cfg_kanban.services.output_declarations import authorize_posting
    authorize_posting(entry,profile,session)
    if entry.purpose == "Manufacture":
        from cfg_kanban.services.production_trace import _lock_stock_entry
        _lock_stock_entry(entry.name)
        entry.reload()
        if entry.docstatus != 0:
            frappe.throw("The Manufacture Draft changed; reload it before submission")
        from cfg_kanban.services.material_run_receipts import reconcile_manufacture_material_runs
        if reconcile_manufacture_material_runs(entry):
            entry.save(ignore_permissions=False)
    key = canonical_key("submit-production-stock-entry", entry.name,
                        event_token or entry.modified)
    command, created = insert_once(frappe.get_doc({
        "doctype": "CFG ERP Command",
        "command_type": "Submit Production Stock Entry",
        "source_signal": cycle.signal,
        "kanban_cycle": cycle.name,
        "status": "Pending",
        "target_doctype": "Stock Entry",
        "target_document": entry.name,
        "request_payload": frappe.as_json({"stock_entry": entry.name}),
        "requested_on": now_datetime(),
        "created_by_system": 1,
        "requested_by_operator": profile.employee,
        "operator_session": session.name,
        "terminal_user": session.terminal_user,
    }), key, ignore_permissions=True)
    result = execute_command(command.name)
    record("Production Stock Entry Submitted", card=cycle.kanban_card,
           cycle=cycle.name, reference_doctype="Stock Entry", reference_name=result.name,
           operator=profile.employee, operator_session=session.name,
           terminal_user=session.terminal_user, notes=entry.purpose)
    return {"command": command.name, "stock_entry": result.name,
            "docstatus": result.docstatus, "duplicate": not created}


def operation_consumption_submission_readiness(work_order_name, job_card,
                                               required_qty=None):
    """Return whether one operation may post its own controlled material consumption.

    Downstream operations are deliberately outside this decision. The owning Job Card must be
    submitted and complete for the Stock Entry's production quantity; its WIP-bin consumption
    can then post before the next operation begins.
    """
    work_order = frappe.get_doc("Work Order", work_order_name)
    job = frappe.db.get_value(
        "Job Card",
        {"name": job_card, "work_order": work_order_name, "docstatus": ["<", 2]},
        ["name", "status", "docstatus", "for_quantity", "total_completed_qty", "process_loss_qty"],
        as_dict=True,
    )
    if not job:
        return {
            "ready": False,
            "reason": f"Job Card {job_card} does not belong to Work Order {work_order_name}",
            "job_card": job_card,
            "required_qty": flt(required_qty),
        }
    target_qty = flt(required_qty) or flt(job.for_quantity) or flt(work_order.qty)
    completed_qty = flt(job.total_completed_qty)
    from cfg_kanban.services.production_completion import job_balance
    completion = job_balance(job)
    completed_basis = completed_qty + (completion["loss_qty"] if completion["ready"] else 0)
    ready = bool(
        job.docstatus == 1
        and job.status == "Completed"
        and completed_basis + 0.000001 >= target_qty
        and (completion["loss_qty"] <= 0.000001 or completion["ready"])
    )
    reason = None
    if not ready:
        reason = (
            f"Complete owning Job Card {job.name} for {target_qty} before posting this "
            f"operation's WIP-bin consumption. Current ERP status: {job.status}; "
            f"good quantity: {completed_qty}; verified loss: {completion['loss_qty'] if completion['ready'] else 0}. Downstream operations are not required."
        )
    return {
        "ready": ready,
        "reason": reason,
        "job_card": job.name,
        "required_qty": target_qty,
        "completed_qty": completed_qty,
    }


def erp_consumption_submission_readiness(work_order_name, jobs=None, required_qty=None):
    """Return when ERPNext can accept Work Order material consumption.

    ERPNext validates a Material Consumption for Manufacture entry against every operation in the
    Work Order. CFG Kanban may record one operation's physical WIP-bin use earlier, but it must not
    offer or attempt ERP submission until all active Job Cards are completed.
    """
    work_order = frappe.get_doc("Work Order", work_order_name)
    if jobs is None:
        jobs = frappe.get_all(
            "Job Card",
            filters={"work_order": work_order_name, "docstatus": ["<", 2]},
            fields=["name", "operation", "status", "docstatus", "total_completed_qty"],
            order_by="creation asc",
            limit_page_length=0,
        )
    incomplete = [row["name"] for row in jobs if row["status"] != "Completed"]
    target_qty = flt(required_qty) or flt(work_order.qty)
    jobs_by_operation = {}
    for job in jobs:
        jobs_by_operation.setdefault(job.get("operation") or "", []).append(job["name"])
    operation_gaps = []
    loss_verified = False
    loss_reason = None
    if not incomplete and any(flt(row.get("process_loss_qty")) > 0.000001 for row in work_order.get("operations") or []):
        from cfg_kanban.services.production_completion import order_balance
        try:
            loss_verified = order_balance(work_order)["enabled"]
        except frappe.ValidationError as error:
            loss_reason = str(error)
    for row in work_order.get("operations") or []:
        completed_qty = flt(row.get("completed_qty")) + (flt(row.get("process_loss_qty")) if loss_verified else 0)
        if completed_qty + 0.000001 >= target_qty:
            continue
        operation_gaps.append({
            "row": row.idx,
            "operation": row.operation,
            "completed_qty": completed_qty,
            "required_qty": target_qty,
            "job_cards": jobs_by_operation.get(row.operation or "", []),
        })
    ready = bool(jobs) and not incomplete and not operation_gaps and not loss_reason
    reason = None
    if loss_reason:
        reason = loss_reason
    elif not jobs:
        reason = (
            f"ERP consumption for Work Order {work_order_name} is waiting for its Job Cards."
        )
    elif incomplete:
        reason = (
            "Operation use is recorded, but ERPNext cannot submit Material Consumption for "
            f"Manufacture until every Work Order operation is complete. Waiting for: "
            + ", ".join(incomplete)
        )
    elif operation_gaps:
        details = []
        for gap in operation_gaps:
            job_note = (
                " via " + ", ".join(gap["job_cards"])
                if gap["job_cards"] else ""
            )
            details.append(
                f"row {gap['row']} {gap['operation']} "
                f"{gap['completed_qty']}/{gap['required_qty']}{job_note}"
            )
        reason = (
            "Operation use is recorded, but ERPNext Work Order operation quantities are not "
            "ready for Material Consumption for Manufacture: " + "; ".join(details)
        )
    return {
        "ready": ready, "reason": reason,
        "incomplete_job_cards": incomplete, "operation_gaps": operation_gaps,
        "required_qty": target_qty,
    }


def _production_context(cycle_name):
    cycle = frappe.get_doc("CFG Kanban Cycle", cycle_name)
    master = frappe.get_doc("CFG Kanban Master", cycle.kanban_master)
    if master.control_type != "Production" or not cycle.work_order:
        frappe.throw("Cycle does not have an effective Production Work Order")
    work_order = frappe.get_doc("Work Order", cycle.work_order)
    if work_order.get("cfg_kanban_cycle") != cycle.name:
        frappe.throw("Effective Work Order is not linked back to this Kanban Cycle")
    return cycle, master, work_order


def _validated_operation_requesting_cycle(requesting_cycle, owner_cycle, work_order,
                                           job_card):
    if not requesting_cycle or requesting_cycle == owner_cycle.name:
        return None
    if not job_card:
        frappe.throw("An operation Card can request only its selected Job Card materials")
    cycle = frappe.get_doc("CFG Kanban Cycle", requesting_cycle)
    if (not cycle.runtime_allocation or cycle.work_order != work_order.name
            or cycle.selected_job_card != job_card):
        frappe.throw("Operation Card Cycle does not control this Work Order / Job Card")
    if frappe.db.get_value("Job Card", job_card, "work_order") != work_order.name:
        frappe.throw("Selected Job Card does not belong to the effective Work Order")
    return cycle


def _effective_mode(_master, work_order):
    # The released Work Order is the immutable execution truth. A later Master edit must not
    # reinterpret an active Cycle's already-created material path.
    if work_order.skip_transfer:
        return "Skip WIP Transfer"
    return ("Transfer to WIP by Job Card"
            if work_order.transfer_material_against == "Job Card"
            else "Transfer to WIP by Work Order")


def job_card_material_readiness(job_card_name):
    """Return whether ERP material transfer prerequisites allow this Job Card to start."""
    job = frappe.db.get_value(
        "Job Card", job_card_name, ["name", "work_order"], as_dict=True
    )
    if not job:
        return {"ready": False, "reason": "ERPNext Job Card was not found", "pending_qty": 0}
    work_order = frappe.db.get_value(
        "Work Order", job.work_order,
        ["skip_transfer", "transfer_material_against"], as_dict=True,
    )
    if not work_order:
        return {"ready": False, "reason": "ERPNext Work Order was not found", "pending_qty": 0}
    if work_order.skip_transfer:
        return {"ready": True, "reason": None, "pending_qty": 0}
    if work_order.transfer_material_against == "Job Card":
        material_rows = frappe.get_all(
            "Job Card Item", filters={"parent": job.name},
            fields=["item_code", "source_warehouse", "required_qty", "transferred_qty"],
            order_by="idx asc", limit_page_length=0,
        )
        incremental_items = _incremental_loose_wip_items(job.work_order, job.name)
        blocking_pending = 0
        incremental_pending = 0
        incremental_without_stock = []
        for row in material_rows:
            row_pending = max(
                flt(row.required_qty) - flt(row.transferred_qty), 0
            )
            if row_pending <= 0.000001:
                continue
            if row.item_code not in incremental_items:
                blocking_pending += row_pending
                continue
            incremental_pending += row_pending
            if _available_incremental_loose_wip(job.name, row.item_code) <= 0.000001:
                incremental_without_stock.append(row.item_code)
        if incremental_without_stock:
            items = ", ".join(sorted(set(incremental_without_stock)))
            return {
                "ready": False,
                "reason": (
                    "Load a positive quantity into an authorized Loose WIP Bin before "
                    f"starting Job Card {job.name}. Awaiting: {items}. The full Job Card "
                    "quantity is not required for incremental rows."
                ),
                "pending_qty": blocking_pending + incremental_pending,
                "incremental_pending_qty": incremental_pending,
            }
        pending = blocking_pending
        reason = (f"Prepare and submit the operation materials for Job Card {job.name} "
                  f"before starting it. Pending transfer quantity: {pending}")
        return {
            "ready": pending <= 0.000001,
            "reason": reason,
            "pending_qty": pending,
            "incremental_pending_qty": incremental_pending,
        }
    pending = flt(frappe.db.sql("""
        select coalesce(sum(greatest(required_qty - coalesce(transferred_qty, 0), 0)), 0)
        from `tabWork Order Item` where parent=%s
    """, job.work_order)[0][0])
    reason = (f"Submit the Work Order material transfer before starting Job Card {job.name}. "
              f"Pending transfer quantity: {pending}")
    return {"ready": pending <= 0.000001, "reason": reason, "pending_qty": pending}


def _incremental_loose_wip_items(work_order_name, job_card_name):
    """Return Job Card Items explicitly approved for incremental Loose WIP release."""
    context = frappe.db.get_value(
        "Work Order", work_order_name, ["cfg_kanban_cycle"], as_dict=True
    )
    if not context or not context.cfg_kanban_cycle:
        return set()
    owner = frappe.db.get_value(
        "CFG Kanban Cycle", context.cfg_kanban_cycle, ["kanban_master"], as_dict=True
    )
    job = frappe.db.get_value("Job Card", job_card_name, ["operation"], as_dict=True)
    if not owner or not job:
        return set()
    return set(frappe.get_all(
        "CFG Kanban Material Flow Rule",
        filters={
            "parent": owner.kanban_master,
            "parenttype": "CFG Kanban Master",
            "operation": job.operation,
            "wip_presentation_method": "Loose Multi-Item WIP Bin",
            "loose_wip_release_policy": "Incremental by Operation Cycle",
        },
        pluck="item_code", limit_page_length=0,
    ))


def incremental_loose_wip_items(work_order_name, job_card_name):
    """Public policy lookup used by operation-cycle readiness and closure controls."""
    return _incremental_loose_wip_items(work_order_name, job_card_name)


def per_cycle_loose_wip_usage_items(work_order_name, job_card_name):
    """Return incremental Loose WIP Items that require use evidence on every card Cycle."""
    context = frappe.db.get_value(
        "Work Order", work_order_name, ["cfg_kanban_cycle"], as_dict=True
    )
    if not context or not context.cfg_kanban_cycle:
        return set()
    owner = frappe.db.get_value(
        "CFG Kanban Cycle", context.cfg_kanban_cycle, ["kanban_master"], as_dict=True
    )
    job = frappe.db.get_value("Job Card", job_card_name, ["operation"], as_dict=True)
    if not owner or not job:
        return set()
    rows = frappe.get_all(
        "CFG Kanban Material Flow Rule",
        filters={
            "parent": owner.kanban_master,
            "parenttype": "CFG Kanban Master",
            "operation": job.operation,
            "wip_presentation_method": "Loose Multi-Item WIP Bin",
            "loose_wip_release_policy": "Incremental by Operation Cycle",
        },
        fields=["item_code", "loose_wip_usage_timing"], limit_page_length=0,
    )
    return {
        row.item_code for row in rows
        if (row.loose_wip_usage_timing or "Every Operation Cycle")
            == "Every Operation Cycle"
    }


def _available_incremental_loose_wip(job_card_name, item_code):
    """Return physical Loose WIP already transferred but not yet reported as used."""
    loads = frappe.get_all(
        "CFG Kanban WIP Bin Load",
        filters={
            "job_card": job_card_name,
            "item_code": item_code,
            "bin_mode": "Loose Multi-Item",
            "status": ["in", ["Ready", "In Use"]],
        },
        fields=["name", "actual_qty"], limit_page_length=0,
    )
    available = 0
    for load in loads:
        reported = flt(frappe.db.sql(
            """
            select coalesce(sum(qty), 0)
              from `tabCFG Kanban Loose WIP Usage`
             where wip_bin_load=%s
               and status in ('Recorded', 'Consumption Draft', 'Posted')
            """,
            load.name,
        )[0][0])
        available += max(flt(load.actual_qty) - reported, 0)
    return available


def _work_order_material_row(row, wip_warehouse, mode, resolved_return_qty=0):
    consumed = flt(row.consumed_qty)
    accounted = consumed if mode == "Skip WIP Transfer" else flt(row.transferred_qty)
    pending = max(0, flt(row.required_qty) - accounted)
    source = row.source_warehouse
    available = _balance(row.item_code, source)
    wip_available = _balance(row.item_code, wip_warehouse)
    resolved_return = flt(resolved_return_qty)
    manufacture_pending = max(0, flt(row.required_qty) - consumed - resolved_return)
    if mode == "Skip WIP Transfer" or pending > 0.000001:
        shortage = max(0, pending - available)
    else:
        shortage = max(0, manufacture_pending - wip_available)
    return {
        "item_code": row.item_code,
        "item_name": row.item_name,
        "operation": row.operation,
        "source_warehouse": source,
        "wip_warehouse": wip_warehouse,
        "stock_uom": row.stock_uom,
        "required_qty": flt(row.required_qty),
        "transferred_qty": flt(row.transferred_qty),
        "consumed_qty": consumed,
        "resolved_wip_return_qty": resolved_return,
        "pending_qty": pending,
        "available_qty": available,
        "wip_available_qty": wip_available,
        "manufacture_pending_qty": manufacture_pending,
        "shortage_qty": shortage,
    }


def _resolved_wip_bin_return_quantities(cycle_name, work_order):
    """Return submitted unused WIP quantities accepted as production variance.

    A positive unused balance becomes authoritative only after its native Material
    Transfer back to the source Warehouse is submitted and the load reaches Consumed.
    """
    totals = {}
    loads = frappe.get_all(
        "CFG Kanban WIP Bin Load",
        filters={
            "kanban_cycle": cycle_name,
            "work_order": work_order,
            "status": "Consumed",
            "return_qty": [">", 0],
        },
        fields=[
            "item_code", "operation", "source_warehouse", "return_qty",
            "return_stock_entry",
        ],
    )
    for load in loads:
        if not load.return_stock_entry:
            continue
        if cint(frappe.db.get_value("Stock Entry", load.return_stock_entry, "docstatus")) != 1:
            continue
        key = (load.item_code, load.operation or "", load.source_warehouse or "")
        totals[key] = totals.get(key, 0) + flt(load.return_qty)
    return totals


def _job_material_row(row, wip_warehouse, mode=None, consumed_qty=0):
    consumed = flt(consumed_qty)
    accounted = consumed if mode == "Skip WIP Transfer" else flt(row.transferred_qty)
    pending = max(0, flt(row.required_qty) - accounted)
    available = _balance(row.item_code, row.source_warehouse)
    return {
        "item_code": row.item_code,
        "source_warehouse": row.source_warehouse,
        "wip_warehouse": wip_warehouse,
        "stock_uom": row.uom,
        "required_qty": flt(row.required_qty),
        "transferred_qty": flt(row.transferred_qty),
        "consumed_qty": consumed,
        "pending_qty": pending,
        "available_qty": available,
        "shortage_qty": max(0, pending - available),
    }


def _balance(item_code, warehouse):
    return flt(get_stock_balance(item_code, warehouse)) if warehouse else 0


def _has_pending_restricted_material(work_order, restricted_items, job_card=None):
    if not restricted_items:
        return False
    rows = (frappe.get_doc("Job Card", job_card).items
            if job_card else work_order.required_items)
    consumed = (_job_consumed_quantities(job_card)
                if job_card and work_order.skip_transfer else {})
    return any(
        row.item_code in restricted_items
        and flt(row.required_qty) - (
            flt(consumed.get((row.item_code, row.source_warehouse), 0))
            if work_order.skip_transfer else flt(row.transferred_qty)
        ) > 0.000001
        for row in rows
    )


def _job_consumed_quantities(job_card):
    if not job_card:
        return {}
    rows = frappe.db.sql("""
        select sed.item_code, sed.s_warehouse,
               coalesce(sum(coalesce(nullif(sed.transfer_qty, 0),
                                     sed.qty * coalesce(sed.conversion_factor, 1))), 0)
                   as consumed_qty
        from `tabStock Entry Detail` sed
        inner join `tabStock Entry` se on se.name = sed.parent
        where se.docstatus = 1
          and se.purpose = 'Material Consumption for Manufacture'
          and coalesce(nullif(se.cfg_kanban_job_card, ''), se.job_card) = %s
          and sed.s_warehouse is not null
        group by sed.item_code, sed.s_warehouse
    """, job_card, as_dict=True)
    return {
        (row.item_code, row.s_warehouse): flt(row.consumed_qty)
        for row in rows
    }


def _validate_consumption_scope(work_order, normalized, restricted_items, job_card=None):
    source_rows = (
        frappe.get_doc("Job Card", job_card).items
        if job_card and work_order.transfer_material_against == "Job Card"
        else work_order.required_items
    )
    allowed = {(row.item_code, row.source_warehouse) for row in source_rows}
    if work_order.skip_transfer and job_card:
        from cfg_kanban.services.operation_material_runs import material_run_settlement_context
        from cfg_kanban.services.material_source_recovery import validate_settlement_draws
        draws = material_run_settlement_context(work_order.name, job_card)['At Job Card End']
        validate_settlement_draws(work_order, draws)
        allowed |= {(draw.item_code, draw.source_warehouse) for draw in draws}
    invalid = [
        f"{row['item_code']} / {row['source_warehouse']}"
        for row in normalized
        if (row["item_code"], row["source_warehouse"]) not in allowed
    ]
    if invalid:
        frappe.throw(
            "Material is outside the selected Job Card / Work Order scope: "
            + ", ".join(invalid)
        )
    if not normalized and not any(
            row.item_code in restricted_items for row in source_rows):
        frappe.throw("At least one positive material quantity is required")


def _requires_input_tag_scan(lines, company):
    if not lines:
        return False
    from cfg_kanban.services.trace_policy import effective_trace_policy

    return any(
        effective_trace_policy(row["item_code"], company).production_input_tag_policy
        == "Required Physical Tag"
        for row in lines
    )


def _assert_reviewed_settlement(expected, submitted):
    def totals(rows):
        result = {}
        for row in rows:
            key = (row['item_code'], row['source_warehouse'])
            result[key] = result.get(key, 0) + row['qty']
        return result
    actual, reviewed = totals(expected), totals(submitted)
    if set(actual) != set(reviewed) or any(abs(actual[key]-reviewed[key]) > 0.000001 for key in actual):
        frappe.throw('Material Run use or source changed after review. Reopen Settle Material Runs and verify its exact quantities and warehouses before confirming.')


def _validated_confirmation_lines(lines, allow_empty=False):
    values = frappe.parse_json(lines) if isinstance(lines, str) else (lines or [])
    result = []
    for row in values:
        qty = flt(row.get("qty"))
        import math
        if not math.isfinite(qty):
            frappe.throw("Confirmed material quantity must be finite")
        if qty < 0:
            frappe.throw("Confirmed material quantity cannot be negative")
        if not qty:
            continue
        if not row.get("item_code") or not row.get("source_warehouse"):
            frappe.throw("Every confirmed material row needs Item and Source Warehouse")
        result.append({
            "item_code": row.get("item_code"),
            "source_warehouse": row.get("source_warehouse"),
            "qty": qty,
        })
    if not result and not allow_empty:
        frappe.throw("At least one positive material quantity is required")
    return result


def _validated_confirmation(value):
    confirmation = (value or "").strip()
    if not confirmation:
        frappe.throw("Operator Confirmation / Notes is required")
    return confirmation[:500]


def _assert_no_open_production_entry(cycle_name, work_order, purpose, job_card=None):
    filters = {
        "cfg_kanban_cycle": cycle_name,
        "work_order": work_order,
        "purpose": purpose,
        "docstatus": 0,
    }
    if job_card:
        filters[
            "cfg_kanban_job_card"
            if purpose == "Material Consumption for Manufacture"
            else "job_card"
        ] = job_card
    if purpose == "Material Consumption for Manufacture":
        filters.pop("cfg_kanban_cycle", None)
    existing = frappe.db.get_value("Stock Entry", filters, "name")
    if existing:
        scope = f" for Job Card {job_card}" if job_card else ""
        frappe.throw(
            f"Draft {purpose} {existing} already exists{scope}. Review, submit, or cancel "
            "that draft before preparing another entry."
        )


def _assert_warehouse_company(warehouse, company):
    details = frappe.db.get_value("Warehouse", warehouse,
                                  ["company", "is_group", "disabled"], as_dict=True)
    if not details or details.company != company or details.is_group or details.disabled:
        frappe.throw(f"Warehouse {warehouse} is not an enabled stock Warehouse for {company}")
