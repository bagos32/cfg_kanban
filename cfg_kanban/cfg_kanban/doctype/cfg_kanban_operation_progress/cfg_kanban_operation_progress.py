import frappe
from frappe.model.document import Document


class CFGKanbanOperationProgress(Document):
    def validate(self):
        if self.is_new():
            if self.get('material_consumption_corrections_json'):
                frappe.throw('Material consumption corrections require the authorized correction action')
            if self.get("material_consumption_json"):
                from cfg_kanban.services.finished_certificate_data import CAPTURING
                if not CAPTURING.get():
                    frappe.throw("Material consumption evidence is recorded by controlled production Progress")
        else:
            before = self.get_doc_before_save()
            if before and (before.get("material_consumption_json") != self.get("material_consumption_json") or
                    before.get('material_consumption_corrections_json') != self.get('material_consumption_corrections_json')):
                frappe.throw("Progress material consumption evidence is immutable")

    def before_update_after_submit(self):
        frappe.throw("Progress records are immutable; create a correction entry")

    def on_trash(self):
        frappe.throw("Progress records are immutable")
