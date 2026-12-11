# Take & Return Package 2B — recipient-confirmed Shift Handover

Prepared 11 December 2026. Working base: `9b60057` (paired mobile Take & Return).
This increment needs the owner's normal commit, migrate, asset build, cache clear
and restart before site testing. Record the deployed revision and results in
[the custody acceptance guide](TEST_TAKE_AND_RETURN_CARD.md#package-2b--shift-handover-acceptance).
No additional Python environment, API key, media bucket or ERP role is required.

## 1. What changes

An outgoing holder proposes passing one physical item to one named incoming
Employee. The recipient signs in under their own Kanban identity, scans that
same item's current permanent QR, confirms physical receipt, and accepts.

The item stays **On Loan** throughout. Acceptance updates `holder` on the same
**CFG Kanban Custody Loan** (`KCLN-…`); it does not issue or return the item.
Original borrower, issuer, checkout time, initial/current due time, return policy
and policy snapshot stay intact. The due clock does not restart each shift.

```mermaid
flowchart LR
    A[Current holder: Aina] -->|Propose to Kumar| P[Pending handover: Aina remains responsible]
    P -->|Kumar scans QR and confirms receipt| B[Same loan; current holder: Kumar]
    P -->|Kumar rejects with reason| A
    P -->|Authorised cancellation with reason| A
    P -->|Acceptance deadline expires| A
```

Scanning only reads information. The outgoing person must keep responsibility
until acceptance is recorded; do not leave the object merely because a proposal
is pending. A pending proposal reserves neither a new item nor a second loan.
There can be only one pending handover per item.

## 2. Set up the reusable item

Use a test Company and neutral label such as `SCN-001`, **Shift Scanner**. Keep
actual Employee IDs; the names below are sample people, not users to create.

1. As a System Manager, open **CFG Kanban Setup and Permissions → Cards and
   Service Task Setup → Take & Return Items**.
2. Create or open **CFG Kanban Custody Item**. Keep the existing Company,
   permanent Item Reference, home point, eligible borrowers, custodians and
   supervisor scope. Enable **Active** and the application/Take & Return feature
   if not already enabled.
3. Choose one of these configurations:

   | Choice | Setup | Result |
   | --- | --- | --- |
   | Primarily passed between shifts | **Card Type** (`card_type`) = **Shift Handover** | Automatically enables the handover policy; initial checkout and final return still use the existing Loan workflow. |
   | Shared item that may occasionally be handed over | Keep **Shared Item Loan**; check **Allow Shift Handover** (`allow_shift_handover`) | Adds recipient-confirmed handover to future loans without changing the primary type or permanent QR. |

4. Under **Recipient-confirmed Shift Handover**, set **Handover Acceptance Window
   (Minutes)** (`handover_expiry_minutes`). Default **30**; supported range
   **1–1440 whole minutes**. This is a proposal acceptance deadline, separate
   from the loan's Due By.
5. Save. For a new item use **Custody → Print Item Label**. Reuse existing QR
   labels. If changing the primary type while the item is Available, reprint to
   update the human-readable type; the QR remains the same.
6. Issue a fresh loan to Aina using **Take**, as in Package 1. Existing open loans
   retain their saved settings and do not gain handover merely because the Item
   was edited. Physically return an old loan, enable the setting, and issue it
   again. Do not directly edit a Loan or its policy snapshot.

An open loan blocks changing its primary type or retiring the Item. A
handover-enabled open loan also blocks removal of its enabled linked workflow.
Editing the acceptance window affects future loans, not an existing loan.

## 3. Keep the same permissions

| Person | Required current scope and profile flags | Permitted handover work |
| --- | --- | --- |
| Aina, outgoing holder | Active Employee/profile; effective owning Company; eligible borrower; `can_complete` | Propose to an eligible named recipient. Review/cancel own pending proposal with a reason. |
| Kumar, incoming recipient | Active Employee/profile; effective owning Company; eligible borrower; `can_start` for acceptance | View incoming request and necessary current-custody facts, scan/accept it, or reject it with a reason. |
| Mei, another borrower | Same borrower eligibility but neither named party | Availability/pending indicator only; cannot accept, change another person's custody or read private handover notes. |
| Farah, custodian | Existing saved loan custodian or custodian responsibility; `can_complete` | Inspect/cancel a pending proposal with a reason; then physically receive through the existing Return policy. Cannot accept as Kumar. |
| Lim, supervisor | Kanban Supervisor plus Item supervisor responsibility and `can_override` | Inspect/cancel or apply controlled lost/damaged recovery. Cannot accept on Kumar's behalf. Return still needs explicit receiving authority. |

Existing native terminal Company restrictions and active Company-scoped authority
continue to apply. An Employee does not need an ERPNext Desk login. No Employee
User Permission or manager-role grant is created. Generic ERPNext forms/reports
retain their existing permissions.

For each paired phone, retain **CFG Kanban Mobile Settings → Allow Tasks** and
**CFG Kanban Operator Profile → Personal Mobile Enabled → My Tasks / View /
Operate** in the relevant Company. View-only can see its scoped inbox but cannot
propose, accept, reject, cancel or record expiry. Revoked devices/profiles/scopes
are rechecked by the worker and when reopening a result.

## 4. Propose from the shared terminal

1. Sign into **Service Task Panel** (`/app/kanban-tasks`) as Aina. Scan the
   existing `SCN-001` label, or use **Take & Return → My Open Loans**.
2. Verify **Holder: Aina**, the `KCLN-…` number and original Due By.
3. Choose **Propose Shift Handover**. Select **Named Incoming Employee: Kumar**.
   Only active eligible profiles with Start authority in scope are listed.
4. Optionally enter **Condition / Handover Notes**, such as “Battery checked;
   charger included,” and a neutral **Shift / Vehicle / Station Reference**.
   These are text references, not links that start a shift or Trip operation.
5. Confirm. Note the `KCHV-…` handover number, named parties and acceptance expiry.
   The same Loan remains open with Aina as holder; ordinary Return/Report Returned
   are unavailable until the pending request is resolved.

## 5. Accept from a paired phone

1. Kumar unlocks his own paired `/kanban-mobile` session and selects the same
   Company. Verify the header identifies Kumar, not Aina.
2. Open **My Tasks → Take & Return → Incoming Handovers**. The count includes
   pending requests addressed to Kumar. Open `SCN-001`, or scan it directly.
3. Read the outgoing holder, request number, notes, due time and acceptance
   expiry. Choose **Accept Shift Handover**.
4. Select **Scan item QR for receipt** and scan the physical item's current QR.
   A keyboard scanner can fill **Scan This Item’s Permanent QR** instead.
   The previous lookup scan does not silently confirm receipt.
5. Check **I physically received and checked this item** only after doing so.
6. Choose **Confirm Accept Shift Handover**. Check the **Accepted** outcome.
7. Confirm the original `KCLN-…` number, checkout/issuer and Due By are unchanged,
   while **Holder** is Kumar. It appears in Kumar's **My Open Loans**, not Aina's.

The exact reverse channel also works: propose on a paired phone and accept in
the shared Service Task Panel. On a shared terminal, sign out/switch the operator
before accepting. The ERPNext terminal login does not identify the recipient.
The confirmation scanner supports the Item QR field and physical checkbox through
numbered choices. Touch controls remain available.

## 6. Scanner-only operation

Print the following from **Scanner Help → Print Command Labels → Take and Return
Custody**, plus the existing numbered choices, Confirm and Cancel labels.

| Command QR | Effect |
| --- | --- |
| `CFG:CMD:CUSTODY_HANDOVER_INCOMING` | Show the signed-in Employee's incoming inbox. |
| `CFG:CMD:CUSTODY_HANDOVER_PROPOSE` | Open the outgoing holder's proposal form. |
| `CFG:CMD:CUSTODY_HANDOVER_ACCEPT` | Open the named recipient's acceptance form. |
| `CFG:CMD:CUSTODY_HANDOVER_REJECT` | Open recipient rejection with required reason. |
| `CFG:CMD:CUSTODY_HANDOVER_CANCEL` | Open authorised cancellation with required reason. |
| `CFG:CMD:CUSTODY_HANDOVER_EXPIRE` | Resolve an already-expired request without changing its holder. |

Select inputs/values with `CFG:SELECT:1`–`CFG:SELECT:10`, and page choices with
`CFG:CMD:NEXT_MATERIALS` / `PREVIOUS_MATERIALS`. Select **Scan This Item’s Permanent
QR**, then scan the Item; select physical receipt and Yes; scan
`CFG:CMD:CONFIRM`. Read the numbered visible choices rather than assuming their
positions. `CUSTODY_FIELDS` returns to fields; `CANCEL` dismisses an unsubmitted
form. After a lost reply use `CUSTODY_READBACK`, not a fresh proposal.

## 7. Rejection, expiry, exceptions and final return

- **Reject:** Kumar chooses **Reject Shift Handover**, supplies a reason and
  confirms. Aina remains holder. A fresh proposal is an explicit new action.
- **Cancel:** Aina, an authorised completing custodian or scoped Override
  supervisor cancels with a reason. No object is returned or transferred by this.
- **Expiry:** Acceptance is refused at/after the server deadline even if the
  scheduler is delayed. The display marks **EXPIRED — awaiting resolution**;
  named parties/custodian/supervisor can **Record Handover Expiry**, or the
  five-minute scheduler resolves a bounded batch. It never changes the holder.
- **Return instead:** The custodian cancels the pending proposal with a truthful
  reason, then physically receives the item using **Confirm Return**. With a
  self-service policy, the current holder uses its existing home-location rules.
- **Lost/damaged:** The existing scoped supervisor action atomically cancels any
  pending handover, records why, holds the Item and keeps its accountable holder.
  Existing controlled recovery and physical receipt rules still apply.
- **Stale/conflicting confirmation:** Reload the Item. Expected Loan, Item revision,
  exact handover ID, current identity, Company and receipt checks are enforced on
  the server. Two accepts, cancel-versus-accept or a competing channel cannot
  transfer twice. Never directly edit holder/state or delete history to recover.
- **Lost response:** Shared terminal **Check Last Request**; paired phone **Check
  original request** / **Recent custody requests**. These show the original
  Accepted/Rejected/etc. outcome separately from current custody. A later holder
  or Loan is never changed by reopening an old receipt.

## 8. Records and limits

| Record | Relevant saved facts |
| --- | --- |
| CFG Kanban Custody Item | Permanent QR, Company/scope, primary type, optional handover/default acceptance window. |
| CFG Kanban Custody Loan | `holder`, original `borrower`, issuer/time/due/policy; `handover_enabled`, `handover_expiry_minutes`, `pending_handover`. Same open record across accepted handovers. |
| CFG Kanban Custody Handover | Exact Item/Loan/Company, Pending/Accepted/Rejected/Cancelled/Expired, outgoing/incoming Employees, proposer/time/expiry, `due_on_snapshot`, notes/reference, accepter/physical receipt and resolution actor/time/reason. One unique nonempty `open_item_key` while Pending. |
| CFG Kanban Custody Event | Workflow **Shift Handover**, proposal link, previous/new holder, actual Employee, operator session/user, timestamps/reason and original receipt. Linked to the existing CFG Kanban Event audit. |

Read-only scope covers only necessary operational personnel names and notes.
Former holders retain their own historical actions/receipts, not future unrelated
handover details. Raw QR values and session credentials are not retained in audit
or mobile queued acceptance requests. Background expiry has a system actor;
no Employee is fabricated. Private payloads are not cached offline in the browser.

This increment has no handover photos/audio, push notifications, offline posting,
automatic shift expiry/dispatch, kit contents, reservations or accounting changes.
Existing Service Tasks, Driver Route, customer-return custody and ERP inventory
remain separate. Physical iPhone Safari/Android Chrome, scanner/printer, native
permissions and real MariaDB concurrency still need live acceptance. Use the
linked H01–H16 guide before operational rollout.


## Employee Assignment — Package 3A

For company phones/scanners issued to one Employee, use
[Employee Assignment setup and test](USER_GUIDE_EMPLOYEE_ASSIGNMENT.md).
It reuses the same QR, Loan and Company/custody permissions in both channels.
Issue requires a named recipient, review date and condition; recipient acceptance
requires QR and physical receipt. Review Due and optional planned-return overdue
are separate from Shared Loan deadlines. Rejected/expired issues stay reserved
until physical recovery is confirmed. Kit/repair/reservation types remain later
increments. No additional environment or native ERP role is needed.
