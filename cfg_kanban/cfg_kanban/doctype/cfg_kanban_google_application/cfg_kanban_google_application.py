import frappe
from frappe.model.document import Document


class CFGKanbanGoogleApplication(Document):
    def validate(self):
        from cfg_kanban.services.route_planner_model import _GOOGLE_APPLICATION_WRITE
        if not _GOOGLE_APPLICATION_WRITE.get():
            frappe.throw('Google application receipts are controlled; use Apply Google Proposal')

    def on_trash(self):
        frappe.throw('Google application decisions retain their audit history')
