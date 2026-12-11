from frappe.model.document import Document


class CFGKanbanCustodyHandover(Document):
    def validate(self):
        from cfg_kanban.services.custody_setup import guard_transaction
        guard_transaction(self)

    def on_trash(self):
        from cfg_kanban.services.custody_setup import prevent_delete
        prevent_delete(self)
