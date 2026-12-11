"""Employee-based custody scope. Native ERP roles never substitute for floor authority."""
import contextlib
import contextvars
import functools

import frappe
from frappe.utils import cint, get_datetime, now_datetime
from cfg_kanban.services import custody_model as model

ITEM = "CFG Kanban Custody Item"
LOAN = "CFG Kanban Custody Loan"
READS = contextvars.ContextVar("cfg_custody_reads", default=None)
COMPANY_USER = contextvars.ContextVar("cfg_custody_company_user", default=None)


@contextlib.contextmanager
def company_permissions(user):
    """Select only custody Company restrictions for a server-validated mobile actor.

    Does not change frappe.session.user, roles, or generic DocType permissions.
    """
    token = COMPANY_USER.set(user)
    try:
        yield
    finally:
        COMPANY_USER.reset(token)


@contextlib.contextmanager
def batched_scope():
    token = READS.set({})
    try:
        yield
    finally:
        READS.reset(token)


def batched_reads(function):
    """Reuse scope lookups inside one list/history request, never across requests."""
    @functools.wraps(function)
    def scoped(*args, **kwargs):
        with batched_scope():
            return function(*args, **kwargs)
    return scoped


def _read(key, lookup):
    cache = READS.get()
    if cache is None:
        return lookup()
    if key not in cache:
        cache[key] = lookup()
    return cache[key]


def employee_name(employee):
    return _read(("name", employee), lambda: frappe.db.get_value("Employee", employee, "employee_name") or employee) if employee else None


def cache_handover(request):
    if request and READS.get() is not None:
        READS.get()[("handover", request.name)] = request


def pending_handover(loan):
    name = loan.get("pending_handover") if loan else None
    if not name:
        return None
    request = _read(("handover", name), lambda: frappe.get_doc(model.HANDOVER_DOC, name))
    if (request.status != "Pending" or request.loan != loan.name or request.item != loan.item
            or request.company != loan.company or request.from_employee != loan.holder
            or request.open_item_key != loan.item):
        deny("Custody handover state requires office review")
    return request


def deny(message="This custody item is outside your current Company or item scope"):
    frappe.throw(message, frappe.PermissionError)


def responsibilities(profile):
    return {r.responsibility for r in profile.get("responsibilities") or []
            if r.responsibility and _read(("responsibility", r.responsibility),
                lambda: frappe.db.get_value("CFG Kanban Responsibility", r.responsibility, "active"))}


def company_allowed(profile, company, responsibility=None):
    return _read(("scope", COMPANY_USER.get() or frappe.session.user, profile.employee, company, responsibility),
                 lambda: _company_allowed(profile, company, responsibility))


def _company_allowed(profile, company, responsibility):
    employee = _read(("employee", profile.employee), lambda: frappe.db.get_value("Employee", profile.employee, ["company", "status"], as_dict=True))
    if not profile.active or not employee or employee.status != "Active":
        return False
    if employee.company != company:
        from cfg_kanban.services.authority import resolve_authorities
        resolved = resolve_authorities(profile, dict(company=company, responsibility=responsibility), include_legacy=False)
        if not any(r["company"] == company and r["capabilities"] for r in resolved["roles"]):
            return False
    user = COMPANY_USER.get() or frappe.session.user
    restrictions = _read(("user_companies", user),
                        lambda: frappe.permissions.get_user_permissions(user).get("Company", []))
    for doctype in (ITEM, LOAN, model.HANDOVER_DOC):
        allowed = _read(("allowed_companies", user, doctype),
                        lambda: frappe.permissions.get_allowed_docs_for_doctype(restrictions, doctype))
        if allowed and company not in allowed:
            return False
    return True


def named_profile(employee, company, responsibility=None):
    name = frappe.db.get_value("CFG Kanban Operator Profile", {"employee": employee, "active": 1}, "name")
    profile = frappe.get_doc("CFG Kanban Operator Profile", name) if name else None
    if not profile or not company_allowed(profile, company, responsibility):
        deny("Select an active Employee with an active Kanban profile in this Company scope")
    return profile


def borrower(item, profile):
    return bool(company_allowed(profile, item.company, item.borrower_responsibility) and (
        profile.employee in {r.employee for r in item.get("borrowers") or []}
        or item.borrower_responsibility and item.borrower_responsibility in responsibilities(profile)))


def custodian(item, profile, loan=None):
    source = loan or item
    employee = source.get("custodian_employee")
    role = source.get("custodian_responsibility")
    return bool(company_allowed(profile, item.company, role) and (
        employee == profile.employee or role and role in responsibilities(profile)))


def supervisor(item, profile):
    role = item.get("supervisor_responsibility")
    return bool(profile.kanban_role == "Supervisor" and role and role in responsibilities(profile)
                and company_allowed(profile, item.company, role))


def receiving_own_loan(profile, loan):
    return bool(loan and loan.holder == profile.employee and (
        loan.card_type != model.ASSIGNMENT or loan.status in model.ASSIGNED))


def scope(item, profile, loan=None, strict=True):
    result = dict(borrower=borrower(item, profile), custodian=custodian(item, profile, loan),
                  supervisor=supervisor(item, profile))
    result["owner"] = bool(result["borrower"] and loan and loan.holder == profile.employee
                           and (loan.card_type != model.ASSIGNMENT or loan.status in model.ASSIGNED))
    result["assignment_recipient"] = bool(result["borrower"] and loan and loan.card_type == model.ASSIGNMENT
        and loan.status in (model.ASSIGNMENT_PENDING, model.ASSIGNMENT_RECOVERY) and loan.borrower == profile.employee)
    request = pending_handover(loan)
    result["incoming"] = bool(result["borrower"] and request and request.to_employee == profile.employee)
    # A receiving role never lets the holder approve their own physical return.
    # An unaccepted Employee Assignment still belongs to its issuer: cancelling
    # and recovering a never-handed-out issue is a separate existing workflow.
    result["receive"] = bool(not receiving_own_loan(profile, loan) and (
        result["custodian"] or result["supervisor"] and item.get("supervisor_can_receive")))
    if not any(result.values()) and not custodian(item, profile):
        if strict:
            deny()
        return None
    return result


def details(item, profile, loan):
    rights = scope(item, profile, loan)
    return bool(rights["owner"] or rights["incoming"] or rights["assignment_recipient"] or rights["custodian"] or rights["supervisor"])


def history_event(item, profile, loan, event):
    rights = scope(item, profile, loan)
    if rights["owner"] or rights["custodian"] or rights["supervisor"]:
        return True
    if profile.employee in (event.get("actor"), event.get("previous_holder"), event.get("new_holder")):
        return True
    if loan.card_type == model.ASSIGNMENT and loan.borrower == profile.employee and event.event_type in {
            model.ACTIONS[action][0] for action in model.ASSIGNMENT_ISSUE_ACTIONS}:
        return True
    name = event.get("handover_request")
    if name:
        request = _read(("history_handover", name), lambda: frappe.get_doc(model.HANDOVER_DOC, name))
        return request.loan == loan.name and profile.employee in (request.from_employee, request.to_employee)
    return False


def capabilities(item, profile, loan):
    rights = scope(item, profile, loan)
    start, complete = bool(cint(profile.get("can_start"))), bool(cint(profile.get("can_complete")))
    chief = bool(rights["supervisor"] and cint(profile.get("can_override")))
    active = bool(loan and loan.status in model.OPEN)
    request = pending_handover(loan)
    expired = model.handover_expired(request, now_datetime(), get_datetime)
    assigned_type = item.card_type == model.ASSIGNMENT
    live = bool(active and loan.status in ("On Loan", "Assigned") and item.active and not item.hold_kind)
    result = {
        "take": bool(not assigned_type and item.active and not item.hold_kind and not loan and start
                     and (rights["borrower"] or rights["custodian"])),
        "report_return": bool(not assigned_type and active and not request and loan.return_policy == "Custodian Confirmation"
                              and loan.allow_return_report and loan.status == "On Loan" and rights["owner"] and complete),
        "return": bool(not assigned_type and active and not request and complete and (rights["receive"] or
                       loan.return_policy == "Self-service Return" and rights["owner"])),
        "lost": bool(item.active and chief and item.hold_kind != "Lost / Missing"),
        "damaged": bool(item.active and chief and item.hold_kind != "Damaged"),
        "recover": bool(item.active and chief and item.hold_kind),
        "correct_due": bool(not assigned_type and active and chief),
        "reassign_custodian": bool(active and chief and loan.return_policy == "Custodian Confirmation"),
        "propose_handover": bool(live and loan.get("handover_enabled") and not request and rights["owner"] and complete),
        "accept_handover": bool(live and request and not expired and rights["incoming"] and start),
        "reject_handover": bool(request and not expired and rights["incoming"]),
        "cancel_handover": bool(request and not expired and (rights["owner"] or rights["custodian"] and complete or chief)),
        "expire_handover": bool(request and expired and (rights["owner"] or rights["incoming"] or rights["custodian"] or rights["supervisor"])),
    }
    pending = bool(active and loan.status == model.ASSIGNMENT_PENDING)
    accepted = bool(active and loan.status in model.ASSIGNED)
    expired_issue = model.assignment_expired(loan, now_datetime(), get_datetime)
    receiver = rights["receive"] and complete
    result.update({
        "issue_assignment": bool(assigned_type and item.active and not item.hold_kind and not loan and rights["custodian"] and start),
        "accept_assignment": bool(assigned_type and pending and not expired_issue and item.active and not item.hold_kind and rights["assignment_recipient"] and start),
        "reject_assignment": bool(assigned_type and pending and not expired_issue and rights["assignment_recipient"]),
        "cancel_assignment": bool(assigned_type and pending and not expired_issue and (rights["custodian"] and complete or chief)),
        "expire_assignment": bool(assigned_type and pending and expired_issue and (rights["assignment_recipient"] or rights["custodian"] or rights["supervisor"])),
        "clear_assignment": bool(assigned_type and active and loan.status in (model.ASSIGNMENT_PENDING, model.ASSIGNMENT_RECOVERY) and receiver),
        "review_assignment": bool(assigned_type and item.active and not item.hold_kind and accepted and not request and (rights["custodian"] and complete or chief)),
        "change_assignment_dates": bool(assigned_type and accepted and not request and chief),
        "request_assignment_return": bool(assigned_type and accepted and loan.status == "Assigned" and not request and (rights["owner"] and complete or rights["custodian"] and complete or chief)),
        "receive_assignment": bool(assigned_type and accepted and not request and receiver),
    })
    return result
