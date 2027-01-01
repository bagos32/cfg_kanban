"""Add Stock User/Driver genealogy Read; preserve existing mutation permissions."""
import json

import frappe

from cfg_kanban.services.genealogy_access import STOCK_ROLE, DRIVER_ROLE, READ_ROLES, READ_TYPES
from cfg_kanban.services.read_permission_setup import ensure_read_permission

OTHER_RIGHTS = ('select', 'write', 'create', 'submit', 'cancel', 'delete', 'amend', 'report',
                'export', 'print', 'email', 'import', 'share')


def signature(meta, *, exclude_stock_read=False, exclude_feature_read=False):
    result = []
    approved = READ_ROLES if exclude_feature_read else ({STOCK_ROLE} if exclude_stock_read else set())
    for row in meta.permissions:
        if row.role in approved and not row.get('permlevel') and not row.get('if_owner'):
            # An absent read-only row and an explicit zero row are equivalent
            # for the protected rights. Other role/level/ownership rows are exact.
            if not any(row.get(key) for key in OTHER_RIGHTS):
                continue
            keys = ('role', 'permlevel', 'if_owner', *OTHER_RIGHTS)
        else:
            keys = ('role', 'permlevel', 'if_owner', 'read', *OTHER_RIGHTS)
        result.append(json.dumps({key: row.get(key) or 0 for key in keys}, sort_keys=True))
    return sorted(result)


def ensure_genealogy():
    point = 'cfg_genealogy_permissions'
    touched = []
    frappe.db.savepoint(point)
    try:
        for role in sorted(READ_ROLES):
            if not frappe.db.exists('Role', role):
                frappe.get_doc({'doctype': 'Role', 'role_name': role, 'desk_access': 1}).insert(ignore_permissions=True)
        for doctype in READ_TYPES:
            if not frappe.db.exists('DocType', doctype):
                continue
            before = signature(frappe.get_meta(doctype, cached=False), exclude_feature_read=True)
            touched.append(doctype)
            for role in sorted(READ_ROLES):
                ensure_read_permission(doctype, role)
            frappe.clear_cache(doctype=doctype)
            if signature(frappe.get_meta(doctype, cached=False), exclude_feature_read=True) != before:
                frappe.throw('Genealogy setup stopped for ' + doctype +
                    ': an existing protected permission changed. Review this DocType role matrix.')
        # A site's Custom Role list replaces the Page's standard shell roles.
        # Add only the approved Driver member; retain all existing custom members.
        for name in frappe.get_all('Custom Role', filters={'page': 'material-genealogy'},
                                   pluck='name', limit_page_length=0):
            page = frappe.get_doc('Custom Role', name)
            if not any(row.role == DRIVER_ROLE for row in page.roles):
                page.append('roles', {'role': DRIVER_ROLE})
                page.save(ignore_permissions=True)
    except Exception:
        # Restore this installer's own Role/Custom DocPerm changes, including
        # earlier source types. Never commit, reset permissions or disable the guard.
        frappe.db.rollback(save_point=point)
        for doctype in touched:
            frappe.clear_cache(doctype=doctype)
        frappe.clear_cache()
        raise
    frappe.clear_cache()
    # Page shell membership never replaces the Reader's current authority checks.
    # No native ERP transaction, credential, File, User or Employee permission is granted.
