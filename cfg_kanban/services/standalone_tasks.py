import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime

from cfg_kanban.services.dynamic_forms import (
    normalized_values,
    standalone_definitions,
    validate_values,
    visible_definitions,
)
from cfg_kanban.services.doctype_action_tasks import (
    apply_required_gate,
    cancel_task_action,
    occurrence_snapshot,
    resolve_for_task_event,
)
from cfg_kanban.services.events import record
from cfg_kanban.services import task_assignments
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.operator_auth import require_operator
from cfg_kanban.services.task_access import (
    assert_responsibility,
    assert_service_task_access,
    assert_service_task_execution_access,
    can_view_service_task,
)

SKIP_WHILE_OPEN = "Skipped While Open"


def generate_due_tasks():
    """Hourly scheduler entry; generates only standalone tasks, never manufacturing records."""
    schedules = frappe.get_all(
        "CFG Kanban Task Schedule",
        filters={"active": 1, "trigger_type": ["in", ("Time Interval", "Calendar Schedule")],
                 "next_due_on": ["<=", now_datetime()]},
        fields=["name", "next_due_on"],
    )
    created = []
    for row in schedules:
        try:
            task = create_from_schedule(row.name, scheduled_for=row.next_due_on)
        except task_assignments.AssignmentError as error:
            # Incomplete legacy schedules stay due; never invent a supervisor or
            # stop correctly configured schedules behind one invalid assignment.
            record('Standalone Task Assignment Blocked', reference_doctype='CFG Kanban Task Schedule',
                   reference_name=row.name, notes=str(error),
                   idempotency_key=canonical_key('task-assignment-blocked', row.name, row.next_due_on, str(error)))
            continue
        if task:
            created.append(task.name)
    return created


def create_from_schedule(schedule_name, scheduled_for=None, request_source=None,
                         generation_marker=None):
    schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule_name)
    if schedule.overlap_policy == SKIP_WHILE_OPEN:
        # Serialize the scheduler, Service Point generation, and task closure.
        schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule_name, for_update=True)
    if not schedule.active:
        frappe.throw("This Task Schedule is inactive")
    automatic = (request_source in (None, "Schedule") and
                 schedule.trigger_type in ("Time Interval", "Calendar Schedule"))
    if schedule.overlap_policy == SKIP_WHILE_OPEN and automatic:
        # A queued scheduler/scan may carry a due time that another request has
        # already consumed. Always use the locked schedule's current due time.
        scheduled_for = schedule.next_due_on
        if not scheduled_for or get_datetime(scheduled_for) > now_datetime():
            return None
    if (schedule.overlap_policy or "Prevent While Open") in ("Prevent While Open", SKIP_WHILE_OPEN):
        filters = {"task_schedule": schedule.name,
                   "status": ["not in", ("Completed", "Cancelled", "Bypassed")]}
        open_name = frappe.db.get_value(
            "CFG Kanban Task", filters,
            "name", order_by="due_on asc, creation asc",
            for_update=schedule.overlap_policy == SKIP_WHILE_OPEN,
            skip_locked=schedule.overlap_policy == SKIP_WHILE_OPEN,
        )
        if (not open_name and schedule.overlap_policy == SKIP_WHILE_OPEN
                and frappe.db.get_value("CFG Kanban Task", filters, "name")):
            # Native Task.save locks the Task before its close hook locks the
            # Schedule. Never wait for that Task while holding this Schedule.
            # A snapshot may also still show a just-closed Task; defer safely.
            if automatic:
                return None
            frappe.throw("The Service Task is changing; retry this request")
        if open_name:
            if schedule.overlap_policy == SKIP_WHILE_OPEN and automatic:
                _skip_open_occurrences(schedule, now_datetime(), open_name)
                return None
            return frappe.get_doc("CFG Kanban Task", open_name)
    scheduled_for = scheduled_for or schedule.next_due_on or now_datetime()
    if request_source in (None, "Schedule") and _is_skipped_holiday(schedule, scheduled_for):
        schedule.db_set({"last_generated_on": now_datetime(),
                         "next_due_on": _next_due(schedule, scheduled_for)},
                        update_modified=False)
        record("Scheduled Task Skipped for Holiday", reference_doctype=schedule.doctype,
               reference_name=schedule.name,
               notes=f"No occurrence generated for {scheduled_for}")
        return None
    key = canonical_key("standalone-task", schedule.name, generation_marker or scheduled_for)
    existing = frappe.db.get_value("CFG Kanban Task", {"generation_key": key}, "name")
    if existing:
        return frappe.get_doc("CFG Kanban Task", existing)
    requested_on = now_datetime()
    due_on = add_to_date(requested_on, hours=schedule.default_due_hours or 24)
    task_values = {
        "doctype": "CFG Kanban Task",
        "task_name": schedule.task_name,
        "task_category": schedule.task_category,
        "task_schedule": schedule.name,
        "company": schedule.company,
        "trigger_type": schedule.trigger_type,
        "request_source": request_source or "Schedule",
        "generation_key": key,
        "status": "Due",
        "priority": schedule.priority,
        "requested_on": requested_on,
        "due_on": due_on,
        "responsible_role": schedule.responsible_role,
        "workstation": schedule.workstation,
        "asset": schedule.asset,
        "location": schedule.location,
        "checklist": schedule.checklist,
        "verification_required": schedule.require_supervisor_verification,
        "verification_status": "Pending" if schedule.require_supervisor_verification else "Not Required",
        "instructions": schedule.instructions,
    }
    task_values.update(occurrence_snapshot(schedule))
    task_values.update(task_assignments.schedule_values(schedule))
    with task_assignments.controlled_write():
        task = frappe.get_doc(task_values).insert(ignore_permissions=True)
    schedule_values = {"last_generated_on": requested_on}
    if schedule.trigger_type in ("Time Interval", "Calendar Schedule"):
        schedule_values["next_due_on"] = _next_due(schedule, scheduled_for)
    schedule.db_set(schedule_values, update_modified=False)
    record("Standalone Task Created", reference_doctype=task.doctype,
           reference_name=task.name, standalone_task=task.name,
           notes=f"Generated from {schedule.name}", payload=dict(assignment=task_assignments.facts(task)))
    return task


def skip_schedule_on_task_close(task):
    """Drop missed slots at final closure, even if cron never saw the overlap."""
    if (task.is_new() or not task.task_schedule
            or task.status not in ("Completed", "Cancelled", "Bypassed")
            or not task.has_value_changed("status")):
        return
    previous = task.get_doc_before_save()
    if not previous or previous.status in ("Completed", "Cancelled", "Bypassed"):
        return
    schedule = frappe.get_doc("CFG Kanban Task Schedule", task.task_schedule, for_update=True)
    if schedule.active and schedule.overlap_policy == SKIP_WHILE_OPEN:
        _skip_open_occurrences(
            schedule, now_datetime(), task.name,
            operator=task.disposition_by or task.verified_by or task.completed_by,
        )


def _skip_open_occurrences(schedule, cutoff, open_task, operator=None):
    if schedule.trigger_type not in ("Time Interval", "Calendar Schedule") or not schedule.next_due_on:
        return
    first = get_datetime(schedule.next_due_on)
    cutoff = get_datetime(cutoff)
    if first > cutoff:
        return
    following = get_datetime(_next_due(schedule, first))
    if following <= first:
        frappe.throw("The Service Task interval must advance Next Due On")
    if schedule.trigger_type == "Time Interval" and schedule.interval_unit == "Months":
        # Keep native month-end recurrence behavior instead of approximating months.
        count, last, future = 1, first, following
        while future <= cutoff:
            last = future
            future = get_datetime(_next_due(schedule, future))
            if future <= last:
                frappe.throw("The Service Task interval must advance Next Due On")
            count += 1
    else:
        step = following - first
        count = (cutoff - first) // step + 1
        last = first + (count - 1) * step
        future = first + count * step
    schedule.db_set("next_due_on", future, update_modified=False)
    record(
        "Scheduled Task Skipped While Open", reference_doctype=schedule.doctype,
        reference_name=schedule.name, standalone_task=open_task, operator=operator,
        idempotency_key=canonical_key("standalone-task-overlap-skip", schedule.name, first, future),
        notes=(f"Skipped {count} occurrence(s) from {first} through {last} while Task {open_task} "
               f"was open. Next due: {future}"),
        payload={"skipped_count": count, "first_scheduled_for": first,
                 "last_scheduled_for": last, "next_due_on": future},
    )


def create_manual(schedule_name, request_source, priority=None, event_token=None):
    schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule_name)
    task = create_from_schedule(schedule.name, scheduled_for=now_datetime(),
                                request_source=request_source or "Manual Request",
                                generation_marker=event_token)
    if priority:
        task.db_set("priority", priority)
        task.priority = priority
    return task


def resolve_service_point(scan_value, session_token):
    """Resolve a permanent schedule/location identity to its current task occurrence."""
    schedule_name = _service_schedule_name(scan_value)
    schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule_name)
    profile, _session = require_operator(
        session_token, workstation=schedule.workstation
    )
    open_name = frappe.db.get_value(
        "CFG Kanban Task",
        {"task_schedule": schedule.name,
         "status": ["not in", ("Completed", "Cancelled", "Bypassed")]},
        "name", order_by="due_on asc, creation asc",
    )
    task = frappe.get_doc("CFG Kanban Task", open_name) if open_name else None
    generated = False
    if not task and schedule.active and schedule.next_due_on and \
            get_datetime(schedule.next_due_on) <= now_datetime():
        assert_responsibility(schedule.responsible_role, profile)
        require_operator(session_token, "task_start", workstation=schedule.workstation)
        task = create_from_schedule(schedule.name, scheduled_for=schedule.next_due_on)
        generated = bool(task)
        if not task:
            # A concurrent request or skip may have advanced the due time.
            schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule.name)
    task_data = None
    if task:
        # A scan grants status discovery only; detailed evidence and actions keep their own gates.
        task_data = task.as_dict() if can_view_service_task(task, profile) else {"name": task.name}
    return {
        "schedule": schedule.as_dict(),
        "task": task_data,
        "generated": generated,
        "operator": profile.employee,
        "message": ("Current Service Task resolved" if task else
                    f"No task is due. Next due: {schedule.next_due_on or 'not scheduled'}"),
    }


def disposition_task(task_name, session_token, disposition, reason):
    task = _locked_task(task_name)
    profile, session = require_operator(session_token, "task_verify", workstation=task.workstation)
    if profile.kanban_role not in ("Supervisor", "Development Proxy"):
        frappe.throw("Only a Supervisor can cancel or bypass a Service Task occurrence")
    assert_service_task_access(task, profile)
    if task.get("adhoc_card"):
        from cfg_kanban.services.adhoc_tasks import assert_action
        assert_action(task, profile, "manage")
    if task.status in ("Completed", "Cancelled", "Bypassed"):
        frappe.throw(f"Task cannot be changed while it is {task.status}")
    if disposition not in ("Cancelled", "Bypassed"):
        frappe.throw("Unsupported supervisor disposition")
    if not (reason or "").strip():
        frappe.throw("Supervisor reason is required")
    cancel_task_action(task, session_token, reason)
    task.status = disposition
    task.supervisor_disposition = disposition
    task.disposition_by = profile.employee
    task.disposition_on = now_datetime()
    task.disposition_reason = reason
    _save_task(task)
    _task_event(f"Standalone Task {disposition}", task, profile, session, notes=reason)
    return task


def task_form(task_name, capture_on):
    task = frappe.get_doc("CFG Kanban Task", task_name)
    rows = _task_definitions(task, capture_on)
    return {"task": task.as_dict(), "fields": rows}


def start_task(task_name, session_token, values=None):
    task = _locked_task(task_name)
    profile, session = require_operator(session_token, "task_start", workstation=task.workstation)
    _validate_assignment(task, profile)
    if task.status == "In Progress":
        return task
    if task.status not in ("Planned", "Due", "Assigned", "Overdue"):
        frappe.throw(f"Task cannot start while it is {task.status}")
    _apply_values(task, "Start", values, profile.employee)
    task.status = "In Progress"
    task.assigned_employee = task.assigned_employee or profile.employee
    task.started_by = profile.employee
    task.started_on = now_datetime()
    _save_task(task)
    resolve_for_task_event(task, "On Task Start", session_token)
    _task_event("Standalone Task Started", task, profile, session)
    return task


def progress_task(task_name, session_token, values=None, notes=None, event_token=None, media_ids=None):
    task = _locked_task(task_name)
    profile, session = require_operator(session_token, None if task.get('adhoc_card') else "task_complete",
                                        workstation=task.workstation)
    _validate_execution_assignment(task, profile)
    if task.status not in ("In Progress", "Overdue", "Correction Required"):
        frappe.throw(f"Task progress cannot be reported while it is {task.status}")
    if not task.started_on:
        frappe.throw("Start the Service Task before reporting progress")
    update = None
    if task.get('adhoc_card'):
        from cfg_kanban.services import adhoc_tasks
        update = adhoc_tasks.prepare_update(task, profile, event_token, values, notes, media_ids)
        if update[3]:
            return task
    captured = _apply_values(task, "Progress", values, profile.employee)
    if update:
        adhoc_tasks.record_update(task, profile, *update[:3], notes, captured)
    task.progress_count = cint(task.progress_count) + 1
    task.last_progress_by = profile.employee
    task.last_progress_on = now_datetime()
    task.last_progress_summary = _progress_summary(captured, notes)
    _save_task(task)
    _task_event("Standalone Task Progress Reported", task, profile, session, notes=notes)
    return task


def complete_task(task_name, session_token, values=None, checklist_results=None, notes=None):
    task = _locked_task(task_name)
    profile, session = require_operator(session_token, "task_complete", workstation=task.workstation)
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import assert_action, member
        assert_action(task, profile, 'complete')
        if member(task, profile) != 'Owner' and not str(notes or '').strip():
            frappe.throw('A supervisor completion-on-behalf reason is required')
    else:
        _validate_execution_assignment(task, profile)
    if not task.started_on:
        frappe.throw("Start the Service Task before completing it")
    if task.status == "Completed":
        return task
    if task.status not in ("In Progress", "Overdue", "Correction Required"):
        frappe.throw(f"Task cannot complete while it is {task.status}")
    if (task.doctype_action_profile
            and task.doctype_action_trigger == "On Task Start"
            and not task.doctype_action_run):
        frappe.throw("Start this Service Task before completing its On Task Start action")
    _apply_values(task, "Complete", values, profile.employee)
    _assert_required_progress(task)
    _apply_checklist(task, checklist_results, profile.employee)
    task.completed_by = profile.employee
    task.completed_on = now_datetime()
    task.completion_notes = notes
    desired_status = "Awaiting Verification" if task.verification_required else "Completed"
    task.verification_status = "Pending" if task.verification_required else "Not Required"
    task.verified_by = None
    task.verified_on = None
    task.verification_notes = None
    resolve_for_task_event(task, "On Task Complete", session_token)
    gate_now = task.doctype_action_trigger in ("On Task Start", "On Task Complete")
    apply_required_gate(task, desired_status, gate_now=gate_now)
    _save_task(task)
    event_type = (
        "Standalone Task Pending Document Posting"
        if task.status == "Pending Document Posting"
        else "Standalone Task Completed"
        if task.status == "Completed"
        else "Standalone Task Awaiting Verification"
    )
    _task_event(event_type, task, profile, session, notes=notes if task.get('adhoc_card') else None)
    return task


def verify_task(task_name, session_token, values=None, notes=None):
    task = _locked_task(task_name)
    profile, session = require_operator(session_token, "task_verify", workstation=task.workstation)
    assert_service_task_access(task, profile)
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import assert_action
        assert_action(task, profile, 'verify')
    if task.status == "Completed":
        return task
    if task.status != "Awaiting Verification":
        frappe.throw(f"Task cannot be verified while it is {task.status}")
    if task.completed_by == profile.employee:
        frappe.throw("Task verification must be performed by a different operator")
    _apply_values(task, "Verify", values, profile.employee)
    task.verification_status = "Approved"
    task.verified_by = profile.employee
    task.verified_on = now_datetime()
    task.verification_notes = notes
    resolve_for_task_event(task, "After Supervisor Verification", session_token)
    apply_required_gate(task, "Completed", gate_now=True)
    _save_task(task)
    _task_event(
        "Standalone Task Pending Document Posting"
        if task.status == "Pending Document Posting"
        else "Standalone Task Verified",
        task, profile, session,
    )
    return task


def reject_task(task_name, session_token, notes):
    task = _locked_task(task_name)
    profile, session = require_operator(session_token, "task_verify", workstation=task.workstation)
    assert_service_task_access(task, profile)
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import assert_action
        assert_action(task, profile, 'verify')
    if task.status != "Awaiting Verification":
        frappe.throw(f"Task cannot be rejected while it is {task.status}")
    if task.completed_by == profile.employee:
        frappe.throw("Task verification must be performed by a different operator")
    if not (notes or "").strip():
        frappe.throw("Verification remarks are required when a task is rejected")
    task.status = "Correction Required"
    task.verification_status = "Rejected"
    task.verified_by = profile.employee
    task.verified_on = now_datetime()
    task.verification_notes = notes
    _save_task(task)
    _task_event("Standalone Task Verification Rejected", task, profile, session,
                notes=notes)
    return task


def update_overdue_tasks():
    current = now_datetime()
    names = frappe.get_all(
        "CFG Kanban Task",
        filters={"status": ["in", ("Planned", "Due", "Assigned", "In Progress")],
                 "due_on": ["<", current]}, pluck="name",
    )
    for name in names:
        frappe.db.set_value("CFG Kanban Task", name, "status", "Overdue")
    return names


def _apply_values(task, capture_on, supplied, employee):
    rows = _task_definitions(task, capture_on)
    supplied = frappe.parse_json(supplied) if isinstance(supplied, str) else (supplied or [])
    validate_values(rows, supplied)
    existing = {row.field_key: row for row in task.execution_values
                if row.capture_on == capture_on}
    captured = normalized_values(rows, supplied)
    for value in captured:
        value.update({"capture_on": capture_on, "captured_by": employee,
                      "captured_on": now_datetime()})
        if capture_on == "Progress":
            task.append("execution_values", value)
        elif value["field_key"] in existing:
            existing[value["field_key"]].update(value)
        else:
            task.append("execution_values", value)
    return captured


def _progress_summary(captured, notes=None):
    parts = []
    for row in captured:
        value = row["value"]
        if row.get("unit"):
            value = f"{value} {row['unit']}"
        parts.append(f"{row.get('label') or row['field_key']}: {value}")
    if (notes or "").strip():
        parts.append(f"Notes: {notes.strip()}")
    return "; ".join(parts) or "Progress reported without measurements or notes"


def _assert_required_progress(task):
    rows = _task_definitions(task, "Progress")
    progress = [row for row in task.execution_values if row.capture_on == "Progress"]
    # Progress evidence is append-only. Use the latest recorded controller answers
    # for visibility, retaining the existing at-least-one valid measurement rule.
    required = {row.field_key: row for row in visible_definitions(rows, progress) if row.mandatory}
    if not required:
        return
    captured = set()
    for value in progress:
        if value.value in (None, ""):
            continue
        definition = required.get(value.field_key)
        if definition and not (definition.field_type == "Check" and not cint(value.value)):
            captured.add(value.field_key)
    missing = [row.label for key, row in required.items() if key not in captured]
    if missing:
        frappe.throw("Report mandatory Progress fields before completing this task: "
                     + ", ".join(missing))


def _apply_checklist(task, supplied, employee):
    expected = [line.strip() for line in (task.checklist or "").splitlines() if line.strip()]
    supplied = frappe.parse_json(supplied) if isinstance(supplied, str) else (supplied or [])
    completed = {row.get("item") for row in supplied if cint(row.get("completed"))}
    missing = [item for item in expected if item not in completed]
    if missing:
        frappe.throw("Complete all checklist items: " + ", ".join(missing))
    task.checklist_results = frappe.as_json(supplied)
    task.set("checklist_evidence", [])
    captured_on = now_datetime()
    for index, item in enumerate(expected, start=1):
        task.append("checklist_evidence", {
            "item_key": f"item_{index}", "item": item, "result": "Pass",
            "captured_by": employee, "captured_on": captured_on,
        })


def _next_due(schedule, base):
    if schedule.trigger_type == "Calendar Schedule":
        return add_to_date(base, days=schedule.calendar_repeat_days or 1)
    value = schedule.interval_value or 1
    kwargs = {"hours": value}
    if schedule.interval_unit == "Days":
        kwargs = {"days": value}
    elif schedule.interval_unit == "Weeks":
        kwargs = {"days": value * 7}
    elif schedule.interval_unit == "Months":
        kwargs = {"months": value}
    return add_to_date(base, **kwargs)


def _service_schedule_name(value):
    value = (value or "").strip()
    marker = "CFG:SERVICE:SCHEDULE:"
    if value.upper().startswith(marker):
        value = value[len(marker):]
    if not value or not frappe.db.exists("CFG Kanban Task Schedule", value):
        frappe.throw("Permanent Service Point QR is not recognised")
    return value


def _is_skipped_holiday(schedule, scheduled_for):
    if schedule.holiday_policy != "Skip Listed Holidays" or not schedule.holiday_list:
        return False
    return bool(frappe.db.exists(
        "Holiday", {"parent": schedule.holiday_list,
                    "holiday_date": get_datetime(scheduled_for).date()}
    ))


def _task_event(event_type, task, profile, session, notes=None):
    record(event_type, reference_doctype=task.doctype, reference_name=task.name,
           standalone_task=task.name, operator=profile.employee,
           operator_session=session.name, terminal_user=session.terminal_user,
           action_run=task.doctype_action_run,
           notes=notes, payload=dict(assignment=task_assignments.facts(task), actor_kanban_role=profile.kanban_role))


def _validate_assignment(task, profile):
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import assert_action
        return assert_action(task, profile, 'start')
    assert_service_task_access(task, profile)


def _validate_execution_assignment(task, profile):
    assert_service_task_execution_access(task, profile)


def _locked_task(name):
    mobile = getattr(getattr(frappe, 'local', None), 'cfg_mobile_actor', None)
    if mobile:
        # Serialize actions from independently paired phones, including scheduled
        # tasks, then recheck the latest assignment before any progress/write.
        from cfg_kanban.services import mobile_identity, mobile_operations
        if mobile_identity.ACTOR.get() is not mobile:
            frappe.throw('Invalid private mobile Task context', frappe.PermissionError)
        task = frappe.get_doc("CFG Kanban Task", name, for_update=True)
        mobile_operations._task(mobile, name, detail=True, document=task)
        if task.get('doctype_action_profile'):
            frappe.throw('Linked ERP Task actions require the shared terminal in Mobile Phase 1', frappe.PermissionError)
        return task
    # Reassignment and execution must observe the same locked occurrence.
    return frappe.get_doc("CFG Kanban Task", name, for_update=True)


def _save_task(task):
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import save
        return save(task)
    with task_assignments.controlled_write():
        return task.save(ignore_permissions=True)


def _task_definitions(task, stage):
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import definitions
        return definitions(task, stage)
    return standalone_definitions(task.task_schedule, stage) if task.task_schedule else []
