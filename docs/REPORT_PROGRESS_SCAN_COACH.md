# Report Progress — Production and Process Cards

The standard **Report Progress** popup now uses the approved Start Material Run layout.
This covers Production Card execution lanes and Process Cards using the same progress form.
Certificate Progress now has the same layout through its own [scanner guidance](CERTIFICATE_PROGRESS_SCAN_COACH.md); its durable micro-lot retry and settlement rules stay separate. Service Task forms keep their existing workflow.

## Operator view

Open **Report Progress** on the selected execution, or scan `CFG:CMD:REPORT_PROGRESS` and use
the existing numbered operation selection where several lanes qualify.

- **Good / Reject totals**, **Latest validation result**, **Next action** and the original scanner
  field stay visible. Scanner refocusing does not scroll away from these areas.
- Green ✓ means an input was captured or is ready for final recheck; amber ◷ means submitting
  and validating; red × means missing/invalid input or a rejected report. Capturing a quantity
  is not the same as recording production progress.
- Quantities, notes, actual material usage, configured operation checks and full diagnostic
  messages stay **expanded below**. No arrow or disclosure click is required. Existing conditional
  visibility rules still determine which operation checks apply.
- The same `SCROLL_DOWN`, `SCROLL_UP`, `SCROLL_TOP` and `SCROLL_BOTTOM` labels move only the
  expanded details. They preserve the selected material/check, typed answers and quantities.

The existing printed **Material Run Details Scrolling** labels work in Report Progress too.
Their payloads have not changed. Scrolling does not record use, confirm the report or make an
ERP request. Only the current foreground popup accepts its scans.

## Quantity and material scans

| Payload | Behaviour retained |
|---|---|
| `CFG:QTY:GOOD:50` | Set this report's Good quantity to 50 |
| `CFG:QTY:GOOD:+1` | Add one Good unit; repeated scans remain separate |
| `CFG:QTY:REJECT:+1` | Add one Reject unit only when the operator may report rejects |
| `CFG:QTY:GOOD:-1` | Subtract one from the entered Good quantity, with the existing zero floor |
| `CFG:SELECT:1` through `CFG:SELECT:10` | Explicit material selection in the normal/material view |
| `CFG:QTY:MATERIAL:5` / `CFG:QTY:MATERIAL:+2` | Set/add usage for the exact selected material in its stock UOM |
| `CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS` | Page the active numbered choice list |
| `CFG:CMD:CONFIRM` / `CFG:CMD:CANCEL` | Submit through the existing progress API / leave the popup |

Actual material quantity **0** keeps the existing BOM-based use behaviour. Unselected material
rows are not guessed. Positive actual quantities are sent under their original exact rule IDs.
Yield approval, Material Run, Hopper, source certificate, crew, Company and ERP checks still run
on the server. The layout does not post an ERP Stock Entry or complete an operation by itself.

## Operation checks without touching the screen

Print the new **Report Progress Operation Checks** group in **Scanner Command Labels**:

| Payload | Action |
|---|---|
| `CFG:CMD:PROGRESS_CHECKS` | Show a numbered list of currently visible, editable operation checks |
| `CFG:CMD:PROGRESS_MATERIALS` | Return to actual material selection |
| `CFG:CMD:PROGRESS_YES` | Set the explicitly selected checkbox to Yes |
| `CFG:CMD:PROGRESS_NO` | Set that checkbox to No; this does not approve a required positive check |

1. Scan **PROGRESS_CHECKS**, then the numbered **Select** label for the check.
2. Scan its value. Data/Text accept a value label; Int/Float require a finite number. Date accepts
   `YYYY-MM-DD`; Datetime accepts `YYYY-MM-DD HH:MM[:SS]`.
3. For a checkbox, scan Yes/No or select displayed choice 1/2. For a Select field, use its displayed
   numbered value choices. Next/Previous Material Choices page this list when it has more than ten.
4. After capturing the answer, the next-action cue returns to outstanding requirements or Confirm.
   To edit another field, scan **PROGRESS_CHECKS** again. Hidden/read-only fields cannot be selected.

Check selection and capture do not submit the report. Configured required/minimum/maximum and
conditional rules remain in force, with the existing server validation as final authority. A
required checkbox answered No remains incomplete and visibly needs correction. Help and other
global commands are forwarded as commands, not saved as field values.

## Submission, errors and cancellation

Confirm sends the same execution, Good/Reject quantities, positive material-use map, visible
dynamic values, notes and authenticated operator session to `cfg_kanban.api.operator.submit_progress`.
The existing WIP-bin auto-submit-deferred result retains its message. A successful response closes
the popup and refreshes the same Card.

A known server rejection leaves the entered report available for correction, shows a persistent
red result and keeps the full message below. Previously read-only fields remain read-only when
the form unlocks. Repeated confirmation while a submission is in flight sends one request.

If the acknowledgement is lost and the outcome is unknown, the popup does not assume the report
failed or send it again. Editing and further submission stay blocked; scrolling and Cancel remain
available. Cancel, refresh/scan the Card and check its recorded progress before reporting again.
Closing the view cannot reverse a request already sent. No automatic rollback or ERP posting is
added by this UI change.

Queued scans, opening requests and focus timers are bound to their original Employee, ERP login,
operator session, Card, Cycle and route. A changed context cannot submit/rearm the old form. A
new foreground popup receives its own scans; the background Progress form stays unchanged.

## Verification and native acceptance

- 16 focused UI cases execute the actual form, scanner, visibility and value-capture functions
  with isolated control/RPC adapters, including original permission restoration after failure.
- 13 Chrome kiosk scenarios use the actual JavaScript/CSS and synthetic ERP responses. Both Card
  types are checked at 1366×768, 640×900, 390×700, 320×568 and 1024×480. Scenarios include repeated
  quantities, all scrolling, required/conditional checks, paged material and Select choices, dates,
  full server errors, unknown acknowledgements, Help return and stale-Employee rejection.
- 106 selected Python regressions cover Operator/session contracts, dynamic-field checks, actual-use
  and yield rules, production certificate gates and production resource controls. Backend business
  methods and ERP permissions were not changed by this layout package.

The final selected UI run passed 81 registered checks (including the existing scanner suites).
The three Chrome runs passed 32 scenarios: 13 Progress, 8 existing Material Run layout and 11
existing number/CMD scenarios. These do not verify printed QR image decoding, native Bench
execution or physical scanner hardware.

Run from the checkout with suitable local runtimes:

```bash
node --test cfg_kanban/tests/test_progress_coach_ui.cjs cfg_kanban/tests/test_material_quantity_override_ui.cjs
node cfg_kanban/tests/run_progress_coach_browser.mjs
```

These are offline checks, not native Frappe or physical scanner acceptance. After the normal user-run
deployment, hard-refresh the browser. On the actual dev site, record Git/Frappe/ERPNext revisions,
Card/Execution IDs, device/zoom, scanner terminator and evidence for:

| Check | Required result | Result |
|---|---|---|
| Production / Process Cards | Both use the fixed cues/totals/scanner, with expanded details and no routine scrolling | Pending |
| Existing labels | Good/Reject increments, subtraction, material selection, BOM zero, scrolling, Confirm/Cancel work by scanner alone | Pending |
| Operator permissions | Reject restrictions and readonly/hidden checks remain enforced; no Company/ERP access is added | Pending |
| Real operation gates | Required/conditional checks and actual Material Run, source certificate, crew and yield denials stay authoritative | Pending |
| Failure and recovery | Real rejection retains inputs/full text; lost acknowledgement is checked against saved progress before another report | Pending |
| Focus / identity | Enter and Tab, Help/camera/topmost popup, Employee/Card switch and queued scans do not misroute data | Pending |
| Appearance | Actual site theme, viewport and zoom keep all fixed areas visible and details scrollable | Pending |
