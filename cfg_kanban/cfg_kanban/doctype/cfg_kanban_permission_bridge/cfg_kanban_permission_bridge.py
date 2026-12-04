from frappe.model.document import Document


class CFGKanbanPermissionBridge(Document):
    def validate(self):
        from cfg_kanban.services.permission_bridge import validate_setup
        validate_setup(self)
