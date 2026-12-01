# Google Apply and assigned-driver road acceptance

1 December 2026, prepared above `9e736f9`. Synthetic fixtures only. No real Google, S3 or ERP records changed. Actual operational review reference/scope is pending; no site or Company switch was enabled. The owner previously reported native road preview and S3 save/reopen success; new Apply/driver acceptance remains **Not run**.

## Offline checks

The new Python suite exercises the real Apply service, normal Trip controller, SO/LIFO validation and source permissions, using the existing synthetic DB/queue/provider and versioned S3 boundary. Deliberate failures restore the synthetic transaction to model Frappe POST rollback; MariaDB transaction/concurrency and native permissions still require the tests below.

Coverage: reversed two-customer application with exact child indexes and unchanged SO quantities; atomic receipt/event; no stock/document posting; duplicate/lost-reply receipt; subsequent Trip edit never re-applied by retry; payload mismatch; audit failure/context reset; default-off policy; planned/stale Trip; changed source during S3 read; corrupted content/namespace; semantic duplicate stops/traffic warning despite matching hash; retention covering return; explicit assisted staffing; native driver/assistant access and original source permissions; stale planning basis and expired driver access; protected metadata and normal Desk datetime roundtrip.

Node checks exercise bounded/hash-checked private downloads, allowed origin, identity/mode, escaping, per-leg metrics, preserved ordinary maps, Google-only applied Trip navigation and default page bundle wiring. Compiled Chrome/Firefox fixture checks office Apply lost-response identity, assigned map delegation, exact returned road geometry, whole/selected leg focus, retained map instance, updated delivery state, hidden/logout/permission clear and no extra solve.

Reproducible entry points:

- `python3 -B -m unittest cfg_kanban.tests.test_google_route_application`.
- `node --test cfg_kanban/tests/test_google_route_application_ui.cjs`, alongside existing Google/road/planner/Trip/driver/maps/GPS/monitor suites.
- `CFG_ESBUILD=<existing-local-esbuild> node cfg_kanban/tests/run_google_preview_browser.mjs`; repeat with `CFG_BROWSER=firefox`. Real content-hashed office and driver bundles, synthetic Maps SDK/S3 only.
- Wider Python regression repeats the Google adapter/runtime/profile/connection, road/artifact, planner/model, office Trip, media, customer pin, driver/action, route sheet/sequence, dispatch/consolidation/closure and GPS modules listed in the existing road-planner test document, plus this new suite. Isolated Google SDK child checks use the existing test-only `CFG_GOOGLE_TEST_PYTHON` and `PYTHONPATH`, without changing Bench dependencies.

Final run: **568 Python tests passed**, no skips; **254 Node checks passed**; **57 compiled-browser checks passed in each Chrome 158 and Firefox 153**. Python sources parsed and all three changed/new DocType schemas passed field order/uniqueness and hidden+mandatory compatibility checks. These checks do not replace native migrate. The loaded-dispatch/started-Trip fixture also proves normal new Dispatch Plan links do not invalidate the approved road basis.

## Changed files

- Apply/audit: `services/google_route_application.py`, new `cfg_kanban/doctype/cfg_kanban_google_application/` (JSON/controller/init), `hooks.py`.
- Company/Trip controls: `cfg_kanban/doctype/cfg_kanban_delivery_trip/cfg_kanban_delivery_trip.json`, Planner Settings JSON/JS, `services/route_planner.py`, `services/route_planner_model.py`, `integrations/google_road_details.py`.
- Office/driver UI: `public/js/google_route_apply.js`, `google_driver_route.js`, `google_route_preview.js`, `google_road_preview.js`, `delivery_maps.js`; `public/cfg_google_preview.bundle.js`, new `cfg_google_driver.bundle.js`; Driver Route and Trip Monitor page loaders; `services/driver_routes.py`.
- Tests: `tests/test_google_route_application.py`, `tests/test_google_route_application_ui.cjs`, existing `tests/run_google_preview_browser.mjs` and its `tests/fixtures/google_preview_browser.html`.
- Guides: this test document, `USER_GUIDE_GOOGLE_APPLY_AND_DRIVER_ROAD.md`, `USER_GUIDE_GOOGLE_ROAD_PLANNER.md`, `USER_GUIDE_DRIVER_ROUTE.md`, `USER_MANUAL.md`.

Code paths above are relative to `cfg_kanban/`; guide paths are relative to `docs/`. Existing uncommitted preview/Mock acceptance documents, handover notes, versioned manual and outputs are preserved and excluded.

## Required native test data and results

Use a new future two-customer test Trip with submitted SOs, an empty test lorry and valid reviewed settings. Use a sufficiently long **permitted** snapshot lifetime, not an arbitrary increase. Record deployed Git revision, roles, Application/Trip/GPR/artifact identifiers and metadata-only outcomes. Do not paste provider geometry/metrics into unrestricted audit logs.

| Test | Expected | Result |
|---|---|---|
| Migration with all new switches off | Existing Trip/preview/dispatch still works; no posting or paid call | Not run |
| Review and Company/site gates | Missing review or either disabled enablement blocks Apply; ordinary manual flow works | Not run |
| Fresh detailed proposal → Apply | Stops, child indexes, SO rows and LIFO reload in one consistent order | Not run |
| Existing Planned Order | Mandatory customer sequence cannot be changed | Not run |
| Assisted Apply | Arranged-staffing confirmation required; no automatic assistant assignment | Not run |
| Lost response / rapid double-click / concurrent tabs | One application/event, no duplicate Trip changes | Not run |
| Source qty/pin/warehouse/config change during S3 read | Recheck rejects; Trip/application unchanged | Not run |
| Deliberate transaction/audit failure | Trip and application/event rollback together | Not run |
| Existing generated dispatch / started Trip | Apply rejected, no posting changes | Not run |
| Assigned driver and assistant on Android/macOS | Open Approved Road Map loads exact saved paths/leg metrics and current status | Not run |
| Supervisor selected Trip / ordinary fleet | Applied Trip uses Google; own-GPS fleet and ordinary Trip maps still work | Not run |
| Map refresh / selected customer / depot return | Same map instance, correct leg fit, no solve | Not run |
| Wrong operator/Company, revoked SO read, switched session | Access denied; no cached geometry or Leaflet fallback | Not run |
| Hidden/expired tab, changed order or customer pin | Geometry clears; delivery controls remain; office review explains stale basis | Not run |
| DN/proof/printing/refusal/closure regression | Existing posting controls and feedback unchanged | Not run |
| Retention and cleanup | Reopen until original expiry; after cleanup all exact route versions inaccessible; unrelated evidence untouched | Not run |

Google map loading still has its own billing. Budget alerts/quota and RM500/month operational monitoring need site verification; this package does not enforce a MYR spend cap. Exact-path turn-by-turn navigation and continuous traffic replanning are not acceptance claims for this release.

## Mark Planned transport comparison correction — 1 December 2026

Reported on the new Apply flow: the owner reached the Driver Route panel, returned to the Trip,
and clicked Mark Planned without editing planner inputs. The server rejected it with
“Change planner inputs only on an editable Draft before generating dispatch work”. These reports
identify the interrupted acceptance stage; no native dispatch/delivery completion is inferred.

The guard compared raw string representations of Float/Time fields. A stored `10.0` versus browser
`10`, or native `timedelta(hours=8)` versus `08:00:00`, looked like a real planner edit. Regression
fixtures reproduced the exact error through the actual Trip controller after Google Apply, after
Mock acceptance and during automatic dispatch generation.

The correction uses an exact, guard-only comparison for numeric values, Time values and Check
values. It does not round quantities/times, mutate stored fields, alter `planning_metadata` or
change existing Google/Mock approval fingerprints. Midnight remains a configured time, distinct
from an empty field. Invalid/nonfinite, timezone-bearing or over-precision replacements do not
match valid saved values. Invalid duplicate child rows are rejected without a mixed-type sorting error. Genuine planner changes remain blocked when leaving Draft or after
dispatch generation/start; approval-fact protection and native Company/SO/dispatch validation
remain in force.

New regression entry point: `python3 -B -m unittest cfg_kanban.tests.test_planner_mark_planned`.
Eleven tests cover equivalent Desk representation changes, frozen real changes down to fractional
weight, preserved values/hashes, Mock/Google Apply → Mark Planned, unchanged LIFO/receipt,
automatic Dispatch Plan creation without stock posting, and existing applied driver-map access
without another Google solve or S3 upload. The fixture models native Float/Time database reloads;
it does not replace live MariaDB/Desk acceptance.

Native retest after deploying the correction: reload the same eligible Trip without editing its
planner inputs, Mark Planned, check its existing RGA reference/customer order/LIFO, then continue
loading and Driver Route map/delivery testing. Do not clear approvals or disable the planner guard
as a workaround. No schema migration or Google snapshot rewrite is introduced by this correction.
Wider related regression: **579 Python tests passed**, no skips. Changed Python sources parsed.
Native retest: **Not run**.

## Approved road map after Mark Planned — 1 December 2026

The owner reports `KTRIP-2026-00006` was applied, marked Planned without business edits, then
**Open Approved Road Map** rejected it with “The Trip order, quantities, dates, staffing or
customer pins changed; the stored road route needs office review”. This is a reported acceptance
blocker, not a completed native test or independently inspected database diagnosis.

The separate map fingerprint still used raw planner Float/Time strings after the Mark Planned
save guard was corrected. The offline harness reproduces this exact message after equivalent
number/time representations change during a normal save.

New applications now use a versioned value-based fingerprint: exact decimal values, time-of-day
microseconds, Check values and equivalent empty optional fields are stable across Desk/database
transport. Dates, quantities, warehouses, staffing, instructions, stop order, pins and real planner
changes remain protected. Existing unversioned approval hashes are not rewritten. A bounded
compatibility check accepts an old hash only when it exactly equals a fingerprint generated from
equivalent native Float/Time/blank-field representations of the current route. It never rounds
away a quantity difference, ignores a changed business input, resets approval or signs a different
snapshot. Unknown versions and unprovable mismatches fail closed.

Regression entry point: `python3 -B -m unittest cfg_kanban.tests.test_google_route_basis`.
The synthetic tests cover legacy and new approvals, an actual Trip-controller Mark Planned save,
DB/Desk formats, real-input rejection, exact fractional weights, source permissions, snapshot
expiry, preserved audit/stock and no new Google solve or S3 upload. Fingerprint comparison itself
performs no S3 download. Existing driver/Supervisor projection, operational policy, approved
retention, exact artifact version and active stop-order checks remain unchanged.

Native retest after deployment: reload `KTRIP-2026-00006`, open Driver Route, then **Open Approved
Road Map** using the same applied RGA/snapshot. Inspect whole route and selected legs. Do not edit
`basis_hash`, clear the approval or generate another paid proposal to bypass this error. If the
compatibility proof still fails, retain the guard and inspect the exact source change with the
office. No schema migration, retrospective approval rewrite or automatic enablement is introduced.
Native retest remains **Not run**; actual server revision and RGA reference still need recording.

Final offline run for the approved-map correction: **590 Python tests passed**, no skips,
including **11 new road-basis tests**. Changed Python sources parsed. Native Frappe field
serialization was checked against the pinned [v15.69.2 BaseDocument source](https://github.com/frappe/frappe/blob/v15.69.2/frappe/model/base_document.py);
the synthetic fixtures and source review do not verify the live records or browser.


## Dispatch setup after Apply: actual audit diagnosis — 1 December 2026

The owner supplied read-only console results for `KTRIP-2026-00006` / `RGA-2026-20683`.
The RGA applied at revision 8. Trip Version `dtlr6g6oqa` changed revision 8→9 together with
`auto_generate_dispatch: 0→1`, `dispatch_profile: empty→KNOWN-CUSTOMER` and
`open_route_profile: empty→OPEN ROUTE`. Subsequent Versions recorded generated dispatch facts
and revision 9→10, then Mark Planned and revision 10→11. The supplied row-change lists were
empty; added/removed rows shown were derived dispatch/load rows. The earlier Float/Time
compatibility fix alone did not resolve this live legacy approval: the original basis also
included dispatch workflow fields. These observations are owner-provided diagnostics, not an
independent native site test.

The regression first reproduced the exact map rejection with the same dispatch setup sequence.
New `v3:` fingerprints exclude only explicit dispatch workflow selectors and generated Plan links;
they retain extra route stock and all existing actual route inputs. Conditional absence of an
empty route-stock list is normalized. Original unversioned and `v2:` receipts remain immutable.
For a mismatch, the driver endpoint may read at most 64 Version records (and process at most
1 MiB) scoped to this Trip from the application time. It reverses only the six explicit workflow
fields on an in-memory copy, requires each recorded new value to match the reconstruction,
and then requires the old complete fingerprint to match. Route/quantity/planner/child-row changes
are never reversed. Unknown fingerprints, missing/inconsistent/malformed/bounded-out history,
changed actual inputs or pins all fail closed. Normal current driver projection, policy,
Company/source permissions, artifact identity and expiry checks remain in place.

Regression entry point: `python3 -B -m unittest cfg_kanban.tests.test_google_route_dispatch_basis`.
Tests cover legacy/v2 exact proof, new approvals without history reads, native Float/Time formats,
multiple workflow edits in reverse order, missing/wrong/truncated history, actual route/load/pin
changes, unrelated application rejection, repeated reads without audit or stock mutation, source
permissions, policy revocation and expiry. Synthetic records only: no live Trip, paid Google request,
S3 object or ERP stock was changed. **606 related Python tests passed**, with no skips, including **16 new dispatch-basis tests**. The first wider run failed because its isolated test copy lacked `pyproject.toml`; after copying that unchanged repository file, the same suite passed. This was test-fixture setup, not a product dependency change.

Native retest remains **Not run**. After deploying, reload this Trip and open **Trip Tools → Driver
Route → Open Approved Road Map** with the same RGA/snapshot. Check whole route and selected legs,
record the deployed Git revision, and confirm the RGA and snapshot identities are unchanged.
If the original retention has expired, the expiry guard must still reject the map. Do not clear the
approval, edit `basis_hash` or extend retention to bypass rejection. No schema migration, new
permission grant, dependency update or historical approval rewrite is required by this correction.
