import frappe
from frappe.utils import flt, now_datetime

from cfg_kanban.services.cycle_allocation import calculate_cycle_allocation
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key, insert_once
from cfg_kanban.services.operation_summary import ensure_summary, recalculate
from cfg_kanban.services.operation_material_runs import build_material_run_rule_snapshot
from cfg_kanban.services.state_machine import transition_card


TERMINAL_ALLOCATION_STATUSES = ("Completed", "Cancelled")


def preview(card_name, job_card_name=None):
    card = frappe.get_doc("CFG Kanban Card", card_name)
    _validate_runtime_card(card)
    master = frappe.get_doc("CFG Kanban Master", card.kanban_master)
    profile = _profile(master, card.operation)
    candidates = _eligible_candidates(card, master, profile)
    if not candidates:
        frappe.throw("No eligible open Job Card has remaining demand and available input")
    recommended = candidates[0]
    candidate = next((row for row in candidates if row.name == job_card_name), None) if job_card_name else recommended
    if not candidate:
        frappe.throw("The selected Job Card is no longer eligible for this Kanban Card")
    plan = calculate_cycle_allocation(card.kanban_qty, candidate.remaining_qty,
                                      candidate.available_input_qty)
    if plan.effective_qty <= 0:
        frappe.throw("The selected Job Card currently has no allocatable quantity")
    result = {
        "card": card.name, "card_number": card.card_number, "card_type": card.card_type,
        "item_code": card.item_code,
        "nominal_qty": plan.nominal_qty, "work_order": candidate.work_order,
        "work_order_status": candidate.work_order_status, "job_card": candidate.name,
        "job_card_status": candidate.status, "operation": candidate.operation,
        "workstation": candidate.workstation, "remaining_job_card_qty": plan.remaining_demand_qty,
        "available_input_qty": plan.available_input_qty, "effective_cycle_qty": plan.effective_qty,
        "short_cycle": bool(plan.short_reason), "short_cycle_reason": plan.short_reason,
        "recommended_job_card": recommended.name,
        "is_recommended": candidate.name == recommended.name,
        "selection_basis": recommended.get("selection_basis"),
        "selection_rank": candidate.get("selection_rank"),
        "dispatch_queue": candidate.get("dispatch_queue"),
        "queue_position": candidate.get("queue_position"),
        "sequence_source": candidate.get("sequence_source"),
        "expedite": bool(candidate.get("expedite")),
    }
    if not job_card_name:
        result["candidates"] = [_candidate_option(card, row) for row in candidates]
    return result


def allocate(card_name, job_card_name, confirmation, override_reason=None):
    if not (confirmation or "").strip():
        frappe.throw("Operator confirmation is required")
    card = frappe.get_doc("CFG Kanban Card", card_name)
    _validate_runtime_card(card)
    proposal = preview(card.name, job_card_name)
    _assert_work_order_execution_open(proposal["work_order"], lock_cycle=True)
    # Lock the owner Cycle before the Job Card. Controlled cancellation uses the same order,
    # preventing a new operation Card allocation from crossing a production freeze.
    frappe.db.sql("select name from `tabJob Card` where name=%s for update", job_card_name)
    proposal = preview(card.name, job_card_name)
    _assert_work_order_execution_open(proposal["work_order"])
    if not proposal["is_recommended"] and not (override_reason or "").strip():
        frappe.throw("Override Reason is required when selecting a non-recommended Work Order or Job Card")
    master = frappe.get_doc("CFG Kanban Master", card.kanban_master)
    profile = _profile(master, card.operation)
    transition_card(card, "Consumed", event_type="Runtime Card Scanned",
                    notes=f"Selected {proposal['job_card']} from {proposal['work_order']}")
    cycle = frappe.get_doc({
        "doctype": "CFG Kanban Cycle", "kanban_master": master.name,
        "kanban_card": card.name, "item_code": master.item_code,
        "planned_qty": proposal["effective_cycle_qty"],
        "nominal_card_qty": proposal["nominal_qty"],
        "effective_cycle_qty": proposal["effective_cycle_qty"],
        "available_input_qty": proposal["available_input_qty"],
        "short_cycle": proposal["short_cycle"],
        "short_cycle_reason": proposal["short_cycle_reason"],
        "stock_uom": master.stock_uom, "status": "Released",
        "priority": master.default_priority, "work_order": proposal["work_order"],
        "selected_job_card": proposal["job_card"],
        "source_warehouse": master.source_warehouse,
        "destination_warehouse": master.destination_warehouse,
    }).insert(ignore_permissions=True)
    allocation = frappe.get_doc({
        "doctype": "CFG Kanban Runtime Allocation", "kanban_cycle": cycle.name,
        "kanban_card": card.name, "work_order": proposal["work_order"],
        "job_card": proposal["job_card"], "operation": proposal["operation"],
        "workstation": proposal["workstation"], "nominal_card_qty": proposal["nominal_qty"],
        "remaining_job_card_qty": proposal["remaining_job_card_qty"],
        "available_input_qty": proposal["available_input_qty"],
        "effective_qty": proposal["effective_cycle_qty"], "short_cycle": proposal["short_cycle"],
        "completion_rule": profile.completion_rule or "Full Qty",
        "short_cycle_reason": proposal["short_cycle_reason"],
        "operator_confirmation": confirmation,
        "selection_method": "Automatic Recommendation" if proposal["is_recommended"] else "Operator Override",
        "recommended_job_card": proposal["recommended_job_card"],
        "recommendation_basis": proposal.get("selection_basis"),
        "dispatch_queue": proposal.get("dispatch_queue"),
        "supervisor_queue_position": proposal.get("queue_position"),
        "sequence_source": proposal.get("sequence_source"),
        "override_reason": override_reason if not proposal["is_recommended"] else None,
        "status": "Allocated",
        "allocated_on": now_datetime(),
    }).insert(ignore_permissions=True)
    cycle.db_set("runtime_allocation", allocation.name, update_modified=False)
    card.db_set("active_cycle", cycle.name, update_modified=False)
    summary = ensure_summary(cycle, master, profile)
    execution = frappe.get_doc({
        "doctype": "CFG Kanban Process Execution", "kanban_cycle": cycle.name,
        "kanban_master": master.name, "runtime_allocation": allocation.name,
        "operation_summary": summary.name, "operation": profile.operation,
        "sequence": profile.sequence, "lane_sequence": 1,
        "job_card": proposal["job_card"], "workstation": proposal["workstation"],
        "status": "In Progress" if proposal["job_card_status"] == "Work In Progress" else "Ready",
        "execution_mode": "Single Workstation",
        "completion_rule": profile.completion_rule or "Full Qty",
        "allocated_qty": proposal["effective_cycle_qty"],
        "target_qty": proposal["effective_cycle_qty"],
        "input_available_qty": proposal["available_input_qty"],
        "handoff_mode": profile.handoff_mode, "transfer_multiple": profile.transfer_multiple,
        "destination_operation": profile.destination_operation,
        "operation_profile_revision": master.revision,
        "certificate_gate_status": (
            "Pending" if any(
                row.operation == profile.operation
                for row in list(master.certificate_requirements)
                + list(master.certificate_output_rules)
            ) else "Not Required"
        ),
        "material_run_control": profile.material_run_control or "Disabled",
        "material_run_hopper_mode": profile.get("material_run_hopper_mode") or "None",
        "material_run_hopper_warehouse": profile.get("material_run_hopper_warehouse"),
        "material_run_hopper_source_operation": profile.dependency_operation,
        "material_run_output_boundary": profile.material_run_output_boundary or "None",
        "allow_material_carry_forward": profile.allow_material_carry_forward,
        "material_run_settlement_timing": (
            profile.material_run_settlement_timing or "At Job Card End"
        ),
        "material_run_rules_json": build_material_run_rule_snapshot(
            master, profile.operation
        ),
    }).insert(ignore_permissions=True)
    recalculate(cycle.name, profile.operation)
    transition_card(card, "Production Released", event_type="Runtime Allocation Confirmed",
                    cycle=cycle.name, notes=confirmation)
    record("Job Card Temporarily Allocated", card=card.name, cycle=cycle.name,
           execution=execution.name, qty=proposal["effective_cycle_qty"],
           reference_doctype="Job Card", reference_name=proposal["job_card"],
           notes=(f"Operator override: {override_reason}" if not proposal["is_recommended"] else
                  (proposal["short_cycle_reason"] or "Automatic recommendation accepted")))
    settings = frappe.get_single("CFG Kanban Settings")
    if settings.auto_start_job_card and proposal["job_card_status"] != "Work In Progress":
        from cfg_kanban.services.production_certificates import (
            assert_pre_use_certificate_gates, operation_start_certificate_readiness,
        )
        from cfg_kanban.services.production_material_flow import job_card_material_readiness
        readiness = job_card_material_readiness(proposal["job_card"])
        certificate_readiness = operation_start_certificate_readiness(execution)
        if (readiness["ready"] and certificate_readiness["ready"]
                and (execution.get("material_run_hopper_mode") or "None") == "None"):
            assert_pre_use_certificate_gates(execution)
            from cfg_kanban.integrations.erp_gateway import execute_command

            key = canonical_key("job-card-action", proposal["job_card"], "Start Job Card", allocation.name)
            command, _created = insert_once(frappe.get_doc({
                "doctype": "CFG ERP Command", "command_type": "Start Job Card",
                "kanban_cycle": cycle.name, "process_execution": execution.name,
                "status": "Pending", "target_doctype": "Job Card",
                "request_payload": frappe.as_json({
                    "job_card": proposal["job_card"], "kanban_cycle": cycle.name,
                    "process_execution": execution.name, "runtime_allocation": allocation.name,
                    "operator_user": frappe.session.user,
                    "employee": frappe.db.get_value("Employee", {"user_id": frappe.session.user,
                                                                    "status": "Active"}, "name"),
                }),
                "requested_on": now_datetime(), "created_by_system": 1,
            }), key)
            execute_command(command.name)
            execution.reload()
        else:
            record(
                "Automatic Job Card Start Deferred",
                card=card.name, cycle=cycle.name, execution=execution.name,
                reference_doctype="Job Card", reference_name=proposal["job_card"],
                notes=certificate_readiness["reason"] if not certificate_readiness["ready"] else readiness["reason"],
            )
    if not proposal["is_recommended"]:
        record("Runtime Selection Overridden", card=card.name, cycle=cycle.name,
               execution=execution.name, reference_doctype="Job Card",
               reference_name=proposal["job_card"],
               notes=f"Recommended {proposal['recommended_job_card']}; selected {proposal['job_card']}. {override_reason}",
               system_generated=False)
    return {**proposal, "cycle": cycle.name, "allocation": allocation.name,
            "execution": execution.name}


def _candidate_option(card, candidate):
    plan = calculate_cycle_allocation(card.kanban_qty, candidate.remaining_qty,
                                      candidate.available_input_qty)
    queue_prefix = (
        f"Queue #{candidate.get('selection_rank')} · "
        if candidate.get("selection_basis") == "Supervisor Dispatch Queue"
        else ""
    )
    return {
        "job_card": candidate.name, "work_order": candidate.work_order,
        "work_order_status": candidate.work_order_status, "job_card_status": candidate.status,
        "operation": candidate.operation, "workstation": candidate.workstation,
        "remaining_job_card_qty": plan.remaining_demand_qty,
        "available_input_qty": plan.available_input_qty,
        "effective_cycle_qty": plan.effective_qty,
        "short_cycle_reason": plan.short_reason,
        "selection_basis": candidate.get("selection_basis"),
        "selection_rank": candidate.get("selection_rank"),
        "dispatch_queue": candidate.get("dispatch_queue"),
        "queue_position": candidate.get("queue_position"),
        "sequence_source": candidate.get("sequence_source"),
        "expedite": bool(candidate.get("expedite")),
        "label": (f"{queue_prefix}{candidate.work_order} · {candidate.name} · {candidate.workstation or '-'} · "
                  f"Qty {plan.effective_qty}"),
    }


def _validate_runtime_card(card):
    if card.card_type not in ("Process Kanban", "Station Kanban"):
        frappe.throw("Runtime Job Card selection is only for Process and Station Kanban cards")
    if not card.active or card.blocked:
        frappe.throw("Kanban card is inactive or blocked")
    if card.active_cycle:
        frappe.throw(f"Kanban Card already has active Cycle {card.active_cycle}")


def _profile(master, operation):
    profile = next((row for row in master.operation_profiles if row.operation == operation), None)
    if not profile:
        frappe.throw(f"Operation {operation} is not configured in Kanban Master {master.name}")
    return profile


def _eligible_candidates(card, master, profile):
    rows = frappe.db.sql("""
        select jc.name, jc.work_order, jc.operation, jc.workstation, jc.status,
               jc.for_quantity, jc.total_completed_qty, jc.creation,
               wo.status as work_order_status, wo.cfg_kanban_cycle as owner_cycle
        from `tabJob Card` jc
        inner join `tabWork Order` wo on wo.name=jc.work_order
        where jc.docstatus < 2 and wo.docstatus=1 and wo.cfg_kanban_controlled=1
          and wo.production_item=%s and wo.company=%s and jc.operation=%s
          and wo.status not in ('Completed', 'Cancelled', 'Stopped', 'Closed')
          and jc.status not in ('Completed', 'Cancelled')
        order by wo.creation asc, jc.creation asc
    """, (card.item_code, master.company, card.operation), as_dict=True)
    paused_job_cards = _paused_job_cards(rows)
    candidates = []
    for row in rows:
        if not _work_order_execution_open(row.owner_cycle):
            continue
        # Pause and Give Way retains the existing allocation so it can be
        # resumed with its exact WIP and audit context.  Offering the same Job
        # Card here would create a second runtime allocation instead of
        # resuming the paused work.
        if row.name in paused_job_cards:
            continue
        if card.card_type == "Station Kanban" and card.workstation and row.workstation != card.workstation:
            continue
        active = flt(frappe.db.sql("""
            select coalesce(sum(effective_qty), 0)
            from `tabCFG Kanban Runtime Allocation`
            where job_card=%s and status not in ('Completed', 'Cancelled')
        """, row.name)[0][0])
        app_completed = flt(frappe.db.sql("""
            select coalesce(sum(good_qty), 0)
            from `tabCFG Kanban Runtime Allocation`
            where job_card=%s and status='Completed'
        """, row.name)[0][0])
        accounted_completed = max(flt(row.total_completed_qty), app_completed)
        row.remaining_qty = max(0, flt(row.for_quantity) - accounted_completed - active)
        row.available_input_qty = _available_input(row, master, profile, active,
                                                   accounted_completed)
        if row.remaining_qty > 0 and row.available_input_qty > 0:
            candidates.append(row)
    _order_candidates(candidates, profile.runtime_selection_rule or "Oldest Work Order First")
    return candidates


def _paused_job_cards(rows):
    job_cards = [row.name for row in rows if row.name]
    if not job_cards:
        return set()
    return set(frappe.get_all(
        "CFG Kanban Process Execution",
        filters={"job_card": ["in", job_cards], "status": "Paused"},
        pluck="job_card",
        limit_page_length=0,
    ))


def _work_order_execution_open(owner_cycle):
    if not owner_cycle:
        return True
    from cfg_kanban.services.production_cancellation import ACTIVE_CANCELLATION_STATES

    if frappe.db.exists(
        "CFG Kanban Production Cancellation",
        {"kanban_cycle": owner_cycle, "status": ["in", ACTIVE_CANCELLATION_STATES]},
    ):
        return False
    return not frappe.db.exists("CFG Kanban Production Short Close", {"kanban_cycle":owner_cycle,
        "status":["in",["Requested","Approved","Awaiting ERP Settlement","Completed"]]})


def _assert_work_order_execution_open(work_order, lock_cycle=False):
    owner_cycle = frappe.db.get_value("Work Order", work_order, "cfg_kanban_cycle")
    if not owner_cycle:
        return
    if lock_cycle:
        frappe.db.sql(
            "select name from `tabCFG Kanban Cycle` where name=%s for update", owner_cycle
        )
    from cfg_kanban.services.production_cancellation import (
        assert_cycle_not_under_cancellation,
    )

    assert_cycle_not_under_cancellation(owner_cycle)
    from cfg_kanban.services.production_short_close import assert_execution_open
    assert_execution_open(owner_cycle)


def _order_candidates(candidates, fallback_rule):
    """Honor one workstation's audited supervisor queue before system fallback rules."""
    fallback_order = {row.name: index for index, row in enumerate(candidates)}
    _attach_dispatch_context(candidates)
    workstations = {row.workstation for row in candidates if row.workstation}
    supervisor_queue = bool(
        len(workstations) == 1
        and any(row.get("sequence_source") == "Supervisor Override" for row in candidates)
    )
    if supervisor_queue:
        candidates.sort(key=lambda row: (
            flt(row.get("queue_position")) or 999999,
            fallback_order[row.name],
        ))
        basis = "Supervisor Dispatch Queue"
    else:
        if fallback_rule == "Smallest Remaining First":
            candidates.sort(key=lambda row: (
                row.remaining_qty, row.creation, row.name
            ))
        elif fallback_rule == "Largest Remaining First":
            candidates.sort(key=lambda row: (
                -row.remaining_qty, row.creation, row.name
            ))
        basis = fallback_rule
    for rank, row in enumerate(candidates, 1):
        row.selection_basis = basis
        row.selection_rank = rank


def _attach_dispatch_context(candidates):
    if not candidates:
        return
    from cfg_kanban.services.dispatch import dispatch_schema_available

    if not dispatch_schema_available():
        return
    queue_rows = frappe.get_all(
        "CFG Kanban Dispatch Queue",
        filters={
            "job_card": ["in", [row.name for row in candidates]],
            # Paused work is resumed through its existing execution.  It must
            # not lend its old queue position or Supervisor Override to a new
            # Process/Station Card allocation.
            "dispatch_status": ["not in", ["Completed", "Cancelled", "Paused"]],
        },
        fields=[
            "name", "job_card", "work_order", "operation", "workstation",
            "queue_position", "sequence_source", "expedite", "modified",
        ],
        order_by="modified desc",
        limit_page_length=0,
    )
    by_job_card = {}
    for queue in queue_rows:
        by_job_card.setdefault(queue.job_card, []).append(queue)
    for candidate in candidates:
        matching = [
            row for row in by_job_card.get(candidate.name, [])
            if row.work_order == candidate.work_order
            and row.operation == candidate.operation
            and row.workstation == candidate.workstation
        ]
        # A reusable Process Card creates a new execution/queue row for each
        # allocation. Do not let that newer System Recommendation shadow the
        # supervisor's still-active sequence for the underlying WO/Job Card.
        matching.sort(key=lambda row: (
            0 if row.sequence_source == "Supervisor Override" else 1,
            flt(row.queue_position) or 999999,
        ))
        queue = matching[0] if matching else None
        if not queue:
            continue
        candidate.dispatch_queue = queue.name
        candidate.queue_position = flt(queue.queue_position)
        candidate.sequence_source = queue.sequence_source
        candidate.expedite = int(queue.expedite or 0)


def _available_input(job, master, profile, active_allocation, accounted_completed):
    if not profile.dependency_operation or profile.start_rule == "No Dependency":
        return job.remaining_qty
    upstream = flt(frappe.db.sql("""
        select coalesce(sum(total_completed_qty), 0) from `tabJob Card`
        where work_order=%s and operation=%s and docstatus < 2
    """, (job.work_order, profile.dependency_operation))[0][0])
    app_upstream = flt(frappe.db.sql("""
        select coalesce(sum(good_qty), 0)
        from `tabCFG Kanban Runtime Allocation`
        where work_order=%s and operation=%s and status='Completed'
    """, (job.work_order, profile.dependency_operation))[0][0])
    upstream = max(upstream, app_upstream)
    consumed = flt(accounted_completed) + flt(active_allocation)
    return max(0, min(job.remaining_qty, upstream - consumed))
