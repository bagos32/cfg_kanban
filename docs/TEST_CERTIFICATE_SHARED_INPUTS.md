# Shared Certification Inputs — Setup and Acceptance

Shared-input implementation: `fa34543`; latest waiting-feedback correction prepared on `735aeb8`. This guide describes the optional Certificate Process path. Record the deployed commit and live results below; offline tests do not establish production acceptance.

## Scope and stock rule

The optional [Finish Once increment](CERTIFICATE_FINISH_ONCE.md) separates physical
completion/Card reuse from ERP completion. Its [acceptance record](TEST_CERTIFICATE_FINISH_ONCE.md)
covers automatic continuation after exact Manufacture feedback. The legacy manual
continuation in this document remains the default with `certificate_process_finish_once = 0`.

One reusable Certification Card accepts pending declared production output, existing ERP stock, or both for the same Item/Stock UOM in one Run. Certification remains optional and independent of the producing Work Order. Later stock certification creates another Run on that same Card; it does not reopen the source WO.

Physical inspection, five-piece bundling and assignment of new preprinted output tags can happen early. Until the exact source Manufacture is submitted and the authorized Repack is submitted, new certified tags have no available stock and the Run cannot become Completed.

Ordinary finished goods not selected for certification retain their normal release/customer rules. Digital and pending quantities are never added to ERP on-hand. Source posting and claims are bound in one transaction before the source becomes visible to other requests.

## 1. Production setup

On the existing **CFG Kanban Master**, keep **Control Type = Production**, the existing BOM and Work Order arrangement. Configure:

| Screen label | Internal field | Setting |
| --- | --- | --- |
| Existing station output declarations | `enable_station_output_declarations` | Enabled |
| Existing output packing workstation | `output_packing_workstation` | Actual washing/output declaration station, where configured |
| Allow Declared Output for Optional Certification | `enable_certification_output_handoff` | Enabled |

Use the existing Workstation Queue Card for that Company/station. The final production operation must report actual good quantity through an Operation Material Run. Its exact `CFG Kanban Operation Progress` and `CFG Kanban Operation Material Run` must remain valid; the latter must be `Progress Posted` and linked to the same WO/progress.

The opt-in changes new declarations: the operator must select the exact final Production Progress that physically supplies the bundle, and select a planned ERP Batch when the Item is Batch controlled. One declaration uses one exact progress cohort; several declarations may subdivide that cohort within its remaining reported good quantity. Multiple ambiguous cohorts require explicit choice. Existing declarations without this evidence cannot be claimed as pending certification inputs; reconcile/cancel and redeclare through the normal authorized workflow if appropriate. Never edit database facts to backfill a relationship.

A registered permanent source mesh remains reserved while its declaration/claimed contents
await ERP settlement. This increment does not permit refilling that unsettled occupancy.
Keep its exact identity available for binding; do not reuse its QR for another fill or
remove reservations by editing records.

At **Bundle / Tag Finished Output — Pending ERP**:

1. Scan the Workstation Queue Card and select the exact WO.
2. Choose the numbered **Production Progress**. A single eligible choice is selected automatically; several are not.
3. Set Good Quantity, scan the unused source tag and/or permanent output mesh, and enter the planned Batch where required.
4. Confirm. This creates `CFG Kanban Output Declaration`, with `source_progress` and `planned_batch`; it does not create stock.

Use the actual washed/accepted quantity. A digital Sealing progress release alone does not prove washing.

## 2. Certification setup

On the existing Certificate Master:

| Screen label | Internal field | Setting |
| --- | --- | --- |
| Control Type | `control_type` | Certificate Process |
| Certificate Material Inputs | `certificate_process_input_mode` | Stock and Declared Output |
| Progress and ERP Consolidation | `certificate_process_progress_mode` | Consolidated Partial Progress for repeated micro-lots |
| Allow Partial Quantity | `certificate_process_allow_partial_qty` | Enable if selected/processed quantity may be below Card quantity |
| Reuse Source Tag | `certificate_process_reuse_source_tag` | Disabled; use a separate unused or compatible active main output tag |
| Controlled Operation | `certificate_process_operation` | Existing authorized certification operation |
| Source / Destination Warehouse | `source_warehouse` / `destination_warehouse` | Appropriate warehouses of the same Company |
| Posting Mode | `certificate_process_posting_mode` | Existing reviewed Draft or operator-confirmed submission policy |

Keep BOM empty. Configure the required Certificate Output Rules. Pending declarations cannot prove source certificate prerequisites or Retain evidence; post those sources first when such rules are required. Multi-source work must have compatible source Batches and the same resulting Certificate Set. Retain rules currently require one exact posted source. Do not disable an existing QC/certificate requirement to make a pending input pass.

`Stock Tags Only` remains the default and preserves existing source-tag reuse/merge behavior. Existing Runs retain their original mode. Unified Runs snapshot `unified_inputs = 1`; changing the Master later does not convert a running job.

The operator needs a valid Kanban session, Company scope, operation/workstation authority and existing Start/Complete capabilities. The declaration operator also needs existing production reporting authority. Native ERP Repack creation/submission uses existing ERP/bridge permissions; this change grants no ERP roles or global permission override.

## 3. Select material through the same Card

Release/approve the normal Certificate Card Signal, then choose **Start Certificate Process**.

- Scan Material Quantity and the actual pending mesh/source tag or existing Stock Tag. Each scan is validated and added to the same material list.
- The server identifies pending output versus ERP stock. There is no source-type selector or alternative Card.
- Add inputs in the order they will physically be used. Progress records preserve allocation against that confirmed order.
- Use numbered choices and **Remove Selected Input** to correct a source before starting. Quantities cannot exceed the Card plan or current exact source availability.
- Confirm starts one Run and claims the selected inputs. Pending declarations receive non-stock claims; posted inputs receive normal HUT reservations.

A source preview identifies the exact container occupancy. If it is replaced/refilled before confirmation, the stale selection is rejected. Posting the same original declaration preserves its identity across the pending-to-stock transition. Active claims bind without another scan or another reservation of the same quantity.

## 4. Report early physical work and retag

Use **Report Certificate Progress** for each five-piece group, with Good/Reject quantity and an unused preprinted main output tag or an Active/Released compatible main tag. Reuse that output tag for more micro-lots in the same output group, or scan another eligible tag to create another traceable group in the same Run. Batch/expiry/certificate identity cannot change within a group. Existing stock stays unchanged until submitted Repack; the tag is movement-held meanwhile. Follow [Incremental Certificate Output](USER_GUIDE_CERTIFICATE_INCREMENTAL_OUTPUT.md) for active-tag top-up, concurrency and reversal acceptance.

Progress is immutable. `input_allocations_json` records the exact source quantities; `output_group` identifies the pending `CFG Certificate Output`. Pending tags are not Active stock HUTs and cannot be used for normal stock activation or dispatch.

Keep the browser's existing durable retry behavior: retry an unacknowledged micro-lot with its original Confirm. Do not clear local storage or repeat the physical work under a new token/device.

One Card retains its current Run while it awaits source stock. Several inputs and output
groups can share that Run, but a second independent job on that Card starts only after
completion or authorized cancellation.

When physical work is finished, use **Close and Prepare Consolidated Repack**. Unprocessed claimed quantities are explicitly returned and audited. Used quantities remain claimed. If any used input still awaits stock, the Run shows **Awaiting Source ERP Stock**. No Repack, active certificate or released output is created.

## 5. Post source stock and settle certification

Prepare and submit Manufacture through the existing authorized production receipt workflow. Keep the declared source Batch, quantity, tag and exact trace identity consistent. Source feedback automatically reserves the claimed quantity on the exact activated HUT; the rest remains available under its normal rules.

Return to the same Certificate Run and select **Check Stock / Prepare Repack**. Once every used source is eligible, it prepares one Repack with exact per-source input rows and per-output-group rows. Review/submit according to the existing Posting Mode. The same gate runs on native ERP Repack submission and final reconciliation.

Only submitted Repack feedback splits quantities from the original HUTs, activates the new output tags, issues certificates and marks the Run Completed. The producing WO's completion is independent.

**Receipt boundary:** this increment retains the existing production receipt/Job Card/WIP gates. It does not implement a new partial-Manufacture receipt UI or weaken the all-Job-Cards-completed rule. Early physical certification can wait for the normal full receipt. If certified goods must be released while the source WO is still producing, the separately audited controlled partial-receipt extension and native operation evidence are still required.

## 6. Later certification from remaining stock

After the first Run completes and releases the Card, start another job with that same Card. Scan the ordinary remaining ERP Stock Tag. It follows the same input/progress/output workflow, using current eligible stock directly. No new Manufacture and no reopening of the original WO are required.

With no losses or deliveries: 1,000 manufactured once; first 100 certified leaves 900 ordinary + 100 certified. Later certifying another 200 leaves 700 ordinary + 300 certified. Total remains 1,000.

## 7. Scanner commands

Use existing Start, Report Progress, Close, Submit, Cancel, material/good/reject quantity, output-tag/Batch/expiry/serial arm commands and Confirm/Cancel labels. Scanner Help → Print Command Labels includes:

| Command | Use |
| --- | --- |
| `CFG:CMD:ADD_CERTIFICATE_INPUT` | Open shared input selection, or add the current scanned input within it |
| `CFG:CMD:REMOVE_CERTIFICATE_INPUT` | Remove the explicitly selected input |
| `CFG:SELECT:1` … `CFG:SELECT:10` | Choose a displayed source/progress row |
| `CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS` | Page choices |
| `CFG:CMD:OUTPUT_PROGRESS` | Choose the declaration's exact Production Progress |
| `CFG:CMD:OUTPUT_BATCH` | Arm the declaration's planned Batch scan |

The physical mesh/Stock Tag remains its own identity QR. Cancel exits a dialog; it does not abandon an uncertain saved progress/declaration request.

## 8. Exceptions and recovery

- Another claim has taken the remaining quantity: rescan/review; no oversubscription is allowed.
- Source quantity, Batch, Material Run or native receipt changed: settlement is blocked. An unrelated HUT/Batch cannot satisfy the dependency.
- A declaration supplies an active claim: cancel/reconcile the dependent certification before changing/cancelling the declaration.
- Physical progress exists before a Repack: a scoped Kanban Supervisor must reconcile material and all attached pending labels, then cancel with a reason. History remains; redeclare/reassign the corrected physical quantities through controlled actions.
- Repack exists: use **CFG Process Certificate Recovery**, with existing ERP cancellation authority and physical reconciliation evidence. Multiple source/output allocations reverse to their exact originals. Later movements, reservations or reused meshes block automatic reversal.
- Source Manufacture cancellation is blocked while certification depends on it. Direct Repack cancellation also requires the existing controlled recovery record.

Serial-controlled inputs and incompatible source Batch/Retain combinations are not enabled by this shared-input mode. A general independent-WO input adapter remains separate development; this increment integrates Certificate Process.

## Acceptance record

Record deployed revision: ______  Site/version: ______  Tester/date: ______

### Pending-source feedback validation on 735aeb8

The source-stock gate already held the owner's new 5 Nos correctly. This increment
changes the Operator panel's acknowledgment, not source binding or ERP posting rules.
Offline validation: **254 Python tests passed**, including the exact 25 manufactured /
5 certified / another 5 claimed from a Draft 75-Nos declaration scenario. Repeated
Close creates no Repack before exact Manufacture feedback; afterward only the new
5 is consumed/produced, and repeated Submit does not add it twice.

**78 UI checks passed** across Close feedback (12), durable progress retry (17),
shared inputs (7), certificate data (9), scanner confirmation (6), and output
declarations (27). These cover visible pending-source and prepared/completed
messages, safe retry after lost replies, duplicate confirmation, scanner
Confirm/Cancel, operator switching, refresh failure and HTML escaping.

One separate pre-existing failure was reproduced both before and after this change:
`test_finished_certificate_ui.cjs:28` expects the older `exact Production Progress`
validation while the current bundling flow reports `No exact tranche plan was
returned`. The failing file and the underlying bundling code were left unchanged.
No native Bench, ERP posting, real browser or scanner acceptance is claimed here.
Retest the actual popup/focus flow after the owner's normal deployment and record
the submitted receipt, new Repack and exact tag balances in the table below.

| Test | Expected | Live result/evidence |
| --- | --- | --- |
| One WO 1,000; first 100 washed and declared against exact progress | Source remains pending; no new WO or stock | Pending |
| Claim early 100; report twenty groups of five, including two output tags | Correct source/output history; no saleable certified quantity | Pending |
| Close before Manufacture | Awaiting Source ERP Stock; no Repack/Completed | Pending |
| Previously manufactured 25, certified 5, next 5 claimed from a Draft 75-Nos source | Saved progress; explicit waiting popup and panel; receipt stays 75; only the new 5 Repacked after exact feedback | Owner confirmed Run 20 waiting on OUT-2026-00007 / Draft MAT-STE-12356; updated UI/site posting retest pending |
| Manufacture posts accepted source | Exact HUT reserved before availability; unclaimed remainder unaffected | Pending |
| Submit certification Repack | Only exact allocated quantity certified once; original WO independent | Pending |
| Later certify 200 from remaining stock after WO closure | Same Card, new Run; no new Manufacture or WO reopening | Pending |
| 60 pending + 40 posted in one job | One Card; twenty five-piece reports allocate 60/40 exactly | Pending |
| Two concurrent operators claim 60 from the same 100 | One succeeds; the other is rejected | Pending |
| Duplicate Start / lost progress acknowledgement | Same claims/progress, no duplicate stock or tag activation | Pending |
| Same container QR: pending declaration becomes posted ERP stock, with older Unloaded fill history | Exact posted fill starts once; old membership history does not reject it | Pending |
| Refill mesh between preview and Start | Stale occupancy rejected; no silent source replacement | Pending |
| Wrong Company, operation, Batch, source certificate or quantities | Server rejects preview/action/native posting | Pending |
| Reduce source to 95 or cancel/reverse its Manufacture | No automatic 100-piece completion or substitution; controlled reconciliation | Pending |
| Repack row/quantity/warehouse/dimension changed in ERP | Native submission rejected | Pending |
| Pending destination tag used elsewhere | Activation rejected; no inventory quantity created | Pending |
| Unprocessed claims at Close | Explicit return/release event; no unnecessary pending dependency | Pending |
| Supervisor cancellation and submitted-Repack recovery | Audited exact reversal; downstream movement/reused mesh blocks unsafe recovery | Pending |
| Ordinary stock-only Certificate Card, production QC and full receipt | Existing behavior preserved | Pending |
| Scanner-only kiosk, error/cancel focus, camera/touch, refresh and operator switch | All actions operable, stable retries, no silent change | Pending |

## Loaded-container confirmation regression

The first shared-input implementation used `state = Active` in the final locking
container-membership check. `CFG Kanban Container Content.state` actually uses
`Loaded` and `Unloaded`; `Active` is the separate Handling Unit identity state.
A valid ERP-stock preview could therefore fail at Start with “The physical
container now has different contents; rescan”. The correction uses the actual
`Loaded` membership state and keeps the exact-HUT comparison and `FOR UPDATE` read.
Matching the Work Order alone never permits replacing the selected fill.

After installing this correction, reopen Start, scan the current container QR,
add its quantity and confirm. Existing declarations, stock balances and container
history do not need manual editing. Record a live test above, including an older
Unloaded fill and a real refill between selection and confirmation.

Six focused offline regressions execute the membership SQL predicate against
SQLite and reuse the actual production-container scan, location and membership
resolver functions. They cover pending-to-posted continuity, virtual and physical
stock fills, retries, replacement at confirmation, stale membership reads,
Company/warehouse/release rejection, and same-WO refill identity rejection.
Validation for this correction: 143 Python tests and 21 JavaScript checks passed;
`git diff --check` passed. SQLite checks the query result, not MariaDB isolation
or physical scanner behavior.

## Earlier shared-input implementation validation

- 300 Python tests passed across shared inputs, existing certification/retry/recovery,
  output declarations, Material Runs/receipts, containers, operation closure, WIP,
  production certificates, expiry and Hopper carry-in.
- 95 JavaScript checks passed: shared certification picker (7), declarations (17),
  certificate retry (14), pre-use scanners (48), and receipt scanner (9).
- Python AST, JSON/field-order checks, JavaScript syntax checks and `git diff --check`
  passed. New regression coverage includes current-row reads after locking and
  source binding racing with cancellation or unused-quantity return.
- These are offline tests with native-document/database/browser doubles. They do not
  prove MariaDB isolation, ERPNext posting/SABB/dimension behavior or kiosk/device acceptance.

 Real MariaDB locking, native ERP/SABB/dimension posting, network-loss recovery and physical scanner/device tests must be recorded here before acceptance. Package L1's existing pre-production acceptance gate remains separate and must also be completed before recommending go-live.


## Certificate Repack vs ordinary production trace regression

Implementation checks are offline; live acceptance below is pending. This correction addresses a no-BOM Certificate Card whose Item requires physical production-input tags and whose existing source reservation was incorrectly reported as zero by the ordinary production trace validator.

1. Set an Item's production-input and output tag policies to Required Physical Tag. Start a 1,000-Nos Certificate Run from a genuine eligible source tag; report/close its recorded output.
2. On its existing exact Repack Draft, verify the source and output native rows, Company, warehouses, UOM, Batch and certificate sets. Submit using the Card's existing **Submit ERPNext Repack** touch action or scan `CFG:CMD:SUBMIT_CERTIFICATE_PROCESS` in full-screen kiosk mode. There is no second production-tag allocation prompt. Record the Run, source HUT, reservation ledger, Repack and output HUT.
3. Repeat through native Desk submission on another test Run. Each submission uses `CFG Process Certificate Run.repack_stock_entry` ownership and certificate-specific validation. Preserve native ERP create/submit permissions and Company restrictions.
4. Verify wrong quantities/UOM/warehouse/dimension, changed Batch or bundle, missing or another Run's reservation, cancelled source stock, invalid output claim, duplicate Repack and wrong Company/Cycle/state are denied. No Stock Entry or tag quantity is posted by a failed validation.
5. With shared digital/ERP inputs, verify the original Manufacture must settle and the exact input/output manifest must still match. Capture/expiry requirements remain under their existing before-submit hook.
6. Submit successfully and retry the request/feedback: one intended source consumption and output activation, with no second generic production allocation or ledger movement.
7. An unrelated ordinary Repack with zero allocated production tags must still fail Required Physical Tag validation. Do not turn off the Item policy to solve a certificate-specific routing issue.
8. If separate ordinary Material Trace rows already exist on the certificate Repack, use the existing controlled Draft abandonment action before retrying. Preserve the abandoned trace audit and original certificate reservation.

Record deployed Git revision and actual ERP/Run/HUT/ledger IDs. Live native controllers, concurrent posting, Batch bundles and kiosk-scanner acceptance are not established by the offline regression suite.
