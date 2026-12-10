from frappe.model.document import Document


class CFGKanbanCustodyItem(Document):
    def validate(self):
        from cfg_kanban.services.custody_setup import validate_item
        validate_item(self)
    def on_update(self):
        from cfg_kanban.services.custody_setup import updated_item
        updated_item(self)
    def on_trash(self):
        from cfg_kanban.services.custody_setup import prevent_delete
        prevent_delete(self)
