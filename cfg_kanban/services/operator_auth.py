import hashlib
import hmac
import secrets

import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime


ACTION_FLAGS = {
    "consume": "can_start",
    "start": "can_start",
    "complete": "can_complete",
    "report_progress": "can_partial_complete",
    "report_reject": "can_report_reject",
    "physical_handoff": "can_complete",
    "override": "can_override",
    "reopen": "can_reopen",
    "task_start": "can_start",
    "task_complete": "can_complete",
    "task_verify": "can_verify_tasks",
    "material_transfer": "can_start",
    "production_receipt": "can_complete",
}


def credential_hash(value):
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


def new_credential():
    return secrets.token_urlsafe(32)


def open_session(qr_token, pin=None, station=None):
    _require_terminal_user()
    profile_name = frappe.db.get_value(
        "CFG Kanban Operator Profile", {"qr_token_hash": credential_hash(qr_token)}, "name"
    )
    if not profile_name:
        frappe.throw("Unknown operator credential")
    profile = frappe.get_doc("CFG Kanban Operator Profile", profile_name)
    if not profile.active:
        frappe.throw("This Kanban operator profile is inactive")
    employee_status = frappe.db.get_value("Employee", profile.employee, "status")
    if employee_status and employee_status != "Active":
        frappe.throw("This employee is not active")
    if profile.pin_required:
        saved_pin = profile.get_password("pin", raise_exception=False)
        if not saved_pin or not hmac.compare_digest(str(pin or ""), str(saved_pin)):
            frappe.throw("Invalid operator PIN")

    terminal_user = frappe.session.user
    browser_hash = _terminal_browser_hash()
    if not browser_hash and getattr(getattr(frappe, "local", None), "request", None) is not None:
        frappe.throw("ERP browser session could not be verified; reload ERPNext and scan your operator QR again")
    _close_active_sessions(terminal_user, browser_hash, "Operator Switched")
    raw_token = new_credential()
    current = now_datetime()
    timeout = _timeout_minutes()
    session = frappe.get_doc({
        "doctype": "CFG Kanban Operator Session",
        "operator_profile": profile.name,
        "employee": profile.employee,
        "terminal_user": terminal_user,
        "terminal_browser_hash": browser_hash,
        "station": station,
        "session_token_hash": credential_hash(raw_token),
        "started_on": current,
        "last_activity_on": current,
        "expires_on": add_to_date(current, minutes=timeout),
        "active": 1,
    }).insert(ignore_permissions=True)
    return {"session_token": raw_token, "operator": public_operator(profile, session)}


def open_development_proxy_session(employee, station=None):
    if frappe.session.user != "Administrator":
        frappe.throw("Only Administrator can use the development operator bypass")
    if not cint(frappe.db.get_single_value(
            "CFG Kanban Settings", "enable_administrator_operator_bypass")):
        frappe.throw("Administrator operator bypass is disabled in CFG Kanban Settings")
    employee_details = frappe.db.get_value(
        "Employee", employee, ["name", "employee_name", "status"], as_dict=True
    )
    if not employee_details:
        frappe.throw("Employee was not found")
    if employee_details.status and employee_details.status != "Active":
        frappe.throw("This employee is not active")

    terminal_user = frappe.session.user
    browser_hash = _terminal_browser_hash()
    if not browser_hash and getattr(getattr(frappe, "local", None), "request", None) is not None:
        frappe.throw("ERP browser session could not be verified; reload ERPNext and scan your operator QR again")
    _close_active_sessions(terminal_user, browser_hash, "Development Proxy Switched")
    raw_token = new_credential()
    current = now_datetime()
    session = frappe.get_doc({
        "doctype": "CFG Kanban Operator Session",
        "employee": employee_details.name,
        "terminal_user": terminal_user,
        "terminal_browser_hash": browser_hash,
        "station": station,
        "session_token_hash": credential_hash(raw_token),
        "started_on": current,
        "last_activity_on": current,
        "expires_on": add_to_date(current, minutes=_timeout_minutes()),
        "active": 1,
        "development_proxy": 1,
        "proxy_authorized_by": terminal_user,
    }).insert(ignore_permissions=True)
    profile = _development_proxy_profile(employee_details.name)
    return {"session_token": raw_token, "operator": public_operator(profile, session)}


def require_operator(session_token, action=None, execution=None, operation=None, workstation=None,
                     touch_activity=True):
    from cfg_kanban.services.driver_bridge_policy import ACTOR as driver_bridge_actor
    if driver_bridge_actor.get() is not None:
        from cfg_kanban.services.driver_bridge import worker_operator
        return worker_operator(session_token, action=action, execution=execution,
            operation=operation, workstation=workstation, touch_activity=touch_activity)
    from cfg_kanban.services.mobile_identity import ACTOR as mobile_actor, worker_operator as mobile_operator
    if mobile_actor.get() is not None:
        return mobile_operator(session_token, action=action, execution=execution, operation=operation, workstation=workstation, touch_activity=touch_activity)
    _require_terminal_user()
    if not session_token:
        frappe.throw("Scan your operator QR before using Kanban")
    session_name = frappe.db.get_value(
        "CFG Kanban Operator Session",
        {"session_token_hash": credential_hash(session_token), "active": 1}, "name",
    )
    if not session_name:
        frappe.throw("Operator session is not active; scan your operator QR again")
    session = frappe.get_doc("CFG Kanban Operator Session", session_name)
    if session.terminal_user != frappe.session.user:
        frappe.throw("Operator session belongs to a different terminal login")
    if not _same_terminal_browser(session):
        frappe.throw("Operator session belongs to a different browser; scan your operator QR again")
    current = now_datetime()
    if session.expires_on and get_datetime(session.expires_on) <= current:
        _close_session(session, "Inactive Timeout")
        frappe.throw("Operator session expired due to inactivity; scan your QR again")
    if session.development_proxy:
        if (frappe.session.user != "Administrator" or
                not cint(frappe.db.get_single_value(
                    "CFG Kanban Settings", "enable_administrator_operator_bypass"))):
            _close_session(session, "Development Bypass Disabled")
            frappe.throw("Administrator operator bypass is no longer available")
        profile = _development_proxy_profile(session.employee)
    else:
        profile = frappe.get_doc("CFG Kanban Operator Profile", session.operator_profile)
        if not profile.active:
            _close_session(session, "Profile Deactivated")
            frappe.throw("This Kanban operator profile is inactive")
    if execution:
        execution = execution if getattr(execution, "doctype", None) else frappe.get_doc(
            "CFG Kanban Process Execution", execution
        )
        operation = operation or execution.operation
        workstation = workstation or execution.workstation
        if action:
            from cfg_kanban.services.production_cancellation import (
                assert_cycle_not_under_cancellation,
            )
            assert_cycle_not_under_cancellation(execution.kanban_cycle)
            if action in ('start', 'report_progress', 'report_reject', 'complete', 'physical_handoff', 'consume'):
                from cfg_kanban.services.production_short_close import assert_execution_open
                assert_execution_open(execution.kanban_cycle)
    if action:
        flag = ACTION_FLAGS.get(action)
        if not flag or not cint(profile.get(flag)):
            frappe.throw(f"Operator is not authorized to {action.replace('_', ' ')}")
    allowed_operations = {row.operation for row in profile.allowed_operations if row.operation}
    if allowed_operations and operation and operation not in allowed_operations:
        frappe.throw(f"Operator is not authorized for operation {operation}")
    allowed_workstations = {row.workstation for row in profile.allowed_workstations if row.workstation}
    if allowed_workstations and workstation and workstation not in allowed_workstations:
        frappe.throw(f"Operator is not authorized for workstation {workstation}")
    if touch_activity:
        session.db_set({"last_activity_on": current,
                        "expires_on": add_to_date(current, minutes=_timeout_minutes())},
                       update_modified=False)
    return profile, session


def get_session(session_token):
    profile, session = require_operator(session_token)
    return public_operator(profile, session)


def session_health(session_token):
    """Inspect only this terminal's credential; do not renew or close any session.

    No document/Company/bridge permission is inferred from an active credential.
    Unknown errors propagate so clients cannot mistake a failed check for expiry.
    """
    _require_terminal_user()

    def result(active, code):
        return {"kind": "cfg_operator_session_health", "version": 1,
                "active": active, "code": code}

    if not session_token:
        return result(False, "MISSING")
    name = frappe.db.get_value("CFG Kanban Operator Session",
        {"session_token_hash": credential_hash(session_token)}, "name")
    if not name:
        return result(False, "INACTIVE")
    session = frappe.get_doc("CFG Kanban Operator Session", name)
    if session.terminal_user != frappe.session.user:
        return result(False, "WRONG_TERMINAL")
    if not _same_terminal_browser(session):
        return result(False, "WRONG_BROWSER")
    if not cint(session.active):
        code = "SWITCHED" if session.end_reason in (
            "Operator Switched", "Development Proxy Switched") else "INACTIVE"
        return result(False, code)
    if session.expires_on and get_datetime(session.expires_on) <= now_datetime():
        return result(False, "EXPIRED")
    if session.development_proxy:
        if (frappe.session.user != "Administrator" or not cint(
                frappe.db.get_single_value("CFG Kanban Settings",
                                          "enable_administrator_operator_bypass"))):
            return result(False, "DEVELOPMENT_DISABLED")
    else:
        profile = frappe.get_doc("CFG Kanban Operator Profile", session.operator_profile)
        if not cint(profile.active):
            return result(False, "PROFILE_INACTIVE")
    return result(True, "ACTIVE")


def close_session(session_token, reason="Operator Logout"):
    _require_terminal_user()
    session_name = frappe.db.get_value(
        "CFG Kanban Operator Session", {"session_token_hash": credential_hash(session_token)}, "name"
    )
    if not session_name:
        return {"employee": None, "closed": True}
    session = frappe.get_doc("CFG Kanban Operator Session", session_name)
    if session.terminal_user != frappe.session.user:
        frappe.throw("Operator session belongs to a different terminal login")
    if not _same_terminal_browser(session):
        frappe.throw("Operator session belongs to a different browser; scan your operator QR again")
    if session.active:
        _close_session(session, reason)
    return {"employee": session.employee, "closed": True}


def public_operator(profile, session):
    from cfg_kanban.services.authority import resolve_authorities
    from cfg_kanban.services.permission_bridge_model import profile_status

    employee_name = frappe.db.get_value("Employee", profile.employee, "employee_name")
    authority = resolve_authorities(profile)
    return {
        "employee": profile.employee,
        "employee_name": employee_name or profile.employee,
        "operator_profile": profile.name,
        "permission_bridge": profile_status(profile.get("erp_bridge_roles") or []),
        "kanban_role": profile.kanban_role,
        "responsibilities": [row.responsibility for row in profile.responsibilities
                             if row.responsibility],
        "view_all_responsibilities": bool(cint(profile.get("view_all_responsibilities"))),
        "authority_roles": authority["roles"],
        "authority_capabilities": authority["capabilities"],
        "legacy_authority_fallback": authority["legacy_fallback_active"],
        "station": session.station,
        "started_on": session.started_on,
        "expires_on": session.expires_on,
        "development_proxy": bool(cint(session.development_proxy)),
        "permissions": {action: bool(cint(profile.get(flag))) for action, flag in ACTION_FLAGS.items()},
    }


def _development_proxy_profile(employee):
    values = {"name": "Administrator Development Proxy", "employee": employee,
              "active": 1, "kanban_role": "Development Proxy",
              "allowed_operations": [], "allowed_workstations": [],
              "responsibilities": [], "job_codes": [], "authority_assignments": [],
              "view_all_responsibilities": 1}
    for flag in set(ACTION_FLAGS.values()):
        values[flag] = 1
    return frappe._dict(values)


def _timeout_minutes():
    value = frappe.db.get_single_value("CFG Kanban Settings", "operator_session_timeout_minutes")
    return max(1, cint(value or 15))


def _require_terminal_user():
    if not getattr(frappe, "session", None) or frappe.session.user in (None, "", "Guest"):
        frappe.throw("An authenticated Kanban terminal user is required")
    if not terminal_user_allowed(frappe.session.user):
        frappe.throw("ERP user is not authorized as a Kanban terminal")


def terminal_user_allowed(user):
    allowed = {"Kanban Terminal", "Manufacturing Manager", "Stock User", "Stock Manager",
               "System Manager"}
    return bool(allowed.intersection(frappe.get_roles(user)))


def _terminal_browser_hash():
    """Server-authenticated ERP session scope; never trust a station/device input.

    Only its one-way digest is stored. Tabs sharing a browser ERP login also
    share localStorage and intentionally represent one Kanban terminal. Separate
    tablets logging into the same ERP account have independent ERP session IDs.
    """
    if getattr(getattr(frappe, "local", None), "request", None) is None:
        return None
    # set_user() rewrites the working session.sid to a username. The validated
    # HTTP Session object's sid remains the original browser credential.
    authenticated = getattr(frappe.local, "session_obj", None)
    if authenticated is not None:
        if getattr(authenticated, "user", None) != frappe.session.user:
            return None
        sid = getattr(authenticated, "sid", None)
    else:
        # Compatibility for trusted minimal/legacy contexts without Session.
        sid = getattr(frappe.session, "sid", None)
    if not isinstance(sid, str) or not sid or sid in ("Guest", frappe.session.user):
        return None
    return credential_hash("cfg-kanban-terminal-v1:" + sid)


def _same_terminal_browser(session):
    # Legacy sessions and trusted server-only integrations retain their existing
    # validation. Native mobile/Driver bridge workers supply their own actor
    # checks before this path. An HTTP caller cannot borrow a newly bound token.
    expected = getattr(session, "terminal_browser_hash", None)
    if not expected or getattr(getattr(frappe, "local", None), "request", None) is None:
        return True
    actual = _terminal_browser_hash()
    return bool(actual and hmac.compare_digest(expected, actual))


def _close_active_sessions(terminal_user, browser_hash, reason):
    # A blank station formerly closed *every* tablet signed in as this ERP user.
    # Station is an operational label, never the browser-switching boundary.
    # Without a browser scope, only an explicit token-based logout may close work.
    if not browser_hash:
        return
    # Serialize short login transactions (not routine activity) under this ERP
    # account. Locking reads see a preceding login's commit even if this request
    # already established a Repeatable Read snapshot during credential lookup.
    frappe.db.sql("SELECT name FROM `tabUser` WHERE name=%s FOR UPDATE", (terminal_user,))
    rows = frappe.db.sql(
        "SELECT name FROM `tabCFG Kanban Operator Session` "
        "WHERE terminal_user=%s AND terminal_browser_hash=%s AND active=1 FOR UPDATE",
        (terminal_user, browser_hash), as_dict=True,
    )
    for row in rows:
        _close_session(frappe.get_doc("CFG Kanban Operator Session", row.name, for_update=True), reason)


def _close_session(session, reason):
    session.db_set({"active": 0, "ended_on": now_datetime(), "end_reason": reason},
                   update_modified=False)
