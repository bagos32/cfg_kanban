from frappe.model.document import Document


class CFGKanbanIntercompanyOrderPolicy(Document):
    def validate(self):
        from cfg_kanban.services.order_to_make import validate_policy
        validate_policy(self)
