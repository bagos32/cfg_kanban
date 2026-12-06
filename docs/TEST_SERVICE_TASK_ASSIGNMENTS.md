# Service Task operator and supervisor responsibility — setup and acceptance

Prepared over `b1728b1` in the existing checkout/branch. Record the owner's final
deployed revision and actual site/device results below. Use disposable test Tasks
and employees; no production record, stock movement or payroll entry is needed.

| Acceptance record | Value |
| --- | --- |
| Deployed Git revision / site | Pending |
| Company / test responsibility / location | Test Company A / Floor / Test Bay |
| Supervisor and operator witnesses | Pending |
| Desk, phone, scanner, paired-TV versions | Pending |
| Accepted exceptions | None recorded |

## People and permission setup

Use Employee-based **CFG Kanban Operator Profile** identities. These people do not
need individual ERPNext Desk accounts. Keep Company/workstation scope and the
existing terminal/permission-bridge rules; do not add ERP manager roles merely for
these tests.

| Person | Kanban role and scope | Capabilities |
| --- | --- | --- |
| Sara | Active Supervisor; A / Floor | Can Start, Can Complete, Can Verify Tasks |
| Vera | Active Supervisor; A / Floor | Can Start, Can Complete, Can Verify Tasks |
| Ahmad | Active Operator; A / Floor | Can Start and Can Complete |
| Mei | Active Operator; A / Floor | Can Start and Can Complete; optional Ad Hoc helper |
| Outsider | Operator/Supervisor in another Company or responsibility | Must fail scope checks |

For paired phones enable **My Tasks View + Operate** in the selected Company.
Use the existing mobile pairing/runtime. This feature needs no new Python, audio
decoder or storage configuration.

## 1. Configure and generate a floating scheduled task

1. Open **CFG Kanban Task Schedule**. Use a test Company, Floor responsibility,
   Time Interval, positive interval, Next Due On and a normal due allowance.
   Set **Default Assigned Operator** blank and **Follow-up Supervisor** Sara.
   Configure location/workstation and verification as needed. Enable independent
   verification for the review test. Save. An active automatic schedule without a
   supervisor must refuse Save with a useful message.
2. Let the test scheduler generate an occurrence, or use the existing due Service
   Point QR in the Service Task Panel. For the Service Point route set a Location,
   Asset or Workstation and enable Permanent Service Point QR on the Schedule;
   scan its actual `CFG:SERVICE:SCHEDULE:KTS-...` payload while due. Do not post ERP
   documents just to test responsibility.
3. Before anyone starts, Ahmad and Mei must see the pending task in the Service
   Task Panel/team queue without scanning its exact KTASK ID. The operator reads
   **Unassigned** and the follow-up supervisor reads **Sara**. It must remain
   visible when overdue under the normal panel/profile policies.
4. Sara/Vera can monitor it. An outsider cannot obtain management/evidence access.
   Floor/TV visibility still follows the approved read-only profile's scope.
5. Ahmad starts it. The responsible operator becomes Ahmad, actual starter is
   Ahmad, original operator stays empty (originally floating), supervisor remains
   Sara. A concurrent start by Mei must not claim the same task or add a second
   Start audit. Repeat on a real database to confirm row-lock behavior.

## 2. Check preset operator and occurrence independence

1. On a second test Schedule set Default Assigned Operator Ahmad and supervisor
   Sara. Generate an occurrence. Both names must appear before Start.
2. Change Schedule defaults to Mei/Vera. The existing occurrence must keep
   Ahmad/Sara. Generate a distinct next occurrence using the normal recurrence
   rules; it must use Mei/Vera. Do not edit a generation key to force a duplicate.
3. Repeat with overlap Prevent While Open, Skipped While Open and Allow Parallel
   using the existing recurrence guide. New personnel must not change cadence,
   skip audits, holidays, dynamic forms or per-occurrence verification.

## 3. Publish an Ad Hoc task with named follow-up

1. Configure optional Card **Default Follow-up Supervisor** Vera. If blank, the
   launch form preselects Sara when she launches. Use an authorised reusable Card.
2. In the Service Task Panel or Mobile My Tasks launch Task A. Choose Ahmad as
   Operator in Charge, Mei as helper and Vera as Follow-up Supervisor. Fill all
   four written briefing sections and existing media/reporting requirements.
3. Clear the supervisor and try Publish. A visible popup must identify the missing
   supervisor and retain the draft. Private Save may remain incomplete. Restore
   Vera, save/reopen and verify that the selection survives independently of Sara.
4. Publish once. Repeat taps/retry the same request. Only one Task/publication and
   active slot must be used. Launch a separate Task B for the same team; changing
   A's supervisor must leave B untouched.
5. Refuse a supervisor without an active scoped Kanban Supervisor profile,
   including wrong Company, responsibility, workstation or inactive Employee.

## 4. Replace responsibility with an audited reason

1. As Sara or Vera, choose an open task → **Change Responsibility**, either in
   the Service Task Panel or authorised paired Mobile My Tasks.
2. Keep/change the operator, choose the new supervisor and enter a reason. Ad Hoc
   helper changes use the same form and existing helper scope rules. A scheduled
   Task may be floating before Start; started work must retain a named operator.
3. Confirm. Check current names, original snapshot and the assignment Event with
   actor/time/reason/previous/current values. A stale revision must refuse the
   change. Retrying an unchanged assignment must not add another assignment audit.
4. Remove/replace an operator/helper. Their next server action must be refused;
   the new person receives the correct task visibility. This does not remove a
   valid supervisor's separate monitoring/review authority in the same scope.
5. A normal operator, view-only mobile profile, outsider, inactive supervisor and
   caller without Can Verify Tasks must be denied by direct requests as well as
   UI controls. Generic ERPNext forms/reports retain their native permissions.
6. Scanner: scan the exact KTASK, then `CFG:CMD:SERVICE_TASK_ASSIGN`. Use numbered
   field/value choices, existing page commands and a scanned reason. CONFIRM saves;
   CANCEL returns with focus restored. Check the printable command catalogue and
   Service Task Scanner Help. Verify kiosk use with the physical scanner.

## 5. Work, review and actual closing attribution

1. On Ad Hoc A, Mei starts and reports progress. Ahmad remains the owner; the
   actual starter/reporter is Mei. Helpers still cannot close the task.
2. Ahmad completes. If independent verification is required, it remains Awaiting
   Verification. Another authorised supervisor (Sara) can review even when Vera
   is assigned. Reject once, correct and resubmit, then verify as Sara.
3. Confirm **Assigned Supervisor = Vera**, **Verified By = Sara**, **Completed By
   = Ahmad**. No automatic supervisor replacement occurs. The actual event actor,
   timestamp and Kanban role are recorded. Completion on behalf and supervisor
   dispositions retain their existing rules and reasons.
4. The completer cannot independently verify their own completion. Cancellation
   and bypass remain distinct from successful work. No point, pay or bonus entry
   is calculated by this development.

## 6. Floor and paired-TV display

Use **CFG Kanban Dashboard Profile → Service Task Floor**, Active, matching Company,
Read Only. Enable Assigned Operator and Assigned Supervisor (default columns).
Choose the saved Profile in Display Manager; an existing TV uses Configure, with
no re-pairing. Confirm names before work, an unassigned floating task, separate
occurrences, original assignment columns and actual starter/completer/verifier.

Switch between Operator Responsibility Board and Supervisor Responsibility Board;
group counts/filters must match Task records. Reassign and allow the safe refresh
to update. Check overdue, correction, awaiting verification and retained completed
rows. No TV credential can assign, start, complete, review or read private evidence
or Employee contact/payroll data. Several TVs keep the shared cache behavior.

## Migration and legacy records

Run the owner's normal migrate/build/cache clear/restart. Populate Follow-up
Supervisor on existing automatic Schedules before expecting new work. Missing or
invalid personnel leave that Schedule due and record **Standalone Task Assignment
Blocked** without preventing correctly configured schedules from generating.
No automatic historical assignment, User Permission, payroll or stock backfill runs.

Legacy Tasks stay usable and show Unassigned where no supervisor exists. Use Change
Responsibility with a reason. `personnel_snapshot_on` identifies when a first
baseline was actually recorded; it does not claim to recover lost original facts.
Historical scheduled slots and exact scanned-Card linkage remain the existing
separate limitations in TEST_SERVICE_TASK_FLOOR.md.

## Local verification record

Local verification: 293 Python focused/regression cases passed; 40 JavaScript
runner cases passed, including 52 Service Task UI checks and native normal/RTL
stylesheet builds. Isolated Chrome and Firefox each passed 45 terminal checks;
Chrome mobile passed 53 checks with real virtual passkeys and simulated microphone.
Task/media/ERP responses were test doubles. Native Frappe/MariaDB, actual scheduler
timing, physical scanner, iPhone/Android and paired-TV acceptance remain pending
after owner deployment. Simulated records are not production acceptance.
