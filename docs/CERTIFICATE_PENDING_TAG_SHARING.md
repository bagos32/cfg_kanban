# Certification cycles sharing one pending output tag

Prepared against `3dd9d29` plus this increment. Code validation is recorded below;
native ERPNext, device and production acceptance remain separate. No live records
have been modified. Owner-managed commit, migration, build and deployment apply.

## Operating rule

With **CFG Kanban Master → Finish Once and Settle After Source ERP** enabled,
several compatible certification cycles can put their reported physical output
into the same pending tag. The first cycle must be physically finished before the
next cycle reports into that tag. This applies to a new tag which has not yet
activated, and to an eligible active output tag with pending additions.

Each Run keeps its own inputs, source declarations, reports, operators, typed
certificate fields, physical-finish authorization and exact Repack. A system-owned
**CFG Certificate Output Pool** coordinates the held destination. It is not a
second stock ledger, Work Order, certificate or production transaction.

The whole tag remains blocked for Kanban stock reservation, consumption and
movement until every pending increment has submitted its Repack or has been
physically reconciled through authorized cancellation. Finishing the Card does
not release any provisional stock. Posting the first increment does not make the
mixed tag available while a later increment remains pending.

## Configuration and compatibility

Use the existing shared Certification Card setup:

- `CFG Kanban Master.control_type = Certificate Process`.
- `certificate_process_input_mode = Stock and Declared Output`.
- `certificate_process_progress_mode = Consolidated Partial Progress`.
- `certificate_process_finish_once = 1`.
- Keep the existing Company, operation, Item, stock UOM, warehouses, certificate
  requirements/output rules, typed-capture schema and partial-quantity policy.
- Keep the existing native authorization, or Company-specific mirrored settlement
  bridge with `CFG Kanban Permission Bridge.allow_certificate_settlement = 1`.
  This feature grants no ERP role and adds no public write endpoint.

Enrollment requires the same original production **Work Order**, Company, Item,
stock UOM, Certification Master/operation, source/output warehouses, Batch,
resulting Certificate Set, frozen capture revision, shared inherited fields,
printed expiry and saved posting policy. Every selected source must prove one original WO. A pending source
uses its exact Output Declaration; posted sources use actual tag/production and
certificate genealogy. Unknown or mixed-WO provenance requires a separate tag; the editable HUT
`work_order` hint alone is insufficient.
If the destination already contains ERP stock, its existing contents must also
prove that original WO. A matching Item or editable tag WO label cannot hide
recorded contributions from another WO.

All configured **Shared Value** capture fields must match. **Per Report** fields,
including individual printed boundaries, may differ and stay with their own
report. A certificate type with `merge_policy = Block Merge` still forbids the
addition. Serial-controlled output requires separate exact serial tags; shared
pending pooling does not add serial staging. Existing active-stock quantity, identity, reservation, certificate
validity/coverage and native Batch gates remain in force.

A failed or recovering earlier settlement must be reviewed first. There is one
physical writer at a time; two concurrent new cycles do not both acquire a free
slot on the same tag. There is an application ceiling of 1,000 increments in one
pending pool. Settle that pool or use another physical tag at the ceiling.

## Floor procedure

1. Activate the reusable Certification Card and select the exact pending digital
   source or posted source stock. Enter only the quantity for this cycle.
2. Report the actual good/reject quantities and scan the intended output tag.
   The first report creates its ordinary output group; no stock activates yet.
3. Select **Finish Physical Certification**, or scan
   `CFG:CMD:CLOSE_CERTIFICATE_PROCESS`, then `CFG:CMD:CONFIRM`.
   The physical Card becomes Available. Keep its source/output labels in place.
4. Activate that same Card for the next cycle. Select its exact source quantity.
   Report only the new physical addition and scan the **same output tag**.
   The server checks compatibility and records a separate `Pending Top-up` group.
   There is no source-type or shared-tag selector for the operator to guess.
5. Finish that cycle in the same way. Repeat only for additional physical work.
   Do not repeat any earlier cycle's already-recorded pieces.
6. The output panel shows **Shared tag held — awaiting all certification
   increments**. Even an earlier group's `ERP Posted` state does not override it.
7. Production/office submits each exact source Manufacture through the existing
   receipt/trace workflow. A claim quantity never changes a larger declaration's
   Manufacture quantity. Closing a WO without its stock receipt is insufficient;
   a valid partial receipt can be used without closing the original WO.

Existing commands are retained: `CFG:CMD:REPORT_CERTIFICATE_PROGRESS`,
`CFG:QTY:GOOD:n`, physical output tag scan, required typed `CMD:` data,
`CFG:CMD:CONFIRM`, `CFG:CMD:CLOSE_CERTIFICATE_PROCESS` and safe
`CFG:CMD:CANCEL`. Existing scanner focus, acknowledgement and retry handling stay
in place. Scanner Help explains the shared-tag hold. No new QR command is needed.

## Ordered ERP settlement

The first output group activates a new identity, or adds to its original compatible
active tag. Later groups use that exact HUT and settle in physical increment order.
They cannot submit out of order, substitute a different source or activate the tag
a second time. If a later source posts first, its Run waits for the earlier tag
increment. Source and predecessor completion both have after-commit scheduling;
the existing five-minute sweep remains the missed-queue fallback.

| Saved `posting_mode` | Result |
| --- | --- |
| `Create Draft for Review` | Prepare the head increment's exact Draft Repack. Office submits it. Only then can the next increment prepare its own Draft. The floor operator need not return. |
| `Submit on Operator Confirmation` | The recorded finish authorizes each exact Repack preparation/submission, subject to current permissions and stock validation. |

ERP-derived tag quantity is the original stock plus each submitted increment.
Unposted physical additions never increase the HUT's stock quantity. Each Repack
consumes only its own claims and adds only its own good quantity. Existing Run
locks, progress fingerprints, unique request/ledger keys, exact Repack ownership
and native submission checks prevent retry duplication.

Every shared tag retains an expected identity/quantity snapshot captured **after**
submitted feedback marks that Run and its reports posted. A later increment must
match that projection. A manual quantity, warehouse, expiry or certificate change
is a reconciliation issue; the worker does not accept it as a new baseline.

## Exact implemented records

| Record / field | Meaning |
| --- | --- |
| `CFG Certificate Output Pool` | Read-only, system-created coordination/audit record. No manager edits to operational status. |
| `root_output` | Unique original `CFG Certificate Output`. Existing finished evidence is not rewritten on enrollment. |
| `tag_code`, `active_tag_key` | Canonical physical identity and unique live hold. |
| `work_order`, `company`, `scope_json` | Original WO/company and frozen compatibility scope. |
| `handling_unit` | Exact activated stock identity; empty until the new tag's first Repack posts. |
| `current_qty`, `current_identity_json` | ERP-derived projection of the last settled tag state, never provisional physical quantity. |
| `status` | `Held`, `Settled`, `Cancelled` or `Reconciled`. |
| `CFG Certificate Output.output_pool` | Coordination link for each later output increment. |
| `pool_sequence` | Immutable physical addition order; the original group is sequence zero. |
| `output_tag_mode = Pending Top-up` | A later independently reported cycle targeting the same held physical tag. |
| `settlement_qty_before` | ERP quantity immediately before this increment posts, retained for exact controlled reversal. |

Later groups have unique per-Run output claims; the physical pool retains one
unique destination hold. Historical canonical root claims remain valid. Enrollment
adds no fields to an older signed root output. New groups' pool/sequence are part
of their finish evidence. Existing claim/report evidence is not rebased.

Indexed current reads and the existing canonical Tag/HUT lock serialize joining,
posting and holds. In particular, the original Run uses a current unique pool
lookup even when its database snapshot predates another cycle's enrollment.
Migration adds metadata and indexes only; it never enrolls, finishes or posts an
existing Run. Internal coordination uses the already-authorized Run/company;
operator responses do not expose the pool's private scope/snapshot JSON.

## Recovery and the existing 103-24 case

Owner-supplied diagnostics found tag **103-24** pending on **PCRUN-2026-00026**,
`output_tag_mode = New Tag`, `handling_unit = None`; earlier groups 23–25 were
Cancelled. Run 27 was not found. These are historical observations, not a current
server check.

After deploying/migrating this increment:

1. Confirm the Master setting is saved as `1`. If Run 26 has no physical finish,
   finish its already-recorded work once using **Finish Physical Certification**.
2. Keep Run 26, its original source declaration and its recorded quantity. Do not
   clear its claim, activate the tag manually or repeat its reports.
3. In the next real cycle, select compatible same-WO input and report the new
   pieces to **103-24**. Its first successful report creates the coordination
   record automatically. Do not run a database repair/backfill script.
4. Review **Certificate Settlements** / `CFG:CMD:CERTIFICATE_SETTLEMENTS`
   for pending/failed Runs. Retain the saved posting mode and use normal office
   submission for review-policy Drafts.
5. Verify each exact source receipt, per-Run Repack, certificates and final tag
   balance before attempting movement.

A supervisor must reconcile later physical increments before cancelling or
reversing an earlier increment. Cancellation never implies those pieces vanished:
record the reason and return/reconcile the physical contents through the existing
controlled workflow. A posted Repack still needs the existing ERP/physical
recovery and reversal evidence. Native Repack cancellation also checks dependent
increments. Recovery preserves original stock and earlier certificate evidence;
existing downstream movement/ledger blockers can require further reconciliation.
No transactional history is deleted or directly edited by this feature.

## Continuing tag 103-25 after the Document conversion failure

Owner-supplied read-only checks for this case found:

- **PCRUN-2026-00027**: Completed / Completed, **MAT-STE-12364** Submitted; its output group is ERP Posted on **HUT-2026-00168**.
- **PCRUN-2026-00028**: Awaiting ERP Settlement / Failed, no Repack prepared, saved policy **Create Draft for Review**.
- **00029**: Queued with an older message naming 00027; tag groups **00028–00035** remain Pending in sequence 1–8.
- The retained error for 00028 is `TypeError: 'CFGCertificateOutput' object is not iterable` in `certificate_output_pool.validate_destination`.

The failure occurs when later settlement validates the already-activated destination. A locked `CFG Certificate Output` is a Frappe Document, while other callers supply dictionary query rows. Internal projections now use the Document's `as_dict()` method when available and otherwise copy the row mapping. Both destination validation and post-submit pool advancement use this conversion. The source group and its signed physical evidence are preserved.

After the owner deploys this repair:

1. Close the existing settlement dialog, refresh the page and open **Certificate Settlements** / `CFG:CMD:CERTIFICATE_SETTLEMENTS` on the original Card. Pending Settlements is the default; completed/cancelled Runs remain available in History.
2. Select **PCRUN-2026-00028**. An authorized Company/operation-scoped Supervisor with Override enters a detailed reason, for example: `Retry after repairing shared-tag Document conversion; physical work is already recorded.`
3. Select **Queue Settlement Retry**, or scan Confirm. This authorizes the existing failed increment; it does not record more physical work. Keep its exact source and output claims.
4. After the worker processes it, reopen the settlement list. Under its saved **Create Draft for Review** policy, 00028 should show **Draft Prepared** and its exact Repack number. Open that linked Stock Entry, review it and submit through the existing authorized ERP interface. The retry button alone does not submit a review-policy Repack.
5. Successful submission schedules the next physically finished increment. Continue **00029, 00030, ... 00035** in order, submitting each prepared Draft as its saved policy requires. If a later Run is already Failed, review its retained error and use its authorized retry; failed Runs are deliberately not retried automatically. Queued Runs continue through normal worker/sweep scheduling.
6. Verify every Run/group reaches Completed / ERP Posted and the pool reaches Settled. The whole tag stays blocked while any pending physical addition remains. Confirm final tag quantity equals the original stock plus each submitted increment, with each exact source consumed once.

**00027 / MAT-STE-12364 is already posted.** Preserve it. This recovery uses the existing Supervisor retry and native Repack workflow, without repeating reports, issuing a replacement tag or directly editing statuses/quantities. Reopen the list between actions: a dialog's older waiting message is a snapshot of its last worker attempt.

The regression reproduces the exact native-style TypeError before the fix. Its output Document exposes `as_dict()` and deliberately cannot be iterated as a mapping; existing dictionary-based Doc doubles could not reveal this difference. The continuation tests execute real validation, rollback, audited retry, Draft preparation, ordered submission, release and repeated feedback with explicit ERP adapters.

## Acceptance and validation

Document-conversion repair based on `6797b2e`: **320 Python checks passed**, including four new Document/query-row continuation regressions. Syntax and whitespace checks passed. Native Bench worker/submission acceptance for the 103-25 recovery remains pending; no live record was changed while preparing the repair.

Original sharing-increment offline validation: **633 Python checks passed**, including
**39 new sharing scenarios**, and **172 JavaScript checks in 11 suites passed**.
Python syntax, DocType JSON/field order, JavaScript syntax and code whitespace
checks also passed. Tests use real CFG
report/finish/worker/hold/recovery guards with explicit ERP boundaries, SQLite
execution of the new read predicates, and simulated identity/Run locks. The
provenance case uses real certificate issuance, identity snapshots and the reader
which requires completed Runs and posted reports. These do not prove native
MariaDB concurrency or ERPNext controllers.

Two unrelated pre-existing assertions were excluded, and are not counted as
passed: `test_doctype_schema.TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue`
expects an older Supervisor queue literal; `test_finished_certificate_ui.cjs`
expects the superseded single-Progress bundling prompt. They remain separate
baseline test-maintenance work. No test for this feature was excluded.

Record the deployed revision and actual evidence for each live check:

| Check | Expected result | Live result / references |
| --- | --- | --- |
| Two pending same-WO cycles, 10 + 5 | Separate Runs/reports/claims, one new tag, Card reusable after each finish | Pending |
| Original evidence | First Run's reports and finish authorization remain unchanged | Pending |
| Second source posts first | Later Run waits; no out-of-order Repack | Pending |
| Review policy | One head Draft at a time; office submission advances the queue | Pending |
| Automatic policy | Each increment posts once; floor never repeats work | Pending |
| Partial settlement | Tag stays held after 10, becomes available only after the remaining 5 settles | Pending |
| Existing base stock | Same-WO eligible base retained; only new quantities added | Pending |
| Third increment after first posts | Same exact HUT/pool; evidence retained; whole tag still held | Pending |
| Wrong WO / unknown or mixed origins | Clear rejection before the new report commits | Pending |
| Batch / revision / shared field / expiry mismatch | Rejected, no report or pool enrollment committed | Pending |
| Different per-report boundary | Allowed with separate report provenance | Pending |
| Simultaneous new writers | One report succeeds; other must wait for physical finish | Pending |
| Duplicate report/worker/native confirmation | One report, Repack and quantity movement per increment | Pending |
| Stock source / transfer / dispatch attempt during hold | Refused through direct server requests too | Pending |
| Earlier cancellation/reversal | Refused while later physical increments exist | Pending |
| Tail physical reconciliation | Cancels only that increment; earlier stock/history retained | Pending |
| Identity/quantity or rights changed | Failed/blocked with audited Supervisor follow-up, no stock fabrication | Pending |
| Fixed scanner in kiosk mode | Existing report/finish/confirm/cancel and focus work without mouse | Pending |
| Ordinary nonshared certification/production | Existing behavior preserved | Pending |

Keep the existing pre-production acceptance gate: Package L1 same-Company Transfer
is partially tested. Complete and record `docs/TEST_PACKAGE_L1_TRANSFER_KANBAN.md`
before production go-live; this feature does not close that gate.
