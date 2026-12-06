"""Employee-based Task responsibility; assignment never grants execution authority.

Schedule/Card defaults apply only to new occurrences. Original assignment facts and
existing Kanban Events preserve the distinction from the employees doing the work.
"""
from contextlib import contextmanager
from contextvars import ContextVar

import frappe
from frappe.utils import now_datetime

TASK = 'CFG Kanban Task'
TERMINAL = ('Completed', 'Cancelled', 'Bypassed')
WRITING = ContextVar('cfg_task_personnel_write', default=False)
PROTECTED = ('assigned_supervisor', 'original_assigned_employee',
             'original_assigned_supervisor', 'personnel_snapshot_on')


class AssignmentError(frappe.ValidationError):
    pass


@contextmanager
def controlled_write():
    mark = WRITING.set(True)
    try:
        yield
    finally:
        WRITING.reset(mark)


def scoped(profile, scope):
    from cfg_kanban.services.adhoc_tasks import company_allowed
    from cfg_kanban.services.task_access import responsibility_allowed, workstation_allowed
    return bool(profile.active and company_allowed(profile, scope.company, scope.responsible_role)
                and responsibility_allowed(scope.responsible_role, profile)
                and workstation_allowed(scope.workstation, profile))


def person(employee, scope, supervisor=False):
    name = frappe.db.get_value('CFG Kanban Operator Profile',
                               {'employee': employee, 'active': 1}, 'name') if employee else None
    profile = frappe.get_doc('CFG Kanban Operator Profile', name) if name else None
    if not profile or not scoped(profile, scope) or (supervisor and profile.kanban_role != 'Supervisor'):
        label = 'Follow-up Supervisor' if supervisor else 'Assigned Operator'
        frappe.throw(label+' needs an active Kanban profile within this Company, responsibility and workstation', AssignmentError)
    return profile


def validate(scope, required=True):
    if scope.get('assigned_employee'):
        person(scope.assigned_employee, scope)
    if scope.get('assigned_supervisor'):
        person(scope.assigned_supervisor, scope, supervisor=True)
    elif required:
        frappe.throw('Assign a Follow-up Supervisor on Task Schedule '+str(scope.name or '')+' before generating work', AssignmentError)


def schedule_values(schedule):
    validate(schedule)
    return dict(assigned_employee=schedule.get('assigned_employee'),
                assigned_supervisor=schedule.assigned_supervisor,
                original_assigned_employee=schedule.get('assigned_employee'),
                original_assigned_supervisor=schedule.assigned_supervisor,
                personnel_snapshot_on=now_datetime())


def snapshot(task):
    if not task.get('personnel_snapshot_on'):
        task.original_assigned_employee = task.get('assigned_employee')
        task.original_assigned_supervisor = task.get('assigned_supervisor')
        task.personnel_snapshot_on = now_datetime()


def facts(task):
    return {key: task.get(key) for key in ('assigned_employee', *PROTECTED)}


def validate_task(task):
    if WRITING.get():
        return
    previous = None if task.is_new() else task.get_doc_before_save()
    protected = (*PROTECTED, 'assigned_employee') if task.get('personnel_snapshot_on') else PROTECTED
    if any((task.get(key) or None) != (previous.get(key) or None if previous else None) for key in protected):
        frappe.throw('Use the Service Task Panel to change follow-up responsibility with a reason', frappe.PermissionError)


def can_monitor(task, profile):
    # Preserve legacy access where no named follow-up assignment exists.
    return bool(task.get('assigned_supervisor') and profile.kanban_role == 'Supervisor' and scoped(profile, task))


def can_manage(task, profile):
    return bool(profile.kanban_role == 'Supervisor' and profile.get('can_verify_tasks')
                and task.status not in TERMINAL and scoped(profile, task))


def choices(scope):
    people, supervisors = [], []
    for row in frappe.get_all('CFG Kanban Operator Profile', filters={'active': 1}, fields=['name', 'employee']):
        profile = frappe.get_doc('CFG Kanban Operator Profile', row.name)
        if not scoped(profile, scope):
            continue
        item = dict(employee=profile.employee,
                    name=frappe.db.get_value('Employee', profile.employee, 'employee_name') or profile.employee)
        people.append(item)
        if profile.kanban_role == 'Supervisor':
            supervisors.append(item)
    return dict(people=people, supervisors=supervisors)


@frappe.whitelist()
def team_context(task_name, operator_session_token):
    from cfg_kanban.services.operator_auth import require_operator
    profile, _session = require_operator(operator_session_token, 'task_verify')
    task = frappe.get_doc(TASK, task_name)
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import team_context as adhoc_context
        return adhoc_context(task_name, operator_session_token)
    if not can_manage(task, profile):
        frappe.throw('Only a scoped Supervisor can change an open Service Task assignment', frappe.PermissionError)
    return dict(**choices(task), assigned_employee=task.assigned_employee,
                assigned_supervisor=task.get('assigned_supervisor'), modified=str(task.modified))


@frappe.whitelist()
def reassign(task_name, assigned_employee, assigned_supervisor, reason, expected_modified, operator_session_token, helpers=None):
    from cfg_kanban.services.operator_auth import require_operator
    from cfg_kanban.services.events import record
    profile, session = require_operator(operator_session_token, 'task_verify')
    task = frappe.get_doc(TASK, task_name, for_update=True)
    if task.get('adhoc_card'):
        from cfg_kanban.services.adhoc_tasks import reassign as adhoc_reassign
        return adhoc_reassign(task_name,assigned_employee,helpers if helpers is not None else [r.employee for r in task.adhoc_helpers],
                             reason,expected_modified,operator_session_token,assigned_supervisor=assigned_supervisor)
    if not can_manage(task, profile):
        frappe.throw('Only a scoped Supervisor can change an open scheduled Task assignment', frappe.PermissionError)
    if not str(reason or '').strip() or str(task.modified) != str(expected_modified):
        frappe.throw('A reason and the current Task revision are required')
    if helpers:
        frappe.throw('Named helpers belong to Ad Hoc assignments; scheduled Tasks keep their normal team workflow')
    if (task.assigned_employee or '') == (assigned_employee or '') and task.get('assigned_supervisor') == assigned_supervisor:
        return dict(task=task.name, modified=str(task.modified))
    if task.started_on and not assigned_employee:
        frappe.throw('Started work must retain a named responsible operator')
    scope = frappe._dict(company=task.company, workstation=task.workstation,
                         responsible_role=task.responsible_role, name=task.name,
                         assigned_employee=assigned_employee or None, assigned_supervisor=assigned_supervisor)
    validate(scope)
    snapshot(task)
    before = facts(task)
    task.assigned_employee = assigned_employee or None
    task.assigned_supervisor = assigned_supervisor
    with controlled_write():
        task.save(ignore_permissions=True)
    record('Standalone Task Reassigned', reference_doctype=TASK, reference_name=task.name,
           standalone_task=task.name, operator=profile.employee, operator_session=session.name,
           terminal_user=session.terminal_user, notes=reason,
           payload=dict(previous=before, assignment=facts(task)))
    return dict(task=task.name, modified=str(task.modified))
