# PPHU-01–05 setup and acceptance record

Status: implementation prepared; **live acceptance not yet run**. Baseline: `74a415a`. Record the deployed implementation revision below. Use an isolated ERPNext test site with genuine permissions and stock.

Setup and exact fieldnames: [PPHU_CERTIFICATE_DATA_BINDING.md](PPHU_CERTIFICATE_DATA_BINDING.md). Original request: [handover](PPHU_CERTIFICATE_DATA_BINDING_HANDOVER.md).

## Test fixture

| Record | Suggested fixture / actual record to enter |
|---|---|
| Company | One test Company with real source/output warehouses |
| Operator | Active Kanban Employee/profile; normal permitted floor session |
| Supervisor | Separate authorised Employee for configured QC/recovery gates |
| Packaging Item | `PLS_ABC`, Stock UOM Nos, genuine test ERP stock |
| Certificate Type | New approved `PRINT-R002` with required Date `printed_expiry` (`DATE`) and Data `first_output_serial` (`BOUNDARY`); optional Data `printing_lot` (`LOT`) |
| Printing Master/Card | Existing no-BOM Certificate Process; issue PRINT-R002; consolidated mode/shared inputs as needed |
| Production Master/Card | Existing BOM using PLS_ABC, actual Material Run controls and finished Batch-controlled Item |
| Binding | PLS_ABC / PRINT-R002 / printed_expiry → Finished Batch.expiry_date; Automatic + Required |
| Additional trace rule | first_output_serial → Source Trace.source_evidence |
| Finished boundary | Existing Material Run output boundary such as `FG-00001`; distinct from packaging serial `001234` |
| Future date A / B | 2027-06-30 / 2027-07-15, or future dates valid on test day |
| Finished Batch A | Explicit unused Batch ID; another existing Batch with the same values; a conflicting existing Batch |

Save the Production Master before adding mappings. New mappings affect new Cycles; new capture definitions affect new certificate Runs. Preserve existing historical Runs and Cycles.

## Acceptance sequence

| Test | Action and expected result | Actual / evidence |
|---|---|---|
| S01 | Scan `CMD:DATE:2027-06-30CMD:BOUNDARY:001234` into editable certificate progress. Both values populate; serial zeroes survive. | Not run |
| S02 | Repeat with `&&`, reverse segment order and single-field scans. Same typed values; repeated reads create no events. | Not run |
| S03 | Add LOT through approved configuration, not new JS branches. A new Run uses it; an active Run retains its original schema/prefixes. | Not run |
| S04 | Invalid date, duplicate/unknown identifier, empty segment, trailing &&, control characters and oversized payload reject atomically. Earlier staged values remain. | Not run |
| S05 | Use Certificate Data command → numbered field → value, camera scan and touch entry. Confirm/Cancel work; all return to Scanner Ready after errors. | Not run |
| S06 | Physical tag, CFG:QTY, CFG:SELECT and original expiry/serial arm commands still work. A CMD data QR outside an editable certificate context is visibly refused. | Not run |
| S07 | Switch operator/Card or close dialog while validation is pending. Its response cannot change another context. Confirm waits for validation. | Not run |
| S08 | Generate/preview/print the compound data label from approved Type; scan the actual printed label in full-screen kiosk without mouse/touch. | Not run |
| C01 | Report several micro-lots to one output group; identical shared values and different serial boundaries succeed. Each report retains actor, time, quantity and exact source allocations. | Not run |
| C02 | Create another output group in the same Run with date B. Each HUT's evidence contains only its own reports, including the second HUT after settlement. | Not run |
| C03 | A matching existing active tag accepts a top-up. Changed lot/date, wrong Batch/item/UOM/Company, reserved/invalid proof or missing required historical data refuses it. | Not run |
| C04 | Pending digital source: progress may be recorded but output remains pending; no false stock/certificate release. Original Manufacture and authorised Repack are still required. | Not run |
| C05 | Submit Repack through Kanban and native Desk. Required capture and output compatibility are rechecked. A rejected/cancelled transaction cannot expose released evidence. | Not run |
| C06 | Split a valid output tag. Its child resolves correct parent evidence without inventing exact child serial membership. Old legacy printed-data tags have explicitly identified fallback evidence. | Not run |
| B01 | Configure a compatible Batch mapping and eligible custom target. Wrong type, structural field, unapproved custom prefix, unsupported context or non-Batch Item mapping is refused. | Not run |
| B02 | Actually use source A in a Material Run, retaining FG output boundary. Automatic + Required resolves Batch expiry A without selecting optional Use Printed Expiry. | Not run |
| B03 | Merely reserve/scan A but use another source. Only positive actual usage determines values; unused A cannot satisfy the binding. | Not run |
| B04 | Required missing data, wrong revision, revoked/expired proof and cross-Company source block preparation/submission. No stock is posted by scanning or preview. | Not run |
| B05 | Attempt date B inside A's Process Card cohort. Source guard rejects it. Ambiguous mixed Work Order values also block final receipt rather than inventing output allocation. | Not run |
| B06 | New explicit Batch receives proven values through normal native Create permission. Existing same-value Batch succeeds; conflicting or blank values are refused without overwriting it. | Not run |
| B07 | Leave Finished Batch blank with mandatory Batch mapping. Controlled explicit-Batch message; automatic naming is a documented deferred dependency, not a silent fallback. | Not run |
| B08 | Operator Verification mapping requires its separate review/confirmation; Automatic mappings need no such extra action. Required is independent of mode. | Not run |
| B09 | Prepare Draft then revoke/change relevant proof, edit bound Batch or change actual source usage. Both native Desk and Kanban submission reject the inconsistent Draft. | Not run |
| B10 | If a Serial and Batch Bundle is present, it must identify the same bound Batch. ERPNext retains authoritative stock, Batch and quantity checks. | Not run |
| B11 | Replay same progress token, lose response, repeat Confirm and test simultaneous attempts. One intended progress/Manufacture/Repack/certificate/tag activation; controlled retry/recovery, no duplicate stock. | Not run |
| B12 | Trace-only non-Batch finished Item works; source printing boundaries and finished Material Run boundaries remain separate and linked in command evidence. | Not run |
| B13 | Ordinary unconfigured production/certification and pre-existing historical Cycles retain behavior. Pending source settlement, QC, cancellation and supervisor recovery regressions pass. | Not run |
| B14 | Review stock identity, FEFO, split genealogy and transfer snapshots for certified output. Exact output-group data remains attached to the correct source and Batch. | Not run |
| B15 | Wrong Employee/session/Company, unapproved configuration edit, unauthorized capture and unauthorized native ERP insertion/submission are denied. No native role or User Permission is auto-granted. | Not run |

For each row record: deployed Git revision, Employee/profile, Card/Cycle/WO, certificate Run/group/progress, source/output HUT, quantities/UOM/Batch/set, native Stock Entry, final Batch values and command ID. Retain screenshots and normal audit evidence; do not publish tokens, credentials or private media URLs.

## Automated verification record

The implementation includes executable pure protocol/typed validation and scoped binding tests, exact group evidence regression coverage, dialog/scanner behavioral tests and existing certificate/material-run/stock-genealogy regressions. Enter final counts and environment after the implementation checks finish.

| Check | Result |
|---|---|
| Focused Python regressions | 446 passed: certificate/production/material-run/expiry/genealogy/scanner/output-declaration tests plus native submission hook contract |
| Scanner/dialog JS behavior | 9 focused Node suites passed, including 9 new certificate-data behaviors, shared input/retry, pre-use, receipt and recovery coverage |
| Syntax / metadata / whitespace | Python AST, changed JS syntax and DocType JSON field/order consistency passed; final worktree `git diff --check` passed |
| Live ERP stock, permissions, DB concurrency and bundle checks | Not run |
| iPhone/Android camera and physical wedge/kiosk/printed-label checks | Not run |

Unrelated broad-suite failures must be recorded separately, with baseline comparison; do not represent an offline suite as live ERP acceptance. Before production-mode acceptance, also complete [Package L1](TEST_PACKAGE_L1_TRANSFER_KANBAN.md), which remains partially tested.

## Deployment ownership

The owner commits, pushes, pulls, migrates, builds, clears cache and restarts according to AGENTS.md. No data-backfill migration is provided or executed: historical schemas and evidence are not fabricated. A normal owner-run migrate installs the two child DocTypes and added fields; a normal build publishes the UI changes.

Broad discovery was also attempted: 3,698 tests, 4 failures, 34 errors and 92 skips before the final focused additions. An unchanged-baseline comparison reproduced the stock-reconciliation/Frappe-fixture errors, credit-note setup errors and stale credit/Supervisor/vehicle/schema expectations. One staging-only error was a missing root project metadata file, subsequently copied for validation; the logistics test import requires an installed Frappe environment. The native hook expectation was updated to include the additional Repack validators. The full unrelated suite is not represented as green. These results do not establish live ERP, DB concurrency or scanner acceptance.
