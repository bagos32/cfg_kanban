"""Recipient-confirmed transfer of one existing custody loan, never a new issue.

All writes share Item -> Loan -> Handover locks and the custody transaction/audit.
The only background transition is expiry; it never changes the accountable holder.
"""
import contextlib
import contextvars

import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime
from cfg_kanban.services import custody as core, custody_access as access, custody_model as model

DOC = model.HANDOVER_DOC
MOBILE_SCAN = contextvars.ContextVar("cfg_custody_verified_mobile_scan", default=None)


def pending(item, loan, lock=False):
    if not loan:
        return None
    if lock:
        rows = frappe.db.sql("SELECT name FROM `tabCFG Kanban Custody Handover` WHERE open_item_key=%s FOR UPDATE",
                             (item.name,), as_dict=True)
        name = rows[0].name if rows else None
        if (name or None) != (loan.get("pending_handover") or None):
            access.deny("Pending custody handover does not match its loan; office review is required")
        request = core._lock(DOC, name) if name else None
        access.cache_handover(request)
    return access.pending_handover(loan)


def preload(loans):
    names = [r.get("pending_handover") for r in loans if r.get("pending_handover")]
    if names:
        for row in frappe.get_all(DOC, filters={"name": ["in", names]}, fields=["*"], limit_page_length=1001):
            access.cache_handover(row)


def projection(item, loan, profile, rights):
    request = access.pending_handover(loan)
    if not request:
        return None
    value = dict(card_type=model.HANDOVER, status=request.status,
                 expired=model.handover_expired(request, now_datetime(), get_datetime))
    if rights["owner"] or rights["incoming"] or rights["custodian"] or rights["supervisor"]:
        value.update({key: request.get(key) for key in ("name", "from_employee", "to_employee", "proposed_by", "proposed_on",
            "expires_on", "condition_note", "handover_reference")})
        value.update(from_name=core._name(request.from_employee), to_name=core._name(request.to_employee))
    return value


def verify_scan(item, raw):
    try:
        token = core.scans.item_token(raw)
    except ValueError:
        token = None
    if token != core.PREFIX + item.scan_id:
        frappe.throw("Scan this item's current permanent QR before accepting custody")


@contextlib.contextmanager
def mobile_scan(item, revision, request):
    from cfg_kanban.services.mobile_identity import ACTOR
    if ACTOR.get() is None or getattr(frappe.local, "request", None) is not None:
        access.deny("Verified handover scans require the private paired-mobile worker")
    token = MOBILE_SCAN.set((item, cint(revision), request))
    try:
        yield
    finally:
        MOBILE_SCAN.reset(token)


def resolve(item, loan, request, status, profile=None, reason=None, session=None, audit=False):
    request.status = status
    request.open_item_key = None
    request.resolved_by = profile.employee if profile else None
    request.resolved_on = now_datetime()
    request.resolution_reason = reason or None
    core._save(request)
    loan.pending_handover = None
    core._save(loan)
    if audit:
        core._event(item, loan, "Shift Handover " + status, profile, session,
            request_key=core.canonical_key("custody-handover-resolution", request.name, status),
            previous_state=model.availability(item, loan), previous_holder=loan.holder,
            reason=reason, details=dict(handover_request=request.name, from_employee=request.from_employee,
                                       to_employee=request.to_employee),
            handover_request=request.name, card_type=model.HANDOVER, system_generated=profile is None)


def transition(item, loan, action, values, profile):
    now = now_datetime()
    request = pending(item, loan, lock=True)
    if action == "propose_handover":
        employee = values["recipient"]
        if employee == loan.holder:
            frappe.throw("Choose a different incoming Employee")
        recipient = access.named_profile(employee, item.company, item.borrower_responsibility)
        if not access.borrower(item, recipient) or not cint(recipient.get("can_start")):
            access.deny("The incoming Employee must be an eligible active borrower with Start authority")
        minutes = model.integer(loan.get("handover_expiry_minutes"), 1, 1440)
        request = core._save(frappe.get_doc(dict(doctype=DOC, item=item.name, loan=loan.name, company=item.company,
            card_type=model.HANDOVER, status="Pending", from_employee=loan.holder, to_employee=employee,
            proposed_by=profile.employee, proposed_on=now, expires_on=add_to_date(now, minutes=minutes),
            due_on_snapshot=loan.due_on, handover_reference=values.get("handover_reference"),
            condition_note=values.get("condition_note"), open_item_key=item.name)))
        loan.pending_handover = request.name
        core._save(loan)
        access.cache_handover(request)
        return request
    if not request or request.name != values.get("handover_request"):
        frappe.throw("This handover request changed. Refresh the item; no holder was changed")
    if action == "accept_handover":
        if request.to_employee != profile.employee or request.from_employee != loan.holder:
            access.deny("Only the named incoming Employee may accept this exact handover")
        if model.handover_expired(request, now, get_datetime):
            frappe.throw("This handover expired; the original holder remains responsible")
        if not values.get("physical_verified"):
            frappe.throw("Confirm you physically received and checked the item before accepting")
        if values.get("item_scan"):
            verify_scan(item, values["item_scan"])
        elif MOBILE_SCAN.get() != (item.name, cint(item.state_revision), request.name):
            frappe.throw("Scan this item's current permanent QR before accepting its handover")
        loan.holder = profile.employee
        request.accepted_by, request.accepted_on, request.physical_verified = profile.employee, now, 1
        resolve(item, loan, request, "Accepted", profile)
    elif action == "reject_handover":
        resolve(item, loan, request, "Rejected", profile, values["reason"])
    elif action == "cancel_handover":
        resolve(item, loan, request, "Cancelled", profile, values["reason"])
    elif action == "expire_handover":
        if not model.handover_expired(request, now, get_datetime):
            frappe.throw("The handover acceptance window has not expired")
        resolve(item, loan, request, "Expired", profile, "Acceptance window expired")
    return request


def cancel_for_hold(item, loan, profile, reason, session=None):
    request = pending(item, loan, lock=True)
    if request:
        resolve(item, loan, request, "Cancelled", profile,
                "Item put on hold: " + reason, session, audit=True)


def expire_due():
    """Bounded scheduler work. Reads never silently accept, return or expire items."""
    if getattr(frappe.local, "request", None) is not None:
        access.deny("Handover expiry runs only in the background worker")
    if not core.enabled():
        return
    rows = frappe.get_all(DOC, filters={"status": "Pending", "expires_on": ["<=", now_datetime()]},
                          fields=["item"], order_by="item asc", limit_page_length=100)
    for row in rows:
        try:
            with access.batched_scope():
                item = core._lock(core.ITEM, row.item)
                loan = core._active(item, lock=True)
                request = pending(item, loan, lock=True)
                if model.handover_expired(request, now_datetime(), get_datetime):
                    resolve(item, loan, request, "Expired", reason="Acceptance window expired", audit=True)
                    item.state_revision = cint(item.state_revision) + 1
                    core._save(item)
            frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            frappe.log_error(title="Custody handover expiry failed")
