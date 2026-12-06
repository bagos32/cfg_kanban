# Ad Hoc Task Card acceptance guide

Base working revision: `b586f9a`, branch `codex/build-initial-cfgkanban-appmain`.
The owner must record the final deployed commit below after their commit/deploy.
Status: increment 1 implemented locally; native ERPNext/device acceptance pending.
Voice increment 2 is implemented as an opt-in extension; runtime/S3/mobile acceptance
is separate and remains pending. See SETUP_AD_HOC_TASK_VOICE.md.

| Acceptance record | Value |
| --- | --- |
| Deployed Git revision | Pending |
| Test Company / site | Test data only; record here |
| Phone/tablet/browser versions | Pending |
| Supervisor / operator witnesses | Pending |
| Actual private media bucket/environment | Record name only, no credentials |
| Accepted exceptions | None recorded |

## Prerequisites and sample people

Follow [USER_GUIDE_AD_HOC_TASK_CARDS.md](USER_GUIDE_AD_HOC_TASK_CARDS.md).
Use disposable employees and tasks, not existing production deliveries or stock.

| Person | Kanban profile | Company / responsibility | Notes |
| --- | --- | --- | --- |
| Sara | Supervisor; task Start/Complete/Verify allowed | Test Company A / Floor | Launch, inspect, reassign; reasoned completion |
| Ahmad | Operator; task Start/Complete allowed | A / Floor | Named operator in charge; no Desk login required |
| Mei | Operator; task Start/Complete allowed | A / Floor | Named helper; must still be refused closure despite global Complete flag |
| Ali | Operator | A / Floor | Team-only viewer of Ahmad's jobs; owner of Task C |
| Vera | Supervisor; Verify allowed | A / Floor | Independent verifier when Sara completes on behalf |
| Outsider | Operator | Company B or another responsibility | Must receive no Task detail or evidence |

The shared authenticated ERP user needs existing Kanban terminal access. Do not add
Manufacturing Manager/Stock Manager to floor users for this test. Use an authorized
office configurator for Card setup. Employee/profile scopes must be active.

Create a reusable Task Card with Ad Hoc mode, Company A, Floor default/launch scope,
three active slots, two instruction pictures, two pictures per progress update,
5 MB per picture. Start with the default notes/pictures preset. Optionally prepare a
Manual Request reporting-only Schedule with Start/Progress/Complete/Verify fields,
a conditional mandatory field and independent verification. No stock setup is needed.

## Assignment, visibility and execution

1. Sara opens New Ad Hoc Task on a phone/tablet or scans the reusable QR. Check
   active count and remaining slots. Enter Task A, “Prepare 20 crates of RW Noodle
   at loading bay”, owner Ahmad, helper Mei, due at 15:00 on the test day. Add brief,
   safety, prerequisites and handover text. Preview two instruction pictures; remove a mistaken one.
2. Save privately. Confirm Ahmad, Mei, Ali and Outsider cannot find or open the draft,
   including exact KTASK and direct task/media requests. An authorized supervisor can
   reopen it. Confirm slot count remains zero. Publish Assigned after reviewing.
3. Use the same QR for Task B, same named team, due at 17:00. Publish Task C to Ali,
   no helpers, due at 14:00. Do not change the server clock; a past deadline should
   simply show Overdue. Verify counts 3/3 and no remaining slots.
4. Log in as Ahmad and then Mei. Without scanning the Card or choosing Show All,
   both see A then B before the earlier team-only C. Names and “Owner” / “Helper”
   appear before Start. Add an undated test job after freeing capacity: it comes last
   among direct assignments. Equal deadlines use a stable Task ID tie-breaker.
5. Ali sees A/B as read-only team cards. Test Start, Progress, Complete, form/history,
   upload, confirmation and view APIs directly as Ali: execution and detailed evidence
   must be refused. Outsider receives no Task summary or detail, including direct scans.
6. Mei starts A. Ahmad remains the owner; Started By is Mei. Report notes, configured
   measurements and a progress picture. Check actor/time/report IDs in the history and
   ensure Sara sees the update on the next safe refresh. Instruction pictures remain
   separate and identifiable. A photo for Task B or another report/author is refused.
7. Mei attempts Complete / Correct and Resubmit through the UI and direct API: denied.
   Ahmad completes A after Start, or Sara completes with a reason. Blank supervisor
   reason is refused. Verify actual completer and reason are retained.
8. If verification is enabled, Awaiting Verification still occupies its slot. Reject
   for correction; Correction Required still occupies it. Helper progress remains
   available; only owner/supervisor resubmits. A different supervisor verifies. Verify
   hidden mandatory fields do not block when their visibility condition is false.
9. Closing A leaves B untouched and frees exactly one slot. Existing ERPNext stock,
   Movement Manifests, Stock Entries, DNs, Work Orders and Job Cards are unchanged.

## Races, interruption and authority changes

- At the limit, submit two separate drafts simultaneously from two supervisor sessions
  while only one slot is free. Exactly one publication succeeds; the other remains a
  private draft. Repeat against native MariaDB/RQ/web concurrency on the site. Local
  row-lock doubles are not native transaction acceptance.
- Double tap Publish, repeat the scan, retry a lost save/publication response and
  resend the same request identity. One assignment and one publication audit result.
- Change a private draft in another supervisor session while the first is uploading.
  The stale publisher must review the current draft instead of publishing changed work.
- Retry one Progress update with the same identity. Keep one report and its media IDs.
  Reopen an interrupted form: detect a recorded update or resume its original pictures.
- Remove Mei with Change Responsibility and a reason/current revision. Her next request
  cannot execute or obtain fresh evidence. She may still have a team summary. Verify
  inactive profiles, changed responsibility/workstation and Company restrictions.
- While a form, native photo picker or upload is open, trigger live changes from
  another terminal. Inputs and scroll must not be replaced. Close normally, then verify
  safe refresh. Switch operator in another same-origin page: protected dialogs close
  and scrub without clearing the replacement login or submitting the old form.
- Test native Task/child/media CRUD routes as a normal ERP user. Controlled ad hoc
  assignments cannot be changed through generic forms/REST; normal scheduled Task
  permissions and native ERP permissions remain in effect.

## Scanner and media checks

Use printed command labels from Ad Hoc Service Tasks. Scan an exact KTASK before
Start/Progress/Complete. Use numbered field selection and NEXT/PREVIOUS_MATERIALS
to reach more than ten fields. Clear a mistaken helper list/input, then publish;
verify no ambiguous task is automatically selected. Verify focus after success,
validation error and Cancel in kiosk/full-screen mode. Native camera/file capture
also needs the phone/tablet touch test.

Check count/size limits, invalid MIME, upload retry, failed/pending upload publication
blocking, and removal before publication. A recorded progress picture cannot be
archived; published instruction pictures cannot be altered. Verify actual S3 CORS,
photo decoding, private preview expiry and current access checks. No presigned URLs
or photo binaries should be persisted in Task history or SQL fields.

## Scheduled-task regression

With Ad Hoc mode off, verify existing Task Card QR and Location/Asset scopes, manual
requests, time intervals, Prevent/Skipped While Open, existing assignment visibility,
Start-before-progress/completion, dynamic forms, checklist, supervisor assistance,
DocType Action gates, verification, correction, media and existing live-refresh guards.
Old tasks and schedules require no conversion or permission grants.

## Local checks and remaining delivery

Local checks on 5 December 2026 (test doubles and localhost fixtures only):

| Check | Result |
| --- | --- |
| Python regression suites | 153 passed, including 29 focused Ad Hoc tests |
| Node test cases | 19 passed; includes 48 Service Task lifecycle UI checks |
| Isolated Chrome sample-task fixture | 18 passed |
| Isolated Firefox sample-task fixture | 18 passed |
| Changed Python/JavaScript syntax and DocType schema checks | Passed |

Python suites: `test_adhoc_tasks`, `test_service_task_lifecycle`,
`test_service_schedule_overlap`, `test_service_location_scans`, `test_media_contract`,
`test_process_task_contract`, `test_doctype_action_task_binding`,
`test_field_conditions` and `test_doctype_action_card`.
Node suites: `test_adhoc_task_ui.cjs`, `test_service_task_lifecycle_ui.cjs`,
`test_field_ui.cjs`. Browser runner: `run_adhoc_task_browser.mjs`, including numbered
employee choices, private drafts, instruction photos, lost-response retries,
same-team parallel jobs, operator switching and focus restoration.

The threaded capacity/publication tests use transaction and row-lock doubles. They
are not a substitute for two independent MariaDB connections on the test site.
No live ERPNext record, S3 object, stock document or Google request was used.
All live/native/device rows above remain pending, including direct REST/child access,
actual S3 uploads/CORS/private URL expiry, physical scanner and camera capture.

For completion history, scan a closed Task's exact ID, then open Instructions /
Pictures. Verify the recorded starter, completer/submitting actor, verifier and
recorded times while the ordinary open queue continues to omit closed assignments.

Normal owner-managed migration is required to sync new Card/Task fields and the
three child DocTypes, then build the app, clear cache and restart workers/web code.
There is no data conversion, stock posting, Google setup or dependency upgrade.
Record the deployed Git revision and all live/device observations before acceptance.

**Voice rows — implemented in increment 2, site/device acceptance pending:** 45-second proposed default and
configurable ceiling, one clip per instruction field/progress update, countdown and
auto-stop, preview/replacement, microphone denial fallback, actual stored type/size/
duration validation, oversized clip rejection and scoped playback. Complete these
using the voice setup guide; do not mark the voice scenario passed from photo tests.

Scanner selection has two levels: choose an input with CFG:SELECT:1–10, then
choose a displayed value for owner, helper, Card or other selection inputs. Paging
applies at both levels. CFG:CMD:ADHOC_TASK_FIELDS returns to input choices. Each
helper selection appends one named helper; Clear Selected Task Input clears the list.

## Voice increment local verification

Voice increment checks on 5 December 2026: 170 combined Python tests passed (17
voice tests plus the existing 153); 22 Node test cases passed, including 48 existing
Service Task UI checks. Isolated Chrome and Firefox each passed 19 voice-browser
checks and18 existing assignment/photo checks. The decoder tests use real synthetic
WAV, WebM/Opus, Ogg/Opus and MP4/AAC, including a complete worker flow with synthetic
S3 and real decoding. No live Task, stock, S3 bucket or physical microphone was used.
Syntax, schema and source consistency checks also pass. These local results do not
close the Linux/S3/mobile/scanner acceptance rows.

The existing assignment, helper/owner, capacity, scanner and scheduled-task checks
remain regression requirements. Use SETUP_AD_HOC_TASK_VOICE.md for actual microphone,
S3/version/IAM, decoder worker, native REST and cross-device acceptance.

## Voice playback recovery regression

Base revision: `afdce5d`. Reproduce a missing playback object whose HEAD would return 403
without bucket listing. Conditional creation must succeed with the same source/Task
IDs. Test an existing valid object after a lost write response, a mismatched object
that must never be overwritten, a real PutObject denial, old-start-time requeue
protection, cleared stale retry messages and redacted diagnostics. Verify the signed
conditional header and hook cleanup using an isolated boto3 1.28.85 without network.
Retry validation must wait for its result before asking for the final Save/Publish;
it does not automatically publish work.

Local recovery results: 177 Python tests passed, including real synthetic audio
decoding and the offline old-SDK signing check. All 23 Node regression cases passed,
including 48 Service Task UI assertions. The isolated Chrome and Firefox voice
fixtures each passed 21 checks, including retry-to-ready and preserving a denied
clip. Storage, Task and permissions tests use doubles; microphone capture is
simulated. No live ERPNext or S3 records were changed.

Deployment/live retry acceptance remains pending. Keep the existing uploaded clip
and its Task. No database migration, dependency upgrade, bucket listing grant or
stock/document posting is part of this fix.

## Required publication briefing and helpers outside the responsibility team

Base revision: `482ca28`; changes pending owner commit/deployment.

1. As Sara, save an assignment with title, owner and team selected but all four
   written instruction fields empty. It must remain a private draft. For each
   field, try Publish with that field empty or whitespace-only: Task & Briefing,
   Visible Safety Instructions, Prerequisites and Handover / Post-work Instructions.
   Both the UI and a direct Publish request must refuse without publishing or
   consuming a slot. Save Private Draft must remain usable.
2. Complete the text, save/reopen and publish. Check that Task & Briefing prompts
   for why, what and the expected result. Confirm all four saved Task fields and
   effective instructions retain the written values for reports. Audio alone
   must not satisfy these required text fields.
3. Remove Floor responsibility and Start permission from Mei's test profile while
   keeping her active and in the same Company/workstation scope. Assign her as
   helper to Ahmad. Also check Change Responsibility can select her on an existing job.
   Mei must see the direct assignment and instructions. Before Start, deny her
   Start, Progress/upload and Complete requests. Even granting Start alone must
   not let her Start without the task responsibility.
4. Ahmad starts the Task. Mei can open Report Progress, upload her own report-bound
   picture/voice clip, and record progress. Check actor/time/history and playback.
   She still cannot Complete or resubmit. Team-only members cannot report or upload.
   Removing Mei revokes fresh Task/media/voice access on the next request.
5. Refuse an owner outside the selected responsibility, inactive helper, duplicate
   helper, owner-as-helper, or a helper outside Company/workstation restrictions.
   Retest scheduled Service Task progress, dynamic mandatory fields and verification.
6. Test both touch and the existing Draft/Publish/scanner commands. An incomplete
   Publish must retain text and the open form, show the missing fields, and allow
   scanner selection/correction or private Save. Refresh/operator-switch safeguards
   and in-progress recording protection must remain in place.
   The **Complete required task fields** popup must list all missing written
   sections even if instruction/picture sections were collapsed. **Return to Task**
   (or scanner **CONFIRM/CANCEL** on the warning) closes only the warning, opens
   the missing sections and focuses the first highlighted field. Repeated taps
   must not stack warnings or send Save/Publish/media requests. Warning/status
   text remains outside collapsed sections. Verify operator switching also closes
   and scrubs an open warning and its protected draft.

Local results: 182 Python tests passed across Ad Hoc assignments, private media,
voice validation, dynamic mandatory fields, scheduling, task lifecycle and ERP
action regressions. All 24 Node cases passed, including 49 Service Task UI checks.
Isolated Chrome and Firefox each passed 25 Ad Hoc browser checks with simulated
Tasks/media. No live ERPNext/S3 record, permission assignment or stock was changed.
Live role/profile, phone/tablet, actual Frappe collapsed sections and physical scanner
acceptance remain pending after deployment.

Only Task field labels/descriptions change in schema; use the normal migration and
asset build. There is no data backfill or live record change. Existing published
Tasks do not become uncompletable because their older instructions were optional.

## Incomplete Publish warning regression

Prepared over `6217973`; owner commit/deployment and native site/device checks
remain pending. Required-briefing validation now opens a missing-field popup in
both the Service Task Panel and paired Mobile; warning/status text is outside
collapsed terminal sections. No server validation or publication policy changes.

Local verification: 139 Python cases passed (Ad Hoc/native mobile publication,
scheduled lifecycle, voice and mobile authorization); 22 JavaScript runner cases
passed, including 49 Service Task UI checks and normal/RTL Frappe stylesheet builds.
Isolated Chrome and Firefox each passed 39 terminal browser checks. Chrome's
390px mobile workflow passed 47 checks, including all missing fields, whitespace,
focus return, retained pictures/voice, private saves, duplicate/lost requests and
successful publication. Tasks/media were simulated; no live records were changed.

After the owner's normal asset build/cache clearing, repeat on iPhone Safari,
Android Chrome, actual Frappe collapsed sections and the physical scanner. No new
runtime setting, dependency or database schema migration is required by this fix.
