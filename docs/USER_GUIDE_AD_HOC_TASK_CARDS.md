# Ad Hoc Task Cards — supervisor and floor guide

Ad Hoc assignments support notes, dynamic forms, photos and optional voice. Voice
is off by default and requires the separate setup described in
[SETUP_AD_HOC_TASK_VOICE.md](SETUP_AD_HOC_TASK_VOICE.md).

## Office setup

1. Use an office account authorized to configure CFG Kanban Cards. Open **CFG Kanban
   Card**, choose **Task Card**, and enable **Ad Hoc Assignments**. Existing Task
   Cards with the option off keep their Task Schedule behavior.
2. Set **Ad Hoc Company**, **Default Team / Responsibility** and, if needed, a separate
   **Launch Responsibility**, workstation scope and additional scoped Kanban launch
   authority. A launch requires a Supervisor profile in the Company/scope; it does
   not grant an ERPNext manager role to the terminal user.
3. Set **Maximum Active Assignments** (1–100), instruction and per-progress photo
   limits (1–10), and photo size (1–10 MB, also limited by existing media settings).
   Suggested defaults are 10 jobs, 4 instruction pictures, 4 pictures per progress
   update, and 5 MB per picture. Enable independent verification if required.
4. Optionally select eligible **reporting-only Task Schedules** as presets. Their
   dynamic fields, visible/mandatory rules, capture stages, checklist and verification
   requirement are copied to each assignment. ERP DocType Action schedules are not
   reporting presets. The launch picker shows **Schedule Name · Schedule ID** so
   the function is clear; it continues saving the original Schedule ID. For a new reporting preset, use Manual Request so it does not
   schedule unrelated recurring work. Leave the preset blank for notes and pictures. The preset does
   not choose the job title or instructions and does not generate a scheduled occurrence.
5. Print the existing Card QR using the normal CFG Kanban Card print workflow. This
   permanent QR identifies the launcher; each actual assignment has its own KTASK ID.
6. Configure active Kanban Operator Profiles for the supervisor, owner and helpers.
   The operator in charge needs the task responsibility; helpers may belong to
   another team. All need valid Company and workstation scope. Employee Company supplies the
   default Company scope; cross-company work needs an explicit, effective scoped
   Kanban authority assignment. Native terminal Company restrictions still apply.
   Assigned employees can work through a shared authenticated Kanban terminal without
   having their own ERPNext Desk login. No native ERP manager role is added.
7. Reuse the existing enabled private-media settings, S3 bucket and registry. Photos
   use `maintenance-evidence` owned by the individual Task. No new storage bucket,
   Google credential, Python runtime or Bench dependency is required for this increment.

## Assign one-off work

1. Identify the supervisor in **Kanban Service Tasks**. Tap **New Ad Hoc Task** or scan
   the reusable Card. Choose an authorized Card if more than one is available.
2. Check its active count and remaining slots. Fill **Task / Operation Name**,
   **Task & Briefing**, exactly one **Operator in Charge**, and a valid
   **Team / Kanban Responsibility**, and the named **Follow-up Supervisor**. The Card
   may provide a default; otherwise the launcher is preselected. Due By includes date and time. Helpers and
   priority are optional. Helpers must be distinct active operators in Company and
   workstation scope; their own responsibility team can differ from this Task.
3. Before publishing, complete all four written instruction fields:

   | Field | What to enter |
   | --- | --- |
   | Task & Briefing | Why we do this task, what we are going to do, and the expected result. |
   | Visible Safety Instructions | Hazards, PPE and safe working steps. Voice does not replace visible text. |
   | Prerequisites | Materials, tools, checks and conditions needed before starting. If none, state that explicitly. |
   | Handover / Post-work Instructions | Where the finished work goes, who to notify, cleanup and handover checks. |

   Expand the instruction sections to enter the text. Take or choose instruction
   pictures, inspect their previews, and remove mistakes.
4. **Save Private Draft** saves instructions and pictures without publishing or using
   a slot. The four written fields may still be incomplete in a private draft.
   Authorized supervisors can reopen the draft from the panel. The owner,
   helpers and team cannot see the draft. Keep the browser's pending launch identity
   when recovering a lost response; do not clear site storage to create a replacement.
5. Tap **Publish Assigned** after reviewing. Photo uploads must finish first. The
   server checks all four written fields, current draft revision, scope and capacity
   in one transaction. Blank or whitespace-only fields block Publish and identify
   what is missing. Text is retained in the Task's existing briefing, safety,
   prerequisites and handover fields and effective instructions for reporting.
   A full card leaves the job as a private draft. A retry returns the original Task.
6. Scan the same reusable Card to assign a different job, including to the same
   owner/helpers. A new launch is distinct; closing one job leaves other jobs alone.

## Work and review

Named owner/helper cards appear on login and the next safe panel refresh (normally
within 15 seconds). Active Work stays at the top. Direct assignments are ordered by
Due By, followed by team-only work; undated jobs come last. Direct ad hoc assignments
remain visible alongside a scanned Service Point/Task filter. An overdue deadline
adds an Overdue indication and does not remove or close the job.

Names and your role appear on each card before Start. The owner or a named helper
with the task responsibility and Start permission can Start; Started By records the
actual employee while ownership stays unchanged. A named helper outside that team,
or without Start permission, can view the assigned Task and Report Progress after
someone authorized starts it, but cannot Start or Complete it. Progress supports
notes, configured fields, photos and enabled voice without granting Start permission.
Each update keeps its actor, time, values and media IDs. The owner/supervisor can
review instruction pictures and per-update progress pictures in the Task/history.

Only the owner or an authorized supervisor can Complete / Correct and Resubmit.
Supervisor completion on behalf of the owner requires a reason. Helpers can submit
final progress/evidence for review but cannot close. If verification is configured,
completion enters Awaiting Verification; a different authorized supervisor verifies
or rejects for correction. Both that state and Correction Required still use a slot.
Completed, Cancelled and Bypassed tasks free their own slot.

Other responsibility-team members see a read-only summary. They cannot open detailed
instructions/evidence, start, progress, upload or complete the job through direct APIs.
A supervisor can **Change Responsibility** with a reason and current revision. Ownership,
helpers and the previous membership are audited. Removed members lose execution and
fresh evidence access on the next request; they may retain a team-only summary if
still in the responsibility. Already-issued S3 URLs expire under the existing media
TTL; a previously downloaded image cannot be recalled.

Instruction pictures are immutable after publication. Recorded progress pictures
are immutable; an author can remove an unreported mistaken progress picture. Text
and photos remain fully usable without any microphone or voice feature.

## Scanner operation and recovery

Print the **Ad Hoc Service Tasks** entries from the existing scanner command catalogue.

| Action | Payload |
| --- | --- |
| New assignment | `CFG:CMD:ADHOC_TASK_NEW` |
| Save private draft | `CFG:CMD:ADHOC_TASK_DRAFT` |
| Publish reviewed assignment | `CFG:CMD:ADHOC_TASK_PUBLISH` or `CFG:CMD:CONFIRM` |
| Select an input | `CFG:SELECT:1` through `CFG:SELECT:10` |
| Page inputs | `CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS` |
| Clear selected input/helper list | `CFG:CMD:ADHOC_TASK_CLEAR_FIELD` |
| Start / report / complete exact selected Task | `CFG:CMD:SERVICE_TASK_START` / `CFG:CMD:SERVICE_TASK_PROGRESS` / `CFG:CMD:SERVICE_TASK_COMPLETE` |
| Close safely | `CFG:CMD:CANCEL` |

Scan one exact KTASK ID before the task action command. No ambiguous task is silently
chosen. In a form, choose its numbered field, then scan its value; helpers accept
Employee IDs and Check fields accept 1/0. Page the inputs to reach handover fields.
Native camera/file selection remains a phone/tablet interaction.

An interrupted progress form retains its update identity. Reopening checks whether
it was recorded and resumes its original unreported pictures. If recorded, review
Progress History before explicitly starting another update. A task must be started
before progress or completion. User switching closes protected ad hoc dialogs;
safe live refresh does not replace an open form or active upload.

Save Draft and Publish keep their existing scanner commands. Publish checks the
same four written fields for scanner and touch users; Save Draft may omit them.
Already-published assignments retain their saved instructions and lifecycle.

Deployment, device checks and sample acceptance: [TEST_AD_HOC_TASK_CARDS.md](TEST_AD_HOC_TASK_CARDS.md).

To abandon a saved private draft, use its supervisor Cancel action with a reason. It
remains in the audit and consumes no active slot. If an interrupted launch reports
that its original assignment is closed, reopen New Ad Hoc Task explicitly to begin
a new request; retrying the old request never creates another assignment.

Closed assignments leave the open queue. Scan or type their exact KTASK ID to
reopen the scoped read-only card, then choose Instructions / Pictures to see who
started, completed/submitted and verified it, with recorded times. Current named
team/supervisor access still applies; a closed job cannot be started again.

Scanner selection has two levels: choose an input with CFG:SELECT:1–10, then
choose a displayed value for owner, helper, Card or other selection inputs. Paging
applies at both levels. CFG:CMD:ADHOC_TASK_FIELDS returns to input choices. Each
helper selection appends one named helper; Clear Selected Task Input clears the list.

## Optional voice notes

After the administrator checks the separate runtime, enable Voice Notes on the Card.
Use 45 seconds and 5 MB for the first test; application ceilings are 60 seconds and
10 MB. New assignments capture these settings. Each instruction text field has its
own Record voice / Stop / preview / Remove controls. Keep the written brief and
visible safety text. Save Private Draft uploads and validates selected clips; only
validated instruction clips can be published. On Report Progress, use the voice
control beside Notes. Its registry ID is saved with that exact report, actor and time.

A microphone denial or unsupported recorder leaves text/photos usable. A rejected
clip can be removed/replaced; a temporary validation outage offers Retry validation.
If upload was incomplete and the original browser recording is lost, remove it and
record again. Published instructions and reported progress clips remain immutable.

For a scanner, select the instruction or Notes input first, then use the printed
CFG:CMD:VOICE_RECORD, VOICE_STOP, VOICE_PLAY or VOICE_REMOVE labels. The initial
browser microphone consent remains a device action. Follow the dedicated setup and
acceptance guide for S3, cross-device playback and full-screen testing.


The named follow-up supervisor owns follow-up, while any other authorised scoped
supervisor can review. Completing/verifying does not replace that assignment.
Operator, helper and supervisor replacements require a reason and preserve original
assignment and actual employee action history. This is available from the Service
Task Panel and authorised Mobile My Tasks. See
[Task responsibility setup and acceptance](TEST_SERVICE_TASK_ASSIGNMENTS.md).
