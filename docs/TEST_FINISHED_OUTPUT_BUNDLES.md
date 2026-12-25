# Acceptance: grouped finished-output bundles and bin top-ups

Status: local automated checks completed; **native site, transaction/concurrency, valuation and physical scanner acceptance not run**. Record the deployed commit, ERPNext/Frappe versions, Company, WO, source Progress/Material Run IDs, declarations, bins/HUTs, Stock Entries, certificate claims and Kanban Event IDs below. No live records were altered during development.

## Main example

Use a fresh explicitly authorized WO or review an existing one without modifying its history automatically. Enable the existing station-output configuration described in [the operating guide](FINISHED_OUTPUT_BUNDLES.md).

1. Report good final-operation tranches of 25, 50 and 25, with immutable Material Runs. Use compatible Batch/shared fields and expiry.
2. Declare the first 25 into a permanent production bin and leave it unposted. Confirm native stock stays unchanged.
3. Enter 75, rescan that same bin, review the 50 + 25 plan and Confirm. Expect one physical declaration totaling 100, three source allocations and separate actor/time/idempotency audit increments. No unnecessary second bin, new HUT or ERP posting.
4. Repeat the added-75 confirmation after a lost response: expect the same result and no duplicate increment. Retry the original added-25 token: its acknowledgement must still say 25 added, while the current bundle total is 100.
5. Complete native prerequisites and adopt the bundle into the existing Manufacture path. Expect one output trace line/one current fill of 100, all source provenance and the shared expiry after submission. Retry feedback: no extra stock/HUT/proof.

## Partial quantity and compatibility

- With 50 + 25 available, bundle **45** into a bin. Expect **5 + 25 = 30** left. Bundle the remaining 30 into another bin; no source may be counted twice.
- Test several Job Cards for the same final operation. Without a dedicated shared packing station, a station must not consume another workstation's source progress. With the configured dedicated station, its approved source jobs may be combined.
- Different shared expiries/field values must form separate groups. When more than one group can supply the requested amount, require an explicit numbered group choice. Refuse a quantity that would require incompatible groups to be mixed.
- Per-report serial/boundary text, including leading zeros, remains distinct report evidence. Do not turn it into a fabricated contiguous FG serial range.
- Cancel or reduce a non-first source report after declaration: native posting/provisional binding must reject it. Attempt correcting a non-first consumed source while its declaration is active: refuse through controlled recovery.
- Test zero, negative, NaN/infinite, over-budget and non-whole quantities for whole-number Stock UOMs, duplicate source IDs and a source from another WO/final-operation row.

## Existing ERP-backed bin

1. Use a bin already holding eligible, released stock from the same still-open WO, e.g. 40 units. Preserve its HUT and membership IDs.
2. Declare another 5. Native stock/tag quantity must stay 40 while pending; show the hold and reject certification/movement of that held fill.
3. Submit the exact Manufacture increment. Expect quantity 45 on the **same** current fill, unchanged permanent QR and membership, and no attempted tag reactivation.
4. Cancel that increment through permitted native recovery when no dependent work exists. Expect 40 remaining, same fill/membership still Loaded, and only the increment's proof references reversed. The original stock receipt remains protected while later claims exist.
5. Repeat with a Batch-controlled Item: prefill the exact existing Batch and reject another Batch. Repeat with no-Batch inherited expiry.
6. Test different WO, Item, Company, Warehouse, UOM, expiry/shared fields, quality hold, positive reservation, expired proof, serial tracking, another occupancy, open manifest/delivery and operation-hopper use. Refuse incompatible top-ups without adding quantity.

## Pending-bin protection, concurrency and authority

- A pending bundle already bound to a Manufacture Draft cannot be appended to; its Draft is not silently resized.
- An active provisional-certification claim blocks pending-bundle growth. Cancellation/recovery preserves that claim's exact evidence.
- Two operators compete for the last available source quantity: one cannot over-allocate the other. Test on real independent database connections.
- Same request delivered twice/concurrently: one increment/event only. Reusing an action token with changed data or on another WO is refused.
- Other Company's/unauthorized workstation/operator attempts are refused, including direct API calls. Direct ERP forms retain their existing permissions.
- Supervisor cancellation is required for a bundle with contributors other than the signed-in operator. The immutable increment log remains after cancellation.
- Verify ordinary single-progress, no-handoff, no-inheritance, new unused tag, empty bin, active main-tag top-up, cancellation and supervisor short-close flows.

## Scanner and touch

Run in full-screen/kiosk mode using only a keyboard-wedge scanner: station, explicit WO choice, Good Quantity, destination bin/tag, planned Batch where required, Review/Confirm, numbered compatible-group selection, final Confirm and safe Cancel. Verify repeated `+1` scans, immediate input clearing, source-plan invalidation after edits, focus after errors and deferred background refresh. Repeat through touch controls; scanner-entered quantities must match the visible quantity field.

Simulate a lost declaration response, close/reopen, and retry. Its exact source allocation, quantity, destination, Batch and action token must be retained. Switch operators during a pending response: the new identity cannot claim or change it.

The Package L1 transfer acceptance gate remains open: [TEST_PACKAGE_L1_TRANSFER_KANBAN.md](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).

## Site results

| Check | Evidence / pass/fail |
|---|---|
| Deployed revision and versions | Pending |
| 25 + 50 + 25 in one pending bin | Pending |
| 45 then 5 + 25 partial allocation | Pending |
| ERP-backed same-fill top-up/reversal | Pending |
| Exact multi-report inherited fields and certification binding | Pending |
| Native ledger/valuation and rollback | Pending |
| Concurrent allocation/idempotency | Pending |
| Permissions and rejected cases | Pending |
| Kiosk scanner / touch | Pending |
