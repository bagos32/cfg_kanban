import frappe
from frappe.model.document import Document


class CFGKanbanSupervisorBridgeJob(Document):
    def validate(self):
        if not self.flags.get('cfg_supervisor_bridge'):
            frappe.throw('Supervisor bridge Jobs are system-controlled; use the Supervisor Panel', frappe.PermissionError)

        from cfg_kanban.services.production_short_close_model import ACTIONS
        if self.action in ACTIONS:
            if not self.production_cycle or not self.permission_mode:
                frappe.throw('Production short-close Jobs need their exact Cycle and permission mode')
        elif self.action not in ('Approve Signal', 'Cancel Signal') or not self.source_signal or not self.permission_bridge:
            frappe.throw('Signal Jobs need their exact Signal and Permission Bridge')

    def on_trash(self):
        frappe.throw('Supervisor bridge audit history cannot be deleted')
