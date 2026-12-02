"""Native read queries for an approved display's delegated office scope.

Frappe v15 execute(user=...) checks DocType access before assigning that user.
Set the identity in the constructor, and require Read (never select-only access).
The HTTP request stays Guest; no user switch or ignore-permissions query is used.
"""
import frappe
from frappe.model.db_query import DatabaseQuery


class _DisplayReadQuery(DatabaseQuery):
    def _set_permission_map(self, doctype, parent_doctype=None):
        # v15's default infers select/read from the request user. A device request
        # remains Guest, so explicitly require the approving user's Read right.
        frappe.has_permission(doctype, ptype='read', parent_doctype=parent_doctype or self.doctype,
                              user=self.user, throw=True)
        self.permission_map[doctype] = 'read'


def readable_rows(doctype, *, user, fields, filters, limit_page_length):
    if not user or user == 'Guest':
        frappe.throw('Display reads require their approving office user', frappe.PermissionError)
    return _DisplayReadQuery(doctype, user=user).execute(
        fields=fields, filters=filters, user=user, limit_page_length=limit_page_length,
        ignore_permissions=False,
    )
