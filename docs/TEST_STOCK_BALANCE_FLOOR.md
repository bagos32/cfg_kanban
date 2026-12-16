# Stock Balance Floor — acceptance record

Implementation base: **5c08f7a**. Prepared: **16 December 2026**.
Owner commit/deployed revision: **Pending**. This document records local validation
separately from native ERPNext/site acceptance. See
[configuration and exact field names](USER_GUIDE_STOCK_BALANCE_FLOOR.md).

## Test scope and sample data

Create a dedicated read-only **Stock Balance** Dashboard Profile. Use test
Companies A/B, A's two selected non-Transit leaf Warehouses, and B's one selected
leaf. Give the reader native access to the entire saved scope. Use existing posted
transactions/test fixtures; do not edit Bins or ledger balances directly.

| Item | Stock UOM | A warehouse 1 | A warehouse 2 | B warehouse 1 | Combined | Item Safety Stock |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| FLV_WATER | Litre | 1,200 | 600 | 600 | 2,400 | 2,500 |
| TPJ | Bag | 50 | 0 | 12 | 62 | 62 |
| UNTAGGED | Nos | 0 | 0 | 7 | 7 | 5 |
| ZERO | Nos | 0 | 0 | 0 | 0 | blank/0 |

These are synthetic example codes and quantities, not a claim about production
stock. Record real site Profile, Companies, Warehouse names, Item IDs, report
filters, test user, revision, timestamp and evidence alongside each live result.

## Native-site checks

| Case | Test / expected outcome | Live result |
| --- | --- | --- |
| A01 | FLV_WATER shows A=1,800, B=600, Combined=2,400 Litre. Open A and verify the exact 1,200/600 Warehouse rows and total. Compare native ERPNext Stock Balance for exactly those leaves and the current date. | Pending |
| A02 | A Warehouse is untagged; another has multiple tags/certificate sets for the same Item. Every posted ERP balance contributes once, including an entirely untagged Item. Tags/certificates add no second balance. | Pending |
| A03 | Put posted stock outside the Profile, in a Transit Warehouse, another Company and a parent group. Only selected eligible leaves count. TPJ remains Bag and a valid empty Company cell shows 0. Invalid/foreign/group/disabled/Transit selections are rejected on Save. | Pending |
| A04 | Test posted first/second legs of same-company Goods in Transit and draft/submitted intercompany receipts. Only the relevant posted non-Transit balance changes; draft/WIP/expected receipts do not appear. | Pending |
| A05 | Test Company B restriction, hidden selected Warehouse, hidden source Bin, and revoked Read/field permission after caching and while a detail is open. Refuse partial combined scope; clear displayed balances on failure/expiry. Item restrictions filter rows; exact denied Item fails. Test direct summary/detail API requests as well. | Pending |
| A06 | Test Item/Item Group/subgroups, explicit All Eligible Warehouses, new eligible Warehouse, high-volume limits, pagination, stable Item/Company order, resize and a failed/hung refresh. Refuse oversize rather than truncate; all row totals are calculated before paging. | Pending |
| A07 | Non-stock Operational Inventory is a later optional increment; current exact non-stock Item selection is rejected. | Deferred by Desk increment scope |
| A08 | Multi-company paired TV requires explicit device/scope extension. Verify current Stock profiles cannot be paired/read through TV credentials and existing TV view types still work. | Stock TV deferred; rejection locally tested; existing TV live regression pending |
| S01 | Safety Stock 2,500 appears once for FLV_WATER and comparison to Combined 2,400 gives Below Safety Stock. TPJ at exactly 62 and UNTAGGED above 5 are not below. Blank/0 is numeric 0 with no positive threshold. | Pending |
| S02 | Edit native Item Safety Stock and refresh; it uses the current Item value. Negative/invalid source data is unavailable. No Item or stock writes are produced by display traffic. | Pending |
| S03 | Choose/order Item, Item Name, UOM, Company Balances, Combined On Hand and Safety Stock in Stock Balance Columns. Toggle Show, widths, alignment and compatible number formatting. Company group follows the Stock Companies order. Reset restores six defaults. Hidden company columns do not reduce Combined. | Pending |
| S04 | Hide Safety Stock with highlight on, then disable highlight too. Compare behaviour and native field rights: hidden-but-used threshold still requires Read; fully unused threshold is not read/returned. Unknown/private column keys are rejected. | Pending |
| S05 | Check real negative/fractional stock and configured native precision. Auto formatting preserves ERP precision; custom display rounding changes no source quantity/comparison. Breakdown shows ERP precision. | Pending |
| S06 | Confirm browser clock/focus/visibility/network handling, detail expiry and late responses after Profile switching. Old totals cannot be presented as live. Closing details refreshes safely. | Pending |
| S07 | Check desktop/tablet/phone, keyboard focus and small-screen labelled rows on actual supported browsers; no horizontal document overflow for chosen columns. | Pending |
| R01 | Existing Station/Plant Queue, duplicate Job Card handling, Service Task Floor, Sales Queue, Process Synchronization and paired-TV authorization/cache/health remain correct. | Pending |

If ERPNext Stock Balance differs, first confirm the same Item, Company, exact leaf
selection, report date, UOM, pending stock reposting and future-dated postings.
Do not change tags, stock or role grants merely to make totals agree. Preserve the
source/report evidence and investigate the authoritative ERP balance.

## Local implementation validation

- **199 Python tests passed** with the Frappe **v15.69.2** DatabaseQuery source
  supplied for the shared native-query order checks. Includes **38** focused Stock
  provider/API tests plus Sales/Service/Process providers, Profile schema,
  production row projection, Network Display scope/cache and strict read tests.
  These use offline data/query adapters; they are not a live Frappe database test.
- **38 Node tests passed**, including **18** focused Stock UI/Desk controller tests
  and existing Sales, Service and Process Synchronization UI regressions. Covers
  column selection/reset, safety indicators, drill requests, profile changes,
  request/asset failures, expired data and late-response rejection.
- Isolated **Chrome** renderer/CSS fixture: **10 checks at 1920×1080** and **11 at
  390×844**, all passed. Uses synthetic data and the actual shared renderer/CSS;
  validates mobile stacking, text safety indicators, named focusable drill buttons,
  no document overflow, column changes and literal text handling. No server
  permissions, real ERP documents, real mobile hardware or TV acceptance is implied.

## Reproduce locally

From the app checkout, with Python 3 and Node 22+:

```bash
python3 -B -m unittest cfg_kanban.tests.test_stock_balance_floor cfg_kanban.tests.test_sales_delivery_queue cfg_kanban.tests.test_service_task_floor cfg_kanban.tests.test_network_display cfg_kanban.tests.test_display_read_access cfg_kanban.tests.test_doctype_schema cfg_kanban.tests.test_process_sync_board
node --test cfg_kanban/tests/test_stock_balance_floor_ui.cjs cfg_kanban/tests/test_sales_delivery_queue_ui.cjs cfg_kanban/tests/test_service_task_floor_ui.cjs cfg_kanban/tests/test_process_sync_board_ui.cjs
node cfg_kanban/tests/run_stock_balance_browser.mjs
```

The four source-based native-query checks skip unless `CFG_FRAPPE_SOURCE` points
to the compatible Frappe source directory containing `model/db_query.py`, or a
flat pinned source directory containing `db_query.py`. These checks exercise
native permission ordering with SQL replaced, not a running ERP site. The browser
runner uses a temporary isolated Chrome profile and loopback fixture server;
`CFG_CHROME` can specify the executable. Do not use an authenticated browser
profile for fixture testing. Native site acceptance and deployed revision remain
to be recorded by the owner.

## Profile Table Read correction — 16 December 2026

Fix base: **1644b26**. Owner fix commit/deployed revision: **Pending**.

The original native-field test adapter incorrectly included parent Table
containers in its permitted-field list. Actual Frappe v15 excludes them, causing
Stock Balance to deny complete scope before reading the stock—even for
Administrator. The adapter now excludes them. Additional regressions execute
the actual Frappe `get_permitted_fields` and five Meta methods from **v15.69.2**,
using this app's real Profile/child metadata with offline SQL/storage adapters.
The new Administrator and ordinary-reader tests reproduced the original denial
before the code correction and passed after it.

The provider checks the three containers' type, child DocType and higher Read
permission levels separately, then retains native parent-aware child value-field
checks. No shared permission helper, role matrix, operator bridge or ERP stock
code was changed. Existing complete Company/Warehouse/Bin checks, Item filtering,
field revocation and cache checks remain active.

**204 Python tests passed**, including **43 Stock tests**. Coverage includes
Administrator summary/drill-down, ordinary reader access, cached-result rejection
after scalar/table/child-field Read revocation, and invalid Table metadata. Supply
`CFG_FRAPPE_SOURCE` for source-based checks: use an actual Frappe package with
`model/__init__.py`, `model/meta.py` and `model/db_query.py`, or pinned flat files
`model_init.py`, `meta.py` and `db_query.py`. The three new native field tests skip
when model/Meta source is unavailable. Explicit native higher-level grants are
also tested. No running ERP database was used.

| Live retest | Expected | Result |
| --- | --- | --- |
| Built-in Administrator | Reopen the same saved Stock Balance screen and a Company Warehouse breakdown; the false Table-field denial is gone. | Pending |
| Native stock reader | Full saved scope opens without any additional role grant. | Pending |
| Restricted reader | A denied Company/Warehouse/Bin or higher-permission Table/child value still refuses the scope, including after caching. | Pending |
| Operational integrity | No stock/tag changes occur when reading or refreshing the board. | Pending |

## Multi-Item selection and Company abbreviations — 16 December 2026

Update base: **2090791**. Owner commit/deployed revision: **Pending**.

Local validation: **219 Python tests passed**, including **52 Stock provider/API
and native field-permission tests** and **6 configuration migration tests**.
**39 Node tests passed**, including **19 Stock UI/configuration tests**. Native
Frappe v15.69.2 field-permission source was supplied as described above; SQL uses
offline adapters. No native site migration or hardware acceptance is implied.

| Live check | Expected | Result |
| --- | --- | --- |
| Existing single-Item Profile | After migration the original Item is selected in Stock Items and board totals are unchanged. The hidden legacy field is cleared. | Pending |
| Select several Items | Choose FLV_WATER and TPJ, Save and open the board. Only those two Items appear, with the existing full-company totals, UOM and safety indicators. | Pending |
| Remove/change/clear | Remove TPJ and save: it disappears. Change selection while an old snapshot exists: old detail tokens are refused. Clear all pills and save: all permitted Items within Item Group return, without restoring the legacy Item. | Pending |
| Group and selection | Select an Item outside Item Group: Save gives guidance. Clear Item Group to select across groups. Duplicate, missing, disabled and non-stock selections cannot become a valid scope. | Pending |
| Read restrictions | Deny one explicitly selected Item, the multi-select container Read level or its child Item field: refuse the cached/new scope. Administrator opens it normally. Unselected Items cannot be requested through the detail API. | Pending |
| Company abbreviation option | Default off shows full names. Enable to show native ERPNext abbreviations; Company order, totals and full-name warehouse breakdown stay the same. | Pending |
| Abbreviation permissions/fallback | Blank uses Company Name; duplicate headings remain distinguishable. Denied/revoked `Company.abbr` Read refuses abbreviation mode, including cached requests. Full-name mode does not require that field. | Pending |
| Migration repeat/failure | Rerun creates no duplicate Item rows and preserves an existing multi-selection. Failed child insertion leaves the legacy filter intact; framework transaction rollback/retry remains the recovery path. No stock or tag documents change. | Pending |

The original native Profile Table correction also covers the new Table MultiSelect
container. It is never mistaken for a database value field.

## Paired TV extension — 16 December 2026

Version 2.72 adds read-only Stock Balance under explicit Device Approved Companies,
including complete Profile Sequence playback. Desk warehouse breakdown and native
permissions remain unchanged. Record paired-TV/live-site results in
[Network Display Company-scope acceptance](TEST_NETWORK_DISPLAY_COMPANIES.md).
The initial Desk-first results above remain historical, not TV acceptance.
