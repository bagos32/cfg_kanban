"""Native ERP authority required by the effective replenishment policy.

Operator QR/manager approval authorizes the Kanban action. It never grants ERP
Create, Write or Submit rights to the authenticated ERPNext user.
"""
import frappe
from frappe.utils import cint


def require(doctype, action, doc=None):
    from cfg_kanban.services.permission_bridge_model import SUPERVISOR_ACTOR
    actor = SUPERVISOR_ACTOR.get()
    if actor is not None:
        from cfg_kanban.services.supervisor_bridge import require as mirror_require
        mirror_require(actor, doctype, action, doc)
    user = frappe.session.user
    if user == "Guest" or not frappe.has_permission(doctype, ptype=action, doc=doc, user=user):
        frappe.throw(
            f"ERPNext user {user} needs {action.title()} permission on {doctype} "
            "for this Kanban action. Ask an authorized user to continue the existing "
            "Signal/Cycle; do not create another replenishment.", frappe.PermissionError)


def _existing(doctype, cycle, field):
    if not cycle:
        return None
    name = cycle.get(field) or frappe.db.get_value(
        doctype, {"cfg_kanban_cycle": cycle.name, "docstatus": ["<", 2]}, "name")
    if name:
        doc = frappe.get_doc(doctype, name)
        require(doctype, "read", doc)
        return doc


def assert_release_permissions(master, cycle=None):
    if master.control_type == "Purchase Replenishment":
        from cfg_kanban.services.purchase_replenishment import effective_purchase_execution_mode
        mode = effective_purchase_execution_mode(master)
        request = _existing("Material Request", cycle, "material_request")
        if not request:
            require("Material Request", "create")
            if cint(master.get("auto_submit_material_request")):
                require("Material Request", "write")
                require("Material Request", "submit")
        if mode == "Material Request Only":
            return
        order = _existing("Purchase Order", cycle, "purchase_order")
        if order and order.docstatus == 1:
            return
        if not order:
            require("Purchase Order", "create")
        if mode == "Create and Submit Purchase Order":
            require("Purchase Order", "write", order)
            require("Purchase Order", "submit", order)
    elif master.control_type == "Production":
        if _existing("Work Order", cycle, "work_order"):
            return
        require("Work Order", "create")
        if cint(frappe.db.get_single_value("CFG Kanban Settings", "auto_submit_work_order")):
            require("Work Order", "write")
            require("Work Order", "submit")
