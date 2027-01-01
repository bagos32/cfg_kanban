# Start Material Run: fixed scan guidance and expanded details

Implemented locally, 31 December 2026. Native Frappe/ERPNext v15 and physical-scanner
acceptance remain pending. No live site, permissions, Work Orders, material draws or stock
were changed during development.

## Operator view

Open **Kanban Operator → Start Material Run**, or scan `CFG:CMD:START_MATERIAL_RUN`.
The popup keeps these areas visible:

- **Latest validation result**: a large symbol and short result. Green ✓ means data captured or
  source/quantity checked for final revalidation; amber ◷ means checking; red × means rejected
  or missing input. Green is not ERP stock posting or permission to start physical work.
- **Next action**: the current expected scan with its icon and Item/UOM where known. An explicitly
  selected material takes priority; normal source-first and out-of-order scans still work.
- The original **Scanner Input** and **Start Material Run** action in the popup footer.

All existing operation fields, red/green checklist, CMD capture review, quantities, source
controls, Hopper choices and full diagnostic messages remain **expanded below**. There is no
arrow, accordion or extra click to expose them. Use the ordinary scrollbar or the scanner
commands below to inspect this area. The two cues and scanner dock remain in place.

The readout uses fixed-height panels so longer messages cannot move the routine scan targets.
Long diagnostic text is shortened visually in the cue, with the complete error retained in
the expanded red checklist below. Colour is paired with symbols and text; it is not the only cue.

## Scanner-controlled scrolling

In **Scanner Command Labels**, select the **Material Run Details Scrolling** group and print
the required labels through the existing command-label workflow:

| Payload | Effect while Start Material Run is open |
|---|---|
| `CFG:CMD:SCROLL_DOWN` | Scroll expanded details down by about three quarters of their visible height |
| `CFG:CMD:SCROLL_UP` | Scroll details up by the same amount |
| `CFG:CMD:SCROLL_TOP` | Return to the beginning of details |
| `CFG:CMD:SCROLL_BOTTOM` | Go to the end of details |

These commands work from the popup scanner and the global Operator scanner route. They also
work in the foreground Production/Process **Report Progress** popup, using the same printed labels.
They only move the current supported popup's details viewport. They do not select a material, set a quantity,
disarm boundary capture, clear an error, reserve a tag, confirm a run or make an ERP request.
They are refused outside an open Material Run or Report Progress. **Next/Previous Material Choices** retain
their existing material-choice paging behaviour.

Report Progress has its own Good/Reject totals and operation-check scanner controls;
see [Report Progress operator steps](REPORT_PROGRESS_SCAN_COACH.md).

Scanner focus uses `preventScroll` and preserves the current details position. It does not
steal focus from a newer/topmost dialog or rearm an old Employee/Card context. Enter and Tab
remain valid scanner terminators. Cancel closes without recording and restores the panel scanner.

## Preserved controls and safeguards

- Configured short/full compound `CMD:` bag labels keep the same Card mapping and server parser.
- Plain numbers set the output boundary and `+number` adds under the existing identity-priority
  and boundary-arming rules. Repeated identical scans are cleared synchronously as before.
- Quantity labels, explicit material/operation selection, source-first scans, Hopper modes,
  optional fields, touch controls and camera entry retain their existing paths.
- The display derives its next cue from existing readiness and selected-input state; it does
  not add a separate approval or bypass server checks. Scan/confirmation failures remain inline,
  including their complete diagnostic text below. Captured data is retained for correction.
- Confirm still rechecks exact identity, Company, warehouse, quantities, stock, FEFO and
  certificates through the same APIs. An uncertain outcome keeps the original payload/token
  frozen; the next cue asks for the original Confirm retry. Scrolling remains read-only.
- Preparing a run on a Ready operation still requires the separate **Start Operation** action
  before physical work. No ERP receipt or stock posting is added by this layout change.

## Verification

Focused tests use actual production JavaScript functions/CSS with isolated control/ERP adapters.
They do not replace native-site or physical keyboard-wedge acceptance.

- Existing pre-use, compound CMD, receipt, recovery, quantity/column and confirmation suites pass.
- `test_material_run_coach_ui.cjs` covers exact next cues, selected/ambiguous material scope,
  source-first/quantity-first, pending quantity, Hopper modes, persistent results, original retry
  state, global scroll routing and view-only command behaviour.
- `run_material_run_coach_browser.mjs` runs Chrome kiosk/full-screen with scanner key events.
  Eight scenarios cover 1366×768, 640×900, 390×700, 320×568 and 1024×480 geometry; expanded
  details; all four scroll commands; repeated `+1`; Enter/Tab; short D/B CMD; full server errors;
  correction; source-first; armed boundary capture; explicit operation and exact retry.
- The existing number/CMD browser regression also passed its eleven scenarios, including focus
  recovery from body scans, repeated additions, explicit operation choice and frozen confirmation.
- 161 selected Python checks passed across Operator authentication, Material Run source/holds,
  routing, receipts, recovery, CMD data, pre-use context, contracts and number-label handling.

Run from the checkout with suitable local runtimes:

```bash
node --test cfg_kanban/tests/test_material_run_coach_ui.cjs cfg_kanban/tests/test_material_run_pre_use_ui.cjs cfg_kanban/tests/test_confirmation_scanner_input.cjs
node cfg_kanban/tests/run_material_run_coach_browser.mjs
node cfg_kanban/tests/run_number_qr_browser.mjs
```

### Native acceptance — pending

Record the deployed CFG revision, Frappe/ERPNext versions, screen size, browser and physical
scanner terminator before accepting the floor workflow.

| Check | Required result | Evidence |
|---|---|---|
| Normal scan-only flow | Both cues, scanner and Confirm remain visible; no manual scroll needed for routine preparation | Pending |
| Expanded details | Every original field/checklist is available by scrolling; no disclosure arrow is required | Pending |
| Scroll commands | All four printed labels move only details and retain exact material/quantity/CMD/boundary state | Pending |
| Known good workflow | Same normal/CMD, plain/additive, source-first, explicit choice, Hopper and touch/camera flows work | Pending |
| Rejection | Real source/warehouse/stock/FEFO/certificate denial stays red with full text below; no draw/use created by preview | Pending |
| Repeat and retry | Repeated scans stay separate; uncertain confirmation retains its original token/payload and posts/prepares once | Pending |
| Identity/topmost modal | Card/Employee switch or a new topmost modal cannot receive late old-dialog focus or evidence | Pending |
| Native appearance | Actual site theme, zoom and display height retain pinned cues and usable details; dark theme readable | Pending |
