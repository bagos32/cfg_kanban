# Skip-WIP Material Run sources and controlled recovery

Source-control/recovery package: `e86df14`; child-document reload fix prepared on that revision. Apply the normal owner-managed update after committing. This document does not record a deployment or live stock correction.

## Source rule

For `CFG Kanban Master.control_type = Production`, Skip WIP and source-tag tracking, the released ERP component's source is authoritative. Scanning at a workstation is not an ERP warehouse transfer.

The resolver matches Item and operation in the applicable Job Card material table or Work Order required Items. Under Work Order material control, an empty Job Card Items table is normal; the resolver uses the Work Order component. Skip-WIP Job Cards with no native Item rows likewise use that exact WO scope. A blank WO operation is accepted only when the BOM proves one unambiguous operation for that Item. Missing, foreign-operation and ambiguous components are refused.

The general Master/WO `source_warehouse` does not replace an explicit component override. For example:

| Setting | Value |
|---|---|
| General source | F02 - FZD |
| Component `PLS_WR1,5`, operation Cendol Packing | Raw Mat Stores - FZD |
| Material Run Scan Warehouse | Raw Mat Stores - FZD |
| Eligible source tag inventory warehouse | Raw Mat Stores - FZD |

A new WO retains the component's Raw Mat Stores source. A scan-warehouse setting of F02 or an F02 source tag is rejected with Item, operation, configured scan warehouse and released ERP source in the message. This is checked in Master setup, before WO creation/submission, scan preview, locked confirmation before the Material Run header/Draw is inserted, and before recorded progress consumes an existing draw. Confirmation uses current locking reads of the ERP component rows.

An Item outside the released component scope remains blocked. There is no “accept any raw material” switch.

If consumption should occur in F02, configure the component Source Warehouse and Material Run Scan Warehouse as F02 **before releasing the next WO**, and complete any actual Raw Mat Stores → F02 ERP transfer with the matching stock-tag genealogy. A scanner location setting alone neither moves stock nor changes a released WO's authority. An already-used released-WO mismatch needs the supervised recovery below; do not edit its component rows directly.

## Normal settlement

- **At Job Card End:** Complete and submit the native Job Card. Settle Material Runs gathers all used, unbound draws for that WO and Job Card, including different reusable operation Card cycles. Quantities and original tag/Batch scans are adopted into a Draft `Material Consumption for Manufacture` and normal `CFG Kanban Material Trace`.
- **At Work Order Manufacture Receipt:** The final Manufacture adopts the unposted used draws. Actual use replaces the complete, proven tracked component estimate; missing or contradictory tracked scope blocks posting rather than silently falling back to a BOM estimate.
- Submitted consumption must agree with the exact draw/trace evidence. Final Manufacture excludes already-settled quantities, including approved legacy source exceptions. It also removes unused tracked estimates; untracked components retain their existing native flow.
- Retries retain the original confirmation identity. A shared-WO lock and an open-Draft check across operation cycles prevent parallel creation of another settlement Draft for the same Job Card. ERP submit still validates stock, Batch, certificate dimensions, quantities and operation completion.

The settlement dialog displays returned `qty = 100.0` as **100.0**. An omitted balance is **Unavailable**, not zero. A genuinely returned zero remains zero. Recorded settlement rows are display-only and do not trigger generic Item/Warehouse Link validation under the terminal login.

## Protect sources while stock remains unposted

An unposted Material Draw is an operational hold, even before it becomes an ERP reservation. Unrelated tag reservation, consumption, quantity reduction and warehouse movement cannot use that held quantity. An unheld balance may still be used normally. Normal adoption converts only its exact draw hold into the native trace reservation; the quantities are not held twice.

For a legacy tag already misplaced by a later transfer, the normal authorised Logistics workflow may reserve the **whole tag** only for a same-Company return to its single original draw source. A posted native Material Transfer and matching genealogy must restore the location. This does not approve consumption, grant permissions, permit another destination or bypass stock validation.

## Confirmed history: MFG-WO-07214

The following facts came from the owner's read-only production-console results:

| Time | Record | Verified fact |
|---|---|---|
| 24 Dec 2026 12:29 | MAT-STE-12350 | Submitted Repack: 100 Nos of PLS_WR1,5 out of Raw Mat Stores - FZD and into F02 - FZD |
| 24 Dec 14:54 / 14:58 / 15:15 | KMD-2026-00037 / 00038 / 00039 | 25 + 50 + 25 used; original source F02 - FZD; remaining zero; no Material Trace |
| Same draws | PO-JOB13061 / KCY-2026-00240 and 00241 | Same WO and Job Card, two production/operation cycles |
| 25 Dec 10:41 | MAT-STE-12352 / KMF-2026-00084 | Submitted Material Transfer / Received Manifest moved the same tag's 100 Nos from F02 to Raw Mat Stores **after the recorded use** |
| Inspection | HUT-2026-00157 / visible tag 103-18 | Active / Released, 100 Nos, no Batch, PCS-9FCED7216070, current warehouse Raw Mat Stores |
| Tag origin | PCRUN-2026-00017 | Certificate Process origin; original receipt supplied as MAT-STE-12350 |

Therefore, F02 receipt evidence exists, but the current tag and later ERP movement disagree with immediate F02 settlement. The reported ERP balances (F02 1420; Raw Mat Stores 14573) are point-in-time totals, not proof that some other tag can replace the original 100.

No live changes were made by Codex. The new recovery correctly refuses this case while tag 103-18 remains in Raw Mat Stores. It also refuses a tag-location edit without matching native warehouse history.

## Recovery sequence for the existing WO

1. Pause further use, splitting, retagging or transfer of **103-18**. Keep the submitted Job Card, WO target and all three draws unchanged. Confirm with the floor that the three recorded quantities really used the 100 certified bags from F02.
2. A supervisor and authorised stock controller review **MAT-STE-12352 / KMF-2026-00084** as a transfer recorded after those bags were used. A Received Manifest cannot be cancelled with the unused-Manifest action, and its native Stock Entry explicitly rejects direct cancellation. Do not force-cancel it or edit its status.
3. If the transfer was erroneous, record the approved **compensating same-Company transfer** through the existing Logistics/Manifest workflow: Raw Mat Stores - FZD → F02 - FZD, exact original tag **103-18**, 100 Nos, same Item, no Batch and certificate identity. Use or configure the authorised reverse Logistics Route. Record that this corrects the location of material already used on 24 December, referencing the original transfer and all three draws; do not describe it as new production or a new receipt of bags. Review and submit the native ERP transfer and retain the new Manifest, Stock Entry and HU ledger references. If the physical facts do not support that correction, stop for stock/genealogy review instead.
4. Verify the original tag is now in F02 in both the HU warehouse ledger and its current metadata. Verify the corrective Stock Entry is submitted, moves the exact Item/UOM/Batch between the two warehouses, and preserves its certificate dimension. No new HUT or substitute Batch is allowed.
5. Scan an active, authorised **Supervisor** operator credential and the relevant Production/Operation Card in `kanban-operator`. Open **Production Material Control → Review Material Source Recovery**, or scan `CFG:CMD:MATERIAL_SOURCE_RECOVERY`.
6. Select the numbered group for **PO-JOB13061 / PLS_WR1,5 / 100 Nos / recorded F02 / ERP Raw Mat Stores**. The group must contain **only KMD-2026-00037, 00038 and 00039**. If other draws appear, stop and review their scope; do not silently include them.
7. Click **Review Source Evidence**, or scan `CFG:CMD:SOURCE_RECOVERY_REVIEW`. The server checks exact WO/Job/operation/rule, original tag, Batch, captured certificate identity, original submitted receipt/SLE evidence, all outstanding tag holds, current eligible ERP balance and subsequent warehouse movements. Receipt/Batch/certificate uncertainty blocks approval.
8. Read the evidence, including original receipt **MAT-STE-12350** and both the later transfer and correction. Enter a detailed reason (10–2,000 characters) referencing the physical verification and corrective documents. Click **Approve Exact Source Recovery**, or scan `CFG:CMD:SOURCE_RECOVERY_APPROVE` / Confirm. This creates one immutable `CFG Kanban Material Source Recovery` per exact draw, plus an audit event. **Approval posts no stock.**
9. Open **Settle Material Runs** for PO-JOB13061. Confirm **PLS_WR1,5 / F02 - FZD / 100.0 Nos**. Review the Draft native consumption and its three adopted original tag allocations. Submit through the existing Production Material Trace / ERP permission workflow. Native operation-completion gates still apply; this feature does not invent completed production or bypass them.
10. Confirm the three draws are **Bound to ERP**, all reference the submitted consumption trace and the native input totals exactly 100 Nos from F02. Repeat confirmation with the retained request if its response was lost; do not generate another Stock Entry manually.
11. Prepare the final Manufacture receipt normally. Confirm it contains **no additional PLS_WR1,5 input from either Raw Mat Stores or F02** for these already-settled 100. The native receipt and source consumption remain separate audited records. Other genuinely unposted components still follow their normal rules.
12. Save the actual deployed commit, approval IDs, corrective Manifest/Stock Entry, consumption Stock Entry/trace and final Manufacture receipt in the acceptance record.

The live corrective transfer, supervisor approval, consumption submission and final Manufacture are **not performed or accepted by this document**.

## If approval reports DocType None not found

The initial approval implementation reloaded locked Work Order Items as raw SQL dictionaries. Those rows do not carry `doctype`, so Frappe's linked user-permission traversal could request metadata for `None` and return HTTP 404. The fix rebuilds `required_items` through the normal child-table setter in both source recovery approval and locked Material Run validation. Component IDs, warehouse values, locking reads and native/mirrored permission checks remain in force. It does not require broader roles or a new DocType.

After the owner deploys the fix, refresh the browser, reopen **Review Material Source Recovery**, select the same exact three unposted draws, and run **Review Source Evidence** again before approval. For MFG-WO-07214, the latest supplied console check already places tag 103-18 back in F02; **do not repeat the compensating transfer**. Retain the actual corrective Manifest/Stock Entry for the evidence review. Approval still posts no stock; resume normal settlement only after approval succeeds.

## Security and immutable fields

`CFG Kanban Material Source Recovery` is system-created only by the reviewed Supervisor action. Existing records cannot be edited or deleted. Key fields:

- `material_draw` (unique): exact original Draw; `work_order`, `job_card`, `company`, `item_code`, `batch_no`, `stock_uom`, `used_qty`.
- `original_erp_source`: released component source; `approved_source`: original, verified draw warehouse.
- `reason`, `approved_by` (Employee), `approved_on`, `operator_session`, `terminal_user`.
- `review_hash`, `snapshot_json`: immutable draw identity, component rows, tag/certificate identity, submitted source receipt and warehouse-movement evidence.

A real Supervisor operator with Override, current Company/operation/workstation scope and native or currently mirrored Stock Entry Read/Create/Submit authority is required. Item, Warehouse and tag Read are checked too. Mirrored reads use the existing exact-source stock-quantity adapter, without granting native ERP roles. Approval never enables generic Desk access or broad raw-material substitutions. Approval is not an ERP posting grant: the subsequent stock action still needs its existing native permission or established action bridge/executor; no terminal-role elevation is added here. The original WO and Draw source facts remain unchanged. Native submit and final Manufacture revalidate the original evidence; cancelled or changed evidence blocks posting.

## Scanner controls and recovery limitations

`MATERIAL_SOURCE_RECOVERY` opens; `CFG:SELECT:1`–`10` selects an explicit group; Next/Previous Material Choices pages groups; `SOURCE_RECOVERY_REVIEW` reads evidence; scan/enter a reason; `SOURCE_RECOVERY_APPROVE` or Confirm approves. Cancel leaves an unacknowledged request retained. Web Locks and local storage prevent another tab or switched operator from overwriting its retry identity. Touch buttons use the same controller. Kiosk/scanner-only device acceptance remains pending.

This initial recovery accepts already-used draws with no remaining quantity and no Material Trace, before any non-cancelled Stock Entry exists for the WO. Release unused quantities through the established Material Run recovery first. Submitted consumption is not reclassified here. Multiple ambiguous ERP component sources, serial-specific genealogy, altered source certificates and unknown receipt/allocation history require their existing controlled review; there is no best-effort substitution.

Native ERPNext comparison: pinned [v15.93.1 Work Order implementation](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/manufacturing/doctype/work_order/work_order.py) and [Stock Entry implementation](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/stock/doctype/stock_entry/stock_entry.py). Native stock/operation rules remain authoritative.

Before production acceptance, Package L1 same-Company Transfer Kanban is still only partially tested. Complete and record its cases and deployed revision in `docs/TEST_PACKAGE_L1_TRANSFER_KANBAN.md`; this change does not close that gate.
