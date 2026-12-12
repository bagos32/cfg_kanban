"""Editable DN suggestions after Driver Route has authorised the saved Trip.

Only exact assigned Employee identities are resolved. This is not a Sales Person
search endpoint, a permission grant, or an ERP document/commission update.
"""
from copy import deepcopy

import frappe
from frappe.utils import now_datetime

from cfg_kanban.services import driver_bridge_policy as policy
from cfg_kanban.services import permission_bridge_model as roles


def delivery_note_requirements(trip, requirements):
    result = deepcopy(requirements)
    if result.get('existing_draft'):
        return result
    for field in result.get('fields') or []:
        if field.get('scope') == 'parent' and field.get('fieldname') == 'posting_time':
            field['default'] = now_datetime().strftime('%H:%M:%S')
        if (field.get('scope') == 'table' and field.get('fieldname') == 'sales_team'
                and not field.get('default')):
            columns = {column.get('fieldname') for column in field.get('fields') or []}
            if {'sales_person', 'allocated_percentage'} <= columns:
                field['default'], warnings = _sales_team(trip)
                if warnings:
                    result['default_warnings'] = list(result.get('default_warnings') or []) + warnings
    return result


def _sales_team(trip):
    if not trip.get('driver'):
        return [], ['Assign a route driver or enter Sales Team manually.']
    crew = list(dict.fromkeys([trip.driver] + [row.get('employee')
        for row in trip.get('assistant_drivers') or [] if row.get('employee')]))
    meta = frappe.get_meta('Sales Person')
    candidates = {employee: [] for employee in crew}
    if meta.get_field('employee'):
        filters = {'employee': ['in', crew], 'is_group': 0}
        if meta.get_field('enabled'):
            filters['enabled'] = 1
        # Read only identity columns for this authorised crew, never commission,
        # targets or unrelated people. Each unique candidate still passes ACLs.
        for person in frappe.get_all('Sales Person', filters=filters,
                fields=['name', 'employee'], order_by='name asc', limit_page_length=0):
            if person.employee in candidates:
                candidates[person.employee].append(person.name)
    base, remainder = divmod(9000, len(crew))
    rows, unresolved = [], []
    for index, employee in enumerate(crew):
        matches = candidates[employee]
        name = None
        if len(matches) == 1:
            person = frappe.get_doc('Sales Person', matches[0])
            if (person.employee == employee and not person.get('is_group')
                    and (not meta.get_field('enabled') or person.get('enabled'))
                    and _selectable(person, trip)):
                name = person.name
        if not name:
            unresolved.append(employee)
        # 10 percentage points extra for the lead. Distribute rounding cents in
        # saved crew order so every suggested split totals exactly 100%.
        points = base + (1000 if index == 0 else 0) + (1 if index < remainder else 0)
        rows.append(dict(sales_person=name, allocated_percentage=points / 100))
    warnings = []
    if unresolved:
        warnings.append('Sales Person mapping or selection permission needs review for assigned crew: '
            + ', '.join(unresolved) + '. Link one enabled, non-group Sales Person to each Employee, '
            'or complete the blank Sales Team rows manually. Driver is the first row; assistants follow route order.')
    return rows, warnings


def _selectable(person, trip):
    actor = policy.ACTOR.get()
    if actor:
        if (actor['trip'].name != trip.name or actor['trip'].company != trip.company
                or getattr(frappe.local, 'request', None) is not None
                or frappe.session.user != actor['setup'].execution_user):
            return False
        user, selected = actor['setup'].execution_user, actor['roles']
        permitted = frappe.permissions.get_allowed_docs_for_doctype(
            frappe.permissions.get_user_permissions(actor['session'].terminal_user).get('Company', []),
            'Sales Person')
        if permitted and trip.company not in permitted:
            return False
    else:
        if (roles.current_actor() is not None or getattr(frappe.local, 'request', None) is None
                or getattr(frappe.local, 'cfg_mobile_actor', None) is not None):
            return False
        user, selected = frappe.session.user, frappe.get_roles(frappe.session.user)
    meta = frappe.get_meta('Sales Person')
    employee_field = meta.get_field('employee')
    owner = person.owner == (actor['session'].terminal_user if actor else user)
    for right in ('read', 'select'):
        if actor and not roles.allowed(meta.permissions, selected, right, is_owner=owner):
            continue
        if (employee_field and (actor or employee_field.get('permlevel')) and user != 'Administrator'
                and not roles.field_allowed(meta.permissions, selected, employee_field, right, is_owner=owner)):
            continue
        if frappe.permissions.has_permission('Sales Person', right, doc=person,
                user=user, raise_exception=False):
            return True
    return False
