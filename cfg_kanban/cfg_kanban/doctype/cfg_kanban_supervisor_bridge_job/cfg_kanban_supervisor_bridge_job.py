import frappe
from frappe.model.document import Document


class CFGKanbanSupervisorBridgeJob(Document):
    def validate(self):
        if not self.flags.get('cfg_supervisor_bridge'):
            frappe.throw('Supervisor bridge Jobs are system-controlled; use the Supervisor Panel', frappe.PermissionError)

    def on_trash(self):
        frappe.throw('Supervisor bridge audit history cannot be deleted')
