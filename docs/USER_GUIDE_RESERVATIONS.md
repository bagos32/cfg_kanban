# Reservations and Consume Pending in Kanban

Implementation: code verified; native site and hands-free kiosk acceptance pending. No existing reservation is released by deploying this feature.

## Open the consolidated view

1. Sign in with the ERP terminal login, then scan your Employee/operator QR normally.
2. In **Kanban Logistics**, scan a Stock Tag or bin and choose **Reservations / Consume Pending** beside its status. The toolbar has the same button.
3. In **Kanban Operator**, scan the production Card and choose **Reservations / Consume Pending** beneath the main Card, or use **Operator Tools → Reservations / Consume Pending**.
4. You may scan another Card/bin/tag inside this dialog. An internal HUT ID also works for inspection. Physical visible codes and their existing UUID aliases keep the established resolver.
5. A Card shows its **current Cycle's exact Work Order**, including linked operation cycles sharing that WO. It does not silently include another WO which previously used the same Card. Scan an old source Stock Tag/bin to inspect historical work independently of Card reuse.
6. A bin shows only its **currently Loaded content identities**, plus its own operational WIP allocations. A preprinted tag with a current pending production declaration or certification claim can also be inspected before activation; this does not activate the tag or invent ERP stock. Unloaded prior fills are not treated as its present contents.

The list is paged, eight records per server page. At most ten numbered choices are displayed, including Previous/Next choices. Settled Draw history is excluded before loading the operational list. Large active scopes are explicitly refused above the per-source query limit of 1,000 records rather than presenting incomplete ownership totals as complete. Narrow an oversized Card/bin scope to the exact Stock Tag.

## Understand the quantities and owners

| Display | Meaning and next action |
| --- | --- |
| Posted tag stock | Current quantity of the exact Handling Unit; this is not a new ERP stock posting. |
| Tag reserved | Existing native tag reservations; current Draft traces, certification inputs and logistics commitments identify their owners when your permissions allow. |
| Material Run hold | Unused Draw quantity **plus already-used Draw quantity which has no Material Trace yet**. |
| Consume Pending (inside Material Run hold) | Physical use has already been recorded against an original Draw. This is part of Material Run hold, not another quantity to subtract. |
| After quantity holds | Tag `available_qty` minus Material Run hold, clamped at zero. This is a quantity calculation, not approval to use stock. Quality, identity, pending output and ERP settlement gates remain authoritative. |
| Draft trace reservation | Exact trace line, Stock Entry and Work Order. A Supervisor may review cancelling this one Draft input reservation. |
| Unused Material Run hold | Exact Draw/Run and Work Order/Job Card. **Review Release** lists **all** draws affected by that Run's existing Release unused recovery, including other source tags. |
| Consume Pending | Exact original source HUT, item, warehouse, Work Order, Job Card, Cycle, Material Run and Draw. Settle the recorded use or use its controlled actual-use correction workflow. It cannot be unreserved as unused. |
| Use staged in Draft Trace | Physical use already adopted into an ERP Draft trace. Its used quantity is shown as provenance and is not counted again as a Material Run hold. Submitted/Confirmed consumption leaves this pending-use list. |
| Consume Pending WIP Bin | Native Standard Quantity WIP Bin load, original source tag/source warehouse, WIP warehouse, supplying Transfer Stock Entry, consuming Job Card and any consumption Draft. Continue the owning WIP consumption/ERP workflow. |
| Operation Hopper reservation | Exact reserving Material Run, Work Order and Job Card. Use that Run's existing cancellation/unused recovery. Intermediate Hopper WIP is separate from ERP-posted bin contents. |
| Certification source claim / Pending certified output | Exact claim/output and Certificate Run. Resolve it through the Certificate Process or Finished Certificate Settlements. Source Manufacture and submitted Repack gates are preserved. |
| Logistics reservation / Manifest commitment | Exact Dispatch Plan, Manifest or Delivery Session. Use its existing authorized release/cancellation workflow; this viewer does not cancel logistics commitments. |

**Consume Pending Only** filters to unposted physical Draw use, staged use awaiting posting and native WIP loads waiting for ERP consumption. **All Reservations** restores the full view. Each selected record shows its source and owner references. **Open Owning Work Card** appears only when that original Cycle is still active on its Card; historical IDs remain visible even after Card reuse.

Recent reservation ledger events are expandable history, **not extra holds**. Source/destination reservation deltas may use different references over their lifetime, so their historical rows are never summed into a fabricated current reservation balance. Restricted or unresolved owners are reported explicitly. No prices, credentials, personnel contact details or private evidence are exposed.

## Release a Draft input reservation from the panel

1. Scan an authorized **Supervisor** with **Override** (`can_override`) and current permission to read the source, trace and Stock Entry. Native ERP Stock Entry Write permission or an enabled, current Company-scoped mirrored role with that Write permission is required. A mirror does not grant native Desk roles.
2. Open **Reservations / Consume Pending** for the relevant source.
3. Select the exact **Draft trace reservation**, checking its **Stock Entry**, **trace**, **source** and **quantity**.
4. Choose **Review Release**. Review the listed source and quantity; the server rechecks them under the owning Stock Entry lock at confirmation.
5. Enter **Supervisor Release Reason**.
6. Confirm. Only this input trace line is cancelled, using the existing production-trace Unreserve ledger action. The reason, operator/session, original trace, line and reviewed quantities remain in the audit. The ERP entry stays Draft; no submitted stock is reversed and no document is deleted.
7. The dialog refreshes its balances. Rescan the bin/tag after closing if necessary.

A Draft linked to output declarations or another protected workflow may reject cancellation. Use its existing controlled workflow rather than editing stock or reservation balances. A newly submitted entry, changed quantity, different current bin fill, changed scope or revoked role causes a rejection and requires fresh review.

## Release unused Material Run quantities

1. Select an **Unused Material Run hold**, then **Review Release**.
2. Review **every affected Draw**. This is the existing **Release unused** recovery for the whole Run, not a single selected tag's quantity. Other sources in that same Run may also be affected.
3. Enter a reason and Confirm with an authorized Supervisor.
4. Existing recovery locks, arithmetic, other-open-Run checks, cancellation rules and idempotency apply. Used quantities remain unchanged. If any affected Draw is outside your read/operation/warehouse scope, the whole release is rejected.

Already-used quantities have no generic release action. Cancelling a Draft trace which adopted used Draws returns those Draws to **Consume Pending**; it does not erase physical use.

## Your HOLDING TANK 1 case

The supplied read-only diagnostics identified:

- Physical bin `HUT-2026-00056`, **HOLDING TANK 1**.
- Loaded stock `HUT-2026-00061`, **VCONT-f97225mrb3**, Item `KANBAN_CENDOL_RW1`.
- Posted tag quantity **17**, tag reserved **10**.
- `MTR-2026-00013` / `MAT-STE-12285` / `MFG-WO-07202`: Draft reservation **5**.
- `MTR-2026-00015` / `MAT-STE-12287` / `MFG-WO-07203`: Draft reservation **5**.
- Consume Pending **5** on `MFG-WO-07203`: `KMD-2026-00001` (1), `KMD-2026-00002` (1), `KMD-2026-00003` (3), from `KMR-2026-00004`, `00005`, `00006` respectively.

Use the stock UOM shown by the actual tag. The diagnostics did not establish that UOM, so do not assume pieces/Nos.

After deployment, rescan and verify current records first. If those two Draft reservations are genuinely unnecessary, cancel each exact line through **Review Release → reason → Confirm**. Releasing both would remove the **10** tag reservations. The **5** recorded use remains **Consume Pending**, leaving a quantity-only balance of **12** before any other gates. If either Draft is intended to settle real use, continue its normal settlement instead of cancelling it. These are expected arithmetic results, not a claim that live records have been changed.

## Scanner labels and focus

Print from **Kanban Operator → Scanner Command Labels**. Commands below use `CFG:CMD:`:

| Payload suffix | Action |
| --- | --- |
| `RESERVATIONS` | Open the viewer / refresh its current source. |
| `RESERVATION_SOURCE` | Arm the next Card/bin/tag scan. |
| `RESERVATION_REFRESH` | Reload the current source from page one. |
| `RESERVATION_NEXT`, `RESERVATION_PREVIOUS` | Server page navigation. Standard Next/Previous Material Choices also work inside the dialog. |
| `RESERVATION_CONSUME_PENDING`, `RESERVATION_ALL` | Filter recorded-use sources / restore all owners. |
| `RESERVATION_RELEASE` | Review the selected supported release; it does not release immediately. |
| `RESERVATION_REASON` | Arm the next scanned reason. |
| `RESERVATION_OPEN_WORK` | Open the selected owning Card while its original Cycle remains active. |
| `RESERVATION_RETRY` | Retry only the retained original unconfirmed release. |
| `CONFIRM`, `CANCEL` | Select/confirm the reviewed action, or close safely. |

`CFG:SELECT:1` through `CFG:SELECT:10` select displayed choices. Plain numbers are treated as physical source identities, not silently interpreted as list positions. Scanners may end with Enter or Tab. The scanner clears synchronously and regains focus after success, error, selection and cancellation. A release reason may be entered by touch/keyboard or scanned after the reason command.

If the network result is unknown, the browser retains the exact original request in session storage for that ERP login/Employee. Cancel/reopen or reload retains it. **Retry Original Release** / `RESERVATION_RETRY` repeats its original token, source, owner, quantities and reason. A different operator cannot replay those details. Browser storage must be working before a release can be attempted. A confirmed server rejection clears the rejected attempt and requires a fresh review; it is not reported as success.

## Implementation and site verification

- Shared provider: `cfg_kanban.services.reservation_inspection.inspect(scan_value, operator_session_token, page=0, view='All')`.
- Fixed review: `preview_release(scan_value, kind, name, operator_session_token)`.
- POST-only write: `release(scan_value, kind, name, reason, event_token, expected, operator_session_token)`.
- Only the two explicitly supported release kinds are accepted. Server permissions, exact current source membership and review fingerprints are checked again; TV credentials have no operator authority for these endpoints.
- No DocType changes, stock entries, migrations of balances, bulk unreserve or historical backfill are introduced. The shared JS asset must be built/deployed using the normal owner-run procedure.
- Local automated verification covers the tank arithmetic, native/mirrored authority, protected quantities, stale review, duplicate confirmation, current Card/WO and bin content scopes, WIP sources and real dialog/wedge behavior. See the tests and the acceptance checklist below; this is not native-site acceptance.

### Local verification record

- 28 new backend tests execute the adapter, current CFG metadata, the shared trace-cancellation body and the existing unused-run recovery body. They cover exact ownership, held/used arithmetic, native and mirrored authority, current User Permissions, stale review, duplicate/changed-bin retries, pending preprinted output, and current locking reads of trace children.
- 16 new JavaScript tests execute the shared dialog and keyboard-wedge controller, including unknown-result retention/reopen, scanner cancellation during an outstanding request, operator-switch rejection and escaped source displays.
- Related local regression results: **683 backend tests passed**, plus **62 UI test-runner checks passed**, including scripts which report additional scanner contract assertions. The existing `test_finished_certificate_ui.cjs` fails on the unchanged checkout too: its expected `exact Production Progress` text differs from the current `No exact tranche plan was returned` error. That baseline mismatch is outside this package and is not described as a new regression or a passing check.
- Native ERP transactions, affected live records and kiosk acceptance have not been modified or executed by these local tests.

### Site acceptance checklist — pending

- [ ] Verify native Supervisor and terminal-with-mirrored Supervisor on the affected Company; revoked/expired/wrong Company/operation/warehouse authority must fail.
- [ ] Scan HOLDING TANK 1 and its current tag; verify both Draft owners and all three Consume Pending Draw sources against current records.
- [ ] In an authorized test case, cancel one unnecessary Draft line; verify exactly one Unreserve and an intact reason/operator audit. Confirm its Stock Entry remains Draft.
- [ ] Retry the same release after a lost response; no duplicate ledger movement.
- [ ] Release a multi-source Run's unused quantities only after reviewing all sources; retain its recorded use.
- [ ] Change quantities or submit the ERP entry after preview; release must fail on stale state.
- [ ] Verify a bin with a new fill never exposes an old fill as its current contents.
- [ ] Verify native WIP Consume Pending source tag, transfer, WO and Job Card, then normal settlement removes it from Pending.
- [ ] Verify completed trace-backed Draw use is absent from Consume Pending.
- [ ] Verify kiosk/full-screen with scanner only: open, Card/bin/tag, Select 1–10, paging, filter, release review, reason, Confirm, error retry and Cancel. Confirm existing Material Run CMD and operation controls remain unchanged.

Package L1 same-Company Transfer acceptance remains partially tested in `docs/TEST_PACKAGE_L1_TRANSFER_KANBAN.md`; this feature does not close or change that gate.
