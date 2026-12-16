import frappe
from frappe.model.document import Document
from frappe.utils import cint


class CFGKanbanDashboardProfile(Document):
    def validate(self):
        if self.view_type == 'Profile Sequence':
            from cfg_kanban.services.dashboard_sequence import validate_configuration
            validate_configuration(self)
        if self.view_type == "Stock Balance":
            from cfg_kanban.services.stock_balance_floor import validate_configuration
            validate_configuration(self)
        if self.view_type == 'Process Synchronization Board':
            from cfg_kanban.services.process_sync_board import configuration
            configuration(self)
        if self.view_type == "Service Task Floor":
            from cfg_kanban.services.service_task_floor import configuration
            configuration(self)
            if self.access_mode != 'Read Only':
                frappe.throw('Service Task Floor is a read-only monitoring view')
        if self.view_type == "Sales Order Delivery Queue":
            from cfg_kanban.services.sales_delivery_queue import configuration
            configuration(self)
            if self.warehouse and frappe.db.get_value("Warehouse", self.warehouse, "company") != self.company:
                frappe.throw("Sales Order Queue Warehouse must belong to its Company")
        if self.view_type == "Logistics and Delivery":
            if not self.company:
                frappe.throw("Logistics and Delivery requires a Company")
            if self.warehouse and frappe.db.get_value("Warehouse", self.warehouse, "company") != self.company:
                frappe.throw("Logistics dashboard Warehouse must belong to its Company")
        if self.refresh_interval_seconds and self.refresh_interval_seconds < (5 if self.view_type=='Process Synchronization Board' else 10):
            frappe.throw("Refresh Interval must be at least "+("5"if self.view_type=="Process Synchronization Board"else"10")+" seconds")
        if self.queue_depth and self.queue_depth < 1:
            frappe.throw("Queue Depth must be at least 1")
        if self.column_count and cint(self.column_count) not in (1, 2, 3, 4):
            frappe.throw("Column Count must be between 1 and 4")
        enabled = [row for row in self.workstations if row.enabled]
        names = [row.workstation for row in enabled]
        if len(names) != len(set(names)):
            frappe.throw("A workstation can only appear once in a Dashboard Profile")
        station_views = ("Station Display", "Plant Queue", "Supervisor Sequence Control")
        if self.view_type in station_views and not enabled:
            frappe.throw(f"{self.view_type} requires at least one enabled workstation")
