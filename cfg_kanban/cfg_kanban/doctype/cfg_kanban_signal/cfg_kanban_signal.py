import frappe
from frappe.model.document import Document


class CFGKanbanSignal(Document):
    def validate(self):
        before = None if self.is_new() else self.get_doc_before_save()
        if before and before.get('activation_policy_snapshot'):
            fields = ('activation_policy_snapshot', 'automation_level', 'kanban_card', 'kanban_master', 'kanban_cycle')
            if any(self.get(field) != before.get(field) for field in fields):
                frappe.throw('Recorded Card activation policy and Signal identity are immutable; use the existing approval/cancellation workflow')
