# Shared Logistics — Internal Transfer Dispatch Posting Bridge

Prepared on 12 December 2026 from `4b398e0` plus the uncommitted fix. Record the
actual deployed commit and live results below; offline tests are not live-site
acceptance.

## Why this change is needed

The stock reservation/loading bridge authorizes exact-source stock reads. It
does not post a Stock Entry. Previously, shared Logistics **Confirm Dispatch**
called the native ERP gateway as the HTTP terminal user. Mirrored roles therefore
could not satisfy Stock Entry Create, Write, Submit or the final Read check.

This opt-in adapter uses the existing `CFG ERP Command` as its durable job. A
short-queue private worker invokes the same ERP gateway, native Stock Entry
insert/submit and Kanban feedback. It does not create another stock transaction
engine or grant direct ERPNext permissions to the terminal user.

Final working-file verification: **300 Python tests and 44 JavaScript tests
passed** across stock/loading/posting, operator/session health, native approval,
Driver bridge and reservation/E3 regressions, including native/queued dispatch UI. The existing ten-context headless
Chrome simulation passed **all 9 checks**, including parallel work, local switch/
logout and rejection of another browser's token. It used synthetic sessions, not
a live Frappe site or physical tablets. Native controllers, production proxy/cookies
and actual device acceptance remain pending. Changed-line whitespace passed.

## Native Confirm Dispatch routing — 17 December 2026

With the Company bridge enabled, a current matching mirror still selects the
reviewed private worker. Its role/field/executor checks cannot be bypassed by
broader native rights.

When no current mirror matches, the actual ERP HTTP user may use the normal
native workflow after the same operator/Complete, terminal, Company, route and
source checks. Native Read/Create/Write on **Stock Entry** is required; **Submit**
is also required when **Auto Submit Internal Dispatch** is enabled. Native
Company/Manifest/Warehouse/Item/Batch Read and required source fields are checked.
The existing ERP gateway and native insert/submit/field checks still perform the
work under that ERP user; the adapter returns to that workflow without enqueueing
a private job or changing the HTTP identity.

A Manifest already linked to a mirror-bound ERP Command cannot silently switch
to native execution. Resolve that existing request/result through its reviewed
workflow. Worker `_recheck` remains mirror-only after revocation; it never grants
the queued job the terminal user's native authority. Retry identities and ERP
feedback remain unchanged. The normal native completed-state guard still rejects
a second Confirm; refresh/read the completed Manifest rather than creating a
second stock transaction.

Offline tests exercise actual API/gateway control flow with doubles: native
preflight/submit without a mirror/private user, one Stock Entry on a repeated
attempt, draft mode without Submit, each required native right, source field and
Company/Complete checks, matched-mirror denial, saved-command binding and worker
revocation. These form part of the **115 focused Python tests passed** for this
combined correction. Native ERP/MariaDB acceptance remains **Not run**.

| Live check after owner update | Expected | Result |
| --- | --- | --- |
| Native authorized user, no mirror, ordinary prepared Manifest | Preflight and Confirm use native ERP rights and retain the same terminal identity | Not run |
| Native user lacks Create/Write/Submit for the configured mode | Rejected before a stock transaction is created/submitted | Not run |
| Draft mode and no Submit right | Native draft can be prepared; existing review/submission rules remain | Not run |
| Already mirror-bound command, then mirror removed and native rights added | Authority cannot switch; original request requires controlled resolution | Not run |
| Mirror-only terminal and valid executor | Existing queued posting path unchanged | Not run |

## Configure as Administrator

1. Open **CFG Kanban → Setup and Permissions → Permission Bridge**, or
   search **CFG Kanban Permission Bridge** in the Desk search bar.
2. Open the record for the Manifest's **Source Company**, for example
   `IJVALAI SDN. BHD.`. This is independent of the terminal's default Company.
3. Keep **Enabled** and the existing **Private ERP Execution User** configured.
   The private user must be an enabled, dedicated System User, separate from the
   terminal login and Administrator. Its browser/API login is blocked by the
   existing bridge registration.
4. Enable **Enable Internal Transfer Dispatch Posting Bridge**
   (`allow_dispatch_posting`). It is a new checkbox, off by default. Migrate the
   site before looking for it. Reservation/loading remains the separate
   `allow_dispatch_reservations` checkbox; Driver Route remains
   `allow_driver_routes`.
5. In **CFG Kanban Operator Profile**, verify the employee is active, **Can
   Complete** is enabled, and the operator has the Logistics Route's **Dispatch
   Responsibility**, or the existing authorised View All responsibility scope.
6. In the profile's mirrored ERP role rows, select an active job role for this
   exact source Company. A responsibility-specific role must match the route's
   Dispatch Responsibility. Leave Operation/Workstation blank unless those
   fields are actually configured in the route context. Apply normal effective
   dates. Repeat this setup on each Company that will post outbound transfers.
7. In **Role Permission Manager**, inspect that job role's effective matrix.
   A role name such as `CFG Driver Route Operator` does not imply posting rights.
   Both the mirrored job role and the private execution user need the following
   rights; give these rights to the job role/private service user, not to the
   terminal ERPNext login.

| Source | Required access |
| --- | --- |
| Stock Entry | Read, Create, Write; Submit when the saved Manifest enables auto-submit |
| Company | Read on the source Company |
| Warehouse | Read on source/destination, plus transit when applicable |
| Item | Read, including Stock UOM and Is Stock Item |
| Batch | Read on the exact Item's batch when present |
| CFG Kanban Movement Manifest and its line fields | Read on the operational source fields |
| Native ERP defaults, linked records and stock internals | Existing native ERP permissions/validation for the private executor |
| Extra required ERP inputs | Mirrored and executor Read/Create at the applicable field permission level, plus Read on supplied Link records |

The private user's normal native Company/User Permissions remain effective.
The terminal user's Company User Permissions remain an additional upper bound
for each checked source. No Employee User Permission records are created.

Configure office defaults for mandatory ERP Link fields if the terminal cannot
use ERPNext's normal Link search. This release does not add a generic mirrored
master-data search or allow arbitrary ERP fields. Sensitive User, Employee, Role
and DocType Link inputs must use office defaults.

No Google interpreter, API key or other external service setup is involved.
Use the existing Bench short worker.

## Test on a development Manifest

Use an already tested same-Company outbound route and normal stock/test data.

1. Log into ERPNext using the actual terminal account (for example
   `driver@fzd.alz-group.com`) with **Kanban Terminal** and without direct Stock
   Entry Create/Submit rights. Keep direct ERP permissions unchanged during the
   test. Scan the authorised operator credential in **Kanban Logistics**.
2. Use the existing Plan or transfer-card workflow. Load the actual selected tags
   or confirm the existing untagged pick, then **Prepare / Confirm Loading**.
   Confirm the Manifest is **Prepared**, the source Company is correct, and the
   lorry/destination is the intended Company Warehouse.
3. Click **Confirm Dispatch**. A requirements check may run in the private short
   worker. Fill only any actual missing mandatory ERP inputs. Confirm once.
4. The scanner message shows the recorded ERP Command and its pending status.
   A queued request is not proof of stock posting. Do not create another Manifest
   or Stock Entry because the result is slow.
5. With auto-submit on, verify the original native Material Transfer is submitted,
   the correct source/destination stock changed once, tag locations and Plan
   loading updated through the existing feedback, and the Manifest advanced to
   its normal Direct or Outward state.
6. With auto-submit off, verify exactly one Draft Stock Entry is linked. The
   Manifest remains **Dispatch Document Pending** until the existing authorised
   office submission/feedback workflow runs. The driver is not given generic
   ERP Stock Entry access to submit that draft directly.
7. As Administrator, inspect the Manifest's `dispatch_command` in **CFG ERP
   Command**. Check the actual employee, operator session, terminal user,
   attempts and target Stock Entry. A successful bridge event also records the
   executor and effective mirrored role names. No raw operator token is saved.
8. Verify direct ERP Stock Entry forms/lists remain denied for the terminal.

## Rejection, retry and shared-tablet checks

- Try a second enabled Company using its own role row and bridge checkbox.
  A primary-Company default must not replace the Manifest's source Company.
- Remove mirrored Create or Submit (when auto-submit is on). Dispatch must be
  refused with a visible permission message. Repeat with private-executor rights
  removed. Never grant those rights directly to the terminal to hide a failure.
- Queue a request while the worker is held, then disable the bridge, deactivate
  the operator, expire/end the session, remove the scoped role, or remove its
  posting right. Resume the worker: no Stock Entry should post.
- Change a source quantity, source/destination, route binding or submission policy
  after enqueue but before worker execution. The queued command must fail stale
  source/policy validation and leave no partial Stock Entry.
- Double tap Confirm Dispatch and retry the same Pending request. Both must refer
  to the same command, with one queue submission and one Stock Entry. Run a real
  concurrent request test on MariaDB; offline lock doubles are not proof of
  database concurrency.
- Simulate a native shortage/validation failure. Check the failed command and
  Manifest exception; verify no partial stock document/movement committed.
  Resolve the actual cause, use **Retry Dispatch**, and verify the same command
  and any legitimate existing draft are reused.
- Interrupt the browser connection after confirmation. The UI must show a visible
  warning and only read back the existing Manifest. It must not automatically
  repeat the posting call. Refreshing a pending Manifest shows the command's
  recorded Pending/Running status.
- A lost worker can leave a Pending command. Review the existing command/queue and
  linked Stock Entry before an Administrator explicitly requeues that same
  command; do not edit statuses or create a second transfer to guess the outcome.
- Switch operator or Manifest while waiting. A late result must not replace the
  new operator's view. Another operator session cannot poll this request.
- Verify the current scanner/touch Prepare/Confirm/Cancel flows, focus restoration
  after success/error, and the existing safe refresh behavior on a real tablet.
- Check paired-mobile dispatch and Driver Route actions: they retain their
  existing adapters. Receipt confirmation, intercompany Delivery Note/Purchase
  Receipt, recovery posting, Manufacture and arbitrary Stock Entries are outside
  this new switch.

## Administrator-only diagnostic

In `bench --site site1.local console`, replace the command name with the visible
ERP Command ID. This reads only status/traceback; do not paste request payloads,
operator tokens or credentials.

```python
cfg_cmd = frappe.get_doc('CFG ERP Command', 'REPLACE_WITH_COMMAND_ID')
print(cfg_cmd.name, cfg_cmd.status, cfg_cmd.target_doctype, cfg_cmd.target_document)
print(cfg_cmd.last_error or 'No retained failure traceback')
frappe.db.rollback()
```

## Verification record

- Automated: 28 focused Python tests execute the real API functions, adapter,
  native ERP gateway and its internal-transfer handler against offline doubles;
  9 JavaScript tests exercise polling, native/worker failures, duplicate clicks,
  user switching and refresh guards. The final related regression run passed
  **560 Python tests and 41 JavaScript tests**, including these focused cases.
- Live-site/ERPNext-controller acceptance: **pending**.
- Real MariaDB simultaneous-request test: **pending**.
- Tablet/scanner acceptance: **pending**.
- Deployed revision: **fill after deployment**.
- Source Company / Manifest / ERP Command / Stock Entry / tester / actual outcome:
  **fill for each case**.
