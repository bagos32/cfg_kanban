"""Explicit trusted-install Read grants, without permission-row default leakage.

Not whitelisted. Callers own their feature scope and before/after matrix guards.
Existing rows retain every right except the exact approved Read/Report additions.
"""
import frappe

RIGHTS = ('select', 'read', 'write', 'create', 'delete', 'submit', 'cancel', 'amend',
          'report', 'export', 'import', 'share', 'print', 'email')


def ensure_read_permission(doctype, role, *, report=False):
    from frappe.permissions import setup_custom_perms, update_permission_property

    # Native setup preserves the current standard matrix if no custom matrix
    # exists. Do not reset/copy over an already-customized role matrix.
    setup_custom_perms(doctype)
    existing = frappe.db.get_value('Custom DocPerm',
        {'parent': doctype, 'role': role, 'permlevel': 0, 'if_owner': 0},
        ['name', 'read', 'report'], as_dict=True)
    additions = ('read', 'report') if report else ('read',)
    if existing:
        for right in additions:
            if not int(existing.get(right) or 0):
                # The native default validates/normalizes the whole DocType's
                # permission matrix. This trusted additive migration must only
                # change this exact non-owner level-zero row.
                update_permission_property(doctype, role, 0, right, 1,
                                           validate=False, if_owner=0)
        return

    # Native Custom DocPerm defaults include export=1. Explicitly supply every
    # right instead of calling add_permission with only read=1.
    rights = {right: int(right in additions) for right in RIGHTS}
    frappe.get_doc(dict(doctype='Custom DocPerm', parent=doctype,
        parenttype='DocType', parentfield='permissions', role=role,
        permlevel=0, if_owner=0, **rights)).insert(ignore_permissions=True)
