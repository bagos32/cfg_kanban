import frappe
from frappe.model.document import Document


class CFGKanbanProductionOutputClaim(Document):
    def validate(self):
        from cfg_kanban.services.production_output_topups import WRITING
        if not WRITING.get():
            frappe.throw('Use the controlled production output declaration and receipt actions')

    def on_trash(self):
        frappe.throw('Production output top-up history cannot be deleted')
