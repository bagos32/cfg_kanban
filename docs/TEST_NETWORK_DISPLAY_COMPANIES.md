# Network TV Approved Companies — acceptance and evidence

Base revision: **854571c** (`Add combined Dashboard Profile sequences`). This
increment is a tested working change, awaiting owner commit/deployment. Record
the deployed revision and actual TV/browser models below. Automated fixtures
are not live ERPNext or physical-TV acceptance.

Use [the exact setup guide](USER_GUIDE_NETWORK_DISPLAY_COMPANIES.md). Keep the
site's existing HTTPS/proxy, Browser Pairing and approved manager account.
Prepare two test Companies A/B, native Stock data, readable individual Sales
profiles for A/B, a Stock profile with explicit A/B warehouses and selected
Items, and a Profile Sequence over these sources. Example stock: A=1,800,
B=600, Combined=2,400 Litre; native Safety Stock=2,500. Use a separate restricted
approver to test rejections without changing real production users' grants.

| Check | Expected result | Live result |
| --- | --- | --- |
| Legacy Device | Empty Approved Companies remains primary-only. Current single-Company production/Sales/Service/Process views still work. | Pending |
| Default scope | Pairing a Stock A+B or mixed-Company sequence with primary A alone is refused. No partial device authorization is saved. | Pending |
| Two Companies | Select A+B explicitly and pair Stock or a supported combination. The originating TV receives its own data and credential; other TVs remain unchanged. | Pending |
| Optional header | Existing Stock/Sequence profiles with blank optional Company can be selected; actual saved Company sources still need approval. A nonblank header outside scope is refused. | Pending |
| Quantities | Compare exact Item/UOM/warehouse scope with native ERPNext. Display A=1,800, B=600, Combined=2,400 and Safety=2,500 once; zero, fractions, negative quantities and untagged stock retain existing behavior. | Pending |
| Columns / headings | Several Stock Items, column selection/order/weights and Company abbreviations follow the source Profile. TV quantities are plain text; Desk drill still works normally. | Pending |
| Complete sequence | First source five pages, next source two pages: A1…A5, B1…B2, loop A1. Check distinct durations, repeated same source rows, multiple named combinations and separate TVs. | Pending |
| Safe transition | While next source is loading, old quantities disappear. A failure retries the same entry. Routine refresh keeps page/dwell; edited source/order restarts at source/page one. | Pending |
| Full native scope | Remove native Read of Company B, a required warehouse/Bin, a selected Item, parent Table or child field. Warm data is refused on next server request, with Authorization Required and no stock/person content. | Pending |
| Source membership | Restrict an Item in an unfiltered list. Old receipt cannot establish current render health; refreshed list follows current native visibility. | Pending |
| Other source scope | Remove a selected Profile's Read, add Company C to a saved Stock scope or select an unsupported/nested source. Do not deliver a partially authorized sequence. | Pending |
| Receipts | Reconfigure scope/authority/profile; old receipts cannot acknowledge changed settings. Another Device's receipt and expired/replayed receipts cannot advance health. | Pending |
| Read-only boundary | TV cookie cannot use manager configure/search/history, Desk stock drill or any generic ERP/task/production action. No ERP user, mirror grant, operator session or User Permission is created by pairing. | Pending |
| Revocation / authority | Disable/revoke Device, disable approver/remove manager role or violate allowed network. Content clears on next authenticated request. Re-pair only the selected browser. | Pending |
| Stale / outage | Interrupt network, send old data, hide/reopen browser and recover. Stock/sequenced values clear immediately on failed refresh; age includes request duration. Hidden/render errors do not claim Live health. | Pending |
| Displays / layouts | Confirm full-cycle operation at 1080p, 4K, portrait, Dark/Light, 100%/150% on actual TVs. Reduce source rows/columns if real labels need more room. | Pending |
| Performance | Observe multiple TVs reusing source cache builds and queue-free read endpoints. Record p95 latency, query/load observations, worker/Redis health and selected refresh intervals on the site. | Pending |
| Existing workflows | Signed-in Floor, Stock breakdown, normal Sales/Service/production/QC and browser pairing keep their current permissions and behavior. | Pending |

Deployed revision: **Pending**. Site / date / tester: **Pending**. Browser/TV
models: **Pending**. Exceptions or unresolved observations: **Pending**.

## Repeatable offline verification

From the app checkout, use its normal Python/Node runtimes. These suites execute
actual endpoint/provider/controller code with native-read/Redis/SQL adapters;
no real stock or operational records are written:

```bash
python3 -B -m unittest cfg_kanban.tests.test_network_display_scope cfg_kanban.tests.test_network_display cfg_kanban.tests.test_network_display_pairing cfg_kanban.tests.test_display_health cfg_kanban.tests.test_stock_balance_floor cfg_kanban.tests.test_dashboard_sequence
node --test cfg_kanban/tests/test_network_display_scope_ui.cjs cfg_kanban/tests/test_display_manager_ui.cjs cfg_kanban/tests/test_stock_balance_floor_ui.cjs cfg_kanban/tests/test_dashboard_sequence_ui.cjs
```

The existing strict reader/field/cache suites cover delegation under Guest using
pinned Frappe v15.69.2 methods. Set `CFG_FRAPPE_SOURCE` to that local Frappe source
for native method tests; source adapters are not a full live SQL permission test.
See [Stock native field setup](TEST_STOCK_BALANCE_FLOOR.md) for the accepted layout.

Real isolated-browser fixture, using Node 22+, Chrome (or `CFG_BROWSER=firefox`),
installed Frappe-compatible esbuild/PostCSS/Sass dependencies:

```bash
CFG_ESBUILD=/path/to/node_modules/.bin/esbuild CFG_FRAPPE_NODE_MODULES=/path/to/node_modules node cfg_kanban/tests/run_network_display_scope_browser.mjs
```

It compiles the actual TV JS bundle and native PostCSS/Sass stylesheet, then runs
a synthetic loopback server. It checks Browser Pairing before stock, HttpOnly
cookies, read-only rendering, a real five-second page cadence (five Stock pages,
two Sales pages, loop), failure/stale clearing and recovery. Chrome also measures
1080p/4K/portrait at both scales/themes. Generated assets, isolated browser
profiles and optional `CFG_DISPLAY_SCREENSHOTS` stay outside the repository.
The existing `run_network_display_browser.mjs` covers production, Sales, Service,
resource layouts, pairing, CSRF, health and read-only regressions.

Offline results recorded 16 December 2026 on the change based on **854571c**:

- **225 Python regressions passed**, zero skips, including actual delegated
  endpoint/Stock/Sales/production/sequence code and pinned Frappe v15.69.2
  query-order, field catalogue, page/CSRF and Redis cache method probes.
- **92 Node regressions passed** across the TV controller, manager, Desk sequence,
  Stock, Sales, Service Task and resource renderers.
- **Chrome: seven scoped-TV checks passed**, including the real five-page →
  two-page → loop cadence at five seconds per page (about 35.5 seconds), plus
  **24 layout cases**: two/eight Companies × 1080p/4K/portrait × 100%/150% ×
  Dark/Light. Dense scopes use labelled cards; screenshots reviewed locally.
- **Chrome existing TV regression: 18 checks passed**, including production,
  Sales, Service Task, pairing, render receipts, CSRF, permission loss and
  resource layout measurements. Source bundles/styles compiled through the
  Frappe-compatible esbuild/PostCSS/Sass helper in both runs.

The Python cache probe's old synthetic snapshot was completed with its existing
`statistics` key so that it can run rather than skip when native Redis sources
are supplied. No production cache behavior was changed by that fixture fix.
No live Frappe database, real TV, credentials, stock or ERP postings were used.
All live rows above remain **Pending** until recorded against the deployed
revision. Firefox/actual Smart-TV browser behavior and live multi-display latency
remain to be checked on the intended devices/site.
