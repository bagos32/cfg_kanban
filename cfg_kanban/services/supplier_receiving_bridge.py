"""Company-scoped desktop supplier receipt posting through a private worker."""

from contextlib import contextmanager
from contextvars import ContextVar

import frappe
from frappe.utils import cint, get_datetime, now_datetime

from cfg_kanban.services import mobile_receiving as receiving
from cfg_kanban.services import permission_bridge_model as model
from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key, insert_once
from cfg_kanban.services import purchase_replenishment as purchase


ACTOR = ContextVar("cfg_supplier_receiving_actor", default=None)
BRIDGE = "CFG Kanban Permission Bridge"
COMMAND = "CFG ERP Command"
CYCLE = "CFG Kanban Cycle"
FLAG = "allow_supplier_receiving"
BINDING = "_supplier_receiving_bridge"


def _deny(message):
    raise frappe.PermissionError(message)


def review_basis(cycle, master, po, context):
    return model.fingerprint(dict(
        cycle=cycle.name, cycle_revision=str(cycle.modified),
        po=po.name, po_revision=str(po.modified), row=cycle.purchase_order_item,
        master=master.name, master_revision=str(master.modified), context=context,
    ))


def _identity(profile, session, cardless_override):
    from cfg_kanban.services.operator_auth import terminal_user_allowed
    if (not profile.active or not profile.employee or profile.name != session.operator_profile
            or profile.employee != session.employee or not session.active
            or session.get("development_proxy") or not session.expires_on
            or get_datetime(session.expires_on) <= now_datetime()
            or not frappe.db.get_value("User", session.terminal_user, "enabled")
            or not terminal_user_allowed(session.terminal_user)
            or frappe.db.get_value("Employee", profile.employee, "status") != "Active"):
        _deny("Supplier receipt requires a current active operator session")
    if not (profile.can_start and profile.can_complete):
        _deny("Supplier receipt requires Start and Complete permissions")
    if cardless_override and not profile.can_override:
        _deny("Cardless supplier receiving requires Supervisor Override")


def _authorize(cycle_name, profile, session, cardless_override=False):
    _identity(profile, session, cardless_override)
    cycle = frappe.get_doc(CYCLE, cycle_name, for_update=True)
    actor = dict(profile=profile, session=session)
    cycle, master, po, row, setup, permission = receiving._supplier(
        actor, dict(company=cycle.company, cycle_name=cycle.name), lock=True, bridge_flag=FLAG)
    receiving._posting_rights(setup, permission, "Purchase Receipt",
        master.receipt_posting_mode == "Submit After Receiver Confirmation")
    receiving._check(setup, permission, CYCLE, "write", cycle)
    context = purchase.receipt_context(cycle.name, cycle=cycle, po=po, master=master)
    return dict(actor, cycle=cycle, master=master, po=po, row=row, setup=setup,
                permission=permission, context=context,
                basis=review_basis(cycle, master, po, context))


def _native_authorized(cycle, user):
    """When the ERP login has all direct rights, retain its normal receipt path."""
    if not cycle.purchase_order:
        return False
    po = frappe.get_doc("Purchase Order", cycle.purchase_order)
    master = frappe.get_doc("CFG Kanban Master", cycle.kanban_master)
    rights = ["read", "create"]
    if master.receipt_posting_mode == "Submit After Receiver Confirmation":
        rights.extend(("write", "submit"))
    has = frappe.permissions.has_permission
    native_command = frappe.get_doc(dict(doctype=COMMAND, owner=user,
        command_type="Create Purchase Receipt", source_signal=cycle.signal, kanban_cycle=cycle.name,
        target_doctype="Purchase Receipt", created_by_system=1))
    return (has("Purchase Order", "read", doc=po, user=user, raise_exception=False)
            and all(has("Purchase Receipt", right, user=user, raise_exception=False)
                    for right in rights)
            and has(COMMAND, "create", doc=native_command, user=user, raise_exception=False))


def select(cycle_name, profile, session):
    # A paired mobile/private worker has already been authorized by its channel.
    if (ACTOR.get() is not None or getattr(frappe.local, "request", None) is None
            or frappe.session.user != session.terminal_user):
        return False
    cycle = frappe.get_doc(CYCLE, cycle_name)
    if not frappe.db.get_value(BRIDGE, {"company": cycle.company, "enabled": 1, FLAG: 1}, "name"):
        return False
    return not _native_authorized(cycle, session.terminal_user)


def _request(delivered, accepted, rejected, note, basis, cardless, reason):
    quantities = [receiving._number(value) for value in (delivered, accepted, rejected)]
    note = str(note or "").strip()
    if len(note) > 140:
        frappe.throw("Supplier Delivery Note must be at most 140 characters")
    reason = str(reason or "").strip()
    if cardless and not reason:
        frappe.throw("Cardless receiving requires an override reason")
    return dict(delivered_qty=quantities[0], accepted_qty=quantities[1], rejected_qty=quantities[2],
                supplier_delivery_note=note, basis=basis, cardless_override=bool(cardless),
                override_reason=reason)


def _payload(actor, request):
    cycle, master = actor["cycle"], actor["master"]
    if actor["basis"] != request["basis"] or not request["basis"]:
        frappe.throw("The Purchase Order or receiving policy changed. Reopen the receipt and verify the quantities.")
    if cycle.status == "Completed":
        frappe.throw("This Purchase Cycle has already completed")
    purchase.assert_no_draft_receipt(cycle, for_update=True)
    return purchase.purchase_receipt_payload(cycle, master, actor["context"],
        request["delivered_qty"], request["accepted_qty"], request["rejected_qty"],
        supplier_delivery_note=request["supplier_delivery_note"], block_on_mismatch=False)


def _binding(command):
    data = frappe.parse_json(command.request_payload or "{}")
    binding = data.pop(BINDING, None)
    if (not binding or command.command_type != "Create Purchase Receipt"
            or command.target_doctype != "Purchase Receipt" or not command.created_by_system
            or command.terminal_user != binding["terminal_user"]
            or command.requested_by_operator != binding["employee"]
            or command.operator_session != binding["session"]
            or model.fingerprint(data) != binding["payload_hash"]
            or model.fingerprint(binding["request"]) != binding["request_hash"]):
        _deny("This is not an authorized supplier receipt request")
    return binding, data


def _match(actor, binding):
    session, profile = actor["session"], actor["profile"]
    if (binding["session"] != session.name or binding["profile"] != profile.name
            or binding["employee"] != profile.employee or binding["terminal_user"] != session.terminal_user
            or binding["browser_hash"] != session.get("terminal_browser_hash")
            or binding["setup"] != actor["setup"].name
            or binding["executor"] != actor["setup"].execution_user):
        _deny("Supplier receipt request belongs to another operator session or execution setup")


def _public(command, actor):
    response = dict(_cfg_supplier_receipt_bridge=True, job_name=command.name, state=command.status)
    if command.status == "Completed":
        doc = frappe.get_doc("Purchase Receipt", command.target_document)
        receiving._check(actor["setup"], actor["permission"], doc.doctype, doc=doc)
        if doc.get("cfg_kanban_cycle") != actor["cycle"].name:
            _deny("Receipt result is outside the authorized Purchase Cycle")
        if doc.docstatus == 2:
            frappe.throw("The recorded Purchase Receipt has been cancelled. Review its recovery before receiving again.")
        response["value"] = dict(command=command.name, purchase_receipt=doc.name,
            docstatus=doc.docstatus, rejected_qty=receiving._number(
                frappe.parse_json(command.request_payload)["rejected_qty"]))
    elif command.status == "Failed":
        response["message"] = "Supplier receipt failed. Ask the office to review ERP Command " + command.name
    return response


def queue(cycle_name, profile, session, delivered_qty, accepted_qty, rejected_qty,
          supplier_delivery_note, event_token, basis, cardless_override=False, override_reason=None):
    if not isinstance(event_token, str) or not 16 <= len(event_token) <= 128:
        frappe.throw("A stable supplier receipt request identifier is required")
    request = _request(delivered_qty, accepted_qty, rejected_qty, supplier_delivery_note,
                       basis, cardless_override, override_reason)
    actor = _authorize(cycle_name, profile, session, cardless_override)
    cycle = actor["cycle"]
    key = canonical_key("desktop-supplier-receipt", cycle.name, event_token)
    old = frappe.db.get_value(COMMAND, {"idempotency_key": key}, "name", for_update=True)
    if old:
        command = frappe.get_doc(COMMAND, old, for_update=True)
        binding, _ = _binding(command)
        _match(actor, binding)
        if binding["request_hash"] != model.fingerprint(request):
            _deny("The original supplier receipt request has different inputs; review before confirming again")
        return _public(command, actor)
    pending = frappe.db.get_value(COMMAND, {"kanban_cycle": cycle.name,
        "command_type": "Create Purchase Receipt", "status": ["in", ["Pending", "Running"]]},
        "name", for_update=True)
    if pending:
        frappe.throw("This Purchase Cycle already has a pending receipt request. Review ERP Command " + pending)
    payload = _payload(actor, request)
    binding = dict(session=session.name, profile=profile.name, employee=profile.employee,
        terminal_user=session.terminal_user, browser_hash=session.get("terminal_browser_hash"),
        setup=actor["setup"].name, executor=actor["setup"].execution_user,
        request=request, request_hash=model.fingerprint(request), payload_hash=model.fingerprint(payload))
    command, created = insert_once(frappe.get_doc(dict(doctype=COMMAND,
        command_type="Create Purchase Receipt", source_signal=cycle.signal, kanban_cycle=cycle.name,
        target_doctype="Purchase Receipt", status="Pending", created_by_system=1,
        requested_on=now_datetime(), requested_by_operator=profile.employee, operator_session=session.name,
        terminal_user=session.terminal_user, request_payload=frappe.as_json(dict(payload, **{BINDING: binding})))),
        key, ignore_permissions=True)
    if not created:
        saved, _ = _binding(command)
        _match(actor, saved)
        if saved["request_hash"] != binding["request_hash"]:
            _deny("The original supplier receipt request has different inputs")
        return _public(command, actor)
    frappe.enqueue("cfg_kanban.services.supplier_receiving_bridge.execute", queue="short",
                   enqueue_after_commit=True, command_name=command.name)
    return _public(command, actor)


@contextmanager
def _private(actor, command, payload):
    if getattr(frappe.local, "request", None) is not None:
        _deny("Supplier receipt posting requires a private worker")
    row, master, cycle = actor["row"], actor["master"], actor["cycle"]
    scope = dict(kind="supplier", company=cycle.company, cycle=cycle.name,
        purchase_order=actor["po"].name, purchase_order_item=row.name, item_code=row.item_code,
        uom=row.uom, stock_uom=row.stock_uom, conversion_factor=float(row.conversion_factor),
        destination=master.destination_warehouse, rejected_warehouse=master.rejected_warehouse,
        target="Purchase Receipt", setup=actor["setup"], permission=actor["permission"],
        delivered_qty=payload["delivered_qty"], accepted_qty=payload["accepted_qty"],
        rejected_qty=payload["rejected_qty"])
    previous = frappe.session.user
    marker = ACTOR.set(dict(command=command.name, scope=scope, executor=actor["setup"].execution_user,
                           supplier=actor["po"].supplier, signal=cycle.signal,
                           delivery_note=payload["supplier_delivery_note"]))
    try:
        frappe.set_user(actor["setup"].execution_user)
        yield
    finally:
        ACTOR.reset(marker)
        frappe.set_user(previous)


def assert_command(command, payload):
    if BINDING in payload:
        actor = ACTOR.get()
        if (not actor or actor["command"] != command.name or frappe.session.user != actor["executor"]
                or getattr(frappe.local, "request", None) is not None):
            _deny("A queued supplier receipt can only post in its authorized worker")


def protect_purchase_receipt(doc, method=None):
    actor = ACTOR.get()
    if actor is not None:
        if frappe.session.user != actor["executor"] or getattr(frappe.local, "request", None) is not None:
            _deny("Invalid supplier receipt worker identity")
        if (doc.supplier != actor["supplier"] or doc.get("cfg_kanban_signal") != actor["signal"]
                or (doc.get("supplier_delivery_note") or "") != actor["delivery_note"]):
            _deny("Supplier receipt supplier, signal or delivery note changed")
        receiving.protect_receipt_scope(actor["scope"], doc, method)


def execute(command_name):
    from cfg_kanban.integrations.erp_gateway import execute_command

    command = frappe.get_doc(COMMAND, command_name)
    frappe.get_doc(CYCLE, command.kanban_cycle, for_update=True)
    command = frappe.get_doc(COMMAND, command_name, for_update=True)
    if command.status != "Pending":
        return
    try:
        binding, payload = _binding(command)
        profile = frappe.get_doc("CFG Kanban Operator Profile", binding["profile"])
        session = frappe.get_doc("CFG Kanban Operator Session", binding["session"])
        request = binding["request"]
        actor = _authorize(command.kanban_cycle, profile, session, request["cardless_override"])
        _match(actor, binding)
        if command.source_signal != actor["cycle"].signal or _payload(actor, request) != payload:
            _deny("Supplier receipt source or quantities changed; review the existing request")
        with _private(actor, command, payload):
            receipt = execute_command(command.name)
            protect_purchase_receipt(receipt)
        record("Supplier Receipt Confirmed at Logistics Panel", card=actor["cycle"].kanban_card,
            cycle=command.kanban_cycle, qty=payload["accepted_qty"], reference_doctype="Purchase Receipt",
            reference_name=receipt.name, operator=profile.employee, operator_session=session.name,
            terminal_user=session.terminal_user,
            notes=request["override_reason"] or "Supplier receipt via company permission bridge",
            payload=dict(execution_user=actor["setup"].execution_user, roles=actor["permission"]["roles"],
                         cardless_override=request["cardless_override"]))
        frappe.db.commit()
    except Exception:
        diagnostic = frappe.get_traceback()
        frappe.db.rollback()
        command = frappe.get_doc(COMMAND, command_name, for_update=True)
        if command.status == "Pending":
            command.db_set(dict(status="Failed", last_error=diagnostic,
                                attempt_count=(command.attempt_count or 0) + 1))
        frappe.db.commit()


@frappe.whitelist(methods=["POST"])
def result(job_name, operator_session_token):
    from cfg_kanban.services.operator_auth import require_operator
    profile, session = require_operator(operator_session_token, "start")
    command = frappe.get_doc(COMMAND, job_name)
    binding, _ = _binding(command)
    if binding["session"] != session.name or binding["terminal_user"] != frappe.session.user:
        _deny("Supplier receipt result belongs to another operator session")
    actor = _authorize(command.kanban_cycle, profile, session, binding["request"]["cardless_override"])
    _match(actor, binding)
    return _public(command, actor)
