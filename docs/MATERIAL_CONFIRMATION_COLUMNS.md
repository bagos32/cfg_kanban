# Material quantities and personal table columns

This extends the existing **Kanban Operator** material confirmation dialogs: Work Order/Job Card material transfer, ordinary material consumption and Manufacture receipt. Managed Material Run settlement continues to use its existing read-only evidence view.

The old default grid widths used the complete visible-column budget before reaching **Actual Qty**. The new six-column layout fits that budget and places Actual Qty beside Item. The relevant Frappe v15 behaviour is in [Grid.setup_visible_columns](https://github.com/frappe/frappe/blob/version-15/frappe/public/js/frappe/form/grid.js) and [dialog grid column configuration](https://github.com/frappe/frappe/blob/version-15/frappe/public/js/frappe/form/grid_row.js). This picker is scoped to Kanban material confirmation tables; it does not change the global Frappe grid.

## Choose columns

1. Sign in with the Kanban Employee and open the material confirmation dialog.
2. Select **Table Columns** above the table.
3. Check **Show** for each optional column you need. Use **Move Up** / **Move Down** to set the order.
4. Select **Apply Columns**. **Cancel** discards unsaved layout changes and returns to the material scanner.
5. To undo a saved layout, open Table Columns, select **Reset to Default**, then Apply Columns.

| Default order | Label | Internal field | Can hide? |
| --- | --- | --- | --- |
| 1 | Item | `item_code` | No |
| 2 | Actual Qty | `qty` | No |
| 3 | Stock UOM | `stock_uom` | Yes |
| 4 | Source Warehouse | `source_warehouse` | Yes |
| 5 | Available | `available_qty` | Yes |
| 6 | Operation | `operation` | Yes |

All six columns are visible by default. Widths are allocated automatically to fit the dialog. Hidden columns retain their existing values and validation. Read-only fields remain read-only; choosing columns grants no additional access. Quantity editing remains subject to the existing server-side material, stock, certificate and authorization checks.

Preferences are stored under `cfg_material_columns:v1:<ERP login>:<Employee>:<table kind>` in browser local storage. Manufacture uses `manufacture`; the ordinary transfer/consumption dialogs share `materials`. This stores field names and visibility only, without quantities, stock records or session tokens. Another employee on the same shared terminal has separate choices. Clearing browser storage restores defaults. If storage is blocked, choices apply for that tab's session and an alert explains that they were not saved persistently. No new DocType or server setting is required.

## Enter actual usage in Manufacture Receipt

1. Open the Production Card, then **Prepare Manufacture Receipt**.
2. In **Actual Input Consumption**, find the exact editable material. For the reported case the screenshot identifies **KANBAN_CENDOL_RW1**.
3. Edit that row's **Actual Qty** from 100 to **80**, using its displayed Stock UOM. Leave FLV_WATER at its verified actual usage.
4. Keep the accepted finished output at its independently verified quantity. Reducing an input does not reduce finished output automatically.
5. Review the warehouse, certificate bindings and confirmation notes, then use the existing **Create Draft Manufacture** / confirmation action.
6. Inspect the resulting Draft and follow the existing Material Trace / ERP submission workflow.

**PLS_WR1,5 = 100** is separate recorded Material Run consumption. Its evidence is shown under **Recorded Material Run consumption**, and that source is excluded from the editable receipt rows. A posted 100-unit Material Consumption must not be added to Manufacture again. Do not change that trace to represent the raw-material reduction. If the raw material itself is tracked by Material Runs, use **Correct Material Use** before preparation; this table does not override recorded draws. Existing submitted ERP documents require their controlled correction workflow.

## Scanner-only operation

Print the following from **Scanner Help → Print Command Labels → Production Material and WIP**.

| Action | QR payload |
| --- | --- |
| Open the column picker | `CFG:CMD:MATERIAL_TABLE_COLUMNS` |
| Select the displayed column/material number | `CFG:SELECT:1` through `CFG:SELECT:10` |
| Show/hide the selected optional column | `CFG:CMD:COLUMN_SHOW_HIDE` |
| Move the selected column earlier | `CFG:CMD:COLUMN_UP` |
| Move the selected column later | `CFG:CMD:COLUMN_DOWN` |
| Restore the default layout for review | `CFG:CMD:COLUMN_RESET` |
| Apply layout / confirm the active operational dialog | `CFG:CMD:CONFIRM` |
| Cancel the active dialog | `CFG:CMD:CANCEL` |

The column picker has six numbered choices. The selection list reflects the current column order; select its displayed number before moving or hiding it. Confirm applies only the layout while the picker is open. It returns to the material confirmation scanner without preparing an ERP entry. Confirming that parent dialog remains a separate operational action.

In Manufacture Receipt, use its **Scanner-only quantity entry** list, which contains only editable receipt materials. For the two-row example, scan `CFG:SELECT:1`, then `CFG:QTY:MATERIAL:80`. `CFG:QTY:MATERIAL:+1` adds one to the selected material; repeated scans add repeatedly. With multiple rows, a quantity scan is refused until an exact row is selected. More than ten choices use `CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS`; a page change clears the old selection. Zero/negative quantities are not introduced by this change. Numeric Finished Batch identities retain their existing scan-after-`CFG:CMD:RECEIPT_BATCH` workflow.

## Validation and remaining checks

Automated checks execute the actual dialog/column picker and scanner handlers. They cover the missing Qty column, all column-visibility combinations within the grid budget, mandatory columns, touch/scanner reorder, cancel/reset, preference isolation, corrupt/unavailable storage, exact input editing, repeated additions, ten-row paging, numeric Batch scans, retry/error focus and safe employee/session changes. Backend receipt, actual-use and source-scope regressions remain authoritative for stock behaviour. The test counts and results are reported with delivery; these are offline checks, not site acceptance.

Before operational acceptance, record the deployed revision and verify on the actual Frappe site:

- [ ] Actual Qty is visible at the terminal/tablet width in all three editable confirmation tables.
- [ ] Enter 80 for the correct raw material, change columns immediately, then verify 80 remains on screen and in the resulting Draft; water, finished output and the separate PLS 100 remain unchanged.
- [ ] Hide/reorder optional columns, reopen the dialog and verify persistence for that employee; switch employee and verify separate preferences.
- [ ] Apply, Cancel and Reset return focus to the correct parent scanner without submitting stock.
- [ ] Complete the full workflow in kiosk/full-screen with only the fixed scanner, including page changes and repeated quantity additions.
- [ ] Printed expiry, Finished Batch, inherited certificate review, native/mirrored permissions and managed Material Run settlement retain their existing behaviour.

No live Work Order, Stock Entry, Material Draw or quantity is changed by installing this UI change. The owner performs commits and deployment under AGENTS.md. Package L1 transfer acceptance remains separately open; this guide does not close that gate.
