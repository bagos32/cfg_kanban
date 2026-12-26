# Finished Stock Tag and container-fill certificate data

Implementation based on `6b129c7`; offline validation and live-site acceptance are separate. See [acceptance guide](TEST_FINISHED_CERTIFICATE_DATA.md).

## Scope

Copy configured certificate capture fields from **actually consumed material** into the exact manufactured Stock Tag or Production Output Container fill. Supported types are Date, Data, Integer and Float, using the approved Certificate Type revision. Expiry is one mapping; the other selected fields remain typed inherited metadata.

Finished Items may keep `Item.has_batch_no = 0`. This feature does not create Batches, Serial Nos, inventory dimensions, extra Work Orders or washing Job Cards. It does not change native stock valuation. Existing Batch bindings and `CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY` retain their Batch-specific meaning.

## Certificate Repack with general fields and no expiry

Inherited certificate data does not require an expiry mapping. A source can carry fields such as `output_serial` and its original report/declaration evidence with no `expiry_date`. When Repack creates its output HUT, it preserves that data and leaves expiry blank if both `inherited_expiry_date` and `printed_expiry` are absent. If either date is present, the earlier applicable date is retained. Existing outputs without inherited certificate data keep their established behaviour.

The reported `MAT-STE-12363` submission reached `certificate_process._activate_output_unit` and failed with `ValueError: min() iterable argument is empty`. The old code tested for any inherited data, then attempted to select a date from an empty list. The corrected code accepts that empty date list. It does not relax source-stock checks, required configured fields, certificate compatibility, submitted-Repack authority or independent evidence validation.

After deploying the fix:

1. Reload the existing **Stock Entry MAT-STE-12363** and check its saved status. The failed request alone does not prove its current database status.
2. If it is **Draft**, review the existing rows and submit that same entry through the normal authorized interface. Do not repeat Certification Progress, issue a new output tag or prepare a second Repack for the same physical work.
3. If it is already **Submitted** but its linked `CFG Process Certificate Run` still awaits feedback, use that Run's existing **Reconcile Submitted Repack** action with the usual authorization. A completed Run is idempotent; it does not post another source consumption or issue another certificate.
4. Verify the linked Run completes, its exact output tag gains only the approved increment, source quantity decreases once, inherited fields retain their original evidence, and expiry remains blank when no source/printed date exists. Shared pending tags keep any holds required by their other increments.
5. A cancelled entry or another validation failure requires its existing controlled recovery; this fix does not change document status or quantities directly.

An administrator can check the current status with this read-only Bench console line:

```python
print(frappe.db.get_value('Stock Entry', 'MAT-STE-12363', ['docstatus', 'purpose', 'cfg_kanban_cycle'], as_dict=True)); frappe.db.rollback()
```

`docstatus` is 0 for Draft, 1 for Submitted and 2 for Cancelled. Local automated regressions execute the actual Stock Entry submit-feedback route, output release and activation, including no-date evidence, real dates, Draft gating, invalid snapshots and repeat feedback. Native ERP/stock transactions remain a live-site acceptance check; no live record was changed during this repair.

## Partial Manufacture boundary

**Early partial Manufacture is a separate package.** Current receipt preparation and station-output submission still require completed Job Cards. A 100-piece declaration may wait Pending ERP while the original 1,000-piece job continues. This feature does not authorize receiving those 100 pieces early.

## Configuration

1. On the packaging `CFG Process Certificate Type`, configure and approve `capture_fields` (`CFG Certificate Data Field`). Existing legacy printed expiry/serial fields remain supported. Example optional fields such as `label_code` or `measurement` are sample configuration, not automatically installed fields.
2. Finish the packaging Certificate Process and its ERP Repack. Its source HUT must have posted, active certificate provenance; merely typing a date on an unrelated tag is insufficient.
3. On the downstream **Production** `CFG Kanban Master`, enable `enable_station_output_declarations`. Configure a Workstation Queue Card and the output packing workstation as for ordinary Bundle / Tag Finished Output.
4. In `material_flow_rules`, set the packaging component to `material_run_tracking_mode = Source Tag Quantity`, select its real `material_run_scan_warehouse`, and enable Material Run control on the relevant `operation_profiles` row. The binding validator requires **Required Before Progress**, so an operator cannot record untraceable output and discover the missing input only at receipt.
5. Add `certificate_data_bindings` rows:

| Field | Example / setting |
| --- | --- |
| `input_item` | The packaging component actually consumed |
| `operation` | The configured consuming production operation, e.g. Sealing |
| `certificate_type` | Its approved source Certificate Type revision |
| `source_field` | `printed_expiry`, or another configured capture field |
| `target_context` | **Finished Stock Tag** |
| `target_field` | `expiry_date` for the physical tag's shared Date; `certificate_data` for general metadata |
| `binding_mode` | Automatic or Operator Verification |
| `required` | Enable for fields that must be proven on every relevant consumed source |
| `multiple_source_policy` | Require Matching Values |

For expiry-aware picking, explicitly map the printed date to **`expiry_date`** and make the binding required. Mapping a Date only to `certificate_data` retains metadata but does not designate it as the stock expiry. Optional mappings may remain absent when no actual source proves them; no date is fabricated.

For a general field such as `output_serial` (Data / Per Report), select **Finished Stock Tag → `certificate_data`**. No expiry mapping is required. Per-report serials remain source-report provenance; they do not become allocated finished-product serial numbers. **Approved Target Field** follows the selected context and approved source type. Saving the Master still rejects arbitrary or incompatible targets.

6. Save the Master, then release a **new** production Cycle/Work Order. `CFG Kanban Cycle.certificate_bindings_json` freezes the mapping. Historical/running Cycles do not silently acquire today's mappings.
7. Enable physical production-output tags and **Allow ERP Quantity Across Multiple Tags** in the existing trace policy. Serial-controlled finished output remains outside station declarations and is rejected by this feature's configuration.

No independent Certificate Process is required merely to inherit manufacturing metadata. Pending certification still separately requires the existing `enable_certification_output_handoff` and Stock and Declared Output configuration.

## Floor operation

1. Use the existing Process Card, Start Material Run and Start Operation workflow. Scan actual material quantity, source Stock Tag/current container fill, and output boundary when required. Optionally enable [Card-configured CMD scanning](MATERIAL_RUN_COMPOUND_SCAN.md) to reuse the Certification bag data QR for the boundary/date fields. This does not replace the physical source scan or authoritative certificate evidence.
2. Report actual progress. The server validates material use and freezes the selected fields before recording the report. Mixed shared values in one report are rejected. Unused draws and unconsumed BOM requirements do not contribute.

   The exact consuming Progress must also be the Progress selected for its finished declaration. Material use recorded only in another operation is not borrowed from a WO-wide pool. Such a process needs an explicit traceable cross-operation allocation before using this feature.
3. After physical washing, open **Bundle / Tag Finished Output** from the Workstation Queue Card. Select the original WO, exact Production Progress, accepted quantity, then the output tag or empty permanent container. A single unambiguous Progress may be selected automatically; several reports require numbered selection.
4. The Progress selection displays proposed expiry and inherited values as **Pending ERP**. Confirm records the declaration without creating stock or activating the output identity.
5. A supervisor prepares Manufacture for the existing required pending-bundle total. **Review Certified Inputs** shows each tag/fill, quantity, Progress, expiry and selected fields. Operator Verification mappings require confirmation on the server.
6. Submit the exact ERP Manufacture Draft through the existing **Submit Materials** action or an authorized native Stock Entry form. Before submission, the server rechecks the source evidence, certificate validity, policy snapshot and exact output trace.
7. Submitted feedback activates each main tag or hidden fill. The physical expiry is written to existing `CFG Kanban Handling Unit.expiry_date`; the remaining fields and origin references are saved in `inherited_certificate_data_json`.

Existing scanner actions are reused: `CFG:CMD:PACK_FINISHED_OUTPUT`, `CFG:CMD:OUTPUT_PROGRESS`, `CFG:SELECT:1` through `CFG:SELECT:10`, paging, quantity, tag/bin arms, Confirm and Cancel. `CFG:CMD:RECEIPT_VERIFY_BINDINGS` reviews and verifies the receipt data. There is no new expiry-edit command or separate inheritance card.

## Visibility

- **Logistics tag scan:** an explicit Expiry value and a table of inherited fields. A permanent Production Output Container scan resolves its currently loaded fill; an empty container shows no stale fill expiry.
- **Paired mobile Logistics lookup:** expiry and inherited-field text, under the existing paired-device, Company, route and mirrored/native Read checks.
- **Material Run source preview / shared Certification input picker:** displays the stored source expiry.
- **Handling Unit form:** read-only inherited-field table; the backing JSON is hidden and immutable through ordinary writes.
- **Operational Inventory Balance → Tag Detail:** Expiry and Inherited Certificate Fields columns.
- **Material Genealogy:** expiry, inherited fields and existing native stock/quantity history.
- **Work Order / Manufacture Stock Entry → Kanban / CFG Kanban → Finished Output Data:** read-only declaration/stock reference, including pending and posted status. Native document Read plus permission-filtered Output Declaration Read remain required. This button does not grant terminal users ERP access.

## Ownership and safeguards

| Existing record | Implemented field / purpose |
| --- | --- |
| `CFG Kanban Operation Progress` | `material_consumption_json`: original immutable exact draw plan, selected values and proof references |
| Same Progress | `material_consumption_corrections_json`: authorized correction history, preserving the original snapshot |
| `CFG Kanban Output Declaration` | `output_certificate_data_json`: exact accepted quantity, original/corrected Progress hash, mapping revision, typed fields and source proofs |
| `CFG Kanban Material Trace Line` | Existing `output_declaration` binds every adopted finished declaration to its native output row |
| `CFG Kanban Handling Unit` | `expiry_date` and immutable `inherited_certificate_data_json`: per-stock-identity projection, including received-increment references |

The evidence reuses the existing Output Declaration rather than introducing another stock transaction or parallel inventory ledger. Several declarations can partition one Progress's good quantity. Each references the same original consumed-source plan; **do not sum repeated source-proof quantities across declarations**. Authoritative use remains the Material Draw/native input trace; authoritative output remains submitted Manufacture and its quantity ledger. Per-tag received references record the declaration's distinct output quantity.

Shared values must match within an output identity. Different expiry/other shared values require separate tags/fills even within one WO. Matching active-tag top-ups append only the newly submitted increment; they do not rewrite the original tag, expiry or stock origin. A tag with unknown/mismatched inherited shared fields cannot receive a new matching claim by assumption.

Per Report fields (including first/last printed serial) remain separate **source-report provenance**. Quantity-only scans cannot identify which printed serial interval was used. The UI labels this limit; these values are not invented finished Serial Nos or an asserted per-piece interval allocation. Exact serial-interval allocation needs a separate extension.

Splits, re-tags, quantity-bin fills and compatible merges preserve data/provenance using the existing quantity history. Same-Item Certification Repack preserves inherited manufacturing fields independently of the certificate it issues. Provisional certification checks compatible proposed fields before recording an output group, but cannot post or release stock before the original exact Manufacture settlement.

Source certificate `valid_until` remains distinct from physical printed expiry. No source certificate approval is automatically reinterpreted as a new product qualification merely because its fields were copied. FEFO uses physical tag expiry; native non-Batch ERP stock has no new per-unit expiry accounting dimension.

## Corrections and cancellation

- Cancel an incorrect pending declaration through its existing controlled action; its history remains. Resolve dependent certification claims first. Bound Draft cancellation requires the existing supervisor authority.
- Correct Material Use retains its existing authorization, reason and idempotency. For an inherited-data draw used by exactly one Progress, cancel dependent declarations first; the correction appends an audit-linked evidence revision and leaves original Progress evidence unchanged. Re-declare from that Progress afterward.
- A carried draw used by several reports cannot be redistributed automatically. The correction is refused before mutation and requires controlled production recovery with explicit per-report allocation. Do not edit JSON, tags or source dates to bypass this limit.
- Native cancellation of a new Manufacture voids only its tags/fills and declarations. Top-up cancellation removes only the added quantity and its data references, restoring the previous tag evidence. Dependent stock movements/certification must be reconciled first.
- Submitted history is never backfilled from today's Master or Item configuration. Unproven historical tags require a separately authorized recovery process.

## Permissions, migration and acceptance

If Save reports `Approved Target Field cannot be "certificate_data". It should be one of "expiry_date"`, the deployed child DocType still has the old expiry-only Select options. Deploy the save-validation correction, run the normal site migration and cache clear, then reload the Master and save the original mapping. Do not replace the intended general-data mapping with an expiry mapping. The correction also permits the existing Source Trace and approved custom Batch targets through native Select validation; context/type approval remains enforced by the Master validator. No live mapping or historical Cycle is rewritten by this metadata change.

The change uses existing DocType migration and role permissions. It adds no User Permissions, global permission hooks or direct ERP roles. Floor declarations retain operator capability, operation/workstation and Company checks; station receipt posting retains unrestricted-supervisor and native ERP permission requirements. Data activation/capture uses private server contexts; client document flags cannot authorize inherited-data writes.

The owner performs commit, deployment, migration, build, cache clear and restart per AGENTS.md. Complete [feature acceptance](TEST_FINISHED_CERTIFICATE_DATA.md) on the actual Frappe/ERPNext site. Before production acceptance, complete the separately outstanding [Package L1 gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).
