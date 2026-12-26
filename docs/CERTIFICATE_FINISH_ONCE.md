# Certificate Finish Once — physical work now, exact ERP settlement later

Prepared on `3a02835` plus this uncommitted increment. Owner-managed migration,
build and deployment are required. No live records have been changed by Codex.

## What changes

An enabled shared Certification Card has **Finish Physical Certification**.
The operator confirms once after reporting the actual micro-lots. The Run records
its finisher, timestamp, original session reference and exact evidence. Its physical
Card becomes Available for another Cycle. Ownership/role intervals end while their
original assignments and execution history remain intact.

The old Run and Cycle remain pending ERP; they are not falsely Completed. Source
claims and output-tag holds remain in force. A tag containing a pending top-up
cannot be moved or dispatched. Compatible physically finished cycles from the same
original WO can now add independent increments to that same held destination;
`CFG Certificate Output Pool` serializes settlement while preserving every Run.
The entire tag remains held until all pending contents settle or are physically
reconciled through authorized cancellation. Other/incompatible work still cannot
claim it. See [same-WO pending tag sharing](CERTIFICATE_PENDING_TAG_SHARING.md).
Reusing the Card remains separate from reusing a source mesh occupancy.

When the exact source Manufacture submits, its existing feedback binds/reserves
the saved claims. A private background job resumes each physically finished Run
after that source transaction commits. The Work Order itself need not be closed;
a valid partial Manufacture can supply the exact declared stock.

| Saved Master posting policy | Deferred result |
| --- | --- |
| Create Draft for Review | Prepare the exact Repack automatically. An authorized office ERP reviewer submits it. The floor operator does not return. |
| Submit on Operator Confirmation | The recorded physical-finish confirmation authorizes automatic preparation/submission, subject to current permissions and exact stock checks. |

Only a **submitted Repack** issues this Run's certificates, releases its output
increment and marks final Completed. No Manufacture is submitted by this feature.
No stock is invented from physical progress or declaration quantities.

## Setup

1. On **CFG Kanban Master**, use `control_type = Certificate Process`,
   `certificate_process_input_mode = Stock and Declared Output`, and
   `certificate_process_progress_mode = Consolidated Partial Progress`.
2. Enable **Finish Once and Settle After Source ERP**
   (`certificate_process_finish_once`). Default is **off**, preserving existing
   Card behavior. Keep Reuse Source Tag disabled as required by shared inputs.
3. Select **ERP Posting Mode** (`certificate_process_posting_mode`) before
   releasing a new Run. The Run's `posting_mode` retains that policy. At finish
   and worker execution, the current Master must still agree. A policy change
   does not silently upgrade a saved review job to automatic submission.
4. Keep the existing Company, operation, Item, stock UOM, warehouses, approved
   certificate rules, capture schema and production declaration setup. No new
   ERP Work Order, duplicate Card or inventory ledger is created.
5. For mirrored operators, open **CFG Kanban Permission Bridge** for the exact
   Company and enable **Enable Certificate ERP Settlement**
   (`allow_certificate_settlement`). Retain its existing private execution user.
   Repeat per Company where needed; a grant in one Company never covers another.
6. The operator must have an active Employee/Profile, Complete capability and
   existing Company/operation scope. Current mirror roles need Read on the Run,
   Master, Cycle, Item, exact Warehouse/HUT records, and Stock Entry Read/Create.
   Automatic submission also requires Stock Entry Write/Submit and the applicable
   field-level permissions. The private execution user's native rights are a
   second upper bound. Native users with the actual record permissions keep the
   native path and do not need the bridge switch.
7. Keep a short worker and scheduler running. Source feedback queues after commit;
   `certificate_deferred.sweep` runs every five minutes to recover missed queue
   scheduling. The scheduler selects at most 100 fully bound waiting/queued Runs.
   Failed Runs require an audited Supervisor retry.
8. Reload the Production Operator page so the updated action and scanner handling
   are loaded. Use an actual operator credential; Development Proxy sessions do
   not authorize durable stock settlement.

The queue uses the existing Run as its durable state. Migration only adds metadata
and read indexes. It does not opt in or physically finish an existing Run, submit
an ERP document, or modify historical source quantities.

## Operator procedure

1. Activate the same reusable Certification Card and start with its exact pending
   declaration, posted stock tag, or approved combination of inputs.
2. Report the real good/reject micro-lots, output tags and required certificate
   fields. Progress remains provisional while its ERP dependencies are unposted.
3. Select **Finish Physical Certification**, or scan
   `CFG:CMD:CLOSE_CERTIFICATE_PROCESS`. Review quantities and the displayed saved
   posting policy, then Confirm. Cancel only closes the dialog.
4. Read **Physical Certification Finished**. The Card can now be reused. Do not
   report these same physical pieces again. The original Run retains its exact
   pending inputs, outputs and operator evidence.
5. The production/office team submits the normal exact-source Manufacture through
   its existing material/trace controls. When all used claims are bound, the worker
   prepares the Repack, and submits only when the saved policy permits it.
6. The operator need not revisit that Run. **Certificate Settlements** opens Pending
   follow-up; switch to History for completed/cancelled results. Review-mode office staff can also use
   **CFG Process Certificate Run**, filter `settlement_state = Draft Prepared`,
   then open its named Repack through the existing authorized ERP review workflow.

## Existing MFG-WO-07214 / PCRUN-2026-00020

Earlier owner-supplied read-only checks found 5 Nos reported on Run 20, with output
tag 103-21 in Pending / Merge Existing. Its source was MESH_CONTAINER_3,
OUT-2026-00007, a **75-Nos** declaration bound to **Draft Manufacture MAT-STE-12356**.
Run 19 / MAT-STE-12357 had certified **5**, independently of the 25-piece Manufacture
quantity reported by the owner. Recheck actual current statuses before acting.

- If Run 20 is still Awaiting Source ERP Stock with no Repack, retain its existing
  saved `posting_mode`, enable Finish Once on the same Master, reload and confirm
  **Finish Physical Certification** once. This records the durable authorization
  and releases the Card; the old physical report is not repeated.
- Keep the exact declaration and Draft Manufacture quantity **75**. A 5-Nos
  certification claim does not reduce that receipt to 5. Complete normal material,
  quantity, tag and previously-settled-consumption review before submitting it.
- After submitted feedback binds the claim, automatic settlement uses **5 in / 5
  out**. With unchanged stock, tag 103-21 becomes 10 and the newly received source
  retains 70. Earlier certificates, stock and Repack history remain independent.
- If a Repack already exists, complete its existing office review/submission or
  controlled recovery. Do not recreate the Run to opt it in retroactively. If it
  is already Completed, leave that history intact.

## Supervisor follow-up and recovery

Failure keeps certified stock blocked. The Run records `settlement_state = Failed`
and a safe message; **CFG Kanban Exception** gets an open **Certificate ERP
Settlement** record linked to the original Cycle/Run. Existing native and mirrored
Supervisor Centre exception queues expose that scoped follow-up. Full technical
tracebacks stay in the administrator Error Log.

Scan the same physical Card and choose **Certificate Settlements**, or
scan `CFG:CMD:CERTIFICATE_SETTLEMENTS`. A normal operator sees only their own finished
Runs and no retry controls. A Company/operation-authorized Supervisor with Override
can review the Card's finished Runs and:

1. Choose the exact numbered Run in Pending Settlements. Completed/cancelled Runs
   are in the read-only History view. Search and inclusive physical-finish date
   filters apply to either view. Pages fetch eight Runs from the server, with
   numbered next/previous choices and no overall 80/20 cutoff. Nothing is selected
   implicitly. See [browser and scanner instructions](CERTIFICATE_SETTLEMENT_BROWSER.md).
2. Reconcile the reported failure. Current permissions, bridge configuration,
   source receipt, Batch, certificate identity and output-tag state must be valid.
3. Enter a detailed reason, or scan `CFG:CMD:CERTIFICATE_SETTLEMENT_REASON` followed
   by the reason. Confirm queues a retry. A lost acknowledgment retries the same
   dialog/token. It never repeats the physical report or relaxes the evidence.
4. The Supervisor's new authorization is audited separately; the original physical
   finisher remains unchanged. Retry cannot change the saved quantities, source
   identities or posting policy.
5. Before any Repack exists, the existing Supervisor cancellation action may be
   used **after physical label/material reconciliation**. In this review dialog,
   `CFG:CMD:CANCEL_CERTIFICATE_PROCESS` targets the selected pending old Run;
   `CFG:CMD:CANCEL` only exits the dialog. Cancelling or completing an old detached
   Run must leave any newer Card Cycle untouched.
6. Once a Repack exists, use its existing office review or **CFG Process Certificate
   Recovery**. An unbound/orphan Repack blocks another automatic creation and needs
   ERP/physical review; it is never silently adopted or duplicated.
   Existing controlled reversal keeps its newer-active-Cycle safeguard; resolve
   that later Cycle safely before a reversal is allowed to freeze the physical Card.

Revoking an Employee/Profile, Complete authority, Company/operation grant, mirrored
role, bridge/executor eligibility or saved posting policy stops automatic settlement.
The original browser session may expire or the operator may log out: the server-owned
finish record is the authorization evidence, with live rights checked again. No
reusable token, cookie, QR secret or presigned media URL is stored in it or queued.

## Technical fields and boundaries

`CFG Process Certificate Run`: `deferred_settlement`, `physical_finished_on`,
`physical_finished_by`, `physical_finish_session`, `physical_finish_terminal_user`,
`settlement_state`, `settlement_message`, `settlement_attempts`,
`settlement_last_attempt_on`, and private `settlement_authorization_json`.
The authorization field is controlled, level 1 and omitted from the operator API.

Run statuses distinguish **Awaiting Source ERP Stock**, **Awaiting ERP Settlement**,
**Awaiting ERP Submission** and final **Completed**. The physically finished Cycle
uses **Awaiting ERP Settlement** until native feedback completes it. Physical good /
reject quantities are recorded without asserting inventory receipt. Its old Card
pointer is cleared only while that Card actually owns the finishing Cycle; later
feedback never clears a different active Cycle.

The worker accepts only a Run ID, checks its immutable finish fingerprint, and uses
the existing Repack builder, native submit guards and quantity/certificate feedback.
It runs after source commit, so a later Repack failure does not roll back a valid
Manufacture receipt. Transaction rollback, Run/HUT locks, exact manifest checks,
the retained Run result and stable quantity-event keys prevent duplicated settlement.
Queue outages leave durable work for the sweep; business/authorization failures do
not loop automatically.

This shared Production Operator increment adds neither an independent-WO material
adapter nor a paired-mobile production panel. It adds no partial-Manufacture bypass,
source substitution, tag-capacity bypass, QC override or new stock accounting system.
Certificate scope uses the existing recorded operation; an unknown workstation is
not invented to match a workstation-specific mirrored assignment.

See [acceptance and remaining live checks](TEST_CERTIFICATE_FINISH_ONCE.md).
