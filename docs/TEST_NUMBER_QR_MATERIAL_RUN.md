# Plain-number QR labels and Material Run output boundary

Feature base revision: **b0f9996**; repeat-scan correction base: **be28df5**.
Prepared 16 December 2026. This extends the existing
Production Operator scanner, command-label printer and Material Run dialog.
It creates no new transaction, permission, Card type or ERP stock movement.
Live-site and physical keyboard-wedge acceptance must be recorded separately.

## Print the labels

1. Open **Kanban Operator** (`kanban-operator`) with your normal authorized ERP
   terminal login. Open **Scanner Help (F1) → Print Command Labels**.
2. Keep **Routine Good / Material Quantity Values** for existing typed quantity
   commands. Configure **Number Input Values** separately, for example
   `0, 1, 5, 10, 50, 100`. Up to 24 distinct entries are supported, from zero
   through 1,000,000, with at most six decimal places. Use `1000`, not a grouped
   `1,000`; commas separate values. Negative values, expressions and scientific
   strings are refused. Blank omits the raw-number labels.
3. In **Plain Numbers**, select **Number 100**. Its QR content is literally `100`.
   In **Add Numbers**, select **Add +5**. Its QR content is literally `+5`.
   Select **Material Run: Scan Output Boundary Next**, **Confirm / Submit**,
   **Cancel** and any normal Material Quantity / physical identity labels needed.
4. Click **Print Selected**. Optional custom/translated titles do not change the
   QR content; the exact payload remains printed. The terminal remembers the two
   value lists, checked choices and custom titles. **Print All** remains available.
   Existing print-role checks still apply; no new role grant is needed.

## Use New Output Boundary

1. Sign in with an authorized Kanban operator. Scan the production/Process Card
   and open **Start Operation Material Run**, or scan
   `CFG:CMD:START_MATERIAL_RUN`.
2. Where multiple operations are offered, scan **CFG:SELECT:1–10** to choose the
   exact execution. A raw number is not an operation choice in this dialog.
3. For an operation configured to capture an output boundary, scan `100` into
   **Scanner Input**. **New Output Boundary** becomes `100`. Scan `+5`: it becomes
   `105`. A later `20` replaces it with `20`; it does not append digits.
   Scanner Input must empty after each scan. Repeating the same `+1` label adds
   one every time: `100` → `+1` → `+1` → `+1` becomes `103`. Use Enter or Tab as
   the scanner suffix. The repeat-scan correction requires reloading an older
   open panel after updating; it does not require reprinting the labels.
4. Addition to a blank boundary starts from zero. Numeric leading-zero padding is
   retained during addition: `00100` then `+5` becomes `00105`. Decimal arithmetic
   remains exact: `0.1` then `+0.2` becomes `0.3`. The existing 140-character
   boundary limit remains. Adding to text such as `LOT-A` is refused; scan a plain
   number first or retain the normal textual boundary without addition.
5. **Physical identities keep their normal priority.** If `100` is an existing
   physical source-tag code, an unarmed scan still resolves/validates that source.
   To deliberately enter that same code as the boundary, first scan
   `CFG:CMD:MATERIAL_RUN_BOUNDARY` or touch **Scan Output Boundary Next**, then
   scan `100`. Source/Hopper provenance never supplies the new boundary itself.
6. Raw `100` / `+5` in this dialog targets the new output boundary. It does not
   change Good, Reject, Material Quantity, a previous source boundary or an ERP
   Serial Number record. Continue using **CFG:QTY:MATERIAL:n** and
   **CFG:QTY:MATERIAL:+n** for material quantities, then the physical source tag.
7. Complete every required checklist row, then scan **CFG:CMD:CONFIRM**. Only
   confirmation opens the Material Run; the final resolved boundary is saved by
   the existing server endpoint. Preparation does not start the operation or post
   stock. Ready work still requires **Start Operation** before physical work.
8. **Cancel** exits without a new run. Success, validation errors and cancellation
   preserve scanner focus. An uncertain confirmation freezes the original
   boundary/source payload for its existing retry token; subsequent number scans
   cannot alter it until the normal reconciliation/retry flow is resolved.

An operation with **Output Boundary Requirement = None** rejects additive boundary
entry. Existing alphanumeric/physical boundary scans, numbered selection,
material draws, Company/operator/certificate/FEFO gates and confirmation
idempotency retain their server controls.

## Reuse on other pages

The printed QR payloads are general text. Other pages retain their existing scan
meaning; they are not globally turned into numeric editors. A physical numeric
identity is not universally a quantity command.

The Desk asset `public/js/number_input.js`, loaded through `app_include_js`, exposes
`window.CFGNumberInput.parse(raw)` and `.apply(current, raw)`. It has no scanner
listeners, identity queries, network requests or operational writes. A future
page can explicitly adopt that parser for its own selected field while keeping
its native validation, permissions and confirmation. Start Material Run also
loads the helper on demand if an older Desk page did not include it yet.

No external service or Python environment change is required. Use the normal
owner-run deployment workflow and reload the Operator Panel after updating.

## Acceptance record

Use an isolated test Work Order/execution with Material Run Control enabled,
boundary capture configured, one physical source and known available stock.
Use scanner Enter/Tab suffix and actual kiosk/full-screen mode.

| Check | Expected result | Live result |
| --- | --- | --- |
| QR content | Scan the printed labels into a neutral text field: exactly `100` and `+5`, without a CFG prefix. Custom title does not change payload. | Pending |
| Set/add/replace | Open the run, scan 100 → +5 → 20. Boundary is 100 → 105 → 20; Material Quantity stays unchanged. | Pending |
| Repeated same label | Scan 100 → +1 → +1 → +1. Boundary reaches 103; Scanner Input empties each time. Repeat with Tab suffix, after a pause and after a rejected scan. No old scan text reappears. | Pending |
| Empty/zero/padding/decimal | Blank +5 becomes 5; 0 sets zero; 00100 +5 becomes 00105; 0.1 +0.2 becomes 0.3. | Pending |
| Text/malformed/limit | +5 against LOT-A, malformed + input and overlong arithmetic show an error, preserve the last good boundary and restore focus. | Pending |
| Physical numeric tag | Unarmed numeric source tag resolves as material; explicit Boundary Next then the same code captures the boundary. Wrong/held/expired sources retain native rejection. | Pending |
| Multiple executions | Bare numbers cannot choose an operation. CFG:SELECT:n chooses exactly one; boundary/evidence locks retain their current behavior. | Pending |
| Confirm | No run exists from number scans alone. Complete required sources and Confirm once; saved boundary is the resolved value and operation still has its proper lifecycle state. | Pending |
| Retry/concurrency | Rapid numeric scans apply in order. An uncertain Start response keeps its original payload/token and refuses new boundary edits. Existing duplicate-Confirm tests pass. | Pending |
| Focus | Scanner Input, lost focus to body, error popup, Cancel and next Card work without a mouse/keypad beyond scanner labels. Check Enter and Tab suffixes on real hardware. | Pending |
| No-boundary / authorization | None-mode operation rejects +boundary; unauthorized operators and invalid Company/source/certificate/quantity contexts still fail server checks. | Pending |
| Printer | Select only needed labels, custom title, Print All, changed/saved value lists and delayed catalogue responses keep correct payloads. Print-role denial stays enforced. | Pending |
| Other flows | Existing Good/Reject/Material labels, numeric list choices, source/Hopper scans, scheduled tasks and other pages retain current behavior. | Pending |

Deployed revision / date / site: **Pending**. Scanner model/suffix and browser:
**Pending**. Tester and recorded exceptions: **Pending**.

## Offline verification — 16 December 2026

Working revision: **b0f9996 plus this uncommitted number-QR change**.

- **187 Python tests passed**, covering label generation and permission refusal,
  operator authentication, Material Run routing/contracts/context/recovery,
  receipts, inventory balance, actual material reporting, Hopper integration and
  certificate controls.
- **70 JavaScript checks passed**: nine parser/printer checks, 48 Material Run
  pre-use checks, four recovery checks and nine receipt checks.
- **Seven isolated Chrome checks passed**, covering simulated scanner entry,
  Enter/Tab suffixes, lost-focus capture, source identity priority, explicit
  Boundary Next, confirmation, error/cancel focus and frozen retry payloads.
  Five SVG QR images generated by the existing printer decoded to the exact
  payloads `100`, `+5`, `0`, `0.5` and `+0.2`.

These results use synthetic fixtures rather than a running Frappe site. Native
ERPNext integration, physical scanner and kiosk acceptance remain **Pending** in
the table above. No site migration, build, deployment or stock posting was run.

### Repeat-scan correction

The original fixture always cleared the DOM when setting a dialog value and
missed Frappe ControlData's equal-model-value optimization. Real keyboard-wedge
input changes the visible field before the debounced model update. An attempted
`set_value("")` can therefore skip the visible reset, leaving the next label to
append to the previous scan. The shared confirmation-scanner handler now clears
the DOM synchronously before updating the model. Arithmetic, physical-identity
classification, operator authorization and the final confirmation are unchanged.

The revised model/DOM fixture reproduced the bug before the fix, and all six new
focused scanner tests initially failed. With the correction, **187 Python tests**,
**115 JavaScript checks** and **eight isolated Chrome checks** pass, including `100` then repeated
`+1`, Enter/Tab, delayed input events, error recovery, material quantity commands,
numeric physical tags and frozen confirmation payloads. The five existing QR
images still decode to their original payloads. Live-device checks remain Pending.

## Repeatable offline checks

```bash
python3 -B -m unittest cfg_kanban.tests.test_number_labels cfg_kanban.tests.test_operator_auth cfg_kanban.tests.test_material_run_scan_routing cfg_kanban.tests.test_operation_material_run_contract
node --test cfg_kanban/tests/test_confirmation_scanner_input.cjs cfg_kanban/tests/test_number_input.cjs cfg_kanban/tests/test_number_labels_ui.cjs
node cfg_kanban/tests/test_material_run_pre_use_ui.cjs
node cfg_kanban/tests/run_number_qr_browser.mjs
```

The Chrome runner needs Node 22+ and Chrome (optional `CFG_CHROME` path). It uses an
isolated local browser/profile, actual production dialog/scanner functions and a
synthetic Frappe adapter; it never contacts ERPNext. Optional
`CFG_NUMBER_QR_IMAGES=/path/to/images.json` supplies an array of `{payload,
qr_svg}` generated by the existing `get_qr_svg` helper. The runner decodes those
SVGs with the repository's existing jsQR and checks the exact raw text. Temporary
QR/test dependencies are not application changes. Offline success does not
establish native-site, stock-posting or physical-scanner acceptance.
