# Take & Return Card acceptance test

This guide accompanies the [development handover](TAKE_AND_RETURN_CARD_HANDOVER.md).
Package 1 is committed as `e8604eb`; Package 2A paired mobile as `9b60057`.
Package 2B recipient-confirmed Shift Handover is implemented against that working
base; record its revision and deployed results below. Package 3A Employee
Assignment is prepared against `61ab591`. Other later workflows remain planned. Follow [the exact setup/operating guide](USER_GUIDE_TAKE_AND_RETURN.md)
before running the cases below. Record the actual committed/deployed revision.

Implemented entry points: **CFG Kanban Settings → Enable Take & Return** (default
off); **CFG Kanban Setup and Permissions → Cards and Service Task Setup → Take &
Return Items**; **CFG Kanban Custody Item → Custody → Print Item Label**; and
**Service Task Panel → Take & Return** (`/app/kanban-tasks`). The shipped Card Type
choices are **Shared Item Loan**, **Shift Handover** and **Employee Assignment**. `KEY-007` and `RAD-003` are test Item References, not
the generated `KCIT-…` record names. Separate `KCLN-…` Loans and immutable **CFG
Kanban Custody Events** are the transaction/audit records.

For T07, use an existing **CFG Kanban Card / Location Card** as the saved home
identity if the optional home-scan requirement is enabled. For T08, use Fixed
Minutes = 1 on a test item before checkout; wait beyond its recorded deadline.
Print **Take and Return Custody** and general Confirm/Cancel/numbered-choice
commands through **Scanner Help → Print Command Labels**. The operating guide
lists each exact payload and the field/value selection flow.

## 1. Record the test deployment

| Field | Fill in before testing |
| --- | --- |
| Test site and company | |
| Deployed Git commit | |
| Package(s) available | |
| Test date, site timezone, tester | |
| Devices and browsers | |
| Shared terminal sign-in mode and paired mobile setup if applicable | |

Use a test company or designated test records on the development site. Use a spare key or a harmless object marked as a test key. Confirm that the physical object is where the application says it is after every checkout, handover, and return.

## 2. Sample setup

Substitute existing employees and locations in your test site if convenient. Use separate operator sessions for each role. Keep both sessions open on separate devices for the concurrency case.

| Record | Example | Purpose |
| --- | --- | --- |
| Company | FZD Test | Owns the items and permissions. |
| Return point | Office Key Desk | Physical hand-in point. Print its location QR only if the test includes location scanning. |
| Other return point | Workshop Counter | Used for the wrong-location test. |
| Borrower A | Aina | Eligible to take both test items. |
| Borrower B | Kumar | Eligible to take both items. Use for conflict and handover. |
| Office custodian | Farah | May issue to others and receive at Office Key Desk. |
| Supervisor | Lim | May see office loans and resolve exceptions. |
| Outsider | An employee with Service Panel access and no grant for these items | Must not be able to act or see restricted loan details. If possible also test another company. |
| Item 1 | `KEY-007`, Office Test Key | Shared Item Loan, custodian confirmation, default due in 60 minutes. |
| Item 2 | `RAD-003`, Spare Test Radio | Shared Item Loan, self-service return. Configure Office Key Desk scan if offered. Use no due date to test an undated loan. |
| Item 3, Package 2 onward | `SCN-001`, Shift Scanner | Shift Handover. Start with Aina as the confirmed current holder. |
| Item 4, Package 3 onward | `PHN-002`, Test Company Phone | Employee Assignment, review in 90 days, no planned return initially, custodian-confirmed return. |
| Item 5, Package 3 onward | `KIT-006`, Test Meter Kit | Kit Loan. Add one meter, one charger, and one lead to the checklist. |
| Item 6, Package 3 onward | `SCL-004`, Test Scale | Repair or Calibration. Use a test provider and require office inspection on return. |
| Item 7, Package 3 onward | `TRY-001`, Test Trolley | Reservation linked to the same trolley and its Shared Item Loan pickup. |
| Item 8, Package 4 onward | `CRT-001`, Reusable Crate | Customer Returnables. Use two test customer sites and separate trip stop records. |

Print one reusable QR per item. Confirm the human-readable item reference and printed type match the test object. Keep the same QR throughout the test.

## 3. Package 1 office pilot

| ID | Steps | Expected result |
| --- | --- | --- |
| T01 | Open the Service Panel as Aina. Scan `KEY-007`, inspect the card, then dismiss it before confirming. | It displays Shared Item Loan, Available, and the correct return point. There is no loan after dismissing. Scanner accepts the next scan. |
| T02 | Scan `KEY-007` again. Confirm Take. Open **My Open Loans** and reload the browser. | One open loan for Aina, visible immediately and after reload, with checkout time, due time approximately 60 minutes later, and office return point. The item is On Loan. |
| T03 | As Kumar, scan the same key and try to take it. As the outsider also try a lookup or open its detail directly. | Kumar cannot take an item already on loan and sees only permitted details. The outsider cannot see restricted history or change the record. If a second-company session is available, the same limits apply across companies. |
| T04 | Attempt to close the key loan as Aina. If **Report Returned** is available, use it and scan again as Farah. | Aina cannot confirm office receipt. A reported return appears as Awaiting Return Confirmation. The original loan remains open and there is no new checkout. |
| T05 | Hand the key physically to Farah. Farah scans it and confirms receipt. Check Aina’s list and the custody history. | Loan closes once and disappears from My Open Loans. Item is Available. History shows Aina as borrower and Farah as custodian, with checkout and receipt times. |
| T06 | As Farah, scan the key and issue it to Kumar. Have Farah confirm its eventual hand-in without a prior borrower report. | A new loan for Kumar records Farah as issuer. The original loan stays unchanged. Custodian can confirm a direct physical hand-in. |
| T07 | Take `RAD-003` as Aina. Try returning it as Kumar. Then as Aina scan the wrong location followed by the correct location if a required location is configured. Confirm return. | Kumar cannot return Aina’s loan by self-service. The wrong location cannot finish a location-required return. The correct confirmed return closes the radio loan without custodian approval. |
| T08 | Create a loan with a short supported test due interval. Wait until after due. Also leave an undated radio loan open temporarily. | The dated loan appears as overdue with its holder and due time. The undated one remains visible after dated loans in My Open Loans and does not appear overdue. Pending office returns still show overdue where applicable. |
| T09 | While the key is on loan, have Lim mark it missing with a reason. Try checkout again. Physically locate it and process the controlled found/return-to-service action. | The key is unavailable while missing. The new checkout cannot proceed. Recovery preserves the original chain of custody, captures reason and verifier, and releases the key only after the approved disposition. |
| T10 | Attempt to deactivate or delete an item during an open loan. Change a card’s due or return configuration after an issue. Repeat with a new loan after closing the original. | Item lifecycle cannot bypass the open loan. The open loan keeps its recorded rule and due time. Subsequent loans use the new policy as configured. |
| T11 | Use the keyboard-wedge scanner for item lookup, dismiss, return and next scan where supported. Repeat item lookup and return with camera/touch. Include a rejected scan and a failed confirmation. | Each interaction gives a clear result, returns focus appropriately, preserves the valid loan, and does not forward dialog scans to an unrelated screen. |
| T12 | Examine the custody history, then inspect a normal Service Task scan and a DocType Action Card scan. Check ERPNext stock or asset postings for the test period. | Existing cards still open their own workflows. The pilot generated custody records with authorized actors and timestamps and did not generate stock or asset accounting transactions. |

## 4. Engineering checks before site acceptance

These tests complement the office walkthrough. Capture the relevant repeatable test case or request outcome without including a live session token.

| ID | Test | Expected result |
| --- | --- | --- |
| E01 | Two allowed employees open the same Available item, then confirm Take concurrently across sessions. | One committed open loan and one successful checkout event. The competing request gets an availability conflict and can refresh. |
| E02 | Simulate a connection loss after successful Take and after successful Return. Retry with each original request ID. | Same successful result for the original action and no duplicate loan, return, or event. |
| E03 | Keep an old return confirmation open, close that loan successfully in another session, and take the item again. Submit the stale confirmation. | The current loan stays open. The stale action is rejected or replays only the original result if it was already completed. |
| E04 | Disable a mobile/device or operator entitlement mid-session, or withdraw relevant company/item permission. Attempt direct calls for lookup, history, print, checkout, return, exception and evidence when present. | Subsequent calls fail within the affected scope. Other authorized users retain access. QR possession and guessed record identifiers confer no access. |
| E05 | Cause a failure during a transition before commit. Reload and retry. | The resulting item, loan and audit trail agree. No half-applied holder change, missing event, or ghost open loan remains. |
| E06 | Reprint the same item identity, and if replacement is implemented issue a new identity via the controlled action. Test collisions with existing labels and scan types. | Routine reprint resolves the same item. Replacement is auditable and the old identity cannot operate the item once revoked. Other scan routes remain active. |
| E07 | Configure each deployed card type. Inspect what the form displays. Omit a required field for that type, send an action or field from a different type to the endpoint, and try selecting a type that has yet to ship. | Each type shows only applicable fields and authorized actions. The server rejects the invalid configuration or operation without changing custody. Unsupported types cannot be selected. |

## 5. Later-package acceptance cases

| Package | Scenario | Expected result |
| --- | --- | --- |
| 2 | Scan `SCN-001` as Aina and request a Shift Handover to Kumar. Check status before and after Kumar signs in, scans the exact object and accepts. Repeat with rejection and expired request. | The card shows the Shift Handover type and the incoming employee. Aina remains the holder until acceptance. Acceptance changes the holder once on the same custody record. Rejection or expiry leaves custody unchanged. Others cannot accept on Kumar’s behalf. |
| 2 | Use a paired phone for a scoped employee with no Desk access. Scan an eligible item, open **My Open Loans**, and exercise available mobile actions. Revoke the phone and try again. | Existing company/panel access and item permissions both apply. Shared terminal and mobile show the same current custody. Revoked devices fail authorization without invalidating the open loan. |
| 2 or 3 | Attach an optional return-condition photo, when enabled. Check authorized preview, unrelated loan access and routine return with media disabled. | Photo belongs to that exact loan/action and is private. Unauthorized readers cannot view it. Routine return without required evidence still works. |
| 3 | Scan `PHN-002` as Aina. Farah issues it to Aina with a review date and no planned return. Check the card before and after Aina accepts. | The card shows Employee Assignment. Only an authorized issuer can begin the issue, and only the named employee can accept it. The accepted item appears under My Assigned Items and Active Assignments. It stays out of Shared Item Loan overdue lists. |
| 3 | Use a review date that goes past due in a test window. Record a review. Repeat with a separate assignment that has a planned return date, then pass that date. | The first assignment shows Review Due, and recording the review captures who acted and when. The second shows Return Overdue when its return date passes. Neither automatically changes holder or availability. |
| 3 | Try switching a phone's card type while assignment is pending or active. Test custodian-confirmed return and recipient-confirmed reassignment. After confirmed return, switch the type and scan the same QR. | Type changes are blocked during custody or pending issue. Reassignment retains the prior holder until accepted or returned. A returned item can change type with an auditable configuration change. The QR stays valid and historic assignments keep their original type. |
| 3 | Reserve `TRY-001` for a future slot. Try a competing reservation or checkout for an overlapping window. Cancel or let the first reservation expire, then confirm pickup on a valid reservation. | The reservation and Shared Item Loan use the same item identity and availability. Conflicting attempts are rejected. A loan starts only after physical pickup is confirmed. |
| 3 | Scan and issue `KIT-006` with a complete checklist. Report the lead missing at return and try to issue the held kit again. If a component has its own active loan, attempt a new kit issue that includes it. | The card shows the Kit Loan checklist and preserves the recorded missing item. A held kit requires authorized clearance. An independently checked-out component cannot be included in a second checkout. |
| 3 | Send `SCL-004` to a test provider for calibration. Record its receipt and try to borrow it before and after authorized inspection clearance. | Repair or Calibration shows the provider, expected return, and external reference. The item remains unavailable after receipt until cleared. History keeps the external handoff and inspection. |
| 4 | Leave 12 crates at Customer Site A on an assigned Trip. Collect 7 on the next Trip. Try collecting 6 against the remaining 5 and try posting against Site B. Replay the original collection. | Site A has 5 outstanding. A normal collection above balance is refused and the original replay is applied once. Site B’s balance stays separate. Correct Trip and stop or linked document references remain visible. |
| 4 | Review each native stock link where crates are ERPNext stock. Exercise cancellation or correction after one partial collection. | ERPNext remains the inventory authority. Posted stock, custody balance, reversals and references reconcile without duplicate inventory posting or hidden corrections. |

## 6. Record results

Use **Pass**, **Fail**, or **Pending** for each tested case. Attach sanitized screenshots, record references, timestamps, and the deployed revision. Note the expected state and what actually happened for every failure. Leave undeployed cases pending with their package noted.

| Case | Result | Item / loan / event reference | Evidence or observed result |
| --- | --- | --- | --- |
| | | | |

The Package 1 pilot is ready for sign-off when T01–T12 and E01–E07 pass for the deployed revision, with documented exceptions reviewed by the owner. Rerun E07 when a new card type is enabled. Keep the Package L1 same-company transfer acceptance gate separate before a broader production rollout.

## 7. Prepared implementation and offline evidence — 10 December 2026

Working base: `734b6bd` (`codex/build-initial-cfgkanban-appmain`). Package 1 changes
are prepared locally; owner commit, deployment and the deployed revision remain to
be recorded. No ERP site was migrated or modified during this implementation.

Implemented: permanent **CFG Kanban Custody Item** and label, named eligibility,
separate Loans and Events, shared-terminal scanner/touch/camera entry, Take,
Report Returned, custodian and self-service receipt, scoped list/history views,
lost/damaged hold/recovery, due correction, effective custodian reassignment,
current Company/profile checks, database lock/unique fences and exact-request
replay. Existing Service/production/driver/mobile execution paths are preserved.
Only Shared Item Loan is selectable. No optional media is enabled in this package.

| Offline check | Result and scope |
| --- | --- |
| Custody transaction and contract suites | **Pass — 32 tests.** Includes in-memory concurrent allocation, exact replay/stale returns, current locking reads after an older snapshot, audit-failure rollback, access/revocation, policy snapshots, QR replacement, exact identifiers, direct edits, history redaction, named eligibility and per-request scope caching. This does not replace real SQL concurrency. |
| Related Python suites | **Pass — 142 tests.** Installation, Setup workspace, job architecture workspace, Ad Hoc tasks, mobile Ad Hoc tasks, Service lifecycle/location and operator-session health. Total Python run: **174**. |
| Existing browser-side scripts | **Pass — Node test runner reports 42 subtests**, including the Service Task lifecycle script's **52 checks**. Ad Hoc launch, Service routing, shared/Driver session guards and dialog/focus behavior are covered with native doubles. |
| Isolated Chrome custody fixture | **Pass — 31 checks.** Lookup/no mutation, cancelled confirmation, scanner choices/reason, camera routing, frozen retries, reopened receipt recovery, safe refresh/scroll, operator switching, dialog cleanup and escaped labels. Uses simulated records; no physical camera, ERP authentication or printer. |
| Sass / source validation | **Pass.** Main bundle compiled with installed local Sass; changed Python/JavaScript/JSON syntax and scoped whitespace checked. Native `bench build` remains an owner deployment check. |
| Isolated Firefox fixture | **Not completed.** Firefox exited before fixture completion in this environment. Do not treat it as cross-browser acceptance. Test the deployed workflow in the site's actual Chrome/Safari/Firefox devices. |

Reproduce offline from the app checkout using Python 3.12+ and Node 22+:

```bash
python3 -B -m unittest cfg_kanban.tests.test_custody cfg_kanban.tests.test_custody_contracts cfg_kanban.tests.test_installation cfg_kanban.tests.test_setup_workspace cfg_kanban.tests.test_job_architecture_workspace cfg_kanban.tests.test_adhoc_tasks cfg_kanban.tests.test_mobile_adhoc cfg_kanban.tests.test_service_task_lifecycle cfg_kanban.tests.test_service_location_scans cfg_kanban.tests.test_operator_session_health -q
node --test cfg_kanban/tests/test_adhoc_task_ui.cjs cfg_kanban/tests/test_service_task_lifecycle_ui.cjs cfg_kanban/tests/test_operator_session_ui.cjs cfg_kanban/tests/test_shared_operator_session_ui.cjs
node cfg_kanban/tests/run_custody_browser.mjs
```

The last runner uses a fresh temporary Chrome profile and a local fixture. Set
`CFG_CHROME` for a nonstandard Chrome binary path. It does not use a signed-in
browser profile or contact ERPNext. Hardware/site testing is still required.

| Live cases | Status before owner deployment | Required evidence |
| --- | --- | --- |
| T01–T07 | **Pending** | Actual setup/native permissions, permanent label, shared Service sessions, physical take/receipt, holder privacy, home-location enforcement and exact Loan/Event references. |
| T08–T10 | **Pending** | Site-time overdue behavior, held/open loan recovery, policy edits, retirement denial, custodian reassignment and original deadline/history. |
| T11 | **Pending** | Scanner-only kiosk/fullscreen; touch/camera on actual browsers; rejection, cancellation, network interruption, focus and operator switching. |
| T12 | **Pending** | Normal Task/DocType Action scans, existing customer-return custody and no generated ERP stock/asset accounting entries. |
| E01–E03, E05 | **Pending** | Two genuine sessions racing through the migrated database, idempotent retries/lost responses, old return against a later loan, transaction-failure recovery. Complete at least two consecutive loans and confirm closed `open_item_key` values do not collide. |
| E04, E06–E07 | **Pending** | Direct HTTP/native DocType denial, next-request Company/profile revocation, identity rotation/reprint and unsupported-type/payload rejection. No mobile or evidence endpoint is exposed for Package 1. |
| Packages 2–4 | **Not shipped** | Keep all later-package cases pending. |

For an exception, retain the failing request's sanitized reference and server
error without copying QR/session credentials. Do not edit current state, delete
Loans/Events, or turn a lost response into a fresh Take without first reading back
the original request and checking the physical item.

## 8. Paired Mobile increment — 11 December 2026

Scope: **My Tasks → Take & Return**, same Shared Item Loan service and physical
labels. No Shift Handover, new custody type, native ERP permission or offline work
is added. Source base is `e8604eb`; owner commit/deployment revision is pending.
Use [the mobile setup guide](USER_GUIDE_MOBILE_TAKE_AND_RETURN.md).

Existing Company/Employee item grants and Start/Complete/Override still apply.
Mobile adds an intersection with enabled pairing, site Allow Tasks, profile
Personal Mobile Enabled and that Company's My Tasks View/Operate. All reads and
receipt reopening recheck current access. No direct shared-terminal API was made
Guest-accessible. Item/home QR input is normalized before the Job is stored.

| Offline verification | Result |
| --- | --- |
| Mobile custody adapter/RPC | **Pass — 20 tests.** Same borrower/custodian/recovery rules, Company and My Tasks View/Operate, QR normalization, device request identity, private worker/HTTP identity separation, cache-expired native receipts, revoked device/panel denial and safe recent-request projection. |
| Shared custody and related mobile regression | **Pass — 133 tests**, combined with the above for **153 Python tests**. Includes Package 1 custody/contracts, mobile identity, Ad Hoc, receiving and task notifications. |
| Browser-side contracts and native asset pipeline | **Pass — 29 Node tests**, including My Tasks/voice/notification regressions and normal/RTL styles through the installed Frappe PostCSS build helper. Mobile JS bundle also built with the installed esbuild toolchain. No dependency upgrade. |
| Isolated Chrome phone fixture | **Pass — 28 checks**, 390px viewport. Existing mobile shell plus custody component: scan/cancel, lost response, same request recovery, old receipt versus later loan, custodian selection/receipt, self-service location rejection, required reason, read-only actions and safe refresh/camera. Synthetic data/fake camera only. |

Reproduce from the app checkout:

```bash
python3 -B -m unittest cfg_kanban.tests.test_mobile_custody cfg_kanban.tests.test_custody cfg_kanban.tests.test_custody_contracts cfg_kanban.tests.test_mobile_phase1 cfg_kanban.tests.test_mobile_adhoc cfg_kanban.tests.test_mobile_receiving cfg_kanban.tests.test_mobile_task_notifications -q
node --test cfg_kanban/tests/test_mobile_custody_ui.cjs cfg_kanban/tests/test_personal_mobile_ui.cjs cfg_kanban/tests/test_mobile_task_notifications.cjs cfg_kanban/tests/test_adhoc_task_ui.cjs
node cfg_kanban/tests/run_mobile_custody_browser.mjs
```

For the native stylesheet check, set `CFG_FRAPPE_NODE_MODULES` to an existing
Frappe-compatible Node dependency directory if there is no sibling Bench. The
browser runner uses an isolated local fixture and temporary browser profile, not
the tester's ERP cookies. The existing mobile authentication runtime is still
required on the real site; the fixture does not validate production passkeys.

Record all mobile site cases below as Pending until tested on the deployed
revision. Include actual iPhone Safari/Home Screen, Android Chrome, and one shared
Service Task terminal. Use separate paired devices/Employees for the race.

| ID | Steps | Expected result | Site result |
| --- | --- | --- | --- |
| M01 | Enable custody/Allow Tasks; give Aina a paired Company My Tasks View row. Open My Tasks. Repeat with feature or View disabled. | Entry point appears only in the permitted Company/channel. Direct requests also reject disabled access. | Pending |
| M02 | With View + Operate, scan the existing KEY-007 label on Aina's phone. Cancel once, then confirm Take. | Scan/cancel creates nothing. One saved loan identifies the paired Employee, correct Company and deadline. | Pending |
| M03 | Read the mobile loan on a shared terminal. Try taking the same key there as Kumar. Then receive through Farah on either channel. | Same loan/state, no second issue; permitted receipt closes exactly that loan. | Pending |
| M04 | As Farah on her paired phone, issue Available KEY-007 to Kumar, then receive directly without a borrower report. | Named borrower and issuer are distinct; the saved scope and physical receipt rule remain enforced. | Pending |
| M05 | As Aina, Report Returned. Check Farah's pending-return view and physically receive. | Pending report remains open and overdue if applicable; Farah's receipt closes it. Ordinary borrower cannot accept office receipt. | Pending |
| M06 | Take RAD-003 with optional required saved home Location Card. Attempt return as another borrower and at the wrong location; then correct owner/location. | Unauthorized/wrong-location return leaves the loan unchanged. Correct confirmed self-service return succeeds. | Pending |
| M07 | Downgrade My Tasks to View-only; try known write and people-form calls directly as well as UI. | Permitted lists/history remain, actions are masked and writes/roster form are denied. No generic ERP rights are added. | Pending |
| M08 | Remove item/Company/panel/profile access or revoke the phone after a result is cached. Open its old receipt and direct item/context/history calls. | Affected next requests fail; cached data is not returned after revoked scope. Other authorized devices retain access. | Pending |
| M09 | Lose the response after Take/Return; check the original request, leave/reopen, check Recent custody requests, and retry after result-cache expiry. Open an old return after a newer loan begins. | Original device-bound outcome is read once without another write; current custody is shown separately and a later loan stays intact. | Pending |
| M10 | Lim marks lost/damaged and recovers with reason/physical verification. Try closing without receive authority; then test the explicit receive option if approved. | Same supervisor/Override and separate receiving checks as the shared terminal. Keeping the loan does not release holder accountability. | Pending |
| M11 | Keep a form, typed scan, camera or task recording open across refresh/push events. Switch Company/panel or lock/sign out when safe. | No automatic navigation, input loss, false completion or old-Employee content. Real camera permissions and narrow-screen layout work. | Pending |
| M12 | Race mobile against shared terminal and two phones on the same Available item; repeat an identical request and run ordinary Tasks/voice/notifications/receiving/Driver Route. | One active loan, no duplicate event; unrelated behavior and generic native DocType access remain unchanged. | Pending |

Capture item/loan/Mobile Operation references, timestamps, actual browser/device and
deployed Git revision. Do not record QR credentials, session cookies or raw private
payloads in acceptance evidence. Needs Review uses the existing office review path,
not deletion or a second blind mutation. The separate Package L1 production gate
remains independent of custody/mobile acceptance.


## Package 2B — Shift Handover acceptance

Working base: `9b60057`. Setup and exact two-channel steps:
[USER_GUIDE_CUSTODY_HANDOVER.md](USER_GUIDE_CUSTODY_HANDOVER.md).
Package 2A and older offline results above are historical; the following records
this increment. Offline doubles are not deployed-site or physical-device evidence.

| Deployment fact | Record before live testing |
| --- | --- |
| New Package 2B commit / deployed revision | Pending owner commit/deployment |
| Site / owning Company / site timezone | |
| Aina / Kumar / Mei / Farah / Lim actual Employee IDs | |
| SCN-001 native Item / test Loan / Handover IDs | |
| Terminal account / paired devices / browser versions | |
| Test date / tester / reviewer | |

| Offline validation | Result |
| --- | --- |
| Python custody, handover, mobile, install/workspace, Service/Ad Hoc, receiving and notification regression | Pass — 313 tests, including exact-loan handover, current locking receipt reads, fake-lock competing actions, rollback, recipient/company revocation, immutable issue/deadline, event privacy and trusted mobile scan normalization. No live MariaDB. |
| Node UI and native mobile stylesheet checks | Pass — 30 tests, including normal/RTL Sass through the existing installed Frappe build dependencies. |
| Isolated Chrome shared-terminal fixture | Pass — 40 checks, including scanner-only proposal/acceptance/cancellation, required QR/physical/reason, pending responsibility, retry, identity change and safe refresh. Synthetic records. |
| Isolated Chrome 390px mobile fixture | Pass — 39 checks, including incoming inbox, camera scan, mandatory receipt, same-loan acceptance, reject/expiry, view-only, original receipt and safe refresh. Synthetic records/fake camera. |
| Source syntax / JS bundle / scoped whitespace | Pass — changed Python/JavaScript/JSON syntax, bundled mobile JavaScript and scoped whitespace; native bench build remains an owner deployment check. |

Reproduce the focused suites from the application checkout:

```bash
python3 -B -m unittest cfg_kanban.tests.test_custody cfg_kanban.tests.test_custody_handover cfg_kanban.tests.test_custody_contracts cfg_kanban.tests.test_mobile_custody -q
node --test cfg_kanban/tests/test_mobile_custody_ui.cjs
node cfg_kanban/tests/run_custody_browser.mjs
node cfg_kanban/tests/run_mobile_custody_browser.mjs
```

The full related Python regression also runs `test_installation`,
`test_setup_workspace`, `test_job_architecture_workspace`, `test_adhoc_tasks`,
`test_mobile_adhoc`, `test_service_task_lifecycle`, `test_service_location_scans`,
`test_operator_session_health`, `test_mobile_phase1`, `test_mobile_receiving` and
`test_mobile_task_notifications`. Node regression includes
`test_personal_mobile_ui.cjs`, `test_mobile_task_notifications.cjs` and
`test_adhoc_task_ui.cjs`. Use existing installed build dependencies through
`CFG_FRAPPE_NODE_MODULES` to run the native normal/RTL check without skipping it;
do not install or upgrade Bench dependencies just for this feature.

| Case | Procedure | Required outcome | Live result |
| --- | --- | --- | --- |
| H01 | Enable Shift Handover on an Available SCN-001; use a 30-minute window. Try 0, fractional and >1440. Also enable the linked checkbox on a Shared Item Loan. | Both supported setups work; invalid windows reject. Only released types are selectable. Existing QR remains identical. | Pending |
| H02 | Aina takes SCN-001; record Loan, borrower, issuer/time, policy and Due By. Propose to Kumar on shared terminal with condition note/reference. | One Pending KCHV, same open KCLN, Aina still holder; exact named parties/expiry shown. Return/report is blocked while pending. | Pending |
| H03 | Kumar opens Incoming Handovers on his paired phone; Mei scans the same label. | Kumar sees the request and necessary custody details. Mei gets only the permitted availability/pending indicator, cannot see private notes or accept. | Pending |
| H04 | As Kumar, try accept without item scan, wrong item's QR, replaced QR or unchecked physical receipt. Try direct requests as Aina, Mei, Farah and Lim. Then scan current SCN-001 and confirm physical receipt as Kumar. | Invalid attempts change nothing. Only Kumar succeeds. Same Loan now has holder Kumar; original borrower, issuer/time, current/initial deadline and policy remain unchanged. | Pending |
| H05 | Repeat in reverse channels: Kumar proposes on phone, Aina accepts on shared terminal. Complete scanner-only fullscreen using printed command/choice/Confirm labels. | Same policy, recipient check, audit and custody record in both channels; no mouse/keyboard needed beyond scanner for shared flow. | Pending |
| H06 | Recipient rejects with empty then valid reason. Propose again; sender, completing custodian and scoped Override supervisor cancel separately with reasons. | Missing reason denies; each resolved request retains actor/time/reason; holder unchanged. No supervisor/custodian accepts as recipient. | Pending |
| H07 | Use a one-minute window on a fresh test Loan. Wait beyond expiry with scheduler paused/delayed. Attempt acceptance, read context, then Record Handover Expiry or resume scheduler. | Clock denies acceptance immediately. Reads do not write. Expired indicator remains until explicit/background resolution; holder and Loan remain unchanged. Scheduler records system audit, never a fictional Employee. | Pending |
| H08 | Two recipient devices submit the same acceptance simultaneously. Repeat with competing accept/cancel and two simultaneous proposals. | One committed resolution/pending proposal, correct unique nullable open key and clean stale/permission conflict for loser. No deadlock, second holder or duplicate Event. Test real MariaDB, not only fake locks. | Pending |
| H09 | Lose replies after propose, accept, reject and cancel. Retry original request/readback; reopen old acceptance after another accepted handover and after final return/new Loan. | Original outcome is returned without another transition. Current custody is shown separately. Later holder/Loan stays unchanged. A different payload cannot reuse the nonce. | Pending |
| H10 | Change target responsibility/profile/Company scope, My Tasks Operate/View, pairing state or private terminal Company restriction after request or before worker runs. | Revalidated request/result access denies as appropriate; no custody loss or privilege escalation. Restoring legitimate scope does not require ERP manager/Employee User Permission grants. | Pending |
| H11 | Set old Loan handover-disabled, then enable Item default. Change acceptance window during a newer enabled loan. Try remove flag/type/active status. | Old Loan stays disabled until physically returned/reissued. Existing enabled Loan keeps its saved window. Removing in-use workflow/type or retiring rejects. Due policy is not reset by handover. | Pending |
| H12 | With a pending request, Lim marks lost or damaged with reason. Try recipient acceptance; recover under existing rules. | Pending request atomically cancels with audit, Item holds, same holder remains. Recovery/physical return needs existing explicit authority; no orphan pending fence. | Pending |
| H13 | Cancel a pending request for physical return, then custodian confirms receipt. Test self-service home scan on a separate item. Issue/return twice more and hand over again. | Correct exact Loan closes once. Subsequent nullable unique keys allow normal issues/proposals; prior QC/stock/Handling Unit flows are untouched. | Pending |
| H14 | Switch operators/unlock users while a form or camera is open; leave an unfinished form during refresh; open old receipts as a former holder; inspect native forms/API access. | No cross-identity late content/write, draft replacement or token loss. Former holder sees only relevant own history. Direct native roles/reports remain unchanged; Loans/Handovers/Events cannot be arbitrarily edited/deleted. | Pending |
| H15 | Inspect audit and encrypted queued mobile acceptance safely as admin; test malicious notes and direct extra fields/forged marker. | Actual actor/session/time, exact request and prev/new holder retained. QR/session secrets absent from Event and queued acceptance payload; forged marker/extra fields rejected, notes escaped. Do not paste secrets into test records. | Pending |
| H16 | Repeat existing T01–T12/E01–E07/M01–M12 where affected, scheduled/Ad Hoc Service Task scans, receiving and task notification workflows; confirm no ERP stock/asset entries from custody. | Existing workflows and permissions work. Physical iPhone Safari/Android Chrome, scanner/printer and network interruption acceptance recorded on deployed revision. | Pending |

Live acceptance is not complete until the table is filled with actual evidence
and any accepted exception. Before broader CFG Kanban production go-live,
complete the independently partially tested
[Package L1 Transfer gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).


## Package 3A — Employee Assignment acceptance

Working base: `61ab591`. Exact setup and procedures:
[USER_GUIDE_EMPLOYEE_ASSIGNMENT.md](USER_GUIDE_EMPLOYEE_ASSIGNMENT.md).
Earlier package results above remain historical. This section records the
Employee Assignment increment; offline tests do not constitute live acceptance.

| Deployment fact | Record before live test |
| --- | --- |
| Package 3A commit / deployed revision | Pending owner commit/deployment |
| Site / Company / timezone | |
| Aina / Kumar / Farah / Lim actual Employee IDs and custody scopes | |
| PHN-002 native Item / Loan / QR label | |
| Shared terminal account / paired phone IDs / browser versions | |
| Test date / tester / reviewer / exceptions | |

| Offline verification | Result |
| --- | --- |
| Python custody, Assignment, handover, mobile, installation/workspace, Service/Ad Hoc, receiving and notifications | Pass — 341 tests. Includes 22 Assignment lifecycle/authorization/recovery/concurrency tests and 6 paired Assignment tests, plus existing custody/mobile regressions. Fake SQL/locks only. |
| Node UI and normal/RTL mobile Sass | Pass — 31 tests using existing installed build dependencies; no upgrade. |
| Isolated Chrome shared-terminal fixture | Pass — 47 checks including scanner issue, required fields, exact recipient scan/physical acceptance, separate review/return display, recall and receipt; prior custody checks retained. |
| Isolated Chrome phone fixture, 390px | Pass — 54 checks including pending inbox, camera acceptance, form/refresh protection, review flags/review actor, recall, receipt and recovery; synthetic data/fake camera. |
| Applied source / JS bundle / whitespace | Pass — changed source syntax, bundled mobile JavaScript and scoped whitespace. Native bench build and migration remain owner deployment checks. |

Focused reproduction from the application checkout:

```bash
python3 -B -m unittest cfg_kanban.tests.test_custody_assignment cfg_kanban.tests.test_mobile_custody_assignment cfg_kanban.tests.test_custody cfg_kanban.tests.test_custody_handover cfg_kanban.tests.test_mobile_custody cfg_kanban.tests.test_custody_contracts -q
node --test cfg_kanban/tests/test_mobile_custody_ui.cjs
node cfg_kanban/tests/run_custody_browser.mjs
node cfg_kanban/tests/run_mobile_custody_browser.mjs
```

The full related Python run also covers installation, Setup/job workspaces,
Ad Hoc/mobile Ad Hoc, Service lifecycle/location, operator session health,
mobile identity/receiving/task notifications. Node regression adds personal-mobile,
notifications and Ad Hoc UI, with the existing `CFG_FRAPPE_NODE_MODULES` dependency
path for normal/RTL Sass. Use the current installed tools; do not upgrade Bench.

| ID | Test procedure | Required outcome | Live result |
| --- | --- | --- | --- |
| A01 | As admin create PHN-002, Card Type Employee Assignment, Company/scopes, 90 review days and 1440 acceptance minutes. Try 0/fraction/out-of-range defaults. Print label; reprint after changing an Available Item's type. | Positive whole limits enforced. QR remains stable; human type prints correctly. Native Item/Loan options admit all released types, including primary Shift Handover. | Pending |
| A02 | Farah issues to Aina with future Review Due, required condition and no planned return. Omit each required field, try self-Take as Aina, and try issuing as unrelated borrower/supervisor without custodian scope. | Only authorised custodian Start can issue; only eligible active recipient with Start can be selected. One Loan reserves the Item, issuer remains holder, no shared due deadline. | Pending |
| A03 | Aina opens Assignments Awaiting Me on phone; Kumar scans the same Item. Test wrong/no/replaced QR, missing physical receipt and issuer/supervisor accepting as Aina, including direct requests. | Aina gets necessary addressed details. Kumar gets only scoped availability. Only named recipient with current QR/physical receipt succeeds. Same Loan becomes Assigned; original issuer/time/policy preserved. | Pending |
| A04 | Repeat reverse channels and complete shared-terminal issue/accept/return in fullscreen using only scanner command/choice/value labels. Use phone camera and an unfinished form during refresh. | Same record/policy on both channels, scanner flow completes, camera fills correct field; no unsafe refresh, focus loss or cross-identity late result. | Pending |
| A05 | Advance the review deadline on a test assignment; keep planned return blank. Then use another with explicit past planned return. Check My Assigned Items, Active Assignments, Review Due, Return Overdue and Shared Overdue. | Review Due and Return Overdue independent of stored status. No planned return gives no return-overdue flag. Assignment never enters Shared My Open Loans/Overdue. Lists/ties order consistently. | Pending |
| A06 | Farah records a review with next future date and note. Aina attempts own review; Lim corrects dates with/without reason and removes a planned return explicitly. Change Item defaults during open assignment. | Authorised reviewer/actor/time saved. Assignee cannot self-certify. Corrections require scoped Override/reason; initial dates and existing issue deadline/policy remain intact. | Pending |
| A07 | Aina requests return with reason. Try receiving as Aina/Kumar/non-receiving supervisor, without physical check or without condition. Farah then receives, with known or honestly unknown hand-in actor. | Recall keeps holder and open Loan. Only current receiver with Complete, condition and physical receipt closes exact assignment. Actual requester, receiver and optional hand-in actor remain distinct. | Pending |
| A08 | Recipient rejects; custodian/supervisor cancels a new issue; leave another beyond expiry with scheduler delayed. Attempt second issue and acceptance after expiry. | Reject/cancel/expiry do not release Item. Server clock blocks late acceptance independently of scheduler; issuer accountable, Awaiting Assignment Recovery remains reserved. | Pending |
| A09 | Receiver recovers unaccepted issue as Never Handed Out or Physically Received Back. Omit reason/condition/physical verification/disposition and attempt as recipient. | Invalid/unauthorised attempts change nothing. Truthful explicit physical recovery closes same Loan, retains Rejected/Cancelled/Expired decision and permits a later issue with a new Loan. | Pending |
| A10 | Two channels issue simultaneously; two recipient devices accept simultaneously; race accept against cancel, recovery or scheduler expiry. | One committed allocation/resolution; other request has clear stale/permission result. Real MariaDB has no duplicate open key, second holder, partial audit or deadlock. | Pending |
| A11 | Lose replies for issue/accept/receive/recovery/review; retry original nonce or reopen receipt after a new issue/handover and cache expiry. Attempt changed payload under same nonce. | Original outcome once; current custody separately reprojected. Later holder/Loan stays intact; changed details rejected. Device-bound request cannot read another phone's receipt. | Pending |
| A12 | Revoke profile/device/My Tasks Operate/View, borrower role or Company scope before acceptance/worker/result read. Depart or transfer an assigned Employee; inspect as custodian and receive exact item. | Next request/worker checks current access. Custodian still follows open assignment; inactive-holder flag honest. Known departed holder can be recorded as hand-in without granting them access. | Pending |
| A13 | Enable Shift Handover before issue; accept Assignment, hand over to Kumar, and verify original assignee/acceptance versus current holder. Try recall/receipt while handover pending, or handover after Return Requested. | Recipient-confirmed transfer uses same QR/Loan; review/planned return and original attribution preserved. Conflicting actions blocked. Primary Shift Handover Loan saves under native metadata after migration. | Pending |
| A14 | Mark pending/accepted assignment lost or damaged; recover; try closing via generic shared Return or recovery disposition instead of assignment condition workflow. Try native direct edits/deletes/type change/retirement while open. | Hold/issuer or holder retained; acceptance/invalid closure blocked. Dedicated physical recovery/receipt with condition required. Holds not silently cleared; native controlled fields, history and type fences protected. | Pending |
| A15 | Inspect safe audit/queued request fields as admin, try forged mobile scan marker and extra workflow fields, malicious condition text and unrelated history read. | Exact actor/session/Loan/dates/reasons retained. No raw QR/credential in Event/queued acceptance; forged fields denied, text escaped, private assignment/personnel data not exposed. | Pending |
| A16 | Re-run affected Shared Loan, handover, Service Task, mobile receiving/notification and print tests. Verify no stock/accounting transactions from custody. Record actual phone/scanner/printer/native-permission results. | Existing operational behavior and permissions preserved; no new ERP manager/User Permission requirement or accounting posting. All required live evidence recorded on deployed revision. | Pending |

Do not mark the package production-accepted from these offline counts. Record
actual deployed results and accepted exceptions. The separate partially tested
[Package L1 Transfer gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) must still be
completed before broader CFG Kanban production go-live.


## Direct return scanning regression

Working base: `fd37f9c`. This fix addresses the shared **Take & Return** return
sheet ignoring direct Item QR and home Location UUID scans. No schema or
permission change is needed. Record the new commit, deployed site/revision,
scanner model/prefix configuration, browser and actual results below.

| Offline check | Result |
| --- | --- |
| Python related custody/mobile/service regression | Pass — 352 tests, including 11 identity/confirmation cases for UUID versus distinct QR alias, AIM prefix/case/URL forms, exact Item/Loan/action, scope, active same-Company home, no-write recognition and historical receipt readback after Location retirement. |
| Node UI/asset/Service checks | Pass — 33 test entries; includes 52 existing Service Task UI checks and normal/RTL mobile styles. |
| Isolated shared Chrome fixture | Pass — 60 checks, including 13 direct-return scanning checks. Uses synthetic records; no real ERP session or physical scanner. |
| Final source and whitespace | Pass — changed Python/JavaScript syntax and scoped whitespace; deployed asset loading remains an owner check. |

```bash
python3 -B -m unittest cfg_kanban.tests.test_custody_scans cfg_kanban.tests.test_custody cfg_kanban.tests.test_custody_handover cfg_kanban.tests.test_custody_assignment cfg_kanban.tests.test_mobile_custody cfg_kanban.tests.test_mobile_custody_assignment cfg_kanban.tests.test_custody_contracts -q
node --test cfg_kanban/tests/test_mobile_custody_ui.cjs cfg_kanban/tests/test_service_task_lifecycle_ui.cjs
node cfg_kanban/tests/run_custody_browser.mjs
```

| Case | Procedure | Required outcome | Live result |
| --- | --- | --- | --- |
| R01 | Open shared Take & Return and scan the actual Item label while My Open Loans is displayed. Repeat while safe refresh is loading. | Direct Item lookup without numbered selection; scan retained during list refresh; no Take/Return is submitted. | Pending |
| R02 | Open Confirm Return on a home-scan-required Self-service Loan. Scan the home Location Card's printed UUID into Confirmation Scanner without first choosing a field. Repeat with a distinct printed QR value and uppercase UUID/AIM-prefixed scanner output. | Saved home recognized; field resolves to its native ID; state remains On Loan until explicit Confirm. | Pending |
| R03 | Scan into the Home Location data field and press Enter; then scan explicit Confirm. | Enter verifies/fills identity only; Confirm closes the exact Loan once. | Pending |
| R04 | Rescan the current Item through the open sheet/main scanner; then scan another custody Item QR. | Current Item acknowledged without replacing the sheet. Different Item rejected, target fixed and confirmation blocked until correct rescan or Cancel. | Pending |
| R05 | Scan a different Location, wrong Company Location, inactive/blocked saved Location and an arbitrary ID. Retry correct saved Location. | Invalid inputs cannot return the Item. Existing owner/Company/Complete and saved-home checks stay enforced. Correct rescan remains possible without closing a valid form. | Pending |
| R06 | Click Confirm during delayed scan verification; cancel/switch identity before a delayed reply arrives. Retry an uncertain original write with its frozen payload. | No premature/duplicate return, stale form refill or cross-identity data. Cancel scrubs old form; original write retry remains fixed. | Pending |
| R07 | Close custody and scan a normal General Service Point, Task, reusable Action Card and operator credential/URL. Exercise numbered fields, reasons, assignment and handover acceptance. | Existing scanner paths/actions still work; custody does not intercept when closed; explicit operator-URL flow remains available. | Pending |
| R08 | On a paired phone enter/scan the saved home UUID then confirm return. Inspect private queue/audit safely; test unauthorized read/direct return and record-ID attempt for acceptance. | Same exact-home rules; queue keeps canonical Location reference, not raw UUID. Scoped read creates no transaction, grants no permission and cannot manufacture an Item receipt QR. | Pending |

Actual scanner acceptance and deployed revision: **Pending**. Previous custody and
separate Package L1 production-acceptance requirements still apply.


## Home Point Contents and independent return receipt

Working base: `fac5991` (11 December 2026); changes pending owner commit/deployment.
No live records, permissions, deployments or ERP balances were changed by local
verification. Record the final deployed revision and physical scanner acceptance
below before treating these scenarios as site acceptance.

Automated verification: **473 Python tests passed** (including 19 new home-point/
independent-receipt cases), **47 Node test entries passed** (including 14 new
Logistics UI checks and 52 existing Service Task UI assertions). JavaScript,
Python/JSON syntax and scoped added-line whitespace checks pass. These are
offline ORM/RPC/DOM tests; native MariaDB, real browser/scanner and deployment
acceptance remain pending. New focused tests cover exact
QR/UUID aliases, no-write reads, Company and borrower/custodian scope, privacy,
loan home snapshots, invalid/disabled cards, idle activity, page/refresh races,
independent shared/mobile receipt and the Self-service home-scan gate.

| ID | Action | Expected | Site result |
| --- | --- | --- | --- |
| HP01 | Create a Home Point Location Card for KEY-DRAWER-01 with Location Company and no Master/Warehouse. Print Home Point QR. | Same Company snapshot and permanent QR/UUID; no ERP document; dedicated home-point label. Missing Company or changing established Company fails. | Pending |
| HP02 | Link shared custody items to that Card under both return policies. Scan the printed QR, UUID, uppercase UUID and normal scanner output in main Logistics. | Same Home Point Contents opens. No loan/stock/audit mutation from a scan. | Pending |
| HP03 | Take one item and report another returned. Hold another damaged item; leave one Available. | Actual statuses remain distinct; only Available is available. Overdue is separate. | Pending |
| HP04 | Scan as an eligible other borrower, custodian, outsider and wrong-Company operator. Repeat by direct authenticated endpoint. | Authorized rows/totals only. Other holder names restricted; authorized receiver sees permitted details. No unauthorized Item QR/action/media data. Wrong Company denied. | Pending |
| HP05 | Use two points with the same Location Reference and same Home Return Point text. | Exact Card Link selects the items; text names do not combine points. | Pending |
| HP06 | Change an Item's default Home after checkout, then normally return and issue again. Include an older unlinked open Loan. | Old Loan keeps original point until returned; the next Loan uses revised point. Unlinked history is not retroactively moved. | Pending |
| HP07 | Load 21 items; use touch and printed HOME_NEXT/PREVIOUS/REFRESH/CLEAR commands. Scan in full-screen kiosk mode without mouse/keyboard beyond scanner. | 20 rows/page, stable paging, clear/refocus; no mutation. Record actual scanner model and deployed revision. | Pending |
| HP08 | Keep view open while another terminal returns an item; open a dialog/transaction mode; switch operator/point during a delayed lookup. Revoke access. | Safe refresh shows current status, preserves dialog/scroll/focus and does not renew idle activity. Late replies cannot restore old identity/point. Failed scope read clears stale contents and retains ERP/operator login. | Pending |
| HP09 | Reuse an operational warehouse/dispatch/receiving Location Card linked to custody items. | Existing authorized stock console remains, with permitted contents alongside; custody scope does not grant stock operations. | Pending |
| IR01 | Give a Supervisor borrower eligibility and scoped receiving authority, then have them take and try to confirm their own Custodian Confirmation return, including direct API/paired mobile. | Their Confirm Return/receiving capability is absent, explanation visible, direct/queued operation denied. No loan/audit mutation. | Pending |
| IR02 | As that Supervisor report returned, then have another authorized custodian confirm physical receipt. Repeat for a named custodian's own loan. | Separate receiver closes once with actual accepted_by; holder/reporting actor preserved. | Pending |
| IR03 | Mark that holder's item damaged and attempt Found/Return to Service + Confirm Physical Return as the same Supervisor. | Self-receipt denied; Keep Current Loan remains available. Different receiver can complete receipt. | Pending |
| IR04 | Configure a Self-service Return with required Home scan, then borrow as a Supervisor with receiving authority. | Own return still allowed only through Self-service rules; missing/wrong Home fails and correct scan succeeds. Receiving authority cannot skip it. | Pending |
| IR05 | Receive an accepted Employee Assignment while its holder also has custodian authority; separately cancel/recover an unaccepted never-handed-out issue as its issuer. | Accepted holder cannot self-receive; different receiver works. Existing unaccepted physical recovery remains intact. | Pending |
