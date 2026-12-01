import frappe
from frappe.model.document import Document
from cfg_kanban.integrations.journey_policy import WRITE

class CFGKanbanJourneyStop(Document):
    def validate(self):
        if not WRITE.get():
            frappe.throw('Journey records are controlled; use the Driver Route or Supervisor Live Map')

    def on_trash(self):
        frappe.throw('Journey records retain their audit history')
