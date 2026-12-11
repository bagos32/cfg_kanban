"""Fixed, authenticated custody endpoints; no generic DocType delegation."""
import frappe
from cfg_kanban.services import custody as service, custody_setup as setup


@frappe.whitelist(methods=["POST"])
def context(operator_session_token, item_name=None, scan_value=None):
    return service.context(operator_session_token, item_name, scan_value)


@frappe.whitelist(methods=["POST"])
def scan_confirmation(item_name, action, expected_revision, expected_loan, scan_value, operator_session_token):
    return service.scan_confirmation(item_name, action, expected_revision, expected_loan, scan_value, operator_session_token)


@frappe.whitelist(methods=["POST"])
def home_point_contents(location_card, operator_session_token):
    from cfg_kanban.services.custody_home_points import contents
    return contents(location_card, operator_session_token)


@frappe.whitelist(methods=["POST"])
def list_items(operator_session_token, mode="My Open Loans", company=None, home_point=None):
    return service.list_items(operator_session_token, mode, company, home_point)


@frappe.whitelist(methods=["POST"])
def perform(item_name, action, expected_revision, expected_loan, request_token, operator_session_token, values=None):
    return service.perform(item_name, action, expected_revision, expected_loan, request_token, operator_session_token, values)


@frappe.whitelist(methods=["POST"])
def receipt(item_name, request_token, operator_session_token):
    return service.receipt(item_name, request_token, operator_session_token)


@frappe.whitelist(methods=["POST"])
def history(item_name, operator_session_token):
    return service.history(item_name, operator_session_token)


@frappe.whitelist(methods=["POST"])
def people(item_name, purpose, operator_session_token):
    return service.people(item_name, purpose, operator_session_token)


@frappe.whitelist(methods=["POST"])
def print_label(item_name):
    return setup.print_label(item_name)


@frappe.whitelist(methods=["POST"])
def replace_identity(item_name, reason):
    return setup.replace_identity(item_name, reason)
