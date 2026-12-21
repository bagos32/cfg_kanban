# Shared-terminal supplier receiving permission bridge

## Scope

The source PO must be an existing submitted Purchase Order linked to a Kanban Purchase
Replenishment Cycle. The desktop Logistics **Confirm Supplier Receipt** action can now use the
Company's dedicated ERP execution user when the signed-in user lacks direct ERP purchasing rights.
Users with sufficient native rights continue through the normal receipt path. The existing mobile
receiving scope is independently configured.

The original permission failure occurred after opening an outstanding PO from supplier receiving.
Execution called the ERPNext PO-to-PR mapper under the terminal identity. Native Purchase Order
Read and Purchase Receipt Create/Submit were denied even though the scanned operator had the
corresponding Company-scoped mirrored role. The new opt-in routes the exact receipt through the
existing ERP Command, native mapper and stock feedback, reusing shared mobile receipt validation
and keeping the real employee, operator session, terminal and private executor in the audit.

## Configuration

1. Deploy the reviewed version using the owner's normal migration, build, cache-clear and restart.
2. In **CFG Kanban Permission Bridge**, select the exact source/receiving Company. Enable
   **Enable Supplier Receiving Bridge** and retain the enabled dedicated private ERP execution user.
3. In the actual employee's **CFG Kanban Operator Profile**, enable Start and Complete and assign
   Supplier Receiving responsibility (or the existing authorized Supervisor View All). Cardless
   receipt selection additionally requires Override and a reason.
4. Verify that the operator has current mirrored ERP roles for this exact Company and receiving
   scope, with no unmatched operation/workstation restriction. The same effective role matrix and
   the private executor's native permissions must cover Read on the Purchase Order, its relevant
   fields, Warehouses, Kanban Master and Cycle; Cycle Write; and the Purchase Receipt Read,
   Create and Write and Submit permission where automatic posting applies.
5. The native ERPNext login may remain a limited terminal. The Company User Permissions on that
   login and the execution user's applicable native permissions still apply. There is no direct
   ERPNext role grant. Enable the bridge separately for each intended Company.

## Acceptance

Use a development Purchase Cycle with a submitted, open PO and available outstanding quantity.
Record the deployed revision, PO, PO item, Cycle, Employee, terminal, company and posting mode.

| Test | Expected result |
|---|---|
| Limited ERP login with no native PO Read/PR Create/Submit, current matching mirror | Existing Confirm Supplier Receipt succeeds through the queued command and native private user |
| Native-authorized receiver | Existing direct path succeeds and uses the receiver's ERP user |
| Company bridge disabled, company/role/responsibility mismatch, expired session or a revoked role | Existing native path when disabled; the mirrored path refuses invalid authority |
| Private executor lacks PO Read or PR Create/Submit | Controlled denial, no submitted stock or new receipt |
| Wrong PO item, Warehouse, supplier, conversion factor, quantity or Purchase Cycle | Exact scope validation refuses posting |
| Partial acceptance and rejection | Same ERP receipt quantities, configured rejected warehouse and existing rejection disposition feedback |
| Batch/serial/QC controlled or office-review receipt | One native Draft with the recorded ERP reference; authorised office user completes it |
| Scan existing card and confirm more than one partial delivery | Each reviewed receipt uses its own valid request; prior receipts and current outstanding amount retained |
| Double click or lost response followed by confirming the same dialog | Same command and outcome; no duplicate native posting |
| Concurrent requests or a change to the PO or Master after the review | Pending request prevents a second queue; changed review basis requires reopening and verification |
| Session, role or Company authority changes while the worker is pending | Refusal before native ERP posting |
| Existing Draft, or actual ERP validation failure | No new effective receipt/stock; existing Draft or failed ERP command available for office review |
| Worker attempts an unrelated or altered native receipt | The private posting guard rejects it |
| Receipt completes and barcode tagging is required | Existing operator-authorized Purchase Receipt tag activation workflow opens |
| Direct native PO/PR list, form or REST from limited login | Normal native permissions still apply |
| Existing personal mobile supplier receipt | Existing mobile scope and acceptance flow still works |

Inspect **CFG ERP Command** for the request status, the exact Cycle and Purchase Receipt, the
operator attribution and any diagnostic. A pending command is not a posted receipt. If the
receipt result is uncertain, review the same request and PO/Cycle state before confirming another
delivery. A failed command remains in the audit history; after the cause is corrected, reopen the
order for a fresh verified request.

Live ERPNext/MariaDB acceptance and physical receiving remain pending.
