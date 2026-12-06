"""Occurrence-based, permission-scoped Service Task projection for Floor and paired TVs.

No schedule generation, assignment, evidence playback or lifecycle writes. Employee
names are the only personnel master data read. Optional source facts are discovered
from approved metadata, never inferred from the publisher or current Schedule.
"""
import datetime as dt
import hashlib
import json
import time
from collections import Counter
from html.parser import HTMLParser

import frappe
from frappe.model import get_permitted_fields
from frappe.utils import get_datetime, get_time, now_datetime
from cfg_kanban.services import dashboard_lists as lists
from cfg_kanban.services.display_read_access import readable_rows

VIEW, MODE, TASK = 'Service Task Floor', 'service_task_floor', 'CFG Kanban Task'
TERMINAL = ('Completed', 'Cancelled', 'Bypassed')
LIMIT = 3000
COLUMNS = {
    'task_name': ('Task Name', 'text'), 'name': ('Task Reference', 'text'),
    'card_number': ('Card Number', 'text'), 'task_schedule': ('Task Schedule', 'text'),
    'task_category': ('Task Category', 'text'), 'location': ('Location', 'text'),
    'asset': ('Asset', 'text'), 'workstation': ('Workstation', 'text'),
    'assigned_operator': ('Assigned Operator', 'text'), 'performing_operator': ('Actual Performing Operator', 'text'),
    'assigned_supervisor': ('Assigned Supervisor', 'text'), 'verifier': ('Verified By', 'text'),
    'scheduled_time': ('Scheduled Date and Time', 'datetime'), 'requested_on': ('Requested Date and Time', 'datetime'),
    'due_on': ('Due Date and Time', 'datetime'), 'started_on': ('Actual Start Time', 'datetime'),
    'completed_on': ('Actual Completion Time', 'datetime'), 'priority': ('Task Priority', 'text'),
    'status': ('Actual Task Status', 'text'), 'checklist_progress': ('Checklist Progress', 'text'),
    'overdue_minutes': ('Overdue Duration', 'minutes'), 'verification': ('Verification Requirement and Status', 'text'),
    'recurrence_type': ('Recurrence Type', 'text'), 'evidence_count': ('Evidence Count', 'number'),
    'instructions': ('Task Instructions', 'text'), 'deadline': ('Deadline Indicator', 'text'),
    'elapsed_minutes': ('Elapsed Duration', 'minutes'), 'progress_count': ('Progress Reports', 'number'),
    'last_progress_on': ('Last Progress Time', 'datetime'), 'last_reporter': ('Last Reporting Operator', 'text'),
    'completed_operator': ('Completed By', 'text'), 'original_operator': ('Original Assigned Operator', 'text'),
    'original_supervisor': ('Original Follow-up Supervisor', 'text'),
    'responsible_role': ('Kanban Responsibility', 'text'), 'helpers': ('Named Helpers', 'text'),
}
DEFAULT_COLUMNS = [('task_name', 18), ('name', 12), ('assigned_operator', 16), ('assigned_supervisor', 14),
    ('status', 13), ('due_on', 13), ('deadline', 10), ('priority', 8), ('progress_count', 8)]
CORE_FIELDS = ['name', 'company', 'status', 'priority', 'due_on', 'assigned_employee',
    'started_on', 'completed_on', 'verification_required', 'task_category', 'modified']
SOURCES = {'task_name': 'task_name', 'card_number': 'adhoc_card', 'task_schedule': 'task_schedule',
    'location': 'location', 'asset': 'asset', 'workstation': 'workstation',
    'performing_operator': 'started_by', 'completed_operator': 'completed_by', 'verifier': 'verified_by',
    'last_reporter': 'last_progress_by', 'requested_on': 'requested_on', 'verification': 'verification_status',
    'recurrence_type': 'trigger_type', 'instructions': 'instructions', 'checklist_progress': 'checklist',
    'progress_count': 'progress_count', 'last_progress_on': 'last_progress_on', 'responsible_role': 'responsible_role',
    'original_operator': 'original_assigned_employee', 'original_supervisor': 'original_assigned_supervisor'}
LAYOUTS = {'Service Task List': None, 'Operator Responsibility Board': 'assigned_employee',
    'Supervisor Responsibility Board': 'supervisor_employee', 'Location Board': 'location', 'Category Board': 'task_category'}
HIGHLIGHTS = {'urgent': '#be185d', 'overdue': '#b91c1c', 'due_soon': '#b45309', 'correction': '#c2410c',
    'verification': '#7e22ce', 'in_progress': '#0369a1', 'waiting': '#64748b', 'completed': '#15803d', 'unassigned': '#a16207'}


def metadata():
    meta = frappe.get_meta(TASK)
    def optional(name, kind, options=None):
        field = meta.get_field(name)
        return name if field and field.fieldtype in kind and (not options or field.options == options) else None
    return dict(supervisor=optional('assigned_supervisor', ('Link',), 'Employee'),
        scheduled=optional('scheduled_for', ('Datetime',)),
        statuses=(meta.get_field('status').options or '').split('\n'),
        priorities=(meta.get_field('priority').options or '').split('\n'))


def configuration(profile):
    if not profile.company:
        frappe.throw('Service Task Floor requires a Company')
    info = metadata()
    result = dict(layout=profile.get('service_layout') or 'Service Task List',
        sort=profile.get('service_sort_by') or 'Urgency then Due Date',
        horizon=lists.integer(profile.get('service_horizon_hours'), 24, 0, 8760, 'Upcoming horizon'),
        soon=lists.integer(profile.get('service_due_soon_minutes'), 60, 0, 1440, 'Due Soon interval'),
        page_rows=lists.integer(profile.get('service_page_rows'), 8, 1, 15, 'Rows per page'),
        max_rows=lists.integer(profile.get('service_max_rows'), 200, 10, 500, 'Maximum Task rows'),
        hours=lists.integer(profile.get('service_completed_hours'), 24, 1, 720, 'Completed retention hours'),
        retention=profile.get('service_completed_retention') or 'Current Day',
        status=profile.get('service_status') or 'All', priority=profile.get('service_priority') or 'All',
        assigned=profile.get('service_assignment_filter') or 'All', info=info,
        columns=lists.columns(profile.get('service_columns'), COLUMNS, DEFAULT_COLUMNS, VIEW))
    if result['layout'] not in LAYOUTS or result['sort'] not in ('Urgency then Due Date', 'Due Date', 'Priority', 'Task Reference'):
        frappe.throw('Choose a supported Service Task layout and sort')
    if result['status'] not in ['All', *info['statuses']] or result['status'] == 'Ad Hoc Draft' or result['priority'] not in ['All', *info['priorities']]:
        frappe.throw('Choose an actual published Task status and priority')
    if result['assigned'] not in ('All', 'Unassigned Only', 'Assigned Only') or result['retention'] not in ('Current Day', 'Current Shift', 'Hours'):
        frappe.throw('Choose a supported assignment filter and completed retention')
    if profile.get('service_verification_status') not in (None, '', 'Not Required', 'Pending', 'Approved', 'Rejected'):
        frappe.throw('Choose an actual verification status')
    if profile.get('service_include_completed') and result['retention'] == 'Current Shift' and not profile.default_shift:
        frappe.throw('Select Default Shift for Current Shift retention')
    if profile.get('service_assigned_supervisor') and not info['supervisor']:
        frappe.throw('Tasks have no Assigned Supervisor field configured; this filter cannot infer one from Published By or Verified By')
    if result['status'] == 'Completed' and not profile.get('service_include_completed'):
        frappe.throw('Enable Include Completed Tasks for a Completed status filter')
    if result['status'] in ('Cancelled', 'Bypassed') and not profile.get('service_include_cancelled'):
        frappe.throw('Enable Include Cancelled / Bypassed for that status filter')
    start, end = profile.get('service_date_from'), profile.get('service_date_to')
    if start and end and get_datetime(start) > get_datetime(end):
        frappe.throw('Occurrence Date From must not follow Date To')
    for key, default in HIGHLIGHTS.items():
        color = profile.get('service_color_'+key) or default
        if not isinstance(color, str) or len(color) != 7 or color[0] != '#' or any(c not in '0123456789abcdefABCDEF' for c in color[1:]):
            frappe.throw('Service Task highlight colors must be #RRGGBB values')
    return result


def _fields(doctype, fields, user, parent=None):
    # Native get_permitted_fields excludes Table fields themselves. Protect a
    # customized higher-permlevel parent table before reading its child rows.
    table_field = {'CFG Kanban Task Helper': 'adhoc_helpers',
        'CFG Kanban Checklist Result': 'checklist_evidence'}.get(doctype) if parent == TASK else None
    if table_field:
        meta = frappe.get_meta(TASK)
        field = meta.get_field(table_field)
        if field and int(field.permlevel or 0) and int(field.permlevel) not in meta.get_permlevel_access(permission_type='read', user=user):
            frappe.throw('The profile reader cannot read this Service Task table', frappe.PermissionError)
    allowed = set(get_permitted_fields(doctype, user=user, parenttype=parent, permission_type='read', ignore_virtual=True))
    if not set(fields).issubset(allowed):
        frappe.throw('The profile reader cannot read required Service Task display fields', frappe.PermissionError)


def _read(doctype, fields, filters, user, dependencies, parent=None, limit=LIMIT, or_filters=None):
    _fields(doctype, fields, user, parent)
    rows = readable_rows(doctype, user=user, fields=fields, filters=filters, limit_page_length=limit+1,
        parent_doctype=parent, or_filters=or_filters)
    if len(rows) > limit:
        frappe.throw('Service Task display scope is too large; narrow its Company, dates, location or assignment filters')
    dependencies.append(dict(doctype=doctype, fields=fields, names=[r.name for r in rows], parent=parent))
    return rows


def validate_scope(profile, user):
    config = configuration(profile)
    frappe.has_permission(TASK, 'read', user=user, throw=True)
    if not readable_rows('Company', user=user, fields=['name'], filters={'name': profile.company}, limit_page_length=1):
        frappe.throw('Service Task profile Company is not readable', frappe.PermissionError)
    # Other filters are IDs already held in readable Task fields. Filtering by an
    # Employee/Asset ID does not grant or require access to its confidential master.
    # Native Task row, field and Link User Permission conditions still apply.
    return config


def _date(value):
    return get_datetime(value) if value not in (None, '') else None


def _completed_start(profile, config, now, user, dependencies):
    if config['retention'] == 'Hours':
        return now-dt.timedelta(hours=config['hours'])
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if config['retention'] != 'Current Shift':
        return midnight
    shifts = _read('Shift Type', ['name', 'start_time', 'end_time'], {'name': profile.default_shift}, user, dependencies)
    if len(shifts) != 1:
        frappe.throw('Default Shift is not readable')
    if shifts[0].start_time in (None, '') or shifts[0].end_time in (None, ''):
        frappe.throw('Default Shift needs saved start and end times')
    start, end = get_time(shifts[0].start_time), get_time(shifts[0].end_time)
    begins, ends = dt.datetime.combine(now.date(), start), dt.datetime.combine(now.date(), end)
    if end <= start:
        if now.time() < end:
            begins -= dt.timedelta(days=1)
        else:
            ends += dt.timedelta(days=1)
    return begins if begins <= now <= ends else None


def _tasks(profile, user, config, now, dependencies):
    base = {'company': profile.company}
    for field, setting in [('task_category', 'service_task_category'), ('location', 'service_location'),
        ('asset', 'service_asset'), ('workstation', 'service_workstation'), ('assigned_employee', 'service_assigned_operator'),
        ('task_schedule', 'service_task_schedule'), ('verification_status', 'service_verification_status')]:
        if profile.get(setting):
            base[field] = profile.get(setting)
    if config['priority'] != 'All':
        base['priority'] = config['priority']
    if config['assigned'] != 'All':
        base['assigned_employee'] = ['is', 'not set' if config['assigned'] == 'Unassigned Only' else 'set']
        if profile.get('service_assigned_operator'):
            if config['assigned'] == 'Unassigned Only':
                return []
            base['assigned_employee'] = profile.service_assigned_operator
    if profile.get('service_assigned_supervisor'):
        base[config['info']['supervisor']] = profile.service_assigned_supervisor
    keys = {c['key'] for c in config['columns']}
    fields = list(CORE_FIELDS)+list(base)+[source for key, source in SOURCES.items() if key in keys]
    if {'original_operator', 'original_supervisor'} & keys:
        fields.append('personnel_snapshot_on')
    group = LAYOUTS[config['layout']]
    if group in ('location', 'task_category'):
        fields.append(group)
    if config['info']['supervisor'] and ('assigned_supervisor' in keys or group == 'supervisor_employee'):
        fields.append(config['info']['supervisor'])
    if config['info']['scheduled'] and 'scheduled_time' in keys:
        fields.append(config['info']['scheduled'])
    if profile.get('service_date_from') or profile.get('service_date_to'):
        fields.append(config['info']['scheduled'] or 'requested_on')
    fields = list(dict.fromkeys(fields))
    active = [s for s in config['info']['statuses'] if s not in (*TERMINAL, 'Ad Hoc Draft') and config['status'] in ('All', s)]
    rows = []
    only_overdue = bool(profile.get('service_only_overdue'))
    if active and not only_overdue:
        filters = _and(dict(base, status=['in', active]))
        basis = config['info']['scheduled'] or 'requested_on'
        if profile.get('service_date_from'):
            filters.append([TASK, basis, '>=', profile.service_date_from])
        if profile.get('service_date_to'):
            filters.append([TASK, basis, '<=', profile.service_date_to])
        # Explicit datetime comparisons avoid native date-range expansion and
        # preserve the exact hour/shift cutoff. Undated work is a separate union.
        rows += _read(TASK, fields, filters+[[TASK, 'due_on', '>=', str(now)],
            [TASK, 'due_on', '<=', str(now+dt.timedelta(hours=config['horizon']))]], user, dependencies)
        rows += _read(TASK, fields, filters+[[TASK, 'due_on', 'is', 'not set']], user, dependencies)
    if active and (only_overdue or profile.get('service_include_overdue')):
        rows += _read(TASK, fields, dict(base, status=['in', active], due_on=['<', str(now)]), user, dependencies)
    if profile.get('service_include_completed') and config['status'] in ('All', 'Completed') and not only_overdue:
        since = _completed_start(profile, config, now, user, dependencies)
        if since:
            rows += _read(TASK, fields, _and(dict(base, status='Completed'))+[
                [TASK, 'completed_on', '>=', str(since)], [TASK, 'completed_on', '<=', str(now)]], user, dependencies)
    if profile.get('service_include_cancelled') and config['status'] in ('All', 'Cancelled', 'Bypassed') and not only_overdue:
        statuses = [s for s in ('Cancelled', 'Bypassed') if config['status'] in ('All', s)]
        rows += _read(TASK, fields, _and(dict(base, status=['in', statuses]))+[
            [TASK, 'modified', '>=', str(now-dt.timedelta(hours=config['hours']))], [TASK, 'modified', '<=', str(now)]], user, dependencies)
    unique = {r.name: r for r in rows}
    if len(unique) > LIMIT:
        frappe.throw('Service Task display scope is too large; narrow its filters')
    return list(unique.values())


def _and(filters):
    return [[TASK, key, *(value if isinstance(value, list) else ['=', value])] for key, value in filters.items()]


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        elif tag in ('br', 'p', 'div', 'h4', 'li'):
            self.parts.append(' ')
    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = max(0, self.hidden-1)
        self.parts.append(' ')
    def handle_data(self, value):
        if not self.hidden:
            self.parts.append(value)


def _text(value):
    parser = _Text(); parser.feed(str(value or ''))
    return ' '.join(''.join(parser.parts).split())[:1200]


def _optional(doctype, fields, filters, user, dependencies, warnings, parent=None, limit=10000):
    try:
        return _read(doctype, fields, filters, user, dependencies, parent=parent, limit=limit)
    except frappe.PermissionError:
        warnings.append(doctype+' details are unavailable within the profile reader’s permissions.')
        return None


def _original(tasks, user, deps, warnings):
    rows = _optional('CFG Kanban Event', ['name', 'standalone_task', 'event_type', 'event_datetime', 'payload_json'],
        {'standalone_task': ['in', [r.name for r in tasks]], 'event_type': 'Ad Hoc Task Published'}, user, deps, warnings)
    result = {}
    for row in sorted(rows or [], key=lambda r: (str(r.event_datetime), r.name)):
        try:
            payload = json.loads(row.payload_json or '{}')
            employee = payload.get('owner')
            if isinstance(employee, str) and employee:
                result.setdefault(row.standalone_task, employee)
        except (TypeError, ValueError, AttributeError):
            continue
    return result


def _counts(rows):
    states = Counter(r['status'] for r in rows)
    return dict(total=len(rows), assigned=states['Assigned'], waiting=sum(states[s] for s in ('Planned', 'Due', 'Blocked', 'Escalated', 'Pending Document Posting', 'Overdue')),
        in_progress=states['In Progress'], awaiting_verification=states['Awaiting Verification'], completed=states['Completed'],
        correction_required=states['Correction Required'], cancelled=states['Cancelled'], bypassed=states['Bypassed'],
        overdue=sum(r['is_overdue'] for r in rows), due_soon=sum(r['is_due_soon'] for r in rows),
        unassigned=sum(not r['assigned_employee'] for r in rows),
        outstanding_supervision=sum(r['status'] not in TERMINAL and (r['verification_required'] or r['is_overdue'] or r['is_due_soon'] or not r['assigned_employee'] or r['status'] in ('Correction Required', 'Awaiting Verification') or r['highlight'] == 'urgent' and not r['started_on']) for r in rows))


def _build(profile, user, config, now):
    deps, warnings = [], []
    tasks = _tasks(profile, user, config, now, deps)
    keys = {c['key'] for c in config['columns']}
    if not config['info']['supervisor'] and ('assigned_supervisor' in keys or config['layout'] == 'Supervisor Responsibility Board'):
        warnings.append('Supervisor assignment is not configured. Publisher and verifier are separate roles.')
    if not config['info']['scheduled'] and ('scheduled_time' in keys or profile.get('service_date_from') or profile.get('service_date_to')):
        warnings.append('Scheduled slot is not recorded; date filters use Requested On. Older overdue Tasks and retained completions are included separately.')
    names = [r.name for r in tasks]
    legacy = [task for task in tasks if not task.get('personnel_snapshot_on')]
    original = _original(legacy, user, deps, warnings) if legacy and 'original_operator' in keys else {}
    helpers = _optional('CFG Kanban Task Helper', ['name', 'parent', 'employee'],
        {'parent': ['in', names], 'parenttype': TASK, 'parentfield': 'adhoc_helpers'}, user, deps, warnings, TASK) if tasks and 'helpers' in keys else []
    person_fields = {'assigned_operator': 'assigned_employee', 'performing_operator': 'started_by',
        'completed_operator': 'completed_by', 'verifier': 'verified_by', 'last_reporter': 'last_progress_by',
        'assigned_supervisor': config['info']['supervisor'],
        'original_operator': 'original_assigned_employee', 'original_supervisor': 'original_assigned_supervisor'}
    selected_people = [source for key, source in person_fields.items() if source and key in keys]
    if config['layout'] == 'Operator Responsibility Board':
        selected_people.append('assigned_employee')
    if config['layout'] == 'Supervisor Responsibility Board' and config['info']['supervisor']:
        selected_people.append(config['info']['supervisor'])
    people = {r.get(field) for r in tasks for field in selected_people if r.get(field)}
    people.update(original.values()); people.update(r.employee for r in helpers or [] if r.employee)
    employees = _optional('Employee', ['name', 'employee_name'], {'name': ['in', list(people)]}, user, deps, warnings) if people else []
    people_names = {r.name: r.employee_name for r in employees or []}
    def person(employee, missing='Unassigned'):
        return people_names.get(employee) or employee or missing
    cards = _optional('CFG Kanban Card', ['name', 'card_number'], {'name': ['in', list({r.adhoc_card for r in tasks if r.adhoc_card})]}, user, deps, warnings) if tasks and 'card_number' in keys else []
    card_names = {r.name: r.card_number for r in cards or []}
    checks = _optional('CFG Kanban Checklist Result', ['name', 'parent', 'item_key', 'result'],
        {'parent': ['in', names], 'parenttype': TASK, 'parentfield': 'checklist_evidence'}, user, deps, warnings, TASK) if tasks and 'checklist_progress' in keys else []
    media = _optional('CFG Kanban Media', ['name', 'reference_name', 'extensions_json'],
        {'reference_doctype': TASK, 'reference_name': ['in', names], 'status': 'available'}, user, deps, warnings) if tasks and 'evidence_count' in keys else []
    evidence = Counter()
    unknown_evidence = set()
    for item in media or []:
        try:
            detail = json.loads(item.extensions_json or '{}').get('cfg_kanban', {})
        except (ValueError, TypeError, AttributeError):
            unknown_evidence.add(item.reference_name)
            continue
        if not isinstance(detail, dict):
            unknown_evidence.add(item.reference_name)
            continue
        if not detail.get('voice_source'):
            evidence[item.reference_name] += 1
    checks_by_task, helpers_by_task = {}, {}
    for check in checks or []:
        checks_by_task.setdefault(check.parent, {})[check.item_key] = check.result
    for helper in helpers or []:
        helpers_by_task.setdefault(helper.parent, []).append(person(helper.employee))
    rows = []
    for task in tasks:
        due = _date(task.due_on)
        overdue = bool(due and due < now and task.status not in TERMINAL)
        soon = bool(due and now <= due <= now+dt.timedelta(minutes=config['soon']) and task.status not in TERMINAL)
        terminal = task.status in TERMINAL
        checklist = [s.strip() for s in str(task.get('checklist') or '').splitlines() if s.strip()]
        saved = checks_by_task.get(task.name, {})
        done = sum(saved.get('item_'+str(i)) in ('Pass', 'Fail', 'Not Applicable') for i in range(1, len(checklist)+1))
        progress = 'Not permitted' if checks is None else f'{done} / {len(checklist)} recorded' if checklist else 'Not configured'
        if checks is not None and checklist and not done:
            progress += ' · no intermediate checklist saved'
        marker = 'completed' if task.status == 'Completed' else 'waiting' if terminal else 'urgent' if task.priority == 'Urgent' or task.task_category == 'Emergency' else 'overdue' if overdue else 'correction' if task.status == 'Correction Required' else 'verification' if task.status == 'Awaiting Verification' else 'unassigned' if not task.assigned_employee else 'due_soon' if soon else 'in_progress' if task.status == 'In Progress' else 'waiting'
        end = _date(task.completed_on) if terminal else now
        rows.append(dict(name=task.name, task_name=task.task_name, task_category=task.task_category,
            task_schedule=task.task_schedule or 'Not Configured', card_number=card_names.get(task.adhoc_card) or 'Not Recorded',
            location=task.location or 'Not Configured', asset=task.asset or 'Not Configured', workstation=task.workstation or 'Not Configured',
            assigned_employee=task.assigned_employee, assigned_operator=person(task.assigned_employee),
            has_assignment=bool(task.assigned_employee),
            performing_operator=person(task.started_by, 'Not Started'), completed_operator=person(task.completed_by, 'Not Recorded'),
            verifier=person(task.verified_by, 'Not Verified'), last_reporter=person(task.last_progress_by, 'No Reports'),
            original_operator=person(task.get('original_assigned_employee'), 'Unassigned') if task.get('personnel_snapshot_on') else person(original.get(task.name), 'Not Recorded'),
            original_supervisor=person(task.get('original_assigned_supervisor'), 'Unassigned') if task.get('personnel_snapshot_on') else 'Not Recorded',
            supervisor_employee=task.get(config['info']['supervisor']) if config['info']['supervisor'] else '',
            assigned_supervisor=person(task.get(config['info']['supervisor']), 'Unassigned') if config['info']['supervisor'] else 'Not Configured',
            scheduled_time=str(task.get(config['info']['scheduled']) or '') if config['info']['scheduled'] else 'Not Recorded',
            requested_on=str(task.requested_on or ''), due_on=str(task.due_on or ''), started_on=str(task.started_on or ''),
            completed_on=str(task.completed_on or ''), priority=task.priority, status=task.status, checklist_progress=progress,
            overdue_minutes=round((now-due).total_seconds()/60, 1) if overdue else 0,
            deadline='Closed' if terminal else 'Overdue' if overdue else 'Due Soon' if soon else 'No Deadline' if not due else 'Upcoming',
            is_overdue=overdue, is_due_soon=soon, verification_required=bool(task.verification_required),
            verification=('Required' if task.verification_required else 'Not Required')+' · '+str(task.verification_status or 'Not Recorded'),
            recurrence_type=task.trigger_type or 'Not Recorded', evidence_count=None if media is None or task.name in unknown_evidence else evidence[task.name],
            instructions=_text(task.get('instructions')) if 'instructions' in keys else '',
            elapsed_minutes=round(max(0, (end-_date(task.started_on)).total_seconds()/60), 1) if task.started_on and end else None,
            progress_count=task.progress_count or 0, last_progress_on=str(task.last_progress_on or ''), responsible_role=task.responsible_role or 'Not Configured',
            helpers=', '.join(helpers_by_task.get(task.name, [])) if helpers is not None else 'Not permitted',
            highlight=marker))
    priorities = {'Urgent': 0, 'High': 1, 'Normal': 2, 'Low': 3}
    def due_key(row):
        return (row['due_on'] or '9999', row['name'])
    sort = {'Urgency then Due Date': lambda r: (r['status'] in TERMINAL, not (r['priority'] == 'Urgent' or r['task_category'] == 'Emergency'), not r['is_overdue'], r['status'] != 'Correction Required', r['status'] != 'Awaiting Verification', not r['is_due_soon'], priorities.get(r['priority'], 4), *due_key(r)),
        'Due Date': due_key, 'Priority': lambda r: (priorities.get(r['priority'], 4), *due_key(r)), 'Task Reference': lambda r: r['name']}
    rows.sort(key=sort[config['sort']])
    group_key = LAYOUTS[config['layout']]
    groups = []
    if group_key:
        grouped_rows = {}
        for row in rows:
            grouped_rows.setdefault(row[group_key] or '', []).append(row)
        for value, grouped in sorted(grouped_rows.items()):
            label = person(value)+' ('+value+')' if value and group_key in ('assigned_employee', 'supervisor_employee') else value or ('Not Configured' if not config['info']['supervisor'] and group_key == 'supervisor_employee' else 'Unassigned')
            groups.append(dict(key=value, label=label, **_counts(grouped)))
        rows.sort(key=lambda r: r[group_key] or '')
    if len(rows) > config['max_rows']:
        warnings.append(f"Showing the first {config['max_rows']} of {len(rows)} matching Tasks. Counts cover all matches; narrow the profile to see the rest.")
    if unknown_evidence:
        warnings.append('Some evidence metadata is invalid; those evidence counts are unknown.')
    public = keys | {'name', 'status', 'deadline', 'highlight', 'is_overdue', 'is_due_soon', 'has_assignment'}
    if group_key:
        public.add(group_key)
    return dict(rows=[{k: row[k] for k in public} for row in rows[:config['max_rows']]], total_matching=len(rows), statistics=_counts(rows),
        groups=groups, dependencies=deps, warnings=warnings, created=time.time(), updated_at=str(now))


def _revalidate(cached, profile, user):
    parents = set()
    for scope in cached['dependencies']:
        if scope['doctype'] == TASK:
            parents.update(scope['names'])
    for scope in cached['dependencies']:
        _fields(scope['doctype'], scope['fields'], user, scope['parent'])
        if not scope['names']:
            continue
        filters = {'name': ['in', scope['names']]}
        if scope['doctype'] == TASK:
            filters.update(company=profile.company, status=['!=', 'Ad Hoc Draft'])
        if scope['parent'] == TASK:
            filters.update(parent=['in', list(parents)], parenttype=TASK)
        rows = readable_rows(scope['doctype'], user=user, fields=['name'], filters=filters,
            limit_page_length=len(scope['names'])+1, parent_doctype=scope['parent'])
        if {r.name for r in rows} != set(scope['names']):
            frappe.throw('Service Task display source access changed; review the profile reader', frappe.PermissionError)


def snapshot(profile, user):
    config = validate_scope(profile, user)
    now = now_datetime()
    basis = json.dumps(dict(site=frappe.local.site, company=profile.company, user=user,
        profile=profile.as_dict(), day=str(now.date()), version=1), sort_keys=True, default=str)
    key = 'cfg-service-floor:'+hashlib.sha256(basis.encode()).hexdigest()
    cached = lists.cached(key, lambda: _build(profile, user, config, now), ttl=min(30, max(10, int(profile.refresh_interval_seconds or 30))))
    _revalidate(cached, profile, user)
    return dict(mode=MODE, stations=[], rows=cached['rows'], columns=config['columns'], groups=cached['groups'],
        statistics=cached['statistics'], statistics_labels={k:k.replace('_',' ').title() for k in cached['statistics']},
        total_matching=cached['total_matching'], warnings=cached['warnings'], updated_at=cached['updated_at'],
        data_age_seconds=max(0, time.time()-cached['created']), group_by=LAYOUTS[config['layout']] or 'None', today=str(now.date()),
        profile=dict(title=profile.profile_name, profile_name=profile.profile_name, view_type=VIEW, access_mode='Read Only',
            refresh_seconds=max(10, int(profile.refresh_interval_seconds or 30)), refresh_interval_seconds=max(10, int(profile.refresh_interval_seconds or 30)),
            show_statistics=bool(profile.show_statistics), page_rows=config['page_rows'], can_control_dispatch=False,
            layout=config['layout'], colors={k:profile.get('service_color_'+k) or value for k,value in HIGHLIGHTS.items()} if profile.get('service_highlight') not in (0, '0') else {}))
