import frappe
from frappe.model.document import Document


class CFGKanbanGooglePreview(Document):
    def validate(self):
        if not self.flags.get('cfg_google_preview'):
            frappe.throw('Google preview audit facts are controlled; use Google Trip Preview')

    def on_trash(self):
        frappe.throw('Google preview request metadata is retained for usage and retry audit')
