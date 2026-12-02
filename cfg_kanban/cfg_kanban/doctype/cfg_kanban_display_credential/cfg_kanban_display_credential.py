from frappe.model.document import Document
from cfg_kanban.services.network_display import guard_write


class CFGKanbanDisplayCredential(Document):
    def validate(self):
        guard_write()

    def on_trash(self):
        guard_write()
