# Controlled unproduced short close

Implementation base: `eb97990` (working changes; owner commit pending).
Native comparison: ERPNext **v15.93.1**. No native files are patched. The exact installed Frappe revision must be recorded during site acceptance.

This package prepares the production workflow. It does not deploy, enable the feature, repair historical records, or close any existing Work Order. In particular, `MFG-WO-07214`, `PO-JOB13061` and their Kanban records were not changed.

## What this closes

Example: the Work Order target is **100 Nos**, the final operation really produced **75 Nos**, and the missing **25 Nos were never produced**.

The supervisor records a physical count and reason. A separate approval authorizes normal Draft Job Card replanning to its recorded good quantity. Native Job Card save/submit recalculates its material requirements and process loss. The operator then uses the existing material settlement and Manufacture workflow for the exact 75 good units. Only after stock and all existing closure gates are satisfied can the supervisor finalize.

Final facts:

| Record | Result |
|---|---|
| Work Order `qty` | **100**, unchanged |
| Job Card original target | 100, retained in immutable review snapshot |
| Job Card approved target / completed quantity | 75 / 75 |
| Job Card process loss | 0, calculated by native validation |
| Submitted Manufacture finished output | 75 |
| Work Order native status | Closed, using native Close |
| Owning Cycle original planned/effective quantity | 100, unchanged |
| Owning Cycle actual good / approved unproduced | 75 / 25 |
| Physical Production Card | Released through the existing reconciler |

This is not a scrap, reject, material-loss or cancellation workflow. A runtime Process Card's existing **Operator Complete** action still closes only that allocation; it does not authorize a short close of the owning Work Order.

## Settings and permissions

After the owner's normal migration/build/cache/restart sequence:

1. In **CFG Kanban Settings**, enable **Enable Supervisor-controlled Unproduced Short Close** (`enable_production_short_close`). Default is off.
2. Use an active Employee-linked **CFG Kanban Operator Profile**, `kanban_role = Supervisor`, with **Override** (`can_override`). Scan its credential into an authenticated shared terminal. Development proxy and paired-mobile execution are not accepted for this supervisor flow.
3. The profile must cover **every affected operation and workstation** and the Master responsibility. A role name alone is insufficient.
4. Native-authorized ERP users keep native access; no mirror assignment or bridge is required when all the following native checks pass.
5. For mirrored execution, enable the Company's **CFG Kanban Permission Bridge**, **Enable Supervisor Panel Bridge** (`allow_supervisor_panel`) and **Allow Production Short Close** (`allow_production_short_close`). Assign current mirrored roles for that Company and use the existing dedicated execution user. Both the role matrix and executor rights must permit the affected documents. Company User Permissions remain enforced.

Minimum reviewed rights:

| Document | Rights |
|---|---|
| Company / CFG Kanban Master | Read |
| CFG Kanban Cycle | Read, Write |
| Work Order | Read, Write |
| Job Card | Read, Write, Submit |
| CFG Kanban Production Short Close | Read, Create, Write at level 0; Read/Write at level 1 for the system snapshot |
| CFG Kanban Process Execution and operational projections | Existing supervisor read/write matrix used by ERP feedback |
| Stock Entry and stock/tag/trace documents | Existing normal production settlement rights; these are not granted by short-close approval |

The new DocType includes these disposition permissions for **Manufacturing Manager**, **Stock Manager** and **System Manager**. A previously copied custom mirror role does not automatically gain permissions on a newly introduced DocType; add its reviewed matrix in Role Permission Manager. Do not give a terminal login a manager role to work around a mirror denial.

Direct writes to short-close facts are refused even when a role has Write. The controller accepts only the server's private mutation context. Generic ERP forms, reports, User Permissions and employee credentials receive no new global access override.

**Acceptance gate:** Package L1 same-Company Transfer Kanban is still only partially tested. Complete and record the remaining checks in [TEST_PACKAGE_L1_TRANSFER_KANBAN.md](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) before declaring production go-live; this package does not close that gate.

## Production operation, step by step

1. Stop Job Card timers. Report the actual good work through the normal operator workflow. Resolve unused open Material Runs and resource/hopper contents. Close the reusable operation allocations using their existing controlled action.
2. Count the good physical output. It must equal the final operation's recorded good quantity, in the Item/Cycle Stock UOM. Reconcile a discrepancy before short close.
3. Scan a Supervisor credential and the exact active physical Production Card in **Kanban Operator**. Open **Production material control → Supervisor Short Close**, or scan `CFG:CMD:PRODUCTION_SHORT_CLOSE`.
4. Review all Job Cards. Select **Request Short Close** (`CFG:SELECT:1`), enter/scan the verified good quantity (`CFG:QTY:GOOD:75`), enter/scan a detailed reason, and Confirm (`CFG:CMD:CONFIRM`). The private Supervisor Job creates a `CFG Kanban Production Short Close` (`KSC-…`) in **Requested** state. The owning Work Order is frozen against further starts, allocations, progress and direct Job Card edits.
5. Review the original target, physical good, unproduced balance and Job Card evidence. Choose **Approve Short Close**, or scan `CFG:CMD:SHORT_CLOSE_APPROVE`, then Confirm. A named supervisor approval is recorded. The same authorized supervisor may request and approve; a two-person rule is not introduced by this package.
6. Choose **Replan Short Close**, or scan `CFG:CMD:SHORT_CLOSE_REPLAN`, then Confirm. Eligible Draft Job Cards are saved and submitted using normal ERPNext methods. Their targets become their recorded completed quantities; the Work Order target stays unchanged. All affected Job Cards must reconcile without process loss. A failure rolls back this entire action and leaves the review **Approved**.
7. The review becomes **Awaiting ERP Settlement**. Close the review dialog. Use the existing production actions to settle actual Material Runs, WIP-bin consumption, physical source tags, declarations and Manufacture output. For the example, prepare and submit a **75-unit** Manufacture receipt with **zero process loss**. Do not enter 100 with an invented 25 loss. Normal native permissions, BOM/material, batch, certificate, expiry, quantity and stock validations remain authoritative.
8. Return unused Work Order WIP materials through the existing authorized ERP production-return/trace workflow. Short close never creates an automatic return or writes an inventory adjustment. Resolve output declarations to **Posted**, **Cancelled** or **Voided** as appropriate through their existing controlled workflows; never substitute another tag/Batch to make the total match.
9. Reopen **Supervisor Short Close**, or find the review in **Supervisor Action Centre → Production Short Close**. The Centre requires a scanned Supervisor; it shows a scoped queue for native and mirrored access. The main CFG Kanban workspace also links to the read-only audit list **Production Short Close Reviews**.
10. Choose **Finalize Short Close**, or scan `CFG:CMD:SHORT_CLOSE_FINALIZE`, then Confirm. The server verifies the accepted quantity against submitted Manufacture details and `Work Order.produced_qty`, all Job Cards, recorded WIP movements, output declarations and the ordinary physical-Cycle reconciler. That reconciler retains Draft ERP, material-draw, hopper, QC and related-operation closure gates.
11. Native Close runs in the same transaction as final reconciliation. A gate failure rolls it back. Success records the actual closing Employee, original target, accepted output, unproduced balance and submitted ERP document references; the physical Card is released by the normal state machine. A new allocation cannot target this Closed Work Order.

## Scanner and phone/tablet touch controls

| Printable command | Action |
|---|---|
| `CFG:CMD:PRODUCTION_SHORT_CLOSE` | Open the review on the exact scanned Production Card |
| `CFG:CMD:SHORT_CLOSE_APPROVE` | Select approval, then Confirm |
| `CFG:CMD:SHORT_CLOSE_REPLAN` | Select native Draft Job Card replanning, then Confirm |
| `CFG:CMD:SHORT_CLOSE_FINALIZE` | Select finalization after ERP settlement, then Confirm |
| `CFG:CMD:SHORT_CLOSE_WITHDRAW` | Select withdrawal before replanning; reason required |
| `CFG:SELECT:1` … `CFG:SELECT:10` | Select a numbered action shown in this review |
| `CFG:QTY:GOOD:75` | Set the physical good count to 75 |
| `CFG:QTY:GOOD:+1` | Add one to the entered count |
| Ordinary reason text QR | Fill the reason, without triggering a write |
| `CFG:CMD:CONFIRM` | Submit/check the selected action |
| `CFG:CMD:CANCEL` | Exit safely; unacknowledged requests remain retained |

These command labels are in the existing printable scanner catalogue and Scanner Help. Card/Employee identities remain their own labels. The same choices, count and reason have touch controls. The dialog preserves scanner focus after errors, success and safe exit. Routine refresh remains paused while a form is open.

## Audit, retries and recovery boundaries

States: **Requested → Approved → Awaiting ERP Settlement → Completed**, or **Withdrawn** before replanning.

`CFG Kanban Production Short Close` stores `work_order`, `kanban_cycle`, `kanban_master`, `company`, `original_qty`, `accepted_qty`, `unproduced_qty`, `reason`, the requested/approved/replanned/closed Employees and timestamps, original and replanned snapshots/hashes, `last_job`, and `settlement_entries_json`.

`active_work_order` is unique and stays occupied for a completed short close. Each action uses the existing **CFG Kanban Supervisor Bridge Job** (`KSB-…`), immutable request hash, original operator session and current authorization checks. The worker has a savepoint: native save, submit or close failure rolls back the action; its private diagnostic and safe user message remain on the Job. The cycle records `production_short_close`, `production_short_close_basis` and `unproduced_qty` only after successful finalization.

- Repeated Confirm and lost acknowledgments retain the same request token. Do not switch operators to retry another person's request. The UI does not store an operator token in its pending record.
- A competing request for the same Work Order cannot create a second active disposition. A Work Order row lock and unique active key are the server controls; native concurrent-database acceptance is still required.
- **Withdraw Short Close** requires a reason and is permitted in Requested or Approved state. It retains history and releases the production freeze without changing Job Cards or stock.
- After replanning, withdrawal is blocked. Complete or repair the **existing** ERP settlement using the normal controlled tools; the package does not silently restore targets or reverse posted stock.
- Finalized Work Orders/settlement are locked against ad hoc edits, cancellation and reopening. This package does **not** implement a post-finalization reversal/reopen adapter. A later requirement for that recovery needs explicit design and native transaction tests; direct SQL or history deletion is not an operating procedure.
- If permissions change, the queued Job is rechecked and denied. Restore correct scoped authority and review the retained diagnostic before resubmitting; there is no fallback to Administrator.

## Deliberately unsupported cases

The first adapter refuses rather than guesses:

- Real rejects, scrap/corrective work, submitted Job Cards with process loss, or a previously received Work Order at initial request.
- Serial-controlled finished goods, Sales Order or Production Plan demand disposition.
- Missing operation-row identity, a nonphysical owner Card, changed owner quantities/UOM, or a Card already reused for another Cycle.
- Unstarted/overproduced Job Cards, running timers, unequal intermediate versus final good output, open runtime allocations, open Material Runs/resources, existing Stock Entry Drafts, or pending ERP commands.
- Replanning a partial Draft Job Card that already has a noncancelled native/CFG-linked Stock Entry, transferred quantity or requested material quantity. ERPNext's own Draft form disables target editing with linked stock entries; this server adapter respects that restriction.

The UI provides the reason for refusal. Genuine material/loss/demand recovery remains independent; no broad native validator is disabled to make an unsupported case pass.

## Validation status

See [the acceptance guide](TEST_CONTROLLED_UNDERPRODUCTION_SHORT_CLOSE.md). Local tests cover rules, adapter behavior, permissions, rollback, guards and scanner contracts. They do not constitute a real MariaDB transaction, native full-document submission, valuation/GL, installed-custom-app, kiosk or production acceptance. Record the deployed revision and actual site results before treating the workflow as accepted.
