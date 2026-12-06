import frappe
from frappe.utils import cint


def responsibility_names(profile):
    return {row.responsibility for row in profile.responsibilities if row.responsibility}


def can_view_all_service_tasks(profile):
    return bool(
        profile.kanban_role in ("Supervisor", "Development Proxy")
        and cint(profile.get("view_all_responsibilities"))
    )


def workstation_allowed(workstation, profile):
    allowed = {row.workstation for row in profile.allowed_workstations if row.workstation}
    return bool(not workstation or not allowed or workstation in allowed)


def responsibility_allowed(responsible_role, profile):
    responsibilities = responsibility_names(profile)
    return bool(
        can_view_all_service_tasks(profile)
        or not responsible_role
        or responsible_role in responsibilities
    )


def supervisor_assistance_scope_allowed(responsible_role, profile):
    """Require an explicit matching responsibility for role-specific assistance."""
    return bool(
        can_view_all_service_tasks(profile)
        or not responsible_role
        or responsible_role in responsibility_names(profile)
    )


def personnel_company_allowed(task, profile):
    if not task.get('assigned_supervisor'):
        return True
    from cfg_kanban.services.adhoc_tasks import company_allowed
    return company_allowed(profile, task.company, task.responsible_role)


def can_access_service_task(task, profile):
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import access
        return access(task, profile, detail=True)
    if not personnel_company_allowed(task, profile) or not workstation_allowed(task.workstation, profile):
        return False
    if task.assigned_employee == profile.employee:
        return True
    if not responsibility_allowed(task.responsible_role, profile):
        return False
    if not task.assigned_employee:
        return True
    if can_view_all_service_tasks(profile):
        return True
    return bool(
        task.status == "Awaiting Verification"
        and cint(profile.get("can_verify_tasks"))
        and profile.kanban_role in ("Supervisor", "Development Proxy")
    )


def can_assist_service_task(task, profile, assigned_operator_role=None):
    """Allow a scoped Supervisor to help execute work already started by an operator."""
    if task.get('adhoc_card'):
        return False
    if (
        profile.kanban_role not in ("Supervisor", "Development Proxy")
        or not personnel_company_allowed(task, profile)
        or not task.assigned_employee
        or not task.started_on
        or task.status not in ("In Progress", "Overdue", "Correction Required")
        or not workstation_allowed(task.workstation, profile)
        or not supervisor_assistance_scope_allowed(task.responsible_role, profile)
    ):
        return False
    if assigned_operator_role is None:
        assigned_operator_role = frappe.db.get_value(
            "CFG Kanban Operator Profile",
            {"employee": task.assigned_employee, "active": 1},
            "kanban_role",
        )
    return assigned_operator_role in ("Operator", "Senior Operator")


def can_view_service_task(task, profile, assigned_operator_role=None):
    """Permit scoped visibility without granting full control of another operator's task."""
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import access
        return access(task, profile)
    standard = bool(
        can_access_service_task(task, profile)
        or can_assist_service_task(task, profile, assigned_operator_role)
    )
    if standard or not task.get('assigned_supervisor'):
        return standard
    from cfg_kanban.services.task_assignments import can_monitor
    return can_monitor(task, profile)


def assert_service_task_execution_access(task, profile):
    """Authorize progress/completion while preserving assignment and disposition controls."""
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import assert_action
        return assert_action(task, profile, 'progress')
    if can_access_service_task(task, profile) or can_assist_service_task(task, profile):
        return
    assert_service_task_access(task, profile)


def assert_service_task_access(task, profile):
    if can_access_service_task(task, profile):
        return
    if task.assigned_employee and task.assigned_employee != profile.employee:
        frappe.throw(
            f"Task is assigned to Employee {task.assigned_employee}. "
            "Enable View All Service Tasks for controlled Supervisor access."
        )
    frappe.throw("Operator is not assigned to this Task responsibility")


def assert_responsibility(responsible_role, profile):
    if not responsibility_allowed(responsible_role, profile):
        frappe.throw("Operator is not assigned to this Task responsibility")
