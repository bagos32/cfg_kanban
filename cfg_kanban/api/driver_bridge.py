"""Driver-page-only RPC bridge. No generic ERP document or method execution API."""
import frappe


@frappe.whitelist(methods=['POST'])
def dispatch(method, arguments=None, operator_session_token=None, request_token=None):
    from cfg_kanban.services.driver_bridge import dispatch as run
    return run(method, arguments, operator_session_token, request_token)


@frappe.whitelist(methods=['POST'])
def result(job_name, operator_session_token=None, lease_id=None, publish_token=None):
    from cfg_kanban.services.driver_bridge import result as read
    return read(job_name, operator_session_token, lease_id, publish_token)
