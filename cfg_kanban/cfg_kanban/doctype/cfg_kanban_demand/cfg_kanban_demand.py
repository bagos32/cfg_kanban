import frappe
from frappe.model.document import Document


class CFGKanbanDemand(Document):
    def validate(self):
        from cfg_kanban.services.exact_sales_production import protect_demand
        protect_demand(self)
        from cfg_kanban.services.order_to_make_access import demand_company
        company = demand_company(self)
        if not company:
            frappe.throw('Sales Demand Company must match its source Sales Order and Production Master')
        self.company = company

    def on_trash(self):
        if self.status not in ("No Action", "Cancelled"):
            frappe.throw("Active Kanban demand records cannot be deleted")

