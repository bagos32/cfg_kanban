import frappe
from frappe.model.document import Document


class CFGKanbanMobileAccess(Document):
    def validate(self):
        frappe.only_for('System Manager')
