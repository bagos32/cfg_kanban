# Dispatch Stock Reservation Bridge — setup and acceptance

Date: 11 December 2026. Working base: `2c4fdca`.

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
3. Enable **Enable Dispatch Stock Reservation Bridge**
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

If the bridge is enabled, a revoked/expired mirror grant is denied rather than
falling back to a native role. With the switch off, existing native behavior
continues. This adapter covers tagged and untagged **Dispatch Plan reservation**
only. Other Logistics actions need their own implemented permission adapter.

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
| Mirror expired, removed, disabled or mismatched Company/responsibility | Refused on next request, including receipt replay |
| Item/Warehouse/Plan/tag/Company or applicable Batch Read missing | Refused, even if another DocType has Read |
| Required parent/child/source field Read restricted | Refused; executor field restrictions also apply |
| Executor unavailable or loses native Read | Refused |
| Batch-controlled tag | Exact Batch balance/expiry checks; another Batch cannot supply quantity |
| Serial-controlled tag | Existing full-tag/whole-UOM controls remain enforced |
| Expired, held or otherwise ineligible tag | Existing QC/expiry/prepared-stock gates remain enforced |
| Two tablets compete for the same tag/source | Existing Plan/Bin/tag/commitment locks prevent double allocation |
| Untagged Plan reservation | Same mirror gates; existing current ERP/bundle/tag/commitment calculation |
| Non-stock operational Item | Existing Handling Unit balance applies; no invented ERP stock |
| Bridge disabled | Native permission path remains unchanged |
| Public ERP stock utility and direct Item form as limited account | Native access remains denied |
| Native authorised user with bridge disabled | Original picking/reservation behavior remains available |
| Approval queue, Driver Route and unrelated stock APIs | Existing behavior and access unchanged |

## Automated and live evidence

Focused tests reproduce the native Item denial, exercise the real foundation
comparison and reservation entry points, and cover scoped role/field/Company
denials, quantity-only ERP reader, empty/short balances, batch/non-stock handling
and retry/revocation behavior. Frappe/ERP and transaction doubles establish code
behavior; they do not establish MariaDB, tablet or ERP production acceptance.

- Automated totals: **452 Python tests passed; 32 Node test entries passed**.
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
