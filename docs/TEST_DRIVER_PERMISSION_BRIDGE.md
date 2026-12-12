# Driver Route permission bridge acceptance

Status: **development implementation; live ERPNext acceptance pending**.
Use test Trips, customers and items. The reported KTRIP-2026-00007 is a reproduction
reference; no live Trip, stock, role, permission or document was changed locally.

## Old-return Item Group and live Item search — 12 December 2026

Working base: `0866c2b`; this increment awaits owner commit/deployment. The
previous input downloaded only the first 100 Item codes, then searched that
local list. A permitted Item beyond that list or a query by Item Name could
appear missing. The new search uses the existing authenticated Trip-bound action
context and returns bounded matches from the complete permitted catalogue.

Live acceptance (pending):

1. After owner migration/build/cache-clear/restart, open **CFG Kanban Settings →
   Customer Return Workflows**. Confirm **Old Customer Return Item Group**
   (`old_return_item_group`) is blank: **All**. No default Products group or
   role grant should have been written. Use a permitted Item beyond the first
   100 by Item code and a distinct Item name, such as `ZZZ-NOODLE` / `RW Noodle`.
2. In the shared Driver Route old-return grid, add a row and search separately
   for the exact code, part of the code and `RW Noodle`. Expect code plus name,
   including the previously missing Item. If more than 25 match, refine the
   query. A typed exact code must rank first even when many Item names contain it.
3. Set the setting to **Products**. Include one Item directly in Products, one
   in a child group, and one in an unrelated group. Reopen the form. Products
   and descendant Items appear; the unrelated Item, disabled Items and variant
   templates do not. Clear the setting and check unrelated active Items return.
4. Try an outside-group exact code through Review and a direct new-intake
   request. Both must reject. Change the configured group between review and
   confirmation: collection must revalidate before creating a case. Existing
   return notes remain collectible with their original Items; no historical
   note is rewritten or refiltered. Check paired-mobile exact-code submission
   obeys the same group policy.
5. Repeat as a limited mirrored terminal with no direct native Item access,
   and as a native-authorised Driver Route user. Native Item access and both
   mirrored/executor Item Read, including restricted Item Name fields, remain
   upper bounds. Revoking Trip/Company/assignment/return scope or Item Read must
   block the next relevant request. No native `frappe.client` Item lookup should
   be sent by the new grid control.
6. Search rapidly, switch between rows, choose an Item while a query is pending,
   remove a row, close the form and switch Employee/page. No late reply may
   overwrite another query, selection or operator's form. Search must not grab
   scanner focus, clear manually entered quantities or create a return case.
   Check both inline row editing and expanded row editing on actual devices.
7. Review and confirm one valid return, then retry/read its original outcome.
   Expect one existing-workflow Temporary Return Note, preserved stock UOM and
   no receipt/credit posting or new catalogue-only business transactions.

Local validation: **397 Python tests passed** across collections, Driver bridge
and actions, direct returns, permission bridge, schema, DN defaults, stop documents
and Mobile Phase 1. **154 Node test entries passed** for route/actions, bridge and
mobile print regression. Added checks cover the >100 Item/name case, exact-code
priority, group/subgroup filtering, All default, active/non-template restrictions,
source field Read, group changes at save, existing-note preservation and delayed
UI replies. These use offline ERP/permission/DOM doubles. Deployed Frappe grid,
database, private-worker latency and tablet/scanner checks remain pending above.

## Mirrored old return and response time — 12 December 2026

Working base: `a657f06`; this increment awaits owner commit/deployment. The
reported return-form error was native `frappe.client.validate_link` refusing
Location Read/Select for the terminal ERP login. Do not grant a direct ERP manager
role to pass this test.

Before-change read-only timing evidence: twelve completed Driver Bridge Jobs,
`DBJ-00096`–`DBJ-00107`, showed **0.68–1.38 s queue wait** and **0.31–2.79 s
execution**. Those values do not include all browser/network/polling time, nor do
they establish timing for unrelated mirrored adapters.

### Live acceptance (pending)

1. Deploy by the owner workflow, rebuild/clear cache/restart, and reload the
   affected browser. Keep a limited terminal ERP login with no direct Location
   Read/Select. Scan an authorised driver/assistant with existing Company-scoped
   Customer Delivery and Customer Return authority. Use a disposable Planned
   Trip whose route is In Progress and customer inspection Location is configured.
2. Open **Collect Old Customer Return**. Expect Location, Item and Batch
   Autocomplete inputs without `frappe.client.validate_link` or native Desk search
   calls for those fields. The site's saved Location is prefilled; touch-select,
   type and scan readable exact names. Check a code outside the first 100
   suggestions is accepted as input and reaches server review.
3. Review valid stock-UOM quantities, then issue one Temporary Return Note. Expect
   the same Trip/customer/collector and no Stock Entry or credit. Reconcile/retry
   the original request and confirm no duplicate return claim is created.
4. Try a disabled Location, another Company's Location, denied Item/Batch, and an
   invalid code. Review/confirmation must reject them. An active readable shared
   Location without a Company remains valid. Removing mirror/executor source
   Read, Trip assignment or Company scope must block the next relevant request.
5. Verify no private-worker result can create or edit Location. Test a native ERP
   Driver Route user: their Location/Batch Links and native access checks remain;
   Item uses the live catalogue described in the later Item Group increment.
   Direct ERP forms/lists/REST stay denied for the limited terminal login.
6. Delay the short worker deliberately on a development site. Expect visible
   **Driver access** phase and elapsed seconds in the toolbar/action, clearing
   when done. Existing denial/error messages must remain visible. Switch employee,
   Trip or page while pending: no previous identity's data or form is reopened.
7. Open/refresh the same route context concurrently. Only identical in-flight
   safe reads share transport; a later refresh fetches fresh data. Double mutation
   attempts still use their normal independent transport/idempotency gates.
   Perform a write then refresh; it must not join an older pending read.
8. Revoke assignment or Trip Read while a Job waits: even status access must be
   denied. Change a relevant source/field permission while pending: no completed
   payload or error may be released under the former fingerprint. Worker checks
   remain active. No role, user-permission or operator-session writes are added.
9. Repeat the same sample actions on the affected tablets/phones and compare
   queue, execution and click-to-result times. Record method, device, deployed
   revision and result. Keep other mirrored screens separate in the measurements;
   this is not a declaration that every adapter's latency is resolved.

Local regression: **339 Python tests passed**, covering collections, Driver
bridge/actions, direct intake, permission bridge, schema, DN defaults and stop
documents. **150 Node test entries passed**, including the standalone Driver
bridge suite's **21 checks**, route/actions and mobile print regression. Checks
exercise real functions/controllers with offline permission/ERP/DOM doubles.
Actual Frappe Autocomplete rendering, MariaDB, private workers, scanners and
after-change live timing remain site/device acceptance checks.

## DN defaults and automatic customer documents — 12 December 2026

Working base: `84d42c1`. Changes pending owner commit/deployment. The reported live
case is `KTRIP-2026-00008`, Golden Choice, source `MAT-DN-24482`, checklist tasks
`KSD-2026-00024`–`KSD-2026-00026`. Read-only diagnostics found all three Pending,
with `DBJ-00089/00090` denied at **Customer Stop Document Prepared** Event insertion,
followed by `DBJ-00091` failing because the queued Draft Invoice was not available.
No live document, Task, permission or printer was changed by local development.

Setup and acceptance (development site; pending):

1. Assign a driver and one assistant to a disposable Trip. Link one enabled,
   non-group ERPNext **Sales Person** to each **Employee**. Use existing native
   or mirrored Sales Person Read/Select and private-executor rights.
2. Complete the normal delivery goods/retag checks. In **Confirm document details**,
   verify required Posting Time is current site time and Sales Team is lead **55%**,
   assistant **45%**. With two assistants, expect **40/30/30**; lead alone **100%**.
3. Change the time and shares before confirming. Check the created DN's saved data.
   A total other than 100% still fails gateway validation. Check an existing draft
   and an already populated team; no automatic overwrite should occur.
4. Remove/duplicate/disable one Sales Person mapping or deny selection. Expect a
   blank row, its share retained and visible guidance. Unrelated people, commission
   rates and targets must not appear in the suggestions. An assistant opening the
   form must still see the assigned driver as the lead row.
5. Simulate an uncertain DN response. Retry/read back the original action: its
   original time, shares, session pin and event identity remain unchanged. Repeat
   the defaults once through Open Route sales and paired mobile Driver Route.
6. With generic **CFG Kanban Event Create** denied, enable the customer's automatic
   Draft Invoice and DN/Invoice print tasks. Complete the stop. Expect one Draft
   Invoice and source-linked print jobs plus attributed **Customer Stop Document
   Prepared** events. Retry tasks: no duplicate Invoice, print job or audit append.
   Invoice/print permission denials must still block before that audit.
7. Deny an automatic step deliberately. Expect the named failure and its reason
   to stay visible; no automatic advance into another task. Only deliberate
   Continue/selected-task execution resumes. Unknown requests remain locked for
   their original retry/readback. No printer handoff is automatic on failure.
8. Block the post-delivery panel launch by a busy/stale route or changed selected
   customer. Expect a visible pending-documents recovery notice. Changing operator,
   Trip or page must not open/return the old customer's private document panel.
9. Recover the reported Trip after deployment through its existing checklist;
   do not recreate its DN or delete bridge Jobs. Check both paper-copy handoffs
   and the original Event's Employee, session and terminal attribution.

Local tests exercise actual service/controller code with permission/ERP doubles
and an offline headless browser. Native ERP posting, MariaDB rollback, actual
Sales Person mappings, paired phones and physical printing remain site checks.

Recorded local verification: **392 Python tests passed**, including 14 route-default
tests, current Driver actions, stop documents, bridge, printing, invoicing, route,
fulfilment and schema coverage. **149 Node test entries passed** (including the
standalone Driver bridge/recovery suites), plus **181 offline Chrome browser checks**.
The browser checks cover a named/visible automatic invoice failure, no advance to
another task or printer handoff, explicit Continue, original unknown-request
recovery, one Draft Invoice and two individually confirmed copies of each document.

## Driver print list, colours and reason guidance — 5 December 2026

The available-document list now uses the same authorized source array, labels
and numbering as the Document selector, including custody labels and stock tags.
Automatic customer tasks retain their existing statuses and behavior. List
selection prepares no print. The source catalogue adds only a current boolean
reason hint for previously printed tags; server preparation rechecks the real
source and reason even if the hint is stale or absent. No permission is granted
by the hint, document list or colour.

Controls have scoped green (ready Print / initial browser pairing), blue (paper
confirmation) and orange (unknown outcome) styling. Re-pair Browser keeps its
existing style. Missing reprint/retry/closure reasons highlight the reason field
and bottom scanner help in dark orange, arm the reason input, and display the
explanation beside the scanner. Focus restoration uses preventScroll, followed
by targeted scrolling to the bottom guidance. It does not silently scroll to the
page header. No replacement job or request is sent for a locally missing reason;
existing unresolved requests remain frozen for their normal recovery.

Offline coverage checks matching list/dropdown contents, late-added and removed
sources, selecting a custody label, HTML escaping, Draft labels, real computed
button/help colours, visible bottom guidance, scanner entry and warning clearing,
missing-reason request counts, server reason enforcement, paired/unpaired states,
copy handoffs, session expiry and original-job recovery.

Local verification: **282 Python tests passed (12 skipped; 294 run)**, **167 Node test entries passed**, and **176 print-flow plus 23 pairing browser checks passed in each of Chrome and Firefox**..

Live-site follow-up after deployment/build: reload Driver Route as the limited
terminal user; check custody label and stock tag appear in both lists, test touch
and scanner selection, and compare green Print / blue Printed / orange Unknown.
Check initial Pair Browser is green and Re-pair retains its prior style. On a test
printed tag or uncertain segment, leave Reason blank: verify dark-orange bottom
guidance stays visible and no new preparation occurs. Enter it by scanner and by
touch, then verify the normal reviewed print flow. Repeat on the Android tablet
and with the installed ERP theme. Live device/printer acceptance remains pending.
No DocType or custom-field migration is introduced; publish matching code and CSS
through the normal app deployment workflow.

## Print segment audit and handoff feedback — 5 December 2026

The live DBJ-00017 diagnostic failed in `events.record` on native Event Create
while executing Record Print Segment. The action had no ready handoff link.
The `.css.map` warnings did not cause that permission denial. This identifier is
reproduction evidence only; no live records were changed during development.

The print service explicitly appends its controlled audit after its existing
checks, keeping `system_generated=False` and actual operator/session/terminal
attribution. No Event DocType permissions or roles change. The stock-tag print
counter has the same audit correction after its native Print check. The Event
helper's default permission behavior and unrelated Event callers are unchanged.

The original segment-audit and tag-print tests reproduced native Create denials
before the change. Actual segment/event functions now run through the offline
queued bridge fixture with no Event Create permission for either identity.
Coverage verifies one append on duplicate requests, preserved actor and job,
revoked job Write rejection, and rollback/reconciliation on failed audit storage.
Source, Company, owner, operator-complete, sequence and reason checks remain.
No Movement Manifest, Stock Entry, Delivery Note or stock movement is created.

A separate reproduced client issue hid errors from a post-success browser
follow-up behind the preview message. The controller now reports those errors
without changing its Recorded receipt or automatically resending. The print
panel shows the error, preserves its job, and brings a successfully signed
handoff into view after restoring scanner focus. Offline Chrome and Firefox
cover signing failure, same-job reasoned recovery, visible feedback and separate
copy handoffs. This client case is additional coverage, not the diagnosed cause
of DBJ-00017.

Local verification: **280 Python tests passed (12 skipped; 292 run)**, **146 Node test entries passed**, and **163 offline browser checks passed in each of Chrome and Firefox**..

Development-site acceptance remains pending: deploy matching code/assets,
restart workers, fully reload as Shah and resume the original unfinished KMP job.
Verify preview signature, handoff preparation, Label Bridge launch and physical
paper confirmation for each copy without granting Event Create or ERP manager
roles. Repeat Invoice and stock-tag printing with test data, then verify a denied
permission still blocks the operation. Check the recorded Event actor/outcome and
that retry does not duplicate jobs or stock/accounting documents. No schema or
custom-field migration is introduced; use the normal app deployment workflow.

## Bridge-authorized DN signature preview — 5 December 2026

The reported native signature-image GET returned HTTP 403 after bridge print preparation.
The driver browser now resolves that reference through a fixed, read-only bridge operation
bound to its exact active KMP job and current operator. Native ERP printing keeps its original
GET authorization. No HTTP request impersonates the private execution user.

Coverage includes native-terminal DN denial with successful assigned bridge access, revoked
assignment or mirrored Media Read, exact Trip/job/DN/Company/owner, ended jobs, changed source,
proof/session/media mismatch, stale image versions, invalid MIME/size and inactive credentials.
The client/server API allowlists must match exactly. Browser checks cover a direct private-S3
download without ERP cookies/referrer, unchanged frame hashes, legacy segment replay, denied
signature recovery, scanner focus and visible errors without a duplicate job or paper handoff.

Local verification: **226 Python tests run successfully (12 skipped)**, **114 Node test
entries passed**, and **156 offline browser checks passed in Chrome and in Firefox**.
The facade script also reports its eleven individual checks. Syntax and exact client/server
operation allowlists match. These tests use simulated records, image downloads and printer
handoffs; they do not establish live ERPNext/RQ/S3/Android printer acceptance.

Live-site follow-up: deploy matching code/assets, restart workers, reload Driver Route as Shah,
and resume the original unfinished DN job. Verify the signature appears at the bottom and each
copy still needs its own handoff/confirmation. Check actual S3 CORS and Android/Label Bridge
paper output, then verify reassignment/evidence-permission rejection and ordinary ERP printing.
Keep source-map CSP warnings separate from image/stylesheet failures; CSP remains unchanged.
Live S3/printer acceptance: **pending**.

## Field-level print denial — 5 December 2026

The development-site diagnostic for DBJ-00003 reported a denied Prepare Mobile
Print for a Delivery Note because `ignore_pricing_rule` lacked mirrored Read at
permission level 1. The failed attempt prepared no new KMP record. Existing
Operator Confirmed jobs remain historical records, not resumable unfinished jobs.
These IDs are reproduction references only; local verification uses test data.

The targeted correction retains the field gate, including unchecked/zero values.
It gives the driver fixed guidance about field-level Read and the existing Job
reference. The private diagnostic includes restricted DocType/field definitions
and levels without values. Arbitrary permission errors retain their existing
generic public message, and normal ERP permissions remain unchanged.

Focused regression coverage checks parent and child restrictions, a level-1
Read-only grant without Write, native terminal denial, public/private diagnostic
separation, and prepare/preview rejections without a print job or ERP movement.
Local verification: **186 Python tests run successfully (12 skipped)** and
**91 Node test entries passed**, including the existing bridge facade, printing,
driver action and operator-session checks. The facade script additionally reports
its ten individual checks. Python syntax checks passed. No live-site mutation,
physical printer, Google request or stock/accounting movement was used.

Development-site follow-up: review every field at Delivery Note level 1 before
authorizing that Read scope on the mirrored Role/private execution user. Refresh
Driver Documents and verify a fresh preparation succeeds with the intended native
format and proof signature. Repeat a denied print using an unapproved level and
confirm the actionable message, office-only field definitions and absence of a
new KMP job. Live field-permission correction and successful printing: **pending**.

## Local verification

The real bridge/route/action functions run against offline Frappe/permission/cache
adapters. Coverage includes the blank Stop Cancelled By denial, lead and assistant
opening, assignment-filtered listing, Company restrictions on root/secondary
DocTypes, role/flag revocation, native executor permission limits, field levels,
HTTP-worker rejection, encrypted token-free queue inputs, native permission
preservation, private read storage, Start Route idempotency, rollback and
reconciliation. Browser tests exercise the actual page-local RPC facade, original
request identity, result polling, operator/page switching, callback handling,
permission errors, expiry and browser pairing separation.

Regression suites include Driver Route, Trip team/GPS, journey, mobile print,
Label Bridge pairing, existing mirrored Action Cards, Item packed weights and
related logistics. Existing unrelated baseline failures remain documented in
TEST_PERMISSION_BRIDGE.md; they are not changed to make this package pass.

## Local run record — 4 December 2026

- Driver adapter: **56 Python tests passed**; **10 client facade checks passed**.
- Existing Driver Route UI: **49 checks passed**.
- Python regression discovery: **2,674 tests run successfully, including 76 skips**;
  three documented baseline failures excluded.
- UI regression: **50 files / 457 Node test entries passed**, excluding the two
  unchanged baseline failures reproduced before this package. Script-based suites
  also print their own individual checks inside those Node entries.
- Python syntax, changed DocType JSON/field order, fixed server/client API allowlist,
  denial-hook bindings and JavaScript syntax checked.
- No live ERPNext site, ERP stock, Google request, private S3 object or printer used.

## Development-site setup

Follow [the setup guide](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md). Use a limited
terminal User with Kanban Terminal and no ERP manager roles, Employee audit User
Permissions that reproduce the original blank-field denial, two Companies, lead,
assistant and unrelated driver profiles, a separate private executor and a custom
native ERP Role with only the reviewed DocType rights. Keep direct Office/ERP
permissions unchanged.

Record the exact deployed revision, role definition and affected source IDs.
Repeat with both strict User Permissions and the site's actual Company scope.

| Case | Expected result | Result / evidence |
|---|---|---|
| Flag off | Existing native listing/open/actions unchanged | Not run |
| Blank optional audit Employee | Assigned bridge driver opens Trip with empty Stop Cancelled By; direct native ERP read still behaves as before | Not run |
| Lead / assistant | Both list/open assigned Trip without individual Employee permission grants; current native source/proof rules apply | Not run |
| Unassigned / removed / replaced | Cannot list, open, act or fetch old result through page or bridge APIs after next request | Not run |
| Two Companies | Separate matched Role rows work; other Company and applicable terminal/executor Company restrictions deny | Not run |
| Role definition | HR Manager without Trip Read stays denied; a custom native Role with required rights works; changing native definition takes effect | Not run |
| Role/flag/session revocation | Queued work and child ETA delegation stop; read errors retain valid login | Not run |
| Field levels / ownership | Restricted parent/child values are not returned/written/printed; if-owner rules use original terminal user | Not run |
| Lead-only / Supervisor | Assistant cannot add assistants; role selection alone cannot approve cancellation/resequence or release refused goods | Not run |
| Start / delivery | Existing loaded manifest, tagged/untagged quantities, stop QR, scanning, DN/proof feedback and completion remain required | Not run |
| Partial refusal / old returns | Existing outcome, held stock, custody and QC paths retained; no duplicate receipt/credit | Not run |
| DN / Invoice posting | Native permission, mandatory fields, Company, controller, stock and submit-policy checks run normally; Draft is not submitted feedback | Not run |
| Print / pairing | Same tablet/Mac pairing belongs to actual ERP user/browser; scoped ticket rejects other source, browser, Company or removed operator; one-copy handoff/retry unchanged | Not run |
| Native links | Office form/list/report/REST/export and normal ERP printview have no extra rights from mirror assignments | Not run |
| GPS | Start/share/stop on assigned device; lease, inactivity, operator replacement and stale-location behavior retained; revoked bridge role stops access | Not run |
| ETA child | No raw QR token queued; original actor attribution; fixed request/budget identity; recheck before/after provider use; mock provider only until approved test | Not run |
| Duplicate/concurrent requests | Same event returns one result; two devices cannot bypass an unfinished action; no duplicate DN, Stock Entry or stock ledger posting | Not run |
| Interrupted worker / lost response | Durable fence, original receipt reconciliation and supervised void retained; no fresh posting on polling/timeout | Not run |
| Read frequency | Read and GPS telemetry receipts expire in Redis; no permanent SQL Job per route refresh/location push; no ERP stock/doc movement from route reads | Not run |
| Failure / restore identity | Native error rollback, safe public message, private diagnostic, worker identity restored; no global browser role/user change | Not run |
| Other Kanban panels | Production, replenishment, Office, Logistics and Action Card native/default flows remain functional | Not run |

Use a real Bench/RQ worker, database transactions and two browsers/devices for
concurrency/late-response tests. Inspect the native document docstatus, stock ledger,
Driver event and Bridge Job together. Review custom ERP controllers and Print
Formats for external side effects/data access before enabling production use.

## Execution record

- Site / deployed revision: —
- Testers / date: —
- Test Role / Company / lead / assistant / terminal / private executor: —
- Direct native permissions before/after: —
- Trip / Plan / Session / native ERP / Job / event evidence: —
- Accepted exceptions / remaining blockers: —
- Acceptance decision: **Pending**

## Child-document regression — 5 December 2026

The production-style role selector now receives fixture child objects supporting
attributes and `.get()` only, with no dictionary subscription, rather than only
dict subclasses. Both the administrator permission inspector and the shared
Driver/DocType Action paths must accept these rows. Company, all optional scopes,
active Roles, reserved Roles and inclusive validity dates remain enforced.

Verify on the development site: **Check Mirrored Permissions** for HR-EMP-00089,
IJVALAI SDN. BHD., CFG Kanban Delivery Trip and **Customer Delivery** returns a
permission preview without TypeError. A role row scoped to **Logistic / Driver**
must not match the Driver's **Customer Delivery** context. No permission grants,
role renaming, session changes, ERP posting or migration are part of this fix.
Local verification: **280 Python regression tests passed**, plus **10 Driver bridge**
and **9 generic bridge** client checks. The original Document-row TypeError was
reproduced before the correction. Live-site result: **Pending**.

## Shared login / map refresh regression — 5 December 2026

A hidden native Logistics or Service Task poll previously synchronized a newly
scanned Driver credential before checking page visibility. Its native permission
failure could then delete the shared credential. Local tests reproduce that loss
and the late-load variant under native document read denial. The correction moves the page/visibility gate ahead of synchronization,
checks route/token/load identity before accepting late results, and separates
permission/read errors from real authentication failures. No ERP permission,
operator timeout, session schema or stock logic is changed.

Repeat on the development site using the limited Shah ERP account:

1. Open Logistics and Service Tasks, then Driver Route in the same Desk browser.
2. Scan HR-EMP-00089 once and open an assigned lead/assistant Trip.
3. Leave Driver Route visible for 45 seconds (below the minimum one-minute idle
   timeout) and verify that the operator and permitted route remain available.
4. Switch between the three pages. A native panel permission rejection must not
   sign out Driver Route; no cached unauthorized work is shown.
5. Zoom using the mouse wheel, refresh, select another customer, and switch Trip
   or operator. No `_leaflet_pos` or `classList` error should occur from a removed
   map; an ordinary refresh keeps the current map viewport.
6. Remove Trip assignment or mirrored Read: data/actions are rejected without a
   new native permission grant. Actual expiry/profile deactivation and explicit
   logout must still reject the next active request and require identification.
7. Verify scanner focus, unchanged pending-action identity, Company scope and
   direct ERP document denials. Do not post or move stock to test login retention.

Local Node tests use actual panel/controller/map functions with offline adapters.
The optional `run_delivery_map_lifecycle_browser.mjs` uses an existing local
Playwright/Chrome installation and installed Leaflet JS/CSS selected by
`CFG_LEAFLET_JS` / `CFG_LEAFLET_CSS`; `CFG_PLAYWRIGHT_PACKAGE` can select an existing
Playwright package path. It installs/upgrades nothing and blocks browser network
requests. A local pre-fix map source can be selected with
`CFG_BASELINE_MAP_SOURCE` to compare the original callback errors. Vendor files
are test inputs only and are not shipped as a new dependency.

Local verification: **185 Python regression tests passed** and **51 UI files /
479 Node test entries passed**, excluding the two unchanged baseline UI failures
listed in TEST_PERMISSION_BRIDGE.md. The Chrome fixture passed eight real map
zoom/refresh/teardown cycles with Leaflet 1.6.0 and 1.9.4; the original source
reproduced `_leaflet_pos` errors, and the corrected source reported none. Native
map and fixture callback tests cover the removed-pane/zoom-transition case.

Live-site result after deployment: **Pending**.


## Server-confirmed automatic sign-out — 5 December 2026

The live report persisted after `539be66`. The affected browser confirmed the
updated Driver controller was loaded and the shared credential was absent. A
`storage` event reported a deletion originating from `/app/cfg-kanban`; the
operator reported only one visible tab, so the exact script/document context is
not claimed as identified. The navigation toggle itself only uses Desk routing.
The server inspection then showed KOS-01525 still **active**, with no end reason
and a one-hour expiry. Older sessions ended as **Operator Switched** at subsequent
sign-ins. This confirms a browser-side loss of a valid credential, not the
server's inactivity timeout. No live records were edited during diagnosis.

The remaining native/shared panels had unsafe sign-out handlers: ordinary
permission errors could delete the global credential, and inactive/late requests
could affect a newer login. Those guards remain part of this correction.
Automatic sign-out now also requires a separate, authenticated server health
response confirming a known inactive condition. Driver Route, Logistics, Service
Tasks, Production restoration, Trip Handover, Follow-on Trip and Customer Return
QC use the same helper delivered in the existing content-hashed field UI bundle.
Missing assets, an older server endpoint, malformed responses, network failure or
a denied health check never count as proof of an invalid login. No valid token is
restored after deletion; explicit logout/operator changes remain immediate.

`operator_session_health` reads only the supplied credential's state under the
real terminal user, using a hashed lookup and terminal ownership checks. It
requires existing Kanban terminal authorization and does not return tokens,
Employee identities, roles or document data. It neither renews activity nor
closes/creates a session. An active response grants no action/Company/document
permission. Every normal operation retains its native/bridge checks. Expiry,
profile deactivation, terminal mismatch, disabled development bypass and closed
or switched sessions remain invalid. A delayed result is discarded after a
page/operator change. Pending posting/reconciliation identities are preserved.

The browser keeps only a recent informational end code, fixed panel name and
time to explain a confirmed sign-out on another Driver page. No credential,
request payload or customer information is stored in this note. It is never an
authorization source. Denied work is scrubbed and actions remain blocked while
a read is stale, even when the operator identity is retained.

Local verification:

- **193 Python tests passed**, including eight executable health-service cases.
- **53 relevant UI files / 528 Node test entries passed**; the two unchanged
  baseline failures documented above remain excluded.
- The isolated Chrome runner `run_operator_session_browser.mjs` passed with two
  same-origin localhost pages. An expiry-like workspace rejection retained an
  active login; confirmed deactivation emitted the real cross-document storage
  event and readable reason; explicit operator change remained effective.
- The Chrome fixture uses synthetic credentials, a fresh test browser profile,
  local simulated read services and blocked external traffic. It installs
  nothing and never connects to an ERPNext site. An existing Playwright package
  can be selected using `CFG_PLAYWRIGHT_PACKAGE`; `CFG_CHROME` selects Chrome.
- JavaScript/Python syntax checked. No permissions, stock, Google requests,
  private S3 objects, printers or live documents changed.

Development-site acceptance after normal deployment/build/restart:

1. Reload every open page/window of this development site once, so old in-memory
   panel handlers are replaced. Keep Shah's ERP roles and mirrored permissions
   unchanged for this test.
2. Sign in to ERPNext as Shah and scan the HR-EMP-00089 operator once. Wait 45
   seconds in Driver Route and Logistics; switch using the existing toggle and
   visit the workspace. The same valid credential must remain available.
3. Repeat a permitted lead/assistant Trip read and a denied native panel read.
   The denied panel must show its error without deleting the valid login.
4. Check the new health method as the same logged-in terminal: an active result
   contains only the versioned health protocol/status, does not change session
   activity/expiry, and grants no native DocType access.
5. On disposable test sessions only, verify real expiry/deactivation and explicit
   Change Operator. A delayed read/health response cannot clear the replacement
   login; unknown pending deliveries/prints/follow-ons retain their original
   request identities. Record source IDs, deployed revision and scanner results.

No new DocType, custom field or schema migration is required. The existing app
build must publish the updated hashed bundle and the web/worker code must be
restarted together. A stale third-party/unupdated page can still delete browser
storage; the helper deliberately does not override Storage or resurrect a login.
If the issue persists after all pages reload, capture that exact caller rather
than adding broad ERP/mirrored roles.

Live-site result for this correction: **Pending deployment and repeat test**.


## Optional Warehouse probe and mirror identity hint

Working base: `538dca0`, 11 December 2026. New code is pending owner commit and
site deployment. **365 backend tests and 105 Node test entries passed**, including
the new quiet-probe/configuration-hint checks, existing Driver bridge tests and
52 Service Task UI assertions. Python/JavaScript syntax and scoped added-line
whitespace checks pass. These are offline ORM/RPC/DOM tests; native
ERP/browser/scanner checks remain site acceptance. No live user roles,
Company restrictions, stock or transactional records were changed locally.

The reproduced code path was the selected Warehouse revision probe after a
Warehouse Operations/lorry Location Card scan. It used a throwing native Read
check under the browser ERP user. A profile with mirrored roles can validly lack
that native grant. The patch gates only this optional probe and adds an
informational configuration hint; it is not a full shared Logistics bridge.

One existing vehicle-overview test failed unchanged on the working base because
it predated Service Task Floor profile visibility. Its expectation now verifies
all four Sales Order/Task Read combinations against the shipped dashboard filter,
while still refusing a production view for a Stock User. No dashboard permission
or production query was changed by this correction.

| ID | Test | Expected | Site result |
| --- | --- | --- | --- |
| MW01 | Sign into ERP as a limited Kanban Terminal, scan a named operator with mirrored ERP roles, then scan a warehouse/lorry Location Card. Wait through multiple safe-refresh intervals. | No recurring native Warehouse permission popup from the revision probe. Existing permitted work stays available and operator identity remains signed in. | Pending |
| MW02 | Deny native Warehouse Read, call the authenticated revision endpoint with a known Warehouse and inspect server-side read counts safely. | `stock_revision_available` false; no application stock-document fetch beyond native permission evaluation and no Warehouse stock marker query. No roles, User Permissions, stock or session activity writes. | Pending |
| MW03 | Grant an appropriate native Read in a test account, then revoke it while the Warehouse view is selected. | Existing same-Company/Warehouse markers work when allowed; revocation changes the opaque revision and quietly removes that marker scope. | Pending |
| MW04 | Try an expired/ended/wrong-terminal operator session, a genuinely denied posting, and a direct ERP Warehouse form/API. | Authentication/action/native access remains denied by existing rules. The optional-probe fix grants no bridge or ERP authority. | Pending |
| MH01 | Configure valid Company/Role rows on an operator; open Logistics, compact Logistics identity, Driver Route, Production and Service Task Panel. | Small Mirror configured badge beside identity; tooltip describes per-operation checks. No private executor, role/Company names, credentials or business values appear in the hint. | Pending |
| MH02 | Try a plain operator, then remove mirrored rows and normally refresh identity. Switch users while a request is delayed. | Plain profile has no badge. Removed/superseded identity cannot retain the old hint/data through a late reply. | Pending |
| MH03 | Use expired, disabled or narrowly scoped mirrored rows. | The badge remains configuration-only and says neither active nor authorized. Real adapters continue rejecting out-of-scope/expired/disabled roles. | Pending |
| MH04 | Invoke an unadapted shared Logistics stock action with only a mirror assignment. | Its real native requirements remain enforced. No global permission hook, browser role elevation or message suppression is introduced. | Pending |


## Native supervisor coexistence regression — 12 December 2026

The Company Driver Route flag previously forced every browser request into the
mirror adapter, even when a native-authorised supervisor had no matching mirror
row. Reproduction: native Trip Read passed and the original route projection
succeeded, but the page dispatcher raised “Assign a current mirrored ERP Role
for this Trip Company”.

The page dispatcher/list now permit the original native workflow when no mirror
matches and the actual HTTP terminal has native Read on the exact Trip and its
Company. All normal operator, assignment, Company and action checks remain. A
matching mirror keeps precedence, and its failures never trigger native retries.
No private worker/result or paired-mobile operation can use this native route.

| Case | Expected | Live result |
| --- | --- | --- |
| Supervisor with native rights, View All, no matching mirror | Lists/opens permitted Trips with the original ERP identity; no bridge job or identity switch | Pending |
| Native lead / assistant | Lists/opens assigned Trip; original permitted actions work | Pending |
| Native driver removed from Trip | Next list/read/action denies access | Pending |
| Native supervisor without View All | Remains limited to actual driver/assistant assignments | Pending |
| Native Trip record or Company Read denied | No private-executor fallback and no data | Pending |
| Native linked source denied | Original source error remains; no retry in worker | Pending |
| Native operator Start/Complete disabled | Original action flag blocks the operation | Pending |
| Matching mirror with insufficient Read/Write | Existing bridge denial remains even when native rights exist | Pending |
| Queued/completed bridge job loses mirror role | Job/result remains denied; no switch to native execution | Pending |
| Unfinished bridge mutation | Native mutation is blocked by the same Trip lock and Queued/Running/Needs Reconciliation fence; read/review stays available | Pending |
| Paired mobile / GPS device / background worker | Existing mirror and device gates unchanged | Pending |
| Slow native response while switching employee/page | Old result is discarded and current identity is retained | Pending |

Automated coverage: 19 additional Python cases run real dispatcher/list/route and
Start Route functions with offline native permission adapters. Four additional
client cases cover direct native DTOs, late responses and unchanged native GPS
lease publishing in the background. The related regression suite passed 579
Python tests and 41 JavaScript runner tests; the focused Driver client script
contains 15 checks. Record the deployed
revision, ERP login, scanned Employee, Trip and actual live results above before
accepting the reported site case. No live server was changed by this code review.


## Unfinished DN resume and native Check defaults — 12 December 2026

Working base: `69cb406` plus the pending fix. Record the actual deployed revision
and live outcomes below. No stock or delivery records were changed by local tests.

Reported source evidence:

- Dispatch Plan: `DPL-2026-00033`.
- Customer-scoped session: `KDS-2026-00020`, `Awaiting Confirmation`.
- Customer Dispatch Stop: `RST-2026-20706`; no linked Delivery Note.
- `Delivery Note.ignore_pricing_rule`: Check, permission level 1, default `'0'`;
  the unsaved builder preview reported `None`.
- The Driver bridge hook interpreted the native insertion default zero as a
  restricted field change. Frappe's native insertion fills defaults before its
  before-insert hooks ([v15 insertion/default handling](https://raw.githubusercontent.com/frappe/frappe/v15.69.2/frappe/model/document.py)).

### Live acceptance

1. Deploy/build/cache-clear/restart by the owner-managed workflow. Keep the actual
   limited terminal ERP login, existing mirrored role rows and private executor;
   do not grant level-1 Write or a direct Stock User/manager role to work around
   the disabled default. Sign in with the authorised operator credential.
2. Open the actual assigned Trip in **Driver Route**, select the customer linked
   to DPL-2026-00033 and click **Open existing delivery · DPL-2026-00033**.
3. Verify Driver Route stays open and its action panel targets
   **KDS-2026-00020** at the correct stop. Opening must not create another session,
   DN, ERP Command or stock movement. A blank root Plan session is permitted for
   per-customer consolidated work; keep its stored root link unchanged.
4. The next step for the reported state should be the existing product-check
   gate if required, then **Create Delivery Note**. Check displayed quantities,
   UOM, customer and any mandatory ERP inputs. Confirm once.
5. Verify one DN is associated with the same session, its configured Draft versus
   submitted status is respected, and any submitted stock movement occurs once.
   Confirm the new Driver Bridge Job succeeds and its diagnostic no longer
   rejects the unchanged zero checkbox. Independent ERP validations still apply.
6. Continue the existing proof and stop-completion steps. Inspect the actual
   customer-scoped record, DN rows, stock ledger and Driver/ERP audits. The next
   customer's delivery remains independent.

| Rejection / recovery case | Expected | Live result |
| --- | --- | --- |
| Enabled `ignore_pricing_rule` without field Write | Denied; no protected-field permission is created | Pending |
| Configured default 1, supplied value 0 | Denied; no override of an enabled default | Pending |
| Existing protected field changed to 0 | Existing Write restriction remains | Pending |
| Restricted Currency/Int/Data or another populated protected value | Denied as before | Pending |
| Restricted Check Read / print visibility | Existing Read rules remain; no Read grant is added | Pending |
| Another Session/stop/Company/customer or changed Plan link | Refused before a new DN/stock mutation | Pending |
| Two Plans at the same customer stop | The clicked session is selected exactly; no first-row fallback | Pending |
| Consolidated Plan root session blank | Exact per-stop session is resumed; no root rewrite | Pending |
| Draft DN already exists | Await ERP; no second DN or automatic draft submission | Pending |
| Double confirmation / lost response / retry | Original token and session pin retained; native command/receipt reused | Pending |
| Reconcile an older request while another session was selected | Original request is resolved, panel closes; newly selected session is not auto-posted | Pending |
| Another action form is open | Existing form retained; visible instruction to close it first | Pending |
| Driver/assistant removed, Company/role revoked or operator changed | Existing current-identity checks deny access; no login-clear workaround | Pending |

Automated evidence: 19 focused backend cases cover the native checkbox guard,
exact session resolution, root-header absence, existing draft/closed work,
creation/retry/reconciliation and changed bindings. Browser/RPC doubles cover the
in-page button, read-only opening, session pinning and old-request reconciliation.
The related run completed **683 Python tests: 671 passed, 12 skipped** (optional
Jinja/cryptography dependencies absent locally) and **182 JavaScript tests passed**.
Live ERP controllers, concurrent posting and real-tablet acceptance remain pending.

Deployed revision / actual Trip / DN / Driver Bridge Job / tester / outcome:
**fill after the live test**.
