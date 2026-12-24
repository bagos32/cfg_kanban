# PPHU certificate data capture and manufacture inheritance

Implementation: packages PPHU-01–05, prepared from `74a415a`. Automated checks are offline; deployment and live ERPNext/scanner acceptance remain owner-managed. The separate Visual Operator Guide is unchanged.

## Ownership and supported scope

- `CFG Process Certificate Type.capture_fields` (`CFG Certificate Data Field`) defines an approved revision's Date, Data, Integer and Float values. Only **Output Report** capture is implemented. Serial boundaries remain Data. **Value Scope** defaults to Shared Value; configurable Per Report values stay distinct evidence and cannot target a lot-wide Batch field. Printed expiry is always Shared Value; first/last serials are always Per Report.
- `CFG Process Certificate Run.certificate_data_schema_json` pins the schema, identifiers, validation, literal defaults, certificate revisions and output rules when the Run is released. It is immutable. Changes require a new approved Type revision and affect new Runs.
- `CFG Certificate Process Progress.certificate_data_json` is the immutable report: typed values, schema hash, actual reporting Employee, session, terminal, time and event token. Existing quantity, source allocation and output-group links retain exact physical ownership.
- `CFG Certificate Output.certificate_data_json` pins each group's initial values. Shared values must match on every top-up; first/last serial boundaries are independent per-report evidence. The Run's scalar fields are summaries; they do not prove another group's data. Single-completion capture uses the Run itself.
- Existing `printed_expiry`, `first_output_serial` and `last_output_serial` are generated from that same validation. They are not a second editable source of facts.
- The evidence reader follows certificate split ancestry, requires a submitted Repack and completed Run, and resolves the **exact output group**, including groups other than the first HUT. Pending digital certification remains non-stock until its original Manufacture and Repack settle.
- `CFG Kanban Master.certificate_data_bindings` (`CFG Certificate Data Binding`) defines inheritance. `CFG Kanban Cycle.certificate_bindings_json` freezes enabled mappings when a new Cycle is created. Existing Cycles are not silently given new requirements.
- The existing `CFG ERP Command.request_payload.certificate_binding_result` stores resolved input evidence and Batch values. Source references, positive used quantity/UOM, source Batch/HUT, certificate set, exact Run/group/progress, Repack, capture schema and printing boundaries remain independently identifiable.

## Package coverage

| Package | Implemented |
|---|---|
| 01 | Revisioned typed definitions, immutable snapshots/reports, legacy projections, group and active-tag compatibility |
| 02 | Shared typed server validator, compound QR preview, touch/wedge/camera input, numbered field selection, QR data-label preview/printing, command catalogue/Help |
| 03 | Master mappings, allowlisted metadata targets, compatible-type validation and Cycle snapshot |
| 04 | Automatic/required resolution, Operator Verification, explicit native Batch creation/reuse, native Desk and Kanban submission revalidation |
| 05 | Actual Material Run and submitted trace inputs, frozen drawn certificate identity, separate finished-output boundary attribution, exact output-group/split evidence reused by stock identity, FEFO and transfer snapshots |

No new inventory transaction is posted by capture, QR preview or metadata binding. Manufacture and Repack retain existing permission, source-stock, quantity and cancellation gates.

## Configure a printing certificate

1. Use an authorised Manufacturing/Stock/System Manager to create a **new Draft revision** of `CFG Process Certificate Type`. Do not edit a submitted revision's definitions.
2. Under **Typed Certificate Capture → Certificate Data Fields**, add rows in display order:

| Field Key | Label | Type | Required | Scan Identifier | Date Format |
|---|---|---|---|---|---|
| `printed_expiry` | Printed Expiry Date | Date | Yes | `DATE` | ISO |
| `first_output_serial` | First Printed Serial | Data | Yes | `BOUNDARY` | — |
| `last_output_serial` | Last Printed Serial | Data | No | `END` | — |
| `printing_lot` | Printing Lot | Data | As needed | `LOT` | — |

3. Keep **Capture Stage = Output Report**. Set maximum text length (1–140), numeric minimum/maximum and Float decimal places (0–6) where relevant. Only literal defaults are supported; arbitrary Item/DocType fetching is not enabled.
4. Approve the revision using the existing Submit action. Set the Certificate Process Master's applicable output rule to **Issue** this exact revision. Duplicate keys or identifiers across issued certificate definitions are refused.
5. Legacy capture switches remain compatible. A configured legacy key takes precedence over its old switch; there is one field and one validator. Historical unsnapshotted Runs retain their old optional legacy-field path and never inherit newly required custom fields.

## Print and use data QR labels

On the approved Type, choose **Certificate Data QR Labels**. Enter one or more values, select **Validate / Preview**, inspect the interpreted values and exact copyable payload, then **Print This Label**. These are value labels, separate from stable action command labels.

Preferred compact payload:

```text
CMD:DATE:2027-06-30CMD:BOUNDARY:001234
```

Optional separator and extra data:

```text
CMD:DATE:2027-06-30&&CMD:BOUNDARY:001234&&CMD:LOT:P2512-A
```

Identifiers are administrator-configured uppercase letters/digits/underscores, starting with a letter. Keys are stable lower-case identifiers, independent of labels. Date formats supported: ISO (`YYYY-MM-DD`), YYYYMMDD and DDMMYYYY. Stored dates are ISO. Leading zeroes in Data serials are preserved.

Maximum payload is 4,096 characters; at most 24 released fields, 140 characters per value. `CMD:`, `&&` and control characters cannot occur inside values. Unknown/duplicate identifiers, invalid dates/numbers, malformed/trailing delimiters and oversized values reject the **entire** scan. Text values consume the full configured segment; arbitrary trailing text is not distinguishable from intended text without a separately specified encoding.

1. Scan the operator and Certificate Card, then start through existing source selection.
2. Open **Report Certificate Progress** or **Complete Certificate Process**.
3. Scan the compound label into **Scanner Input**, or use **Camera Scan Certificate Data**. Review all interpreted values. Scanning itself records no stock or progress.
4. Alternative: scan `CFG:CMD:CERTIFICATE_DATA`, then `CFG:SELECT:1`…`10`, then the selected field's value. **Next/Previous Material Choices** pages more fields. Touch users can choose/edit the same fields.
5. Existing expiry/serial field-arm commands still work. Good/Reject quantities, physical tags, Confirm and Cancel retain their established roles.
6. Scan Confirm once. Pending/retry reports retain their original values and event token. Repeated value scans merely replace staged values. Invalid scans preserve prior values and restore focus.

A compound `CMD:` payload is accepted in editable Certificate Progress/Completion and in the opt-in Material Run context configured on its Card. Outside these contexts it is refused; it is never treated as a Stock Tag or Card. See [Card settings for Material Run scanning](MATERIAL_RUN_COMPOUND_SCAN.md). Work/session changes during a preview prevent its result from populating another form.

## Configure finished Batch inheritance

1. Save a Production Master with its BOM/material-flow components and operations first. Use a Batch-controlled finished Item for any Finished Batch target.
2. Add **Certified Input Data Inheritance → Certificate Data Bindings**:

| Setting | Example |
|---|---|
| Enabled | Yes |
| Input Item | Actual packaging component `PLS_ABC` |
| Operation | Packing, or blank for all actual usage |
| Certificate Type Revision | Approved Date Printing revision |
| Certificate Field | `printed_expiry` |
| Target Context | Finished Batch |
| Approved Target Field | `expiry_date` |
| Binding Mode | Automatic |
| Required Binding | Yes |
| Multiple Sources | Require Matching Values |

3. For a packaging-source serial boundary, choose **Source Trace → `source_evidence`**. It stays evidence, not an ERP Serial No or manufactured output boundary.
4. Batch custom targets must already exist, start with `custom_cfg_certificate_`, have compatible Date/Data/Int/Float type, permlevel 0, be visible, custom and have no `fetch_from`. Ordinary price, quantity, item, warehouse, status and audit fields are ineligible. Server validation repeats every target check.
5. Create a **new Cycle** after saving mappings. Prior Cycles keep their original policy. A trace-only mapping also supports a non-Batch finished Item; a Finished Batch mapping on that Item is refused.
6. Consume certified packaging through actual Material Run usage or submitted native input traces. Reservations, scanned-but-unused tags and BOM estimates do not satisfy a binding. An operation-specific mapping requires actual operation attribution; an unattributed native input cannot guess it.
7. Prepare Manufacture Receipt. **Review Certified Inputs** shows resolved Batch values. `CFG:CMD:RECEIPT_VERIFY_BINDINGS` reviews and checks **I verified the certified input data** for Operator Verification mappings. Automatic mappings require no extra confirmation; Required is independent of mode.
8. Scan `CFG:CMD:RECEIPT_BATCH`, then an explicit Finished Batch ID. The normal native Batch creation path sets approved values on a new Batch, with normal ERP Create permission. An existing Batch must already match every bound value; it is never overwritten.
9. Confirm. Required Automatic bindings apply even if **Use Printed Expiry** is unchecked. The optional legacy expiry path must agree if both are selected.
10. Submit through the existing authorised material/receipt action or ERPNext Desk. Both re-resolve actual source evidence and compare the prepared command snapshot and Batch identity/values. Changed, missing, revoked, expired or mismatched evidence blocks submission.

## Material Run and cohort policy

The binding provider reads positive `CFG Kanban Operation Material Draw.used_qty` and confirmed positive input traces from submitted Manufacture/Material Consumption entries. New draws pin Company, item, UOM, HUT, Batch and certificate set inside immutable `material_rotation_evidence.certificate_source`. Later certification of the same physical tag cannot retroactively qualify earlier use. A settled draw's linked native trace provides the authoritative certificate dimension and is not counted as a separate source. Unsnapshotted older draws require a matching submitted trace; new bindings never guess a historical certificate set. Draw and Material Run IDs retain their actual operation and `output_serial_boundary`; these remain separate from printing-source boundaries.

One compatible printed expiry is allowed within an existing Process Card Cycle. The established source guard rejects a different expiry and directs the operator to finish the current cohort and start a separate compatible Cycle/Batch. Final manufacture resolution also refuses conflicting lot values across actual Work Order usage; it does not guess allocation between outputs.

Split tags inherit exact certificate ancestry, not invented per-piece serial membership. Top-ups require matching shared data and compatible existing certificates/Batch/item/UOM/Company/warehouse. Per-report serial boundaries remain separate immutable episodes. Pending-source ERP settlement, controlled Repack submission and recovery remain prerequisites to released output.

## Explicit limitations and live checks

- **Explicit Finished Batch required for mapped Batch values.** Automatic native numbering with certificate inheritance is deferred until verified against the deployed ERPNext Batch/bundle lifecycle; blank Batch cannot bypass required bindings.
- V1 has one supported capture stage, four types, literal defaults, Finished Batch metadata and Source Trace targets. Arbitrary Link/Check/Select capture, arbitrary ERP field writes, manufacture-row custom target adapters and external machine events are not enabled.
- Native inputs without operation attribution cannot satisfy operation-scoped rules. Different expiry cohorts within one Work Order are rejected where authoritative per-output allocation is unavailable; no invented allocation is introduced.
- Historical records are not rewritten. Legacy evidence fallback is explicitly marked `schema_hash=legacy`; custom required values cannot be fabricated on old tags.
- Browser/Frappe-double tests are not live scanner, DB concurrency, ERP stock/bundle, printer or permission acceptance. Follow [the acceptance guide](TEST_PPHU_CERTIFICATE_DATA_BINDING.md), using actual deployed revision and documents.
- Before production acceptance, complete the separately tracked Package L1 gate in [TEST_PACKAGE_L1_TRANSFER_KANBAN.md](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).

Certificate-bound Manufacture receipts deliberately stay Draft after preparation, including on a Submit on Operator Confirmation Master. The existing Submit Materials action then submits the exact saved command/trace/Batch after binding revalidation. This also permits native Desk submission after the same checks.


### Binding operation means the consuming production step

The binding row's optional **Consuming Production Operation** (`operation`) refers to the step on the downstream Production Master that actually consumes the certified input, such as Packing or Sealing. Select it from this Master's saved BOM operations or current Operation Profiles. Save BOM/route changes before configuring the binding. The upstream printing/certification operation does not belong in this field unless it is also a configured consuming step on this Production Master.

The dropdown is scoped to those operations, and the server rejects out-of-route values with the selected value, Master name and allowed consuming operations. A blank Operation applies the mapping across actual consuming operations; use that only when it matches the intended scope. Input Item, approved Certificate Type/field, actual consumption and Required Binding checks still apply. Existing Cycle snapshots retain their recorded operation restriction.


### Finished Stock Tag target (non-Batch output)

The existing bindings also support `Finished Stock Tag`, with exact Progress/declaration evidence and submitted Manufacture activation. Select `expiry_date` for physical FEFO expiry or `certificate_data` for any configured capture field. This does not require a Finished Batch or change the legacy Batch binding. [Configuration, immutable evidence ownership and recovery](FINISHED_CERTIFICATE_DATA.md); [acceptance](TEST_FINISHED_CERTIFICATE_DATA.md).
