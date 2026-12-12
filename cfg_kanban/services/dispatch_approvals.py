"""Bounded Supervisor Centre adapter; Dispatch Plans remain the approval record.

This adapter reads an approved projection and calls the existing locked Kanban
transition. It never changes HTTP identity, grants native rights or posts stock.
"""
import hmac

import frappe
from frappe.utils import cint, getdate

from cfg_kanban.services import dispatch_planning as planning
from cfg_kanban.services import permission_bridge_model as roles
from cfg_kanban.services.operator_auth import require_operator


PLAN = 'CFG Kanban Dispatch Plan'
BRIDGE = 'CFG Kanban Permission Bridge'
SIGNAL_TYPE = 'Dispatch Approval'
READ_FIELDS = (
    'state', 'company', 'business_label', 'dispatch_profile', 'dispatch_responsibility',
    'dispatch_point', 'tag_policy', 'stock_rotation_policy', 'destination_assignment_policy',
    'source_warehouse', 'destination_warehouse', 'plan_type', 'fulfilment_mode',
    'customer', 'customer_site', 'sales_order', 'required_date', 'trip_date', 'priority',
    'office_delivery_trip', 'vehicle_reference', 'submitted_by_operator', 'submitted_on',
    'created_on', 'approved_by_operator', 'approved_on',
)
LINE_FIELDS = ('item_code', 'item_name', 'batch_no', 'stock_uom', 'requested_qty',
               'customer', 'customer_site', 'sales_order', 'cancelled_before_loading')


def _deny(message):
    # Quiet candidate filtering must not accumulate Frappe popup messages.
    raise frappe.PermissionError(message)


def _operator(token, interactive=False):
    operator, session = require_operator(token, touch_activity=interactive)
    if (operator.kanban_role not in ('Supervisor', 'Development Proxy')
            or not cint(operator.get('can_override'))):
        _deny('Identify a Kanban Supervisor with Override permission for Dispatch Approval')
    if (not operator.employee or operator.employee != session.employee
            or frappe.db.get_value('Employee', operator.employee, 'status') != 'Active'):
        _deny('The supervisor Employee identity is inactive or changed')
    return operator, session


def _company_allowed(company, terminal_user, doctype=PLAN):
    allowed = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(terminal_user).get('Company', []), doctype)
    return not allowed or company in allowed


def _native_read(doctype, session, doc=None):
    """Use only this HTTP terminal's real permissions, never a private executor."""
    if (roles.current_actor() is not None or getattr(frappe.local, 'request', None) is None
            or getattr(frappe.local, 'cfg_mobile_actor', None) is not None
            or frappe.session.user != session.terminal_user):
        return False
    return frappe.permissions.has_permission(doctype, 'read', doc=doc,
        user=session.terminal_user, raise_exception=False)


def _companies(operator, session):
    companies = set()
    if _native_read(PLAN, session) and _native_read('Company', session):
        companies.update(frappe.get_list('Company', pluck='name', limit_page_length=0))
    assigned = {r.get('company') for r in operator.get('erp_bridge_roles') or [] if r.get('company')}
    if assigned:
        companies.update(frappe.get_all(BRIDGE,
            filters={'enabled': 1, 'allow_dispatch_approvals': 1, 'company': ['in', sorted(assigned)]},
            pluck='company', limit_page_length=0))
    return sorted(company for company in companies
                  if _company_allowed(company, session.terminal_user))


def _field_rights(meta, selected, fields, owner, field_meta=None):
    for name in fields:
        field = (field_meta or meta).get_field(name)
        if not field or not roles.field_allowed(meta.permissions, selected, field, 'read', is_owner=owner):
            _deny('The selected roles cannot read the Dispatch Approval fields')


def _authorize(plan, operator, session, detail=False):
    """Re-resolve Company, role validity and dispatch scope for every request."""
    if not (planning._view_all(operator)
            or plan.dispatch_responsibility in planning._responsibilities(operator)):
        _deny('This Dispatch Plan is outside your Kanban dispatch responsibility')
    if not plan.company or not _company_allowed(plan.company, session.terminal_user):
        _deny('This Company is outside the terminal user Company permissions')
    company = frappe.get_doc('Company', plan.company)
    setup_name = frappe.db.get_value(BRIDGE,
        {'company': plan.company, 'enabled': 1, 'allow_dispatch_approvals': 1}, 'name')
    meta = frappe.get_meta(PLAN)
    owner = plan.owner == session.terminal_user
    selected = []
    if setup_name:
        context = dict(company=plan.company, responsibility=plan.dispatch_responsibility,
                       operation=None, workstation=None)
        assignments = operator.get('erp_bridge_roles') or []
        active = {r.get('erp_role') for r in assignments if r.get('erp_role')
                  and not frappe.get_doc('Role', r.get('erp_role')).disabled}
        selected = roles.selected_roles(assignments, context, active, getdate())
    if selected:
        # A matching mirror keeps its field/executor ceilings even when native
        # rights are broader. Never retry its denial through another authority.
        if session.get('development_proxy'):
            _deny('Use a real supervisor operator session for mirrored Dispatch Approval')
        setup = frappe.get_doc(BRIDGE, setup_name)
        selected = sorted(set(selected) | (set(frappe.get_roles(session.terminal_user)) & {'All', 'Desk User'}))
        if not roles.allowed(meta.permissions, selected, 'read', is_owner=owner):
            _deny('Mirrored ERP roles need Read on CFG Kanban Dispatch Plan')
        if (not _company_allowed(plan.company, session.terminal_user, 'Company')
                or not roles.allowed(frappe.get_meta('Company').permissions, selected, 'read',
                                     is_owner=company.owner == session.terminal_user)):
            _deny('Mirrored ERP roles cannot read this Company')
        executor = frappe.get_doc('User', setup.execution_user)
        if (not executor.enabled or executor.user_type != 'System User'
                or executor.name in ('Administrator', 'Guest', session.terminal_user)):
            _deny('The private bridge execution user is unavailable')
        for doctype, doc in ((PLAN, plan), ('Company', company)):
            if not frappe.has_permission(doctype, 'read', doc=doc, user=executor.name):
                _deny('The private execution user cannot read this Dispatch Plan or Company')
        mode = 'Mirrored ERP Roles'
    else:
        for doctype, doc in ((PLAN, plan), ('Company', company)):
            if not _native_read(doctype, session, doc):
                _deny('Native Read is unavailable for this Dispatch Plan or Company. '
                      'Use an authorised ERP login or assign a current Company/responsibility mirror.')
        selected = frappe.get_roles(session.terminal_user)
        mode = 'Native ERP User'
    if mode == 'Mirrored ERP Roles' or session.terminal_user != 'Administrator':
        _field_rights(meta, selected, READ_FIELDS, owner)
        if detail:
            _field_rights(meta, selected, ('lines',), owner)
            _field_rights(meta, selected, LINE_FIELDS, owner,
                          frappe.get_meta('CFG Kanban Dispatch Plan Line'))
    return mode


def _summary(plan, mode):
    return dict(name=plan.name, signal_type=SIGNAL_TYPE, permission_mode=mode,
                **{field: plan.get(field) for field in READ_FIELDS})


def _review_hash(plan):
    # Approval timestamps/state change on a successful retry, review facts do not.
    fields = [f for f in READ_FIELDS if f not in ('state', 'approved_by_operator', 'approved_on')]
    return roles.fingerprint(dict(plan=plan.name, facts={f: plan.get(f) for f in fields},
        policy={field: plan.get(field) for field in ('profile_snapshot_hash', 'profile_snapshot_json',
            'approval_required', 'allow_supervisor_override', 'auto_submit_stock_transfer',
            'route_approval_required', 'existing_lorry_stock_only', 'office_stop_key', 'office_source_hash')},
        lines=[dict(name=row.name, **{f: row.get(f) for f in LINE_FIELDS}) for row in plan.lines]))


@frappe.whitelist(methods=['POST'])
def list_dispatch_approvals(operator_session_token, start=0, page_length=30,
                            priority=None, search=None, interactive=0):
    operator, session = _operator(operator_session_token, bool(cint(interactive)))
    start, size = max(0, cint(start)), min(50, max(1, cint(page_length) or 30))
    companies = _companies(operator, session)
    filters = {'state': 'Awaiting Approval', 'company': ['in', companies or ['__none__']]}
    if not planning._view_all(operator):
        filters['dispatch_responsibility'] = ['in', sorted(planning._responsibilities(operator)) or ['__none__']]
    if priority and priority != 'All':
        if priority not in ('Low', 'Normal', 'High', 'Urgent'):
            frappe.throw('Choose a valid Dispatch Approval priority')
        filters['priority'] = priority
    search = str(search or '').strip()[:100]
    or_filters = [[f, 'like', '%' + search + '%'] for f in
                  ('name', 'company', 'customer', 'customer_site', 'sales_order', 'office_delivery_trip',
                   'source_warehouse', 'destination_warehouse', 'business_label')] if search else None
    candidates = frappe.get_all(PLAN, filters=filters, or_filters=or_filters, pluck='name',
        order_by='submitted_on asc, creation asc, name asc', limit_start=start, limit_page_length=size + 1)
    rows = []
    for name in candidates[:size]:
        try:
            plan = frappe.get_doc(PLAN, name)
            mode = _authorize(plan, operator, session)
            if plan.state == 'Awaiting Approval':
                rows.append(_summary(plan, mode))
        except frappe.PermissionError:
            continue
    return dict(signal_type=SIGNAL_TYPE, rows=rows, start=start,
                next_start=start + size if len(candidates) > size else None,
                operator=dict(employee=operator.employee,
                    employee_name=frappe.db.get_value('Employee', operator.employee, 'employee_name') or operator.employee))


@frappe.whitelist(methods=['POST'])
def review_dispatch_approval(dispatch_plan, operator_session_token):
    operator, session = _operator(operator_session_token, True)
    plan = frappe.get_doc(PLAN, dispatch_plan)
    mode = _authorize(plan, operator, session, detail=True)
    return dict(**_summary(plan, mode), review_hash=_review_hash(plan),
                can_approve=plan.state == 'Awaiting Approval',
                lines=[{field: row.get(field) for field in LINE_FIELDS} for row in plan.lines])


@frappe.whitelist(methods=['POST'])
def approve_dispatch_approval(dispatch_plan, review_hash, event_token, operator_session_token):
    planning._require_event_token(event_token)
    operator, session = _operator(operator_session_token, True)
    plan = planning._locked_authorized_plan(dispatch_plan, operator)
    mode = _authorize(plan, operator, session, detail=True)
    if not review_hash or not hmac.compare_digest(str(review_hash), _review_hash(plan)):
        frappe.throw('This Dispatch Plan changed after review. Review its current details before approving.')
    already_approved = bool(plan.state == 'Approved' or (plan.get('existing_lorry_stock_only')
                                                        and plan.state == 'Ready for Fulfilment'))
    planning._approve_locked_plan(plan, operator, session, event_token)
    return dict(**_summary(plan, mode), already_approved=already_approved)
