import frappe
from frappe.model.document import Document


class CFGCertificateOutputPool(Document):
    def validate(self):
        from cfg_kanban.services.certificate_inputs import WRITING
        if not WRITING.get():
            frappe.throw("Use the controlled Certificate Process actions")

    def on_trash(self):
        frappe.throw("Certificate output pool history cannot be deleted")
