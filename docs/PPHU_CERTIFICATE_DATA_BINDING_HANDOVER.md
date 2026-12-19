# CFG Kanban PPHU — Certificate Data Binding and Dynamic QR Input

**Revision:** 1.0  
**Date:** 19 December 2026  
**Status:** Development handover. Implementation and live acceptance are pending.  
**Baseline inspected:** CFG Kanban revision `74a415a`, User Manual V2.81 (17 December 2026), ERPNext/Frappe v15.  
**Recipient:** Main CFG Kanban development chat.

## 1. Development request

Implement a configurable certificate data capture and field-binding facility for PPHU, beginning with date printing on packaging materials consumed in manufacturing.

The operator must be able to scan a single QR code containing a printed expiry date and a serial boundary. The certificate process must retain those values with the certified quantity. The production Kanban Master must be able to specify which certified input fields are inherited by which fields on the subsequent manufacture transaction or its finished Batch. The approach must accommodate multiple mappings and further applications without requiring a new scanner parser for each field.

The user has agreed that a repeated `CMD:` marker can delimit individual values without an additional separator. Support the compact format as the preferred format and accept the optional `&&` delimiter as previously discussed.

The task belongs to the main development chat. This handover contains the requested design, existing implementation references, proposed package boundaries, and acceptance criteria. The separate Visual Operator Guide project continues independently.

## 2. Current system and foundations to reuse

The following capabilities already exist in the inspected code.

| Existing capability | Implementation reference |
|---|---|
| No-BOM same-Item Certificate Process, including single completion and incremental production | `cfg_kanban/services/certificate_process.py`, `CFG Process Certificate Run`, `CFG Certificate Process Progress` |
| Consolidated Repack, shared inputs and output-group identities | `cfg_kanban/services/certificate_inputs.py`, `CFG Certificate Input`, `CFG Certificate Output` |
| Approved certificate revisions, immutable certificate sets and input/output certificate rules | `CFG Process Certificate Type`, `CFG Process Certificate Set`, `CFG Process Certificate`, `CFG Kanban Master` |
| Printed expiry and printed first/last serial evidence | `cfg_kanban/services/certificate_output_evidence.py` |
| Optional copy of one proven printed expiry to the finished Batch during manufacture | `cfg_kanban/services/manufacture_expiry.py`, `production_material_flow.prepare_manufacture_receipt`, `erp_gateway._resolve_manufacture_batch` |
| Manufacturing submission revalidation | `erp_feedback.py` calls `validate_manufacture_printed_expiry` |
| High-frequency material runs, actual component draws, output boundaries and PPHU production events | `cfg_kanban/services/operation_material_runs.py`, `pphu_events.py`, `material_rotation.py` |
| Certificate and production receipt scanner dialogs | `cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js`, `handle_certificate_dialog_scan` and the existing Material Run/receipt handlers |
| Selectable scanner command printing and operator Help | Existing catalogue in `cfg_kanban/api/operator.py` and Production Operator Panel |

The current printed-expiry workflow is optional at manufacture receipt. It requires proven consumed material evidence, a Batch-controlled finished Item, one matching printed expiry and an explicit Finished Batch selection. Existing Batch dates are checked for equality. The current routine rejects mixed dates and rechecks evidence when the Draft is submitted. The new configurable binding should extend this behaviour and provide an automatic, Master-defined option.

Existing mechanisms and documented contract are described in [PPHU_HANDOVER_SPEC.md](PPHU_HANDOVER_SPEC.md), [PROCESS_CERTIFICATE_ARCHITECTURE.md](PROCESS_CERTIFICATE_ARCHITECTURE.md), [OPERATION_MATERIAL_RUNS.md](OPERATION_MATERIAL_RUNS.md), and [USER_MANUAL.md](USER_MANUAL.md) under “Printed expiry, Process Card cycles and optional finished Batch date”.

Implementation should recheck the current development branch for any newer changes before starting.

## 3. Intended configuration model

### 3.1 Certificate data definitions

Extend the approved/revisioned Process Certificate Type with a child table of typed capture fields. The following labels are suggested design names. Adapt to existing DocType conventions after checking the current source.

| Setting | Purpose |
|---|---|
| Field key | Stable identifier, such as `printed_expiry`, independent of its display label |
| Label | Operator-facing name |
| Data type | Date, Data/text, Integer, Float, Check, Select, or explicitly supported Link |
| Required | Value required before confirming the applicable capture |
| Capture stage | Certificate progress/output group, run-level capture where appropriate, or another explicitly supported stage |
| Scan identifier | Administrator-defined identifier within the reserved `CMD:<IDENTIFIER>:` syntax |
| Input format | For example ISO date, explicitly configured date format, text or numeric precision |
| Validation | Length, permitted options, min/max, or compatible fixed format, appropriate to the data type |
| Default source | Optional permitted Item or other contextual field, or explicit default |
| Display order | Operator field order and review presentation |

For the first implementation, support Date, Data, Integer and Float, and the existing printed-expiry and serial-boundary semantics. Extend other types only where their validation and intended use are implemented. A date may be normalised to `YYYY-MM-DD`; a serial must remain Data so that leading zeroes survive.

Example configuration for the Date Printing certificate.

| Field key | Label | Type | Required | Scan prefix |
|---|---|---|---|---|
| `printed_expiry` | Printed Expiry Date | Date | Yes | `CMD:DATE:` |
| `first_output_serial` | First Printed Serial | Data | Yes | `CMD:BOUNDARY:` |
| `last_output_serial` | Last Printed Serial | Data | Optional | `CMD:END:` |
| `printing_lot` | Printing Lot | Data | Optional | `CMD:LOT:` |

The identifier is configured by an administrator and is independent of the field key and label. Renaming a label or prefix must leave existing historical values intelligible. The same reusable certificate type can be used by multiple applicable Items and Masters.

Certificate definitions and the scanner bindings should use the existing approval/revision conventions. Snapshot the released schema, validation, prefixes, and applicable bindings at Cycle/Run release or the existing appropriate immutable release boundary. An active or historical run continues under its original revision even if the administrator changes configuration later.

### 3.2 Production Kanban Master — Certificate Data Binding

Provide a table on the production Master that specifies how data on an eligible certified input becomes data on the manufactured output. The source field selector should depend on the selected certificate definition. The target selector should depend on an approved target context and actual ERPNext DocType metadata, filtered by compatible field type and eligibility.

| Proposed column | Purpose |
|---|---|
| Input Item | BOM component or explicitly eligible material source |
| Operation (optional) | Restrict the binding to an actual applicable operation |
| Certificate type/revision | Specify which approved input certification supplies the field |
| Certificate field | Select a field from the source definition |
| Target context | Finished Batch, Manufacture output row, or another explicitly supported output context |
| Target field | Select a supported native/custom field on that context |
| Binding mode | Automatic or Operator Verification |
| Required binding | Block preparation/submission when valid applicable evidence is absent |
| Multiple source policy | Initial default is Require Matching Values |
| Sequence/active | Stable display order and explicit enablement |

The earlier discussion described Automatic, Operator Verification and Mandatory as modes. Model Mandatory as a separate required-binding control so automatic population can also be mandatory. This is recommended for PPHU expiry.

Illustrative mapping for a finished product using printed `PLS_ABC` packaging.

| Input | Certificate field | Target | Mode | Required |
|---|---|---|---|---|
| PLS_ABC | Printed Expiry Date | `Batch.expiry_date` of finished Item | Automatic | Yes |
| PLS_ABC | Printing Lot | Approved custom field on finished Batch, if configured | Automatic | Optional |
| PLS_ABC | First Printed Serial | Printing-source evidence on production trace | Automatic | Yes where required by trace policy |

The Batch custom field in this example is illustrative. Validate that it exists and represents the intended lot-level value. A first printed serial belongs to the packaging-source trace, while the first affected finished output serial belongs to the production boundary event. Preserve both identities and their relationship.

ERPNext records the actual lot expiry on `Batch.expiry_date`; the Item's shelf-life setting is a policy applicable to batches. Let configuration use a relevant Item field as a permitted read-only default or source when practical. Apply actual production values to the corresponding transactional/lot record. See the [ERPNext Batch documentation](https://docs.frappe.io/erpnext/batch).

### 3.3 Scope and permissions for field selection

Build a small supported-target registry that allows dynamic selection of compatible, approved metadata fields in an explicitly supported context. V1 target adapters should cover native finished Batch expiry, approved compatible custom output metadata fields where practical, and immutable source/boundary evidence.

The field-binding service must validate destination type, actual target identity, Item, Company, ownership context, field type, field availability, and eligibility on the server. A mapping cannot grant ERP permissions or assign structural controls such as stock quantity, conversion factor, Item identity, warehouse, document status, owner, posting date, valuation, permissions or system audit fields. Use existing ERP creation/submission paths, the existing permission model, and documented role levels. Administrators select configured fields through ordinary authorized configuration. Operator entry and scanner capture use the existing scoped operator session.

The first package should avoid new cross-app dependencies. Keep TrackQMS external references neutral under the existing platform integration contract.

## 4. Dynamic scanner data-input protocol

### 4.1 Approved format

Each field segment starts with the reserved marker `CMD:`, followed by an administrator-configured identifier, a colon, and the value. A following `CMD:` marker begins the next segment. No extra separator is necessary.

Preferred compact form:

```text
CMD:DATE:2027-06-30CMD:BOUNDARY:001234
```

Optional explicit delimiter:

```text
CMD:DATE:2027-06-30&&CMD:BOUNDARY:001234
```

Single-field and multi-field examples:

```text
CMD:BOUNDARY:001234
CMD:DATE:2027-06-30
CMD:DATE:2027-06-30CMD:BOUNDARY:001234CMD:LOT:P2512-A
```

An alternate identifier may be configured, for example `CMD:EXP:` instead of `CMD:DATE:`. The parser resolves keys from the active context's released configuration. Adding a valid identifier should require configuration rather than another hardcoded JavaScript command branch.

### 4.2 Parsing contract

Use one deterministic, reusable parsing contract for all supported contexts. Obtain the allowed key-to-field mapping from the authorized active Card/Run/dialog and validate the complete payload against it. A proposed simple V1 grammar uses an uppercase identifier beginning with a letter and containing letters, digits or underscores. Treat the uppercase `CMD:` marker and identifier spelling consistently between browser and server.

Reserve the `CMD:` marker and the optional `&&` delimiter in values under V1. Define the permitted character set and maximum payload/field lengths. Trim scanner whitespace at the permitted boundaries without removing meaningful characters from values. A colon elsewhere inside a value may be supported if unambiguous and permitted by its data type. An input that requires literal reserved syntax needs a separately specified encoding extension.

| Input condition | Required result |
|---|---|
| Valid one or many configured segments in any order | Populate every referenced field together and display the interpreted values |
| Unknown or misspelled identifier | Reject the complete scan and explain which identifier is unavailable |
| Duplicate identifier, including aliases resolving to the same field | Reject the complete scan |
| Empty, invalid, oversize or ambiguous value | Reject the complete scan |
| Malformed marker, delimiter, trailing fragment or extra unrecognised content | Reject the complete scan |
| Scan in incorrect, closed or ambiguous work context | Prompt for the correct supported context or numbered selection |
| Repeat the same valid QR before confirmation | Show the same values without adding quantity or creating additional events |
| Updated value before confirmation | Allow a visible edit using the same validation; require confirmation of the revised values |

For text values, reserve syntax and configured validation define the complete value. Avoid claiming arbitrary concatenated text can be unambiguously distinguished from accidental trailing characters. If an industrial barcode contains reserved-marker text as legitimate data, introduce an explicit supported encoding/version.

Validate all segments before applying any visible update. A failed compound read leaves every staged value at its prior state. A scan fills the form and presents a review, while the existing Confirm action records it. Use the same typed server validator for touch/keyboard entry. If browser-side preview is implemented, server-side validation remains authoritative at confirmation; avoid duplicated logic by sharing the protocol contract or parsing through a scoped preview service.

### 4.3 Compatibility with existing Kanban scanner commands

The user-defined `CMD:<IDENTIFIER>:<value>` syntax is a data payload. Keep the existing `CFG:CMD:*`, `CFG:SELECT:n`, `CFG:QTY:*`, and physical identity formats working through their original dispatchers. Recognise a compound data payload when its complete scan begins with the reserved `CMD:` marker. Reject malformed data in that context visibly instead of reinterpreting it as a Stock Tag or active Card.

Existing field-arm commands retain their compatibility path.

- `CFG:CMD:CERTIFICATE_EXPIRY`
- `CFG:CMD:CERTIFICATE_SERIAL_START`
- `CFG:CMD:CERTIFICATE_SERIAL_END`
- `CFG:CMD:MATERIAL_RUN_BOUNDARY`
- `CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY`
- `CFG:CMD:RECEIPT_STANDARD_EXPIRY`
- `CFG:CMD:RECEIPT_BATCH`

New production actions must have stable `CFG:CMD:*` codes that open the appropriate capture/review workflow. Dynamic data values are configuration-specific payloads; they do not replace those action codes. Use the same parser across certificate output, supported Material Run or Work Order capture and subsequent approved contexts. Select the exact lane with the existing numbered `CFG:SELECT:1`–`CFG:SELECT:10` flow when necessary.

## 5. Operator-facing workflow

### 5.1 Date printing (Certificate Process)

1. Scan the configured Certificate Process Card and activate/open its normal production cycle.
2. Select the physical source Stock Tag and quantity using the established single-source or shared-input workflow. Respect the existing source and certificate prerequisites.
3. Open the data-capture/progress step. The dialog displays its configured required fields and carries its own scanner focus.
4. Scan the date and boundary separately or scan the combined QR once. For the example payload, the expiry box shows 30 June 2027 and the first printed serial box shows `001234`.
5. The operator visually verifies the printed product and interpreted values, scans Confirm, and reports the appropriate good/reject quantity and output identity. The values are associated with the actual accepted output group or progress.
6. Repeat in the same card where incremental production is supported. A date change must produce a distinct compatible output group/tag. Identical compatible values may top up through the existing controlled output path.
7. Close the run according to its configured posting mode. The normal Repack workflow and ERP submission feedback determine when the stock/certificate becomes effective and available.

Data capture must be fast enough for the existing floor workflow. Do not introduce a separate compulsory manual entry screen when the values are already captured in the current progress dialog.

### 5.2 Packaging and finished production (PPHU)

1. Activate the normal Production Kanban Card.
2. During the packing operation, scan the certified packaging Stock Tag in the existing Material Run. Locate the approved data belonging to the exact consumed quantity and verify the required certificate.
3. Display the inherited printed expiry and capture the first affected finished-output serial when the configured boundary policy requires it. A combined QR may fill both configured editable fields where their meanings are appropriate. A scanned date corresponding to certified material must agree with its evidence.
4. Report progress normally. Actual used material and output-boundary events retain the certified values and source lineage.
5. At Prepare Manufacture Receipt, resolve the Master bindings using the actual output context and consumed source evidence. Automatically populate the required finished Batch expiry and any supported approved metadata.
6. Present the binding values and source evidence in the receipt review. Optional verification mode requires confirmation. Required Automatic mode cannot be bypassed by selecting standard expiry.
7. Submit the existing Manufacture Stock Entry. Revalidate evidence and apply the mapped data through the correct native Batch/transaction creation path; keep ERP and Kanban feedback idempotent.

### 5.3 Changed printing date or material source

Retain the current policy that a Process Card cycle cannot mix printed-expiry cohorts. If packaging with another expiry is introduced, display the conflicting sources and guide the operator to close/report the current compatible group before opening the next eligible cycle or output Batch.

For first delivery, reject mixed proven expiry dates for one manufactured output allocation. A later package may support multiple finished Batches within the same Work Order if actual consumption, quantity and output boundaries can be allocated unambiguously to each cohort. Merely selecting an earlier date or applying one convenient source to the entire Work Order would misrepresent physical printing.

## 6. Persistence, identity and traceability

Retain immutable structured capture evidence with the applicable Certificate Run, progress record and exact output group, including its existing canonical printing fields. Evolve the existing record structures where practical. The current `printed_expiry`, `first_output_serial` and `last_output_serial` fields and capture switches must remain usable by existing reports and callers. Implement a single validated projection/adapter for these known fields, avoiding two independently editable values for the same fact.

| Evidence | Required content |
|---|---|
| Definition | Certificate type/revision, stable field key, captured schema version and canonical data type |
| Capture | Typed value, input source, capture event/token, capture time, operator/session and applicable run/progress/output group |
| Material identity | Company, Item, UOM, Handling Unit, applicable Batch, certificate set and quantity scope |
| Manufacture binding | Master/rule revision, actual consumed source references, resolved value, target context/record, native transaction and output cohort |

For shared and consolidated input/output execution, verify that values are resolved from the exact processed output group and its progress contributions. Review `certificate_output_evidence` and its handling of inherited child tags, completed runs, submitted Repack and multiple output groups. Resolve particular groups accurately. The existence of another output in the same run cannot establish evidence for a different tag.

Maintain certificate and printing evidence through valid split, repack, reusable-bin, Logistics transfer, FEFO, consumption and genealogy paths. For tag splits where only broader printed boundaries are known, preserve provenance and the applicable source scope. Generate precise ERPNext Serial Numbers only when per-unit identities are available and native serial validation succeeds. A range start/end alone is operational trace evidence.

Check compatibility before increasing an active output tag or merging two tags. Fields designated as compatibility keys must match. Quantity changes and source lineage use the existing ledger and stock-document workflows. Additional capture and bindings preserve the same Inventory Dimension and certificate-set semantics.

Submitted records and snapshots retain the original values. Controlled cancellation, reversal and recoveries must reconcile both the existing stock/certificate state and the new evidence through existing audit paths.

## 7. ERPNext field application

Use an extensible, explicitly approved target adapter for each native target context. The first business-critical adapter handles `Batch.expiry_date`.

- Resolve from positive actual material usage and verified certificate provenance, including the relevant pending/settled source snapshots under the existing transaction boundary. Unused material, reservations alone, BOM estimates and unrelated tagged stock cannot supply the copied value.
- Ensure that the relevant certificate and proof are valid for use. Reject missing, revoked, expired or superseded evidence according to the configured certificate requirements and existing validations.
- Validate target Item, Company's production context, Batch tracking and exact output quantity cohort.
- Allow ERPNext-configured automatic Batch naming when no specific batch is entered. Adapt the existing Batch-creation path so the mapped expiry is applied and validated transactionally before the output posting becomes effective. Retain explicit batch selection where required by the Item settings. If the deployed ERP version requires an explicit compatible Batch in the first implementation, document that dependency and preserve it until a verified automatic path is completed.
- Existing Batch records can be reused when their expiry and all applicable required mapped values already agree. A mismatch requires the proper new compatible Batch or controlled recovery.
- Apply the Item's relevant shelf-life policy and existing stock-expiry checks. If the printed date conflicts with production safety/policy, stop for resolution. The ERPNext Batch date should represent the date actually printed on its goods.
- If the finished Item is not batch-controlled, allow trace-only bindings when appropriate and report a configuration error for a mandatory native Batch binding. The administrator decides whether Batch tracking belongs in the Item design.
- Persist the mapping revision and resolved evidence in the ERP command and applicable output audit. Revalidate an already prepared Draft against its original applicable rule/evidence before submitting through Kanban or an authorized ERPNext form.
- Perform native posting and certificate/tag feedback using existing permission checks, transaction rollback, locks and idempotent retries.

ERPNext remains the stock and manufacturing system of record. A scanner payload is an input to the authorized process. The transaction posts only after the normal confirmation and ERP validations are satisfied.

## 8. Scanner-first, UX and printing requirements

Follow [PRODUCTION_SCANNER_FIRST_STANDARD.md](PRODUCTION_SCANNER_FIRST_STANDARD.md), `AGENTS.md` and the PPHU handover contract.

Every new floor action must include its stable global scanner command, numbered target selection when needed, scanner-accessible quantities, Confirm/Cancel/Dismiss, scanner focus recovery, Help, and a selectable entry in the command-label catalogue.

Keep the operator in the active dialog from the first scan until completion. A background status refresh must respect active dialogs and staged fields, and an error popup must restore the correct scanner input after dismissal. Show the next required field, field acceptance and overall required-data readiness. A complete compound payload should require one read and one normal confirmation.

Extend the existing selective command-label printing facility so an authorized administrator can choose a configured data field/prefix or a set of fields and enter the intended demonstration/production values. Validate the generated payload and offer preview/copy/QR printing, with the existing custom language/label facility where applicable. Keep the generated value-bearing labels distinguishable from stable action labels. Both fixed keyboard-wedge scanners and camera scanning should use the same parser.

If the packaging printer or another system creates its own combined QR, the administrator can configure matching identifiers and formats. Supply the documented payload grammar and examples. External machine events can later use the same authenticated and validated event contract. The initial development remains focused on manual scanner and camera input.

## 9. Recommended implementation packages

Execute through the main development worktree in successive testable packages. Preserve existing behavior when the feature is unconfigured.

| Package | Scope | Completion evidence |
|---|---|---|
| PPHU-01 | Certificate data-definition table, revisioned schema and typed immutable capture, including backwards-compatible projections for printed expiry/serial fields | Existing certificate paths pass. New data persists against the correct output group. |
| PPHU-02 | Reusable dynamic scan parser, both compact and delimited syntax, shared capture UI, global action command, label generation and scanner help | Combined QR fills multiple fields atomically, validation errors recover focus, complete scanner-only certificate capture passes. |
| PPHU-03 | Production Master Certificate Data Binding table, target selector/registry, required setting, validation and release snapshots | Multiple compatible mappings resolve against known consumed source evidence and reject incompatible targets. |
| PPHU-04 | Native finished Batch expiry and approved custom target adapters, receipt preview, ERP submission revalidation and automatic naming integration | Submitted Manufacture Stock Entry has correct output Batch expiry and mapped audit evidence, with safe handling of existing Batch conflicts. |
| PPHU-05 | Relevant Material Run/work-order capture integration, cohort and trace-boundary handling, genealogy, FEFO and certificate views, regression coverage | High-frequency packing and date-change scenarios pass on the verified development site using scanner only. |

Each package that introduces an operator action includes its scanner-first delivery contract and corresponding documentation in that package. Do not defer functional scanner controls to the final package.

## 10. Acceptance test guide

### 10.1 Test fixture and setup

Use an authorized development site with the existing PPHU test fixture or a minimal equivalent. Suggested values below are demonstration data.

| Record | Test value |
|---|---|
| Packaging Item | PLS_ABC, stock-controlled, optional native Batch tracking according to intended packaging setup |
| Printing Certificate | Date Printing, approved revision, required `printed_expiry` and `first_output_serial` |
| Printing Master | Certificate Process with the existing appropriate warehouse, operation and output-tag policy |
| Finished Item | Existing PPHU finished Item with Batch tracking and compatible expiry policy |
| Production Master | BOM using PLS_ABC, mandatory Automatic binding of `printed_expiry` to finished `Batch.expiry_date` |
| Combined scan A | `CMD:DATE:2027-06-30CMD:BOUNDARY:001234` |
| Combined scan B | `CMD:DATE:2027-07-15CMD:BOUNDARY:002001` |

Use future dates valid relative to the actual test date and the Item shelf-life policy. Use available test stock, genuine assigned Cards, a normal authorized floor operator and an authorized supervisor for designated exception tests.

### 10.2 Scanner and configuration tests

| ID | Test | Expected |
|---|---|---|
| S01 | Scan compact A | Both configured values fill in one action; serial leading zeros retained |
| S02 | Scan optional `&&` version of A | Same result |
| S03 | Scan each segment separately; reverse segment order | Correct fields updated independently and required readiness correct |
| S04 | Configure another key, such as EXP | New eligible payload recognised according to the released schema |
| S05 | Unknown/misspelled identifier, duplicate, empty value, invalid date, malformed delimiter or excessive payload | Entire compound scan rejected, earlier staged values preserved, scanner remains ready |
| S06 | Scan built-in command, Stock Tag, quantity and numbered option | Existing dispatchers and physical identity checks still work |
| S07 | Scan data while another dialog/lane is active, or after session/card switch | Correct contextual refusal or safe selection, with no unintended update |
| S08 | Error popup, Cancel, touch/camera scan, repeated scan and full-screen focus | Correct focus and state; no duplicate progress/event |
| S09 | Administrator changes definition/prefix while a run is active | Active snapshot still works, newly released cycle uses its new revision |
| S10 | Generate selected dynamic field labels and compound QR; scan printed result | Exact configured values parsed; normal action-label printing remains available |

### 10.3 Certificate, mapping and ERP tests

| ID | Test | Expected |
|---|---|---|
| C01 | Run same-Item printing certificate on actual test stock using combined scan A | Accepted output has exact certified data; legacy printing fields agree |
| C02 | Report partial quantity and multiple incremental output groups; include B | Correct group-specific evidence; incompatible dates separated |
| C03 | Top up a compatible existing tag and validly split it | Quantity conserved; matching metadata and lineage retained |
| C04 | Attempt top-up/merge with incompatible required data | Controlled refusal with correct guidance |
| C05 | Review unsubmitted consolidated Repack, cancel before posting, or reject native submission | Pending evidence stays pending; no false active certificate/stock |
| C06 | Use previously certified packaging with older legacy printing data | Compatible fallback supported and explicitly identified |
| B01 | Configure multiple valid bindings and one invalid/incompatible target | Valid rules available; invalid target rejected |
| B02 | Material Run consumes certified source A, Manufacture receipt under Automatic + Required binding | Expiry prefilled; one correct native Batch expiry after submission |
| B03 | Capture finished output boundary separately and link it to printing-source boundary | Both distinct trace facts preserved |
| B04 | Use correct explicit existing Batch | Reuse succeeds only with matching values |
| B05 | Use conflicting existing Batch | Submission refused; prior Batch preserved |
| B06 | Leave Batch empty with configured automatic numbering | Correct new Batch generated and supplied expiry persisted, or explicit dependency documented if the verified native route requires selection |
| B07 | Missing date, incompatible certificate revision, revoked evidence or wrong input Item | Required binding blocks completion |
| B08 | Reserve/read a certified input but leave it unused; consume a different eligible source | Unused source does not determine finished expiry |
| B09 | Introduce second printed expiry B inside A cohort | Existing Process Card guard stops mixing and directs separate compatible output |
| B10 | Prepare Draft, change relevant source/evidence or attempt editing bound expiry, then submit through ERPNext Desk | Submission revalidation rejects inconsistent Draft |
| B11 | Retry after failed/unknown submission and concurrent confirmation | Single intended ERP transaction and evidence record; no duplicate consumption |
| B12 | Non-batch finished Item with trace-only binding vs required Batch binding | Trace-only scenario supported; incompatible native target refused |
| B13 | Complete ordinary unconfigured manufacturing and certification paths | Original workflow, stock and batching behavior preserved |
| B14 | Look up certified/finished stock, genealogy and transfer snapshots; use FEFO | Data remains connected to correct item, quantity, Batch and sources; correct eligibility |
| B15 | Attempt unauthorized capture, mapping change, field target/configuration or cross-Company source | Existing authority and source validation deny the action |

Perform relevant existing regression tests in `TEST_PPHU_MINIMAL_PRODUCTION.md`, `TEST_CERTIFICATE_PROCESS_PRINT_PLASTIC_BAG.md`, `TEST_CERTIFICATE_SHARED_INPUTS.md`, `TEST_OPERATION_MATERIAL_RUN_DRAWS.md`, `TEST_OPERATION_MATERIAL_RUN_SETTLEMENT.md`, `TEST_MATERIAL_RUN_FEFO_INVENTORY.md` and `TEST_CERTIFICATE_PROCESS_RECOVERY.md`.

For live acceptance, record actual deployed revision, Card/Cycle/Work Order, certificate run/group, tags, source quantity and output cohort, ERP Stock Entry, Batch ID, resolved expiry, scanner result, operator profile and any exceptions. Confirm that no intervening ERP stock posting or native inventory adjustment was introduced merely by scanning data. Acceptance of individual floor flows requires kiosk/full-screen keyboard-wedge scanner use from the initial Scanner Ready state through successful return to Scanner Ready.

## 11. Documentation and development ownership

- Use this document as the new feature brief alongside the existing PPHU handover, process certificate architecture and scanner-first standard.
- Update the canonical User Manual, scanner command list, configuration guidance and package test files with the implemented field names, exact payloads and actual supported targets.
- Preserve unrelated changes in the main development worktree. Prepare and validate implementation changes, then hand off the manual Git and server deployment commands according to `AGENTS.md`.
- Release remains subject to the existing repository pre-production acceptance requirements, including recorded Package L1 evidence where applicable.

## 12. Immediate next action for the main development chat

Review current certificate schemas, output-group records and actual scanner event entry points. Begin PPHU-01 with the configured typed capture definitions, routing the existing printed expiry and serial fields through a compatible validation mechanism. Confirm the proposed schema and actual evidence ownership before migrating any runtime records. Then proceed with the remaining packages in order, sharing the scan engine and field-binding mechanism across the relevant work contexts.

The user wants configurable capture and verified inheritance with a high-speed, single-scan routine. The first practical completion target is a packing operation that consumes certified printed packaging and automatically produces the matching ERPNext finished Batch expiry, with auditable serial boundary evidence.
