"""Read-only home-point contents projected through existing Employee custody scope."""
import frappe
from frappe.utils import now_datetime
from cfg_kanban.services import custody as core, custody_access as access, custody_model as model

PURPOSE = "Take & Return Home Point"


def contents(location_card, operator_session_token):
    """Safe background read: validate the session without extending idle time."""
    profile, _session = core._operator(operator_session_token)
    if not isinstance(location_card, str) or not location_card or len(location_card) > 140:
        access.deny("Choose one exact Home Location Card")
    try:
        card = frappe.get_doc("CFG Kanban Card", location_card)
    except frappe.DoesNotExistError:
        access.deny("This Home Location Card is unavailable")
    return _contents(card, profile)


def for_location(card, operator_session_token):
    """Attach contents only to a dedicated point or an existing linked Location.

    Warehouse/dispatch Locations keep their existing console alongside this view.
    No Item QR, loan-policy payload, actions, media, or native DocType links leave
    this projection. Totals include only items this Employee may already inspect.
    """
    if card.card_type != "Location Card":
        return None
    dedicated = card.get("location_purpose") == PURPOSE
    if not core.enabled() and not dedicated:
        return None
    linked = dedicated or frappe.db.exists(core.ITEM, {"home_location_card": card.name}) or frappe.db.exists(
        core.LOAN, {"home_location_card": card.name, "status": ["in", list(model.OPEN)]})
    if not linked:
        return None
    try:
        profile, _session = core._operator(operator_session_token)
        return _contents(card, profile)
    except frappe.PermissionError:
        if dedicated:
            raise
        # An optional custody overlay cannot grant or remove the Location's
        # existing warehouse/dispatch permissions. Its own provider rechecks them.
        return None


@access.batched_reads
def _contents(card, profile):
    if (not card.active or card.get("blocked") or card.get("current_state") == "Inactive"
            or card.card_type != "Location Card" or not card.company):
        access.deny("Use an active, unblocked Home Location Card with a Company")
    result = core._list_items(profile, "Home Point Contents", company=card.company, home_location_card=card.name)
    if not result["rows"] and not access.company_allowed(profile, card.company):
        access.deny()
    rows, totals = [], {}
    for source in result["rows"]:
        row = {key: source.get(key) for key in (
            "item_reference", "display_name", "card_type", "home_point", "availability", "overdue", "due_on")}
        row["holder_name"] = (source.get("loan") or {}).get("holder_name")
        rows.append(row)
        totals[row["availability"]] = totals.get(row["availability"], 0) + 1
    rows.sort(key=lambda row: (row["item_reference"], row["display_name"]))
    return dict(location_card=card.name, card_number=card.card_number, location_reference=card.location_reference,
        company=card.company, rows=rows, totals=totals, checked_on=now_datetime(), timezone=result["timezone"])
