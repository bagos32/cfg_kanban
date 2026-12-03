"""Native read queries for an approved display's delegated office scope.

Frappe v15 execute(user=...) checks DocType access before assigning that user.
Set the identity in the constructor and field checks; require Read (never select-only access).
The HTTP request stays Guest; no user switch or ignore-permissions query is used.
"""
import frappe
from frappe.model import get_permitted_fields
from frappe.model.db_query import DatabaseQuery


def _plain_fields(fields):
    # This reader is intentionally restricted to explicit columns of one DocType.
    # No joins, aliases, wildcards or SQL expressions can bypass field validation.
    if not isinstance(fields, (list, tuple)) or not fields or any(
            not isinstance(field, str) or not field.isascii() or not field.isidentifier() for field in fields):
        frappe.throw('Display reads require explicit plain field names', frappe.PermissionError)
    return list(dict.fromkeys(fields))


class _DisplayReadQuery(DatabaseQuery):
    def _set_permission_map(self, doctype, parent_doctype=None):
        # v15's default infers select/read from the request user. A device request
        # remains Guest, so explicitly require the approving user's Read right.
        frappe.has_permission(doctype, ptype='read', parent_doctype=parent_doctype or self.doctype,
                              user=self.user, throw=True)
        self.permission_map[doctype] = 'read'


    def apply_fieldlevel_read_permissions(self):
        # v15's native method omits user= when asking get_permitted_fields,
        # so it strips links/quantities using the current Guest session. Keep
        # native field rights but evaluate them under this query's authority.
        # All other native row/Company/permission-query conditions still run.
        fields = _plain_fields(self.fields)
        allowed = set(get_permitted_fields(self.doctype, parenttype=self.parent_doctype,
            user=self.user, permission_type='read', ignore_virtual=True))
        if self.flags.ignore_permissions or not set(fields).issubset(allowed):
            frappe.throw('The display authorizing user cannot read all required production fields', frappe.PermissionError)
        self.fields = fields


def readable_rows(doctype, *, user, fields, filters, limit_page_length, parent_doctype=None, or_filters=None, distinct=False):
    if not user or user == 'Guest':
        frappe.throw('Display reads require their approving office user', frappe.PermissionError)
    extra = {}
    if parent_doctype:
        extra['parent_doctype'] = parent_doctype
    if or_filters:
        extra['or_filters'] = or_filters
    if distinct:
        extra['distinct'] = True
    return _DisplayReadQuery(doctype, user=user).execute(
        fields=_plain_fields(fields), filters=filters, user=user, limit_page_length=limit_page_length,
        ignore_permissions=False, **extra,
    )
