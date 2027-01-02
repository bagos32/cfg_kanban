# Reject-aware production completion and MFG-WO-07219

Prepared for development verification. No live records, settings, roles or server have been
changed by this implementation. Native Bench and physical-scanner acceptance remain pending.

## The reported case already balances

| Saved fact | Value |
|---|---:|
| Work Order | MFG-WO-07219 |
| Original target | 100 Nos |
| Job Card | PO-JOB13066 — Draft / Work In Progress |
| Job Card good / native process loss | 99 / 1 |
| Manufacture entries at diagnosis | None |
| KPR-00229 | 20 good, 0 reject, 20 processed |
| KPR-00230 | 29 good, 1 reject, 30 processed |
| KPR-00231 | 50 good, 0 reject, 50 processed |
| Total recorded physical work | **99 good + 1 reject = 100 processed** |

The owner confirmed the rejected piece is permanently scrapped. No additional progress entry is
needed for these 100 processed pieces. The WO target and Job Card target remain **100**. A genuinely
unproduced piece remains the separate Supervisor Short Close workflow; it cannot be relabelled as
rejected work to use this path.

## What the fix changes

Existing **Complete / Complete Job Card**, configured **Auto-submit Job Card at Target**, deferred
WIP submission and scanner completion now accept a matching native **good + loss** balance only
when non-cancelled original Operator/controlled Correction progress substantiates the exact good,
reject and processed totals for that Job Card. Mirrored overview executions are not added together;
source progress references are counted once. Native automatically inferred loss without actual
Kanban reject evidence remains incomplete. Invalid or unowned progress and unsigned corrections
require controlled review.

The operation-owned native consumption validator also uses this verified balance. It runs while
creating/saving the consumption Draft and again before native submission, including Skip-WIP
Material Run settlement and controlled WIP-bin consumption. The gate counts **99 good + 1 verified
loss** against 100 processed; it does not change actual input quantities or manufacture stock.

The Manufacture dialog continues to ask for **Accepted Finished Quantity**. For this case that is
**99**, while the native ERP header is **100 gross**, with **1 process loss** and **99 actual finished
stock**. The app uses the native mapper with the correct gross quantity and verifies its result;
it never forces a loss value or increases stock rows to fit a target.

These v15 rules were checked against the versioned native sources for
[ERPNext 15.65.1 Job Card](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/manufacturing/doctype/job_card/job_card.py),
[Stock Entry](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/doctype/stock_entry/stock_entry.py)
and [Work Order](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/manufacturing/doctype/work_order/work_order.py),
and the corresponding
[15.93.1 Job Card](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/manufacturing/doctype/job_card/job_card.py),
[Stock Entry](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/stock/doctype/stock_entry/stock_entry.py)
and [Work Order](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/manufacturing/doctype/work_order/work_order.py).
Downloaded, unmodified method bodies passed lightweight adapter checks for the quantity/status
contract. This is source-method verification, not a substitute for native Bench testing.

## Step-by-step after user deployment and dev verification

1. Have the owner deploy/build/restart the reviewed code on **dev** and hard-refresh its browser.
   Reproduce this case on dev first. This guide does not authorize an automatic production update
   or automatic repair of historical records.
2. Sign in with the usual ERP login and Kanban Employee QR. Use the existing authorized completion,
   production-receipt and stock-posting scope for the correct Company and operation. No extra role
   or permission bypass is introduced.
3. Scan the **main Production Card** for the exact WO. Check it identifies `MFG-WO-07219` and
   `PO-JOB13066`, not another allocation of the same Item.
4. Review the progress: **99 Good, 1 Reject, 100 Processed**. The three saved KPR records already
   provide it. **Do not report 99 again, append another reject, reduce the target, or use Supervisor
   Short Close.** If saved facts differ, use the existing controlled correction workflow; no direct
   database edits or replacement history are appropriate.
5. Stop any actual open timers and finish required crew/operation checks using the normal controls.
   The new completion cue shows **99 Good + 1 Recorded reject/loss = 100 Target** when verified.
6. Select **Complete** on the production operation or **Complete Job Card** where offered.
   Scanner: `CFG:CMD:COMPLETE_JOB_CARD`. If several executions are eligible, scan the displayed
   `CFG:SELECT:n`, then `CFG:CMD:CONFIRM`; `CFG:CMD:CANCEL` leaves without submitting.
   Confirm the Job Card becomes **Submitted / Completed**, still showing good 99, loss 1 and target
   100. If Auto-submit Job Card at Target already submitted it, verify that result and continue.
7. Settle outstanding actual material use through **Production Material Control**. For **At Job Card
   End**, prepare the existing consumption entry, review its actual quantities and original source
   tags, then submit through **Submit Materials**. Verified loss counts toward processed work for
   operation readiness. Previously submitted consumption remains excluded from Manufacture inputs;
   it is not posted or scanned a second time. Correct real usage through its controlled action
   where needed; a rejected output does not automatically reduce consumed input quantities.
8. Finish any remaining actual Washing/packing work, then bundle/tag the **99 accepted finished
   pieces** through the existing Workstation Queue Card workflow if declarations are enabled.
   Existing tags/bin identities, exact source progress, Batch, certificate and expiry rules remain.
   Pending ERP output is still blocked. Only physical work that is actually unfinished needs a new
   progress entry; the already recorded 99/1 quantities must not be duplicated.
9. Choose **Prepare Manufacture Receipt** or scan `CFG:CMD:PREPARE_RECEIPT`. The accepted quantity
   should be **99** (or the exact sum of the already prepared pending declarations). Review the
   separate **Original target 100 / Recorded loss 1 / ERP gross 100** summary. Keep **Accepted
   Finished Quantity = 99**. Confirm the real input consumption, warehouse and existing required
   certificate/expiry/Batch evidence. Scan `CFG:CMD:CONFIRM` or Cancel safely.
10. Where the posting policy or tag/declaration adoption creates a Draft, open its existing Material
    Trace and use **Scan Material Tags / Submit Materials** as normal. Reuse adopted Material Run
    and output-declaration evidence; do not allocate the same quantities again.
    Verify before posting: **Manufacture header 100, process loss 1, actual FG row 99**. A header of
    99 with loss 1 would yield 98 and is refused by this flow. Native posting policy and permissions
    remain authoritative; an allowed submit-on-confirmation path may already have posted.
11. Verify the Stock Entry is **Submitted**, ERP finished stock increased by **99**, and the Work
    Order shows **qty 100 / produced 99 / process loss 1 / Completed**. Confirm only 99 good units
    were activated on the exact output tags/bin fills.
12. Resolve existing **Before Cycle Close** QC, Draft entries, material draws, hopper and related
    operation checks. Refresh/rescan the main Production Card. The existing reconciler releases it
    only after all gates pass. Its Cycle records actual good **99**, retains planned/effective
    **100**, and preserves reject and ERP loss histories.

The source quantities above were supplied by the owner. Verify current saved state again before
acting if other operators or documents have changed since diagnosis. A failed submission preserves
the Draft for review; it does not justify creating another receipt.

### If consumption Draft creation showed “has completed 99.0 of 100.0”

This was a second validation gap in the native operation-owned consumption check, after the Job
Card had already passed its Submitted/Completed check. The follow-up fix replaces that good-only
comparison with the same verified good/reject balance used elsewhere. It retains ownership,
submission, native permissions, required processed quantity and stock/tag checks.

After the owner deploys this follow-up to dev, hard-refresh and rescan the main Production Card.
Keep PO-JOB13066 completed and KPR-00229/00230/00231 unchanged. Return to **Settle Material Runs**
or the same consumption preparation action that failed. If an existing Draft is listed, review and
continue it; otherwise create the Draft again. Review the original adopted input tags and actual
consumption, submit that entry, then continue with the **99-good Manufacture receipt** above.
Do not report another good piece or reject, reduce the target, or use unproduced Short Close to
work around this error.

## Supported boundaries

- This is genuine recorded-reject completion, rather than inferred underproduction, a new stock
  adjustment or a request to alter a submitted WO target.
- A loss-bearing receipt must post the **exact final remaining good output** with its loss once.
  A previous loss-free partial Manufacture is supported: for example 25 already received leaves
  **74 good + 1 loss = 75 gross**. Arbitrary partial allocation of a known full native loss is not
  silently spread across receipts; v15 resets native loss from its operation rows. Previously
  posted loss or conflicting ledger totals require controlled review.
- Multi-operation loss must agree with exact Job Card/operation-row evidence and native v15's
  maximum operation-loss rule. Copied/inherited losses, multiple inconsistent stage losses,
  corrective Job Cards and zero-good/all-reject cases require a separate reviewed disposition.
- Demand-linked WO/Card release cannot silently treat a customer shortfall as fulfilled. Existing
  Sales Order Exact Quantity, Customer Make-to-Order and Production Plan controls remain gates.
- Native Submit, BOM/material, QC, tag, Batch, certificate, expiry, reservation, Company, operation,
  crew and Employee/session permissions remain. No native ERPNext source file is patched; no new
  mutation role or automatic User assignment is added.
- `production_completion.py` reads source facts and checks balanced native settlement. Preparation
  stores the good/gross/loss proof fingerprint on the existing ERP Command. Posting rechecks live
  evidence and records **Reject-aware Manufacture Balance Verified** with its source progress and
  Job Card references. It changes no progress or target values.
- Report-only rejects now use the same audited Job Card command path with zero good delta.
  The original progress retry key remains separate from its ERP command key, preventing a retry
  from becoming a second recorded report.

For reproducible checks and remaining native gates, see
[the acceptance record](TEST_REJECT_AWARE_PRODUCTION_COMPLETION.md).
