# Take & Return Package 3A — Employee Assignment

Prepared 11 December 2026 against working base `61ab591` (recipient-confirmed
Shift Handover). Owner commit/deployment and live acceptance are separate.
Use the normal migration, asset build, cache clear and restart. No additional
Python environment, Google setup, media bucket, mobile pairing or ERP role is
needed for an already working custody/mobile installation.

This slice assigns individually tracked company items, such as a phone or
scanner, to named Employees. Kit Loan, Repair or Calibration, Reservation and
Customer Returnables remain later slices. The same permanent Item QR, custody
Loan, audit, Company and borrower/custodian permissions are reused.

## 1. Lifecycle and responsibility

```mermaid
flowchart TD
    A[Available] -->|Custodian issues to named Employee| P[Awaiting Assignment Acceptance]
    P -->|Recipient scans and confirms physical receipt| B[Assigned]
    P -->|Reject, cancel or expire| R[Awaiting Assignment Recovery]
    R -->|Receiver verifies physical recovery| A
    B -->|Request return with reason| C[Return Requested]
    B -->|Custodian physically receives| A
    C -->|Custodian physically receives| A
```

The issuer remains accountable while acceptance is pending or recovery is
outstanding. Issuing reserves the Item; no one else can take or issue it. Only
the named recipient can accept, using their own active identity, this Item's
current QR and a physical-receipt confirmation.

Rejection, cancellation and expiry do **not** make the Item available. A receiver
must verify that it is physically back or was never handed out, with condition
and reason, before the same Loan closes. The service never infers physical
recovery from elapsed time or a rejected request.

After acceptance, the named Employee is the holder on that same `KCLN-…` Loan.
**Review Due** and **Return Overdue** are separate indicators. They do not change
stored status or close custody automatically.

## 2. Sample people and permissions

Use real Employee IDs/profiles in one test Company. These names are examples.

| Person | Existing setup | Assignment actions |
| --- | --- | --- |
| Aina, intended assignee | Active Employee/profile; eligible named borrower or borrower responsibility; owning Company scope; Start | See the addressed pending issue and accept with QR/physical receipt. Complete allows requesting own return. |
| Kumar, another eligible Employee | Same borrower eligibility | Cannot accept Aina's issue or see its private condition. May become recipient of a separate issue or enabled, recipient-confirmed handover. |
| Farah, issuer/receiver | Item/Loan custodian Employee or custodian responsibility; Start to issue; Complete to receive/review | Issue, cancel pending issue, physically recover, review, request return and receive within scope. |
| Lim, supervisor | Configured supervisor responsibility, Kanban Supervisor and Override | Follow-up views, date corrections and controlled exceptions. Physical recovery/receipt additionally needs explicit receiving authority and Complete. |

No Employee Desk account, individual Employee User Permission or ERP manager
role is required. Native ERPNext forms and reports retain their own permissions.
For a paired phone, also enable the same Company **My Tasks / View / Operate**
row under **CFG Kanban Operator Profile → Personal Mobile Access**, with **Personal
Mobile Enabled** and the existing **CFG Kanban Mobile Settings → Allow Tasks**.
View-only cannot perform assignment actions. Device/profile/Company revocation
applies to queued work and reopened results.

## 3. Configure the Item

1. As System Manager, open **CFG Kanban → Setup and Permissions → Cards and
   Service Task Setup → Take & Return Items**.
2. Create `PHN-002`, **Company Phone**, under **CFG Kanban Custody Item**. Set the
   owning Company, neutral display label, home return point and **Active**.
3. Choose **Card Type = Employee Assignment** (`card_type`). Keep the same
   borrower, custodian and supervisor scopes used by the previous packages.
4. Under **Employee Assignment Policy**, configure:

   | Setting | Internal field | Default / supported range |
   | --- | --- | --- |
   | Default Review Interval (Days) | `assignment_review_days` | 90; whole number 1–3650. Supplies an editable future Review Due when issuing. |
   | Assignment Acceptance Window (Minutes) | `assignment_acceptance_minutes` | 1440; whole number 1–10080. Saved as the exact acceptance deadline on each issue. |

5. If this phone may be transferred between Employees without an office return,
   optionally enable **Allow Shift Handover** and its separate acceptance window.
   This option is saved on the new Loan. An accepted handover retains the
   assignment's original issue, review and planned-return dates.
6. Save. Use **Custody → Print Item Label**, format **CFG Take and Return Label**.
   It shows the Item reference, neutral label, Employee Assignment type and QR,
   without holder details. An existing Available Item can change type and keep
   its QR; reprint to update its human-readable type.

Shared Loan due/return settings are hidden and normalized for this type when
saving its setup (custodian receipt, no shared deadline or home scan). Employee Assignment
always uses **Custodian Confirmation**, and its original shared `due_on` remains
blank. It uses explicit review and optional planned-return fields instead of the
Shared Item Loan overdue clock. Home Location Scan applies to self-service
Shared Loan returns, not Employee Assignment receipt.

The feature still requires **CFG Kanban Settings → Enabled / Enable Take &
Return**. Existing open Loans keep their type and policy. Pending or active
custody blocks retirement and primary-type changes. Future Item default changes
do not rewrite a saved issue or its deadline.

## 4. Issue on the shared terminal

1. Farah identifies herself in **Service Task Panel** (`/app/kanban-tasks`). Open
   **Take & Return** and scan PHN-002's existing QR, or choose Available Items.
2. Verify Company, Item and **Employee Assignment · Available**.
3. Select **Issue Employee Assignment**. An ordinary borrower has no self-Take
   action for this type.
4. Choose **Named Assignee: Aina**. Only active eligible profiles with Start
   authority in the effective Company are listed.
5. Confirm or edit **Review Due**. Enter a future date/time in the site timezone.
   Optionally enter **Planned Return By**; blank means no planned return deadline.
6. Enter **Issue Condition / Included Accessories**, for example “Working;
   charger and cable supplied.” This is required text.
7. Confirm. Record the `KCLN-…` Loan, acceptance deadline, review date and optional
   planned return date. The Item shows **Awaiting Assignment Acceptance**, with
   Farah as holder/issuer and Aina as named recipient. It is reserved immediately.

Issue requires recipient, review and condition. An incomplete confirmation does
not create a record. A lost reply must be recovered through **Check Last Request**;
do not issue it again with a fresh request.

## 5. Accept on Aina's paired phone

1. Unlock Aina's own `/kanban-mobile` session, verify the paired Employee/Company,
   and open **My Tasks → Take & Return → Assignments Awaiting Me**.
2. Open PHN-002. Review the issuer, original condition, Loan number, Review Due,
   optional planned return and acceptance deadline.
3. Select **Accept Employee Assignment**. Use **Scan item QR for receipt** to scan
   the physical PHN-002 QR again. A prior lookup does not accept the item.
4. Check **I physically received and checked this item**, then confirm acceptance.
5. Verify **Assigned**, holder Aina, and the **same** Loan number. Open **My
   Assigned Items** to find it again. It stays outside **My Open Loans** and
   Shared **Overdue**; its own review/return indicators apply.

The reverse channels also work: a custodian issues on their paired phone and the
recipient signs into the shared terminal to accept using the same QR. Every
read/action uses the current server-validated Employee; the shared ERP login does
not identify the recipient. No supervisor or issuer can accept as Aina.

Acceptance records `assignment_accepted_by` and `assignment_accepted_on`, distinct
from original issuer/time. Replaced QR, wrong Item, stale Loan/revision, expired
issue, unchecked receipt, wrong Employee or revoked access is rejected.

## 6. Review, return dates and follow-up

| View / indicator | Meaning |
| --- | --- |
| My Assigned Items | Current Employee's accepted assignments, including Return Requested. |
| Assignments Awaiting Me | Exact named recipient's pending acceptance, including an expired request awaiting resolution. |
| Active Assignments | Custodian/supervisor scope: pending acceptance, recovery, Assigned and Return Requested. |
| Review Due | Review date reached on an accepted open assignment. Does not mean return overdue. |
| Return Overdue | Optional planned return timestamp passed on an accepted open assignment. No planned return means no return-overdue flag. |

Custodians/supervisors can use the View dropdown and existing Company/home-point
filters. Actionable due indicators sort ahead of undated/future items; within a
view the relevant deadline orders rows, with stable Item-reference/ID ties.

Farah uses **Record Assignment Review**, enters the next future Review Due and
required review note/reason, then confirms. The suggested next review uses the
interval captured on that Loan's policy, not a silently changed Item default.
Only a confirmed review updates the next date and records actual reviewer/time.
It does not return the phone or clear a planned-return-overdue indicator.

Lim can use **Correct Assignment Dates** with a reason. Review date remains
required; a blank planned return explicitly removes that date. Corrections may
record a past deadline truthfully. `assignment_initial_review_on` and
`assignment_initial_return_on` remain unchanged; the Event records old/new dates,
actor and reason. A review requires a future next date; an ordinary assignee
cannot certify their own review through this action.

Departed or inactive holders remain visible to their authorised custodians.
**Holder Employee/profile inactive — custodian follow-up** identifies inactive
Employee/profile status; it is not a full HR or responsibility-entitlement report.
If the holder changes Company/role, their own access is revalidated while the
custodian can still follow up the open record. No automatic reassignment occurs.

## 7. Request return and physically receive

1. Aina with Complete, Farah with Complete, or Lim with scoped Override selects
   **Request Assignment Return**, enters a reason, and confirms.
2. Status becomes **Return Requested**. Aina stays accountable. This does not
   assert that she has handed it in or that the office has received it.
3. Farah physically receives the phone and accessories. Open the exact Item/Loan,
   choose **Receive Assigned Item**, enter **Received-back Condition / Accessories**,
   check the physical-receipt confirmation, and optionally record the known
   hand-in Employee. Blank honestly means unknown/not recorded.
4. Confirm. Only that Loan closes as Returned. The Item becomes Available unless
   an existing lost/damaged hold still applies. A receiving supervisor requires
   separate explicit receiving authority and Complete.

A prior request is optional; the custodian may physically receive directly from
Assigned. If the holder already left or their profile is disabled, a receiver
can still record that exact saved holder as the known hand-in person; this grants
that Employee no login or execution permission.

When enabled on the Loan, the existing Shift Handover can transfer an **Assigned**
item to a new eligible Employee through recipient confirmation on the same Loan.
Original assignee and original acceptance remain in the record; current holder is
shown separately. Review/planned-return dates do not reset. Resolve a pending
handover before review, recall or office receipt. Return Requested blocks a new
handover; the custodian follows through the return.

## 8. Rejected, cancelled, expired and held issues

- The named recipient can **Reject Employee Assignment** with a reason.
- A completing custodian or scoped Override supervisor can **Cancel Assignment
  Issue** with a reason.
- Acceptance is denied at the server deadline even if the scheduler is delayed.
  Use **Record Assignment Expiry**, or let the five-minute bounded expiry job
  record it. It records system provenance and never changes physical custody.
- Each resolution leaves **Awaiting Assignment Recovery**, with the issuer as
  accountable holder. It does not return the Item to Available.
- An authorised receiver uses **Recover Unaccepted Assignment**. Choose **Never
  Handed Out** or **Physically Received Back** truthfully, record reason and
  condition, and check physical verification. The same Loan closes; prior
  Rejected/Cancelled/Expired decision and all history remain.
- The receiver may also recover a still-pending issue after physically checking
  it. Its decision is recorded as Cancelled, or Expired if already past deadline.
- Lost/damaged actions retain the accountable holder and block acceptance. A
  supervisor's **Found / Return to Service** keeps the Assignment Loan; use the
  dedicated recovery/receipt action with condition when physically closing it.
  Returning an item does not silently clear a hold.
- After a failure or competing submission, reload exact custody/read back the
  original request. Never edit a holder/state directly, delete records, or use a
  fresh issue to repair an uncertain result.

## 9. Scanner commands

Print from **Scanner Help → Print Command Labels → Take and Return Custody**.
All payloads use the `CFG:CMD:` prefix.

| Command suffix | Action / view |
| --- | --- |
| `CUSTODY_ASSIGN_ISSUE` | Issue Employee Assignment |
| `CUSTODY_ASSIGN_ACCEPT` | Accept Employee Assignment |
| `CUSTODY_ASSIGN_REJECT` | Reject Employee Assignment |
| `CUSTODY_ASSIGN_CANCEL` | Cancel Assignment Issue |
| `CUSTODY_ASSIGN_EXPIRE` | Record Assignment Expiry |
| `CUSTODY_ASSIGN_RECOVER` | Recover Unaccepted Assignment |
| `CUSTODY_ASSIGN_REVIEW` | Record Assignment Review |
| `CUSTODY_ASSIGN_DATES` | Correct Assignment Dates |
| `CUSTODY_ASSIGN_REQUEST_RETURN` | Request Assignment Return |
| `CUSTODY_ASSIGN_RECEIVE` | Receive Assigned Item |
| `CUSTODY_ASSIGN_MY` / `INBOX` | My Assigned Items / Assignments Awaiting Me |
| `CUSTODY_ASSIGN_ACTIVE` / `REVIEWS` / `OVERDUE` | Active Assignments / Review Due / Return Overdue |

Select visible fields/values with `CFG:SELECT:1`–`CFG:SELECT:10`. For a date or
condition field, select it, scan its text value and Enter. Dates use site-local
`YYYY-MM-DD HH:mm:ss`; do not add a timezone suffix. Optional planned return can
stay blank. For acceptance, select the Item-scan field and scan the actual
permanent QR, then select physical receipt and Yes. `CUSTODY_FIELDS` returns to
field choices; `CUSTODY_CLEAR_FIELD` clears a selected field. Confirm/Cancel and
page commands retain their existing meanings and focus safeguards. The paired
phone also has camera/touch controls.

## 10. Records, privacy and acceptance

The existing **CFG Kanban Custody Item**, **CFG Kanban Custody Loan** and immutable
**CFG Kanban Custody Event** store this workflow. No duplicate Assignment DocType,
stock entry, Asset Movement or ERP accounting is created. Native Select metadata
now admits every released primary type, including Shift Handover on the Loan.
Direct native writes remain controlled and native visibility remains System Manager.

Issue freezes policy, named recipient, condition, acceptance deadline, initial
review/planned return and home/custodian scope. Current review, review actor/note,
return request/actor/reason and received condition are saved on that Loan and in
actual transition Events. Item/Loan locking and unique `open_item_key` cover all
channels and pending issues; retries bind exact Item, Loan, revision, actor and
request ID. Mobile verifies QR before queue storage and uses the existing private
worker identity; public callers cannot forge its server scan marker.

Only assigned parties and scoped custodians/supervisors receive necessary names
and condition notes. Ordinary eligible borrowers see availability rather than
someone else's assignment details. History preserves relevant original-party
facts without exposing later unrelated custody. No raw QR or operator credential
is retained in Event/queued acceptance payloads or offline browser storage.
List personnel facts are batched; the expiry worker is bounded to 100 due issues.

This slice includes required text condition records, not photos/audio, push alerts
or offline posting. Record A01–A16 in
[the acceptance guide](TEST_TAKE_AND_RETURN_CARD.md#package-3a--employee-assignment-acceptance)
on the owner's deployed revision. Physical iPhone Safari/Android Chrome, scanner,
printer, native permissions and real MariaDB races still require site testing.
Broader CFG Kanban production rollout also requires the independently partially
completed [Package L1 Transfer gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).
