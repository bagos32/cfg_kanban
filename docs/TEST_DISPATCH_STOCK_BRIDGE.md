# Dispatch Stock Reservation and Loading Bridge — setup and acceptance

Updated: 12 December 2026. Loading-extension working base: `57d42b0`.

## Native ERP users with an enabled bridge — 17 December 2026

Working base `1791829`; this correction awaits owner commit/deployment. The
reported failure was `scan_dispatch_tag` → `_assert_erp_stock` →
`manifest_reader` → `_actor`, which required a mirrored role even when the real
ERP user already had the needed native source permissions. Enabling a Company
bridge for restricted terminals must not force a separately authorized native
ERP user to acquire a duplicate mirror assignment.

The stock adapter now resolves authority as follows:

1. A current matching Company/responsibility mirror keeps its existing role,
   field and private-executor ceilings. Its denial is never retried as native.
2. With no current matching mirror, the actual authenticated HTTP terminal may
   use native Read on the exact Company, Plan/Manifest, Warehouse, Item,
   Handling Unit and Batch where applicable. Parent/child input fields use the
   native permitted-field catalogue; Table containers use their actual Read
   permission level. Company User Permissions, operator identity, responsibility,
   Start/Complete flags, source/batch binding and availability checks still apply.
3. Once native sources are verified, the owning workflow uses its existing native
   ERP quantity utility. No private identity is selected and no execution-user
   configuration is needed for this native operation. Missing native Read or
   field Read is still rejected; no role or User Permission is created.

This covers plain/contained Manifest scans, Prepare and Plan reservation/loading
stock checks, including a second Company. Private workers, personal mobile actors
and existing matched-mirror workflows retain their reviewed authority paths.
For Confirm Dispatch, use the separate native-routing section in
[the posting guide](TEST_DISPATCH_POSTING_BRIDGE.md).

Focused offline validation for stock, Manifest, posting and browser identity:
**115 Python tests passed**. New coverage includes native source/field/table
rights, revocation, Company restrictions, operator flags/expiry, secondary Company,
no private user/elevation, native scan/prepare, allocation/Manifest binding,
matched-mirror denial and inactive/worker/mobile contexts. Actual Frappe permission
controllers, ERP posting and physical devices remain live-site checks.

| Live check after owner update | Expected | Result |
| --- | --- | --- |
| Native ERP user with source rights, valid operator, no matching mirror | Eligible Manifest tag scans and Prepare succeed without mirror selection | Not run |
| Revoke native Item, Warehouse or Manifest Read after Scan | Next check fails before Prepare; no reservation/stock change | Not run |
| Wrong Company, responsibility, source, QC state or action flag | Existing denial remains | Not run |
| Same source with a current restrictive mirror and broader native rights | Mirror denial remains; no fallback after rejection | Not run |
| Mirror-only terminal with current permissions and executor | Existing quantity-only bridge continues | Not run |

Final working-file verification: **300 Python tests and 44 JavaScript tests
passed** across stock/loading/posting, operator/session health, native approval,
Driver bridge and reservation/E3 regressions, including native/queued dispatch UI. The existing ten-context headless
Chrome simulation passed **all 9 checks**, including parallel work, local switch/
logout and rejection of another browser's token. It used synthetic sessions, not
a live Frappe site or physical tablets. Native controllers, production proxy/cookies
and actual device acceptance remain pending. Changed-line whitespace passed.

## Diagnosed failure

The supplied traceback is `dispatch_planning.reserve_dispatch_tag` →
`logistics_foundation.assert_erp_stock` → ERPNext `get_stock_balance` → native
Item Read denial for `stock@fzd.alz-group.com`. The scan is reserving tagged
stock for a Dispatch Plan; it is not merely displaying the tag. A mirrored role
did not change the native identity used by the ERPNext utility.

The correction adds a Company-opted, exact-source quantity read inside the
existing Plan reservation. It validates mirror and private-user Read before
using ERPNext's own ledger/batch calculation. It grants no native roles and
does not replace the stock comparison with an assumed quantity. No additional
environment, Google configuration, public stock endpoint or ERP posting is
introduced.

ERPNext reference verified against v15.65.1:
[get_stock_balance](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/utils.py#L98),
[get_previous_sle](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/stock_ledger.py#L1629),
[get_batch_qty](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/doctype/batch/batch.py#L217).
The non-Batch adapter requests the current locked ledger row and uses its
quantity only; valuation and stock value never enter the response.

## Setup after the owner's normal deployment

1. Migrate the site, build this app, clear cache and restart through the normal
   owner-managed deployment. Reload the browser. Record the deployed revision
   below. Do not add Stock User/Stock Manager to the limited ERP login.
2. As System Manager open **CFG Kanban Permission Bridge** for the exact source
   Company, for example **IJVALAI SDN. BHD.** Keep **Enabled** on and the existing
   dedicated **Private ERP Execution User** configured.
3. Enable **Enable Dispatch Stock Reservation and Loading Bridge**
   (`allow_dispatch_reservations`). Save. This is a new, default-off scope;
   Dispatch Approval, Driver Route and Mobile Logistics switches do not enable
   it automatically.
4. Open the actual picking employee's **CFG Kanban Operator Profile**. Confirm
   active Employee/profile, **Can Start** and the Plan's Dispatch Responsibility
   in **Responsibilities**, or deliberate Supervisor View All. Routine picking
   does not need Override.
5. In **Mirrored ERP Roles** (`erp_bridge_roles`) configure the intended Role,
   exact Company and valid dates. If Responsibility is set, match the Plan.
   Leave Operation/Workstation blank for this non-production execution context.
6. Check the role matrix. The selected role needs **Read** on **CFG Kanban
   Dispatch Plan**, **Company**, **Warehouse**, **Item**, and **CFG Kanban
   Handling Unit** for tags; **Batch** if applicable. Parent Plan/child line and
   required input fields must be readable at their permission levels. An
   existing properly scoped Stock Manager mirror can supply these rights.
7. Check the private execution user's native Read and field Read on those exact
   inputs. Keep the user's normal Company restrictions. Do not use
   Administrator, Guest or the ERP terminal account as the private user.
8. Preserve the limited terminal's Company User Permissions. They remain an
   upper bound. Direct Item/Warehouse forms and public balance utilities must
   continue to apply native ERP permissions.

Once a current mirror is selected, missing Read/field rights or an unavailable
executor is denied without retrying through native rights. If no current mirror
matches (including an expired or removed assignment), the explicitly checked
native path above may apply; a terminal without those native rights is denied.
With the switch off, existing native behavior
continues. This adapter covers tagged/untagged **Dispatch Plan reservation** and
the loading stock checks in the extension below. Other Logistics actions need
their own implemented permission adapter.

## Reproduce and verify the reported scan

Use a test Plan already **Approved** or **Picking**, a positive remaining line,
and an active released Stock Tag in its source Company/Warehouse, exact
Item/Stock UOM and any required Batch. Record Plan, line, tag and ERP quantity.

1. Log into ERPNext as the limited `stock@fzd.alz-group.com` account and identify
   the real picking employee in **Kanban Logistics**.
2. Open the Plan, select the intended row's existing tagged-stock picking
   action, and scan its Stock Tag using the existing scanner/touch flow.
3. Verify the native Item popup is absent and the correct quantity is reserved.
   Check one **CFG Kanban Dispatch Allocation**, one Reserve quantity-ledger
   event and the existing **Dispatch Tagged Stock Reserved** Event with the
   real Employee, operator session and terminal user.
4. Retry the same request/scan. It must resolve to the existing reservation,
   not reserve twice. Do not release a valid reservation just to retry a
   browser response whose outcome is unknown.
5. Verify no ERP Stock Entry was created and direct Item access is still denied
   to the terminal. This is reservation, not loading, dispatch or stock posting.
6. A native denied request normally rolls back the reservation; verify its
   actual outcome before taking further action. No blanket stock adjustment or
   permission expansion is required to recover the diagnosed failure.

## Rejection, scope and regression checks

| Test | Required result |
|---|---|
| Tagged ERP quantity is below requested quantity | Refused before Allocation/Reserve ledger writes |
| No previous ERP ledger row | Zero availability; positive reservation refused |
| Tag quantity or remaining Plan quantity too small | Existing quantity guard still refuses |
| Wrong Company, source Warehouse, Item, Stock UOM or Batch | Refused |
| Group/disabled source Warehouse or inactive Employee/session | Refused |
| Missing Can Start or dispatch responsibility | Refused |
| Mirror expired, removed, disabled or mismatched Company/responsibility | Mirror-only terminal refused on next request/replay; a real native user must independently pass every native input check |
| Item/Warehouse/Plan/tag/Company or applicable Batch Read missing | Refused, even if another DocType has Read |
| Required parent/child/source field Read restricted | Refused; executor field restrictions also apply |
| Selected mirror executor unavailable or loses native Read | Refused; no fallback to native authority |
| Batch-controlled tag | Exact Batch balance/expiry checks; another Batch cannot supply quantity |
| Serial-controlled tag | Existing full-tag/whole-UOM controls remain enforced |
| Expired, held or otherwise ineligible tag | Existing QC/expiry/prepared-stock gates remain enforced |
| Two tablets compete for the same tag/source | Existing Plan/Bin/tag/commitment locks prevent double allocation |
| Untagged Plan reservation | Same mirror gates; existing current ERP/bundle/tag/commitment calculation |
| Non-stock operational Item | Existing Handling Unit balance applies; no invented ERP stock |
| Bridge disabled | Native permission path remains unchanged |
| Public ERP stock utility and direct Item form as limited account | Native access remains denied |
| Native authorised user, no matching mirror, bridge enabled or disabled | Native picking/reservation behavior remains available under the source and field checks |
| Approval queue, Driver Route and unrelated stock APIs | Existing behavior and access unchanged |

## Automated and live evidence

Focused tests reproduce the native Item denial, exercise the real foundation
comparison and reservation entry points, and cover scoped role/field/Company
denials, quantity-only ERP reader, empty/short balances, batch/non-stock handling
and retry/revocation behavior. Frappe/ERP and transaction doubles establish code
behavior; they do not establish MariaDB, tablet or ERP production acceptance.

- Reservation-only baseline: **452 Python tests passed; 32 Node test entries passed**.
  Includes 24 focused stock-bridge/regression tests. One additional legacy
  `test_logistics_foundation` module could not be collected in this local shell
  because Frappe is not installed. The changed `assert_erp_stock` function is
  exercised directly by the focused tests. Run native Bench/site checks below.
- Deployed revision: pending owner deployment
- Limited ERP user + actual operator: pending
- Non-Batch reported scan and one-allocation audit: pending
- Batch, serial, expiry and insufficient stock: pending
- Two-tablet competing scans: pending
- Direct ERP denial and original native-path regression: pending

Before production go-live, the separately tracked Package L1 same-Company
Transfer acceptance remains incomplete until recorded against
`TEST_PACKAGE_L1_TRANSFER_KANBAN.md`.


## Loading Manifest extension — 12 December 2026

The new reported case is a goods scan onto a loading Manifest: the ERP user has
only Kanban Terminal, the operator has a mirrored Driver Route/stock role, and
adding Driver Route Operator directly to the ERP user makes the Item error go
away. Inspection found native Item checks in the separate Manifest scan and
Prepare calls and in Plan E3 loading revalidation. The reservation-only fix did
not route these calls through its stock bridge.

This extension uses the same checkbox (`allow_dispatch_reservations`), now
labelled **Enable Dispatch Stock Reservation and Loading Bridge**. No saved
flag is reset or automatically enabled. Check it for the actual source Company.
The effective roles are selected from that Company and the route/Plan Dispatch
Responsibility, not from the browser account's default Company.

Additional covered calls:

- `api.logistics.scan_dispatch_tag`: plain tags and reusable-container contents
  on an editable route loading Manifest.
- `api.logistics.prepare_manifest`: the same source-bound stock check with
  the operator's **Can Complete** permission.
- Plan lorry claim, physical loading confirmation and preparation: current
  Allocation/Plan line/Manifest binding, source stock quantity and Read gates.
- Plan untagged loading: the bound ERP quantity still must cover tagged stock
  plus all existing Dispatch/customer-delivery commitments.

The shared role matrix/private executor need Read on Movement Manifest for its
loading check, and Dispatch Allocation for Plan loading, plus the previously
listed source input rights and field levels. Start and Complete stay distinct.
No direct ERP role, native DocType Write, valuation access or generic stock
endpoint is introduced. Full ERP posting/dispatch permissions are unchanged.
Existing private-worker adapters retain their own native/role-controlled path.

### Site test

1. Deploy matching code and metadata through the normal owner-managed workflow.
   Check the Company's stock bridge and intended mirrored matrix; leave the
   limited shared ERP account with its intended native Kanban Terminal role.
2. Identify the picking/loading employee. Open a test route loading Manifest
   and scan an eligible tag. Verify one line, no native Item popup and no ERP
   Stock Entry. Retry the scan: still one line.
3. Click Prepare using an authorised operator with Can Complete. Verify the
   existing reservation/Prepared behavior and actual operator/session audit.
   Test a completion-only operator with Can Start off: Prepare still uses its
   intended Complete authority.
4. Repeat with a reusable container and check each contained tag. A shortage,
   held/archived/reserved tag, changed quantity or membership must remain blocked.
5. Repeat under the secondary Company while the ERP default remains primary.
   Wrong-Company stock must still be rejected; the correct secondary source
   must use its own saved bridge and role row.
6. Revoke the mirrored role or Read after scan and before Prepare. The new stock
   check must refuse preparation without changing the original line or posting.
7. For a Plan-linked Manifest, run lorry claim, physical tag scan and Prepare;
   verify the current Allocation/Plan source and quantity at each step. Repeat
   untagged loading and a competing commitment/short ERP balance.
8. Check direct Item access is still denied, existing paired-mobile loading
   retains its reviewed private path, and unrelated native/recovery/ERP-posting
   permissions remain unchanged. Do not use an operational stock-read result as
   evidence that ERP command posting permissions were tested.

Offline evidence: focused tests execute the real scan/Prepare entry points and
reader, with Frappe/ERP/transaction adapters. They cover the original Item denial,
source/company/field/role denials, secondary Company success, container scan,
shortages, duplicate scan, revocation, action flags, Plan loading binding and
untagged commitment comparison.

Current local verification: **532 Python tests passed; 32 Node test entries
passed**. This includes 16 new loading tests, the 24 reservation stock-bridge
tests and existing E3, stock identity, permissions, supervisor, mobile loading
and receiving regressions. The broader run uses offline Frappe/ERP adapters.
Live Bench, SQL concurrency and physical scanner/tablet checks remain pending.
