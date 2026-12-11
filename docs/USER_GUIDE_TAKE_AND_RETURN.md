# Take & Return — Package 1 office key pilot

Updated 11 December 2026. Package 1 is committed as `e8604eb`; the paired-mobile
extension is committed as `9b60057`. Package 2B adds the
[recipient-confirmed Shift Handover](USER_GUIDE_CUSTODY_HANDOVER.md). The owner must record its new
committed/deployed revision in [the acceptance guide](TEST_TAKE_AND_RETURN_CARD.md).
This is a development pilot, with live-site acceptance still pending.

Package 1 runs in **Service Task Panel** (`/app/kanban-tasks`) on an authenticated
shared terminal. The mobile extension also offers **My Tasks → Take & Return** on
an existing paired phone (`/kanban-mobile`); see section 8. Each physical object has a permanent QR. Scanning reads its current
custody; a separate confirmation issues or returns it. Each checkout creates its own
**CFG Kanban Custody Loan**, rather than a Service Task or a stock movement.

No additional Python environment, Google setup, S3 setting or media dependency is
needed. The owner handles the normal migration/build/cache/restart deployment.

## 1. Enable and prepare people

1. As Administrator, or a setup account with native **CFG Kanban System Maintenance**
   permissions, open **CFG Kanban Settings**. Keep the application **Enabled**
   and select **Enable Take & Return** (`enable_take_return`). Save.
   The new option is off by default. Existing custody history remains retained when
   it is off, but floor reads and actions are disabled.
2. In **CFG Kanban → CFG Kanban Setup and Permissions**, use the existing operator and
   responsibility setup links. All participants need an **Active Employee**, an
   **active CFG Kanban Operator Profile**, and their normal operator credential.
   They do not each need an ERPNext Desk account.
3. For a small test, create or reuse these active **CFG Kanban Responsibility** records:
   `Office Borrowers`, `Office Custodians`, and `Office Custody Supervisors`.
   Assign them in the profiles' **Responsible Roles** table (`responsibilities`).
4. Use this sample matrix. The names are examples; select actual Employee records.

| Employee | Kanban role | Responsibility | Profile authority |
| --- | --- | --- | --- |
| Aina | Operator | Office Borrowers | Start and Complete |
| Kumar | Operator | Office Borrowers | Start and Complete |
| Farah | Operator or Supervisor | Office Custodians | Start and Complete |
| Lim | Supervisor | Office Custody Supervisors | Override; Complete only if also allowed to receive |
| Outsider | Operator | A different responsibility | No grant to the test items |

Use one Company initially. An Employee's owning Company is checked; cross-company
work needs an existing explicit, active Company-scoped Kanban Authority assignment.
The terminal user's native Company User Permission restrictions still apply. An
ERPNext manager role, possession of a QR, or Administrator development proxy does
not substitute for this Employee-based floor authority.

Borrower eligibility is **matching Borrower Responsibility OR Named Eligible
Borrowers**, within Company scope. A custodian is **Named Custodian OR matching
Custodian Responsibility**. Supervisor exceptions require the configured Supervisor
Responsibility, the Kanban Supervisor role and Override authority. Configuration
access itself does not grant checkout or return rights.

## 2. Register and label the office key

Open **CFG Kanban Setup and Permissions → Cards and Service Task Setup → Take &
Return Items**. This opens **CFG Kanban Custody Item**. Create:

| Label (internal field) | Test value |
| --- | --- |
| Item Reference (`item_reference`) | `KEY-007` |
| Display Label (`display_name`) | `Office Test Key` — use a neutral label for sensitive keys |
| Card Type (`card_type`) | `Shared Item Loan` |
| Company (`company`) | Your test Company |
| Active (`active`) | Checked |
| Home Return Point (`home_point`) | `Office Key Desk` |
| Borrower Responsibility (`borrower_responsibility`) | `Office Borrowers` |
| Named Eligible Borrowers (`borrowers`) | Optional additional eligible Employees |
| Named Custodian (`custodian_employee`) | Farah |
| Custodian Responsibility (`custodian_responsibility`) | `Office Custodians`, or leave blank to authorize Farah alone |
| Supervisor Responsibility (`supervisor_responsibility`) | `Office Custody Supervisors` |
| Allow Scoped Supervisors to Receive Returns (`supervisor_can_receive`) | Leave unchecked for the initial test |
| Return Confirmation (`return_policy`) | `Custodian Confirmation` |
| Borrower Can Report Returned (`allow_return_report`) | Checked |
| Default Due Policy (`due_policy`) | `Fixed Minutes` |
| Default Due in Minutes (`due_minutes`) | `60` |
| Optional ERPNext Asset (`asset`) | Blank, or the same-Company physical Asset reference |

Save. The service assigns a `KCIT-…` record, permanent opaque scan identity and state
version. The Company and Item Reference become permanent. State/QR fields are
service-maintained. New items default to inactive until deliberately enabled.

Click **Print Item Label**. Use **CFG Take and Return Label** in native print preview;
the label is A6 and contains the reference, neutral label, type and permanent QR.
Attach it to the test key. Reprinting keeps the same identity. It does not take the
item and does not prove paper output. Use **Replace Compromised QR** only with a
reason; the old QR then stops resolving, including during an open loan.

## 3. Take, report and physically receive

1. Open **Service Task Panel**, identify Aina with her operator credential, then
   scan the key label or touch **Take & Return → Available Items → KEY-007**.
2. Check the item and home point. Scanning alone creates no loan. Dismiss it once
   to verify this, then reopen it.
3. Choose **Take**, check the named borrower, and select **Confirm Take — item in
   hand**. One `KCLN-…` loan records Aina as holder and issuer, checkout time,
   original deadline and the return policy effective at issue.
4. Open **My Open Loans** and reload. The loan stays visible. Kumar can inspect
   permitted availability but cannot take an item on loan or see Aina's holder
   details. Custodians and supervisors can see the relevant holder details.
5. Aina may select **Report Returned** when the office hand-in awaits receipt.
   The state becomes **Awaiting Return Confirmation**; the loan remains open and
   continues to become overdue if receipt is late.
6. Physically hand the key to Farah. Identify Farah, scan it and select **Confirm
   Return**. Select the **Known Hand-in Employee** if known; otherwise leave it
   **Unknown / not recorded**. Confirm physical receipt. Only that exact loan
   closes, with Farah as accepting custodian. The key is Available.
7. Farah can also select **Take**, choose Kumar and confirm an issue on his behalf.
   Kumar is the holder, Farah the issuer. Farah may receive a return directly;
   a prior Report Returned is optional.

**My Open Loans** is the initial view. Available Items serves eligible borrowers and
custodians. **Open Loans**, **Overdue**, **Awaiting Return Confirmation** and
**Unavailable** are custodian/supervisor views. Company and Home Return Point
filters take exact saved values. Lists show current state, due time, permitted
holder/checkout details and latest action. Overdue is an indicator on an outstanding
loan, including a held or reported-return loan; it never closes the loan itself.
Undated loans sort last and are never labelled overdue.

## 4. Try self-service return

Create `RAD-003`, **Spare Test Radio**, with the same Company and people scopes.
Set Return Confirmation to **Self-service Return** and Default Due Policy to
**No Deadline**. Save and print its label.

For optional location verification, first create or choose an existing active,
unblocked **CFG Kanban Card** with **Card Type = Location Card** in this Company.
On the radio, check **Require Home Location Scan** and choose that exact **Home
Location Card** (`home_location_card`). Do not substitute a Service Point Card.
Leave the requirement off if the site has no suitable Location Card.

Aina takes the radio. Kumar must be denied its self-service return. Aina can
confirm her physical return; if configured, she must scan the home Location Card
saved on that loan. Scanning the wrong location fails without closing it. This
records the borrower's confirmation; a QR by itself is not physical receipt proof.

## 5. Exceptions and changed policies

As Lim, scan an item to use the relevant authorized controls:

| Action | Effect |
| --- | --- |
| Mark Lost / Missing or Mark Damaged | Requires a reason. Holds the item as Unavailable and retains any open holder accountability. |
| Found / Return to Service | Requires reason and physical verification. For an open loan explicitly choose **Keep Current Loan**, or **Confirm Physical Return** when also authorized to receive. |
| Correct Due Time | Requires reason; blank explicitly removes the deadline. The original deadline remains in `initial_due_on` and history. |
| Reassign Loan Custodian | Requires reason and an active, same-scope replacement with Complete authority. Changes the effective named custodian for that exact loan; the original policy snapshot stays intact. A saved custodian responsibility still grants its members access. |

A supervisor who is not a custodian cannot receive merely because they can resolve
holds. For that option, deliberately enable **Allow Scoped Supervisors to Receive
Returns** and the profile's Complete authority. Otherwise retain the loan and have
an authorized custodian physically receive it.

A return from a held item closes the loan but leaves the hold until controlled
recovery. No generic Cancel/Delete releases physical accountability. Items cannot
be deleted; retire by unchecking Active after resolving any open loan. Return/due
and custodian policies are copied onto each loan, so setup edits affect future
loans. Current profile and Company access still apply on every request; when an
employee loses access, a scoped custodian/supervisor must follow up their open loan.

## 6. Scanner and touch controls

From **Kanban Operator → Scanner Help → Print Command Labels**, select the
**Take and Return Custody** group and required general commands. Use these labels
in the **Service Task Panel**. Paired mobile uses its touch/camera controls over
the same service and does not use a shared-terminal operator token.

| Payload | Use |
| --- | --- |
| `CFG:CMD:CUSTODY_OPEN` / `CFG:CMD:CUSTODY_MY_LOANS` | Open My Open Loans |
| `CFG:CMD:CUSTODY_TAKE` | Open Take confirmation for the current item |
| `CFG:CMD:CUSTODY_REPORT_RETURN` | Report physical hand-in awaiting office receipt |
| `CFG:CMD:CUSTODY_RETURN` | Confirm the permitted return |
| `CFG:CMD:CUSTODY_HISTORY` | Read authorized history |
| `CFG:CMD:CUSTODY_LOST` / `CFG:CMD:CUSTODY_DAMAGED` | Open supervised hold confirmation |
| `CFG:CMD:CUSTODY_RECOVER` | Open physical recovery |
| `CFG:CMD:CUSTODY_CORRECT_DUE` / `CFG:CMD:CUSTODY_REASSIGN_CUSTODIAN` | Supervised corrections |
| `CFG:SELECT:1` through `CFG:SELECT:10` | Choose the numbered item/action, or confirmation input and then a listed value |
| `CFG:CMD:CUSTODY_FIELDS` | Return from value selection to the confirmation's input list |
| `CFG:CMD:CUSTODY_CLEAR_FIELD` | Clear the currently selected input |
| `CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS` | Next/previous page of numbered choices |
| `CFG:CMD:CONFIRM` / `CFG:CMD:CANCEL` | Submit the reviewed confirmation / dismiss it without a new action |
| `CFG:CMD:CUSTODY_RETRY` | Retry the same frozen submission, including its original request identity |
| `CFG:CMD:CUSTODY_READBACK` | Check the last unresolved submission without posting it again |

For a Select/Check field, scan its numbered input then the numbered value. For a
reason, date or location input, select it then scan the value followed by Enter.
Use the site's displayed date/time format. Touch controls support typing these
exception inputs; **Scan with Camera** uses the same item lookup path. Keep physical
item, operator and location labels separate from command labels.

Lists refresh every ten seconds when safe. Confirmation dialogs, camera dialogs,
typing and operator changes suspend refresh. Closing custody restores the Service
scanner for the same identity. It never removes a still-valid operator login.

If a response is lost, keep the confirmation and retry its original request, or
close and use **Check Last Request**. The browser retains only an Employee/account-
scoped receipt reference, not its QR, session credential, reason or payload. A
recorded receipt identifies the original outcome and separately shows **current**
custody. If no committed result exists, inspect current custody and explicitly
acknowledge it before a new confirmation. Do not physically hand an item out twice
because an earlier result was delayed.

## 7. Records, boundaries and acceptance

| Record | Purpose and access |
| --- | --- |
| CFG Kanban Custody Item | Permanent setup/identity; System Manager setup and native print |
| CFG Kanban Custody Borrower | Named eligibility child rows on the Item |
| CFG Kanban Custody Loan | One checkout, holder, issuer/receiver, deadlines and saved policies; immutable through direct floor/Desk writes |
| CFG Kanban Custody Event | Immutable per-action attribution, transitions, reasons and receipt; also linked to the existing CFG Kanban Event audit |

Floor users receive only the authorized projection through fixed authenticated
`cfg_kanban.api.custody.*` POST methods. They gain no general native DocType,
Employee, reporting or ERP manager permissions. Raw QR/session credentials are
excluded from events and generic Item Version audit. Item-row locking, unique
open-item/request keys and exact version/loan checks fence concurrent requests.
List reads batch Items, borrower rows, active loans and latest events; authorization
lookups are reused only within that request and rechecked on the next one.

Run **T01–T12 and E01–E07** in [TEST_TAKE_AND_RETURN_CARD.md](TEST_TAKE_AND_RETURN_CARD.md).
Test actual two-device database concurrency, nullable unique open keys after two
completed loans, native direct-write denial, scanner-only fullscreen, camera,
printer layout, browser interruption and operator/Company revocation on the
deployed Frappe site. The offline suite does not prove those live integrations.

**Shared Item Loan**, **Shift Handover** and **Employee Assignment** are selectable
in the current code.
Package 2A adds paired mobile; [Package 2B](USER_GUIDE_CUSTODY_HANDOVER.md) adds
recipient-confirmed handover with the same QR/Loan.
[Package 3A](USER_GUIDE_EMPLOYEE_ASSIGNMENT.md) adds Employee Assignment. Kits,
repair/calibration and reservations and Package 4
customer returnables remain planned in [the handover](TAKE_AND_RETURN_CARD_HANDOVER.md).
Photos, audio, shift-end due rules and accounting integration are not shipped in
Package 1. Customer-return QC custody and Handling Units keep their existing flows.
Before broader CFG Kanban production go-live, separately complete the partially
tested [Package L1 same-Company Transfer gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).

## 8. Paired mobile — same permissions and loans

Open **My Tasks → Take & Return** in the existing paired app. Site **Allow Tasks**,
profile **Personal Mobile Enabled**, paired Company scope and the profile's
**My Tasks / View** row must permit the channel. **Operate** is additionally
required for mutations; the existing item borrower/custodian/supervisor grants
and Start/Complete/Override rules still decide which actions are allowed.

Use the same printed item QR and the same Loan records as the shared terminal.
There is no new environment, API key, role or Permission Bridge setup. Existing
pairings can be reused after deployment and app refresh/unlock. **Recent custody
requests** reopens the original device-bound outcome and separately shows current
custody; checking never repeats a write, including after the result cache expires.

Follow the exact configuration, phone workflow and M01–M12 acceptance steps in
[Paired Mobile Take & Return](USER_GUIDE_MOBILE_TAKE_AND_RETURN.md). For enabling
and testing Shift Handover in both channels, follow
[the Package 2B guide](USER_GUIDE_CUSTODY_HANDOVER.md). Other custody types remain
separate later increments.


## Employee Assignment — Package 3A

For company phones/scanners issued to one Employee, use
[Employee Assignment setup and test](USER_GUIDE_EMPLOYEE_ASSIGNMENT.md).
It reuses the same QR, Loan and Company/custody permissions in both channels.
Issue requires a named recipient, review date and condition; recipient acceptance
requires QR and physical receipt. Review Due and optional planned-return overdue
are separate from Shared Loan deadlines. Rejected/expired issues stay reserved
until physical recovery is confirmed. Kit/repair/reservation types remain later
increments. No additional environment or native ERP role is needed.


## Direct Item and return Location scanning

After the scanner fix is deployed and the Service Task Panel reloaded:

1. Open **Take & Return** and scan the printed **Item QR**. It opens the Item
   directly; a numbered list-selection code is optional.
2. For a Self-service Return requiring a home scan, choose **Confirm Return**.
3. Scan the saved **Location Card's printed UUID/QR** into the confirmation
   scanner. You do not need to choose its field number first. The field displays
   the resolved Home Location Card ID and a verified message.
4. Check physical return and scan **CFG:CMD:CONFIRM**. Identity scanning alone
   changes no custody.

A rescan of the current Item QR stays in its existing return sheet. A different
Item cannot replace the target; cancel first if you intend another Item. Wrong
locations warn and must be corrected. Numbered choices still work for Employee,
reason and other inputs. Scanning directly into the Home Location data field and
pressing Enter verifies it without automatic submission. Uppercase UUIDs and
standard scanner prefixes such as `]Q3` are accepted for the same identity.

Company, owner, active Location Card and exact saved-loan rules still apply.
This identifies the configured return point; it does not measure physical GPS.
Run [R01–R08](TEST_TAKE_AND_RETURN_CARD.md#direct-return-scanning-regression) with
the actual site scanner and printed labels.


## Home Point Contents — box, drawer or hanger board

After the update is migrated/built, use the following setup as Administrator:

1. Create **CFG Kanban Card**: Card Type **Location Card**, Location Purpose
   **Take & Return Home Point**, Card Number **KEY-DRAWER-01**, Location Reference
   **Office Key Drawer**, and **Location Company** = the owning Company. Leave
   Kanban Master and Current Warehouse blank. Save it active.
2. Use **Print Kanban → Print Home Point QR**. Attach this permanent Location
   label to the box/drawer/hanger board. It is separate from each object's Item QR.
3. On every relevant **CFG Kanban Custody Item**, set **Home Location Card** to
   this saved Card and **Home Return Point** to a useful label. The Link is now
   visible under either shared-loan return policy. Mandatory home scanning remains
   optional for Self-service Return; it is not needed just to view contents.
4. In **Kanban Logistics**, identify an eligible borrower or custodian and scan
   the point QR/UUID or Card Number. The **Home Point Contents** list shows only
   that person's authorized items, recorded statuses, overdue indicators and
   permitted holder names. It is a read-only checklist for physical comparison.
5. Try one Available item, one On Loan and one Awaiting Return Confirmation.
   The reported-return item must not appear Available. A different borrower can
   see permitted availability but not another holder's details. Custodian access
   still follows existing Company and responsibility/named-person rules.
6. Use **Refresh Contents** or rescan the point. **Previous/Next** page 20 items.
   The printable command equivalents are `CFG:CMD:CUSTODY_HOME_REFRESH`,
   `CFG:CMD:CUSTODY_HOME_PREVIOUS`, `CFG:CMD:CUSTODY_HOME_NEXT`, and
   `CFG:CMD:CUSTODY_HOME_CLEAR`. Existing safe refresh also rechecks after about
   15 seconds without renewing idle activity, moving focus or replacing a dialog.

Existing same-Company Location Cards linked to custody items can be reused.
Warehouse/dispatch/receiving views remain alongside authorized contents. Use a
dedicated home point for a simple box without stock operations. Matching is by
the exact saved Card, not its free-text location name.

Open Loans keep the home saved at checkout. Changing the Item's home now does
not relocate its current Loan. Older open Loans without a home Card Link remain
in the ordinary Service Task Panel until returned; the next issue captures the
configured Link. No history is rewritten.

## Independent confirmation of your own return

For **Custodian Confirmation**, the holder needs another authorized Employee to
confirm physical receipt, including when the holder is a Supervisor or named
custodian. They may report the item returned where enabled; it remains outstanding
until that separate receipt. Found/Return to Service cannot bypass this rule.
An accepted Employee Assignment also needs a different receiver; the existing
never-handed-out assignment recovery remains available to its issuer.

Configured **Self-service Return** still permits the holder's own confirmation
and enforces its saved home scan. A supervisor's receiving role cannot bypass
that scan. The shared terminal and paired mobile use the same server rules.
