from frappe.model.document import Document
class CFGKanbanProductionResource(Document):
    def validate(self):
        from cfg_kanban.services.production_resources import validate_resource
        validate_resource(self)
    def on_trash(self):
        from cfg_kanban.services.production_resources import prevent_resource_delete
        prevent_resource_delete(self)
