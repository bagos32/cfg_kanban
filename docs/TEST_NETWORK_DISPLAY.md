# Network Display — development verification

Date: 2 December 2026. Basic paired display visibility and refresh: **PASS, user-reported**. Full actual-site and Smart TV acceptance remains **pending**.

## Current Guest field-permission correction results

- **158 relevant Python tests passed**, with the pinned native Frappe v15 query
  methods loaded for the field-filter regression; **11 manager UI tests passed**.
- Native v15 field filtering reproduces the previous empty TV projection while
  the office fixture has jobs. The correction projects all ten test jobs across
  three workstations and two SKUs, including Running 1, Ready 2, Waiting 1,
  Blocked 2, Paused 4 and Good / Target 65 / 440. These are fixture values,
  not a copy or modification of the site's production records.
- Tests retain Guest identity, native Company/record rejection, explicit field
  rejection, warm-cache rejection after access removal and stale cache generation
  invalidation. Expressions/aliases/joins/wildcards are unsupported and rejected.
- The user's read-only Administrator console check returned **TV build: 10 jobs /
  Office: 10 jobs** before the fix. That confirms the records exist in the console;
  it does not exercise the standalone Guest field filter. The new regression does.
- No browser code, stylesheet, schema or dependency changes are part of this fix.
  Prior milestone browser results below are historical, not newly rerun here.
- Live comparison after deploying this correction: **Not run**. Refresh the TV,
  compare all pages with the matching office profile, confirm named jobs, statuses
  and quantities, then remove a test approver's field/Company access and verify
  the TV rejects it. Record server commit and both browser identities.

## Earlier milestone 2 offline results

- **148 relevant Python tests passed**, including device-bound render receipts, health classification, worker persistence/history, native v15 cache behavior and existing schema/production queue/vehicle regressions.
- **11 office-manager UI behavior tests passed**: explicit registration/replacement controls, colours, filter request ordering, no overlapping polls, edit preservation, visibility pause and permission clearing.
- **13 browser checks each passed in Chrome and Firefox**, using the native PostCSS/Sass compiled display stylesheet. These add initial/steady render acknowledgements, render-error recovery and hidden-page reports.
- Full HD, 4K and portrait Chrome layouts remain unclipped in the synthetic fixture.
- These tests use fixtures, extracted version-pinned native methods and local browser servers, not a live ERP database/Redis/TV. No live fleet-monitoring acceptance is claimed.

## Earlier milestone 1 offline results

- 21 display security/projection tests passed.
- Relevant combined suite: **113 passed** (display, DocType schema, production queue readiness, vehicle/dashboard regression).
- Built-asset Chrome and Firefox fixtures: **8 checks each passed**: unauthorised pairing-only display, approved production view, escaped/read-only content, pagination, quantity refresh, stale timeout, reconnect and revocation.
- Chrome layout checks: **1920×1080**, **3840×2160** and **1080×1920**; no page/card clipping in the fixture.
- Wide regression run: 2,457 Python tests, 62 skipped, two existing errors; JavaScript 483 passed, 3 skipped, two existing failures. All four were reproduced in the original unchanged checkout: certificate test harness missing `tag_rotation_exclusions`; logistics foundation needs Frappe; direct-return UI harness missing `active_loose_tag`; hopper recovery UI assertion targets an older button structure. These are not silently marked passed or changed here.

Concurrent shared-projection model, single Company/profile/authority, one execution. These are **in-memory model measurements**, not live SQL query counts or server-capacity evidence:

| Clients | Snapshot builds | Model read calls | Wall ms | Model CPU ms | Response bytes |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 14 | 0.60 | 0.47 | 826 |
| 10 | 1 | 77 | 1.62 | 1.83 | 826 |
| 25 | 1 | 182 | 6.97 | 4.84 | 825 |
| 50 | 1 | 357 | 14.16 | 9.35 | 825 |

Warm clients still perform authorization checks. No claim is made that native Frappe issues exactly this many SQL statements, or that production CPU/bandwidth will match these numbers. Measure actual request percentiles, SQL, Redis cache hits, process CPU and network traffic on the test site at the same client counts, including larger profiles, before acceptance.

Repeat targeted checks from the repository with the project's Python/Node runtimes:

```bash
python3 -B -m unittest cfg_kanban.tests.test_network_display cfg_kanban.tests.test_doctype_schema cfg_kanban.tests.test_vehicle_overview cfg_kanban.tests.test_production_queue_readiness
```

Browser runner: `node cfg_kanban/tests/run_network_display_browser.mjs`, with `CFG_ESBUILD` pointing to the installed esbuild executable and `CFG_FRAPPE_NODE_MODULES` pointing to an existing Frappe-compatible build dependency folder if no adjacent Bench is available. The browser fixture compiles CSS through the real Frappe PostCSS/Sass helper and serves the resulting hashed asset. Set `CFG_BROWSER=firefox` for Firefox. These fixtures are local synthetic servers; they never contact ERPNext. Generated screenshots/profiles stay outside the repository.

## Development-site demonstration checklist

Follow [NETWORK_DISPLAY_MILESTONE.md](NETWORK_DISPLAY_MILESTONE.md) for migration, configuration, permissions and pairing. Record site, deployed Git revision, authorizer, browser version, Company, Profile, evidence and result for each step.

1. **Unpaired:** open `/kanban-display` in a separate browser without ERP login. Only branding, code, countdown and connection state appear. Reload resumes the same unexpired request. Wait five minutes; old approval fails and a new code is offered.
2. **Binding:** another browser with only the six-digit code cannot obtain data. Authorize the originating browser. It loads production automatically. Simultaneously approve the same code from two office sessions: one succeeds, only one Device/Credential authorization results. Repeated claim creates no second claim event. Inspect native DB/audit evidence; this locking behavior is not proven by the offline model.
3. **Cookies/API:** use browser DevTools to confirm host-only Secure, HttpOnly, SameSite=Strict and persistence. No credential is in URL, local/session storage, page markup or JSON response. Remove the cookie: direct data RPC returns no production. A valid display cookie cannot use ERP generic document CRUD or operator commands. Check no-store/CSP headers on success and denied responses.
4. **Production:** with real test Cycles/Job Cards at two selected stations, compare visible quantities, status and ordering with the existing floor. Report good/rejected quantities through the existing authorised operator flow; confirm refresh. Test Waiting Input, Blocked, Paused, Completed visibility, missing queue fallback, empty station, multiple active jobs, queue depth and pagination. Polling must create no operational records or stock movement.
5. **Scope:** try Company B / profile B as Company A authorizer. Reject mismatches. Remove Company, Job Card or sensitive field read permission while a snapshot is cached; the next check must clear the screen. Disable the authorizer/Profile. No cached data may bypass rejection. Restore through office controls.
6. **Management:** change assigned profile, columns, theme and scale; verify remote update, pagination and portrait layout. Disable/enable, then revoke, require re-pair, rotate and request reload. Capture actor/time/reason events. Revoked/old credentials must fail; disabled credentials may be enabled while valid; expired credentials require re-pairing.
7. **Recovery:** disconnect network with data visible. It must say reconnecting/stale, then remove details by its configured maximum age. Wait several polling intervals and reconnect. Restart browser and test server restart/temporary failures. Revoke while offline; it clears locally at the deadline and cannot reload protected data. Test page-hide/back-forward restoration and long uptime without stored snapshots.
8. **Network/abuse:** test allowed/disallowed CIDRs, trusted proxy resolution and forged forwarded headers from an untrusted source. Check rate limits without exhausting real devices. Shared NAT setup limits must be understood. Do not trust an entire client subnet as a proxy.
9. **Load:** run 1, 10, 25, 50 actual paired clients on matching and different profiles/Companies. Measure actual aggregation builds, native query counts, latency percentiles, CPU, cache and bandwidth. Confirm permission checks run on cache hits and normal polls do not create SQL heartbeats/audits.
10. **TV:** test actual hardware at distance for 24–48 hours: Full HD/4K/portrait where supported, readable fonts, scaling, full screen via the device's own controls, browser restart, standby/wake, cookie retention, certificate trust, network drop and automatic reconnect. Record unsupported models rather than assuming compatibility.

Full live checklist: **pending**. Only the limited user-reported smoke result below is recorded as passed. Release remains a development demonstration until recorded acceptance.


## Display stylesheet build correction

The first deployed build at `e2a349e` failed because a `.bundle.css` entry imported
`./css/network_display.css`. Frappe v15's PostCSS plugin copies the entry into a
temporary tree; the unresolved relative CSS import then points to a missing file.
Plain esbuild browser coverage had not exercised that step.

The entry is now `cfg_network_display.bundle.scss` with an extensionless import,
matching the existing Kanban bundle. Sass resolves the source before PostCSS moves
its output. The native/public manifest key remains `cfg_network_display.bundle.css`,
so the display template and URL stay unchanged. No dependency or ERP version change
is needed. Normal build/cache-clear/restart is required; no schema change is introduced.

Verification: native PostCSS reproduces the exact old display failure; fixed normal
and RTL assets contain all required display selectors and no unresolved imports;
changing the source changes the bundle hash. Browser checks now load this native
compiled CSS rather than the plain-esbuild result. Live server build confirmation
remains pending; these checks do not represent live ERPNext or TV acceptance.

Build correction verification: **5 native asset checks passed**, including LTR/RTL and source hash invalidation; **113 relevant Python tests passed**. Chrome and Firefox each passed the 8-check demonstration with native compiled styles.


## Standalone page controller / CSRF correction

The `/kanban-display` template remains hyphenated, while its controller is now
`www/kanban_display.py`. Frappe v15's `TemplatePage.set_pymodule` normalizes hyphens
to underscores when discovering Python modules. The previous `kanban-display.py`
was therefore ignored: its no-cache setting and current-session CSRF token were
not supplied. In a browser with an ERP session this can cause native HTTP 400
`CSRFTokenError` before pairing starts. The displayed generic authorization heading
was insufficient to diagnose that failure.

The renamed controller supplies the current native CSRF token and no-cache
context. Native CSRF validation, same-origin checks, HTTPS, device credentials and
Company permissions remain in force. A later `CSRFTokenError` clears operational
data and offers **Reload display page**; it does not repeatedly resend an invalid
POST, change the ERP login, or disable security checks.

Verification includes the version-pinned native `TemplatePage.set_pymodule` and
`HTTPRequest.validate_csrf_token` method bodies: controller discovery, missing and
stale token rejection, and acceptance of the token returned by the corrected
controller. Set `CFG_FRAPPE_SOURCE` to the installed `frappe` package directory to
run these optional compatibility probes. They do not substitute for a full site
request or prove the cause of a particular production/dev HTTP response.

The browser fixture verifies the CSRF header on every display request and tests
an explicit HTTP 400 CSRF rejection, safe data clearing, no retry loop and reload
action. After deployment, clear the site's website/page caches and reload the
standalone page to replace previously cached markup. No schema or dependency
change is required. Confirm the real `display_data` response and resulting pairing
code on the development site; favicon 404s are unrelated.

Bootstrap correction results: **118 relevant Python tests passed**, including the five new page/controller compatibility checks with Frappe v15.69.2 source; **9 checks each passed in Chrome and Firefox**. Live `display_data` HTTP response and pairing confirmation remain pending.


## Guest display delegated-read correction

After successful pairing, the native `frappe.get_list(user=authorizer)` wrapper in
Frappe v15 creates `DatabaseQuery(doctype)` using the current Guest identity. Its
first DocType permission check runs before `execute` applies the `user` argument,
so the display can be denied even though its approving office user has access.

Display reads now set the approving user in the native query constructor. The
query explicitly requires that user's Read permission, including when the Guest
has select-only rights. `ignore_permissions` remains false; native field, Company,
record and permission-query-condition checks remain in use. The HTTP session stays
Guest, and the device gains no ERP login or write access. Office Display Manager
queries for the current office user keep their existing behavior.

Regression probes reproduce the old Guest denial with version-pinned native query
method bodies, then verify the corrected initial identity, unchanged Guest session,
Read rejection after access is removed, select-only rejection and scoped results.
Existing warm-cache Company/record/field rejection tests are retained. Native SQL
execution is still represented by test fixtures in these probes; the existing live
site permission/load checklist remains open.

A paired display with Authorization Required, Disabled or Network Restricted now
asks for office review and keeps polling. It no longer suggests re-pairing as a fix
for those access states. Revoked/expired credentials retain the re-pairing action.

No migration, dependency or ERP permission grant is required. Keep the existing
paired browser and Display record. After deploying/restarting, refresh the display
and confirm its assigned production profile loads. If native Read access is truly
missing, correct it through normal office permissions; do not broaden Guest access.

Delegated-read correction results: **123 relevant Python tests passed**, including the native v15 initial-permission-check regression; **10 checks each passed in Chrome and Firefox**. Live assigned-display verification remains pending after deployment.


## Multiple-TV pairing and explicit replacement

Independent-cookie regression cases interleave three TVs on one source IP, approve
them in a different order, confirm each browser claims only its own approval, and
verify different assigned profiles. Duplicate approval does not activate another
waiting TV. A replacement request without explicit confirmation changes no device
or credential. An explicitly confirmed replacement revokes only that selected
old browser and leaves other TVs active. Sixty independent pending requests on one
IP are supported by the default bounded burst; the next new request is limited.
Reloading an unexpired request keeps its original code and consumes no new slot.

Office-page behavior tests verify that New Display clears identity/replacement
intent; Register New Display cannot replace a selected existing record; Re-pair
requires a checked confirmation and reason; selecting a different display clears
the previous code/confirmation; and duplicate clicks or edits during an in-flight
registration do not switch the submitted target. The display footer now includes
its assigned Device Name as well as Location for physical verification.

Native database concurrency and physical-TV proof remain **Not run**. During live
acceptance, open at least three independent TVs together, approve B then A then C,
and verify each assigned name/profile while the other codes/displays remain
unchanged. Then deliberately replace only A and confirm B/C remain active. Inspect
Device, Pairing, Credential and Event records without copying secret cookies.
No production or stock movement is involved.

Multiple-TV correction results: **129 relevant Python tests passed**, including six independent-cookie pairing regressions; **5 office-manager UI behavior tests passed**. These are offline results, not proof of physical TV or MariaDB concurrency acceptance.


## User-reported live smoke result — 2 December 2026

The user confirms the paired display is now visible and updates. Record **PASS**
for basic live rendering and refresh only. This report is separate from offline
tests; it is not an independently observed agent verification.

The deployed server Git revision, specific Display/Profile, TV/browser model and
number of working displays were not supplied with this confirmation. Record those
before completing acceptance. Correct quantities, Company/permission isolation,
simultaneous multi-TV ownership, revocation, offline clearing, native database
concurrency, load and the 24–48 hour hardware run remain pending. The additional
multi-TV safeguards were still uncommitted when this result was recorded.


## Fleet monitoring acceptance (milestone 2) — Not run on live site

Deploy with migration/build/cache clear/restart. Confirm the minute job
`cfg_kanban.services.display_health.monitor_displays` is registered and the existing
scheduler/workers are running. Record the deployed commit, Company, Profile,
Display IDs, browser/TV models and evidence for each test. Keep prior pairing and
production smoke results separate.

1. Reload the manager and two independently paired TV pages. Check Online is green,
   server contact and browser screen-update times advance, and Snapshot age reflects
   actual aggregation rather than resetting on a cached response. A pre-upgrade TV
   page without acknowledgements must be Stale, with useful reload guidance.
2. Filter Company/Profile/Location/Status, page through records and inspect counts.
   Test a native Company-limited manager: other Companies must not appear in counts,
   detail reads or history. Removing selected-record access must clear its form/history.
   While a list refresh runs, switch filters quickly; an old response must not replace
   the new scope. Type an unfinished pairing code/name; polling must preserve it.
3. Leave the office page/tab; confirm its polling stops. Return and confirm one refresh
   loop resumes. Drop its network temporarily: outdated readings clear, edits remain,
   retries back off. Return network and verify recovery.
4. Hide the TV tab, simulate a fixture render error, or stop successful acknowledgements:
   contact alone must not qualify as Online. Offline/stale TV data still clears at its
   deadline. Reconnect/unhide and confirm a fresh acknowledgement recovers Online.
   Do not change real production records to manufacture an error.
5. Disconnect one TV. After its configured contact deadline the office shows Offline;
   the other TV stays Online. Reconnect. Within the minute sampling interval, history
   should record observed Offline/Online with actor/time. Brief flaps between samples
   may not be recorded. Wait over five minutes with steady health; check saved summary
   fields advance without duplicate transition events or per-poll SQL heartbeats.
6. Configure an assignment/profile change, Disable/Enable, Reload, Revoke and explicit
   re-pair using test devices and reasons. Require Re-pair must show Revoked, never
   Online from an old saved acknowledgement. Verify current permissions on warm data
   and report endpoints, using no Guest grants. The wrong device, expired receipt,
   replay or a pre-Hidden receipt cannot make a new valid screen-update time.
7. Use test credentials near expiry and already expired; check warning colour and
   explicit renewal flow. Inspect last-IP expiry after ten minutes, and confirm IPs,
   raw errors, receipts and credentials are absent from persisted health/history.
8. Repeat simultaneous 1/10/25/50-client measurements with the monitor enabled.
   Record real SQL writes/queries, Redis usage, queue timings, p95 latency and CPU.
   Ensure sampled writes remain app metadata only. Native SQL/Redis concurrency,
   scheduler failures and full 24–48 hour TV operation remain acceptance work.

Repeat the combined suite with `CFG_FRAPPE_SOURCE` pointing to installed Frappe v15
sources (or the version-pinned compatibility-source folder):

```bash
python3 -B -m unittest cfg_kanban.tests.test_network_display cfg_kanban.tests.test_network_display_page cfg_kanban.tests.test_network_display_pairing cfg_kanban.tests.test_display_read_access cfg_kanban.tests.test_display_guest_fields cfg_kanban.tests.test_display_health cfg_kanban.tests.test_display_cache_v15 cfg_kanban.tests.test_doctype_schema cfg_kanban.tests.test_vehicle_overview cfg_kanban.tests.test_production_queue_readiness
node --test cfg_kanban/tests/test_display_manager_ui.cjs
```

The native cache regression uses Frappe v15 `RedisWrapper` methods to demonstrate
that an ordinary missed read retains `None` in the request-local cache. Expiring
snapshot reads now let a waiting request reuse another request's published snapshot.
It verifies this behavior without connecting to Redis; live native load remains pending.


### Native Guest field-filter compatibility probe

The field regression also extracts v15 `apply_fieldlevel_read_permissions`, which
calls `get_permitted_fields` without `user=`. Previous delegated-read tests replaced
`build_and_run` before that native field filter, so they did not catch the stripped
links. The new probe executes the native field filter and the real dashboard/
display builders. Its SQL and flat-column extraction use fixtures; MariaDB and full
HTTP transport remain live-site acceptance work. No session switch, global Frappe
patch or `ignore_permissions=True` is used by the corrected display reader.


## Sales Order Delivery Queue provider — 3 December 2026

The shared provider, permission/cache contracts, responsive renderer and existing
production display regressions passed locally: 183 Python tests, 16 Node UI tests,
16 Chrome and 16 Firefox functional checks. Chrome additionally checked Production
and Sales layouts at Full HD, 4K and portrait sizes. Native stylesheet builds passed
in LTR/RTL. This is fixture evidence, not live-site or physical-TV acceptance.

Use [TEST_SALES_ORDER_DELIVERY_QUEUE.md](TEST_SALES_ORDER_DELIVERY_QUEUE.md) for the
source-specific cases and still-open native SQL, permissions, load and live checks.
