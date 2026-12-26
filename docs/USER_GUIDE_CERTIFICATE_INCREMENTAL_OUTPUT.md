# Incremental Certificate Output — Setup and Acceptance

Latest pending-source feedback increment prepared against base `735aeb8`.
Record the deployed Git revision and actual outcomes below. No live stock has
been changed and no site/device acceptance is claimed by this guide.

## Why the earlier report was rejected

The shared **Stock and Declared Output** path treated every first output scan as
an unused tag. Once an earlier Run activated the physical tag, the scanner
correctly resolved a Handling Unit rather than an unused Tag Range identity. The
unused-only check then raised “Pending output tag is no longer covered by its
Tag Family or Tag Range”. Matching the Work Order alone was not the deciding
factor. The separate stock-only Certificate path already supported compatible
active output.

## Configuration

1. Update and migrate using the owner's normal deployment procedure. Reload the
   Operator page. No new role or Tag Family workaround is required.
2. On the Certificate Master use **Certificate Material Inputs**
   (`certificate_process_input_mode`) = **Stock and Declared Output**, and
   **Consolidated Partial Progress** (`certificate_process_progress_mode`).
3. Leave **Reuse Source Tag** (`certificate_process_reuse_source_tag`) disabled.
   Top-up means a separate output identity, never a selected input tag.
4. Keep the existing certificate rules, Company, operator authorization,
   output warehouse and ERP posting policy. The existing permission checks apply.
5. Use eligible posted source stock or the exact pending declaration/mesh as
   described in [Shared Inputs](TEST_CERTIFICATE_SHARED_INPUTS.md). For a pending
   source, retain the original physical declaration/Material Run/Batch identity.

## Active output requirements

Use an **Active**, **Released**, positive-quantity **Main Stock Tag** matching the
Run's Item, Stock UOM, Company, Output Warehouse, output Batch and resulting
Certificate Set. Earlier certificate evidence must still cover its existing
quantity and be effective. A Certificate Type with **Merge Policy = Block Merge**
requires a separate output tag. No reservations, rotation isolation, virtual fill,
reusable container QR, detachable child or serial-controlled Item is accepted
as this existing output. Scan the actual main tag.

The producing Work Order does not have to be reopened. The old tag's original
origin is preserved. Each new source claim, micro-lot, Repack, ledger movement
and certificate remains independently traceable; no source substitution is made.
If the expiry differs, use a separate tag rather than relabelling the old stock.

## Test 1 — Repeat reports onto a pending tag

1. Start a Run for 10 Nos of eligible source stock. Scan a new unused tag OUT-1.
2. Report 5 Good with OUT-1. Then report another 5 Good with OUT-1 using a new
   report confirmation. Repeated reports are separate events; retrying the
   same unacknowledged request must remain one event.
3. Confirm two immutable Progress records, one Output group, and no released
   OUT-1 quantity before ERP settlement.
4. Close and submit the prepared Repack through the authorized workflow.
5. OUT-1 must now hold exactly 10 Nos, and the source must decrease by exactly
   10. Repeating the acknowledged Close/Submit must not post twice.

## Test 2 — Top up the active output from that earlier Run

1. Start a new independent Run on the same Card for another 10 Nos of compatible
   source. Leave the earlier Run and its history intact.
2. Report 5 Good onto OUT-1, then another 5 Good onto OUT-1. Both must succeed.
3. Check one new group with `output_tag_mode = Merge Existing`,
   `handling_unit = OUT-1`, `output_tag_qty_before = 10`, and a saved
   `output_identity_snapshot`. The visible code and its UUID must select this
   same group. The tag's current posted quantity must still be 10.
4. The tag now contains provisional material physically. Keep it in place.
   Attempt a reservation/dispatch/stock move: it must be denied as pending
   Certificate settlement. Do not remove material to satisfy another job.
5. Close: the Repack must consume and produce **10**, not the destination's
   eventual total 20. A Draft Repack alone must not increase the tag quantity.
6. Submit: OUT-1 must now hold **20**, with its original identity/origin retained.
   The second Run gets its own source ledger links and certificate evidence.
   Retrying submission must leave one Repack effect and 20 on the tag.
7. Use another active compatible tag and a new unused tag in one Run. Each group
   must receive only its own reported quantity; earlier stock stays intact.

## Test 3 — Pending digital source into an active output

1. On the producer declare 10 Nos against its exact valid Production Progress
   and physical mesh. ERP Manufacture must not yet be submitted.
2. Start certification against that declaration. Report two five-piece groups
   onto a compatible active output tag.
3. Close must show **Awaiting Source ERP Stock**. No submitted Repack, new issued
   certificate, extra released output quantity or false Completed status.
4. Submit the valid source Manufacture through the existing receipt workflow.
   This correction adds no partial-Manufacture bypass or new receipt screen.
5. Check Stock / Prepare Repack, then authorized Submit. Exactly the claimed
   10 binds to the original source HUT and adds to the chosen output. Remaining
   source stock and the producing WO's lifecycle remain independent.

## Pending top-up with an existing Draft Manufacture

For the new **Finish Once** workflow, use [Certificate Finish Once](CERTIFICATE_FINISH_ONCE.md):
the floor operator finishes once, reuses the Card and leaves exact-source settlement
to the background job/office policy. The manual continuation described below remains
available with the new Master setting off. Migration does not convert an existing Run.

The owner's read-only diagnostics for **MFG-WO-07214** established:

| Record | Observed state |
| --- | --- |
| PCRUN-2026-00019 / MAT-STE-12357 | Completed / ERP Posted; **5 Nos certified**, New Tag 103-21 |
| PCRUN-2026-00020 | 5 selected, 5 Good, Awaiting Source ERP Stock, no Repack |
| New output on 103-21 | Pending, Merge Existing |
| Input MESH_CONTAINER_3 / OUT-2026-00007 | Pending ERP; 5 Nos claimed, no bound ERP entry |
| OUT-2026-00007 | 75 Nos, Bound to Draft, physical container HUT-2026-00159 |
| MAT-STE-12356 | **Draft Manufacture**, MFG-WO-07214, finished quantity 75 Nos |

The earlier 25-Nos Manufacture quantity reported by the owner is separate from
the 5 Nos certified by PCRUN-2026-00019. Do not treat the full 25 as already
certified on tag 103-21. The new 5-piece report was saved; it is awaiting the
exact original source's posted stock, not another scan of the same physical work.

1. Keep PCRUN-2026-00020 and its reported 5 unchanged. Keep the destination tag
   in place while this top-up is pending. Do not recreate either certification Run.
2. Open the existing **MAT-STE-12356** through the authorized production receipt /
   Material Trace workflow. Review its **75 Nos** of finished output, exact
   declaration/container identity, material inputs and already-settled consumption.
   Submit only when those native checks and physical facts are correct. The
   5-Nos certification claim is not a reason to edit this Draft to 5; changes to
   a claimed source require controlled reconciliation first.
3. Submitted Manufacture feedback must post OUT-2026-00007, activate its exact
   source HUT and bind/reserve the existing 5-Nos certification claim. Confirm
   its input changes from Pending ERP to Reserved and retains the same declaration.
   If feedback fails, review that error through the existing authorized workflow;
   do not force the Run to Completed or select a substitute tag.
4. Return to the same Certification Card / **PCRUN-2026-00020** and choose
   **Check Stock / Prepare Repack**, then Confirm by touch or scanner. A ready
   result names the prepared Repack. Review **5 Nos in and 5 Nos out**, not the
   whole 75 or the old destination quantity plus 5.
5. Submit that Repack through the existing authorized action. Only then should
   the new 5 be added to tag 103-21 and this Run become Completed. The prior
   5 remain separately auditable; in an unchanged fixture the tag becomes 10,
   with 70 of the newly received 75 left uncertified. Retries must not add again.

The correction changes acknowledgment only. It does not submit MAT-STE-12356,
change stock/permissions or introduce early partial Manufacture. After Record,
the panel confirms **progress recorded / pending ERP consolidation**. A Close
that is still waiting shows a popup with the pending quantity and declaration,
then the same explanation remains on the panel. Missing/uncertain responses
keep the dialog and recorded work; refresh the Card before further action if
its result cannot be confirmed.

## Test 4 — Reject unsafe merges and competing work

- Wrong Item/UOM/Company/warehouse/Batch/result Set, non-main/inactive/held/empty
  tag, reserved stock, incompatible expiry, expired/revoked/undercovered prior
  certificates, isolated/virtual identity and a selected source as output:
  reject before any Progress record or ERP mutation.
- Two operators on two separate Certificate Runs target the same active tag at
  the same time: exactly one Run obtains its claim. The loser gets a rejection;
  it must not silently join the first Run. Repeat with a stock-only legacy Run.
- Alter destination facts through an authorized external correction between
  progress and Close, or between Repack preparation and native submission:
  revalidation must reject stale evidence. Do not automatically rebase quantity.
- A pending new tag activated outside its owning Run must be rejected, not
  silently converted into an existing-tag merge.
- Simulate a lost report/Submit response and retry the saved request. No duplicate
  micro-lot, source consumption, certificate issuance or stock increment.

## Test 5 — Cancellation and recovery

Before ERP submission, follow the existing controlled cancellation procedure.
Physically separate/remove this Run's provisional additions before releasing the
tag for another operation. The earlier posted quantity and certificates must
remain intact and the output claim must be released.

For a settled top-up with no later stock activity, use authorized Certificate
Process Recovery plus the native ERP reversal. The recovery must return **only
this Run's increment** to its exact original sources. It must not void the
pre-existing output tag or revoke earlier Runs' certificate evidence. If stock
moved or was reserved later, downstream reconciliation is required first.

## Scanner and regression checks

Use the existing Report Certificate Progress, quantity, Output field-arm,
physical identity, Confirm and Cancel labels in Scanner Help. No new command
or special printed top-up label is needed. Test consecutive reports, a validation
error followed by correction, and retry after a lost acknowledgement in kiosk
mode. Scanner focus must recover, and no mouse/touch workaround may be required.

Stock-only Certificate Runs, separate new-tag groups, source ERP settlement,
container occupancy, native Repack validation and controlled recovery retain
regression coverage. The separate production extension now supports active-tag
top-ups through station declarations; see [Production Output Top-ups](USER_GUIDE_PRODUCTION_OUTPUT_TOPUPS.md).
Those topped-up active tags wait for Manufacture before certification. Separate
new output tags retain the early-certification workflow described here.

## Acceptance record

| Check | Outcome | Deployed revision / evidence |
| --- | --- | --- |
| Repeated pending tag, separate progress/retry | Pending live test | |
| Prior active tag 10 + 5 + 5 = 20 after submission only | Pending live test | |
| Pending source, exact Manufacture binding and delayed release | Pending live test | |
| Incompatible identity / expired evidence refusal | Pending live test | |
| Two-Run and legacy/shared concurrent claims | Pending MariaDB test | |
| Pending destination reservation/movement refusal | Pending live test | |
| Native Draft tampering / changed destination refused | Pending live test | |
| Increment-only controlled reversal | Pending live test | |
| Scanner-only success/error/retry/focus | Pending device test | |

Package L1 same-Company Transfer acceptance remains independent; this fix is not
a production go-live decision. Complete [its acceptance gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md)
before a production-mode recommendation.


## Multiple physically finished cycles sharing a pending tag

Enable the existing Finish Once setting. After each cycle is physically finished,
a later compatible same-WO cycle can scan the same pending output tag. The system
keeps separate claims/reports/Repacks and settles them in order. The whole mixed
tag remains blocked until every pending addition settles. Different WO, Batch,
certificate revision, shared fields or expiry requires a separate tag. See the
[exact setup, 103-24 transition and acceptance guide](CERTIFICATE_PENDING_TAG_SHARING.md).
