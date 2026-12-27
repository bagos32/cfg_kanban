# Certificate Process — printed Item Barcode before Start

Implementation: guide 2.99. Native ERPNext and physical scanner/kiosk acceptance: **pending**.

This optional gate checks the barcode printed on a pouch, pack or carton against **ERPNext Item →
Barcodes**. The existing Stock Tag or eligible single-fill production bin still identifies the
physical stock, quantity, Company, source Warehouse, Batch and certificate state. A printed Item
Barcode never selects another Item, changes a quantity/UOM, reserves stock or posts ERP stock.

## Configure the Master and physical Card

Use a setup account with **System Manager**, **Manufacturing Manager**, **Stock Manager**,
**Purchase Manager**, or **CFG Kanban System Maintenance**, subject to its existing DocType Write permissions. The built-in
Administrator is also accepted. A Kanban Supervisor profile alone does not grant setup rights.

1. Open the expected ERPNext **Item** and register its exact printed codes in **Barcodes**. Keep
   leading zeroes: `0001234567890` and `1234567890` are different identities. Use your real printed
   codes; the numbers here are examples. Several packaging barcodes may belong to the same Item.
2. Open **CFG Kanban Master** with **Control Type = Certificate Process**. In **No-BOM Certificate
   Process Runtime**, enable **Require Printed Item Barcode Before Start**
   (`certificate_process_require_item_barcode`). It defaults to **off**.
3. If several brands or print variants share that Item code, also enable **Item Code Shared by
   Brands / Print Variants** (`certificate_process_shared_item_code`). An Item-only barcode match
   cannot distinguish those variants. The classification is retained if the gate is later disabled;
   whenever the gate is enabled, that classification requires the Card allowlist.
4. Open the corresponding physical **CFG Kanban Card**. Its **Certificate Printed Item Barcode
   Rules** section contains:

   | Setting | Internal field | Use |
   |---|---|---|
   | Printed Brand / Variant | `certificate_print_variant` | Optional display label; it does not authorize a barcode. |
   | Approved Printed Item Barcodes | `certificate_item_barcode_allowlist` | One exact code per line, up to 100 distinct codes. Required for shared-Item brands/variants. Every code must belong uniquely to the Master's Item in ERPNext. |

5. Save the Card. A nonempty allowlist narrows the enabled gate even if the Master does not mark
   the Item as shared. Include all approved pouch/pack/carton codes for this Card. Another brand's
   barcode on that **same Item** must stay outside this list.
6. Release a **new** Certificate Process cycle through the normal activation/approval workflow.
   The released Run freezes the expected Item, required gate, shared-Item classification, Card
   allowlist, display brand/variant and policy hash in `item_barcode_policy_json`.

Later Master/Card edits apply to future releases. Historical Runs without a barcode-policy snapshot
retain their previous flow. Do not edit a Run snapshot or backfill a started Run. Complete or cancel
an unused cycle through its existing controlled action, then release a new cycle when new rules are
needed.

Enabling the gate without any registered Item Barcode blocks setup/release with a clear message.
A shared-Item Master without the Card allowlist cannot release work. Deleted/reassigned/ambiguous
barcode registrations are rechecked at scan and final Start; they cannot bypass a released allowlist.

### Expected Item and order scope

The expected Item is the released `CFG Process Certificate Run.item_code`, copied from its Master.
A barcode never chooses it. The current Certificate Run has **no approved order-specific packaging
requirement relationship**, so this package does not invent an order or customer packaging match.
Use dedicated Item codes where appropriate, or the explicit Card allowlist for a shared Item.
Order-specific packaging can be integrated later only through a real approved relationship.
This package does not map a finished-product barcode onto a different packaging-material Item;
a barcode registered to another Item is rejected rather than silently changing the expected Item.

ERPNext's Item Barcode child rows do not identify a separate brand for each barcode. Administrators
must correctly declare shared-Item brands and configure their allowlists; this feature cannot infer
that business distinction from several packaging codes alone.

## Operator flow using only command and identity scans

1. Identify the operator and scan the Certificate Card as usual. Activate/release it through the
   existing controls if needed.
2. Scan **Start Certificate Process**: `CFG:CMD:START_CERTIFICATE_PROCESS`. The same action remains
   available by touch. The existing dialog shows **Expected Item**, the saved Item brand/printed
   variant where configured, and the next required scan.
3. Scan the **printed ERPNext Item Barcode**. A correct match changes the prompt to the exact source
   Stock Tag/bin. An incorrect, unknown, ambiguous or disallowed-brand code shows an inline warning
   and keeps the scanner ready. No stock has been reserved.
4. Set the lot's quantity in the Run's **Stock UOM** with the existing label, for example
   `CFG:QTY:MATERIAL:10`, then scan its exact Stock Tag or eligible production bin. The source
   appears as **Item Barcode Verified** with its accepted printed code. Quantity may also be set
   after the source: quantity commands then edit the latest checked lot. If the first source scan
   exceeded its balance, entering the corrected quantity retries that already-scanned source without
   another printed-barcode scan. Quantity may be set before the first barcode, or after **Add Input**
   arms another lot. Start each further lot with its printed barcode (or arm it with Add Input first)
   so a quantity command is not mistaken for an edit to the preceding lot. The printed code itself
   never changes quantity or UOM. In the gated dialog, required-lot checks are handled inline by the
   controller and server rather than a generic missing-field popup.
5. For another source lot in the same shared-input run, repeat **printed Item Barcode → quantity →
   source**. Each new lot requires a new printed-barcode scan, including another lot of the same
   Item. Previously checked rows remain visible.
6. To edit quantity on a selected shared-input lot, scan its displayed `CFG:SELECT:1` through
   `CFG:SELECT:10`, then `CFG:QTY:MATERIAL:n` or `+n`. That same lot reuses its check. After editing,
   use **Add Scanned Material Input** (`CFG:CMD:ADD_CERTIFICATE_INPUT`) to arm another
   lot while retaining the earlier row. Repeated `+n` scans keep editing the explicitly selected lot.
   Use `CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS` for more than ten choices. To replace its
   source, select the row, scan **Scan Item Barcode** (`CFG:CMD:CERTIFICATE_ITEM_BARCODE`), then the
   fresh printed barcode and exact source. Changed Batch, source identity or current bin contents
   invalidates the affected check; its row displays **Waiting for Item Barcode**.
7. Scan **Confirm** (`CFG:CMD:CONFIRM`) once every intended lot is verified. The server checks the
   complete selection again with locked source identities **before creating any reservation**.
   One unverified or changed lot prevents the entire Start.
8. **Cancel** (`CFG:CMD:CANCEL`) closes an unstarted dialog and restores main-scanner focus.
   Accepted barcode audit events remain; no stock reservation needs release. A barcode/source
   validation in flight cannot start work after the dialog or operator context changes.

The barcode-enabled Start scanner input accepts Enter or Tab terminators. Printed Item identity labels remain separate
from Scanner Command Labels; only the **Scan Item Barcode** re-arm action is a command. There is no
editable barcode field, Item picker or **Mark Verified** button. The existing source camera control
can resolve a source after the printed barcode is checked; it cannot skip the barcode gate.

A keyboard-wedge scanner sends ordinary keystrokes. The browser cannot prove whether a value was
scanned or typed. The enforceable controls are the scanner-led sequence, current authorization,
exact server barcode resolution, immutable release rules, and source-bound evidence.

## Progress, pending material and posting

- Report subsequent micro-lots on the same confirmed source with the existing Certificate Progress
  controls. They reuse its saved start evidence; they need no repeated printed barcode.
- New progress rechecks the current physical identity of the lot it actually uses. Changed source,
  Batch or bin contents blocks new reporting with the old check; previously recorded progress and
  acknowledgement retries remain intact. Stop and use the existing authorized source/physical
  reconciliation workflow before continuing. This does not add a source-swap action to an active Run.
- The existing workflow fixes the source selection at Start. There is no new action to add a lot to
  an already-started Run. Another physical lot goes through its own permitted Start/Run and barcode
  check; output-tag sharing retains its existing compatibility rules.
- Unified **Stock and Declared Output** Runs can check identified pending production output. Its
  barcode proof binds the exact original Output Declaration; it does not activate stock. The normal
  authoritative Manufacture binding must still resolve that same declaration to its exact HUT.
- Finish Once, source-certificate prerequisites, quantity availability, Batch rules, cancellation,
  source reservation, shared-output holds, deferred settlement and Repack submission retain their
  existing controls. A barcode check never releases certified stock or closes a Work Order.
- A registered packaging UOM is recorded as informational evidence only. It never converts the
  selected stock quantity. Whole registered GS1 text can match as one identity; the feature does not
  parse GS1 application identifiers or infer their quantities/Batch/expiry.

If a Start response is lost, keep its selections and use Confirm to retry unchanged. The dialog
retains the exact original request, Start token and source-proof IDs. Material-editing scans remain
blocked while that acknowledgement is uncertain. Confirm retries the saved Start directly, including
when the server already started it and source previews are no longer permitted. A committed Start
returns its existing work and cannot create another reservation. An explicit server rejection permits
correction and revalidation. Do not report physical work again because an acknowledgement was lost.
Cancel and reload the Card to inspect its authoritative state before changing an uncertain selection.

## Server and audit details

Implementation is in `certificate_item_barcode.py`, `certificate_process.py`, `certificate_inputs.py`
and the existing operator Start dialog, using `public/js/certificate_item_barcode.js`.

| Record | Persisted information |
|---|---|
| CFG Process Certificate Run | Immutable `item_barcode_policy_json`. Single-source Starts save `item_barcode_evidence_json`. |
| CFG Certificate Input | Each unified source saves `item_barcode_evidence_json` alongside its existing claim/source snapshot. |
| CFG Kanban Event — Certificate Printed Item Barcode Scanned | Exact accepted barcode, matched Item/Item Barcode row, packaging UOM, Run, policy hash, operator, terminal, session and timestamp. No stock reservation. |
| CFG Kanban Event — Certificate Source Item Barcode Verified | The scanned event bound to the exact HUT/Output Declaration, Batch, Company/Warehouse/UOM and current container membership where applicable. |

`scan_item_barcode` issues the server audit reference. Preview binds it to one physical source;
the same scan event cannot be applied to another lot. The client sends that verification reference,
not a trusted Boolean. Start resolves it from the server, checks its Run/operator/session and
policy, re-resolves the current source and rechecks current ERP Item Barcode registration. Quantity
is deliberately excluded from the physical-lot fingerprint so a quantity edit can reuse its proof.
Audit/event/source identities are indexed by their existing names/idempotency keys; no second stock
ledger, new inventory transaction DocType or stock posting is introduced.

Scoped POST APIs:

- `cfg_kanban.services.certificate_item_barcode.scan_item_barcode`
- `cfg_kanban.services.certificate_item_barcode.preview_certificate_source` (single-source mode)
- `cfg_kanban.services.certificate_inputs.preview_certificate_input` (unified mode)
- `cfg_kanban.services.certificate_process.start_certificate_process`

The existing source resolver remains authoritative for eligible tags and single-fill production
containers. A direct API request with absent/forged/mismatched proof is rejected. Both start paths
validate the gate before stock reservation; unified Start validates **all** selected lots before
any claim/reservation. Operator Start, Company, operation/workstation and cancellation scope remain
required. This adds no TV write permission and does not require a new generic ERP Item permission
grant for the tightly scoped barcode lookup. Native ERP posting permissions are unchanged.

The Item Barcode schema was checked against the official ERPNext
[15.65.1 metadata](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/doctype/item_barcode/item_barcode.json)
and [15.93.1 metadata](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/stock/doctype/item_barcode/item_barcode.json).
The scanner uses the existing Frappe `silent` request option for expected validation errors and
renders their messages inline; support is present in the official
[Frappe 15.69.2 request implementation](https://github.com/frappe/frappe/blob/v15.69.2/frappe/public/js/frappe/request.js).
Installed-site behavior is still part of native acceptance below.

## Local verification results

- The new server suite passes **31 tests**, covering both Start paths, release snapshots, shared-Item
  allowlists, exact per-lot evidence, negative API cases, source changes, progress and retry integrity.
- The new dialog/scanner suite passes **22 tests**, including Enter/Tab termination, mismatch recovery,
  per-lot scans, quantity edits, Select/Add/Remove, cancellation, context changes and lost acknowledgements
  both before and after a committed Start.
- Related certificate, stock-claim, deferred settlement, source-data, Card approval and Material Run
  regressions pass: **539 backend tests** in the selected suites and **53 Node test-runner entries**
  across the new and existing UI suites. Existing legacy UI files contain multiple internal checks.
- One unrelated, pre-existing assertion is excluded from the backend regression selection:
  `test_doctype_schema.TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue`.
  It expects the old `cfg_kanban.api.operator.approve_signal` literal in Supervisor JavaScript that now
  uses `cfg_supervisor_signal_client`. The same failure was independently reproduced on unchanged
  baseline commit `b6de728`. No Supervisor code or existing test was changed for this package.
- Python/JavaScript syntax and JSON schema checks pass. Existing DocType fields, field ordering and
  permissions are preserved. No migration, stock transaction or server setting was applied locally.

## Development-site acceptance

Local automated checks execute actual server start/preview code and actual dialog/scanner/controller
functions with offline adapters. They do not establish native database-locking or physical scanner
acceptance. Do not manufacture duplicate Item Barcodes by disabling ERP's unique constraint just to
create an ambiguous native fixture; duplicate-return protection is covered offline.

After the owner commits/deploys, migrates, builds and reloads the panel, record the Git revision,
ERPNext/Frappe versions and result for each check on an isolated development setup:

| Check | Required result | Native result |
|---|---|---|
| Gate off; both input modes | Existing source-tag start works without a printed barcode. | Pending |
| Gate on; direct Start without proof/with forged proof | Rejected; Run Ready, source reserved quantity unchanged, no Input claims. | Pending |
| Matching printed code and tag | Start succeeds with exact selected stock quantity and saved actor/lot evidence. | Pending |
| Wrong Item, unknown code, leading-zero variant | Inline mismatch; no reservation, cursor ready for a correct scan. | Pending |
| Two allowed packaging codes | Both match their expected Item without changing Stock UOM/quantity. | Pending |
| Shared Item; allowlist missing or other print code | Release/setup blocks missing list; another same-Item print code is rejected at scan. | Pending |
| Two sources; one unverified | Nothing reserved for either source until both pass. | Pending |
| Same lot, quantity edit and further progress | Reuses the proof, preserves selected quantities and micro-lot evidence. | Pending |
| Changed Batch or reused production bin | Stale check rejected; fresh printed barcode and source required. | Pending |
| Source changes after Start | New physical reporting is blocked for that lot; earlier recorded retries return the original result. | Pending |
| Pending declared output | Exact claim recorded without ERP stock release; original Manufacture/Repack gates remain. | Pending |
| Original pending source Manufacture posts during physical work | Binding to that exact declaration's HUT retains its existing check; no substitution or fresh stock release. | Pending |
| Repeat Confirm/lost acknowledgement | Same work and reservation once; no duplicate stock or claims. | Pending |
| Operator/session switch | Earlier proof cannot start another operator's Run/session. | Pending |
| Master/Card change after release | Released rules unchanged; the next Run uses the new approved rules. | Pending |
| Full-screen/kiosk, no mouse/touch | Start, mismatch recovery, both terminators, quantity, numbered choices/pages, Confirm and Cancel work with scanner alone. | Pending |

Inspect the exact Run, Input claims and quantity-ledger reservations before/after rejected and
accepted attempts. Leave existing production records untouched. Keep all barcode audit events,
including accepted scans from a cancelled selection; never mark stock released to make a test pass.
