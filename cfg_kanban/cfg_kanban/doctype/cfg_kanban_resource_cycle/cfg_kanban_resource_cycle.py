import frappe
from frappe.model.document import Document
class CFGKanbanResourceCycle(Document):
    def validate(self):
        from cfg_kanban.services.production_resources import WRITING
        if not WRITING.get():frappe.throw('Resource occupancy is controlled by production reporting, QC and resource actions',frappe.PermissionError)
    def on_trash(self):frappe.throw('Resource occupancy history cannot be deleted')
