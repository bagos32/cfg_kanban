import frappe
from frappe.utils import flt, now_datetime

from cfg_kanban.services.events import record
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.logistics_foundation import post_quantity_event


def cancel_and_rollback(signal_name, reason, *, failed_transfer_manifest=None):
    """Cancel an accidental signal and reverse only activity-free ERP documents."""
    if not (reason or "").strip():
        frappe.throw("Cancellation reason is required")
    signal = frappe.get_doc("CFG Kanban Signal", signal_name)
    if signal.get("sales_demand"):
        frappe.throw(
            "This Signal belongs to a Sales Order demand. Cancel it through the Sales Demand workflow."
        )

    cycle = frappe.get_doc("CFG Kanban Cycle", signal.kanban_cycle)
    if cycle.status == "Completed":
        frappe.throw(f"Cycle {cycle.name} is already {cycle.status}")
    work_order_name = cycle.work_order or (
        signal.erp_reference_name if signal.erp_reference_doctype == "Work Order" else None
    )
    from cfg_kanban.services.replenishment_permissions import require
    # Verify every native reversal before changing any Kanban projection/hold.
    for doctype, name in (("Work Order", work_order_name),
                          ("Material Request", cycle.get("material_request"))):
        if name and frappe.db.exists(doctype, name):
            doc = frappe.get_doc(doctype, name)
            require(doctype, "read", doc)
            if doc.docstatus in (0, 1):
                require(doctype, "delete" if doc.docstatus == 0 else "cancel", doc)
    _assert_no_purchase_activity(cycle)
    _cancel_transfer_manifest(cycle, signal, reason, failed_transfer_manifest=failed_transfer_manifest)
    _cancel_withdrawal(cycle, signal, reason)
    _cancel_certificate_process(cycle, reason)
    _assert_no_production_activity(cycle, work_order_name)
    if work_order_name and frappe.db.exists("Work Order", work_order_name):
        work_order = frappe.get_doc("Work Order", work_order_name)
        if work_order.docstatus == 0:
            frappe.delete_doc("Work Order", work_order.name, ignore_permissions=False, ignore_links=True)
            cycle.db_set("work_order", None, update_modified=False)
            signal.db_set({"erp_reference_doctype": None, "erp_reference_name": None},
                          update_modified=False)
        elif work_order.docstatus == 1:
            work_order.flags.ignore_permissions = False
            work_order.cancel()
    material_request_name = cycle.get("material_request")
    if material_request_name and frappe.db.exists("Material Request", material_request_name):
        request = frappe.get_doc("Material Request", material_request_name)
        if request.docstatus == 0:
            frappe.delete_doc("Material Request", request.name, ignore_permissions=False,
                              ignore_links=True)
        elif request.docstatus == 1:
            request.flags.ignore_permissions = False
            request.cancel()
        cycle.db_set("material_request", None, update_modified=False)

    previous_cycle_state = cycle.status
    card = frappe.get_doc("CFG Kanban Card", cycle.kanban_card) if cycle.kanban_card else None
    previous_card_state = card.current_state if card else None
    cycle.db_set({
        "status": "Cancelled", "completed_on": now_datetime(), "blocked": 0,
        "remarks": ((cycle.remarks or "") + f"\nSignal rollback: {reason}").strip(),
    })
    from cfg_kanban.services.job_ownership import close_cycle_ownership
    from cfg_kanban.services.runtime_roles import close_cycle_role_assignments
    close_cycle_ownership(cycle, "Signal cancelled and rolled back")
    close_cycle_role_assignments(cycle, "Signal cancelled and rolled back")
    signal.db_set({
        "status": "Cancelled", "cancelled_on": now_datetime(),
        "cancelled_by": frappe.session.user, "cancellation_reason": reason.strip(),
    }, update_modified=True)
    signal.reload()
    if signal.status != "Cancelled":
        frappe.throw(f"Signal rollback verification failed; {signal.name} is still {signal.status}")
    if card:
        card.db_set({
            "current_state": "Available", "active_cycle": None,
            "blocked": 0, "blocked_reason": None,
        }, update_modified=True)
        event = record(
            "Card Released after Signal Rollback", card=card.name, cycle=cycle.name,
            previous_state=previous_card_state, new_state="Available", notes=reason,
            system_generated=False,
        )
        card.db_set("last_event", event.name, update_modified=False)
    record(
        "Signal Cancelled and Rolled Back", card=cycle.kanban_card, cycle=cycle.name,
        previous_state=previous_cycle_state, new_state="Cancelled",
        reference_doctype="CFG Kanban Signal", reference_name=signal.name,
        notes=reason, system_generated=False,
    )
    return signal


def _assert_no_production_activity(cycle, work_order_name=None):
    if frappe.db.exists("CFG Kanban Operation Progress", {"kanban_cycle": cycle.name}):
        frappe.throw("This Signal cannot be rolled back because Kanban operation progress exists")
    if frappe.db.exists("CFG Kanban WIP Ledger", {"kanban_cycle": cycle.name}):
        frappe.throw("This Signal cannot be rolled back because WIP movement exists")
    if frappe.db.exists("Stock Entry", {"cfg_kanban_cycle": cycle.name, "docstatus": 1}):
        frappe.throw("This Signal cannot be rolled back because a submitted Stock Entry exists")
    if work_order_name and frappe.db.exists("Work Order", work_order_name):
        work_order = frappe.get_doc("Work Order", work_order_name)
        if flt(work_order.produced_qty) or flt(work_order.material_transferred_for_manufacturing):
            frappe.throw(
                "This Signal cannot be rolled back because the Work Order has production or material movement"
            )
        job_cards = frappe.get_all("Job Card", filters={"work_order": work_order.name}, pluck="name")
        if job_cards:
            if frappe.db.exists("Job Card", {"name": ["in", job_cards], "docstatus": 1}):
                frappe.throw("This Signal cannot be rolled back because a submitted Job Card exists")
            if frappe.db.exists("Job Card Time Log", {"parent": ["in", job_cards]}):
                frappe.throw("This Signal cannot be rolled back because Job Card time logs exist")


def _assert_no_purchase_activity(cycle):
    if not cycle.get("material_request") and not cycle.get("purchase_order"):
        return
    if frappe.db.exists("Purchase Receipt", {"cfg_kanban_cycle": cycle.name,
                                               "docstatus": 1}):
        frappe.throw("This Signal cannot be rolled back because a submitted Purchase Receipt exists")
    if cycle.get("purchase_order"):
        frappe.throw("This Signal has an effective Purchase Order. Cancel or close the ERPNext Purchase "
                     "Order first, then reconcile the Kanban Cycle; automatic rollback stops here to "
                     "protect purchasing history.")


def _cancel_transfer_manifest(cycle, signal, reason, *, failed_transfer_manifest=None):
    manifest_name = cycle.get("movement_manifest")
    if failed_transfer_manifest and failed_transfer_manifest != manifest_name:
        frappe.throw("Transfer Manifest no longer matches this Signal's Cycle")
    if not manifest_name:
        return
    manifest = frappe.get_doc("CFG Kanban Movement Manifest", manifest_name)
    if manifest.state == "Cancelled":
        return
    if manifest.state not in ("Draft", "Prepared") and not (
        failed_transfer_manifest and manifest.state == "Exception"
    ):
        frappe.throw(
            f"Transfer Manifest {manifest.name} is {manifest.state}. Use controlled logistics "
            "recovery; the Signal cannot be rolled back automatically."
        )
    if (manifest.dispatch_delivery_note or manifest.receipt_purchase_receipt
            or manifest.dispatch_stock_entry or manifest.receipt_stock_entry):
        frappe.throw(
            f"Transfer Manifest {manifest.name} already has an ERP document and requires "
            "controlled logistics recovery."
        )
    if manifest.state in ("Prepared", "Exception"):
        for line in manifest.lines:
            if not line.handling_unit:
                continue
            quantity = flt(line.dispatch_qty)
            if failed_transfer_manifest:
                from cfg_kanban.api.logistics import _assert_failed_dispatch_reservation

                _assert_failed_dispatch_reservation(manifest, line)
            else:
                unit = frappe.get_doc("CFG Kanban Handling Unit", line.handling_unit)
                if not flt(unit.reserved_qty):
                    continue
                quantity = min(quantity, flt(unit.reserved_qty))
            post_quantity_event(
                event_type="Unreserve",
                qty=quantity,
                stock_uom=line.stock_uom,
                idempotency_key=canonical_key(
                    "signal-transfer-cancel-unreserve", signal.name, line.name
                ),
                source_handling_unit=line.handling_unit,
                item_code=line.item_code,
                batch_no=line.batch_no,
                source_company=manifest.source_company,
                source_warehouse=manifest.source_warehouse,
                reference_doctype=signal.doctype,
                reference_name=signal.name,
                reason=reason,
            )
    manifest.db_set({
        "state": "Cancelled",
        "cancelled_on": now_datetime(),
        "cancellation_reason": reason,
    }, update_modified=True)
    cycle.db_set("transfer_status", "Cancelled", update_modified=False)
    frappe.db.set_value(
        "CFG Kanban Manifest Line", {"parent": manifest.name}, "state", "Cancelled",
        update_modified=False,
    )


def _cancel_withdrawal(cycle, signal, reason):
    if not cycle.get("withdrawal_status"):
        return
    if cycle.withdrawal_status == "Cancelled":
        return
    entry_name = cycle.get("withdrawal_stock_entry") or frappe.db.get_value(
        "Stock Entry", {"cfg_withdrawal_cycle": cycle.name, "docstatus": ["<", 2]}, "name"
    )
    if entry_name:
        frappe.throw(
            f"Withdrawal Cycle {cycle.name} already has Stock Entry {entry_name}. "
            "Use Discard Draft and Retry for an unused draft before cancelling the Signal."
        )
    if cycle.withdrawal_status not in ("Requested", "Prepared", "Exception"):
        frappe.throw(
            f"Withdrawal Cycle {cycle.name} is {cycle.withdrawal_status} and cannot be rolled back."
        )
    if cycle.withdrawal_status in ("Prepared", "Exception"):
        for row in cycle.withdrawal_allocations:
            if not row.handling_unit or row.state != "Reserved":
                continue
            unit = frappe.get_doc("CFG Kanban Handling Unit", row.handling_unit)
            if not flt(unit.reserved_qty):
                continue
            post_quantity_event(
                event_type="Unreserve",
                qty=min(flt(row.qty), flt(unit.reserved_qty)),
                stock_uom=row.stock_uom,
                idempotency_key=canonical_key(
                    "signal-withdrawal-cancel-unreserve", signal.name, row.name
                ),
                source_handling_unit=row.handling_unit,
                item_code=row.item_code,
                batch_no=row.batch_no,
                source_company=cycle.company,
                source_warehouse=cycle.source_warehouse,
                reference_doctype=signal.doctype,
                reference_name=signal.name,
                reason=reason,
            )
    frappe.db.set_value(
        "CFG Kanban Withdrawal Allocation", {"parent": cycle.name}, "state", "Cancelled",
        update_modified=False,
    )
    cycle.db_set("withdrawal_status", "Cancelled", update_modified=False)


def _cancel_certificate_process(cycle, reason):
    run_name = frappe.db.get_value(
        "CFG Process Certificate Run", {"kanban_cycle": cycle.name}, "name"
    )
    if not run_name:
        return
    run = frappe.get_doc("CFG Process Certificate Run", run_name)
    if run.status == "Cancelled":
        return
    if run.status == "Awaiting ERP Submission":
        frappe.throw(
            f"Certificate Process {run.name} already has Repack {run.repack_stock_entry}. "
            "Use controlled Certificate Process recovery."
        )
    if run.status == "Completed":
        frappe.throw(
            f"Certificate Process {run.name} is already Completed and has an ERPNext Repack. "
            "Open the Certificate Process Run and use controlled Certificate Process recovery."
        )
    if run.status == "In Progress" and flt(run.selected_qty) > 0:
        post_quantity_event(
            event_type="Unreserve", qty=run.selected_qty, stock_uom=run.stock_uom,
            idempotency_key=canonical_key("certificate-signal-cancel", run.name),
            source_handling_unit=run.source_handling_unit, item_code=run.item_code,
            batch_no=run.source_batch, source_company=run.company,
            source_warehouse=run.source_warehouse,
            reference_doctype=run.doctype, reference_name=run.name, reason=reason,
        )
    run.db_set({"status": "Cancelled", "exception_notes": reason}, update_modified=True)
