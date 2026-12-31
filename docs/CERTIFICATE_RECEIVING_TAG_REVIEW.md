# Certification receiving-tag review before Start

This change adds a read-only receiving-tag preview to the existing shared
Certification Card. It prevents the first pending top-up from hiding a Work Order
mismatch that would block a later cycle from sharing that tag.

## Operator steps

1. Scan the authorized Employee and released Certification Card.
2. Open **Start Certificate Process**, or scan `CFG:CMD:START_CERTIFICATE_PROCESS`.
3. Select the source material and quantities as usual. If the printed Item Barcode
   gate is enabled, complete that check for each source lot first.
4. Scan **Certificate: Scan Output Tag Next** (`CFG:CMD:CERTIFICATE_OUTPUT_TAG`),
   then the intended receiving Stock Tag. Camera Scan Receiving Tag is also
   available. This scan creates no claim, reservation or ERP posting.
5. Review **Receiving Tag** before Start:
   - A new eligible unused tag or a verified same-Work-Order active tag follows
     the normal checks.
   - A different Work Order shows the tag, existing quantity, existing Work Order
     and incoming Work Order, even if the expiry dates match.
   - **1. Use Separate Tag** is the first choice. Scan `CFG:SELECT:1`, then
     `CFG:CMD:CONFIRM`. The selected source rows and quantities remain. Scan the
     replacement receiving tag; you do not need to enter the material again.
   - **2. Continue With Standalone Top-Up** appears only when a standalone claim
     is still available under the existing merge policy. Scan `CFG:SELECT:2`, then
     Confirm to explicitly accept that limitation. Later incompatible cycles
     still cannot join that tag's pending claim.
   - If a single original Work Order cannot be verified for both sides, use a
     separate tag. There is no standalone override for unverified genealogy.
6. Scan Confirm to Start after the receiving-tag choice is ready. The normal
   Start action now creates the actual input claims/reservations.
7. Report physical progress as usual. The intended receiving tag is prefilled;
   scanning another tag repeats the review. The server rechecks the destination
   under its canonical tag/HUT locks before creating the output claim.
8. Finish Physical Certification and settle ERP stock using the existing policy.
   Nothing in this warning releases pending output or bypasses Manufacture,
   Repack, certificate, Batch, expiry, quantity or authorization checks.

You may click the same choices. Cancel (`CFG:CMD:CANCEL`) remains available while
reviewing or replacing a tag and restores the panel scanner focus. A cancelled
preview does not create a certification output claim. Once a posting request is
in flight, keep its existing acknowledgement/retry workflow.

## Reported example

Selected source: `MESH_CONTAINER_3` → `OUT-2026-00012` → `MFG-WO-07218`.
Receiving tag: `103-26`, already containing 60 units from `MFG-WO-07217`.

The first pre-start scan now warns:

> Tag 103-26 already holds 60 Nos from Work Order MFG-WO-07217. This run uses
> stock from MFG-WO-07218. Later cycles from this Work Order cannot join a pending
> top-up on this tag. Scan a separate receiving tag if you plan to add output from
> more cycles.

Use a separate receiving tag when several certification cycles will add the
07218 material. Keep the physical output separate. A standalone acknowledgement
does not authorize a later incompatible pool join.

This feature does not rewrite claims already recorded on cycles
`KCY-2026-00277` / `KCY-2026-00278`. Inspect their current status and use existing
controlled cancellation/settlement where needed; do not re-report their physical
work or delete their history.

## Server contract and audit

- Read-only API:
  `cfg_kanban.services.certificate_output_preview.preview_certificate_destination`.
  Arguments: `cycle_name`, `scan_value`, optional selected `sources` while Ready,
  and the authenticated `operator_session_token`.
- Ready previews resolve the actual selected declarations/HUTs. In-progress
  previews use the Run's retained input claims. A blank Certificate Cycle
  `work_order` is not used to infer the source.
- Work Orders are resolved through the existing
  `certificate_output_pool._claim_orders()` and `_source_orders()` genealogy.
  An editable HUT Work Order hint alone is insufficient. Local receiving scope
  is checked before genealogy; foreign Work Order IDs are not disclosed.
- Preview creates no pending output, source reservation, certificate issuance or
  ERP command/document. Looking up the result Certificate Set uses `create=False`.
- `CFG Process Certificate Run.output_destination_json` stores the accepted
  pre-start receiving intent and actor/session evidence. New shared Runs require
  this pre-start review. Already released Runs preserve their previous Start
  retry contract and receive the claim-time review.
- `CFG Certificate Output.destination_acknowledgement_json` stores the accepted
  review at the actual output claim. These system-maintained fields cannot be
  edited through ordinary document saves.
- The review fingerprint binds the Run, selected exact sources/quantities,
  receiving identity, current quantity and genealogy. Source reservation counters
  changed by Start itself do not invalidate the source genealogy acknowledgement.
- A changed tag, source or destination genealogy invalidates the old choice.
  Progress rejects a stale acknowledgement before inserting its output claim;
  the dialog shows a fresh review before another attempt is accepted.
- Unchanged later micro-lots reuse the stored explicit acknowledgement. The
  Run's own new pending group does not count as a competing claim. Unrelated
  reservation/use counters on historical source ancestors do not change the
  physical genealogy acknowledgement.
- Receiving-HUT lookups on Output Declarations and incoming Quantity Ledger rows
  declare search indexes. The normal migration creates these indexes; no stock
  balance or genealogy row is rewritten.
- Claim-time contribution queries use current reads, with non-waiting locks so a
  competing settlement cannot hold the scanner behind its contribution rows.
  Busy genealogy rejects the attempt and requires a fresh review; it is not
  classified as unknown history and never permits skipping locked rows.
  [MariaDB SELECT locking syntax](https://mariadb.com/docs/server/reference/sql-statements/data-manipulation/selecting-data/select).
- An existing claim by another cycle still goes through all original pool joining
  and finish-evidence checks. This feature never turns a standalone top-up into a
  shared cross-Work-Order tag.
- Existing pending-progress browser intents retry the same immutable request and
  event token. No operator credentials are added to saved browser progress.
- No new role, Permission Bridge bypass, automation policy or scanner command is
  introduced. The existing output-tag command, numbered choices, Confirm, Cancel
  and focus restoration are reused.

## Local validation result

Checked against repository base `1da9618` (Add Back-to-Back Order to Make), with
this receiving-tag change applied locally:

| Validation | Result |
| --- | --- |
| Related offline backend suite, 19 modules | 436 passed; one unchanged baseline fixture excluded after reproducing its failure separately |
| Node dialog/scanner suites | 64 runner tests passed, including existing retry, barcode, data, close-feedback and settlement-browser checks |
| Real Chrome, headless 1920×1080 with kiosk flags | Five keyboard-wedge scenarios passed; Enter/Tab, separate replacement, explicit standalone, barcode coexistence, changed genealogy, progress and Cancel/focus |
| Python/JS/JSON syntax and controlled-field metadata | Passed |
| Diff whitespace check | Passed |
| Native ERPNext/MariaDB transactions and physical scanner on dev | Not run from this Mac checkout; record site evidence in the worksheet below |

The Chrome runner uses the actual production dialog/scanner/controller and the
existing DOM test adapter with synthetic ERP responses. It is not a native
Frappe/ERPNext controller or physical-scanner acceptance result.

Two broader legacy fixture failures remain outside this change. Their test and
application inputs were checked unchanged against HEAD:

- `test_stock_certificate_view.StockCertificateViewTests.test_existing_logistics_lookup_adds_the_projection_for_stock_bin_and_pending_qr`:
  its Frappe stub cannot import `frappe.model` through the existing Genealogy access
  module. This also fails in an isolated invocation.
- `test_finished_certificate_ui.cjs`: an older output-declaration adapter expects
  “exact Production Progress”; the existing controller instead requests an exact
  tranche plan. No output-declaration implementation or fixture was changed here.

Run the receiving-tag checks from the repository root:

```bash
python3 -B -m unittest cfg_kanban.tests.test_certificate_receiving_tag
node --test cfg_kanban/tests/test_certificate_receiving_tag_ui.cjs
node cfg_kanban/tests/run_certificate_receiving_tag_browser.mjs
```

The Chrome runner needs Node 22+ and local Google Chrome; `CFG_CHROME` can point
to another installed Chrome binary. These are test dependencies, not new app
runtime dependencies. Apply the normal app migration/build before native testing
so both controlled JSON fields and the controller asset are available. This
change does not run those server commands or change any live records.

## Development acceptance worksheet

Use a development fixture equivalent to the reported history; do not alter the
live production documents solely for a test.

| Check | Expected | Actual dev evidence |
| --- | --- | --- |
| First 07218 pending top-up into active 103-26/07217 | Warning before Start; names both WOs and 60 Nos, including matching expiry | |
| Preview and Cancel | No new input/output claim, reservation ledger or Stock Entry | |
| Use Separate Tag, replacement scan, Confirm | Same source rows/quantities; only replacement selected; no original-tag claim | |
| Standalone explicitly selected where permitted | First claim accepted; unchanged Batch/certificate/expiry/settlement gates | |
| Later incompatible cycle | Existing pool rules reject joining; separate tag available | |
| Verified same-WO active tag | No Work Order warning; normal checks remain | |
| Empty, mixed or inconsistent genealogy | Shared use unverified; separate-tag choice only | |
| Destination changed after acknowledgement | Old acknowledgement rejected; new receiving review shown | |
| Stock genealogy changed after preview | Updated facts/choice required before output claim | |
| Printed Item Barcode gate on/off | Existing source verification and quantity controls preserved | |
| Lost progress response / repeated confirmation | Same event retry; one claim and one increment | |
| Kiosk/full-screen, scanner only | Source → quantity → output-tag command → tag → Select → Confirm → replacement/standalone → Confirm → progress → Cancel; correct focus throughout | |

Offline automated server and scanner regressions accompany this change. Record
the deployed revision, native ERPNext/Frappe versions and real kiosk results here
before marking the native acceptance rows passed.
