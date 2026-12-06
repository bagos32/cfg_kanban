# Service Task Floor — configuration and acceptance

Base checkout: `b749ab2`. Owner commit/deployed revision: **Pending**.
Local implementation checks do not replace native ERPNext/Smart TV acceptance.
Canonical settings and source field definitions are in
[USER_MANUAL.md — Service Task Floor](USER_MANUAL.md#service-task-floor--shared-configurable-dashboard-lists).

## Setup

1. Deploy through the existing owner-run migration/build/cache/restart process.
   This adds Dashboard Profile settings, shared column alignment/format, and three
   native Task indexes (`cfg_task_floor_due`, `cfg_task_floor_completed`,
   `cfg_task_floor_requested`). Existing Task data, assignments and browser pairings
   are not rewritten. No Google/S3/voice environment setup is needed for the monitor.
2. In **CFG Kanban Dashboard Profile**, create `Service Tasks — Company A`, active,
   Company A, View Type **Service Task Floor**, Access Mode **Read Only**.
   Start with Service Task List, refresh 30 seconds, horizon 24 hours, Include All
   Actionable Overdue Tasks on, 8 Task rows/page, maximum 200.
3. Keep default columns, including Assigned Operator and Assigned Supervisor. Use
   Reset Default Columns after selecting this View Type. Open column rows to change
   Show, order, width, alignment and compatible date/number formatting. Review the
   relative-width preview; save and select **Open Saved Screen**.
4. Use an office reader whose native Profile, Company and Task Read scope includes
   the intended floor. Employee names are optional native-readable fields; without
   Employee Read, IDs already on readable Tasks remain usable. Filtering by those
   IDs does not require confidential Employee/Asset master access. Do not grant HR
   manager roles simply to populate a monitor. Private evidence playback is never
   part of this display.
5. On a separate browser/TV open `/kanban-display`, request a pairing code and approve
   it in **CFG Kanban Display Manager** with Company A and this Profile. Use Browser
   Pairing only. Check device Location, theme/scale, page rotation and stale interval
   using the existing Display settings and fleet health page.
   Select Company first: the Dashboard Profile picker includes active, same-Company
   Service Task Floor profiles and displays their saved **Profile Name**, not just
   the View Type. For an already-paired TV, select its Existing Display, choose the
   saved Profile and click **Configure**. Changing the Profile needs no re-pairing.

## Test people and Tasks (test data only)

Use active Kanban Employees Sara (Supervisor), Ahmad (owner), Mei (helper), Ali
(same-team peer) and an employee outside Company A. Employee Desk accounts are not
required. Use the existing Ad Hoc Card workflow to create Task A for Ahmad/Mei,
Task B from the same Card and a task for Ali. Fill all required written briefing
fields before Publish. Also use a recurring Schedule with two existing independent
occurrences, one unassigned occurrence, one overdue Task requested in an older
period, and a Task with no deadline. Do not generate duplicate records for display.

## Native-site checks

Record revision, profile, Task IDs, person, observed results and time for each row.

| Check | Expected | Live result |
| --- | --- | --- |
| Private draft / publish | Draft is never visible. Published occurrence appears after refresh/cache expiry. | Pending |
| Separate occurrences | A/B and both recurring occurrences retain separate Task references, even with one source Card/Schedule. | Pending |
| Operator assignment | Ahmad is shown before Start; Mei starting does not change ownership. | Pending |
| Actual attribution | Started By, Last Reporting Operator, Completed By and Verified By are distinguishable. | Pending |
| Supervisor assignment | Save Sara as `assigned_supervisor` before work starts. Both scheduled and Ad Hoc rows show Sara; another authorised verifier remains separate. Reassign explicitly with a reason and confirm grouping/filter refresh. | Pending |
| Unassigned | Explicit Unassigned label; Unassigned Only filter and board count agree with Task records. | Pending |
| Reassignment | Change Named Team through the authorized Task interface. Next fresh snapshot shows the effective assignment; Original Assigned Operator uses the actual publication Event or Not Recorded if absent. No loss of audit. | Pending |
| Progress | Mei reports progress, then refresh. Persisted count/latest progress time changes; instructions/voice/evidence stay in Task Panel. | Pending |
| Verification / correction | Complete enters Awaiting Verification when required. Reject returns Correction Required. A full saved checklist does not count as Completed. | Pending |
| Deadlines | Actual status stays unchanged. Overdue and Due Soon are separate. Include Overdue keeps older work visible outside today's occurrence range. | Pending |
| Retention | Enable Completed; test Current Day, Hours and a readable overnight Current Shift. Old requested Tasks completed in the window remain visible. | Pending |
| Cancel/bypass | Optional separate retained rows/counts; never included in successful Completed. | Pending |
| Filters | Company/category/location/asset/workstation/operator/schedule/priority/status/verification/assignment/date/horizon filters match actual records. Unavailable supervisor filter cannot be configured. | Pending |
| All five layouts | Same eligible occurrences and total matches. Group by Employee ID, not only name; equal names do not merge. Follow-up and deadline counts are labelled as overlapping. | Pending |
| Columns | Order, visibility, width, alignment and format match saved Profile on Floor and TV. Private or arbitrary fields are rejected. | Pending |
| Minimum personnel | Only selected columns, row indicators and group identity are returned. No contact details, credentials, salary, raw evidence, media URLs or recording files. | Pending |
| Company/access revocation | Deny native source Read or a Company/row/field permission and refresh. Cached content must not survive the access check; TV clears Task/person content. | Pending |
| TV read-only | Device cookies alone cannot start/assign/progress/complete/verify/reject/bypass a Task or retrieve private Task media. No operational writes appear from display traffic. | Pending |
| Multi-TV cache | Same Profile/authorizing user reuses one build within the cache lifetime; devices retain separate credentials/receipts. Compare query plans/counts and polling load on the real site. | Pending |
| Refresh/stale/revoke | Progress refreshes; unplug network past stale interval and see data clear. Reconnect and revoke Device. Existing heartbeat/acknowledgement and no-cache security stay active. | Pending |
| Device/layout | Check landscape 1080p, 4K, portrait, large text, names, grouped counts, all pages, light/dark themes and actual TV/browser versions. Reduce visible columns if a device cannot fit the chosen layout. | Pending |
| Operational regression | Existing scheduled Tasks, recurrence overlap rules, assignments/helpers, mandatory forms, verification, media and scanner dialogs behave unchanged. TV has no task actions. | Pending |

## Honest limits

- Task `assigned_supervisor` is now a real Employee Link. Old occurrences with no
  assignment show Unassigned; no historical supervisor is fabricated. Configure new
  scheduled defaults and confirm assignments with TEST_SERVICE_TASK_ASSIGNMENTS.md.
  Original scheduled slots still are not stored; date filtering uses `requested_on`.
  Neither verifier/publisher nor a Schedule's moving `next_due_on` substitutes for
  missing historical facts.
- Scheduled tasks currently do not retain the exact permanent Card used to open
  them. Card Number resolves only the actual `adhoc_card` relationship.
- Intermediate checklist ticks are not saved by today's progress form; the display
  reports recorded structured items, actual status, report count and elapsed time.
- New occurrences use their original-personnel snapshot. Legacy Ad Hoc publication
  Events may establish an owner; a later previous owner alone is not proof. No
  historical values are invented or backfilled.
- Evidence counts are available readable originals, not downloaded evidence.
  Denied/invalid evidence is unknown. Native SQL, IAM/private-media playback,
  physical scanner and actual TV acceptance are separate from offline fixtures.

## Local implementation record

- Python regression: **367 tests run; 346 passed, 21 skipped**. Coverage includes the
  Service provider, Sales Queue, pairing/authorization/cache/health, Ad Hoc/native
  Task visibility, lifecycle/recurrence, progress/voice/media and installer checks.
  The 21 skipped tests require an installed Frappe site and its native database
  permission engine. Source-compatibility probes ran against Frappe **15.69.2**.
- JavaScript: **45 cases passed**, including 49 Service Task UI assertions and
  existing Sales, display manager, Ad Hoc, voice, lifecycle and field UI checks.
- Real locally built bundles: **18 Chrome checks and 18 Firefox checks passed**
  using synthetic HTTP/data fixtures. Pairing, read-only projection, refresh,
  stale clearing, revocation, Sales/production regression and Service content
  clearing on authorization loss are covered.
- Chrome layout checks: **12 passed** across production/Sales/Service at 1080p,
  4K and portrait; Service checked at both 100% and 150% display scale. The actual
  Frappe PostCSS/Sass asset build was used. Screenshots were visually inspected.
- Synthetic cache/load checks: 1/10/25/50 display clients reused one common build
  in the cache lifetime. Native authorization is rechecked per request; these
  offline timings are not production performance measurements.
- Native site migration/index execution, exact real permission/query plans,
  concurrent real TVs and physical device acceptance remain **Pending**.

No live ERPNext, Employee permission, stock, Task or S3 data was changed by these
checks. Migrations/deployment and live acceptance remain owner-managed.
