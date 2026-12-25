import frappe
from frappe.model.document import Document


class CFGKanbanMaterialSourceRecovery(Document):
    def validate(self):
        from cfg_kanban.services.material_source_recovery import CREATE
        if not self.is_new() or not CREATE.get():
            frappe.throw("Source recovery approvals are immutable; use the reviewed Supervisor recovery action")

    def on_trash(self):
        frappe.throw("Source recovery approvals cannot be deleted")
