import frappe
from frappe.model.document import Document


class CFGKanbanRouteArtifact(Document):
    def validate(self):
        if not self.flags.get('cfg_route_artifact'):
            frappe.throw('Route artifact facts are controlled by the road planner')

    def on_trash(self):
        frappe.throw('Route artifact metadata is retained; use its approved expiry workflow')
