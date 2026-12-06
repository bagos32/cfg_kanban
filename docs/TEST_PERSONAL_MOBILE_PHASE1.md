# Personal Mobile Phase 1 — setup and acceptance

Implementation base: `b2040b5` (6 December 2026). Owner commit/deployed revision:
**Pending**. Physical phone and native ERPNext acceptance: **Pending**.
This guide concerns personal mobile devices, separately from TV Browser Pairing.

## Implemented entry points

- Personal app: `https://YOUR-SITE/kanban-mobile`. One identity; Home, My Tasks,
  Logistics and Driver Route stay inside this app. No employee Desk account needed.
- Office administration: **Pair Mobile Device**, Desk route
  `/app/kanban-mobile-admin`, System Manager only.
- Site controls: **CFG Kanban Mobile Settings**. Disabled by default. My Tasks is
  the first pilot panel; Logistics and Driver Route are independently off by default.
- Employee channel controls: **CFG Kanban Operator Profile → Personal Mobile Access**.
  `mobile_enabled` is off by default. `mobile_default_panel` and `mobile_access`
  (child **CFG Kanban Mobile Access**) control the paired channel per Company.
- Private registry records: **CFG Kanban Mobile Device**, **CFG Kanban Mobile
  Invitation**, **CFG Kanban Mobile Operation**, **CFG Kanban Mobile Company**.
  Credential/receipt writes are controlled APIs; do not edit them through forms/SQL.

## 1. Owner deployment and isolated passkey runtime

Use the normal owner-run commit/pull/migrate/build/cache/restart workflow. Migration
creates the mobile schema and `cfg_mobile_device_state` index. Existing profiles
remain mobile-disabled. No Employee User, native Role grant or User Permission is
created automatically. Existing TV pairings and scanner sessions are not migrated.

On each server, create a **separate** environment using Python 3.10 or later. For a
standard `/home/erp/frappe-bench` installation:

```bash
cd ~/frappe-bench
python3 -m venv /home/erp/cfg-mobile-auth-runtime
/home/erp/cfg-mobile-auth-runtime/bin/python -m pip install -r apps/cfg_kanban/cfg_kanban/integrations/mobile_auth_requirements.txt
/home/erp/cfg-mobile-auth-runtime/bin/python -m pip check
chmod 755 /home/erp/cfg-mobile-auth-runtime /home/erp/cfg-mobile-auth-runtime/bin
chmod 644 /home/erp/cfg-mobile-auth-runtime/pyvenv.cfg
bench --site site1.local set-config cfg_mobile_auth_python /home/erp/cfg-mobile-auth-runtime/bin/python
```

Keep Bench/Frappe/ERPNext dependencies unchanged. The helper verifies WebAuthn
signatures with required user verification, exact origin/RP/challenge/credential,
user handle and signature counter. It receives no ERP, Google or AWS credentials.
Python/interpreter/config locations must not be group/world writable and the venv
must exclude system site packages. Worker processes must read this environment.
Use the actual HTTPS site URL (`host_name`), not an HTTP/internal hostname.

Task voice continues to require the existing `cfg_task_voice_python` decoder and
private S3 media configuration. The passkey environment does not replace it. There
are no new Google credentials or S3 buckets for mobile authentication.

## 2. Dedicated private terminal identity

As Administrator/System Manager create a dedicated **System User** for internal
mobile execution, for example `cfg-mobile-worker@YOUR-COMPANY`. Give it only
**Kanban Terminal**; automatic All/Desk User/Guest roles are allowed. It must not
be an Employee's account, a shared tablet login, Administrator, the setup user or
a manager account. Do not send it a welcome/login invitation or share its password.

Set **CFG Kanban Mobile Settings → Terminal User** to that user. Configuring it
reserves this identity for private workers: HTTP/API and interactive login are
blocked even while the mobile feature is disabled. Never repurpose a working
shared-terminal account. Its Company User Permissions can further narrow the
mobile Companies; they do not replace the employee's Company/authority scope.

Enable site Mobile and My Tasks only for the first test. Defaults:

| Setting | Default / limit |
| --- | --- |
| `enabled` | Off |
| `allow_tasks` | On (effective only after site/profile activation) |
| `allow_logistics`, `allow_driver` | Off |
| `session_minutes` | 30; 5–60 minutes |
| `absolute_session_hours` | 12; 1–24 hours |
| `device_days` | 90; 1–180 days before authorised re-pairing |
| `invitation_minutes` | 10; 1–15 minutes |
| `allow_pair_without_passkey` | Off; exceptional temporary sessions only |

Private operation and credential cookies are Secure, HttpOnly, SameSite Strict,
with `__Host-` names. Mobile supplies no reusable operator token to JavaScript,
URLs, localStorage, analytics or logs, and creates no Frappe Desk session.

## 3. Configure the employee's mobile matrix

Open their existing active **CFG Kanban Operator Profile**. Keep the usual
Employee, Kanban role, responsibilities, workstation/resource scope, flags and
Company authority assignments. Enable **Personal Mobile Enabled** only if that
employee is allowed a phone for this work. Add explicit Company/panel rows:

| Example employee | My Tasks View / Operate | Logistics View / Operate / Post Dispatch | Driver Route View / Operate |
| --- | --- | --- | --- |
| Factory worker: no personal phone use | Master mobile switch Off | Off | Off |
| Task worker | On / On | Off | Off |
| Driver on the road | Optional On / On | On / On / Off | On / On |
| Warehouse loader approved for phone use | Optional | On / On / On | Off |
| Read-only mobile observer | On / Off | Optional On / Off / Off | Optional On / Off, assigned Trip only |

Internal fields per row are `company`, `panel`, `view_enabled`, `operate_enabled`,
`post_dispatch`. Company/panel rows must be unique. Operate needs View; Post
Outbound Dispatch needs Logistics View and Operate. Changes require System Manager
and are tracked in Profile history. Existing profiles receive no automatic grants.

This is a **channel limit**, not another business-role engine. Effective access
is the intersection of site switches, device Companies, profile matrix, current
Employee/Profile/authority, native Company restrictions and owning workflow rules.
It never grants a manager role or permits an unassigned Trip. View-only employees
can read their authorised content, but actions/media uploads are denied server-side.
Changes apply on the next request; a page already open cannot retain old authority.

There is **no Production row or Production API** in Phase 1. Supplier receiving,
inward manifest confirmation, production receipts and return/recovery stock
receipts cannot be enabled by this matrix. Normal Desk/shared-terminal production
and receiving remain available under their existing permissions. A mobile setting
does not police an employee's separate ERPNext login, browser or physical location.

## 4. Pair the actual phone / installed app

1. On iPhone open `/kanban-mobile`, use Share → **Add to Home Screen**, then open
   that icon **before pairing**. On Android install/Add to Home Screen first if
   that is the intended entry. Browser and installed-app storage may differ.
2. In Desk **Pair Mobile Device → Issue Invitation**, select the active,
   mobile-enabled Operator Profile, approved Companies, device nickname and default
   panel. Each Company must also be valid in existing Kanban authority scope.
3. Privately hand the short-lived QR/code to the intended employee after verifying
   their identity. The QR contains a single-use invitation, not an operator badge
   or permanent login URL. Open the app and scan it or enter the printed code.
4. Before confirming, check Employee name/ID, Company list and nickname. Create
   the phone's passkey with device verification (Face ID/fingerprint/device PIN).
5. My Tasks/default permitted panel opens. Home shows the employee, Company and
   panels. Switch Companies on Home. A valid short session reopens without scanning.
   Expired/signed-out sessions require passkey unlock, not another employee badge.
6. Without passkey support, the office may explicitly enable the temporary fallback.
   It expires and **cannot silently renew**: issue a fresh authorised invitation.
   Do not use it as the normal daily authentication method.

Passkey renewal rotates only this device's short operating session. Signing out
locks only this phone; it keeps the paired device so a passkey can unlock again.
Lost phone: **Revoke this device**, record reason. Replacement/cleared storage:
issue a new invitation, optionally selecting **Replace Lost / Old Device**. It must
retain that Employee/Company scope; successful replacement revokes the old device.
Do not clear site storage to solve ordinary workflow errors.

## 5. My Tasks pilot

Test employees: Sara (authorised Supervisor), Ahmad (owner), Mei (helper), Ali
(same-team viewer), plus an outside-scope employee. Use test data and active Kanban
Profiles. Ahmad/Mei/Ali need no personal ERPNext User. Give Mei the normal start
responsibility/flag for the start test; also test the existing report-only helper
rule with a helper outside the team responsibility.

Sara publishes A (Ahmad + Mei, due 15:00), B (same team, due 17:00) and C (Ali,
due 14:00), using the same Ad Hoc Card where appropriate. Fill all required written
briefings and add instruction pictures/validated voice through the existing panel.

- Ahmad and Mei see A/B ahead of the earlier team-only card, with owner/helper
  names and role before Start. Active assigned work remains in Active Work.
- Task references are independent. Earliest due first within sections; undated
  last; overdue persists. New work appears on the next safe 30-second list refresh.
- Open instructions: written safety/prerequisites/handover, instruction pictures,
  audio and progress history. Team viewers have summary only, not private media.
- Mei starts A and reports notes, dynamic fields, photos and optional voice.
  Countdown/auto-stop/card limit and stored-duration validation remain in force.
  Preview/remove/replace a clip before saving. A microphone/camera denial leaves
  text/manual selection usable. Keep queued uploads while checking validation.
- Mei cannot complete. Ahmad completes/resubmits, or an authorised Supervisor uses
  the required completion-on-behalf reason. Verification/correction remain native.
- Repeat with hidden/chained mandatory fields. Completion requires native checklist
  ticks. Published ad hoc progress photos/voice stay bound to the report and actor.
  Scheduled-task pictures use the existing Task-level evidence association; there
  is no invented report-level link for legacy records. Voice needs an Ad Hoc saved
  voice policy. The app does not create a recording policy for older schedules.

## 5a. Mobile supervisor launch and voice regression

Prepared over `c235b96`; owner/deployed revision and physical-device results remain
Pending. This extends mobile My Tasks to the existing Ad Hoc publication workflow.

1. Use an authorised Supervisor Profile with **Can Start** and My Tasks View/Operate
   in the paired Company. Its reusable Card must be an active, unblocked Ad Hoc
   Task Card with a matching launch responsibility/authority and team scope.
2. On that Card, set **Enable Voice Notes** if audio is required; choose its normal
   maximum duration (default 45 seconds, ceiling 60) and size. Test a **new** Task:
   changing the Card does not rewrite existing published Tasks' saved policy.
3. Sign into the paired mobile app. My Tasks → **New Ad Hoc Task** → choose the Card.
   Check active count/remaining slots. Enter Task A, named owner Ahmad, helper Mei,
   authorised team, Follow-up Supervisor and a Due By time. Save Private Draft with incomplete briefings.
4. Return to My Tasks, reopen the private draft, and verify owner/helper/deadline.
   Try Publish with all written sections blank, then each blank or whitespace-only:
   **Complete required task fields** must open visibly and list every missing field.
   Check at phone width after scrolling to Publish: the popup must fit the screen.
   **Return to Task** must preserve entries/pictures/voice, open missing sections
   and focus the first highlighted field. No save/upload/publish request or active
   slot may be consumed. An empty title/operator/team must also be explained.
   **Save Private Draft** must still work with incomplete briefings. Fill Task &
   Briefing, Safety, Prerequisites and Handover, then publish normally.
5. Add an instruction photo; preview/remove a mistaken local photo. Record optional
   instruction voice. Check countdown, auto-stop, preview and replacement. Deny the
   microphone once and verify that written fields/photos remain usable.
6. Publish. The same private Task becomes Assigned, exactly once, and appears to
   Ahmad/Mei under their existing access. Instruction media is bound to that Task.
   Start it as Ahmad/Mei where authorised; Report Progress must visibly show Record
   voice when its saved policy enables audio. Save a photo/voice report and verify
   the exact Task, author and immutable progress update in history.
7. Test duplicate taps/lost responses during Draft Save and Publish. Check original
   request, then reopen the saved Task; do not launch another occurrence blindly.
   Pending audio requires validation or removal. With the Card at its active limit,
   mobile publication must fail just as terminal publication does.
8. Test a normal Operator, a view-only Supervisor, wrong Company, blocked Card and
   revoked launch authority using direct mobile requests as well as the UI. They
   cannot launch/publish/upload instructions or read private drafts outside scope.
   A stale supervisor deep link must return to the permitted Tasks view.
9. Repeat on **iPhone Safari + installed Home Screen** and **Android Chrome + installed
   Home Screen**. Verify visible Record voice, playback, denied microphone access,
   background/foreground, lock/unlock, slow uploads and safe panel switching.

The fixed operation list adds `adhoc_context`, `adhoc_draft`, `adhoc_save`,
`adhoc_publish`, `adhoc_photo_upload`, and direct `task_voice_confirm`. Identity,
Company, Card authority and current supervisor scope are checked again in the
worker and on receipt reads. Native task/media APIs and S3 registry remain the owners.
Uncertain Ad Hoc save/publication work is inspected by the existing office review;
review never repeats publication, creates another Task or posts stock.

## 6. Logistics and Driver pilot

Enable each site panel only after its preceding checks. Enable its Company/profile
matrix rows. For Logistics also enable **CFG Kanban Permission Bridge → Allow
Mobile Logistics** (`allow_mobile_logistics`). Use the existing dedicated bridge
execution user and scoped mirrored roles; give no manager role to the employee.
For Driver use the existing **Allow Driver Routes** Company bridge, scoped mirrored
Read/Create/Write rights, Customer Delivery responsibility and lead/assistant Trip
assignment. Preserve the bridge's field, Company and native executor restrictions.

Implemented Logistics actions:

- Authorised outbound manifest list and QR/manual manifest/Stock Tag lookup.
- View approved manifest fields/lines, register dispatch tags, show saved green
  confirmations, confirm a reserved untagged physical pick, prepare confirmed work.
- Review required ERP dispatch fields and post **outbound dispatch only**, with the
  separate profile Post Outbound Dispatch flag. Native reservations, draft feedback,
  idempotency and posting controls remain authoritative.
- Goods-in-transit/intercompany outbound handovers are supported. Direct Transfer
  is limited to same-Company dispatch into an active configured vehicle warehouse.
  Direct inward warehouse transfers and recovery receiving remain excluded.

Implemented Driver actions/views:

- Assigned lead/assistant Trip list, approved saved Google road viewer, current/next
  customer and stop data. The saved-map component rechecks existing review/storage
  policies and makes no optimisation request. Its existing browser key/referrer
  restrictions must cover the mobile origin.
- Route start; required customer QR; prepared quantities with accepted/refused
  review; assigned Loose Tag scan; product-tag or exact untagged quantity checks;
  shared Open Route source selection/allocation; native DN creation/ERP feedback;
  proof creation/submission; stop completion; old-customer-return custody collection
  with a reviewed item list; stop cancellation/request with its native reason and
  loaded-goods disposition; lead-driver assistant addition. Lead-only checks remain native.
- When a delivery session exists, **Continue this exact delivery in Logistics**
  keeps Trip, stop, customer, Company and Session; Return restores the same customer.
  This switch is shown only when both panels are permitted. Driver-only profiles
  can finish delivery in Driver Route without gaining unrelated Logistics access.
- Required proof photos use the existing server timestamp/GPS-stamped camera path;
  recipient signatures use the controlled PNG canvas path. Media stays private and
  linked to this exact proof. Saved evidence can be viewed/refreshed/removed while
  its proof is Draft. An interrupted upload offers confirmation of the existing
  upload or removal before recapture; it does not blindly repeat a delivery.
  Customer-delivery voice is excluded.

Phase 1 does not expose generic ERP documents/RPC, office planning,
financial printing/invoice preparation, QC disposition or receiving screens.
Those existing authorised interfaces remain unchanged. Tasks with linked DocType
Action profiles stay at the shared terminal in this increment: an arbitrary linked
ERP action cannot be used to bypass the receiving boundary.

## 7. Interrupted work / office review

- Switching with an unsaved form asks to finish/discard. Recording/upload/posting
  must finish first. In-flight requests keep their original identity; **Check
  original request** reads its receipt. Do not create a second submission blindly.
- Reopening the app lists this device's unfinished requests. Read the owning
  document/progress status. Completed replies expire after five minutes; a retained
  receipt is not deleted and a business write is not automatically replayed.
- A worker interruption becomes **Needs Review**, blocking fresh device writes.
  System Manager opens Pair Mobile Device → **Review Uncertain Mobile Work**.
  Inspect the native Task/Trip/Manifest, exact driver/progress receipt where available,
  linked ERP commands and posted document status. Pending ERP posting must finish
  through its existing recovery workflow first.
- Record **Recorded** or **Not Recorded**, confirm inspection, and give a reason.
  Source changes/expired inspection force a new inspection. A known immutable native
  receipt cannot be discarded as Not Recorded. This changes only the mobile receipt;
  it creates/retries no DN, Stock Entry, Movement Manifest or stock movement.
  Recorded means the request has an existing result; native document status still
  determines whether ERP posting is submitted. Scheduled progress without a native
  request key needs a careful human audit/history check; no success is inferred
  from the current progress count alone.

## Acceptance record — native site and physical phones

Fill revision, Company, profiles, Task/Trip/Manifest IDs, device/OS/browser versions,
steps, observed result and evidence. Never paste cookies, invitation codes or tokens.

| Case | Expected | Result |
| --- | --- | --- |
| iPhone Safari + Home Screen | Pair in actual app context; correct no-Desk Employee/tasks; valid-session reopen and passkey renewal | Pending |
| Android Chrome + Home Screen | Same identity/workflow; install icon, camera, voice and background/foreground checks | Pending |
| Invalid/reused/expired/wrong Company invitation | No enrolment or authority | Pending |
| Device-specific revoke/replacement | Revoked phone fails next request; second phone and shared terminal stay signed in | Pending |
| Profile mobile Off / view/operate changes | Next request enforces changes; shared terminal unchanged; no Production entry/API | Pending |
| Per-Company matrix | No cross-Company panel/action grant; read-only is different from Operate/Post Dispatch | Pending |
| A/B/C ordering and new assignment refresh | Direct A/B before team-only C; correct names; no refresh over a form/recording | Pending |
| Helper/owner/peer direct API tests | Authorised helper start/progress, report-only helper limits, owner-only close, peer evidence/action denied | Pending |
| Media limits/types/duration | Correct Task/actor; instructions distinguished; over-limit audio rejected; pending upload recoverable | Pending |
| Verification and correction | Awaiting Verification is not Completed; independent verifier/rejection/resubmission rules unchanged | Pending |
| Native outbound loading | Exact reserved picks, proper warehouse/mirror/Company rights, one posted command on retry | Pending |
| Receiving abuse and linked Task action | Supplier receipt, inward confirm, recovery, production receipt and unreviewed linked ERP actions refused | Pending |
| Lead/assistant/reassignment | Assigned employees only; removal takes effect next request; lead-only actions stay restricted | Pending |
| Exact handoff/delivery | Same Trip/stop/customer/Company/Session both ways; required QR/goods/DN/proof native feedback | Pending |
| Interrupted submit/reload/expiry | One request/outcome; no blind retry; office review reads authoritative records and posts nothing | Pending |
| Old Desk, scanner, TV and receiving | Existing credentials, operational flows and permissions unchanged | Pending |
| Pilot load/queue/real permissions | RQ short worker, native SQL locks, Cookie/CSRF/proxy settings and query counts validated | Pending |

## Automated implementation record

Local implementation checks, 6 December 2026, prepared over `b2040b5`:

- 526 Python regression/schema tests passed across personal-mobile identity/matrix/binding,
  Operator auth, Permission/Driver bridges, Ad Hoc Tasks, voice, lifecycle/field
  conditions, dispatch/fulfilment, Trip/Driver actions, media, installation and
  optional Credit Note integration, and all DocType schema contracts. These use the repository's isolated doubles,
  plus existing pinned-source/runtime checks; no native database is claimed.
- 62 JavaScript test-runner cases passed across mobile/Ad Hoc/voice/Driver/service
  panel/fulfilment controls, including the real Frappe v15 PostCSS normal and RTL
  stylesheet pipeline. Legacy custom assertion harnesses in those files also passed.
- 23 real Chrome checks passed at 390 × 844 using synthetic workflow responses and
  a virtual authenticator. The separate verifier actually checked registration,
  signed renewal, required user verification, origin, challenge and signature
  counter; wrong origin/challenge, missing verification and replay were rejected.
  UI checks covered direct-before-team order, helper start/progress, conditional
  mandatory fields, a deliberately lost response without duplicate progress,
  manifest confirmation, exact Driver/Logistics context, profile revocation,
  view-only controls, network-only worker and no horizontal overflow.
- Separate passkey-runtime requirements installed and `pip check` passed. The
  application bundle built locally. No Bench dependency was upgraded.

Repeatable commands (from the checkout, with the documented isolated test runtimes
and `CFG_FRAPPE_NODE_MODULES` pointing to an existing Frappe build toolchain):

```bash
python -m unittest cfg_kanban.tests.test_mobile_phase1
node --test cfg_kanban/tests/test_personal_mobile_ui.cjs
node cfg_kanban/tests/run_personal_mobile_browser.mjs --auth-python=/path/to/isolated/test/venv/bin/python
```

The browser runner needs `CFG_MOBILE_TEST_JS`/`CFG_MOBILE_TEST_CSS` pointing to
built mobile assets (defaults `/tmp/cfg-mobile-app-built.js` and `.css`), and a
local Chrome installation. It does not connect to ERPNext or S3. These test-only
paths are not server configuration.

Supervisor/voice extension checks (6 December 2026, prepared over `c235b96`):

- **535 Python tests passed**, including seven mobile supervisor cases using the
  actual Ad Hoc Card/draft/publication services with transactional/media doubles,
  plus fixed-operation dispatch and voice-confirmation contracts. Native Company,
  launch authority, helper/owner, mandatory briefings, active slots, independent
  verification, media validation and legacy scanner/Driver regressions passed.
- **69 JavaScript test-runner cases passed**, including native DOM form/jQuery
  recorder hosts, correct voice field/confirmation binding, supervisor controls,
  hidden fields and normal/RTL asset compilation. Legacy custom assertions passed.
- **38 Chrome checks passed** with a real virtual passkey and real MediaRecorder
  using a simulated microphone. They include visible recording, progress audio,
  microphone denial, duration auto-stop, safe navigation, supervisor private draft
  save/reopen, required publication text, instruction photo/voice upload, lost
  responses without a duplicate assignment, and role/deep-link changes. Workflow
  HTTP/S3 responses in this browser fixture are synthetic; it posts no ERP stock.
- Physical **iPhone Safari/Home Screen**, **Android Chrome/Home Screen**, real
  microphone permissions and native ERPNext/S3 acceptance are still **Pending**.

These are implementation checks with synthetic records and a virtual authenticator,
not physical-phone or native posting acceptance. No live ERPNext, stock, Employee,
User Permission or S3 data was changed. Before any production-mode recommendation,
complete the still-open Package L1 gate in `TEST_PACKAGE_L1_TRANSFER_KANBAN.md`.

The dedicated Receive Stock extension is now available as an explicit opt-in;
see [TEST_MOBILE_RECEIVING.md](TEST_MOBILE_RECEIVING.md). Existing Phase 1 grants
remain non-receiving until configured. Opt-in assignment push notifications remain
the next separate Phase 2 increment.


For scheduled floating tasks, supervisor responsibility, explicit reassignment from
Mobile, and separate actual review attribution, also run
[Service Task responsibility acceptance](TEST_SERVICE_TASK_ASSIGNMENTS.md).
The mobile fixed-operation list adds `task_team_context` and `task_reassign`;
Supervisor scope, Can Verify Tasks and My Tasks Operate are required. These are
metadata assignments, with no ERP posting, points or payroll write.
