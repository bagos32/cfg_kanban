from frappe.model.document import Document


class CFGKanbanB2BOrder(Document):
    def validate(self):
        from cfg_kanban.services.order_to_make import validate_request
        validate_request(self)

    def on_trash(self):
        import frappe
        frappe.throw('Back-to-back order history cannot be deleted; use controlled reconciliation')
