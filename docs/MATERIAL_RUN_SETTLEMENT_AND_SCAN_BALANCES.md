# Reserved settlement and stock-scan balances

Prepared from `9819221` in the existing primary checkout. The owner supplied the
case facts below; the code change does not submit or edit any live transaction.

## Why MFG-WO-07216 was blocked

Tag **103-20 / HUT-2026-00163 / PLS_WR1,5** in **F02 - FZD** has:

| Quantity | Evidence supplied |
| --- | --- |
| Current recorded tag stock | 200 Nos |
| Already reserved in ERP-linked tag trace | 100 Nos |
| Unreserved tag stock | 100 Nos |
| Older unused Material Run claim | KMD-2026-00040, MFG-WO-07215, Open, remaining 100 Nos, no trace |
| Current Work Order use | KMD-2026-00041 and 00042, MFG-WO-07216, 50 Nos each, Used, remaining zero |
| Current draft | MAT-STE-12361, Material Consumption for Manufacture, Cycle KCY-2026-00249 |
| Current trace | MTR-2026-00038, Draft, two Reserved input lines of 50 Nos |
| Reservation evidence | HUL-2026-00631 and HUL-2026-00632 |

Both current draws originated on runtime Cycle **KCY-2026-00250**, correctly
attached to this Work Order's owner Cycle **KCY-2026-00249**.

The hold guard previously compared each 50-unit stock reduction against
`100 unreserved − 100 older hold = 0`. It overlooked that submission releases
the same line's existing reservation. Current stock and reserved quantity both
fall by 50; the other 100 units remain untouched.

`material_run_holds.assert_movement` now charges only net unreserved demand:

`max(0, −source quantity delta + min(0, reservation delta), reservation delta)`.

New reservations, unreserved consumption, splits, adjustments and warehouse
movements retain their hold checks. Native balance math still rejects negative
stock or releasing more than is reserved. Trace ownership, Company, Item, Batch,
warehouse and posting permissions remain enforced by the existing caller.

## Resume the existing Work Order after owner deployment

1. Refresh the browser and scan the existing Production Card for
   **MFG-WO-07216 / KCY-2026-00249**.
2. Under **Production Material Trace**, open the existing
   **MAT-STE-12361** using **Scan Material Tags**. Verify **MTR-2026-00038**
   still has its two original Reserved 50-Nos input lines on tag **103-20**.
   These are already allocated; retain them.
3. Use the existing **Submit Materials** scanner command or **Submit ERP Entry**
   button for **MAT-STE-12361**. Native ERPNext validation still decides whether
   the completed Job Card/Work Order is ready for posting. This fix creates no
   replacement draft or additional material scan.
4. Verify native `Stock Entry.docstatus = 1`, trace **Confirmed**, and both
   **KMD-2026-00041/00042** **Bound to ERP**. With no other stock activity,
   tag stock becomes **100**, ERP-reserved quantity **0**, unreserved **100**.
   **KMD-2026-00040** still holds the other **100**, so free quantity remains **0**.
5. Prepare the normal final **Manufacture** receipt. Inspect its actual inputs:
   the already-posted **100 Nos PLS_WR1,5** must be excluded. Existing actual-use
   reconciliation validates the submitted consumption and exact trace lines;
   it does not consume the same 100 again. Other genuinely pending inputs and
   finished-output/QC requirements retain their normal workflow.
6. Record the submitted consumption and final Manufacture IDs, HUT ledgers,
   quantities and deployed revision as native acceptance evidence.

MFG-WO-07215's unused claim is a separate decision. If that run is abandoned,
an authorized Supervisor can select its exact Material Run under **Recover
Material Run → Release unused**, verify the physical quantity and enter a
reason. The established controlled action releases unused claims and retains
the draw history. This patch does not assume cancellation or clear that claim.

## Source and destination scan display

The existing Certification Start, Complete and Report Progress dialogs now show
**Stock Balance and Linked Transactions**. The same information appears inline
in **Kanban Logistics** when inspecting a Stock Tag or reusable bin.

| Display figure | Meaning |
| --- | --- |
| Posted tag stock | Current quantity on that exact Handling Unit's posted/audited tag ledger; not a total ERP warehouse balance |
| Reserved tag quantity | Handling Unit ledger reservations, including ERP-linked trace allocations and other operational claims; not an ERPNext Stock Reservation Entry |
| Material Run hold | Unused floor claims plus used quantities not yet adopted into a trace; adopted used quantities are not counted twice |
| Free after quantity holds | Unreserved tag stock minus those floor claims; pending output or recorded blocked lifecycle/quality state forces zero |
| Unposted production declaration | Whole exact declared bundle, even when certification claims only part of it |
| Claimed for certification | Active non-released input claims against that exact pending declaration |
| Pending certified output | Recorded output additions still waiting for settlement; never added to posted stock |

Missing or restricted numbers show **Unavailable**. Zero remains a real zero.
Quality, certificate validity, expiry, source eligibility and final posting
checks still apply independently of the quantity figures.

Linked records include permitted declaration/WO, Material Run/Draw and trace
references; certification input/output/Run states; native Manufacture/Repack
reference and Draft/Submitted/Cancelled state; and tag ledger quantity and
reservation changes. A destination's Run inputs show their original source
identity, claim and current source balance. These are labelled **Run input**
provenance, not a claim that every Run input was allocated wholly to one output
group. The immutable progress allocations remain authoritative.

Certification source refresh uses the exact `CFG Certificate Input.name`, its
original/bound HUT or exact declaration. It does not follow an old bin scan to
a newer fill. An ordinary Logistics bin scan shows only current Loaded contents
and any active declaration for that physical identity. Empty bins do not borrow
previous fills. Rescan for a fresh read after posting or movement.

Additional reads run without changing the scan target, quantities, Card/run
status, confirmation token, stored progress or focus. Existing scanner commands,
short CMD identifiers, additive numbers, Confirm/Cancel, camera entry and touch
controls retain their handlers. Late replies after a newer scan, operator/Cycle
switch or closed/replaced dialog are ignored. A read failure stays inline and
does not block the normal validated action.

## Permissions, privacy and limits

`cfg_kanban.services.stock_activity.inspect_certificate_scan` is a read-only
endpoint. It requires the existing operator session and Certificate Run's
Company, operation/workstation scope. It rejects another Run's input claim and
another Company/Item. It never calls Start, reserve, bind, reconcile or post.

The provider reuses `stock_certificate_view.Reader` and effective DocType/field
permissions. Native and current enabled Company-scoped mirror roles work.
Operation/workstation-scoped mirrors apply only from the verified Certificate
Run context; a general Logistics lookup does not acquire that scope.
Operational hold totals are part of permitted stock availability. Individual
Draw/WO details still require Material Draw Read. Restricted records are omitted
with a notice. No direct ERP permissions are granted.

Returned fields exclude rates, costs, private finish authorization, operator
session/credentials, evidence files and media URLs. ERP document bodies are not
returned. At most 20 current contained identities, 20 recent records per record
category and 20 source claims per referenced Run are displayed; dialogs show a
compact selection of linked records. Quantity totals read at most 1,000 relevant
claims per category. Above that ceiling totals remain unavailable and a limit
notice is shown. History truncation is explicit. These are read-only snapshots,
not cached cross-employee inventory or a second stock accounting system.

## Acceptance

Local tests reproduce the old 103-20 error and exercise the real ledger writer,
hold guard and balance math: both 50-unit lines post once under repeated keys,
the older 100-unit hold survives, unrelated reservation fails, an excessive
reservation release fails, and final Manufacture excludes the posted 100.

Display tests cover pending/posted separation, exact native references, current
bin fills, source balances, Company/field/mirror scope, private-field exclusion,
original input identity and late-response protection. Existing scanner, CMD,
progress retry and operator-session suites are also run.

Local validation: **769 selected Python tests** and **105 Node UI/session cases**
passed, including 9 new reserved-posting scenarios, 16 stock-activity scenarios
and 11 scan-display/late-response scenarios. Changed Python/JavaScript syntax
was checked. The unrelated existing schema assertion
`test_supervisor_action_centre_exposes_visual_approval_queue` is excluded from
the selected Python runner; this does not report the whole repository suite or
native Frappe-only suites as passed.

Native ERPNext submission, actual live stock/SLE/WO effects, MariaDB interleaving,
device layout and scanner-only kiosk acceptance remain pending. Record the
deployed revision and results; local doubles do not constitute site acceptance.
The repository's remaining [Package L1 transfer gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md)
also remains open before any production go-live recommendation.
