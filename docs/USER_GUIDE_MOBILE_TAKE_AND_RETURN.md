# Paired Mobile Take & Return — setup and test

Updated 11 December 2026. Package 2A paired mobile is committed as `9b60057`.
This guide covers its existing Shared Item Loan setup. Package 2B adds
[recipient-confirmed Shift Handover](USER_GUIDE_CUSTODY_HANDOVER.md) through the
same paired My Tasks permissions and permanent item QR. Record each deployed
revision and live acceptance in `docs/TEST_TAKE_AND_RETURN_CARD.md`.

## 1. Prerequisites

Use an existing working paired mobile installation and short worker. Keep its
current passkey/identity environment, private Terminal User and settings. No new
Python environment, Google key, S3 setup or Permission Bridge executor is needed.

The owner deploys the mobile extension with the normal migrate/build/clear-cache/
restart sequence. Package 1 commit `e8604eb` alone does not include this extension.

Use the same test people and key from [the office guide](USER_GUIDE_TAKE_AND_RETURN.md):

| Employee | Existing custody grants |
| --- | --- |
| Aina and Kumar | Active Employee/profile, owning Company, borrower responsibility or named borrower; Start for Take and Complete for report/self-service return |
| Farah | Existing named custodian or saved custodian responsibility; Start to issue, Complete to physically receive |
| Lim | Kanban Supervisor, configured supervisor responsibility, Override for exceptions; receiving needs separate explicit authority and Complete |

Do not issue new item labels or create new loan records for mobile. Existing
permanent QR labels, item policies and loans work on both channels.

## 2. Administrator setup

1. Open **CFG Kanban Settings** as Administrator, or a setup account with the
   shipped **CFG Kanban System Maintenance** permissions. Check **Enabled** and
   **Enable Take & Return** (`enable_take_return`). Save.
2. Open **CFG Kanban Mobile Settings**. Keep **Enabled** and **Allow Tasks**
   (`allow_tasks`) checked. Retain the existing dedicated **Terminal User** with
   only its allowed Kanban Terminal role. Custody requires no ERP manager role.
3. Open **CFG Kanban Operator Profile** for Aina. Confirm **Active** and the
   **Responsible Roles** table (`responsibilities`) / Item's named grants match
   the office test.
4. Under **Personal Mobile Access**, check **Personal Mobile Enabled**
   (`mobile_enabled`).
5. In **Mobile Access by Company and Panel** (`mobile_access`), add or edit the
   one row for the key's Company:

   | Field | Value |
   | --- | --- |
   | Company | The key's owning Company, e.g. IJVALAI SDN. BHD. |
   | Mobile Panel | My Tasks |
   | View (`view_enabled`) | Checked |
   | Operate (`operate_enabled`) | Checked for borrowing/receiving; unchecked for read-only |

6. Save. Repeat for Farah and the other test people as needed. Do not replace
   their unrelated Company/panel rows or existing item grants.
7. Use an existing active phone pairing for the same Employee and Company. If
   unpaired, use **Pair Mobile Device** / `/app/kanban-mobile-admin`, issue an
   invitation for that Employee/Company, then finish the normal phone pairing.
   A new invitation is not needed merely because this feature was deployed.
8. On the phone, reopen/refresh `/kanban-mobile`, unlock if requested, choose the
   Company under **Home**, and open **My Tasks → Take & Return**.

The button requires enabled custody and a My Tasks View allowance for the paired
Company. Knowing a QR, having a phone pairing or viewing My Tasks alone does not
grant access to an item. The existing custody scope still filters every row.

## 3. Permission behavior

| Phone allowance | What it permits within existing item scope |
| --- | --- |
| My Tasks View only | Permitted availability, own loans, scoped custodian/supervisor lists and authorized history. No custody actions or people-selection form. |
| My Tasks View + Operate | The existing custody actions allowed by Employee, Company, item/loan assignment and Start/Complete/Override. |
| No My Tasks View, disabled profile/mobile access, or revoked phone | No affected mobile custody requests or old result access. Shared-terminal access remains governed separately. |

Borrower and custodian grants remain the same as Package 1. A supervisor is not
automatically a receiver: **Allow Scoped Supervisors to Receive Returns** on the
Item plus Complete is still required unless the person is already a custodian.
Native Company restrictions of the private terminal also remain enforced.

## 4. Borrow on a paired phone

1. Verify the header shows Aina's paired Employee and the correct Company. No
   operator badge scan or ERPNext Desk login is needed on the paired phone.
2. Open **My Tasks → Take & Return**. An empty initial **My Open Loans** is normal.
3. Select **Available Items**, choose KEY-007, or use **Scan custody QR** to scan
   the existing key label. A keyboard scanner can enter it into **Permanent item
   QR → Find custody item**.
4. Review reference, Shared Item Loan type, home point and Available state.
5. Choose **Take**. For an ordinary borrower, **Borrower — paired Employee** is
   read-only and identifies Aina. A custodian instead chooses **Named Borrower**.
6. Physically hand the object to that named borrower and choose **Confirm Take —
   item in hand**.
7. Check **My Open Loans**. The same `KCLN-…` loan appears on the phone and on the
   shared Service Task Panel; a second channel cannot check it out again.

## 5. Report and physically receive

1. As Aina, scan/open her key and use **Report Returned**, then confirm.
2. Verify **Awaiting Return Confirmation**. The loan remains open and accountable.
3. On Farah's separately paired phone, open **Take & Return → Open Loans** or
   **Awaiting Return Confirmation**, or scan the key directly.
4. Farah physically receives it, chooses **Confirm Return**, selects the known
   hand-in Employee if known, then chooses **Confirm Physical Return**.
5. Verify the exact loan is Returned and the Item is Available, unless it has an
   existing lost/damaged hold. History distinguishes holder, issuer and receiver.

Farah may receive without a prior borrower report. A return may also be completed
on the shared terminal; it is the same loan. Her initial My Open Loans is her own
borrowing list, not the office's outstanding return list.

For a self-service Item such as RAD-003, only its current borrower may use the
self-service return. If that loan saved a home Location Card requirement, the
form offers **Scan home location QR**; a wrong Location Card must leave it open.

## 6. Supervision and checking old outcomes

Scoped supervisors can use **Mark Lost / Missing**, **Mark Damaged**, **Found /
Return to Service**, **Correct Due Time** and **Reassign Loan Custodian** under
the same Package 1 rules. Reasons, physical verification, explicit retention or
closure of the open loan, and separate receiving authority still apply.

After a lost response:

1. Keep the pending confirmation and use **Check original request**. The original
   request ID and frozen inputs are retained while the page is open.
2. After leaving/reopening the app, use **Take & Return → Recent custody requests**.
   It lists up to 20 permitted confirmations from this device and Employee.
3. Select **Check …**. Reopening reads the native original receipt and separately
   projects current custody. It does not repeat Take/Return, even after the mobile
   result cache has expired.
4. An old Returned receipt may appear above a newer On Loan current state. The
   old receipt must not close that later loan.
5. A definite rejection requires Cancel and a fresh item review before corrected
   input. A Needs Review request follows the existing office mobile review path;
   retain the Mobile Operation reference rather than submitting another write.

Private form values and response bodies are not stored offline. Item/home QRs are
normalized to scoped native references before queue storage. The request key is
bound to the paired device; another phone cannot reopen a guessed receipt. Device,
Employee/profile, Company and My Tasks/item permissions are checked again when a
result is opened. The HTTP user remains Guest; private execution uses the existing
fixed worker and server-resolved Employee, not a caller-supplied identity.

## 7. Acceptance on actual phones

Run **M01–M12** in [the acceptance guide](TEST_TAKE_AND_RETURN_CARD.md) with two
paired Employees and a shared terminal. Include iPhone Safari/Home Screen and
Android Chrome, real QR camera permissions, physical hand-in and a two-device race.
Test that My Tasks View-only rejects direct writes, revocation blocks old receipts,
and a read/receipt failure cannot reveal another Employee's holder details.

Safe refresh must preserve typing, a confirmation, camera or recording and must
not send custody back to the ordinary task list. The normal task, voice, notification,
receiving and Driver Route behavior must remain intact.

This release does not add recipient-confirmed handover, new custody types, media
evidence or offline posting. No Google or ERP stock/asset accounting setup changes
are needed. Deployment/device acceptance must be recorded separately from the
offline test results.


## 9. Package 2B — Shift Handover

Keep the pairing and permissions above. Before a fresh checkout enable
**CFG Kanban Custody Item → Allow Shift Handover**, or choose primary **Card Type =
Shift Handover**. The 30-minute default **Handover Acceptance Window (Minutes)**
is separate from loan Due By and is copied onto each new Loan. Existing Loans
keep their saved policy; return/reissue before using a newly enabled option.

The current holder uses **Propose Shift Handover** to name an eligible incoming
Employee. That Employee opens **Take & Return → Incoming Handovers**, scans the
physical object again in **Accept Shift Handover**, confirms physical receipt and
accepts. The same Loan now belongs to the recipient, with original issuer/time/
deadline intact. Until then the outgoing holder remains responsible. The reverse
channel works too: mobile proposal and shared-terminal acceptance under the
recipient's own active operator identity. Rejection/cancellation require a reason;
expiry never transfers custody. Read-only My Tasks cannot perform these actions.

Use [the Package 2B guide](USER_GUIDE_CUSTODY_HANDOVER.md) for exact setup, scanner
commands, exceptions, privacy and H01–H16 acceptance cases.


## Employee Assignment — Package 3A

For company phones/scanners issued to one Employee, use
[Employee Assignment setup and test](USER_GUIDE_EMPLOYEE_ASSIGNMENT.md).
It reuses the same QR, Loan and Company/custody permissions in both channels.
Issue requires a named recipient, review date and condition; recipient acceptance
requires QR and physical receipt. Review Due and optional planned-return overdue
are separate from Shared Loan deadlines. Rejected/expired issues stay reserved
until physical recovery is confirmed. Kit/repair/reservation types remain later
increments. No additional environment or native ERP role is needed.
