from frappe.model.document import Document


class CFGKanbanStockTagReconciliation(Document):
    def validate(self):
        from cfg_kanban.services.stock_tag_reconciliation import validate_document
        validate_document(self)

    def on_trash(self):
        import frappe
        if self.state == "Applied" and not getattr(frappe.flags, "in_uninstall", False):
            frappe.throw("Applied tag reconciliations are audit evidence and cannot be deleted")
