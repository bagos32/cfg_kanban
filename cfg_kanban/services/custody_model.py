"""Typed custody registry. Later packages must register and validate their own slice."""
import math

TYPE = "Shared Item Loan"
HANDOVER = "Shift Handover"
HANDOVER_DOC = "CFG Kanban Custody Handover"
OPEN = ("On Loan", "Awaiting Return Confirmation")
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
}
HANDOVER_ACTIONS = frozenset(("propose_handover", "accept_handover", "reject_handover", "cancel_handover", "expire_handover"))
REGISTRY = {TYPE: {"version": 2, "actions": ACTIONS}, HANDOVER: {"version": 1, "actions": ACTIONS}}
POLICY_FIELDS = ("company", "card_type", "item_reference", "display_name", "home_point",
                 "borrower_responsibility", "custodian_employee", "custodian_responsibility",
                 "supervisor_responsibility", "supervisor_can_receive", "return_policy",
                 "allow_return_report", "require_home_scan", "home_location_card", "due_policy",
                 "due_minutes", "allow_shift_handover", "handover_expiry_minutes")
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
    if action in ("lost", "damaged", "recover", "correct_due", "reassign_custodian", "reject_handover", "cancel_handover") and not result.get("reason"):
        raise ValueError("A reason is required for this action")
    if action == "propose_handover" and not result.get("recipient"):
        raise ValueError("Choose one eligible incoming Employee")
    if action in HANDOVER_ACTIONS - {"propose_handover"} and not result.get("handover_request"):
        raise ValueError("Choose the exact pending handover request")
    return result


def availability(item, loan=None):
    if not item.get("active") or item.get("hold_kind"):
        return "Unavailable"
    return loan.get("status") if loan and loan.get("status") in OPEN else "Available"


def overdue(loan, now, parse):
    return bool(loan and loan.get("status") in OPEN and loan.get("due_on")
                and parse(loan.get("due_on")) < now)


def handover_expired(request, now, parse):
    return bool(request and request.get("status") == "Pending" and request.get("expires_on")
                and parse(request.get("expires_on")) <= now)


def loan_order(row, now, parse):
    due = parse(row.get("due_on")) if row.get("due_on") else None
    return (not overdue(row, now, parse), due is None, due or now, row.get("name") or "")
