import frappe
from frappe.model.document import Document


class CFGKanbanDriverBridgeJob(Document):
    def validate(self):
        if not self.flags.get("cfg_driver_bridge_job"):
            frappe.throw("Driver bridge jobs are controlled; use Driver Route")

    def on_trash(self):
        frappe.throw("Driver bridge audit history cannot be deleted")
