# Detailed Google road planner and route artifacts acceptance

30 November 2026. Prepared above `2f29ab2`. All offline fixtures use synthetic data and intercepted
Google/AWS/S3/queue/DB boundaries. No paid request, live ERP record or existing bucket is changed.
Record the actual deployed revision for every native test. Implementation is not site acceptance.

## Scope and protected boundaries

Road geometry/legs/metrics, confirmed Company cost rates, traffic request/warnings, exact office
order evaluation, Google Maps display, existing-bucket versioned artifacts and exact-prefix expiry.
Simple preview, Mock acceptance and dispatch/stock posting retain their existing controls.
Google Apply remains disabled; retained artifact review does not automatically approve operational
Trip acceptance, downstream Leaflet/prints/Waze or driver navigation.

## Offline results

Final offline regression results:

- **513 Python tests passed**, no skips in this run, covering the Google adapter/isolated runtime,
  connection/profiles, preview and road modes, artifact lifecycle, Mock planner/model, media,
  office Trips, customer locations, driver actions, route sheets/sequence, Trip dispatch,
  consolidation and closure. Pinned Google SDK child checks intercept every HTTP request.
- **177 Node UI checks passed** across Google preview/road controls, planner setup/Mock, office
  Trip and driver route/actions.
- **37 compiled-browser checks passed in each of Chrome 158 and Firefox 153**. The runner waits
  for both bundle exports before starting, avoiding a fixture-only script-loading race.
- Changed Python sources parsed; changed DocType JSON passed field-order/duplicate and
  hidden-mandatory-without-default checks. This does not substitute for native migration.

Python command: `python3 -B -m unittest` with the following module suffixes under
`cfg_kanban.tests`: `test_google_route_optimizer`, `test_google_route_runtime`,
`test_google_route_preview_runtime`, `test_google_route_connection`, `test_google_route_profiles`,
`test_route_planner`, `test_route_planner_model`, `test_google_route_preview`,
`test_google_road_details`, `test_google_road_preview`, `test_route_artifacts`,
`test_office_delivery_trip`, `test_media_contract`, `test_customer_locations`,
`test_driver_routes`, `test_driver_route_actions`, `test_route_sheets`, `test_trip_sequence`,
`test_trip_dispatch`, `test_consolidated_dispatch`, `test_dispatch_closure`.
The isolated SDK checks require the existing test-only `CFG_GOOGLE_TEST_PYTHON` and SDK
`PYTHONPATH`; no shared Frappe dependencies were installed or upgraded.

Node command: `node --test` for `test_google_route_preview_ui.cjs`,
`test_google_road_preview_ui.cjs`, `test_route_planner_settings_ui.cjs`,
`test_route_planner_ui.cjs`, `test_office_delivery_trip_ui.cjs`, `test_driver_route_ui.cjs`,
`test_driver_route_actions_ui.cjs`. Browser command: `node
cfg_kanban/tests/run_google_preview_browser.mjs`, with `CFG_BROWSER=firefox` for Firefox and the
local esbuild executable supplied by `CFG_ESBUILD`. These use an isolated localhost fixture.
Browser tests use the actual compiled bundle with a synthetic Maps SDK and S3 fetch. They do not
verify real map geometry, Google billing/API access, IAM/KMS/CORS or native Frappe transactions.

Coverage includes:

- Real adapter options, costs, exact visit identity, malformed/oversize geometry, missing moving-leg
  geometry, inconsistent metrics, traffic infeasibility, unavailable traffic and pipe tampering.
- Standard/optional-assisted per-customer service times, new-stop master defaults and saved
  override preservation; whole-route assistant cost; missing assistant rate confirmation; a
  short window with infeasible driver-only and feasible assisted readiness; unchanged SO demand.
- Existing request/worker authorization, source/config change, duplicate request/mode rejection,
  original-token retries, request budget and no stock/Trip mutation.
- Company-scoped browser key access; no key or Google output in normal metadata/model/audit.
- Same bucket/KMS, compressed versioned upload with locks released, direct authorized read,
  original source permission checks, policy revocation, expiry and fixed storage-error handling.
- Exact route-key version deletion only; evidence keys and unexpired route objects untouched;
  interrupted/deletion-failed cleanup retry and controlled metadata.
- Compiled Chrome/Firefox road/map leg selection, equivalent comparison, preserved map instance,
  current traffic toggle, saved direct-S3 reopening/hash rejection and teardown/print clearing.

## Required native tests — NOT RUN

Use isolated test Trip/customer/SO data and a test prefix in the configured existing bucket.
Keep Google operational acceptance off. Do not migrate/alter live business records for these tests.

| Check | Expected evidence | Result |
|---|---|---|
| Migration | New optional fields/Route Artifact DocType, valid permissions and hourly job; existing settings/evidence unchanged | Not run |
| Restricted browser key | Correct Company/origin/API; wrong Company/user/key rejected; no secret worker credential in browser | Not run |
| Future two-stop road solve | Exact stops once, continuous calculated road legs, Google road-distance/metric agreement and notices | Not run |
| Company costs | Verified currency/rates, full elapsed crew time and clearly manual toll allowance; no false API-expense claim | Not run |
| Driver-only / assisted | Only configured sites use assisted time; other sites retain standard; assistant cost covers all route hours; short-window feasibility and staffing decision remain explicit | Not run |
| Traffic on/off | Actual departure and calculation time, unavailable/infeasible cases surfaced, no continuous-update claim | Not run |
| Office baseline | Same inputs/preferences and separate explicit charge; Planned Order retained; changed input prevents comparison | Not run |
| Road viewer | Google map only, leg fit/whole-route fit, KL default, controls usable on office/tablet; no repeated map load on poll | Not run |
| S3 write/read | Existing bucket/region/KMS/workload role, private unique route key/version, direct browser CORS download and integrity | Not run |
| Native authority/concurrency | Original SO/site/warehouse revocation, disabled Company/policy, two users, changed Trip during network/upload, timeout/rollback | Not run |
| Duplicate/recovery | Same request identity pays once, same worker publishes once, original mode protected; recorded artifact can reopen without Google | Not run |
| Retention | Real approved scope/date, all route copies/versions/replicas/backups handled; evidence not deleted; scheduler failure visible | Not run |
| No stock side effects | No Manifest, Stock Entry, Delivery Note, reservation or stock ledger changes; exact SO assignment/LIFO unchanged | Not run |
| Native downstream workflow | Existing manual/Mock planning → dispatch → loading → delivery/proof → closure passes unchanged | Not run |

## Remaining development

Google Apply with retained decision and downstream map/print/navigation controls; driver
Navigation SDK route handoff; route alternative/corridor controls; real toll pricing where supported;
continuous ETA refresh; verified truck-routing access/coverage; multi-day/open-route/pickup/fleet
optimization. These are not accepted merely because rich preview or S3 storage passes.

Before a production/go-live recommendation, the separate **Package L1 same-Company Transfer
Kanban** gate remains partially tested and must be completed against
[TEST_PACKAGE_L1_TRANSFER_KANBAN.md](TEST_PACKAGE_L1_TRANSFER_KANBAN.md), recording deployed revision,
audit evidence and any explicitly accepted exceptions.


## Draft assisted-duration save regression — 30 November 2026

Prepared above `a7620f0`. Reproduced the reported acceptance-facts error with a saved approval
datetime and the unchanged browser JSON string, while changing only assisted service duration.
Two focused regression cases failed before the correction. The guard now normalizes only the
protected timestamp representation; it retains exact Run/user identity checks, actual timestamp
change rejection and the existing post-dispatch planner-input freeze. No schema change.

**517 related Python tests passed** after the correction, including the original 513-test road/
runtime/storage/dispatch suite plus four new regression methods. New cases cover fractional and
zero-microsecond timestamp text, ISO transport, real approval edits, post-dispatch input rejection
and Mock accept → browser JSON round trip → ordinary Draft save/reload. The latter keeps approval
history, exact orders, LIFO/loading and stock unchanged, with no duplicate acceptance audit.
These use application code with dependency doubles/intercepted HTTP. No live Trip was changed.

Native reproduction remains **Not run**: update/restart, reload the affected unused Draft and
save an Optional Assisted Service Duration edit; confirm unchanged approval history and no ERP
movement. Do not clear protected approval fields or re-accept Mock merely to bypass the error.
