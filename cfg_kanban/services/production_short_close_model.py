"""Quantity rules for unproduced short close; no inventory or loss invention."""
from math import isfinite

EPSILON = 0.000001
ACTIONS = ("Request Short Close", "Approve Short Close", "Replan Short Close", "Finalize Short Close", "Withdraw Short Close")
ACTIVE = ("Requested", "Approved", "Awaiting ERP Settlement")


def quantity(value):
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError("Physical good quantity must be a number")
    if not isfinite(result) or result <= 0:
        raise ValueError("Physical good quantity must be positive and finite")
    return result


def assess(facts, physical_good_qty):
    good = quantity(physical_good_qty)
    planned = quantity(facts["planned_qty"])
    if good >= planned - EPSILON:
        raise ValueError("Use normal completion for the full Work Order quantity")
    if abs(good - float(facts["reported_good_qty"])) > EPSILON:
        raise ValueError("Physical count must equal the final operation's recorded good output; reconcile discrepancies first")
    if facts.get("blockers"):
        raise ValueError("; ".join(facts["blockers"]))
    return dict(original_qty=planned, accepted_qty=good, unproduced_qty=planned-good)


def transition(status, action):
    expected = {"Approve Short Close": "Requested", "Replan Short Close": "Approved",
        "Finalize Short Close": "Awaiting ERP Settlement"}
    if action == "Withdraw Short Close":
        if status not in ("Requested", "Approved"):
            raise ValueError("Cannot withdraw after Job Card replanning; finish ERP settlement or use controlled recovery")
    elif expected.get(action) != status:
        raise ValueError("Refresh the short-close review; this action is not valid in " + status)
