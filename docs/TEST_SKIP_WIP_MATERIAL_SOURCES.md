# Skip-WIP material sources — acceptance record

Working base: `d1d2936`. Changed code is uncommitted until the owner commits it. Deployed revision: **not recorded**. No live records changed by Codex.

Procedure: [Source control and existing-WO recovery](SKIP_WIP_MATERIAL_SOURCE_RECOVERY.md).

## Automated coverage

Local validation: **696 Python checks passed**, with the one pre-existing schema assertion below explicitly excluded; **140 JavaScript checks passed** across the recovery and existing scanner/receipt/bundling/short-close suites. Python/JavaScript syntax, DocType JSON and added-line whitespace were checked. These totals are implementation checks, not production acceptance.

The offline suites execute the real service functions/controllers against synthetic Frappe/SQL boundaries. They do not prove native ERP posting, MariaDB isolation or physical scanner acceptance.

| Case | Offline result | Live result |
|---|---|---|
| General F02 source; explicit component Raw Mat Stores override retained on a new WO | Passed | Pending |
| Conflicting scan setting refused at release | Passed | Pending |
| Raw tag allowed against released Raw component; F02 tag rejected before writes | Passed | Pending |
| Outside-WO Item or foreign-operation component blocked | Passed | Pending |
| Current locked ERP component read after preview; mismatch aborts confirmation | Passed | Pending MariaDB interleaving test |
| Empty Job Card Items under Work Order material control | Passed | Pending |
| Three draws, 25/50/25, two operation cycles, one Job Card, total 100 | Passed | Pending |
| Current Raw tag refuses recovery to recorded F02 | Passed | Confirmed by supplied live facts; no approval attempted |
| Editing current tag warehouse cannot hide its last Raw transfer | Passed | Pending negative test on a fixture |
| Compensating native transfer evidence retained and rechecked | Passed | Pending |
| Exact receipt, Batch and certificate source; no fallback to unrelated eligible stock | Passed | Pending |
| Current eligible certificate quantity below 100 blocks approval even when total stock is sufficient | Passed | Pending |
| Existing WO Draft/posting or already-bound draw blocks first-source recovery | Passed | Pending |
| Supervisor required; immutable exact-draw records; stale review refused | Passed | Pending live role/Company checks |
| Duplicate approval retains one approval per draw | Passed | Pending concurrent HTTP/MariaDB test |
| At Job Card End submitted 100 F02 input excludes both Raw estimate and F02 input from final Manufacture | Passed | Pending native Stock Entry / SLE evidence |
| At Manufacture Receipt pending source uses exact approved F02 quantity once | Passed | Pending native Stock Entry / SLE evidence |
| Valid Raw and approved F02 quantities coexist without switching their warehouses | Passed | Pending |
| Cancelled historical execution's used draws remain eligible for evidence lookup | Implemented; include in native pilot | Pending |
| Posted native quantity different from exact draw trace blocks Manufacture | Passed | Pending |
| Operational holds block unrelated reservation / location transfer | Passed | Pending Logistics pilot |
| Exact trace adoption does not double-hold or double-consume its draw | Passed | Pending native trace/ledger evidence |
| Whole legacy tag can be reserved only for compensating return to its original source | Passed | Pending approved reverse Manifest |
| Settlement dialog displays returned 100.0; absent Available says Unavailable; actual zero stays zero | Passed | Pending affected v15 browser |
| Scanner/touch exact selection, paging, review/reason, cancel, storage/locks failure, lost reply and operator switch | Passed | Pending scanner-only kiosk |
| Existing production, finished-output bundling, certificate inputs, short close, hoppers and receipt flows | Regression suite run; see final delivery count | Pending site regression |

One known pre-existing schema assertion, `test_supervisor_action_centre_exposes_visual_approval_queue`, is explicitly excluded from the broad offline runner. Frappe-dependent native suites require the Bench environment; no native success is claimed from synthetic checks.

## Existing case evidence supplied by the owner

- WO **MFG-WO-07214**, submitted Job Card **PO-JOB13061**.
- Draw **KMD-2026-00037**: 25 used at 24 Dec 2026 14:54, runtime cycle **KCY-2026-00241**.
- Draw **KMD-2026-00038**: 50 used at 14:58, same runtime cycle.
- Draw **KMD-2026-00039**: 25 used at 15:15, owner cycle **KCY-2026-00240**.
- All use original **HUT-2026-00157 / 103-18**, no Batch, recorded source F02, remaining zero and no Material Trace.
- **MAT-STE-12350**: submitted Repack at 24 Dec 12:29; 100 Nos PLS_WR1,5 from Raw Mat Stores to F02.
- **MAT-STE-12352 / KMF-2026-00084**: submitted/Received transfer of that same 100 from F02 to Raw Mat Stores at 25 Dec 10:41, after recorded use.
- Current tag: Active / Released, 100 Nos in Raw Mat Stores; certificate set **PCS-9FCED7216070**; origin **PCRUN-2026-00017**.

These facts identify the later location conflict; they do not authorize an automatic stock correction. Keep the WO, submitted Job Card and original draw history intact.

## Native pilot checklist

Use test records first; do not copy the actual case's IDs into a mutation script.

1. Release a small Skip-WIP WO with general source F02 and component source Raw. Confirm override on required Items. Test scan-setting, wrong Item and wrong-warehouse rejection; verify no new Material Run/Draw/progress/reservation after rejection.
2. Scan a valid Raw tag, report use in at least two Card cycles sharing a submitted Job Card, and verify the settlement total.
3. Create the settlement Draft twice concurrently. Verify one Draft and the same exact draw allocations. Submit/retry and verify one native quantity reduction and one HU consumption ledger per allocation.
4. Prepare Manufacture and inspect all input rows, the Material Trace, source certificate/Batch dimensions, SLEs and WO consumed quantities. The prior settled use must not appear again. Repeat with receipt-timed settlement.
5. Exercise the supervised legacy fixture: source mismatch, later incorrect transfer, correct compensating transfer, exact-draw approval with reason, native consumption and final Manufacture. Verify direct tag edits, another HUT, another Batch, altered quantity and stale evidence are refused.
6. Test native and mirrored supervisor profiles, a non-supervisor, wrong Company, wrong operation and revoked permissions. Confirm direct ERP forms retain their existing permissions.
7. In kiosk/full-screen mode, complete selection → review → reason → approval → normal settlement with scanner labels only. Repeat by touch, then test scanner focus after rejection/cancel and safe user switching.

## Record the final evidence

| Evidence | Value |
|---|---|
| Deployed commit / site / tester | Pending |
| WO / all operation cycles / Job Card | Pending |
| Exact source tags, Batch, certificate set | Pending |
| Original source receipt / HU history | Pending |
| Corrective Manifest / Stock Entry / quantity | Pending |
| Source recovery approval IDs / Employee / reason | Pending |
| Consumption Stock Entry / Material Trace / 100-or-fixture used total | Pending |
| Final Manufacture / zero repeated tracked consumption | Pending |
| Concurrent/retry and negative authorization results | Pending |
| Accepted exceptions / remaining risks | Pending |

Package L1 remains partially tested. Complete `TEST_PACKAGE_L1_TRANSFER_KANBAN.md` before recommending production acceptance; retain its deployed-revision and exception record.
