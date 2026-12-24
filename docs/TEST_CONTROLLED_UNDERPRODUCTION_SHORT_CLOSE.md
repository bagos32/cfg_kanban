# Controlled unproduced short-close acceptance

Implementation base: `eb97990` plus working changes; owner commit/deployment pending. Native source comparison: ERPNext v15.93.1. No live documents were changed during implementation.

Use fresh, explicitly authorized pilot records. Do not assume that the existing `MFG-WO-07214`/`PO-JOB13061` case is eligible; the server must assess its current transfers, declarations, QC, timers and physical balances. No test harness in this package submits those records.

Before enabling production use, the separate Package L1 gate remains open: [TEST_PACKAGE_L1_TRANSFER_KANBAN.md](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).

## Record the environment

| Evidence | Value to record |
|---|---|
| Deployed Git revision | Pending |
| ERPNext / Frappe / installed custom apps | Pending site verification |
| Company / Master / Item / Stock UOM | Pending |
| Supervisor profile / native ERP login | Pending |
| Mirrored Supervisor profile / terminal / Company bridge | Pending |
| Original WO / Job Cards / main and runtime Cycles | Pending |
| Native Stock Entries / tag/container identities | Pending |
| KSC / KSB records | Pending |
| Kiosk device and scanner | Pending |

## Main pilot: 100 planned, 75 genuinely produced

1. Follow [setup and permissions](CONTROLLED_UNDERPRODUCTION_SHORT_CLOSE.md). The feature is off by default. Use an ordinary, operation-based, nonserial pilot Item with uncomplicated material/stock tracking first.
2. Create a new Kanban-controlled WO for 100. Record **75 good**, no rejects, through the normal Material Run / progress flow. Record physical source identities, Batch/certificate/expiry evidence when configured. Stop timers and close the runtime operation allocations. Keep Manufacture unposted.
3. Check that the normal Complete Job Card action still refuses 75/100. Its validation is intentionally unchanged.
4. Count 75 physical good units. Request short close with count 74: reject it with no record, stock movement or Job Card change. Repeat with 76: reject it.
5. Request with count 75 and a reason. Record one `KSC-…` in Requested and its completed `KSB-…`. Confirm again/retry after a simulated lost response: still one disposition. Original WO and Job Card targets remain 100.
6. In another session attempt Start, progress, a new allocation and a direct Job Card edit for that WO. Refuse all. An unrelated WO and a reusable Card now on another WO must keep working.
7. Approve. Check Employee and timestamp. Approval alone must not submit a JC, receipt, material consumption or stock adjustment.
8. Replan. Inspect native JC: target 75, completed 75, process loss 0, submitted/Completed, material requirements rebuilt normally. Inspect original immutable snapshot target 100 and replanned snapshot target 75. WO target stays 100.
9. Finalize before Manufacture: reject; review stays Awaiting ERP Settlement. No Card release and no falsely Completed main Cycle.
10. Use existing production settlement to submit exactly 75 good through Manufacture with zero process loss, adopting the exact original declarations/tags/container fills and Material Run actuals. Verify stock ledger, inventory valuation/GL as applicable, original source identities and any pending digital-certification binding. No invented 25-unit reject/scrap entry.
11. If 100 units of raw material were transferred for the WO but only 75 consumed, retain the 25 residual: finalization must refuse until its normal authorized return/reconciliation is posted. Record that return's ERP/trace evidence. Physical WIP and recorded movement balance must agree.
12. Keep Before Cycle Close QC blocked: Finalize refuses and native Close is rolled back. Clear QC through its existing authorized verification workflow; the short-close supervisor does not bypass it.
13. Finalize again: native WO Closed, `qty=100`, produced 75, loss 0; owning Cycle Completed with planned/effective 100, actual good 75, unproduced 25 and KSC reference; physical Card available for its next cycle. Verify related operation closure, roles/ownership audit and no stale selection of the Closed WO.
14. Repeat Confirm / re-open the same Job result: no extra native Close, receipt, HUT activation, material consumption or audit action. Check tag quantities and native SLE/GL counts.

## Permission and concurrency tests

| Test | Expected |
|---|---|
| Native authorized terminal + scanned scoped Supervisor; bridge disabled | Full flow works through native permissions |
| Terminal-only ERP login + properly scoped mirror/executor | Same flow through private worker; generic ERP access unchanged |
| Missing JC Submit, snapshot Write, Company or executor rights | Denied; no partial replanning or stock writes |
| Operator/helper instead of Supervisor; no Override; inactive/revoked session | Denied, including direct API requests |
| Supervisor allowed for only one of two affected workstations | Denied for this whole-WO disposition |
| Wrong Company | No queue visibility/read/action |
| Revoke role/Company/profile/session after queueing, before worker | Job denied; no privilege fallback |
| Two supervisors request same WO concurrently | One active KSC only; other request fails safely |
| Two workers receive the same KSB | One execution; row lock/state prevent duplicate work |
| Native validator fails during second JC submit | Entire replan rolled back; all original targets restored, review still Approved, failed KSB retained |
| Two Manufacture submissions race for accepted 75 | Native stock validation and WO-lock guard prevent posting more than 75 |
| Another operator logs in while dialog waits | Old request retained; new identity cannot execute or accept its response |
| Native/custom hooks change reviewed evidence before approval | Stale approval refused; no attempt to overwrite evidence |

## Scanner and regression checks

Print the five Short Close command labels plus `CFG:SELECT:n`, Good Quantity, reason, Confirm and Cancel. In kiosk/full-screen mode complete Request, Approve, Replan, safe exit, normal ERP settlement and Finalize without mouse/touch/keyboard except the scanner. Check repeat additive quantity scans, input clearing, error dismissal/focus, background refresh, double scans and network retry. Repeat through touch controls.

Exercise normal full-quantity production completion, partial runtime Operator Complete, Materials Run actuals/receipt adoption, WIP-bin and resource gates, output top-ups, no-Batch certificate-field inheritance, certification pending-stock settlement and ordinary supervisor signal approval. Neither short-close settings nor a Closed WO may change another WO's execution.

Test each unsupported case from the operating guide. In particular, a partial Draft JC with a linked stock entry must refuse replanning, genuine rejects must not be relabeled unproduced, a previous Manufacture receipt must not be ignored, and unequal intermediate output must require WIP disposition.

## Local checks already run

Local tests use in-memory doubles and the actual adapter/model functions; native source checks exercise isolated methods from the pinned official ERPNext source. These are not native ORM/stock/valuation acceptance.

- Focused short-close rules, native-style replanning, original snapshots, permissions, native guards, savepoint rollback and settlement gates.
- UI/controller scanner, touch integration, pending identity, lost-response retry and visible denial tests.
- Existing production/runtime/stock/certificate/material-run/supervisor bridge regressions.
- Metadata JSON and syntax checks.

One pre-existing schema test still expects direct signal approval calls in the Supervisor page, although that page already uses the Supervisor client (`TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue`). It fails on the unchanged base too. It is not corrected or hidden as part of this package.

**Live status: NOT RUN.** Owner must record pass/fail, deployed revision, native documents, scanner/device evidence and any accepted limitation here. Post-finalization reopen/reversal is not implemented; verify that ad hoc cancellation/reopening is refused, rather than deleting audit or editing tables directly.
