# Incremental Production Output — Setup and Acceptance

Prepared from base revision `855dcb5` for the production top-up extension.
Record the actual deployed revision and outcomes below. Offline tests do not
establish native ERP/MariaDB or device acceptance.

## Setup

1. Deploy with the owner's normal migrate, build, clear-cache and **restart**
   sequence, then reload the Operator page. A restart is required so submission
   workers load the same code as the page.
2. Use the existing Production Master, Work Order, Process Cards and Workstation
   Queue Card. Enable `enable_station_output_declarations` and, where already
   used, `enable_certification_output_handoff`. Keep the current Operation,
   Company, workstation, permission and supervisor setup.
3. The Item must permit physical production-output tags and partial tag quantities
   in its existing trace policy. This extension starts with non-serial Items.
4. Prepare an existing **Active / Released Main Stock Tag** with positive eligible
   stock and no reservations. Match Item, Stock UOM, Company, receipt warehouse,
   exact Batch, expiry and production result Certificate Set. Known Customer
   Make-to-Order stock must retain its original Work Order; different customer
   orders require separate tags. A Certificate Type
   with **Block Merge** still requires a separate tag. An ordinary un-certified
   production output cannot be appended to independently certified stock.
5. For Batch-controlled Items use the existing tag's exact Batch, not a new or
   auto-generated Batch. Different expiry requires a separate tag. Scan the main
   stock tag directly; do not scan a child, virtual fill or reusable-bin QR as the
   top-up destination. Keep its existing location/container unchanged.

No new operational Card or operator role is required. Claims are internal audit
records with controlled writes, not an independent stock account. Ordinary ERP
DocType permissions and all current production/QC gates remain in effect.

## Test 1 — Existing 40 Nos plus two five-piece reports

Use a test Item with Stock UOM **Nos**, an existing eligible tag **OUT-A** holding
40 Nos from an earlier compatible receipt, and a new Kanban Work Order for 10 Nos.

1. Report 5 Good through the existing final Process Card/Material Run.
2. Open **Bundle / Tag Finished Output**. Scan the Workstation Queue Card; choose
   the exact Work Order if several are listed. Set Good Quantity to 5, scan OUT-A,
   then Confirm. Where handoff is enabled choose the exact Production Progress.
3. Repeat final production reporting for another 5 Good, then launch another
   Bundle / Tag declaration for OUT-A with quantity 5. Do not retry an acknowledged
   report to create the second increment: it is a separate report/confirmation.
4. Check two `CFG Kanban Output Declaration` IDs, each quantity 5 and each actor
   recorded. Both must link through `production_output_claim` to one
   `CFG Kanban Production Output Claim` with `qty_before = 40`.
5. OUT-A's ERP-confirmed quantity must remain **40**. No Stock Entry or new tag is
   created by declaration. Its operator dialog should identify the existing tag
   and pending hold. For a Batch-controlled Item confirm the prefilled Batch.
6. Attempt certification or a Kanban reservation/move for OUT-A: reject while
   these additions are pending. Use separate new tags if early certification is
   needed before Manufacture.
7. Complete all existing receipt prerequisites. Supervisor **Prepare Receipt**
   adopts the two declarations into two separate output trace lines on one
   Manufacture receipt. Each must name its exact `output_declaration`; the ERP
   output is **10**, not 50. A Draft alone must not alter OUT-A.
8. Submit through the authorized existing interface. Confirm that authoritative
   ERP finished stock increased by 10 and OUT-A is now **50**. Its original tag,
   origin, earlier Work Order, Batch and expiry must be retained. Each new ledger
   increment references this Manufacture and trace/declaration history.
9. Reopen/refresh and retry acknowledged feedback. OUT-A must remain 50, with two
   ledger additions and no second activation. The claim becomes **ERP Posted**
   and releases its active key. Certification can now use the settled stock.

This extension does not add a partial-Manufacture bypass. For a larger WO, record
all legitimate bundles and retain its existing Job Card, QC, receipt and closure
rules. Example: a 1,000-piece receipt can place 10 onto OUT-A and 990 onto separate
new tags; the receipt remains 1,000, and OUT-A becomes 50. It does not manufacture
50 for that tag or close the WO merely because a bundle was declared.

## Test 2 — Identity, quantity and direct-request protections

- Reject wrong Item/UOM/Company/warehouse/Batch/result Set or expiry, held/inactive/
  empty/reserved/isolated/virtual/child/serial identities, and expired or undercovered
  earlier certificate evidence. Preserve the old quantity and no new declaration.
- Reject quantity above the authoritative reported-good amount still undeclared.
  BOM target or Work Order balance alone must not justify a physical increment.
- A topped-up tag cannot be paired with a new output bin. Keep its location and
  container membership; changed membership/identity is rejected at submission.
- Tamper with a saved receipt/trace quantity, output row, Batch, certificate Set,
  declaration reference, or remove/duplicate a micro-line. Native submission must
  reject it. No top-up may activate from a Draft or unrelated Repack.
- Directly staging an active tag without its exact bound station declaration is
  refused. A terminal cannot invent claims using forged document flags.

## Test 3 — Retries and concurrent supervisors

1. Lose the declaration response after commit. Reopen and retry the retained
   action: same ID/token/quantity, one declaration. Double Confirm also creates one.
2. Retry receipt adoption after a lost acknowledgement. It must return the exact
   existing pending line, including when the output row is already fully staged.
3. Have two supervisors declare for the same active tag and same Work Order at
   once. Legitimate separate reports may both succeed only within the locked
   reported-good budget. They share one claim and keep separate declarations.
4. Have two different Work Orders target OUT-A concurrently. One may claim it;
   the other must receive a conflict. No shared identity or stock duplication.
5. Attempt the same tag as a Certificate output during its production hold, and
   as a production output during a Certificate hold. Both cross-workflow claims
   must be refused. Native submission/feedback retries never add stock twice.

## Test 4 — Cancellation and reversal

1. Before posting, physically remove one mistaken five-piece increment and cancel
   only its declaration with a reason. The other declaration and hold must remain.
2. Cancel the final pending increment after removing it physically. The old 40
   remains intact and the claim becomes **Cancelled**. No history is deleted.
3. For a bound Draft, keep the ERP receipt quantity equal to the remaining active
   declarations or cancel them all and discard/rebuild the Draft using existing
   controls. Do not force-delete a Draft with bound declarations.
4. On a freshly posted, untouched top-up, use authorized native receipt
   cancellation. Only its new 10 is reversed: OUT-A returns to 40 and remains
   Active. The declarations become **Voided** and the claim **Reversed**.
5. Earlier certificates remain active; only issuance from the cancelled receipt
   is revoked. This must include Issue and Retain rules and earlier receipts under
   the same production Cycle.
6. If a tag moved, was reserved, consumed, or has later ledger activity, reject
   reversal until dependent work is reconciled. An older originating receipt
   cannot be cancelled while pending/posted top-ups still depend on it.

## Scanner and existing-workflow regression

Use existing labels: `CFG:CMD:PACK_FINISHED_OUTPUT`, `CFG:CMD:OUTPUT_STATION`,
`CFG:CMD:OUTPUT_TAG`, `CFG:CMD:OUTPUT_BATCH`, `CFG:QTY:GOOD:5`, numbered
`CFG:SELECT:1`–`CFG:SELECT:10`, Confirm and Cancel. `OUTPUT_PROGRESS` selects exact
Progress where configured. Printed physical tag labels remain unchanged. Touch
uses the same dialog and API; there is no separate top-up Card.

Verify kiosk/full-screen scanner-only success, wrong-Batch rejection and recovery,
cancellation, repeated reports, lost acknowledgement, user switching and focus
restoration. Recheck unused new tags, empty output bins, station budgets, Job Card
completion, actual material settlement, source-specific early certification on
separate tags, certified production gates and normal receipt cancellation.

## Offline validation

410 Python checks and 100 JavaScript scanner/retry checks passed for the prepared
change. Coverage includes unchanged production/certification paths, same-tag
increments, conflicts, budgets, delayed ERP posting, exact Batch proof, retries,
partial cancellation, stock/certificate reversal and stale-metadata rejection.
The original unused-tag rejection was reproduced against the base service.
These runs use simulated ERP/auth/storage boundaries; the actual site, native
controllers, MariaDB contention and scanner/tablet checks remain pending below.

## Acceptance record

| Check | Status | Deployed revision / evidence |
| --- | --- | --- |
| 40 + 5 + 5 = 50 only after submitted Manufacture | Pending live test | |
| Separate report actors/progress/declaration IDs | Pending live test | |
| Held tag and post-settlement certification | Pending live test | |
| Quantity/identity/Batch/expiry/certificate rejections | Pending live test | |
| Same-WO budget and cross-WO claim concurrency | Pending MariaDB test | |
| Lost response/adoption/feedback retries | Pending live test | |
| One-report cancellation and increment-only reversal | Pending live test | |
| Exact Issue/Retain certificate revocation | Pending live test | |
| Existing unused-tag, bin, QC and WO workflows | Pending live test | |
| Scanner-only and touch/device acceptance | Pending device test | |

Before a production go-live recommendation, complete the independent
[Package L1 Transfer acceptance gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md), which
remains only partially accepted. This extension does not close that gate.
