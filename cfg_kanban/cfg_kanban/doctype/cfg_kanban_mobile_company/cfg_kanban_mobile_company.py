from frappe.model.document import Document


class CFGKanbanMobileCompany(Document):
    def validate(self):
        from cfg_kanban.services.mobile_identity import guard_record
        guard_record(self)
