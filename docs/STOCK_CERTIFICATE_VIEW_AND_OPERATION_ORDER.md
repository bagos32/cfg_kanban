# Stock certificates and Production panel order

This change adds read-only certificate information to **Kanban Logistics** and
moves the existing Production operation cards nearer the top of **Kanban Operator**.
No additional setting or scanner command is required.

## Logistics: scan a Stock Tag or bin

1. Sign in to **Kanban Logistics** using the normal operator credential.
2. Scan the existing Stock Tag QR, visible code or reusable-bin QR in the normal
   scanner input. Existing scan recognition and focus behaviour apply.
3. Below the stock identity details, read **Certificate Details**. Each current
   stock identity has its own section with Item, recorded tag quantity, Batch
   where present, and certificate set.
4. Read the issued certificate name, code, revision, record ID, stored status,
   certified quantity and valid-from/until dates. **Printed Expiry** is captured
   packaging data; it is separate from certificate validity.
5. Read configured certificate fields using their saved labels, plus recent
   report quantities, timestamps and captured values. Leading zeros in printed
   boundaries are retained. Values come from the frozen schema on the actual
   Certificate Process Run, not today's edited Certificate Type or Master.
6. For a bin, inspect each **currently Loaded** stock identity separately. An
   empty/unloaded bin shows no previous fill's certificates. Inconsistent loaded
   Company/location records produce a review notice rather than borrowing data
   from another fill.
7. Rescan after certification or ERP settlement to refresh this read-only view.

**Pending ERP settlement** means recorded physical work, not issued stock. An
unused output tag may show its pending reports before HUT activation. When an
active tag has pending certification additions, the display shows the whole-tag
hold. Earlier posted quantity and pending additions remain distinct; viewing
the information neither releases the tag nor prepares/submits a Repack.

For transferred or split stock, the display may identify the exact source HUT
whose certificate was carried forward. Source report quantities and boundaries
are historical provenance. They do not claim that a child's smaller quantity
contains a particular ERP Serial Number range.

## Access and data limits

The additional projection is returned by the existing authenticated
`cfg_kanban.api.logistics.lookup_logistics_tag` response in `certificate_details`.
It adds no public secondary endpoint or write action.

The active Kanban Operator Profile and terminal Company scope still apply.
Certificate, Run, Output and Progress Read/field permissions are checked using
effective DocType metadata. Native roles remain usable. Mirrored roles must be
current, enabled, selected for the stock's Company and covered by an enabled
`CFG Kanban Permission Bridge` for that Company. Assignments limited to another
operation, workstation or responsibility do not become general stock-view access.
No ERPNext role is granted to the terminal. A missing certificate Read permission
shows a restricted-data notice instead of a generic ERP permission popup.

Only an approved product-data projection is displayed. Private finish
authorization, signatures, attachments, media URLs and Employee personal details
are excluded. No stock, certificate status, reservation or process state is changed.

The sources are actual `CFG Kanban Handling Unit`, current
`CFG Kanban Container Content`, `CFG Process Certificate`,
`CFG Process Certificate Run`, `CFG Certificate Output` and
`CFG Certificate Process Progress` records. Posted report data requires the
exact submitted Repack and its matching output identity/certificate ancestry.

For a readable screen, the projection is bounded: first 20 current stock
identities per bin, up to 1,000 issued records across them, up to 100 pending
output groups, and recent posted history (up to 80 recent certificate proofs
and 20 matching Run/output histories per stock identity, with up to 20 recent
reports per history). Pending reports are limited to the latest 20 **per output
group**, so one busy tag cannot hide another tag's reports. Limit notices direct
users to scan an individual Stock Tag or use authorized process records for full
history. This view does not replace eligibility, FEFO or posting validation.

## Production: existing operations appear first

On `/app/kanban-operator`, identify the operator and scan/activate the Production
Card as usual. The page now displays:

1. Main Card details, status, effective Work Order and existing main Card actions.
2. **Job Card Execution Lanes**, with the same operations in their existing order.
3. Existing notices, runtime information, PPHU events, material flow, ERP Stock
   Entries, process tasks, responsibility coverage and summaries.

Start Material Run, Start Operation, Report Progress, completion, correction,
crew and ownership controls retain their existing logic and permissions.
Hands-free mode, fixed-scanner commands, numbered selection, Material Run CMD
data scans, additive-number scans, Confirm/Cancel, focus restoration, dialog
guards and safe refresh are unchanged. No automatic scrolling or starting of
operations has been added. Service, Certificate Process and Workstation Queue
screens keep their existing section flow.

## Acceptance checks

Run these on the deployed site with representative test records. Record the
deployed revision, tester, date and result; local adapter tests do not replace
native ERPNext/device acceptance.

| Check | Expected result | Site result |
| --- | --- | --- |
| Scan an issued Stock Tag | Correct certificate name/revision/validity and saved fields; no permission popup | Pending |
| Scan a bin containing two certified stock identities | Separate correct data for each current identity; no cross-fill expiry/boundary borrowing | Pending |
| Unload/empty a bin, then rescan | Previous fill's certificates absent | Pending |
| Scan a pending certification tag and an active tag with a pending top-up | Pending reports visible to authorized readers; whole-tag hold clear; no extra stock release | Pending |
| Scan a transferred/split tag | Exact carried certificate provenance; parent boundaries explicitly identified as source evidence | Pending |
| Native and mirrored readers; denied Company/field/expired role | Authorized details appear, denied details withheld; stock/actions unchanged | Pending |
| Switch operators while a lookup is pending | Existing session/late-response guards prevent the old response replacing the new operator's view | Pending |
| Scan/activate main Production and Process Cards | Operation lanes directly under main details, once, in original order | Pending |
| Hands-free full-screen scanner sequence | Existing Start Material Run, source scans, short CMD boundary/expiry, repeated `+1`, Confirm, Cancel and failure recovery work with normal focus | Pending |
| Refresh during an open form | Existing dialog guard preserves the form and focus; next safe refresh keeps the new section order | Pending |
| Service, Certificate and Workstation Queue panels | Existing flow, commands and operations retained | Pending |

No deployment or transaction edits are performed by this change. Before any
production go-live recommendation, complete the repository's remaining
[Package L1 transfer acceptance gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).

## Local validation

Prepared from revision `2196a6b` on the existing
`codex/build-initial-cfgkanban-appmain` branch. Local results:

- 717 Python tests passed across certificate, captured-field inheritance,
  Material Run, production output, schema and Logistics scope suites, including
  18 new read-only certificate projection scenarios.
- 95 Node test-runner cases passed across the selected UI/scanner/session files,
  including 11 new display/order tests. The existing Material Run suite also
  reports its 59 internal pre-use scanner checks passing.
- Changed Python/JavaScript syntax passed. Comparing both entire panel sources
  with the starting revision confirms that removing only the section-order and
  inline certificate-display additions restores the original files exactly.
- The unrelated existing schema test
  `test_supervisor_action_centre_exposes_visual_approval_queue` was excluded
  from the selected Python run. Two additional older container backend suites
  still report 15 missing-`frappe` adapter errors locally; the unchanged starting
  checkout produces the same 15 errors. These suites were not reported as passed.

Native Desk permissions, the live MariaDB windowed report read, actual scanner
focus, full-screen operation and the site acceptance rows above remain pending.
