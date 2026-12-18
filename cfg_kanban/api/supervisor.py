import frappe
from frappe import _
from frappe.utils import cint


SUPERVISOR_ROLES = {
    "Manufacturing Manager", "Purchase Manager", "Stock Manager", "System Manager"
}
SIGNAL_APPROVAL_ROLES = {
    "Manufacturing Manager", "Purchase Manager", "Stock Manager", "System Manager"
}
ACTIONABLE_SIGNAL_STATUSES = ("Waiting Approval", "Validated", "Failed", "Blocked")


def _require_supervisor():
    """Native-only tools; mirrored panel operations use supervisor_bridge."""
    roles = set(frappe.get_roles())
    if not roles.intersection(SUPERVISOR_ROLES):
        frappe.throw(_("A Kanban supervisor or manager role is required"), frappe.PermissionError)
    return roles


@frappe.whitelist()
def get_action_centre(limit=100, operator_session_token=None):
    """Return read-only supervisor queues; mutations remain in their domain APIs."""
    roles = set(frappe.get_roles())
    if not roles.intersection(SUPERVISOR_ROLES) and operator_session_token:
        from cfg_kanban.services.supervisor_bridge_reads import action_centre
        return action_centre(operator_session_token, limit)
    if not roles.intersection(SUPERVISOR_ROLES):
        # A terminal without a scanned Supervisor retains the dispatch login UI.
        # The dispatch-only adapter validates its own server-side supervisor
        # identity and native/mirrored scope. Other queues need a scanned Supervisor.
        from cfg_kanban.services.operator_auth import _require_terminal_user
        _require_terminal_user()
        return {
            "message": "Scan a Supervisor credential to load Company-scoped mirrored supervisor work.",
            "permissions": {"can_approve_signals": False, "can_cancel_signals": False,
                            "can_manage_production_cancellation": False},
            "counts": {key: 0 for key in ("signals", "service_verifications", "process_verifications",
                       "action_recoveries", "production_cancellations", "exceptions", "route_changes")},
            **{key: [] for key in ("signals", "service_verifications", "process_verifications",
                                  "action_recoveries", "production_cancellations", "exceptions", "route_changes")},
        }
    limit = min(max(cint(limit) or 100, 1), 500)
    signals = _signal_actions(limit) if frappe.has_permission("CFG Kanban Signal", "read") else []
    service_tasks = _service_verifications(limit)
    process_tasks = _process_verifications(limit)
    action_recoveries = _doctype_action_recoveries(limit)
    production_cancellations = _production_cancellations(limit)
    exceptions = _open_exceptions(limit)
    route_changes=[]
    if frappe.db.table_exists('CFG Kanban Route Change Request'):
        from cfg_kanban.services.trip_sequence import supervisor_requests
        route_changes=supervisor_requests(limit)
    return {
        "permissions": {
            "can_approve_signals": bool(roles.intersection(SIGNAL_APPROVAL_ROLES)),
            "can_cancel_signals": bool(roles.intersection(SIGNAL_APPROVAL_ROLES)),
            "can_manage_production_cancellation": bool(
                roles.intersection({"Manufacturing Manager", "System Manager"})
            ),
        },
        "counts": {
            "signals": len(signals),
            "service_verifications": len(service_tasks),
            "process_verifications": len(process_tasks),
            "action_recoveries": len(action_recoveries),
            "production_cancellations": len(production_cancellations),
            "exceptions": len(exceptions),
            "route_changes": sum(row["state"]=="Pending" for row in route_changes),
        },
        "signals": signals,
        "service_verifications": service_tasks,
        "process_verifications": process_tasks,
        "action_recoveries": action_recoveries,
        "production_cancellations": production_cancellations,
        "exceptions": exceptions,
        "route_changes": route_changes,
    }


def _signal_actions(limit, reader=None):
    query = reader or frappe.get_list
    rows = query(
        "CFG Kanban Signal",
        filters={"status": ["in", ACTIONABLE_SIGNAL_STATUSES]},
        fields=[
            "name", "signal_type", "kanban_master", "kanban_card", "kanban_cycle",
            "item_code", "requested_qty", "stock_uom", "status", "priority",
            "automation_level", "requested_on", "validated_on", "command",
            "erp_reference_doctype", "erp_reference_name", "error_message",
            "trigger_source", "balance_source", "observed_balance_qty",
            "reorder_point_qty", "target_stock_qty",
        ],
        order_by="requested_on asc",
        limit_page_length=limit,
    )
    if not rows:
        return []
    master_names = list({row.kanban_master for row in rows if row.kanban_master})
    masters = {row.name: row for row in query(
        "CFG Kanban Master", filters={"name": ["in", master_names or ["__none__"]]},
        fields=[
            "name", "kanban_name", "company", "control_type", "bom", "default_supplier",
            "source_warehouse", "destination_warehouse", "purchase_uom",
            "purchase_uom_conversion_factor", "purchase_replenishment_qty",
            "purchase_execution_mode", "certificate_process_operation",
        ], limit_page_length=limit,
    )}
    # A Signal has no direct Company field, therefore filter it through the
    # permission-aware Master query before exposing it on a multi-company desk.
    rows = [row for row in rows if row.kanban_master in masters]
    cycle_names = list({row.kanban_cycle for row in rows if row.kanban_cycle})
    item_codes = list({row.item_code for row in rows if row.item_code})
    cycles = {row.name: row for row in query(
        "CFG Kanban Cycle", filters={"name": ["in", cycle_names or ["__none__"]]},
        fields=["name", "status", "blocked", "work_order", "material_request", "purchase_order"],
        limit_page_length=limit,
    )}
    items = {row.name: row for row in query(
        "Item", filters={"name": ["in", item_codes or ["__none__"]]},
        fields=["name", "item_name", "item_group"], limit_page_length=limit,
    )}
    priority_order = {"Urgent": 0, "High": 1, "Normal": 2, "Low": 3}
    rows.sort(key=lambda row: (priority_order.get(row.priority, 9), row.requested_on or ""))
    output = []
    for row in rows:
        master = masters.get(row.kanban_master) or frappe._dict()
        cycle = cycles.get(row.kanban_cycle) or frappe._dict()
        item = items.get(row.item_code) or frappe._dict()
        output.append({
            **row,
            "item_name": item.get("item_name"),
            "item_group": item.get("item_group"),
            "master_name": master.get("kanban_name") or row.kanban_master,
            "company": master.get("company"),
            "control_type": master.get("control_type"),
            "bom": master.get("bom"),
            "certificate_process_operation": master.get("certificate_process_operation"),
            "supplier": master.get("default_supplier"),
            "source_warehouse": master.get("source_warehouse"),
            "destination_warehouse": master.get("destination_warehouse"),
            "purchase_uom": master.get("purchase_uom"),
            "purchase_uom_conversion_factor": master.get("purchase_uom_conversion_factor"),
            "purchase_replenishment_qty": master.get("purchase_replenishment_qty"),
            "purchase_execution_mode": master.get("purchase_execution_mode") or "Material Request Only",
            "cycle_status": cycle.get("status"),
            "cycle_blocked": cycle.get("blocked"),
            "work_order": cycle.get("work_order"),
            "material_request": cycle.get("material_request"),
            "purchase_order": cycle.get("purchase_order"),
            "approval_action": (
                (master.get("purchase_execution_mode") or "Material Request Only")
                if row.signal_type == "Purchase Replenishment"
                else "Release Internal Transfer"
                if row.signal_type == "Transfer Replenishment"
                else "Release Stock Withdrawal"
                if row.signal_type == "Stock Withdrawal"
                else "Release Certificate Process"
                if row.signal_type == "Certificate Process"
                else "Create Work Order"
            ),
        })
    return output


def _service_verifications(limit, reader=None):
    query = reader or frappe.get_list
    if reader is None and not frappe.has_permission("CFG Kanban Task", "read"):
        return []
    rows = query(
        "CFG Kanban Task",
        filters={"status": "Awaiting Verification"},
        fields=[
            "name", "task_name", "task_category", "company", "priority", "due_on",
            "assigned_employee", "completed_by", "completed_on", "workstation", "asset",
            "location", "verification_status", "last_progress_summary",
        ],
        order_by="due_on asc",
        limit_page_length=limit,
    )
    priority_order = {"Urgent": 0, "High": 1, "Normal": 2, "Low": 3}
    rows.sort(key=lambda row: (priority_order.get(row.priority, 9), row.due_on or ""))
    return rows


def _process_verifications(limit, reader=None):
    query = reader or frappe.get_list
    if reader is None and not frappe.has_permission("CFG Kanban Process Task", "read"):
        return []
    rows = query(
        "CFG Kanban Process Task",
        filters={"status": "Awaiting Verification"},
        fields=[
            "name", "task_name", "task_category", "kanban_cycle", "kanban_master",
            "linked_operation", "workstation", "item_code", "batch_no", "work_order",
            "completed_by", "completed_on", "qc_controlled", "qc_result", "sample_id",
        ],
        order_by="completed_on asc",
        limit_page_length=limit,
    )
    master_names = list({row.kanban_master for row in rows if row.kanban_master})
    visible_masters = {row.name for row in query(
        "CFG Kanban Master",
        filters={"name": ["in", master_names or ["__none__"]]},
        fields=["name"], limit_page_length=limit,
    )}
    return [row for row in rows if row.kanban_master in visible_masters]


def _doctype_action_recoveries(limit, reader=None):
    query = reader or frappe.get_list
    if reader is None and not frappe.has_permission("CFG Kanban DocType Action Run", "read"):
        return []
    rows = query(
        "CFG Kanban DocType Action Run",
        filters={"state": ["in", ["Posting", "Failed", "Needs Reconciliation"]]},
        fields=[
            "name", "state", "source_doctype", "source_name", "source_event",
            "action_profile", "target_doctype", "target_name", "operator_employee",
            "created_at", "last_retry_at", "last_error_code", "last_error",
            "evidence_reference_count",
        ],
        order_by="last_retry_at asc, created_at asc",
        limit_page_length=limit,
    )
    task_names = {
        row.source_name for row in rows if row.source_doctype == "CFG Kanban Task"
    }
    tasks = {row.name: row for row in query(
        "CFG Kanban Task",
        filters={"name": ["in", list(task_names or {"__none__"})]},
        fields=["name", "task_name", "task_category", "company", "workstation",
                "location", "asset", "responsible_role", "status"],
        limit_page_length=limit,
    )}
    output = []
    for row in rows:
        task = tasks.get(row.source_name)
        if not task:
            continue
        output.append({**row, "task_name": task.task_name,
                       "task_category": task.task_category,
                       "company": task.company, "workstation": task.workstation,
                       "location": task.location, "asset": task.asset,
                       "responsible_role": task.responsible_role,
                       "task_status": task.status})
    return output


def _production_cancellations(limit, reader=None):
    query = reader or frappe.get_list
    if not frappe.db.table_exists("CFG Kanban Production Cancellation"):
        return []
    if reader is None and not frappe.has_permission("CFG Kanban Production Cancellation", "read"):
        return []
    return query(
        "CFG Kanban Production Cancellation",
        filters={"status": ["!=", "Completed"]},
        fields=[
            "name", "status", "kanban_cycle", "kanban_card", "company", "item_code",
            "work_order", "reason_category", "reason", "blocking_count",
            "erp_reversal_required", "physical_reconciliation_required",
            "assessment_summary", "requested_by", "requested_on", "last_assessed_on",
        ],
        order_by="requested_on asc",
        limit_page_length=limit,
    )


def _open_exceptions(limit, reader=None):
    query = reader or frappe.get_list
    if reader is None and not frappe.has_permission("CFG Kanban Exception", "read"):
        return []
    rows = query(
        "CFG Kanban Exception",
        filters={"status": ["in", ["Open", "Acknowledged"]]},
        fields=[
            "name", "exception_type", "severity", "status", "kanban_cycle", "kanban_card",
            "process_execution", "process_task", "standalone_task", "movement_manifest",
            "delivery_session", "handling_unit", "message", "reference_doctype",
            "reference_name", "raised_on",
        ],
        order_by="raised_on asc",
        limit_page_length=limit,
    )
    severity_order = {"Critical": 0, "Error": 1, "Warning": 2, "Info": 3}
    rows.sort(key=lambda row: (severity_order.get(row.severity, 9), row.raised_on or ""))
    return rows


@frappe.whitelist(methods=['POST'])
def get_route_change_request(request_name, operator_session_token=None):
    """Exact approved summary for a queued/older route decision, never raw REST."""
    fields = ['name', 'state', 'request_type', 'delivery_trip', 'company', 'target_customer',
        'target_customer_site', 'reason', 'requested_by', 'requested_on', 'approval_mode', 'decision_reason']
    if set(frappe.get_roles()) & SUPERVISOR_ROLES:
        doc = frappe.get_doc('CFG Kanban Route Change Request', request_name)
        for record in (doc, frappe.get_doc('CFG Kanban Delivery Trip', doc.delivery_trip),
                       frappe.get_doc('Company', doc.company)):
            record.check_permission('read')
        return {field: doc.get(field) for field in fields}
    from cfg_kanban.services.supervisor_bridge import _operator, _deny
    from cfg_kanban.services.supervisor_bridge_reads import Reader
    profile, session = _operator(operator_session_token)
    rows = Reader(profile, session)('CFG Kanban Route Change Request',
        filters={'name': request_name}, fields=fields, limit_page_length=1)
    if not rows:
        _deny('This route decision is outside your authorised Supervisor scope')
    return dict(rows[0])
