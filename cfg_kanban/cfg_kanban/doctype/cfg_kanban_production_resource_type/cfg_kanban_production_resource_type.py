import frappe
from frappe.model.document import Document
class CFGKanbanProductionResourceType(Document):
    def validate(self):frappe.only_for('System Manager')
