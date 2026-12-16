# Dashboard Profile Sequence — acceptance record

Base: **321c039**. Prepared: **16 December 2026**.
Owner commit/deployed revision: **Pending**. Scope: signed-in Kanban Floor first.
See [setup and exact fields](USER_GUIDE_DASHBOARD_SEQUENCES.md).

## Sample setup

Create individual Stock Balance profiles `Stock A` and `Stock B` with five rows
per page. Use 25 authorized sample Items in A (five pages) and 10 in B (two pages).
Do not create stock transactions solely to populate this display; zero-balance
stock Items can be included through the existing profile setting.

Create `Combined — A then B`, **View Type = Profile Sequence**, Read Only, active.
Add A then B under **Profiles to Cycle (display order)**, 5 seconds per page for a
quick test. Create `Combined — B then A` with the reverse order. Both combinations
must reuse the same independent sources.

## Native-site acceptance

Record Profile/Item/Company IDs, source page settings, user, time, deployed revision
and evidence separately from the offline results below.

| Test | Expected | Native result |
| --- | --- | --- |
| All pages before switching | A pages 1–5, B pages 1–2, then A page 1. No timer cuts off a source before its current final page. | Pending |
| Multiple combinations | The reverse combination begins with B. Each retains its own name, order and durations; the source profiles are unchanged. | Pending |
| Per-row duration | Give A 5 seconds and B 10 seconds. Each page uses its source row's duration, including the first page after loading. | Pending |
| Refresh continuity | Leave playback running through multiple source refreshes. Stock values/progress update without repeatedly resetting to page one. | Pending |
| Source rendering | Repeat with Sales Queue, Service Task Floor and Process Synchronization list/tiles. Their saved columns, filters, row/tile count, grouping, Company abbreviations and statistics remain correct. Unpaginated station/Logistics views count as one existing Floor screen. | Pending |
| Pause/manual pages | Pause holds the current page while data refresh continues. Resume and manual page changes start a fresh dwell. | Pending |
| Detail dialog | Open a Stock Company quantity on A and B. The request uses the actual source Profile and exact source snapshot. Rotation and refresh pause; close to refresh/resume. No root Profile ID substitutes for the source scope. | Pending |
| Other modal/visibility | Modal dialogs hold advancement. Hidden browser time does not consume pages. Leaving Floor stops work and clears sequence data; returning rechecks current access. | Pending |
| Empty/dynamic results | Empty result occupies one page. Growing results expose remaining new pages. Shrinking results clamp to the last current page before advancing. No old-data page is presented under another source's heading. | Pending |
| Settings change | Reorder/change rows or source configuration while running. Next fresh response restarts at the first configured source/page. Browser refresh also begins at the first entry. | Pending |
| Permission revocation | Deny root/source Profile, selected Company/Warehouse/Item/source field or higher-level sequence Table/child Read. A cached child cannot bypass its source checks. Clear values and pause; do not silently skip the failed selection. | Pending |
| Invalid setup | Reject self-reference, nested sequence, inactive/missing/unreadable source, zero rows, over 20 rows and invalid duration. A source converted to another sequence between validation and execution is rejected. | Pending |
| Source Read Only | Select a Supervisor-mode source. The combined response disables dispatch controls. Direct operational interfaces retain their existing permission checks and behaviour. Playback changes no work, stock or assignments. | Pending |
| Fault/recovery | Offline, denied read, asset failure, hung response and stale expiry clear old values and hold the cycle. A successful retry resumes safely. Late replies from a different combination cannot overwrite the current screen. | Pending |
| Cache/performance | Only the active source's operational dataset is fetched. Source caches are reused across requests/combinations under the original scope. Check native response/query timings with the intended number of screens. | Pending |
| TV boundary | Profile Sequence can be paired only when every supported source fits explicit Device Approved Companies. Desk-only sources, nesting and out-of-scope Company data are refused. Existing single-Company TV rotation still works. See TEST_NETWORK_DISPLAY_COMPANIES.md. | Pending |

## Local validation

- **238 Python tests passed**, including **19 sequence tests** and existing Stock,
  Sales, Service, Process Synchronization, production row projection, Network
  Display, native-read and schema regressions. Two sequence tests execute Frappe
  v15.69.2's actual field catalogue/Meta permission methods; Table containers are
  not mistaken for database value fields. SQL/storage use offline adapters.
- **60 Node tests passed**, including **21 sequence runtime/configuration tests**.
  Actual Floor controller/list renderer run against a deterministic clock and
  RPC/DOM adapters. Cases include five→two→loop, independent combinations, repeated
  sources, dwell timing after asset load, refresh continuity, pause/dialog/hide,
  shrinking/empty data, stale data, failures, profile changes and late responses.
- Isolated **Chrome** fixture: **8 checks passed**, using actual browser timers at
  5 seconds per page, actual Floor controller/renderer/CSS and synthetic source
  data. Observed A1→A2→A3→A4→A5→B1→B2→A1, concurrent refresh, pause/resume,
  switching combinations, preserved page size and clearing on failure. A small
  UI/RPC adapter replaces Frappe widgets/server; this is not a live ERPNext login,
  database, permissions, native migration or physical monitor acceptance test.

## Reproduce

```bash
python3 -B -m unittest cfg_kanban.tests.test_dashboard_sequence cfg_kanban.tests.test_stock_balance_floor cfg_kanban.tests.test_sales_delivery_queue cfg_kanban.tests.test_service_task_floor cfg_kanban.tests.test_network_display cfg_kanban.tests.test_display_read_access cfg_kanban.tests.test_doctype_schema cfg_kanban.tests.test_process_sync_board
node --test cfg_kanban/tests/test_dashboard_sequence_ui.cjs cfg_kanban/tests/test_stock_balance_floor_ui.cjs cfg_kanban/tests/test_sales_delivery_queue_ui.cjs cfg_kanban/tests/test_service_task_floor_ui.cjs cfg_kanban/tests/test_process_sync_board_ui.cjs
node cfg_kanban/tests/run_dashboard_sequence_browser.mjs
```

Source-based native field/query checks require `CFG_FRAPPE_SOURCE` as described in
[Stock Balance acceptance](TEST_STOCK_BALANCE_FLOOR.md). Without those source files,
the relevant tests skip. The Chrome runner needs Node 22+ and an available Chrome
executable (`CFG_CHROME` can override its path). It uses a temporary isolated
browser and a loopback fixture server. A full browser run takes about 45 seconds.
