import frappe
from frappe.model.document import Document


class CFGKanbanProductionShortClose(Document):
    def validate(self):
        from cfg_kanban.services.production_short_close import MUTATION
        if MUTATION.get() != self.work_order:
            frappe.throw("Short-close facts are controlled; use the Production Short Close review", frappe.PermissionError)

    def on_trash(self):
        frappe.throw("Production short-close audit records cannot be deleted", frappe.PermissionError)
