import frappe
from frappe.model.document import Document


class CFGKanbanBridgeJob(Document):
    def validate(self):
        if not self.flags.get("cfg_bridge_job"):
            frappe.throw("Bridge jobs are controlled; use the Kanban operation")

    def on_trash(self):
        frappe.throw("Bridge audit history cannot be deleted")
