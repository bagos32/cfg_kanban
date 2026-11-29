# Mock Draft Trip planner — test and native acceptance

28 November 2026. Working base `bf38c61`. All development uses test data in this checkout's test
copy. No live Trip, Sales Order, warehouse balance, Google project or credential is accessed.
Provider mock only; no live routing or Google authentication is implemented in this package.

## Offline workflow

Use the existing Python unittest and Node test workflow. The Python tests run actual service
bodies and the normal office Trip validator with explicit DB/document/RQ doubles. The browser
fixture builds the actual hashed JS entry and uses fake RPC on localhost, with fresh temporary
profiles. No generated assets are committed.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest cfg_kanban.tests.test_route_planner_model cfg_kanban.tests.test_route_planner cfg_kanban.tests.test_office_delivery_trip cfg_kanban.tests.test_trip_dispatch cfg_kanban.tests.test_consolidated_dispatch cfg_kanban.tests.test_customer_locations cfg_kanban.tests.test_doctype_schema
node --test cfg_kanban/tests/test_route_planner_ui.cjs cfg_kanban/tests/test_office_delivery_trip_ui.cjs
node cfg_kanban/tests/run_route_planner_browser.mjs
CFG_BROWSER=firefox node cfg_kanban/tests/run_route_planner_browser.mjs
```

The browser runner uses the sibling Frappe app's installed esbuild. Outside a Bench, set
`CFG_ESBUILD` to an existing compatible executable. It installs no dependencies. Optional
`CFG_PLANNER_SCREENSHOT` records a Chrome fixture screenshot in a temporary destination.

Coverage: opaque provider labels; same-site separate visits; dated MYT service/finish windows;
rounded-up load and capacity; wrong vehicle, missing/unknown/duplicated/skipped visits; Planned
Order preservation; disabled/default-off manual planning; native Company/role/Trip/source checks;
current reads and office lock ordering; exact unchanged SO identities/quantities and reversed
LIFO after acceptance; stale Trip/SO balance/pin/vehicle/settings/assignment; generated or active
dispatch; existing lorry stock; lost replies; duplicate requests/worker jobs/decisions; explicit
bounded retry and interrupted-attempt fencing; controlled history; pin/gate verification reset;
source HTML escaping and late UI responses. The success path compares the native-document/stock
inventory before and after. Audit-write failure restores Trip/Run data at the simulated POST
rollback boundary; it does not prove real MariaDB rollback or distributed concurrency.

## Recorded offline results

- **396 Python tests passed.** The focused modules above plus ad hoc SO assignment, optional
  route pools, Trip sequencing, driver routes/actions, Trip continuation and E3 loading were run
  together. Includes deny-only history permissions and internal JSON field-access contracts.
- **167 Node tests passed.** Includes the planner/office-form modules above, driver route/action,
  Trip continuation and Customer Site location UI regressions. The real office refresh handler
  retains normal planning controls if the optional planner asset fails to load.
- **21 browser checks passed in Chrome 158 and 21 in Firefox 153.** Each run compiled the actual
  `cfg_route_planner.bundle.js`, loaded it by a hashed URL, and exercised the inline form with fake
  RPC. Includes stale results, lost/late replies and unsaved edits during acceptance.
- Changed Python/JavaScript syntax and all changed schemas parsed. Fields are uniquely ordered,
  with no new hidden-mandatory-without-default field. New text files have no trailing whitespace.

No result above proves real native permissions, database locking/rollback, Redis/RQ delivery,
Bench migration/build or actual ERP execution. Those acceptance rows remain open below.

## Follow-up: settled lorry history — 29 November 2026

Reported above `232ab4a`: readiness identified an old Reconciled Plan as active dispatch even
though its review was Settled, commitments were zero and delivery was Completed. The planner
reused the office `EXECUTING` set, which includes Reconciled to protect historical Trip edits.
The regression reproduced the same readiness error before applying the correction.

The planner now derives its own lorry-busy states excluding Reconciled. The shared office set,
historical Plan/line/DN/Manifest/review records and normal Trip history protection remain
unchanged. Tests use synthetic Plans, including retained Loaded line quantities, never the live
reported record. They cover preflight, proposal, worker and acceptance on a new Draft; all seven
unfinished execution states; Cancelled history; nonzero actual lorry stock; and generated history
on the same Trip. No stock movement or historical Plan update is performed by the fix.

Verification: the focused planner/model/office suite passed **72 tests**; the wider Python
regression command used for the initial package, including these five new cases, passed
**401 tests**. These are offline results using synthetic records and explicit DB/ERP doubles.

Native acceptance remains Not run: after the owner deploys, refresh readiness on the test Draft
without editing the old Reconciled Plan. If a different active Plan or current ERP stock remains,
its own blocker should still appear. No schema migration is introduced by this follow-up.

## Follow-up: native Run permission API — 29 November 2026

Reported above `fb3763b`: an office user could not read an existing Planning Run despite granted
permissions. The controller called public `frappe.has_permission` with `raise_exception=False`.
That option belongs to its internal delegate; the public v15 wrapper accepts `throw=False`.
The resulting TypeError was caught by the fail-closed hook and became a controller denial.
Source: [Frappe v15.69.2 public wrapper](https://github.com/frappe/frappe/blob/v15.69.2/frappe/__init__.py#L956).

The regression first reproduced an authorised non-administrator's false denial against a strict
fixture with that exact public API signature. The corrected call preserves native Run role,
Company, Trip, captured SO and Customer Site checks, field-level JSON restrictions and per-user,
per-request cache isolation. The default service test fixture now invokes the real Run controller
permission hook on reads instead of accepting arbitrary keyword arguments via a Mock. Existing
Runs need no recreation or data change. No broad permission grant or schema change is involved.

Focused planner/model/office tests passed **75 tests**; the full Python regression command for
this package passed **404 tests**. Native verification remains Not run: after owner deployment, reopen the
existing Run as the affected office user, refresh the Trip comparison and verify allowed/denied
source access on the test site. No live Run or User Permission record was read or changed here.

## Follow-up: accepted customer order after reload — 29 November 2026

Reported above `ea805bb`: accepting a mock changed LIFO but the customer order remained old in
Customer Stops, Order Assignments and Driver Route. The service reordered copied stop rows while
retaining their original child `idx`. Frappe preserves an existing index when assigning a child
table and [reloads children by idx](https://github.com/frappe/frappe/blob/v15.69.2/frappe/model/document.py#L180).
The previous test store kept Python list order and did not model that reload, so it missed the
persisted-order defect. A regression with real saved indexes first reproduced the old order on
reload before the correction.

Acceptance now saves sequential stop indexes and orders the existing SO assignment rows by their
accepted visit, assigning sequential child indexes there too. Relative row order within one stop,
child-row names, stable stop keys, SO Item links/UOMs/quantities and stock remain intact. Native
Trip validation still owns delivery/assignment sequence numbers and LIFO. The real Driver Route
projection and its normal UI refresh use that same saved order. Tests cover index-sorted reload,
three customers, multiple rows for one customer, unchanged save/reload, native form grid refresh,
driver projection/rendering, stock inventory and receipt-only duplicate acceptance.

An already Accepted pre-fix Run is not silently reapplied or edited. A fresh reviewed proposal on
an unused Draft corrects its order through the normal acceptance path; trips with generated
dispatch remain blocked. This recovery is tested with synthetic data. No live Trip/Run is read
or edited, no stock is moved and no schema migration is introduced by this correction.

Verification: **408 Python tests** and **169 Node tests** passed, including the saved-index reload,
three-customer/grouped assignments, actual driver projection and office/driver rendering checks.
The store models native child index behavior; it does not prove real database persistence.
Native acceptance remains Not run:
verify all three views after real server save/reload, exact unchanged SO quantities, reversed
LIFO, duplicate acceptance and an old unused Draft recovery before continuing normal dispatch.

## Native-site acceptance — not run

Record deployed revision, test Company/settings, test Trip/Run, expected/actual results and
references. Use a new single-day Draft and two small submitted test orders; do not alter existing
operating Trips merely to make them eligible.

| Case | Required evidence | Result |
| --- | --- | --- |
| Migration/default off | Two DocTypes sync; old Trips/Customer Sites retain ordinary operation. No new hidden/mandatory-without-default field failure. | Not run |
| Setup/Company/roles | Native User Permissions and Trip/source write/read checks; denied Companies/users cannot request or decide. Run read/list/export cannot expose hidden source JSON or another Trip's history. | Not run |
| Data readiness | Verified depot/customer entrance pins, dated windows and packed grams per stock UOM; exact missing/overweight blocker. Pin edits clear verification. | Not run |
| After-commit worker | New Run Queued, job created only after request commits, short worker returns Ready without Trip mutation; no worker job after a rolled-back request. | Not run |
| Two-visit proposal | All visits once, exact same physical lorry, independent repeated-site visits; native inline comparison usable at tablet/desktop sizes. | Not run |
| Accept/LIFO | Manager reason recorded, only existing stop order changes, same SO Item stock quantities, normal LIFO reversed; one-per-order and consolidated modes. | Not run |
| Concurrent request/edit/accept | Separate DB sessions, duplicate requests/jobs/accepts, source balance or settings edit while queued, no stale apply, no deadlock-driven partial state. | Not run |
| Failure/rollback | Lost reply, timed-out/killed worker, interruption/retry fencing, audit/save failure; one coherent Trip/Run outcome after actual database rollback. | Not run |
| No posting | Compare Manifest, Stock Entry, DN, allocation and Stock Ledger counts/balances before/after all planner actions. | Not run |
| Normal execution regression | Mark Planned, dispatch generation, LIFO picking/loading, site check, submitted DN, required proof and route reconciliation unchanged. | Not run |
| Provider disabled | Manual office planning and existing dispatch still function without planner setup, weights, verification or worker availability. | Not run |

Live Google adapter, Cloud Shell access, worker identity, policy/retention review, paid request
limits and live optimization acceptance remain later work. The mock's estimates are explicitly
simulated and are not copied into the operational Leaflet map. Package L1 acceptance remains a
separate open gate; see [the L1 test record](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).
