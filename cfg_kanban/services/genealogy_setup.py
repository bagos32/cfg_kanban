"""Add only approved genealogy Read; preserve every existing mutation permission."""
import json

import frappe

from cfg_kanban.services.genealogy_access import STOCK_ROLE, READ_TYPES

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
    if not frappe.db.exists('Role', STOCK_ROLE):
        frappe.get_doc({'doctype': 'Role', 'role_name': STOCK_ROLE, 'desk_access': 1}).insert(ignore_permissions=True)
    from frappe.permissions import add_permission, update_permission_property
    for doctype in READ_TYPES:
        if not frappe.db.exists('DocType', doctype):
            continue
        before = signature(frappe.get_meta(doctype, cached=False), exclude_stock_read=True)
        existing = frappe.db.get_value('Custom DocPerm',
            {'parent': doctype, 'role': STOCK_ROLE, 'permlevel': 0, 'if_owner': 0}, 'name')
        if not existing:
            add_permission(doctype, STOCK_ROLE, ptype='read')
        update_permission_property(doctype, STOCK_ROLE, 0, 'read', 1)
        frappe.clear_cache(doctype=doctype)
        if signature(frappe.get_meta(doctype, cached=False), exclude_stock_read=True) != before:
            frappe.throw('Genealogy setup changed an existing protected permission. Roll back migration and review the role matrix.')
    # Page sync adds the two shell roles without removing existing Page Custom Roles.
    # No native ERP transaction, credential, File, User or Employee permission is granted.
