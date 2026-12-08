import frappe
from frappe.model.document import Document


class CFGKanbanProcessTask(Document):
    def validate(self):
        before=self.get_doc_before_save()
        if self.get('resource_cycle') or before and before.get('resource_cycle'):
            from cfg_kanban.services.production_resources import protect_qc_task
            protect_qc_task(self)
        if self.status == "Completed" and self.verification_required and not self.verified_on:
            frappe.throw("Supervisor verification is required before this Process Task is completed")

    def on_trash(self):
        if self.get('resource_cycle'):frappe.throw('Resource QC history cannot be deleted')
