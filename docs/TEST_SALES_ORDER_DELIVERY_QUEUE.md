# Sales Order Delivery Queue — development verification

Date: 3 December 2026. Live ERPNext migration, native SQL join/child permission
execution and physical TV acceptance: **Not run**.

## Offline scope

The new provider is exercised with fixture records and native-permission contracts.
Frappe's version-pinned delegated query tests still cover Guest field stripping,
Read-only rights, Company scope and field rejections. Required native fields/status
names were checked against official ERPNext **v15.65.1** SO/SO Item/Work Order/Batch/
Stock Reservation Entry metadata, with existing CFG custom relationships inspected.
This does not constitute a full Bench/site install.

Cases cover:

- SO-item dates ahead of header date; due bands/horizon; partial and fully delivered
  quantities; non-positive lines; draft/closed/cancelled/hold/DN-skipped/drop-ship
  exclusions; customer filtering and explicit fallback dates.
- Allowlisted column/order/weight validation, source/row limits and warnings,
  profile/reader/site-date cache boundaries and warm permission removal.
- Exact MTO links, stock/order UOM conversion, in-process versus posted quantities,
  shared replenishment exclusion and duplicate native+CFG WO reference deduplication.
- Ready allocations versus unallocated hints; released audit exclusion; partial
  delivery, pending quantities and held refusals; review/picking exclusion; repeated
  SKU ambiguity; on-hold orders; tag QC/expiry and disabled/expired Batch exclusion.
- Unknown supply for hidden reservations, restricted inventory reads, batch/serial
  unallocated availability or ERP/tag/commitment mismatch. No guessed zero or duplicate
  stock action is substituted for missing evidence.
- The Desk API and paired TV receive the **same provider output**, with no workstation
  requirement and no production/stock/reorder action. Normal reads create no ERP
  documents or reservation changes.
- Shared renderer page identity coverage, read-only/escaped text, weighted widths,
  prominent MTO/allocated supply and smaller unallocated hints; responsive pagination.
- Compiled-browser tests retain pairing/CSRF/revocation/stale/error/hidden recovery
  and add the Sales provider, page rotation covering every source line and permission
  loss clearing customer content. Test screens use fictitious orders only.

## Recorded local results

- **183 Python tests passed** across the new provider and relevant display, native
  permission-contract, schema, logistics and production-queue regressions.
- **16 Node UI tests passed** (11 existing Display Manager + 5 shared queue renderer).
- **Chrome: 16 functional checks passed**, plus six unclipped layout checks for
  Production and Sales at 1920×1080, 3840×2160 and 1080×1920.
- **Firefox: 16 functional checks passed** using the compiled fixture.
- Native Frappe-compatible PostCSS/Sass builds passed for both Desk and network
  styles in LTR and RTL. The Desk queue JavaScript entry also bundled successfully.
- Portrait and landscape screenshots were inspected. These are fictitious records;
  no ERPNext site, physical TV, stock posting or live reservations were changed.

## Repeat locally

```bash
CFG_FRAPPE_SOURCE=/path/to/frappe/frappe python3 -B -m unittest cfg_kanban.tests.test_sales_delivery_queue cfg_kanban.tests.test_network_display cfg_kanban.tests.test_network_display_page cfg_kanban.tests.test_network_display_pairing cfg_kanban.tests.test_display_read_access cfg_kanban.tests.test_display_guest_fields cfg_kanban.tests.test_display_health cfg_kanban.tests.test_display_cache_v15 cfg_kanban.tests.test_doctype_schema cfg_kanban.tests.test_vehicle_overview cfg_kanban.tests.test_production_queue_readiness
node --test cfg_kanban/tests/test_sales_delivery_queue_ui.cjs cfg_kanban/tests/test_display_manager_ui.cjs
```

Use the existing `run_network_display_browser.mjs` with `CFG_ESBUILD` and, when there
is no adjacent Bench, `CFG_FRAPPE_NODE_MODULES` pointing to test-only compatible
build dependencies. `CFG_BROWSER=firefox` selects Firefox. Native PostCSS/Sass
compiles both shared source styles; Chrome checks production and Sales at Full HD,
4K and portrait. Firefox functional checks do not claim the Chrome layout matrix.

## Live acceptance record

| Check | Result | Evidence / deployed revision |
|---|---|---|
| Migrate new child DocType/profile fields; build assets | Not run | |
| Native SO parent query with child-date filters/distinct | Not run | |
| Native child table Read inherits parent and authorized SO IDs | Not run | |
| Same Company/profile/reader gives matching Floor and TV rows | Not run | |
| Mixed dates and UOM / partial deliveries | Not run | |
| MTO in-making / submitted / posted quantities | Not run | |
| Standard prepared allocation, partial refusal and stop cancellation | Not run | |
| Complete scoped stock visibility / shared pool not duplicated | Not run | |
| Tag/Batch hold, expiry and reconciliation attention | Not run | |
| Company, row and field rejection on warm snapshots | Not run | |
| No SO/WO/reservation/stock movement created by reads | Not run | |
| Simultaneous TV load, native query cost and 24–48h hardware | Not run | |

Follow [the setup guide](USER_GUIDE_SALES_ORDER_DELIVERY_QUEUE.md) using test data.
Record approved exceptions explicitly. Warehouse stock and QC panels, full batch/
serial unallocated supply, automatic production resequencing and arbitrary query
builders are outside this milestone.
