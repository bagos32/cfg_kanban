# Reject-aware completion — acceptance record

Status: implementation and local tests prepared; native dev/device acceptance pending.
No live Work Order, Job Card, progress, stock, permissions or server changes were performed.

## Local checks

- Focused Python tests include the exact `KPR-00229` / `00230` / `00231` amounts; unchanged 100
  targets; recorded vs inferred loss; ownership/Company/native permission failures; native
  completion and auto-submission; net-to-gross mapping; prior loss-free partial receipt; duplicate
  or altered loss refusal; posted headers/actual stock rows/WO balance; immutable source evidence;
  and material, QC, hopper, related-operation and demand closure gates.
- Existing unproduced short close, material-receipt actuals/double-consumption, runtime closure,
  incremental loose WIP, output top-ups and certificate pre-use checks remain regression gates.
- Node checks cover the new printable/global `COMPLETE_JOB_CARD` route, explicit execution choice,
  completion permission, source verification, good-vs-gross display and focus on rejection.
- Headless Chrome kiosk uses actual production completion/receipt functions with synthetic
  localhost controls/server responses. It checks one-target completion, numbered Select/Confirm,
  Cancel, missing permission/unverified evidence, native rejection focus, net-99 receipt and safe
  receipt cancellation. This is not a native Bench or physical-scanner test.
- Unmodified ERPNext 15.65.1 and 15.93.1 source method bodies were executed with lightweight
  Frappe adapters: native Job Card validates 99+1=100, Manufacture maps gross 100/loss 1 to 99 FG,
  and native Work Order status becomes Completed at produced 99/loss 1/target 100. The complete
  native database, valuation/GL, hook ordering and devices still need dev verification.

## Recorded local results

- **341 relevant Python tests passed**, including 28 focused reject-completion tests and the
  existing certificate-binding, expiry, material-use, output-declaration and short-close suites.
- **35 Node test-runner checks passed**. The same run also passed the standalone declaration
  controller's 27 checks and the inherited-finished-field display's 7 checks.
- **7 Chrome kiosk scenarios passed** with synthetic localhost controls/server responses.
- Native source-method adapters passed for **ERPNext 15.65.1 and 15.93.1**.
- The wider schema suite has two pre-existing failures, reproduced on the unchanged checkout:
  `test_material_genealogy_explorer_is_read_only_and_printable` and
  `test_supervisor_action_centre_exposes_visual_approval_queue`. Neither concerns a changed
  schema or this production completion path. They remain unresolved rather than being counted
  as passing.
- Legacy isolated receipt tests now provide the new no-loss helper dependency. The inherited
  output UI fixture was refreshed to the already-existing source-group preview protocol;
  bundling runtime behaviour was not changed by that fixture update.

## Native dev acceptance

| Test | Expected | Dev result |
|---|---|---|
| New 100-piece example, genuine 99 good / 1 reject | Submitted JC 99/1; targets 100 unchanged | Pending |
| Exact three-tranche history from reported case | No duplicate progress; same good/reject/processed totals | Pending |
| Only 99 processed, no reject reported | Completion remains blocked; use proper unproduced disposition | Pending |
| Native Company/Submit denial; Company-scoped Employee | Existing permissions apply; no terminal fallback | Pending |
| Before-completion/FG-release QC, crew, material/stock gates | Native and Kanban blockers preserved | Pending |
| At Job Card End actual consumption, then Manufacture | Actual inputs posted once; already posted use excluded | Pending |
| Receipt-timed draws and output declarations | Exact original tags/bins adopted; 99 FG posted and activated | Pending |
| Native header/row/WO check | Gross 100, loss 1, stock row 99; WO produced 99/loss 1/Completed | Pending |
| Double Confirm / lost acknowledgment | No duplicate JC good, loss, input consumption or FG posting | Pending |
| Changed reject/declaration/Batch/expiry/source | Posting refused; original audit retained | Pending |
| Previous loss-free 25-unit receipt | Final 74 good + 1 loss = 75 gross; no second loss | Pending |
| Previously posted loss or inconsistent multi-operation loss | Controlled review; no guessed allocation | Pending |
| Sales-demand shortfall | Existing demand controls block premature Card release | Pending |
| Normal full-good 100 and approved unproduced short close | Existing flows preserved | Pending |
| Kiosk scanner only: complete, choose, receipt, trace, submit, cancel | No mouse/touch; focus retained | Pending |
| Native valuation/GL and scrap disposition | Existing native accounting policy retained | Pending |

Run local focused checks with Python 3.12 and Node:

```bash
python3 -B -m unittest cfg_kanban.tests.test_production_reject_completion cfg_kanban.tests.test_production_short_close cfg_kanban.tests.test_material_run_receipts cfg_kanban.tests.test_runtime_operation_cycle_close cfg_kanban.tests.test_incremental_loose_wip_cycles cfg_kanban.tests.test_production_output_topups cfg_kanban.tests.test_production_certificate_pre_use -q
node --test cfg_kanban/tests/test_production_reject_completion_ui.cjs cfg_kanban/tests/test_progress_coach_ui.cjs cfg_kanban/tests/test_production_short_close_ui.cjs cfg_kanban/tests/test_production_panel_order_ui.cjs
node cfg_kanban/tests/run_reject_completion_browser.mjs
```

Record site, cfg_kanban commit, ERPNext/Frappe versions, operator/Company scope, original/new WO and
JC IDs, all submitted consumption/Manufacture IDs, 99-unit HUT/stock evidence, Before Cycle Close
results, scanner model and every accepted exception here before declaring native acceptance.
