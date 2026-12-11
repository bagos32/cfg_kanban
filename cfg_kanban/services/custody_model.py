"""Typed custody registry. Later packages must register and validate their own slice."""
import math

TYPE = "Shared Item Loan"
HANDOVER = "Shift Handover"
ASSIGNMENT = "Employee Assignment"
HANDOVER_DOC = "CFG Kanban Custody Handover"
ASSIGNMENT_PENDING = "Awaiting Assignment Acceptance"
ASSIGNMENT_RECOVERY = "Awaiting Assignment Recovery"
ASSIGNED = ("Assigned", "Return Requested")
SHARED_OPEN = ("On Loan", "Awaiting Return Confirmation")
ASSIGNMENT_OPEN = (ASSIGNMENT_PENDING, ASSIGNMENT_RECOVERY, *ASSIGNED)
OPEN = (*SHARED_OPEN, *ASSIGNMENT_OPEN)
RETURN_POLICIES = ("Custodian Confirmation", "Self-service Return")
ACTIONS = {
    "take": ("Take", {"borrower"}),
    "report_return": ("Report Returned", set()),
    "return": ("Confirm Return", {"handed_in_by", "location_scan"}),
    "lost": ("Mark Lost / Missing", {"reason"}),
    "damaged": ("Mark Damaged", {"reason"}),
    "recover": ("Found / Return to Service", {"reason", "physical_verified", "loan_disposition", "handed_in_by"}),
    "correct_due": ("Correct Due Time", {"reason", "due_on"}),
    "reassign_custodian": ("Reassign Loan Custodian", {"reason", "custodian_employee"}),
    "propose_handover": ("Propose Handover", {"recipient", "condition_note", "handover_reference"}),
    "accept_handover": ("Accept Handover", {"handover_request", "item_scan", "physical_verified"}),
    "reject_handover": ("Reject Handover", {"handover_request", "reason"}),
    "cancel_handover": ("Cancel Handover", {"handover_request", "reason"}),
    "expire_handover": ("Expire Handover", {"handover_request"}),
    "issue_assignment": ("Issue Employee Assignment", {"recipient", "review_on", "planned_return_on", "condition_note"}),
    "accept_assignment": ("Accept Employee Assignment", {"item_scan", "physical_verified"}),
    "reject_assignment": ("Reject Employee Assignment", {"reason"}),
    "cancel_assignment": ("Cancel Assignment Issue", {"reason"}),
    "expire_assignment": ("Expire Assignment Issue", set()),
    "clear_assignment": ("Recover Unaccepted Assignment", {"reason", "physical_verified", "unaccepted_disposition", "condition_note"}),
    "review_assignment": ("Record Assignment Review", {"reason", "review_on"}),
    "change_assignment_dates": ("Correct Assignment Dates", {"reason", "review_on", "planned_return_on"}),
    "request_assignment_return": ("Request Assignment Return", {"reason"}),
    "receive_assignment": ("Receive Assigned Item", {"condition_note", "physical_verified", "handed_in_by"}),
}
HANDOVER_ACTIONS = frozenset(("propose_handover", "accept_handover", "reject_handover", "cancel_handover", "expire_handover"))
ASSIGNMENT_ACTIONS = frozenset(("issue_assignment", "accept_assignment", "reject_assignment", "cancel_assignment",
    "expire_assignment", "clear_assignment", "review_assignment", "change_assignment_dates", "request_assignment_return", "receive_assignment"))
ASSIGNMENT_ISSUE_ACTIONS = frozenset(("issue_assignment", "accept_assignment", "reject_assignment", "cancel_assignment", "expire_assignment", "clear_assignment"))
MODES = ("My Open Loans", "My Assigned Items", "Assignments Awaiting Me", "Active Assignments", "Review Due", "Return Overdue",
    "Incoming Handovers", "Pending Handovers", "Available Items", "Open Loans", "Overdue", "Awaiting Return Confirmation", "Unavailable")
REGISTRY = {TYPE: {"version": 2, "actions": ACTIONS}, HANDOVER: {"version": 1, "actions": ACTIONS},
            ASSIGNMENT: {"version": 1, "actions": ACTIONS}}
POLICY_FIELDS = ("company", "card_type", "item_reference", "display_name", "home_point",
                 "borrower_responsibility", "custodian_employee", "custodian_responsibility",
                 "supervisor_responsibility", "supervisor_can_receive", "return_policy",
                 "allow_return_report", "require_home_scan", "home_location_card", "due_policy",
                 "due_minutes", "allow_shift_handover", "handover_expiry_minutes",
                 "assignment_review_days", "assignment_acceptance_minutes")
CONTROLLED = ("scan_id", "qr_payload", "availability", "current_loan", "state_revision",
              "hold_kind", "hold_reason", "hold_by", "hold_on")


def integer(value, low=0, high=1_000_000_000):
    if isinstance(value, bool):
        raise ValueError("Enter an integer")
    number = float(value)
    if not math.isfinite(number) or not number.is_integer() or not low <= number <= high:
        raise ValueError("Integer is outside the supported range")
    return int(number)


def values(action, raw):
    if action not in ACTIONS or not isinstance(raw, dict):
        raise ValueError("Unsupported custody action or values")
    if set(raw) - ACTIONS[action][1]:
        raise ValueError("This action received fields from a different workflow")
    result = {}
    for name, value in raw.items():
        if name == "physical_verified":
            if value not in (True, False, 0, 1) or isinstance(value, str):
                raise ValueError("Confirm physical verification explicitly")
            result[name] = bool(value)
        else:
            if value is not None and not isinstance(value, str):
                raise ValueError("Enter text for " + name)
            result[name] = (value or "").strip()
            if len(result[name]) > (1000 if name in ("reason", "condition_note") else 140 if name in ("recipient", "handover_request", "handover_reference") else 300):
                raise ValueError("Custody input is too long")
    if action in ("lost", "damaged", "recover", "correct_due", "reassign_custodian", "reject_handover", "cancel_handover",
                  "reject_assignment", "cancel_assignment", "clear_assignment", "review_assignment", "change_assignment_dates", "request_assignment_return") and not result.get("reason"):
        raise ValueError("A reason is required for this action")
    if action in ("propose_handover", "issue_assignment") and not result.get("recipient"):
        raise ValueError("Choose one eligible incoming Employee")
    if action in HANDOVER_ACTIONS - {"propose_handover"} and not result.get("handover_request"):
        raise ValueError("Choose the exact pending handover request")
    if action in ("issue_assignment", "receive_assignment", "clear_assignment") and not result.get("condition_note"):
        raise ValueError("Record the item's physical condition")
    if action in ("issue_assignment", "review_assignment", "change_assignment_dates") and not result.get("review_on"):
        raise ValueError("Choose the next assignment review date and time")
    return result


def availability(item, loan=None):
    if not item.get("active") or item.get("hold_kind"):
        return "Unavailable"
    return loan.get("status") if loan and loan.get("status") in OPEN else "Available"


def overdue(loan, now, parse):
    return bool(loan and loan.get("card_type") != ASSIGNMENT and loan.get("status") in OPEN and loan.get("due_on")
                and parse(loan.get("due_on")) < now)


def handover_expired(request, now, parse):
    return bool(request and request.get("status") == "Pending" and request.get("expires_on")
                and parse(request.get("expires_on")) <= now)


def assignment_expired(loan, now, parse):
    return bool(loan and loan.get("card_type") == ASSIGNMENT and loan.get("status") == ASSIGNMENT_PENDING
                and loan.get("assignment_acceptance_due_on") and parse(loan.get("assignment_acceptance_due_on")) <= now)


def review_due(loan, now, parse):
    return bool(loan and loan.get("card_type") == ASSIGNMENT and loan.get("status") in ASSIGNED
                and loan.get("assignment_review_on") and parse(loan.get("assignment_review_on")) <= now)


def return_overdue(loan, now, parse):
    return bool(loan and loan.get("card_type") == ASSIGNMENT and loan.get("status") in ASSIGNED
                and loan.get("assignment_planned_return_on") and parse(loan.get("assignment_planned_return_on")) < now)


def loan_order(row, now, parse):
    due = parse(row.get("due_on")) if row.get("due_on") else None
    return (not overdue(row, now, parse), due is None, due or now, row.get("name") or "")
