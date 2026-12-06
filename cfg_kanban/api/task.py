import hashlib

import frappe
from frappe.utils import cint, now_datetime

from cfg_kanban.services.operator_auth import require_operator
from cfg_kanban.services.doctype_action_runs import _scan_identity
from cfg_kanban.services.media import list_reference_media
from cfg_kanban.services.standalone_tasks import (complete_task, create_manual, start_task,
                                                  disposition_task, reject_task, resolve_service_point,
                                                  progress_task, task_form, verify_task)
from cfg_kanban.services.printing import get_qr_svg
from cfg_kanban.services import task_assignments
from cfg_kanban.services.task_access import (
    assert_responsibility,
    assert_service_task_access,
    assert_service_task_execution_access,
    can_access_service_task,
    can_assist_service_task,
    can_view_service_task,
    can_view_all_service_tasks,
    responsibility_names,
    workstation_allowed,
)


@frappe.whitelist()
def get_open_tasks(operator_session_token=None, service_card=None, scanned_task=None):
    profile, _session = require_operator(operator_session_token)
    filters = {"status": ["not in", ("Completed", "Cancelled", "Bypassed")]}
    if service_card and scanned_task:
        frappe.throw("Select one Service Card or one exact Service Task")
    if service_card:
        card = _service_identity_card(service_card)
        fieldname, value = _service_card_scope(card)
        filters[fieldname] = value
        if card.company:
            filters["company"] = card.company
    if scanned_task:
        filters["name"] = scanned_task
        if frappe.db.get_value("CFG Kanban Task", scanned_task, "adhoc_card"):
            # Exact Task identity can reopen its completion audit; the queue stays open-only.
            filters.pop("status", None)
    explicit_scan = bool(service_card or scanned_task)
    fields = ["name", "task_name", "task_category", "status", "priority", "requested_on",
                "due_on", "assigned_employee", "assigned_supervisor", "workstation", "asset", "location",
                "verification_required", "task_schedule", "trigger_type", "started_on",
                "responsible_role", "progress_count", "last_progress_by",
                "last_progress_on", "last_progress_summary", "verification_notes",
                "verified_by", "verified_on", "modified", "doctype_action_profile",
                "doctype_action_trigger", "doctype_action_required",
                "doctype_action_run", "adhoc_card", "company"]
    rows = frappe.get_all(
        "CFG Kanban Task", filters=filters,
        fields=fields,
        order_by="priority desc, due_on asc, creation asc", limit_page_length=0,
    )
    if service_card or scanned_task:
        known = {row.name for row in rows}
        extra = frappe.get_all('CFG Kanban Task', filters={'adhoc_card': ['is', 'set'],
            'status': ['not in', ('Completed', 'Cancelled', 'Bypassed')]}, fields=fields, limit_page_length=0)
        for row in extra:
            if row.get('adhoc_card') and row.name not in known:
                from cfg_kanban.services.adhoc_tasks import member
                if member(frappe.get_doc('CFG Kanban Task', row.name), profile):
                    rows.append(row); known.add(row.name)
    assigned_employees = {row.assigned_employee for row in rows if row.assigned_employee}
    assigned_roles = {
        row.employee: row.kanban_role for row in frappe.get_all(
            "CFG Kanban Operator Profile",
            filters={"employee": ["in", list(assigned_employees)], "active": 1},
            fields=["employee", "kanban_role"],
        )
    } if assigned_employees else {}
    action_run_names = {row.doctype_action_run for row in rows if row.doctype_action_run}
    action_runs = {
        row.name: row for row in frappe.get_all(
            "CFG Kanban DocType Action Run",
            filters={"name": ["in", list(action_run_names)]},
            fields=["name", "operator_employee", "state", "source_event"],
        )
    } if action_run_names else {}
    visible = []
    references = []
    for row in rows:
        if row.get('adhoc_card'):
            from cfg_kanban.services.adhoc_tasks import projection
            item = projection(row, profile)
            if item:
                visible.append(item)
            continue
        if row.get('assigned_supervisor'):
            from cfg_kanban.services.adhoc_tasks import company_allowed
            if not company_allowed(profile,row.company,row.responsible_role):
                continue
        action_run = action_runs.get(row.doctype_action_run)
        row["doctype_action_state"] = action_run.state if action_run else None
        resume_flag = {
            "Task Start": "can_start",
            "Task Complete": "can_complete",
            "Supervisor Verification": "can_verify_tasks",
        }.get(action_run.source_event) if action_run else None
        row["can_resume_action"] = bool(
            action_run
            and action_run.operator_employee == profile.employee
            and workstation_allowed(row.workstation, profile)
            and resume_flag
            and cint(profile.get(resume_flag))
        )
        row["can_operate"] = can_access_service_task(row, profile)
        row["can_assist"] = can_assist_service_task(
            row, profile, assigned_roles.get(row.assigned_employee)
        )
        row["can_recover_action"] = bool(
            action_run
            and action_run.state in {"Posting", "Needs Reconciliation"}
            and profile.kanban_role in ("Supervisor", "Development Proxy")
            and cint(profile.get("can_override"))
            and (row.can_operate or row.can_assist)
        )
        row["monitor_only"] = not row.can_operate and not row.can_assist
        row['can_manage'] = task_assignments.can_manage(row, profile)
        row['can_assign'] = row['can_manage']
        row['can_verify'] = bool(row.can_operate and profile.get('can_verify_tasks'))
        row['can_view_detail'] = can_view_service_task(row, profile, assigned_roles.get(row.assigned_employee))
        row['assignment_role'] = 'Owner' if row.assigned_employee == profile.employee else 'Supervisor' if row.get('assigned_supervisor') == profile.employee else 'Available to team' if not row.assigned_employee else 'Team member'
        normal_view = row.can_resume_action or can_view_service_task(
            row, profile, assigned_roles.get(row.assigned_employee)
        )
        if normal_view:
            row["scan_view_only"] = False
            visible.append(row)
        elif explicit_scan and workstation_allowed(row.workstation, profile):
            # A physical identity opens status for reference, never grants execution/evidence access.
            row["scan_view_only"] = True
            references.append(row)
    visible.extend(references)
    employees = {row.get(key) for row in visible for key in ('assigned_employee', 'assigned_supervisor') if row.get(key)}
    names = {row.name: row.employee_name for row in frappe.get_all('Employee',
        filters={'name': ['in', list(employees)]}, fields=['name', 'employee_name'])} if employees else {}
    for row in visible:
        row['assigned_operator_name'] = names.get(row.assigned_employee) or row.assigned_employee or 'Unassigned'
        row['assigned_supervisor_name'] = names.get(row.get('assigned_supervisor')) or row.get('assigned_supervisor') or 'Unassigned'
    if any(row.get('adhoc_card') for row in visible):
        visible.sort(key=lambda row: (not bool(row.get('directly_assigned') or row.assigned_employee == profile.employee),
            str(row.due_on or '9999'), str(row.get('name') or '')))
    # Never hide a named assignment behind the legacy team-queue display cap.
    if any(row.get("adhoc_card") for row in visible):
        return visible
    return visible[:200]


def _service_card_scope(card):
    return {
        "Location Card": ("location", card.location_reference),
        "Task Card": ("adhoc_card", card.name) if card.get("adhoc_enabled") else ("task_schedule", card.task_schedule),
        "Asset Card": ("asset", card.asset),
    }[card.card_type]


def _service_identity_card(card_name):
    card = frappe.get_doc("CFG Kanban Card", card_name)
    if card.card_type not in ("Location Card", "Task Card", "Asset Card"):
        frappe.throw("Scan a Service Location, Task or Asset Card in the Service Task panel")
    if card.card_type == "Location Card" and card.location_purpose != "General Service Point":
        frappe.throw("Scan a General Service Point Location Card in the Service Task panel")
    if not card.active:
        frappe.throw("This Service Card is inactive")
    if card.blocked:
        frappe.throw("This Service Card is blocked")
    fieldname, value = _service_card_scope(card)
    if not (value or "").strip():
        label = {"location": "Location Reference", "task_schedule": "Task Schedule", "asset": "Asset"}[fieldname]
        frappe.throw(f"Set the {label} on this Service Card")
    return card


@frappe.whitelist()
def resolve_service_card_scan(scan_value, operator_session_token=None):
    """Classify a permanent service identity before credential fallback; never start work."""
    value = _scan_identity(scan_value)
    if not value:
        return {"matched": False}
    card_name = None
    for fieldname in ("qr_code", "uuid", "card_number", "name"):
        card_name = frappe.db.get_value(
            "CFG Kanban Card", {fieldname: value,
                                "card_type": ["in", ("Location Card", "Task Card", "Asset Card")]}, "name"
        )
        if card_name:
            break
    if not card_name:
        return {"matched": False}
    # Recognition before operator identification returns no Card or task data.
    if not operator_session_token:
        return {"matched": True, "requires_operator": True,
                "message": "Identify the operator first, then scan the Service Card again"}
    require_operator(operator_session_token)
    card = _service_identity_card(card_name)
    _fieldname, label = _service_card_scope(card)
    return {"matched": True, "card": {
        "name": card.name, "card_number": card.card_number, "card_type": card.card_type, "adhoc_enabled": bool(card.get("adhoc_enabled")),
        "location": card.location_reference, "label": label, "company": card.company,
    }}


@frappe.whitelist()
def get_service_tasks_live_revision(operator_session_token=None):
    """Return a cheap opaque change token without rebuilding the Service panel."""
    require_operator(operator_session_token, touch_activity=False)
    open_filters = {"status": ["not in", ("Completed", "Cancelled", "Bypassed")]}
    markers = [
        f"task:{frappe.db.get_value('CFG Kanban Task', {}, 'max(modified)') or ''}",
        f"open:{frappe.db.count('CFG Kanban Task', open_filters)}",
        f"action:{frappe.db.get_value('CFG Kanban DocType Action Run', {}, 'max(modified)') or ''}",
        f"access:{frappe.db.get_value('CFG Kanban Operator Profile', {}, 'max(modified)') or ''}",
    ]
    revision = hashlib.sha256("|".join(markers).encode("utf-8")).hexdigest()
    return {"revision": revision, "checked_at": now_datetime()}


@frappe.whitelist()
def get_request_schedules(operator_session_token=None):
    profile, _session = require_operator(operator_session_token, "task_start")
    if profile.kanban_role not in ("Senior Operator", "Supervisor", "Development Proxy"):
        frappe.throw("Only a Senior Operator or Supervisor can create an unplanned Service Task")
    rows = frappe.get_all(
        "CFG Kanban Task Schedule", filters={"active": 1},
        fields=["name", "schedule_name", "task_name", "task_category", "trigger_type",
                "priority", "workstation", "asset", "location", "responsible_role"],
        order_by="task_name asc, schedule_name asc", limit_page_length=200,
    )
    if can_view_all_service_tasks(profile) or not responsibility_names(profile):
        return rows
    return [row for row in rows
            if not row.responsible_role or row.responsible_role in responsibility_names(profile)]


@frappe.whitelist()
def supervisor_request_task(schedule_name, request_source, priority=None, event_token=None,
                            operator_session_token=None):
    schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule_name)
    profile, _session = require_operator(
        operator_session_token, "task_start", workstation=schedule.workstation
    )
    if profile.kanban_role not in ("Senior Operator", "Supervisor", "Development Proxy"):
        frappe.throw("Only a Senior Operator or Supervisor can create an unplanned Service Task")
    assert_responsibility(schedule.responsible_role, profile)
    task = create_manual(schedule_name, request_source, priority, event_token)
    if not can_view_service_task(task, profile):
        assert_service_task_access(task, profile)
    return task.as_dict()


@frappe.whitelist()
def request_task(schedule_name, request_source, priority=None, event_token=None,
                 operator_session_token=None):
    schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule_name)
    profile = None
    if operator_session_token:
        profile, _session = require_operator(
            operator_session_token, "task_start", workstation=schedule.workstation
        )
        assert_responsibility(schedule.responsible_role, profile)
    else:
        frappe.only_for(("Manufacturing Manager", "System Manager"))
    task = create_manual(schedule_name, request_source, priority, event_token)
    if profile and not can_view_service_task(task,profile):
        assert_service_task_access(task, profile)
    return task.as_dict()


@frappe.whitelist()
def get_task_form(task_name, capture_on="Complete", operator_session_token=None):
    task = frappe.get_doc("CFG Kanban Task", task_name)
    action = {"Start": "task_start", "Verify": "task_verify"}.get(capture_on, "task_complete")
    if task.get('adhoc_card'):
        action = None if capture_on == 'Progress' else action
    profile, _session = require_operator(
        operator_session_token, action, workstation=task.workstation
    )
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import assert_action
        if capture_on not in ('Start', 'Progress', 'Complete', 'Verify'):
            frappe.throw('Select a supported capture stage')
        assert_action(task, profile, capture_on.lower())
    elif capture_on in ("Progress", "Complete"):
        assert_service_task_execution_access(task, profile)
    else:
        assert_service_task_access(task, profile)
    result = task_form(task_name, capture_on)
    result["media"] = list_reference_media("CFG Kanban Task", task.name,
                                           permission_checked=True)
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_task_media import gallery
        result['media'] = gallery(task.name, operator_session_token)
    return result


@frappe.whitelist()
def get_task_progress(task_name, operator_session_token=None):
    task = frappe.get_doc("CFG Kanban Task", task_name)
    profile, _session = require_operator(operator_session_token, workstation=task.workstation)
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import assert_action
        assert_action(task, profile, 'view')
    elif not can_view_service_task(task, profile):
        assert_service_task_access(task, profile)
    rows = [row.as_dict() for row in task.execution_values if row.capture_on == "Progress"]
    rows.sort(key=lambda row: str(row.get("captured_on") or ""), reverse=True)
    events = frappe.get_all(
        "CFG Kanban Event",
        filters={"standalone_task": task.name,
                 "event_type": "Standalone Task Progress Reported"},
        fields=["event_datetime", "operator", "notes", "reference_name"],
        order_by="event_datetime desc", limit_page_length=100,
    )
    result = {
        "task": task.name,
        "progress_count": task.progress_count or 0,
        "last_progress_by": task.last_progress_by,
        "last_progress_on": task.last_progress_on,
        "last_progress_summary": task.last_progress_summary,
        "values": rows,
        "events": events,
        "updates": [row.as_dict() for row in task.get("adhoc_updates") or []],
    }
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_task_media import gallery
        result['media'] = gallery(task.name, operator_session_token)
    return result


@frappe.whitelist()
def start(task_name, operator_session_token, values=None, notes=None):
    return start_task(task_name, operator_session_token, values).as_dict()


@frappe.whitelist()
def progress(task_name, operator_session_token, values=None, notes=None, event_token=None, media_ids=None):
    return progress_task(task_name, operator_session_token, values, notes, event_token, media_ids).as_dict()


@frappe.whitelist()
def complete(task_name, operator_session_token, values=None, checklist_results=None, notes=None):
    return complete_task(task_name, operator_session_token, values,
                         checklist_results, notes).as_dict()


@frappe.whitelist()
def verify(task_name, operator_session_token, values=None, notes=None):
    return verify_task(task_name, operator_session_token, values, notes).as_dict()


@frappe.whitelist()
def reject(task_name, operator_session_token, notes):
    return reject_task(task_name, operator_session_token, notes).as_dict()


@frappe.whitelist()
def resolve_service_scan(scan_value, operator_session_token):
    return resolve_service_point(scan_value, operator_session_token)


@frappe.whitelist()
def get_service_point_label(schedule_name):
    frappe.only_for(("Manufacturing Manager", "System Manager"))
    schedule = frappe.get_doc("CFG Kanban Task Schedule", schedule_name)
    payload = schedule.service_point_code or f"CFG:SERVICE:SCHEDULE:{schedule.name}"
    return {"schedule": schedule.as_dict(), "payload": payload, "qr_svg": get_qr_svg(payload)}


@frappe.whitelist()
def supervisor_disposition(task_name, disposition, reason, operator_session_token):
    return disposition_task(task_name, operator_session_token, disposition, reason).as_dict()
