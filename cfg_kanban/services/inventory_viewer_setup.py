"""Add only the dedicated Viewer grants; never assign users or clone a stock role."""
import json

import frappe
from cfg_kanban.services.inventory_report_access import REPORT, VIEWER, HU, FIELDS
from cfg_kanban.services import inventory_report_routes as routes

CONTROLLERS = {
    'Report': 'cfg_kanban.services.inventory_report_controllers.CFGInventoryReport',
    'File': 'cfg_kanban.services.inventory_report_controllers.CFGInventoryFile',
    'Prepared Report': 'cfg_kanban.services.inventory_report_controllers.CFGInventoryPreparedReport',
}
RIGHTS = ('select', 'read', 'report', 'write', 'create', 'submit', 'cancel', 'delete', 'amend',
          'export', 'print', 'email', 'import', 'share')
MUTATIONS = ('write', 'create', 'submit', 'cancel', 'delete', 'amend', 'import', 'share')


def _signature(meta):
    rows = [{key: row.get(key) or 0 for key in ('role', 'permlevel', 'if_owner', *RIGHTS)}
            for row in meta.permissions if row.role != VIEWER]
    return sorted(json.dumps(row, sort_keys=True) for row in rows)


def ensure_viewer():
    # The extension inherits the prior effective controller for unrelated
    # records. It must win hook resolution to guard target content operations.
    hooks = frappe.get_hooks('override_doctype_class') or {}
    for doctype, expected in CONTROLLERS.items():
        configured = hooks.get(doctype, [])
        configured = [configured] if isinstance(configured, str) else list(configured)
        if not configured or configured[-1] != expected:
            frappe.throw('Inventory Viewer needs integration with another installed ' + doctype +
                         ' controller override before its fresh-only controls can be enabled.')
    entry_hooks = frappe.get_hooks('override_whitelisted_methods') or {}
    for method, expected in routes.OVERRIDES.items():
        configured = entry_hooks.get(method, [])
        configured = [configured] if isinstance(configured, str) else list(configured)
        if not configured or configured[-1] != expected:
            frappe.throw('Inventory Viewer fresh-only entry-point overrides must be active before granting report access.')
    for table in ('DocPerm', 'Custom DocPerm'):
        for row in frappe.get_all(table, filters={'role': VIEWER}, fields=['parent', *MUTATIONS], limit_page_length=0):
            if any(int(row.get(right) or 0) for right in MUTATIONS):
                frappe.throw('The existing CFG Kanban Inventory Viewer role has mutation permissions. '
                             'Review its role matrix before installing this read-only policy.')
    if not frappe.db.exists('Role', VIEWER):
        frappe.get_doc({'doctype': 'Role', 'role_name': VIEWER, 'desk_access': 1}).insert(ignore_permissions=True)
    from frappe.permissions import add_permission, update_permission_property
    for doctype in FIELDS:
        if not frappe.db.exists('DocType', doctype):
            continue
        before = _signature(frappe.get_meta(doctype, cached=False))
        existing = frappe.db.get_value('Custom DocPerm',
            {'parent': doctype, 'role': VIEWER, 'permlevel': 0, 'if_owner': 0}, 'name')
        if not existing:
            add_permission(doctype, VIEWER, ptype='read')
        update_permission_property(doctype, VIEWER, 0, 'read', 1)
        if doctype == HU:
            update_permission_property(doctype, VIEWER, 0, 'report', 1)
        frappe.clear_cache(doctype=doctype)
        if _signature(frappe.get_meta(doctype, cached=False)) != before:
            frappe.throw('Inventory Viewer setup changed another role matrix; migration must be rolled back and reviewed.')
    report = frappe.get_doc('Report', REPORT)
    report.prepared_report = 0
    if not any(row.role == VIEWER for row in report.roles):
        report.append('roles', {'role': VIEWER})
    report.save(ignore_permissions=True)
    # Native Custom Role overrides replace the Report's standard list. Append
    # only this approved Viewer role, preserving every existing custom member.
    for name in frappe.get_all('Custom Role', filters={'report': REPORT}, pluck='name', limit_page_length=0):
        custom = frappe.get_doc('Custom Role', name)
        if not any(row.role == VIEWER for row in custom.roles):
            custom.append('roles', {'role': VIEWER})
            custom.save(ignore_permissions=True)
    _secure_legacy_results()


def _secure_legacy_results():
    # Preserve audit records and bytes. Tighten any nonstandard historical public
    # attachment through the native File controller, never direct file/stock SQL.
    for row in frappe.get_all('Report', fields=['name', 'prepared_report'], limit_page_length=0):
        if routes.is_inventory_report(row.name):
            if row.prepared_report:
                frappe.db.set_value('Report', row.name, 'prepared_report', 0, update_modified=False)
    for row in frappe.get_all('File', filters={'attached_to_doctype': 'Prepared Report', 'is_private': 0},
                             fields=['name', 'attached_to_name'], limit_page_length=0):
        if not routes.protected_prepared(row.attached_to_name):
            continue
        marker = routes.PRIVACY_REPAIR.set(True)
        try:
            document = frappe.get_doc('File', row.name)
            document.is_private = 1
            document.save(ignore_permissions=True)
            document.add_comment('Info', 'Inventory Balance saved result made private by the fresh-only report migration. Audit content retained.')
        finally:
            routes.PRIVACY_REPAIR.reset(marker)
