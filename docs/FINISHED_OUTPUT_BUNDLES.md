# Finished-output bundles: combine, split and top up

Working base: `08c041e` (supervisor-controlled short close). This update changes the existing station **Bundle / Tag Finished Output — Pending ERP** workflow. It does not deploy or modify live records.

## Floor behavior

A physical bundle can contain compatible quantities from several final-operation progress reports. A progress report can supply several physical bundles. The quantity entered is **the amount being added now**, not the existing bin balance or the full available total.

Example:

- A bin already has 25 declared, unposted pieces from this WO.
- Two further tranches have 50 and 25 pieces available.
- Add 75 to the same bin: it now has **100 pending ERP**, with all three source allocations retained.
- Alternatively, take **45** from the available 50-piece tranche into another bin. The remaining **5 + 25 = 30** remain available for the next bundle.

This reserves already reported good output. It does not report production again, create stock, submit Manufacture or close Job Cards. Earlier partial Manufacture remains a separate package; the existing native posting, material settlement and Job Card completion rules remain unchanged.

## Setup

Keep the existing configuration:

1. Production Master: **Enable Station Output Declarations** (`enable_station_output_declarations`) and the existing packing workstation configuration.
2. Workstation Queue Card: correct Company and Workstation.
3. Effective Item trace policy: production-output tags enabled and **Allow ERP Quantity Across Multiple Tags** (`allow_partial_tag_quantity`) enabled.
4. For provisional certification input, enable `enable_certification_output_handoff` on the Production Master.
5. For inherited tag fields/expiry, retain the released Cycle's existing **Finished Stock Tag** certificate bindings and real Material Run evidence.
6. A reusable bin must already have role **Production Output Container**, an active/released identity and the correct Company/output Warehouse.

No new ERP manager role or User Permission is granted. Existing server-side operator, operation, workstation, Company, supervisor posting and native ERP rights still apply.

The owner must migrate, build, clear cache and restart to install `CFG Kanban Output Declaration.bundle_increments_json` and `CFG Kanban Production Output Claim.physical_container`. There is no new dependency or separate dashboard engine. Existing saved single-progress declarations remain readable and usable.

## Scanner and touch procedure

1. Open the station's Bundle / Tag action, or scan `CFG:CMD:PACK_FINISHED_OUTPUT`.
2. Scan the Workstation Queue Card. If several Work Orders are available, select the exact numbered WO with `CFG:SELECT:1` … `CFG:SELECT:10`.
3. Enter the quantity that fits the destination now, or scan `CFG:QTY:GOOD:45`. Repeated `CFG:QTY:GOOD:+1` scans add one each and clear any previously reviewed source plan.
4. Scan the destination's unused main tag or permanent bin QR. Existing pending bundles show the already-declared quantity and proposed new total. ERP-backed destinations show the existing ERP quantity; that quantity does not change on declaration.
5. For a Batch-controlled Item, scan `CFG:CMD:OUTPUT_BATCH` and its exact planned/existing Batch. Do not enter a Batch for a non-Batch Item.
6. With several source reports, the default is **Combine Compatible Tranches**, oldest first within the selected compatible group. Scan `CFG:CMD:OUTPUT_REVIEW` or press **Review Bundle Sources**. The first Confirm also performs this review.
7. If several expiry/shared-value groups can supply the quantity, choose an explicit numbered group. The system does not silently pick a different expiry group or combine conflicting shared values.
8. Review the exact report IDs, Material Run IDs, quantities and remaining compatible balance. Confirm again to record the bundle. If any selected source was used elsewhere, reduced, cancelled or changed, the server rejects the stale selection.
9. Reopen for the next physical bundle. Its source availability reflects the partial quantities already used. Rescan a compatible same-WO bin to add more, rather than opening an unnecessary new bin.

**One exact report instead:** use `CFG:CMD:OUTPUT_PROGRESS`, choose its numbered report and enter only the quantity available on that report. `CFG:CMD:OUTPUT_COMBINE` switches back to combining compatible tranches. These controls have equivalent touch buttons. Quantity scans also update the visible quantity field.

| Command | Behavior |
|---|---|
| `CFG:CMD:OUTPUT_COMBINE` | Use compatible tranches; review exact allocations before writing |
| `CFG:CMD:OUTPUT_REVIEW` | Review sources and partial remainder |
| `CFG:CMD:OUTPUT_PROGRESS` | Choose a single exact report |
| `CFG:CMD:OUTPUT_TAG`, `OUTPUT_BIN`, `OUTPUT_STATION` | Arm the next physical identity scan |
| `CFG:CMD:OUTPUT_BATCH`, `OUTPUT_REASON` | Arm Batch or notes |
| `CFG:QTY:GOOD:n`, `CFG:QTY:GOOD:+n` | Set or add to the amount being bundled now |
| `CFG:CMD:CONFIRM` | Review, then record; retries keep the original payload |
| `CFG:CMD:CANCEL` | Exit safely; retain unacknowledged requests |

The new commands are in the printable scanner catalogue and Scanner Help. Physical identities remain their existing labels. Modal refresh/focus safeguards are retained.

## Two kinds of bin top-up

### Pending output, not yet posted

A same-WO pending bin/tag can receive further compatible reported quantities while its declaration is **Declared**, unbound and unclaimed. It stays one physical declaration/receipt line. Its system-maintained total grows; the original and appended increments remain in `bundle_increments_json` and immutable Kanban Events with actor, session, timestamp, request fingerprint and exact source quantities.

The original scalar `source_progress` is now labelled **First / Legacy Source Progress**. It is an index for compatibility; the complete source list is in the bundle increments and the sealed inherited-field snapshot. Every source is checked at native posting and provisional certification binding, not just the first report.

A declaration already **Bound to Draft** cannot grow. Finish or recover that existing Draft first. A declaration with active provisional certification claims cannot grow either; finish/cancel the claims through their controlled workflow. This protects the physical quantity/evidence already selected by certification.

Cancelling an unposted combined bundle cancels the entire physical declaration and returns its allocations to availability. Remove/reconcile its unposted physical contents before cancellation; cancellation does not reverse ERP stock. A supervisor is required if the current operator is not its sole contributor, or if it is bound to a Draft. Audit history is retained.

### Existing ERP-backed fill

A filled Production Output Container can receive additional output from its **exact original WO** when Company, Item, Stock UOM, Warehouse, Batch, resulting Certificate Set, expiry and shared inherited fields remain compatible. The exact existing content/membership is locked and rechecked. Its internal fill HUT or existing loaded main tag is retained; the permanent QR is not reactivated and a second fill is not created.

A normal Production Output Claim holds the existing fill until Manufacture submits. Only submitted ERP feedback adds the declared increment through the quantity ledger. Reversal removes only that increment and keeps earlier stock loaded; the original receipt cannot be reversed through a later pending/posted top-up.

Held, reserved, expired, mixed/moved, serial-controlled, dispatch/delivery-committed or operation-hopper contents are not eligible. The same WO alone is insufficient if their shared fields or expiry differ. No fake capacity is calculated: staff enter the real quantity that fits; this package does not introduce a Production Output Container capacity model.

## Traceability and settlement

- Source budgets count every allocation across active and posted declarations; cancelled/voided declarations release their source budgets.
- A partial allocation leaves the precise remainder on its original progress report.
- Multiple reports share a physical tag only when shared certificate values/expiry agree. Per-report values remain separate evidence, never invented serial ranges.
- Inherited snapshots retain all report/Material Run/proof references. Corrections to a non-first source are blocked while a declaration depends on it.
- A multi-report pending bundle can be selected by the existing shared Certification Card. It remains Pending ERP until the exact native Manufacture activates its source HUT; source reductions/revocation cannot be satisfied from another tag or Batch.
- Idempotent action events protect appended increments as well as first declarations. A duplicate acknowledgement returns the original added amount, not the later cumulative total. Changed retry payloads are refused.

## Acceptance status

See [TEST_FINISHED_OUTPUT_BUNDLES.md](TEST_FINISHED_OUTPUT_BUNDLES.md). Offline control-flow tests are not native MariaDB/valuation or scanner acceptance. No live records were changed. The separate [Package L1 transfer gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) remains partially tested and must be completed before declaring production go-live.
