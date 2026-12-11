"""Take & Return Package 1: exact-item, exact-loan custody, never ERP stock posting.

Every mutation locks Item then Loan. The unique open-item key is a second DB fence.
Only the validated Employee session supplies floor identity; native setup is separate.
"""
import contextlib
import contextvars
import re
import secrets

import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime
from cfg_kanban.services import custody_access as access, custody_model as model
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.operator_auth import require_operator

ITEM = access.ITEM
LOAN = access.LOAN
EVENT = "CFG Kanban Custody Event"
PERSON = "CFG Kanban Custody Borrower"
PREFIX = "CFG:CUSTODY:ITEM:"
WRITING = contextvars.ContextVar("cfg_custody_writing", default=False)


@contextlib.contextmanager
def writing():
    mark = WRITING.set(True)
    try:
        yield
    finally:
        WRITING.reset(mark)


def _save(doc):
    with writing():
        return doc.insert(ignore_permissions=True) if doc.is_new() else doc.save(ignore_permissions=True)


def enabled():
    return bool(cint(frappe.db.get_single_value("CFG Kanban Settings", "enabled"))
                and cint(frappe.db.get_single_value("CFG Kanban Settings", "enable_take_return")))


def _operator(token, touch=False):
    if not enabled():
        access.deny("Take & Return is disabled. Ask the administrator to enable the pilot in CFG Kanban Settings")
    profile, session = require_operator(token, touch_activity=touch)
    if session.development_proxy or session.employee != profile.employee or not profile.active:
        access.deny("Use an active named Employee operator profile for custody")
    return profile, session


def _lock(doctype, name):
    if doctype not in (ITEM, LOAN):
        raise ValueError("Unsupported custody lock")
    if not isinstance(name, str) or not name or len(name) > 140:
        access.deny("Choose one exact custody item or loan")
    rows = frappe.db.sql("SELECT * FROM `tab" + doctype + "` WHERE name=%s FOR UPDATE", (name,), as_dict=True)
    if not rows:
        access.deny("Custody item or loan is unavailable")
    doc = frappe.get_doc(doctype, name, for_update=True)
    doc.update(rows[0])
    if doctype == ITEM:
        children = frappe.db.sql("SELECT * FROM `tabCFG Kanban Custody Borrower` WHERE parent=%s AND parenttype=%s ORDER BY idx FOR UPDATE",
                                 (name, ITEM), as_dict=True)
        doc.set("borrowers", children)
    return doc


def _active(item, lock=False):
    if lock:
        rows = frappe.db.sql("SELECT name FROM `tabCFG Kanban Custody Loan` WHERE open_item_key=%s FOR UPDATE", (item.name,), as_dict=True)
        name = rows[0].name if rows else None
    else:
        name = frappe.db.get_value(LOAN, {"open_item_key": item.name}, "name")
    loan = (_lock(LOAN, name) if lock else frappe.get_doc(LOAN, name)) if name else None
    return _checked_active(item, loan)


def _checked_active(item, loan):
    if (loan.name if loan else None) != (item.current_loan or None):
        access.deny("Custody state does not agree with its open loan; the office must review it")
    if loan and (loan.item != item.name or loan.company != item.company or loan.status not in model.OPEN or loan.card_type != model.TYPE):
        access.deny("The active custody loan needs office review")
    return loan


def _type(item):
    if item.card_type not in model.REGISTRY:
        access.deny("This custody workflow has not been released")


def _item(name):
    if not isinstance(name, str) or not name or len(name) > 140:
        access.deny("Choose one exact custody item")
    try:
        doc = frappe.get_doc(ITEM, name)
    except frappe.DoesNotExistError:
        access.deny()
    _type(doc)
    return doc


def _policy(item):
    return {**{f: item.get(f) for f in model.POLICY_FIELDS}, "version": 1,
            "borrowers": sorted(r.employee for r in item.get("borrowers") or [])}


def _name(employee):
    return access.employee_name(employee)


def _latest_events(items):
    if not items:
        return {}
    rows = frappe.db.sql("""SELECT e.item, e.event_type, e.occurred_on
        FROM `tabCFG Kanban Custody Item` i
        JOIN `tabCFG Kanban Custody Event` e ON e.name = (
            SELECT recent.name FROM `tabCFG Kanban Custody Event` recent
            WHERE recent.item = i.name
            ORDER BY recent.occurred_on DESC, recent.creation DESC, recent.name DESC LIMIT 1)
        WHERE i.name IN %(items)s""", {"items": tuple(items)}, as_dict=True)
    return {row.item: dict(event_type=row.event_type, occurred_on=row.occurred_on) for row in rows}


def _projection(item, profile, loan=None, latest=None):
    rights = access.scope(item, profile, loan)
    detail = bool(loan and access.details(item, profile, loan))
    result = dict(item=item.name, item_reference=item.item_reference, display_name=item.display_name,
                  company=item.company, card_type=item.card_type, active=bool(item.active),
                  home_point=loan.home_point if loan else item.home_point,
                  availability=model.availability(item, loan), state_revision=cint(item.state_revision),
                  hold_kind=item.hold_kind or None, due_on=loan.due_on if loan else None,
                  overdue=model.overdue(loan, now_datetime(), get_datetime),
                  role="Custodian" if rights["custodian"] else "Supervisor" if rights["supervisor"] else "Borrower",
                  own_loan=bool(rights["owner"]), actions=access.capabilities(item, profile, loan),
                  can_issue=bool(rights["custodian"] and profile.get("can_start")),
                  can_receive=bool(rights["receive"] and profile.get("can_complete")),
                  can_history=bool(rights["custodian"] or rights["supervisor"] or rights["borrower"]),
                  last_action=latest if latest is not None else _latest_events([item.name]).get(item.name, {}),
                  loan=None, receipt=None)
    if detail:
        result["loan"] = {f: loan.get(f) for f in ("name", "card_type", "status", "holder", "issued_by", "issued_on",
            "due_on", "initial_due_on", "return_policy", "home_point", "require_home_scan", "home_location_card",
            "reported_return_by", "reported_return_on", "custodian_employee", "custodian_responsibility",
            "item_reference_snapshot", "item_name_snapshot")}
        result["loan"].update(holder_name=_name(loan.holder), issuer_name=_name(loan.issued_by))
    if rights["supervisor"] or rights["custodian"]:
        result["hold_reason"] = item.hold_reason
    return result


def context(operator_session_token, item_name=None, scan_value=None):
    profile, _session = _operator(operator_session_token)
    return _context(profile, item_name, scan_value)


def _lookup(item_name=None, scan_value=None):
    if bool(item_name) == bool(scan_value):
        frappe.throw("Choose one exact item or scan its permanent QR")
    if scan_value:
        scan = str(scan_value).strip()
        if not re.fullmatch(re.escape(PREFIX) + r"[0-9a-f]{32}", scan):
            frappe.throw("Scan a valid Take & Return item QR")
        item_name = frappe.db.get_value(ITEM, {"scan_id": scan[len(PREFIX):]}, "name")
        if not item_name:
            access.deny("This custody identity is unavailable or has been replaced")
    return _item(item_name)


def _context(profile, item_name=None, scan_value=None):
    item = _lookup(item_name, scan_value)
    return _projection(item, profile, _active(item))


def _event(item, loan, kind, profile=None, session=None, request_key=None, request_hash=None,
           previous_state=None, previous_holder=None, reason=None, details=None, receipt=None):
    doc = frappe.get_doc(dict(doctype=EVENT, item=item.name, loan=loan.name if loan else None,
        company=item.company, card_type=loan.card_type if loan else item.card_type, event_type=kind,
        occurred_on=now_datetime(), actor=profile.employee if profile else None,
        operator_session=session.name if session else None, terminal_user=frappe.session.user,
        request_key=request_key or canonical_key("custody-setup", item.name, secrets.token_hex(16)),
        request_hash=request_hash, previous_state=previous_state,
        new_state=model.availability(item, loan), previous_holder=previous_holder,
        new_holder=loan.holder if loan and loan.status in model.OPEN else None, reason=reason,
        details_json=frappe.as_json(details or {}), receipt_json=frappe.as_json(receipt or {})))
    _save(doc)
    record("Custody " + kind, reference_doctype=EVENT, reference_name=doc.name,
           operator=doc.actor, operator_session=doc.operator_session, terminal_user=doc.terminal_user,
           previous_state=previous_state, new_state=doc.new_state, notes=reason,
           payload=dict(item=item.name, loan=doc.loan, card_type=doc.card_type),
           system_generated=False, ignore_permissions=True, idempotency_key=doc.request_key)
    return doc


def _request_event(key):
    # Locking reads see a completed retry even if operator lookup opened an older
    # Repeatable Read snapshot before this request waited for the Item lock.
    rows = frappe.db.sql("SELECT * FROM `tabCFG Kanban Custody Event` WHERE request_key=%s FOR UPDATE", (key,), as_dict=True)
    return frappe.get_doc(EVENT, rows[0].name, for_update=True).update(rows[0]) if rows else None


def _closed(loan, actor, handed_in=None):
    loan.status = "Returned"
    loan.open_item_key = None
    loan.returned_on = now_datetime()
    loan.accepted_by = actor.employee
    loan.handed_in_by = handed_in or None
    _save(loan)


def _hand_in(values, item):
    employee = values.get("handed_in_by")
    if employee:
        access.named_profile(employee, item.company)
    return employee or None


def _transition(item, loan, action, values, profile):
    now = now_datetime()
    if action == "take":
        recipient = values.get("borrower") or profile.employee
        if recipient != profile.employee and not access.custodian(item, profile):
            access.deny("Only this item's custodian can issue to another Employee")
        recipient_profile = access.named_profile(recipient, item.company, item.borrower_responsibility)
        if not access.borrower(item, recipient_profile):
            access.deny("This Employee is not an eligible borrower")
        policy = _policy(item)
        due = add_to_date(now, minutes=model.integer(item.due_minutes, 1, 525600)) if item.due_policy == "Fixed Minutes" else None
        loan = _save(frappe.get_doc(dict(doctype=LOAN, item=item.name, company=item.company,
            card_type=item.card_type, item_reference_snapshot=item.item_reference,
            item_name_snapshot=item.display_name, policy_json=frappe.as_json(policy),
            borrower=recipient, holder=recipient, issued_by=profile.employee, issued_on=now,
            due_on=due, initial_due_on=due, status="On Loan", open_item_key=item.name,
            return_policy=item.return_policy, home_point=item.home_point,
            home_location_card=item.home_location_card, require_home_scan=item.require_home_scan,
            allow_return_report=item.allow_return_report, custodian_employee=item.custodian_employee,
            custodian_responsibility=item.custodian_responsibility)))
        item.current_loan = loan.name
    elif action == "report_return":
        loan.status = "Awaiting Return Confirmation"
        loan.reported_return_by, loan.reported_return_on = profile.employee, now
        _save(loan)
    elif action == "return":
        rights = access.scope(item, profile, loan)
        if loan.return_policy == "Self-service Return" and not rights["receive"]:
            if values.get("handed_in_by") not in (None, "", profile.employee):
                access.deny("Self-service return must identify the signed-in borrower")
            if loan.require_home_scan:
                from cfg_kanban.services.doctype_action_runs import _scan_identity
                scanned = _scan_identity(values.get("location_scan") or "")
                location = frappe.get_doc("CFG Kanban Card", loan.home_location_card)
                if (not location.active or location.card_type != "Location Card" or location.company != item.company
                        or location.get("blocked") or location.get("current_state") == "Inactive"
                        or scanned not in {location.name, location.get("card_number"), location.get("qr_code"), location.get("uuid")}):
                    frappe.throw("Scan the exact home Location Card saved on this loan")
            handed_in = profile.employee
        else:
            handed_in = _hand_in(values, item)
        _closed(loan, profile, handed_in)
        item.current_loan = None
    elif action in ("lost", "damaged"):
        item.hold_kind = "Lost / Missing" if action == "lost" else "Damaged"
        item.hold_reason, item.hold_by, item.hold_on = values["reason"], profile.employee, now
    elif action == "recover":
        if not values.get("physical_verified"):
            frappe.throw("Physically verify the item before returning it to service")
        disposition = values.get("loan_disposition")
        if loan:
            if disposition not in ("Keep Current Loan", "Confirm Physical Return"):
                frappe.throw("Choose explicitly whether to retain or close the current loan")
            if disposition == "Confirm Physical Return":
                if not access.scope(item, profile, loan)["receive"] or not profile.get("can_complete"):
                    access.deny("This supervisor is not explicitly authorized to receive this item")
                _closed(loan, profile, _hand_in(values, item))
                item.current_loan = None
        elif disposition or values.get("handed_in_by"):
            frappe.throw("There is no open loan to receive or retain")
        item.hold_kind = item.hold_reason = item.hold_by = item.hold_on = None
    elif action == "correct_due":
        try:
            due = get_datetime(values["due_on"]) if values.get("due_on") else None
        except (ValueError, TypeError, OverflowError):
            frappe.throw("Enter a valid due date/time, or leave it blank to remove the deadline")
        loan.due_on = due
        _save(loan)
    elif action == "reassign_custodian":
        employee = values.get("custodian_employee")
        if not employee:
            frappe.throw("Choose an active replacement custodian")
        selected = access.named_profile(employee, item.company, loan.custodian_responsibility)
        if not selected.get("can_complete"):
            frappe.throw("The replacement custodian needs Complete authority")
        loan.custodian_employee = employee
        _save(loan)
    return loan


def perform(item_name, action, expected_revision, expected_loan, request_token, operator_session_token, values=None):
    profile, session = _operator(operator_session_token, touch=True)
    if not isinstance(request_token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", request_token):
        frappe.throw("Keep the original custody request identifier")
    try:
        revision = model.integer(expected_revision)
        parsed = frappe.parse_json(values) if isinstance(values, str) else values or {}
        parsed = model.values(action, parsed)
    except (ValueError, TypeError, OverflowError) as error:
        frappe.throw(str(error))
    fingerprint = canonical_key("custody-input-v1", action, revision, expected_loan or None, parsed)
    frappe.db.savepoint("custody_transition")
    try:
        item = _lock(ITEM, item_name)
        _type(item)
        loan = _active(item, lock=True)
        access.scope(item, profile, loan)
        key = canonical_key("custody-request-v1", item.name, profile.employee, request_token)
        event = _request_event(key)
        if event:
            if event.actor != profile.employee or event.request_hash != fingerprint:
                access.deny("This request identifier belongs to different custody details")
            return _read_receipt(item, profile, event, replayed=True)
        if revision != cint(item.state_revision) or (expected_loan or None) != (item.current_loan or None):
            frappe.throw("Custody changed since this confirmation opened. Refresh the item; its current loan was not changed")
        if not access.capabilities(item, profile, loan).get(action):
            access.deny("This custody action is not permitted for your assignment, authority or the current state")
        previous_state = model.availability(item, loan)
        previous_holder = loan.holder if loan else None
        previous_custodian = loan.custodian_employee if loan else None
        previous_due = loan.due_on if loan else None
        loan = _transition(item, loan, action, parsed, profile)
        active = loan if loan and loan.status in model.OPEN else None
        item.availability = model.availability(item, active)
        item.state_revision = cint(item.state_revision) + 1
        _save(item)
        receipt = dict(action=action, item=item.name, loan=loan.name if loan else None,
                       card_type=loan.card_type if loan else item.card_type, state=item.availability,
                       loan_status=loan.status if loan else None, occurred_on=now_datetime())
        detail = dict(handed_in_by=loan.handed_in_by if loan and loan.status == "Returned" else None)
        if action == "correct_due":
            detail.update(previous_due=previous_due, due_on=loan.due_on)
        if action == "reassign_custodian":
            detail.update(previous_custodian=previous_custodian, custodian_employee=loan.custodian_employee)
        if action == "recover":
            detail.update(physical_verified=True, loan_disposition=parsed.get("loan_disposition"))
        event = _event(item, loan, model.ACTIONS[action][0], profile, session, key, fingerprint,
                       previous_state, previous_holder, parsed.get("reason"), detail, receipt)
        return _read_receipt(item, profile, event)
    except Exception:
        frappe.db.rollback(save_point="custody_transition")
        raise


def _read_receipt(item, profile, event, replayed=False):
    old_loan = _lock(LOAN, event.loan) if event.loan else None
    if event.actor != profile.employee or old_loan and not access.details(item, profile, old_loan):
        access.deny("This custody receipt is no longer within your current scope")
    return dict(state="Recorded", replayed=replayed, receipt=frappe.parse_json(event.receipt_json),
                event=event.name, current=_projection(item, profile, _active(item, lock=True)))


def receipt(item_name, request_token, operator_session_token):
    profile, _session = _operator(operator_session_token)
    return _receipt(profile, item_name, request_token)


def _receipt(profile, item_name, request_token):
    if not isinstance(request_token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", request_token):
        frappe.throw("Use the original custody request identifier")
    item = _lock(ITEM, item_name)
    loan = _active(item, lock=True)
    access.scope(item, profile, loan)
    key = canonical_key("custody-request-v1", item.name, profile.employee, request_token)
    event = _request_event(key)
    return _read_receipt(item, profile, event, True) if event else dict(state="Not Recorded", current=_projection(item, profile, loan))


def history(item_name, operator_session_token):
    profile, _session = _operator(operator_session_token)
    return _history(profile, item_name)


@access.batched_reads
def _history(profile, item_name):
    item = _item(item_name)
    access.scope(item, profile, _active(item))
    loans = {}
    result = []
    for row in frappe.get_all(EVENT, filters={"item": item.name}, fields=["name", "loan", "card_type", "event_type", "occurred_on", "actor", "previous_state", "new_state", "previous_holder", "new_holder", "reason", "details_json"], order_by="creation desc, name desc", limit_page_length=200):
        if row.loan:
            if row.loan not in loans:
                loans[row.loan] = frappe.get_doc(LOAN, row.loan)
            if not access.details(item, profile, loans[row.loan]):
                continue
        elif not access.custodian(item, profile) and not access.supervisor(item, profile):
            continue
        loan = loans.get(row.loan)
        details = frappe.parse_json(row.details_json) or {}
        approved = ("handed_in_by", "previous_due", "due_on", "previous_custodian", "custodian_employee",
                    "physical_verified", "loan_disposition")
        result.append({**{key: value for key, value in dict(row).items() if key != "details_json"},
                       "details": {key: details[key] for key in approved if key in details},
                       "actor_name": _name(row.actor),
                       "holder_name": _name(loan.holder) if loan else None,
                       "issuer_name": _name(loan.issued_by) if loan else None,
                       "accepted_by_name": _name(loan.accepted_by) if loan else None,
                       "handed_in_name": _name(loan.handed_in_by) if loan else None,
                       "item_reference_snapshot": loan.item_reference_snapshot if loan else None,
                       "item_name_snapshot": loan.item_name_snapshot if loan else None})
    return result


def list_items(operator_session_token, mode="My Open Loans", company=None, home_point=None):
    profile, _session = _operator(operator_session_token)
    return _list_items(profile, mode, company, home_point)


@access.batched_reads
def _list_items(profile, mode="My Open Loans", company=None, home_point=None):
    modes = ("My Open Loans", "Available Items", "Open Loans", "Overdue", "Awaiting Return Confirmation", "Unavailable")
    if mode not in modes:
        frappe.throw("Choose a supported custody view")
    filters = {"company": company} if company else {}
    candidates = frappe.get_all(ITEM, filters=filters, fields=["*"], order_by="item_reference asc, name asc", limit_page_length=1001)
    if len(candidates) > 1000:
        frappe.throw("Narrow the custody view to one Company")
    names = [r.name for r in candidates]
    people = frappe.get_all(PERSON, filters={"parenttype": ITEM, "parent": ["in", names]},
                            fields=["parent", "employee"], limit_page_length=0) if names else []
    borrowers = {}
    for person in people:
        borrowers.setdefault(person.parent, []).append(person)
    loans = frappe.get_all(LOAN, filters={"open_item_key": ["in", names]}, fields=["*"],
                           limit_page_length=1001) if names else []
    active = {row.open_item_key: row for row in loans}
    if len(loans) != len(active):
        access.deny("Duplicate open custody requires office review")
    latest = _latest_events(names)
    results = []
    for item in candidates:
        _type(item)
        item.borrowers = borrowers.get(item.name, [])
        loan = _checked_active(item, active.get(item.name))
        rights = access.scope(item, profile, loan, strict=False)
        if not rights:
            continue
        if mode == "My Open Loans" and not rights["owner"]:
            continue
        if mode == "Available Items" and (model.availability(item, loan) != "Available" or not rights["borrower"] and not rights["custodian"]):
            continue
        if mode in ("Open Loans", "Overdue", "Awaiting Return Confirmation", "Unavailable") and not (rights["custodian"] or rights["supervisor"]):
            continue
        if mode in ("Open Loans", "Overdue", "Awaiting Return Confirmation") and not loan:
            continue
        if mode == "Overdue" and not model.overdue(loan, now_datetime(), get_datetime):
            continue
        if mode == "Awaiting Return Confirmation" and (not loan or loan.status != "Awaiting Return Confirmation"):
            continue
        if mode == "Unavailable" and model.availability(item, loan) != "Unavailable":
            continue
        projected = _projection(item, profile, loan, latest=latest.get(item.name, {}))
        if home_point and projected["home_point"] != home_point:
            continue
        results.append(projected)
    now = now_datetime()
    results.sort(key=lambda r: (not r["overdue"], r["due_on"] is None, get_datetime(r["due_on"]) if r["due_on"] else now, r["item_reference"], r["item"]))
    return dict(rows=results, mode=mode, timezone=frappe.db.get_single_value("System Settings", "time_zone") or "UTC")


def people(item_name, purpose, operator_session_token):
    profile, _session = _operator(operator_session_token)
    return _people(profile, item_name, purpose)


@access.batched_reads
def _people(profile, item_name, purpose):
    item = _item(item_name)
    loan = _active(item)
    rights = access.scope(item, profile, loan)
    if purpose == "borrower" and not (rights["custodian"] and profile.get("can_start")):
        access.deny("Only an authorized custodian can choose another borrower")
    if purpose == "custodian" and not access.capabilities(item, profile, loan)["reassign_custodian"]:
        access.deny("Only a scoped supervisor can choose a replacement custodian")
    if purpose == "handed_in_by" and not (rights["receive"] and profile.get("can_complete")):
        access.deny("Only an authorized receiver can record a hand-in Employee")
    if purpose not in ("borrower", "custodian", "handed_in_by"):
        frappe.throw("Unsupported Employee selection")
    result = []
    for row in frappe.get_all("CFG Kanban Operator Profile", filters={"active": 1}, fields=["name", "employee"], limit_page_length=1000):
        candidate = frappe.get_doc("CFG Kanban Operator Profile", row.name)
        if not access.company_allowed(candidate, item.company):
            continue
        if purpose == "borrower" and not access.borrower(item, candidate):
            continue
        if purpose == "custodian" and not candidate.get("can_complete"):
            continue
        result.append(dict(value=candidate.employee, label=(_name(candidate.employee) or candidate.employee) + " · " + candidate.employee))
    return sorted(result, key=lambda r: (r["label"].lower(), r["value"]))
