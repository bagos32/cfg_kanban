"""One-off assignments from a permanent Task Card; no manufacturing/stock posting.

Card -> Task lock order serializes publishing. Only published nonterminal tasks
occupy capacity. A server-only ContextVar protects direct DocType writes.
"""
import json
from contextlib import contextmanager
from contextvars import ContextVar
from html import escape

import frappe
from frappe.utils import cint, get_datetime, now_datetime

from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.operator_auth import require_operator
from cfg_kanban.services.events import record
from cfg_kanban.services import task_assignments

TASK = 'CFG Kanban Task'
CARD = 'CFG Kanban Card'
DRAFT = 'Ad Hoc Draft'
TERMINAL = ('Completed', 'Cancelled', 'Bypassed')
WRITING = ContextVar('cfg_adhoc_task_write', default=False)
MAX_PHOTOS = 10
MAX_PHOTO_BYTES = 10 * 1024 * 1024
POLICY_FIELDS = ('company', 'workstation', 'adhoc_default_responsibility',
                 'adhoc_launch_responsibility', 'adhoc_launch_authority', 'adhoc_active_limit',
                 'adhoc_instruction_photos', 'adhoc_progress_photos',
                 'adhoc_photo_max_mb', 'adhoc_verification_required',
                 'adhoc_voice_enabled', 'adhoc_voice_seconds', 'adhoc_voice_max_mb')


def deny(message):
    frappe.throw(message, frappe.PermissionError)


@contextmanager
def controlled_write():
    marker = WRITING.set(True)
    try:
        yield
    finally:
        WRITING.reset(marker)


def save(task):
    with controlled_write(), task_assignments.controlled_write():
        task.save(ignore_permissions=True)
    return task


def company_allowed(profile, company, responsibility=None, _facts=None):
    """Employee company or an explicit current cross-company Kanban authority."""
    employee = _facts['employee'] if _facts is not None else frappe.db.get_value('Employee', profile.employee, ['company', 'status'], as_dict=True)
    if not profile.active or not employee or employee.status != 'Active':
        return False
    if employee.company != company:
        from cfg_kanban.services.authority import resolve_authorities
        authority = resolve_authorities(profile, dict(company=company, responsibility=responsibility), include_legacy=False)
        if not any(row['company'] == company and row['capabilities'] for row in authority['roles']):
            return False
    allowed = _facts['allowed'] if _facts is not None else frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(frappe.session.user).get('Company', []), TASK)
    return not allowed or company in allowed


def assignment_scope(profile, company, responsibility, workstation=None):
    """Named helpers need Company/workstation scope, independently of team membership."""
    from cfg_kanban.services.task_access import workstation_allowed
    return bool(company_allowed(profile, company, responsibility) and workstation_allowed(workstation, profile))


def scoped(profile, company, responsibility, workstation=None):
    from cfg_kanban.services.task_access import workstation_allowed, responsibility_names, can_view_all_service_tasks
    return bool(company_allowed(profile, company, responsibility)
        and workstation_allowed(workstation, profile)
        and (responsibility in responsibility_names(profile) or can_view_all_service_tasks(profile)))


def supervisor(task, profile):
    return bool(profile.kanban_role == 'Supervisor'
        and scoped(profile, task.company, task.responsible_role, task.workstation))


def member(task, profile):
    if not assignment_scope(profile, task.company, task.responsible_role, task.workstation):
        return None
    if task.assigned_employee == profile.employee and scoped(profile, task.company, task.responsible_role, task.workstation):
        return 'Owner'
    if any(row.employee == profile.employee for row in task.get('adhoc_helpers') or []):
        return 'Helper'
    return None


def access(task, profile, detail=False):
    if task.status == DRAFT:
        return supervisor(task, profile)
    if member(task, profile) or supervisor(task, profile):
        return True
    return not detail and scoped(profile, task.company, task.responsible_role, task.workstation)


def assert_action(task, profile, action):
    if action in ('instructions', 'view', 'manage') and task.status == DRAFT and supervisor(task, profile):
        return
    if task.status == DRAFT:
        deny('This unpublished Ad Hoc Task is private to its authorized supervisors')
    direct = member(task, profile)
    chief = supervisor(task, profile)
    can_start = bool(direct and profile.get('can_start') and scoped(profile, task.company, task.responsible_role, task.workstation))
    can_report = direct == 'Helper' or bool(direct == 'Owner' and profile.get('can_start'))
    allowed = {
        'view': bool(direct or chief),
        'start': can_start,
        'progress': can_report,
        'media': can_report,
        'complete': direct == 'Owner' or chief,
        'verify': chief,
        'manage': chief,
    }.get(action, False)
    if not allowed:
        deny('This Ad Hoc Task action requires its named operator/helper or an authorized supervisor')


def _card(name, profile, lock=False):
    card = frappe.get_doc(CARD, name, **({'for_update': True} if lock else {}))
    if card.card_type != 'Task Card' or not card.get('adhoc_enabled') or not card.active or card.blocked:
        deny('Select an active, unblocked Ad Hoc Task Card')
    responsibility = card.adhoc_launch_responsibility or card.adhoc_default_responsibility
    if profile.kanban_role != 'Supervisor' or not scoped(profile, card.company, responsibility, card.workstation):
        deny('Only a supervisor authorized for this Card company and launch scope may assign work')
    from cfg_kanban.services.authority import has_authority_role
    if not has_authority_role(profile, card.adhoc_launch_authority,
            dict(company=card.company, responsibility=responsibility, workstation=card.workstation)):
        deny('This Card requires its configured launch authority')
    return card


def _active(card):
    # Current locking read, not a repeatable-read snapshot from before the Card lock.
    return frappe.db.sql('''SELECT name FROM `tabCFG Kanban Task`
        WHERE adhoc_card=%s AND status NOT IN (%s,%s,%s,%s) FOR UPDATE''',
        (card.name, DRAFT, *TERMINAL), as_dict=True)


def _snapshot(card, preset=None):
    data = {key: card.get(key) for key in POLICY_FIELDS}
    data.update(fields=[], checklist='', preset=preset or None)
    if preset:
        if preset not in {row.task_schedule for row in card.get('adhoc_reporting_presets') or []}:
            deny('Select a reporting preset allowed by this Card')
        schedule = frappe.get_doc('CFG Kanban Task Schedule', preset)
        if not schedule.active or schedule.company != card.company:
            deny('Reporting preset must be active and belong to the Card company')
        if schedule.get('doctype_action_profile'):
            frappe.throw('Choose a reporting-only preset; ERP action schedules retain their existing workflow')
        from cfg_kanban.services.dynamic_forms import FIELD_COLUMNS
        data.update(fields=[{key: row.get(key) for key in FIELD_COLUMNS}
            for row in schedule.task_field_definitions], checklist=schedule.checklist or '',
            preset_revision=str(schedule.modified),
            adhoc_verification_required=bool(card.adhoc_verification_required or schedule.require_supervisor_verification))
    return data


def definitions(task, stage):
    return [frappe._dict(row) for row in json.loads(task.adhoc_snapshot or '{}').get('fields', [])
            if row['capture_on'] == stage]


def _team(card, values):
    owner = str(values.get('assigned_employee') or '').strip()
    helpers = values.get('helpers') or []
    if not isinstance(helpers, list) or len(helpers) > 20 or any(not isinstance(x, str) or not x.strip() for x in helpers):
        frappe.throw('Select at most twenty named helpers')
    if len(set(helpers)) != len(helpers) or owner in helpers:
        frappe.throw('Helpers must be distinct and cannot include the operator in charge')
    role = values.get('responsible_role') or card.adhoc_default_responsibility
    if not role or not frappe.db.exists('CFG Kanban Responsibility', role):
        frappe.throw('Select a valid Team / Kanban Responsibility')
    names = {}
    for employee in [owner, *helpers]:
        profile_name = frappe.db.get_value('CFG Kanban Operator Profile', {'employee': employee, 'active': 1}, 'name')
        if not employee or not profile_name:
            frappe.throw('Every owner/helper needs an active Kanban Operator Profile')
        profile = frappe.get_doc('CFG Kanban Operator Profile', profile_name)
        if not assignment_scope(profile, card.company, role, card.workstation):
            deny('Owner/helper '+employee+' is outside the Task company or workstation')
        if employee == owner and not scoped(profile, card.company, role, card.workstation):
            deny('The operator in charge must belong to the Task responsibility')
        names[employee] = frappe.db.get_value('Employee', employee, 'employee_name') or employee
    return owner, helpers, role, names


def _values(card, raw):
    values = frappe.parse_json(raw) if isinstance(raw, str) else dict(raw or {})
    if not isinstance(values, dict):
        frappe.throw('Ad Hoc assignment details must be an object')
    allowed = {'task_name', 'brief', 'assigned_employee', 'assigned_supervisor', 'helpers', 'responsible_role', 'due_on',
               'priority', 'prerequisites', 'safety', 'handover', 'reporting_preset'}
    if set(values) - allowed:
        frappe.throw('Unsupported Ad Hoc Task fields')
    for key, limit in [('task_name', 140), ('brief', 2000), ('prerequisites', 4000), ('safety', 4000), ('handover', 4000)]:
        values[key] = str(values.get(key) or '').strip()
        if len(values[key]) > limit or (key == 'task_name' and not values[key]):
            frappe.throw('Enter '+key.replace('_', ' ')+' within '+str(limit)+' characters')
    values['priority'] = values.get('priority') or 'Normal'
    if values['priority'] not in ('Low', 'Normal', 'High', 'Urgent'):
        frappe.throw('Select a valid priority')
    values['due_on'] = str(get_datetime(values['due_on'])) if values.get('due_on') else None
    return values


def _event(kind, task, profile, session, payload=None, notes=None):
    record('Ad Hoc Task '+kind, standalone_task=task.name, reference_doctype=TASK,
        reference_name=task.name, operator=profile.employee, operator_session=session.name,
        terminal_user=session.terminal_user, payload=dict(payload or {}, assignment=task_assignments.facts(task), actor_kanban_role=profile.kanban_role), notes=notes)


def _preset_options(card):
    ids = [row.task_schedule for row in card.adhoc_reporting_presets]
    rows = frappe.get_all('CFG Kanban Task Schedule', filters={'name': ['in', ids], 'company': card.company},
                          fields=['name', 'schedule_name', 'task_name']) if ids else []
    titles = {row.name: str(row.schedule_name or row.task_name or row.name).strip() for row in rows}
    return [dict(value=name, label=(titles[name]+' · '+name) if titles.get(name) and titles[name] != name else name)
            for name in ids]


@frappe.whitelist()
def launch_context(operator_session_token, card_name=None):
    profile, _session = require_operator(operator_session_token, 'task_start')
    if profile.kanban_role != 'Supervisor':
        deny('Only a supervisor can launch Ad Hoc Tasks')
    cards = []
    names = [card_name] if card_name else frappe.get_all(CARD,
        filters={'card_type': 'Task Card', 'adhoc_enabled': 1, 'active': 1, 'blocked': 0}, pluck='name')
    for name in names:
        try:
            card = _card(name, profile)
        except frappe.PermissionError:
            if card_name:
                raise
            continue
        count = frappe.db.count(TASK, {'adhoc_card': name, 'status': ['not in', [DRAFT, *TERMINAL]]})
        cards.append(dict(name=card.name, label=card.card_number, company=card.company,
            default_responsibility=card.adhoc_default_responsibility, active_count=count,
            default_supervisor=card.get('adhoc_default_supervisor') or profile.employee,
            limit=card.adhoc_active_limit, remaining=max(0, cint(card.adhoc_active_limit)-count),
            instruction_photos=card.adhoc_instruction_photos, photo_max_mb=card.adhoc_photo_max_mb,
            presets=[row.task_schedule for row in card.adhoc_reporting_presets],
            preset_options=_preset_options(card) if card_name else None,
            voice_enabled=bool(card.get('adhoc_voice_enabled')), voice_seconds=cint(card.get('adhoc_voice_seconds') or 45),
            voice_max_mb=cint(card.get('adhoc_voice_max_mb') or 5)))
    people = []
    if card_name and cards:
        card = _card(card_name, profile)
        for row in frappe.get_all('CFG Kanban Operator Profile', filters={'active': 1}, fields=['name', 'employee']):
            person = frappe.get_doc('CFG Kanban Operator Profile', row.name)
            if company_allowed(person, card.company):
                people.append(dict(employee=person.employee,
                    name=frappe.db.get_value('Employee', person.employee, 'employee_name') or person.employee))
    scope = frappe._dict(company=card.company, workstation=card.workstation,
                         responsible_role=None) if card_name and cards else None
    supervisors = task_assignments.choices(scope)['supervisors'] if scope else []
    return dict(cards=cards, people=people, supervisors=supervisors,
                responsibilities=frappe.get_all('CFG Kanban Responsibility', pluck='name') if card_name else [])


@frappe.whitelist()
def save_draft(card_name, values, event_token, operator_session_token, expected_modified=None, task_name=None):
    profile, session = require_operator(operator_session_token, 'task_start')
    if not isinstance(event_token, str) or not 16 <= len(event_token) <= 128:
        frappe.throw('A stable launch request identity is required')
    card = _card(card_name, profile, lock=True)
    values = _values(card, values)
    owner, helpers, role, names = _team(card, values)
    if 'assigned_supervisor' not in values:
        values['assigned_supervisor'] = card.get('adhoc_default_supervisor') or profile.employee
    if values.get('assigned_supervisor'):
        task_assignments.person(values['assigned_supervisor'], frappe._dict(company=card.company,
            responsible_role=role, workstation=card.workstation), supervisor=True)
    if not scoped(profile, card.company, role, card.workstation):
        deny('Supervisor is outside the selected team scope')
    snapshot = _snapshot(card, values.get('reporting_preset'))
    key = canonical_key('adhoc-launch', card.name, profile.employee, event_token)
    name = task_name or frappe.db.get_value(TASK, {'generation_key': key}, 'name')
    digest = canonical_key('adhoc-draft', values)
    task = frappe.get_doc(TASK, name, for_update=True) if name else None
    if task:
        if task.adhoc_card != card.name or task.company != card.company or not supervisor(task, profile):
            deny('This draft belongs to another Card, Company or supervisor scope')
        if task.status != DRAFT or (task.adhoc_request_hash == digest and
                canonical_key('snapshot', snapshot) == canonical_key('snapshot', json.loads(task.adhoc_snapshot))):
            return dict(task=task.name, status=task.status, modified=str(task.modified))
        if str(task.modified) != str(expected_modified):
            frappe.throw('Draft changed; reopen it before editing')
    else:
        task = frappe.get_doc(dict(doctype=TASK, generation_key=key, status=DRAFT,
            task_category='Other', trigger_type='Ad Hoc', requested_on=now_datetime(),
            adhoc_card=card.name, adhoc_created_by=profile.employee))
    task.update(dict(task_name=values['task_name'], company=card.company, assigned_employee=owner,
        assigned_supervisor=values.get('assigned_supervisor'),
        adhoc_owner_name=names[owner], responsible_role=role, due_on=values['due_on'], priority=values['priority'],
        workstation=card.workstation, adhoc_brief=values['brief'], adhoc_prerequisites=values['prerequisites'],
        adhoc_safety=values['safety'], adhoc_handover=values['handover'],
        adhoc_reporting_preset=values.get('reporting_preset'), adhoc_snapshot=frappe.as_json(snapshot),
        adhoc_request_hash=digest, checklist=snapshot['checklist'],
        verification_required=snapshot['adhoc_verification_required'], verification_status='Not Required'))
    task.set('adhoc_helpers', [dict(employee=person, employee_name=names[person]) for person in helpers])
    task.instructions = ''.join('<h4>'+label+'</h4><p>'+escape(values[key]).replace('\n', '<br>')+'</p>'
        for key, label in [('brief', 'Task & Briefing'), ('prerequisites', 'Prerequisites'),
                           ('safety', 'Visible Safety Instructions'), ('handover', 'Handover / Post-work Instructions')]
        if values[key])
    with controlled_write(), task_assignments.controlled_write():
        task.save(ignore_permissions=True)
    _event('Draft Saved', task, profile, session)
    return dict(task=task.name, status=task.status, modified=str(task.modified))


@frappe.whitelist()
def publish(task_name, operator_session_token, expected_modified=None):
    profile, session = require_operator(operator_session_token, 'task_start')
    initial = frappe.get_doc(TASK, task_name)
    card = _card(initial.adhoc_card, profile, lock=True)
    task = frappe.get_doc(TASK, task_name, for_update=True)
    if not supervisor(task, profile):
        deny('Supervisor is outside this assignment scope')
    if task.status != DRAFT:
        if not task.adhoc_published_on:
            frappe.throw('This draft was closed without publication; launch a new assignment explicitly')
        return dict(task=task.name, status=task.status, already_published=True)
    if not expected_modified or str(task.modified) != str(expected_modified):
        frappe.throw('Draft changed; review the current assignment before publishing')
    missing = [label for field, label in [('adhoc_brief', 'Task & Briefing'),
        ('adhoc_safety', 'Visible Safety Instructions'), ('adhoc_prerequisites', 'Prerequisites'),
        ('adhoc_handover', 'Handover / Post-work Instructions')] if not str(task.get(field) or '').strip()]
    if missing:
        frappe.throw('Complete before publishing: '+', '.join(missing)+'. You can still Save Private Draft.')
    if not task.get('assigned_supervisor'):
        frappe.throw('Select the named Follow-up Supervisor before publishing. You can still Save Private Draft.')
    task_assignments.person(task.assigned_supervisor, task, supervisor=True)
    _team(card, dict(assigned_employee=task.assigned_employee, helpers=[row.employee for row in task.adhoc_helpers], responsible_role=task.responsible_role))
    if canonical_key('snapshot', _snapshot(card, task.adhoc_reporting_preset)) != canonical_key('snapshot', json.loads(task.adhoc_snapshot)):
        frappe.throw('Card or reporting preset changed; review and save the draft again')
    if len(_active(card)) >= cint(card.adhoc_active_limit):
        frappe.throw('This Ad Hoc Card has no remaining active slots; finish or cancel an assignment first')
    from cfg_kanban.services.adhoc_task_media import assert_instructions_ready
    assert_instructions_ready(task)
    task_assignments.snapshot(task)
    task.update(dict(status='Assigned', adhoc_published_on=now_datetime(), adhoc_published_by=profile.employee))
    save(task)
    _event('Published', task, profile, session, dict(owner=task.assigned_employee,
        helpers=[row.employee for row in task.adhoc_helpers], due_on=task.due_on))
    return dict(task=task.name, status=task.status)


@frappe.whitelist()
def reassign(task_name, assigned_employee, helpers, reason, expected_modified, operator_session_token, assigned_supervisor=None):
    profile, session = require_operator(operator_session_token, 'task_verify')
    task = frappe.get_doc(TASK, task_name, for_update=True)
    if not task.adhoc_card or not supervisor(task, profile) or task.status in TERMINAL:
        deny('An authorized supervisor must change an open Ad Hoc assignment')
    if not str(reason or '').strip() or str(task.modified) != str(expected_modified):
        frappe.throw('A reason and the current Task revision are required')
    # A lightweight saved scope, not the mutable Card defaults, validates replacements.
    scope = frappe._dict(company=task.company, workstation=task.workstation, adhoc_default_responsibility=task.responsible_role)
    owner, helpers, _role, names = _team(scope, dict(assigned_employee=assigned_employee,
        helpers=frappe.parse_json(helpers) if isinstance(helpers, str) else helpers, responsible_role=task.responsible_role))
    assigned_supervisor = assigned_supervisor or task.get('assigned_supervisor') or profile.employee
    task_assignments.person(assigned_supervisor, task, supervisor=True)
    if owner == task.assigned_employee and helpers == [row.employee for row in task.adhoc_helpers] and assigned_supervisor == task.get('assigned_supervisor'):
        return dict(task=task.name, modified=str(task.modified))
    task_assignments.snapshot(task)
    before = dict(owner=task.assigned_employee, supervisor=task.get('assigned_supervisor'), helpers=[row.employee for row in task.adhoc_helpers])
    task.assigned_employee = owner
    task.assigned_supervisor = assigned_supervisor
    task.adhoc_owner_name = names[owner]
    task.set('adhoc_helpers', [dict(employee=employee, employee_name=names[employee]) for employee in helpers])
    save(task)
    _event('Reassigned', task, profile, session, dict(previous=before, owner=owner, helpers=helpers), reason)
    return dict(task=task.name, modified=str(task.modified))


def validate_task(task):
    existing = None if task.is_new() else frappe.db.get_value(TASK, task.name, 'adhoc_card')
    if (task.get('adhoc_card') or existing) and not WRITING.get():
        deny('Use the Service Task Panel controlled Ad Hoc Task workflow')
    if task.get('adhoc_card') and task.task_schedule:
        frappe.throw('Ad Hoc Tasks use a reporting snapshot, never a recurring schedule occurrence')


def validate_card(card):
    if not card.get('adhoc_enabled'):
        return
    frappe.only_for(('Manufacturing Manager', 'System Manager', 'CFG Kanban System Maintenance'))
    if card.card_type != 'Task Card' or not card.adhoc_company:
        frappe.throw('Ad Hoc mode requires a Task Card and an Ad Hoc Company')
    card.company = card.adhoc_company
    card.workstation = card.adhoc_workstation
    card.task_schedule = None
    if card.get('adhoc_default_supervisor'):
        task_assignments.person(card.adhoc_default_supervisor, frappe._dict(company=card.company,
            workstation=card.workstation, responsible_role=card.adhoc_default_responsibility or card.adhoc_launch_responsibility), supervisor=True)
    for key, ceiling in [('adhoc_active_limit', 100), ('adhoc_instruction_photos', MAX_PHOTOS),
                         ('adhoc_progress_photos', MAX_PHOTOS), ('adhoc_photo_max_mb', 10)]:
        try:
            value = float(card.get(key))
        except (TypeError, ValueError):
            value = 0.0
        if not value.is_integer() or not 1 <= value <= ceiling:
            frappe.throw(key+' must be a whole number from 1 to '+str(ceiling))
        card.set(key, int(value))
    if card.get('adhoc_voice_enabled'):
        for key, ceiling in [('adhoc_voice_seconds', 60), ('adhoc_voice_max_mb', 10)]:
            try:value = float(card.get(key) or 0)
            except (TypeError, ValueError):value = 0.0
            if not value.is_integer() or not 1 <= value <= ceiling:
                frappe.throw(key+' must be a whole number from 1 to '+str(ceiling))
            card.set(key, int(value))
    if not (card.adhoc_launch_responsibility or card.adhoc_default_responsibility):
        frappe.throw('Set a default Team or launch responsibility on the Ad Hoc Card')
    presets = [row.task_schedule for row in card.adhoc_reporting_presets]
    if len(presets) != len(set(presets)):
        frappe.throw('Select each reporting preset once')
    for name in presets:
        _snapshot(card, name)


def projection(row, profile):
    task = frappe.get_doc(TASK, row.name)
    if not access(task, profile):
        return None
    direct = member(task, profile) if task.status != DRAFT else None
    detail = access(task, profile, detail=True)
    summary = {key: row.get(key) for key in ('name', 'task_name', 'task_category', 'status', 'priority',
        'due_on', 'assigned_employee', 'responsible_role', 'started_on', 'workstation', 'modified', 'trigger_type')}
    summary.update(assigned_supervisor=task.get('assigned_supervisor'), **{key:task.get(key) for key in task_assignments.PROTECTED if key != 'assigned_supervisor'})
    summary.update(adhoc_card=task.adhoc_card, adhoc_owner_name=task.adhoc_owner_name,
        adhoc_helpers=[dict(employee=r.employee, employee_name=r.employee_name) for r in task.adhoc_helpers],
        assignment_role=direct or ('Supervisor' if supervisor(task, profile) else 'Team member'),
        directly_assigned=bool(direct), can_operate=bool(direct and profile.get('can_start') and scoped(profile, task.company, task.responsible_role, task.workstation)), can_assist=False,
        can_progress=bool(direct == 'Helper' or (direct == 'Owner' and profile.get('can_start'))),
        can_complete=bool((direct == 'Owner' or supervisor(task, profile)) and profile.get('can_complete')),
        can_verify=supervisor(task, profile) and bool(profile.get('can_verify_tasks')),
        can_manage=supervisor(task, profile) and task.status not in TERMINAL,
        can_assign=task_assignments.can_manage(task, profile), can_view_detail=detail,
        monitor_only=not bool(direct), scan_view_only=False,
        overdue=bool(task.due_on and get_datetime(task.due_on) < now_datetime() and task.status not in TERMINAL))
    if detail:
        summary.update({key: row.get(key) for key in ('progress_count', 'last_progress_by',
            'last_progress_on', 'last_progress_summary', 'verification_notes', 'verified_by', 'verified_on')})
    return frappe._dict(summary)


def native_has_permission(doc, ptype=None, user=None, **kwargs):
    if not doc or not doc.get('adhoc_card'):
        return None
    if ptype not in (None, 'read', 'print', 'report', 'export'):
        return False
    if 'System Manager' in frappe.get_roles(user):
        return None
    employee = frappe.db.get_value('Employee', {'user_id': user or frappe.session.user, 'status': 'Active'}, 'name')
    name = frappe.db.get_value('CFG Kanban Operator Profile', {'employee': employee, 'active': 1}, 'name') if employee else None
    return None if name and access(doc, frappe.get_doc('CFG Kanban Operator Profile', name), detail=True) else False


def native_query_conditions(user=None):
    if 'System Manager' in frappe.get_roles(user):
        return None
    employee = frappe.db.get_value('Employee', {'user_id': user or frappe.session.user, 'status': 'Active'}, 'name')
    name = frappe.db.get_value('CFG Kanban Operator Profile', {'employee': employee, 'active': 1}, 'name') if employee else None
    profile = frappe.get_doc('CFG Kanban Operator Profile', name) if name else None
    names = []
    if profile:
        # Same detail-access policy as access(); batch the Task/helper facts rather
        # than loading every Task and its children for each Floor/TV refresh.
        from cfg_kanban.services.task_access import responsibility_names, can_view_all_service_tasks, workstation_allowed
        rows = frappe.get_all(TASK, filters={'adhoc_card': ['is', 'set']},
            fields=['name', 'company', 'responsible_role', 'workstation', 'status', 'assigned_employee'])
        helpers = {row.parent for row in frappe.get_all('CFG Kanban Task Helper', filters={
            'parent': ['in', [row.name for row in rows] or ['__none__']], 'parenttype': TASK,
            'parentfield': 'adhoc_helpers', 'employee': profile.employee}, fields=['parent'])}
        companies = {}
        facts = dict(employee=frappe.db.get_value('Employee', profile.employee, ['company', 'status'], as_dict=True),
            allowed=frappe.permissions.get_allowed_docs_for_doctype(
                frappe.permissions.get_user_permissions(frappe.session.user).get('Company', []), TASK))
        roles, all_roles = responsibility_names(profile), can_view_all_service_tasks(profile)
        for row in rows:
            key = (row.company, row.responsible_role)
            if key not in companies:
                companies[key] = company_allowed(profile, *key, _facts=facts)
            if not companies[key] or not workstation_allowed(row.workstation, profile):
                continue
            scope = row.responsible_role in roles or all_roles
            chief = profile.kanban_role == 'Supervisor' and scope
            direct = (row.assigned_employee == profile.employee and scope) or row.name in helpers
            if chief or row.status != DRAFT and direct:
                names.append(row.name)
    suffix = (' OR `tabCFG Kanban Task`.name IN ('+', '.join(frappe.db.escape(x) for x in names)+')') if names else ''
    return "(COALESCE(`tabCFG Kanban Task`.adhoc_card,'')=''"+suffix+')'


def prepare_update(task, profile, token, values, notes, media_ids):
    if not isinstance(token, str) or not 16 <= len(token) <= 128:
        frappe.throw('Keep the original progress request identity when retrying')
    media_ids = frappe.parse_json(media_ids) if isinstance(media_ids, str) else list(media_ids or [])
    key = canonical_key('adhoc-progress', task.name, profile.employee, token)
    digest = canonical_key('adhoc-update', values, notes, media_ids)
    existing = next((row for row in task.adhoc_updates if row.report_key == key), None)
    if existing:
        if existing.request_hash != digest:
            frappe.throw('This progress request already recorded different details')
        return key, digest, media_ids, True
    from cfg_kanban.services.adhoc_task_media import validate_progress_media
    validate_progress_media(task, profile, key, media_ids)
    return key, digest, media_ids, False


def record_update(task, profile, key, digest, media_ids, notes, captured):
    task.append('adhoc_updates', dict(report_key=key, request_hash=digest, employee=profile.employee,
        employee_name=frappe.db.get_value('Employee', profile.employee, 'employee_name'),
        reported_on=now_datetime(), notes=notes or '', media_ids=frappe.as_json(media_ids), values_json=frappe.as_json(captured)))


@frappe.whitelist()
def get_assignment(task_name, operator_session_token):
    profile, _session = require_operator(operator_session_token)
    task = frappe.get_doc(TASK, task_name)
    if not task.adhoc_card or not access(task, profile, detail=True):
        deny('Detailed instructions and evidence require direct assignment or supervisor scope')
    from cfg_kanban.services.adhoc_task_media import gallery
    actors = {employee: frappe.db.get_value('Employee', employee, 'employee_name') or employee
        for employee in (task.started_by, task.completed_by, task.verified_by, task.get('assigned_supervisor')) if employee}
    return dict(task=task.as_dict(), media=gallery(task.name, operator_session_token), actors=actors)


@frappe.whitelist()
def team_context(task_name, operator_session_token):
    profile, _session = require_operator(operator_session_token, 'task_verify')
    task = frappe.get_doc(TASK, task_name)
    if not task.adhoc_card or not supervisor(task, profile):
        deny('Only an authorized supervisor can review assignment choices')
    people = []
    for row in frappe.get_all('CFG Kanban Operator Profile', filters={'active': 1}, fields=['name', 'employee']):
        person = frappe.get_doc('CFG Kanban Operator Profile', row.name)
        if assignment_scope(person, task.company, task.responsible_role, task.workstation):
            people.append(dict(employee=person.employee, name=frappe.db.get_value('Employee', person.employee, 'employee_name')))
    return dict(people=people, supervisors=task_assignments.choices(task)['supervisors'], modified=str(task.modified),
        assigned_employee=task.assigned_employee, assigned_supervisor=task.get('assigned_supervisor'), helpers=[row.employee for row in task.adhoc_helpers])
