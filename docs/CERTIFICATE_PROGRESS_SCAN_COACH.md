# Report Certificate Progress — fixed scanner guidance

**Scope:** the existing **Report Certificate Progress** popup for **Consolidated Partial Progress**.
This applies the approved Start Material Run layout. It does not change Start Certificate Process,
Completion, Finish Physical Certification, Card reuse, deferred settlement or the Master's posting policy.

## What the operator sees

- **Latest validation result**, **Next action**, this micro-lot's **Good / Reject totals**, the
  original **Scanner Input** and the existing confirmation button remain visible.
- Green ✓ means captured/checked for final validation. Amber ◷ means a check or report is in
  progress. Red × means a scan/review needs attention or the server rejected an attempt.
- All existing fields remain **expanded below**: quantities, receiving tag, Batch where applicable,
  expiry, serials, released custom certificate fields, receiving-tag choices, stock balances and
  complete error messages. Scroll normally or use scanner labels; there is no disclosure arrow.
- Focusing the scanner leaves the current details scroll position alone. Only the foreground
  Certificate Progress popup accepts its scans.

Green does **not** mean the certificate or inventory has been released. Exact source Manufacture,
Batch, certificate, quantity, expiry, destination and Repack checks remain authoritative on the server.
Pending certified output stays blocked until its required ERP settlement and submitted Repack.

## Use the existing scanner labels

1. Open the Card and scan **Report Certificate Progress** (`CFG:CMD:REPORT_CERTIFICATE_PROGRESS`).
2. Review the visible micro-lot totals. Existing Good/Reject labels still set or add quantity, for
   example `CFG:QTY:GOOD:5`, `CFG:QTY:GOOD:+1`, `CFG:QTY:REJECT:+1`.
3. Scan **Certificate Output Tag** (`CFG:CMD:CERTIFICATE_OUTPUT_TAG`), then the actual receiving tag.
   If a receiving-tag warning appears, scan its numbered choice and Confirm. **Use Separate Tag**
   stays choice 1. The permitted standalone choice remains explicit; incompatible claims are not joined.
4. Scan the configured compound bag QR, such as `CMD:D:20270110CMD:B:003850`, only when this Run's
   released Certificate Type defines those identifiers and formats. Other revisions keep their own
   identifiers. The entire QR is validated before applying its values.
5. For individual fields, use `CFG:CMD:CERTIFICATE_DATA`, numbered `CFG:SELECT:1`–`10`, then the value.
   Next/Previous Material Choices page the certificate field list. The original Certificate Expiry,
   Batch and Serial Start/End arming commands also retain their meaning. The fixed cue names the armed field.
6. Scan Confirm to submit this micro-lot through the existing safe-progress endpoint. Cancel closes
   the popup; it does not cancel the Run or discard an unacknowledged saved request.

The existing **Material Run Details Scrolling** catalogue labels are reused; no new payloads are needed:

| Label payload | View action |
|---|---|
| `CFG:CMD:SCROLL_DOWN` | Move expanded details down |
| `CFG:CMD:SCROLL_UP` | Move expanded details up |
| `CFG:CMD:SCROLL_TOP` | Return to the first detail |
| `CFG:CMD:SCROLL_BOTTOM` | Show the final details |

Scrolling keeps the selected certificate field, receiving-tag choice, quantities, captured evidence
and retry token. It creates no claim, stock reservation, progress event or ERP posting. Scanner Help
can be opened and dismissed without losing the popup's data. Enter and Tab scanner terminators work.

## Rejection and lost acknowledgement

A **correlated rejection** unlocks corrections, keeps entered values and shows the full server message
below the fixed red result. A corrected attempt receives a new event token only after that rejection.

If acknowledgement is **unknown**, the original micro-lot stays saved and locked in this browser.
The next-action cue becomes **Retry original Confirm**. Confirm retries exactly that saved payload
and token. Cancel/reopen or refresh keeps it available; reauthentication uses the current authorized
session without storing credentials. Do not clear browser storage or report the same physical work
in another browser. An unexpected error does not unlock a new attempt.

## Validation and remaining site checks

Automated coverage uses the actual dialog/scanner/controller functions with synthetic Frappe fields
and ERP responses. The Chrome kiosk suite checks five viewport sizes, fixed geometry, repeated quantity
scans, all four scroll labels, short compound CMD capture, rejected data, receiving-tag choices,
multi-page certificate fields, correlated rejection, exact retry, Help and changed-Employee scope.
Existing certificate retry, data, input, receiving-tag and close-feedback regressions are also required.

These checks do not establish native ERPNext or physical-scanner acceptance. On the development site,
record the deployed revision and verify with a normal authorized operator in kiosk/full-screen mode:

- Open Report Certificate Progress; scan every step using only the fixed scanner, including repeated
  `+1` and an Enter/Tab terminator. Confirm that no touch or manual scrolling is needed.
- Verify the real compound bag QR and every configured mandatory field against the released schema.
- Check first mismatched receiving tag, Separate Tag/replacement, permitted standalone, and Cancel.
- Read input/output balances and full diagnostics in the expanded details using the scroll labels.
- Record one micro-lot, then verify exactly one progress record and the original pending ERP state.
- Exercise a controlled rejected attempt and a deliberately interrupted acknowledgement; prove exact
  retry without duplicate quantity, claims, certificates, tag activation or ERP Stock Entries.
- Verify the foreground Help popup and return focus. Switching Employee/Card/Run must not submit
  the prior popup. Verify source stock/settlement permissions still reject unauthorized posting.

No server data, stock balance, certificate schema or permission role is changed by this layout package.
