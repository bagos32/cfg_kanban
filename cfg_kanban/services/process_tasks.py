import frappe
from frappe.utils import add_to_date, cint, flt, get_datetime, now_datetime

from cfg_kanban.services.dynamic_forms import definitions, normalized_values, validate_values
from cfg_kanban.services.events import record
from cfg_kanban.services.operator_auth import require_operator


SATISFIED_STATUSES = {"Completed"}


def on_cycle_created(doc, method=None):
    ensure_tasks(doc.name)


def ensure_tasks(cycle_name):
    cycle = frappe.get_doc("CFG Kanban Cycle", cycle_name)
    master = frappe.get_doc("CFG Kanban Master", cycle.kanban_master)
    created = []
    for profile in master.process_task_profiles:
        if profile.get('task_scope')=='Resource Cycle':continue
        existing = frappe.db.get_value(
            "CFG Kanban Process Task",
            {"kanban_cycle": cycle.name, "task_key": profile.task_key, "resource_cycle": ["is", "not set"]}, "name",
        )
        if existing:
            created.append(existing)
            continue
        reusable = _reusable_task(master.name, profile)
        status = "Completed" if reusable else (
            "Ready" if profile.trigger_point == "Before Cycle Start" else "Not Ready"
        )
        task = create_task(cycle, master, profile, reusable=reusable)
        created.append(task.name)
        if reusable:
            record("Process Task Reused", cycle=cycle.name, process_task=task.name,
                   reference_doctype=task.doctype, reference_name=task.name,
                   notes=f"Reused valid task {reusable.name}")
    return created


def create_task(cycle, master, profile, reusable=None, resource_cycle=None, resource_snapshot=None):
    status="Completed" if reusable else ("Ready" if profile.trigger_point=="Before Cycle Start" else "Not Ready")
    task = frappe.get_doc({
        "doctype": "CFG Kanban Process Task",
        "kanban_cycle": cycle.name,
        "kanban_master": master.name,
        "task_key": profile.task_key,
        "task_name": profile.task_name,
        "sequence": profile.sequence,
        "task_category": profile.task_category,
        "task_type": profile.task_type,
        "trigger_point": profile.trigger_point,
        "linked_operation": profile.linked_operation,
        "status": "Ready" if resource_cycle else status,
        "mandatory": profile.mandatory,
        "blocking": profile.blocking,
        "responsible_role": profile.responsible_role,
        "workstation": profile.workstation,
        "asset": profile.asset,
        "item_code": cycle.item_code,
        "batch_no": cycle.batch_no,
        "work_order": cycle.work_order,
        "qc_controlled": profile.qc_controlled,
        "test_method": profile.test_method,
        "specification_reference": profile.specification_reference,
        "allow_conditional_release": profile.allow_conditional_release,
        "qc_result": "Pending" if profile.qc_controlled else None,
        "qc_attempt": 1 if profile.qc_controlled else 0,
        "checklist": profile.checklist,
        "verification_required": (profile.require_supervisor_verification
                                  or profile.completion_rule == "Supervisor Verified"),
        "completed_on": reusable.completed_on if reusable else None,
        "completed_by": reusable.completed_by if reusable else None,
        "verified_by": reusable.verified_by if reusable else None,
        "verified_on": reusable.verified_on if reusable else None,
        "valid_until": reusable.valid_until if reusable else None,
        "reused_from_task": reusable.name if reusable else None,
    })
    if resource_cycle:
        task.resource_cycle=resource_cycle
        task.task_name=profile.task_name+' · '+resource_snapshot['resource_name']
        from cfg_kanban.services.idempotency import canonical_key
        task.resource_task_key=canonical_key('resource-qc',resource_cycle,profile.task_key)
        task.resource_profile_json=frappe.as_json(resource_snapshot)
    task.insert(ignore_permissions=True)
    task.db_set("process_qr_payload", f"CFG:PROCESS_TASK:{task.name}",
                update_modified=False)
    if profile.enable_sample_traveller:
        task.db_set({"sample_id": task.name,
                     "sample_qr_payload": f"CFG:SAMPLE:{task.name}"},
                    update_modified=False)
        task.reload()
    return task


def refresh_task_readiness(cycle_name):
    """Expose tasks only when their production context exists; never advances production itself."""
    ensure_tasks(cycle_name)
    executions = frappe.get_all(
        "CFG Kanban Process Execution", filters={"kanban_cycle": cycle_name},
        fields=["operation", "status", "processed_qty", "target_qty"],
    )
    by_operation = {}
    for execution in executions:
        by_operation.setdefault(execution.operation, []).append(execution)
    all_complete = bool(executions) and all(row.status == "Completed" for row in executions)
    tasks = frappe.get_all(
        "CFG Kanban Process Task", filters={"kanban_cycle": cycle_name, "status": "Not Ready"},
        fields=["name", "trigger_point", "linked_operation", "resource_cycle"],
    )
    activated = []
    for task in tasks:
        if task.get('resource_cycle'):continue
        lanes = by_operation.get(task.linked_operation, [])
        ready = task.trigger_point == "Before Cycle Start"
        if task.trigger_point == "Before Operation Start":
            ready = any(row.status in ("Ready", "In Progress", "Paused") for row in lanes)
        elif task.trigger_point == "After Operation Complete":
            ready = bool(lanes) and all(row.status == "Completed" for row in lanes)
        elif task.trigger_point == "Before WIP Release":
            ready = any(row.status in ("In Progress", "Paused", "Completed") for row in lanes)
        elif task.trigger_point in ("Before FG Release", "Before Cycle Close"):
            ready = all_complete or bool(executions) and all(
                row.status == "Completed" or flt(row.processed_qty) >= flt(row.target_qty)
                for row in executions
            )
        if ready:
            frappe.db.set_value("CFG Kanban Process Task", task.name, "status", "Ready")
            activated.append(task.name)
    return activated


def evaluate_gate(cycle_name, trigger_point, operation=None, *, activate=True):
    ensure_tasks(cycle_name)
    filters = {"kanban_cycle": cycle_name, "trigger_point": trigger_point}
    tasks = frappe.get_all(
        "CFG Kanban Process Task", filters=filters,
        fields=["name", "task_name", "status", "blocking", "mandatory", "valid_until",
                "linked_operation", "resource_cycle"],
        order_by="sequence asc, creation asc",
    )
    blockers = []
    current = now_datetime()
    for task in tasks:
        if task.get('resource_cycle'):continue
        if operation and task.get("linked_operation") not in (None, "", operation):
            continue
        if task.status == "Completed" and task.valid_until and get_datetime(task.valid_until) <= current:
            frappe.db.set_value("CFG Kanban Process Task", task.name, "status", "Expired")
            task.status = "Expired"
        if activate and task.status == "Not Ready":
            frappe.db.set_value("CFG Kanban Process Task", task.name, "status", "Ready")
            task.status = "Ready"
        if cint(task.mandatory) and cint(task.blocking) and task.status not in SATISFIED_STATUSES:
            blockers.append({"name": task.name, "task_name": task.task_name, "status": task.status})
    return {"open": not blockers, "trigger_point": trigger_point,
            "operation": operation, "blockers": blockers, "tasks": tasks}


def assert_gate_open(cycle_name, trigger_point, operation=None):
    result = evaluate_gate(cycle_name, trigger_point, operation)
    if not result["open"]:
        detail = ", ".join(f"{row['task_name']} ({row['status']})" for row in result["blockers"])
        frappe.throw(f"{trigger_point} is blocked by required Process Task(s): {detail}")
    return result


def _assert_cycle_execution_open(cycle_name):
    from cfg_kanban.services.production_cancellation import (
        assert_cycle_not_under_cancellation,
    )

    assert_cycle_not_under_cancellation(cycle_name)


def task_form(task_name, capture_on):
    task = frappe.get_doc("CFG Kanban Process Task", task_name)
    rows = _definitions(task, capture_on)
    cycle = frappe.get_doc("CFG Kanban Cycle", task.kanban_cycle)
    result={"task": task.as_dict(), "fields": rows, "production_context": {
        "cycle": cycle.name, "card": cycle.kanban_card, "item_code": cycle.item_code,
        "batch_no": cycle.batch_no, "work_order": cycle.work_order,
        "planned_qty": cycle.planned_qty, "status": cycle.status,
        "operation": task.linked_operation,
    }}

    if task.get('resource_cycle'):
        occ=frappe.get_doc('CFG Kanban Resource Cycle',task.resource_cycle)
        result['production_context'].update(production_resource=occ.production_resource,resource_cycle=occ.name,
            item_code=task.item_code,batch_no=task.batch_no)
    return result


def start_task(task_name, session_token, values=None, notes=None):
    task = _load_task(task_name)
    _assert_cycle_execution_open(task.kanban_cycle)
    profile, session = require_operator(
        session_token, "task_start", operation=task.linked_operation,
        workstation=task.workstation,
    )
    _authorize_resource_task(task,profile)
    if task.status == "In Progress":
        return _finish_resource_task(task)
    if task.status != "Ready":
        frappe.throw(f"Process Task cannot start while it is {task.status}")
    supplied = _parse_values(values)
    rows = _definitions(task, "Start")
    validate_values(rows, supplied)
    _replace_values(task, normalized_values(rows, supplied))
    task.status = "In Progress"
    task.started_by = profile.employee
    task.assigned_employee = profile.employee
    task.started_on = now_datetime()
    task.notes = notes
    _save_task(task)
    record("Process Task Started", cycle=task.kanban_cycle, process_task=task.name,
           reference_doctype=task.doctype, reference_name=task.name,
           operator=profile.employee, operator_session=session.name,
           terminal_user=session.terminal_user)
    return _finish_resource_task(task)


def complete_task(task_name, session_token, values=None, checklist_results=None, notes=None,
                  sample_id=None, qc_result=None, qc_disposition_notes=None):
    task = _load_task(task_name)
    _assert_cycle_execution_open(task.kanban_cycle)
    profile, session = require_operator(
        session_token, "task_complete", operation=task.linked_operation,
        workstation=task.workstation,
    )
    _authorize_resource_task(task,profile)
    if task.status == "Completed":
        return _finish_resource_task(task)
    if task.status not in ("Ready", "In Progress"):
        frappe.throw(f"Process Task cannot complete while it is {task.status}")
    if task.get('resource_cycle') and task.status=='Ready':frappe.throw('Start this resource QC task before reporting its result')
    supplied = _parse_values(values)
    rows = _definitions(task, "Complete")
    validate_values(rows, supplied)
    _validate_checklist(task, checklist_results)
    _replace_values(task, normalized_values(rows, supplied))
    parsed_checklist = (frappe.parse_json(checklist_results)
                        if isinstance(checklist_results, str) else (checklist_results or []))
    task.checklist_results = frappe.as_json(parsed_checklist)
    task.completed_by = profile.employee
    task.completed_on = now_datetime()
    task.notes = notes
    if task.qc_controlled:
        _apply_qc_outcome(task, profile, sample_id, qc_result, qc_disposition_notes)
        if task.status == "Blocked":
            _save_task(task)
            record("QC Process Task Failed", cycle=task.kanban_cycle,
                   process_task=task.name, reference_doctype=task.doctype,
                   reference_name=task.name, operator=profile.employee,
                   operator_session=session.name, terminal_user=session.terminal_user,
                   notes=task.qc_disposition_notes)
            return _finish_resource_task(task)
    task.status = "Awaiting Verification" if task.verification_required else "Completed"
    if task.qc_controlled and task.qc_result == "Conditional Release":
        task.status = "Awaiting Verification"
    if task.status == "Completed":
        _set_validity(task)
    _save_task(task)
    if task.status == "Completed" and task.qc_controlled:
        _release_qc_hold_if_clear(task.kanban_cycle, resource_scope=bool(task.get('resource_cycle')))
    record("Process Task Completed" if task.status == "Completed" else "Process Task Awaiting Verification",
           cycle=task.kanban_cycle, process_task=task.name,
           reference_doctype=task.doctype, reference_name=task.name,
           operator=profile.employee, operator_session=session.name,
           terminal_user=session.terminal_user)
    return _finish_resource_task(task)


def verify_task(task_name, session_token, values=None, notes=None):
    task = _load_task(task_name)
    _assert_cycle_execution_open(task.kanban_cycle)
    profile, session = require_operator(
        session_token, "task_verify", operation=task.linked_operation,
        workstation=task.workstation,
    )
    _authorize_resource_task(task,profile)
    if task.status == "Completed":
        return _finish_resource_task(task)
    if task.status != "Awaiting Verification":
        frappe.throw(f"Process Task cannot be verified while it is {task.status}")
    if task.completed_by == profile.employee:
        frappe.throw("Supervisor verification must be performed by a different operator")
    supplied = _parse_values(values)
    rows = _definitions(task, "Verify")
    validate_values(rows, supplied)
    _replace_values(task, normalized_values(rows, supplied))
    task.status = "Completed"
    task.verified_by = profile.employee
    task.verified_on = now_datetime()
    task.notes = notes or task.notes
    _set_validity(task)
    _save_task(task)
    _release_qc_hold_if_clear(task.kanban_cycle, resource_scope=bool(task.get('resource_cycle')))
    record("Process Task Verified", cycle=task.kanban_cycle, process_task=task.name,
           reference_doctype=task.doctype, reference_name=task.name,
           operator=profile.employee, operator_session=session.name,
           terminal_user=session.terminal_user)
    return _finish_resource_task(task)


def reset_qc_for_retest(task_name, session_token, reason):
    task = _load_task(task_name)
    _assert_cycle_execution_open(task.kanban_cycle)
    profile, session = require_operator(
        session_token, "task_verify", operation=task.linked_operation,
        workstation=task.workstation,
    )
    _authorize_resource_task(task,profile)
    if not task.qc_controlled or task.status != "Blocked" or task.qc_result != "Fail":
        frappe.throw("Only a failed controlled QC task can be prepared for retest")
    if not (reason or "").strip():
        frappe.throw("Retest reason is required")
    if task.exception:
        frappe.db.set_value("CFG Kanban Exception", task.exception, {
            "status": "Acknowledged", "resolution": f"Retest authorised: {reason}"
        })
    history = frappe.parse_json(task.qc_attempt_history or "[]")
    history.append({
        "attempt": task.qc_attempt or 1, "sample_id": task.sample_id,
        "result": task.qc_result, "disposition_notes": task.qc_disposition_notes,
        "completed_by": task.completed_by, "completed_on": task.completed_on,
        "exception": task.exception, "checklist_results": task.checklist_results,
        "execution_values": [row.as_dict(no_nulls=True) for row in task.execution_values],
        "retest_authorised_by": profile.employee, "retest_reason": reason,
        "retest_authorised_on": str(now_datetime()),
    })
    task.status = "Ready"
    task.blocked = 0
    task.qc_result = "Pending"
    task.qc_attempt = (task.qc_attempt or 1) + 1
    task.qc_attempt_history = frappe.as_json(history)
    task.sample_id = None
    task.qc_disposition_notes = f"Retest authorised by {profile.employee}: {reason}"
    task.completed_by = None
    task.completed_on = None
    task.checklist_results = None
    task.set("execution_values", [])
    _save_task(task)
    record("QC Process Task Retest Authorised", cycle=task.kanban_cycle,
           process_task=task.name, reference_doctype=task.doctype,
           reference_name=task.name, operator=profile.employee,
           operator_session=session.name, terminal_user=session.terminal_user,
           notes=reason)
    return _finish_resource_task(task)


def invalidate_valid_tasks(reason, *, asset=None, workstation=None):
    if not asset and not workstation:
        frappe.throw("Asset or Workstation is required to invalidate reusable Process Tasks")
    filters = {"status": "Completed", "valid_until": [">", now_datetime()]}
    if asset:
        filters["asset"] = asset
    if workstation:
        filters["workstation"] = workstation
    names = frappe.get_all("CFG Kanban Process Task", filters=filters, pluck="name")
    for name in names:
        task = frappe.get_doc("CFG Kanban Process Task", name)
        task.db_set({"status": "Expired", "valid_until": now_datetime(),
                     "notes": f"Invalidated: {reason}"}, update_modified=True)
        record("Process Task Validity Invalidated", cycle=task.kanban_cycle,
               process_task=task.name, reference_doctype=task.doctype,
               reference_name=task.name, notes=reason)
    return names


def _profile(master_name, task_key):
    master = frappe.get_doc("CFG Kanban Master", master_name)
    return next((row for row in master.process_task_profiles if row.task_key == task_key), None)


def _set_validity(task):
    if task.get('resource_cycle'):return
    profile = _profile(task.kanban_master, task.task_key)
    if profile and profile.reuse_while_valid and flt(profile.validity_duration_hours) > 0:
        task.valid_until = add_to_date(now_datetime(), hours=flt(profile.validity_duration_hours))


def _reusable_task(master_name, profile):
    if profile.get('task_scope')=='Resource Cycle':return None
    if not profile.reuse_while_valid or flt(profile.validity_duration_hours) <= 0:
        return None
    filters = {"kanban_master": master_name, "task_key": profile.task_key,
               "status": "Completed", "valid_until": [">", now_datetime()]}
    if profile.workstation:
        filters["workstation"] = profile.workstation
    if profile.asset:
        filters["asset"] = profile.asset
    name = frappe.db.get_value("CFG Kanban Process Task", filters, "name",
                               order_by="completed_on desc")
    return frappe.get_doc("CFG Kanban Process Task", name) if name else None


def _validate_checklist(task, checklist_results):
    snapshot=frappe.parse_json(task.get('resource_profile_json') or '{}') if task.get('resource_cycle') else {}
    profile=frappe._dict(snapshot.get('qc_profile')) if snapshot else _profile(task.kanban_master, task.task_key)
    if not profile or profile.completion_rule != "All Checklist Items":
        return
    expected = [line.strip() for line in (task.checklist or "").splitlines() if line.strip()]
    supplied = frappe.parse_json(checklist_results or "[]")
    completed = {row.get("item") for row in supplied if cint(row.get("completed"))}
    missing = [item for item in expected if item not in completed]
    if missing:
        frappe.throw("Complete all checklist items: " + ", ".join(missing))


def _replace_values(task, values):
    existing = {row.field_key: row for row in task.execution_values}
    for value in values:
        if value["field_key"] in existing:
            existing[value["field_key"]].update(value)
        else:
            task.append("execution_values", value)


def _parse_values(values):
    return frappe.parse_json(values) if isinstance(values, str) else (values or [])


def _apply_qc_outcome(task, profile, sample_id, result, disposition_notes):
    result = (result or "").strip()
    if not (sample_id or "").strip():
        frappe.throw("Sample ID is required for a controlled QC task")
    if result not in ("Pass", "Fail", "Conditional Release"):
        frappe.throw("Select a controlled QC Result")
    if result in ("Fail", "Conditional Release") and not (disposition_notes or "").strip():
        frappe.throw("Disposition notes are required for this QC Result")
    if result == "Conditional Release" and not task.allow_conditional_release:
        frappe.throw("Conditional Release is not permitted by this Process Task profile")
    task.sample_id = sample_id
    task.sample_qr_payload = task.sample_qr_payload or f"CFG:SAMPLE:{task.name}"
    task.qc_result = result
    task.qc_disposition_notes = disposition_notes
    if result != "Fail":
        return
    task.status = "Blocked"
    task.blocked = 1
    exception = frappe.get_doc({
        "doctype": "CFG Kanban Exception", "exception_type": "QC Failure",
        "severity": "Critical", "status": "Open", "kanban_cycle": task.kanban_cycle,
        "process_task": task.name, "message": disposition_notes,
        "reference_doctype": task.doctype, "reference_name": task.name,
        "raised_on": now_datetime(),
    }).insert(ignore_permissions=True)
    task.exception = exception.name
    frappe.db.set_value("CFG Kanban Cycle", task.kanban_cycle,
                        {"status": "Hold", "blocked": 1, "exception": exception.name})


def _release_qc_hold_if_clear(cycle_name,resource_scope=False,resolution=None):
    open_failures = frappe.db.count("CFG Kanban Process Task", {
        "kanban_cycle": cycle_name, "qc_controlled": 1, "status": "Blocked"
    })
    if open_failures:
        return
    cycle = frappe.get_doc("CFG Kanban Cycle", cycle_name)
    if cycle.status == "Hold":
        failed_tasks = frappe.get_all(
            "CFG Kanban Process Task",
            filters={"kanban_cycle": cycle_name, "qc_controlled": 1,
                     "exception": ["is", "set"]},
            fields=["exception", "status"],
        )
        if resource_scope:
            if any(row.status not in ("Completed","Disposed")for row in failed_tasks):return
            exceptions={r.exception for r in failed_tasks if r.exception}
            if cycle.exception not in exceptions:return
            other=frappe.get_all('CFG Kanban Exception',filters={'kanban_cycle':cycle_name,'status':'Open','name':['not in',list(exceptions)]},fields=['name'],limit_page_length=1)
            if other:return
        for row in failed_tasks:
            if row.exception:
                frappe.db.set_value("CFG Kanban Exception", row.exception, {
                    "status": "Resolved", "resolved_on": now_datetime(),
                    "resolved_by": frappe.session.user,
                    "resolution": resolution or "QC retest passed and all controlled QC holds cleared",
                })
        cycle.db_set({"status": "In Production" if cycle.started_on else "Released",
                      "blocked": 0, "exception": None}, update_modified=True)


def _load_task(name):
    task=frappe.get_doc("CFG Kanban Process Task",name)
    if task.get('resource_cycle'):
        from cfg_kanban.services.production_resources import lock_qc_task
        task=lock_qc_task(task)
    return task


def _authorize_resource_task(task,profile):
    if task.get('resource_cycle'):
        from cfg_kanban.services.production_resources import authorize_qc_task
        authorize_qc_task(task,profile)


def _save_task(task):
    if task.get('resource_cycle'):
        from cfg_kanban.services.production_resources import qc_writing
        with qc_writing():task.save(ignore_permissions=True)
    else:task.save(ignore_permissions=True)


def _finish_resource_task(task):
    if task.get('resource_cycle'):
        from cfg_kanban.services.production_resources import qc_changed
        qc_changed(task)
    return task


def _definitions(task,stage):
    if task.get('resource_cycle'):
        snapshot=frappe.parse_json(task.resource_profile_json)
        return snapshot['dynamic'].get(stage,[])
    return definitions(task.kanban_master,stage,process_task_key=task.task_key)
