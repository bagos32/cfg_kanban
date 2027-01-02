# G2 paged History — validation record

Status: local development implementation; native dev/device acceptance pending. Production untouched.
See [operator and technical guide](GENEALOGY_G2_PAGED_HISTORY.md).

| Gate | Local evidence | Native dev |
|---|---|---|
| Root authorization before any history-source query | SQL/permission fixture | Pending |
| Company/Warehouse, source/field, cross-Company redaction | Real Reader/projection with SQLite v15-shaped adapters | Pending |
| Native Stock User/Driver, managers, Employee Company bridges | Existing authorization and new history suites | Pending |
| No terminal native-role fallback; no session or stock mutation from polling | Auth/provider regressions | Pending |
| Twenty history / ten episode rows default, maximum fifty, timestamp/name ties and forward/back navigation | Keyset regression; synthetic Chrome | Pending |
| Seven site-date default; old exact reference; explicit dates retained | Provider + scanner-only Chrome | Pending |
| Root/browser/session/filter/section/size/fill/scope continuation binding | Provider and client tamper tests | Pending |
| No graph/collect/COUNT/OFFSET on paged provider | Provider query assertions; browser API log | Pending |
| Exact previous fill, root-related trace and certificate Run detail | Provider + scanner browser | Pending |
| Immutable expiry capture projection; sensitive values remain excluded | Certificate/projection regressions | Pending |
| Current page fresh print and native reference membership recheck | Provider/client/browser checks | Pending |
| Keep page and scroll through sixty-second successful revalidation | Synthetic headless Chrome, actual Page/client/CSS | Pending |
| Genuine expiry/revocation/actor change clears protected facts with reason | Provider/client/browser checks | Pending |
| Enter/Tab, choices, filter values, Confirm/Cancel, camera, scrolling and print | Synthetic kiosk scanner events | Physical scanner pending |
| Large database index plan and latency | Not claimed by SQLite/browser adapters | Pending EXPLAIN and timing |

Local result: **94 Python tests passed**, **47 JavaScript tests passed**, and **20 headless Chrome
kiosk scenarios passed**. The Chrome checks cover overview regressions plus paged history,
scanner-only filtering/inspection/print, preservation of page two and scroll through revalidation,
and a genuine scope change. These are adapter/browser results, not site acceptance.

Run locally using Python 3.12 and Node:

```bash
python3 -B -m unittest cfg_kanban.tests.test_genealogy_access cfg_kanban.tests.test_genealogy_evidence cfg_kanban.tests.test_genealogy_overview cfg_kanban.tests.test_genealogy_history cfg_kanban.tests.test_genealogy_setup cfg_kanban.tests.test_genealogy_dates -q
node --test cfg_kanban/tests/test_genealogy_client.cjs cfg_kanban/tests/test_genealogy_overview_client.cjs cfg_kanban/tests/test_genealogy_history_client.cjs
CFG_PYTHON=python3 node cfg_kanban/tests/run_genealogy_overview_browser.mjs
```

The browser harness serves only localhost synthetic provider DTOs, exercises the actual shipped
Page/client/CSS in headless Chrome kiosk mode and records JSON metrics/screenshots in its temporary
artifact directory. It never connects to an ERP site or uses an actual operator credential. The
legacy full-client suite remains as a compatibility regression; the new Page never calls that API.

Record native acceptance here before claiming completion:

- Dev site / ERPNext / Frappe / cfg_kanban commit: **Pending**.
- Native and Employee terminal identities / approved Companies / foreign boundary: **Pending**.
- Actual root/current fill/previous fill, page IDs and before/after minute scroll: **Pending**.
- Physical scanner model / Enter or Tab / kiosk sizes: **Pending**.
- MariaDB EXPLAIN and timings, including oldest/exact references: **Pending**.
- Accepted exceptions and follow-up index/graph/report scope: **Pending**.
