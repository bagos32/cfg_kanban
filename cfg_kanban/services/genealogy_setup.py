"""Add only approved genealogy Read; preserve every existing mutation permission."""
import json

import frappe

from cfg_kanban.services.genealogy_access import STOCK_ROLE, READ_TYPES
from cfg_kanban.services.read_permission_setup import ensure_read_permission

OTHER_RIGHTS = ('select', 'write', 'create', 'submit', 'cancel', 'delete', 'amend', 'report',
                'export', 'print', 'email', 'import', 'share')


def signature(meta, *, exclude_stock_read=False):
    result = []
    for row in meta.permissions:
        if exclude_stock_read and row.role == STOCK_ROLE and not row.get('permlevel') and not row.get('if_owner'):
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
        if not frappe.db.exists('Role', STOCK_ROLE):
            frappe.get_doc({'doctype': 'Role', 'role_name': STOCK_ROLE, 'desk_access': 1}).insert(ignore_permissions=True)
        for doctype in READ_TYPES:
            if not frappe.db.exists('DocType', doctype):
                continue
            before = signature(frappe.get_meta(doctype, cached=False), exclude_stock_read=True)
            touched.append(doctype)
            ensure_read_permission(doctype, STOCK_ROLE)
            frappe.clear_cache(doctype=doctype)
            if signature(frappe.get_meta(doctype, cached=False), exclude_stock_read=True) != before:
                frappe.throw('Genealogy setup stopped for ' + doctype +
                    ': an existing protected permission changed. Review this DocType role matrix.')
    except Exception:
        # Restore this installer's own Role/Custom DocPerm changes, including
        # earlier source types. Never commit, reset permissions or disable the guard.
        frappe.db.rollback(save_point=point)
        for doctype in touched:
            frappe.clear_cache(doctype=doctype)
        frappe.clear_cache()
        raise
    frappe.clear_cache()
    # Page sync adds shell roles without removing existing Page Custom Roles.
    # No native ERP transaction, credential, File, User or Employee permission is granted.
