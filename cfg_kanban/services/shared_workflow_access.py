"""Read-only audit-Employee exceptions inside explicitly authenticated workflows.

This is not a Frappe permission hook. Desk forms, reports and generic APIs never
enter this scope. Native roles/controllers, Company and all other User Permissions
still apply; runtime assignment, ownership and action checks remain in the caller.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import copy
from functools import wraps
from inspect import signature


# Explicit historical fields only. Never infer this from read_only or an Employee
# field's label: Assigned Employee, job owner, current operator, competency,
# print-job owner and GPS publisher are authorization identities, not audit links.
AUDIT_EMPLOYEES = {
    'CFG Kanban Dispatch Plan': frozenset(('claimed_by_operator', 'created_by_operator',
        'submitted_by_operator', 'approved_by_operator', 'cancelled_by_operator')),
    'CFG Kanban Dispatch Allocation': frozenset(('loaded_by_operator', 'reserved_by_operator', 'released_by_operator')),
    'CFG Kanban Movement Manifest': frozenset(('dispatch_confirmed_by', 'receipt_confirmed_by', 'cancelled_by', 'created_by_operator')),
    'CFG Kanban Manifest Line': frozenset(('loading_confirmed_by', 'scanned_by', 'receipt_scanned_by')),
    'CFG Kanban Delivery Session': frozenset(('delivery_confirmed_by', 'cancelled_by_operator')),
    'CFG Kanban Delivery Allocation': frozenset(('reserved_by_operator',)),
    'CFG Kanban Delivery Proof': frozenset(('submitted_by_operator',)),
    'CFG Kanban Delivery Outcome': frozenset(('declared_by',)),
    'CFG Kanban Delivery Outcome Line': frozenset(('released_by',)),
    'CFG Kanban Return Case': frozenset(('qc_operator', 'created_by_operator', 'collected_by')),
    'CFG Kanban Return Custody Label': frozenset(('operator',)),
    'CFG Kanban Dispatch Review': frozenset(('opened_by_operator', 'closed_by_operator', 'resumed_by_operator')),
    'CFG Kanban Route Reconciliation': frozenset(('opened_by_operator', 'closed_by_operator')),
    'CFG Kanban Route Reconciliation Scan': frozenset(('scanned_by',)),
    'CFG Kanban Route Sheet': frozenset(('approved_by_operator', 'created_by_operator', 'cancellation_requested_by')),
    'CFG Kanban Route Stop': frozenset(('started_by_operator', 'override_approved_by', 'skipped_by', 'created_by_operator')),
    'CFG Kanban Container Content': frozenset(('loaded_by', 'unloaded_by')),
    'CFG Kanban Stock Adoption': frozenset(('allocated_by_operator', 'adopted_by_operator')),
    'CFG Kanban Handling Unit Quantity Ledger': frozenset(('operator',)),
}
_SCOPE = ContextVar('cfg_shared_workflow_reader', default=None)


def _framework(framework):
    if framework is None:
        import frappe
        return frappe
    return framework


def current_operator(framework=None):
    scope = _SCOPE.get()
    if scope is None:
        return None
    operator, employee, terminal = scope
    frappe = _framework(framework)
    if (frappe.session.user != terminal or terminal == 'Guest'
            or not employee or operator.employee != employee):
        frappe.throw('Operator identity changed; scan your operator QR again', frappe.PermissionError)
    return operator


@contextmanager
def operator_scope(operator, session, *, framework=None):
    """Private: call only with require_operator's freshly validated return values."""
    frappe = _framework(framework)
    if (not session.employee or operator.employee != session.employee
            or session.terminal_user != frappe.session.user or frappe.session.user == 'Guest'):
        frappe.throw('Operator identity changed; scan your operator QR again', frappe.PermissionError)
    marker = _SCOPE.set((operator, session.employee, session.terminal_user))
    try:
        yield operator
    finally:
        _SCOPE.reset(marker)


def operator_scoped(function):
    parameters = signature(function)

    @wraps(function)
    def scoped(*args, **kwargs):
        from cfg_kanban.services.operator_auth import require_operator
        arguments = parameters.bind(*args, **kwargs)
        operator, session = require_operator(arguments.arguments.get('operator_session_token'), touch_activity=False)
        with operator_scope(operator, session):
            return function(*args, **kwargs)
    return scoped


def _audit(field, doctype):
    return (field.options == 'Employee'
            and field.fieldname in AUDIT_EMPLOYEES.get(doctype, ()))


def _audit_only_denial(doc, user, actor, framework, ptype):
    """Frappe v15 User Permission comparisons, excluding only the catalogued links.

    Do not replace a denial unless an audit link actually caused it. Root/self,
    parent-context rules on children, strict empty links and non-audit fields
    keep the same semantics as native has_user_permission.
    """
    frappe = _framework(framework)
    permissions = frappe.permissions
    if not permissions.has_controller_permissions(doc, ptype, user=user):
        return False
    roles = dict(permissions.get_role_permissions(frappe.get_meta(doc.doctype), user=user,
        is_owner=(doc.get('owner') or '').lower() == user.lower()))
    if roles.get('has_if_owner_enabled'):
        roles.update(roles.get('if_owner', {}))
    if not roles.get(ptype):
        return False
    rules = permissions.get_user_permissions(user)
    allowed = permissions.get_allowed_docs_for_doctype(rules.get(doc.doctype, []), doc.doctype)
    if allowed and str(doc.name) not in allowed:
        return False
    strict = not doc.meta.issingle and frappe.get_system_settings('apply_strict_user_permissions')
    audit_denied = False
    for row in [doc, *doc.get_all_children()]:
        for field in frappe.get_meta(row.doctype).get_link_fields():
            if field.ignore_user_permissions or (not row.get(field.fieldname) and not strict):
                continue
            allowed = permissions.get_allowed_docs_for_doctype(rules.get(field.options, []), doc.doctype)
            if not allowed or str(row.get(field.fieldname)) in allowed:
                continue
            if not _audit(field, row.doctype):
                # Session ownership is not historical audit. A different driver
                # may read it only through the existing owner/team authorization,
                # which rechecks the current Trip assignment and Company.
                if row is doc and doc.doctype == 'CFG Kanban Delivery Session' and field.fieldname == 'started_by_operator' and field.options == 'Employee':
                    from cfg_kanban.services.customer_delivery import _can_view_delivery
                    if not _can_view_delivery(actor, doc):
                        return False
                else:
                    return False
            audit_denied = True
    return audit_denied


def check_permission(doc, ptype, *, framework=None):
    """Use only in the named Kanban services; never change native document flags."""
    if ptype not in ('read', 'print'):
        raise ValueError('Shared workflow exceptions support Read and Print only')
    actor = current_operator(framework)
    frappe = _framework(framework) if actor is not None else None
    if (actor is not None and doc.doctype in AUDIT_EMPLOYEES
            and frappe.permissions.get_user_permissions(frappe.session.user).get('Employee')):
        # Fast native success preserves shares and if-owner behavior. Use the
        # non-throwing check so successful fallback leaves no false error dialog.
        if frappe.has_permission(doc.doctype, doc=doc, ptype=ptype):
            return
        if _audit_only_denial(doc, frappe.session.user, actor, frappe, ptype):
            return
    doc.check_permission(ptype)


class _AuditMeta:
    """Query-local metadata view; never modify cached DocFields or site metadata."""
    def __init__(self, meta):
        self._meta = meta

    def __getattr__(self, name):
        return getattr(self._meta, name)

    def get_link_fields(self):
        fields = []
        for original in self._meta.get_link_fields():
            field = copy(original)
            if _audit(field, self._meta.name):
                field.ignore_user_permissions = 1
            fields.append(field)
        return fields


def readable_rows(doctype, *, framework=None, **kwargs):
    """Native query, including Company, owner, field and permission-query hooks.

    Only audit Employee match conditions change inside the explicit scope. Root
    DocType User Permissions and actual assignment/ownership links are untouched.
    """
    frappe = _framework(framework)
    if (current_operator(frappe) is None or doctype not in AUDIT_EMPLOYEES
            or not frappe.permissions.get_user_permissions(frappe.session.user).get('Employee')):
        return frappe.get_list(doctype, **kwargs)
    if kwargs.get('ignore_permissions') or kwargs.get('user') not in (None, frappe.session.user):
        frappe.throw('Shared workflow reads cannot change permission authority', frappe.PermissionError)
    from frappe.model.db_query import DatabaseQuery

    class WorkflowReadQuery(DatabaseQuery):
        def add_user_permissions(self, user_permissions):
            original = self.doctype_meta
            self._doctype_meta = _AuditMeta(original)
            try:
                return super().add_user_permissions(user_permissions)
            finally:
                self._doctype_meta = original

    return WorkflowReadQuery(doctype, user=frappe.session.user).execute(**kwargs)


def check_read(doc, *, framework=None):
    return check_permission(doc, "read", framework=framework)


def check_print(doc, *, framework=None):
    return check_permission(doc, "print", framework=framework)


def assert_company_access(company, doctype, *, framework=None):
    frappe = _framework(framework)
    frappe.get_doc('Company', company).check_permission('read')
    if frappe.session.user == 'Administrator':
        return
    rules = frappe.permissions.get_user_permissions(frappe.session.user)
    allowed = frappe.permissions.get_allowed_docs_for_doctype(rules.get('Company', []), doctype)
    if allowed and company not in allowed:
        frappe.throw('Company is outside this terminal user\'s permitted Companies', frappe.PermissionError)
