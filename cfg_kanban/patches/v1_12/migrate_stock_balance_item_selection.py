"""Move the saved Stock Balance single-Item filter into its multi-Item table.

Only Profile configuration changes. Keep existing multi-selections unchanged;
clear the legacy fallback so removing the final pill really selects all Items.
The native patch transaction owns commit/rollback; no stock records are touched.
"""
import frappe

PROFILE = 'CFG Kanban Dashboard Profile'


def execute():
    migrated = 0
    for row in frappe.get_all(PROFILE, filters={'view_type':'Stock Balance', 'stock_item':['is','set']},
                              fields=['name']):
        profile = frappe.get_doc(PROFILE, row.name, for_update=True)
        item = profile.get('stock_item')
        if not item:
            continue
        if not profile.get('stock_items'):
            profile.append('stock_items', {'item_code':item}).insert(ignore_permissions=True)
        frappe.db.set_value(PROFILE, profile.name, 'stock_item', None, update_modified=False)
        frappe.clear_document_cache(PROFILE, profile.name)
        migrated += 1
    return {'migrated_profiles':migrated}
