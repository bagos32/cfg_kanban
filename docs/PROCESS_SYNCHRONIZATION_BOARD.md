# Process Synchronization Board and reusable production resources

Implementation prepared 8 December 2026 on base `a186aa4` (Mobile Phase 2 task notifications).
This is a development implementation and offline pilot report. Record the deployed revision
and signed site acceptance below before treating it as an accepted production process.
No server migration, production transaction, live TV authorization or ERP stock posting was
performed by this development session. The owner manages commits and deployment under AGENTS.md.

## 1. Architecture audit and decisions

| Existing component | Reuse and extension |
| --- | --- |
| Operation Profiles and runtime allocations | Existing `Fill Hopper` / `Consume Hopper` incremental Material Runs remain the execution path. Cards still start manually. |
| `CFG Kanban Handling Unit` | Permanent physical identity, reusable role `Production Output Container`. Existing Logistics containers and WIP-bin roles retain their semantics. A dedicated `production_resource` link opts into the new controls. |
| `CFG Kanban Operation Hopper Fill` / `Use` | Authoritative operational filled, consumed, cleared and reserved quantities; native physical identity row locking and unique active fill. No second inventory account. |
| `CFG Kanban Resource Cycle` | New system-created occupancy reference, effective policy snapshot, independent QC occurrence and empty/cleaning gates. Not a Work Order or production Cycle. |
| WIP Ledger and operation progress | Existing production progress, digital WIP releases and withdrawals are retained. Consumption and exceptional outflows carry resource references. No dashboard Stock Entry. |
| `CFG Kanban Process Task` | Existing controlled QC, sample QR, dynamic fields, employee attribution, independent verification and retest. New explicit `Resource Cycle` profile scope. |
| Dashboard Profile / shared lists / Floor / Network Display | One approved, bulk-query provider and shared renderer strategy; existing Browser Pairing, revocation, health reporting and permission-scoped cache. |

An ERPNext Work Order can supply all four hoppers. Each fill creates another occupancy
and QC Task, rather than duplicating Masters or Work Orders. A reusable Process Card may
create later runtime allocations against that same Work Order using its existing workflow.
The source Card Cycle may close after its output was reported: its released material remains
usable while the owning Work Order is open and its QC/hold controls permit it.

### Scope boundaries

This increment supports the existing same-item, same-Work-Order incremental Fill/Consume
route, generalized to configured resource types/shapes. It does not introduce mixing,
top-up, arbitrary density/yield conversion, multi-resource consumption in one entry,
sensors, automatic starts, automatic QC or automatic ERP posting. A new Resource QR
resolves the current contents on every request; it never carries a saved QC approval.

A Resource Cycle freezes its capacity/UOM factor, operations, QC policy, checklist and
dynamic reporting definitions when reserved. Configuration changes do not rewrite that
occupancy. Historical records, QC attempts, material uses and Events are retained.

## 2. Exact metadata

Administrator configuration:

- **CFG Kanban Production Resource Type**: `type_name`, `active`, `shape` (`Hopper`,
  `Tank`, `Bin`, `Rack`, `Vessel`, `Generic`). Names can represent cooling racks, production
  bins or other reusable equipment; the shape is presentation only.
- **CFG Kanban Production Resource** (`PRSC-#####`): `resource_name`, `resource_type`,
  `active`, `company`, `kanban_master`, unique `handling_unit`, optional `asset`,
  `physical_location`, `production_line`, `workstation`, `responsible_department`,
  `capacity`, `capacity_uom`, `filling_operation`, `consuming_operation`,
  `require_qc_release`, `qc_task_key`, `allow_partial_withdrawal`,
  `require_empty_confirmation`, `require_cleaning_before_refill`, `resource_sequence`.
  `allow_refill_before_empty` is read-only and unsupported.
- **CFG Kanban Process Task Profile**: `task_scope` is `Production Cycle` by default;
  only explicitly selected `Resource Cycle` QC profiles create occupancy-specific Tasks.

System-maintained data:

- Resource `stock_uom`, `capacity_stock_qty`, `qr_payload`, `current_cycle`,
  `readiness_state`, `hold_kind`, `hold_reason`, `hold_by`, `state_since`,
  `last_empty_by/on`, `last_cleaned_by/on` cannot be used to manually release material.
- **CFG Kanban Resource Cycle** (`RSCY-YYYY-#####`): unique nullable
  `active_resource_key`, `production_resource`, `handling_unit`, unique `hopper_fill`,
  `company`, `kanban_master`, `kanban_cycle`, `work_order`, `source_execution`,
  `source_material_run`, `source_progress`, `runtime_allocation`, `item_code`, `batch_no`,
  `stock_uom`, `filled_qty`, `withdrawn_qty`, `outflow_qty`, `remaining_qty`, `reserved_qty`,
  `active_consuming_run`, `qc_task`, `status`, `state_since`, `policy_json`,
  `filling_operator`, `last_consuming_operator`, `started_on`, `filled_on`, `qc_released_on`,
  `empty_confirmed_by/on`, `cleaned_by/on`, `closed_on`.
  `started_on` begins occupancy reservation; physical operation start is the native
  Process Execution's `started_on`. QC actors/times remain on its exact Process Task.
- Handling Unit `production_resource` is controlled by Resource registration. Dedicated
  physical identity and reported operational quantities cannot be changed on its generic form.
- Process Task `resource_cycle`, unique `resource_task_key`, `resource_profile_json` bind
  it permanently to one occupancy. Generic DocType saves/deletes cannot bypass its actions.
- WIP Ledger `resource_cycle`, `operation_hopper_fill` are trace references, alongside
  existing source/destination executions, progress and production Cycle references.

Empty old resources can be deactivated. Permanent HU identity cannot be rebound; register
replacement equipment with its own identity. Deletion of resource/occupancy/QC history is
refused. All new metadata uses the application's existing DocType sync during the owner's
normal migration; no new app or external Python environment is needed.

## 3. Material, locking and lifecycle

```mermaid
flowchart LR
  Available --> Reserved[Reserved for Filling]
  Reserved --> Filling
  Filling --> QC[Awaiting QC]
  QC --> Test[QC Testing]
  Test --> Verify[Awaiting Verification]
  Verify --> Released[QC Released]
  Test --> Hold[QC Hold]
  Hold -->|Authorised retest| QC
  Released --> Selected[Reserved for Consumption]
  Selected --> Consume[Packaging Consumption]
  Consume -->|Partial withdrawal| Released
  Consume -->|Zero reported balance| Empty[Empty Confirmation]
  Empty --> Clean[Cleaning Required]
  Clean --> Available
```

The no-QC path is explicitly configured and uses `Ready for Consumption` after actual
filling. Verification, empty confirmation and cleaning nodes apply according to the saved
policy. `Maintenance Hold`, `Reconciliation Required` and `Unavailable` block selection.
Reservation alone does not claim that physical filling/packaging has started.

Balance in the Item's Stock UOM is:

`remaining = Hopper Fill.qty - used_qty - cleared_qty`

`reserved_qty` blocks competing withdrawals; it is not subtracted as physical consumption.
Fill percentage is remaining / saved capacity in balance UOM. It is a **reported balance**,
not a sensor reading or an estimate derived from elapsed time. Job Card completion does
not prove physical empty. Unknown or inconsistent evidence cannot show ready availability.

Capacity uses an explicit positive Item UOM conversion. For example, if Stock UOM is
`Nos` and Item UOM `Crate` has factor 20, capacity 4 Crate means 80 Nos. Do not enter a
mass/volume conversion without an approved Item factor. Filling and consuming quantities
remain in the same Item Stock UOM; arbitrary process yield conversion is outside this pilot.

Physical HU row locks serialize competing selection and reporting. Existing Fill uniqueness,
new active occupancy uniqueness, one active consuming Run and native unique Use/progress
references provide additional controls. Existing Material Run event tokens handle retries.
Resource exception requests use a stable token and a server-issued basis that binds current
occupancy, material quantities and gates. Changed data cannot reuse an old token. A lost
response can be retried with the same payload; it must not create another outflow/Event.

### QC scope and retained holds

Each filled occupancy creates one existing controlled Process Task using its saved policy.
An unstarted, failed, unverified or mismatched QC Task cannot release its resource. The permanent
QR opens the original occupancy Task even after the filling Card has advanced to a new Cycle.
Private Process Task media endpoints repeat the same Company/responsibility/current-occupancy check. Independent
verification cannot be performed by the result's completing Employee. Retest retains prior
attempts and needs the existing supervisor authorization and reason. Conditional Release
remains subject to the existing explicit policy and independent verification.

**Existing source Production Cycle holds remain authoritative.** If several occupancies
share a source Cycle and one fails, its native Cycle Hold can also block otherwise-passed
material from that source. The board explains this hold. Passing another hopper must not
release all hoppers or clear an unrelated/manual exception. Decoupling that native hold is
not part of this increment. Closing a normally completed source Card Cycle is distinct from
cancelling it; cancellation requires recovery and cannot authorize packaging.

## 4. Four-hopper setup

Perform this on an agreed development/pilot Company first. Preserve actual BOM, Work Order,
certificate, crew and ERP authorization gates; none are replaced by the board.

1. Open **CFG Kanban Master**. Use one real stock Item/BOM and one submitted Work Order
   with both filling and packaging Job Cards and sufficient remaining demand for all fills.
   Set **Production Material Mode** (`production_material_mode`) to **Skip WIP Transfer**.
2. In Operation Profiles, configure the pair using actual operation names:

   | Setting | Filling operation | Packaging operation |
   | --- | --- | --- |
   | `material_run_hopper_mode` | Fill Hopper | Consume Hopper |
   | `material_run_control` | Required Before Progress | Required Before Progress |
   | `output_reporting_mode` | Incremental | Incremental |
   | `material_run_hopper_warehouse` | Same-Company production WIP warehouse | Same warehouse |
   | `handoff_mode` | Digital Quantity Handoff | Existing approved setup |
   | `destination_operation` | Packaging operation | Existing route |
   | `dependency_operation` | Existing route | Filling operation |
   | `start_rule` | Existing approved setup | Minimum Qty Available |

   Set the source Transfer Multiple appropriately for its output UOM. Release fresh
   Process/Station Card allocations so they snapshot these settings. Old allocations
   are not retroactively rewritten.
3. In Master **Process Task Profiles**, add a unique key such as `HOPPER-QC`, actual
   controlled test/specification/checklist, **Task Scope = Resource Cycle** (`task_scope`),
   **QC Controlled**, named responsibility such as QC, and linked filling or consuming
   operation. Set independent verification if required. Disable validity reuse.
   Retain separate Production Cycle QC rows if that broader gate is also required.
4. Create four **CFG Kanban Handling Unit** identities with distinct physical labels,
   `tag_kind = Reusable Container`, `reusable_container_role = Production Output Container`,
   same Company/production warehouse, identity Active and quality Released. Start physically
   empty, without ERP-tag contents, active fills or open manifests. Do not relabel existing
   loaded equipment as empty. Legacy material must be recovered through its original flow first.
5. As System Manager, create Resource Type **Hopper** with shape Hopper. Create four
   **CFG Kanban Production Resource** records named Hopper 1–4, linking their unique HUs,
   same Company/Master, real capacity/UOM, operation pair and `qc_task_key = HOPPER-QC`.
   Enable QC, partial withdrawal, empty confirmation and cleaning for the pilot; sequence 1–4.
6. On each Resource form use **Print Permanent Resource QR → Print Permanent QR**. Attach
   the correct `CFG:RESOURCE:<PRSC name>` label to that physical resource. Existing HU labels
   can still identify material-run sources; use the new Resource QR for its control/QC dialog.
7. Configure active Employee-based operator profiles: filling and packaging operation/workstation
   scopes, Company scope, Start/Report permissions; QC responsibility and Task Start/Complete;
   independent supervisor Task Verify and Override for exceptions. People need valid Kanban
   operator sessions; individual ERPNext Desk accounts are not required to identify them.
   Terminal ERP permissions for existing production/stock actions remain as currently configured.
8. In the **Production Operator Panel → Operator Tools → Production Resources**, scan each
   Resource, **Confirm Empty**, explicitly enter/scan zero and reason, Confirm. Then scan again,
   **Confirm Cleaning**, reason, Confirm. New registration intentionally does not assume readiness.
9. Manually scan the filling Process Card. Its eligible empty resource choices appear.
   **Start Material Run** opens selection and source-material capture; choosing a resource
   previews it, Confirm reserves it. **Start Operation** remains a separate manual action.
   Report actual good/reject/material quantities through existing progress. Positive reported
   fill creates the exact occupancy QC Task and changes the board to Awaiting QC.
10. QC scans that permanent Resource and opens **Current Occupancy QC**, then uses existing
    Start, result, evidence and independent Verify actions. Packaging selects only a currently
    released resource from the same owning Work Order and reports actual withdrawals.
    Partial withdrawal retains the occupancy. After zero balance, confirm physical empty and
    cleaning as configured before the next fill; the next occupancy needs fresh QC.

## 5. Scanner and touch contract

Print command labels using the existing Operator command-label catalogue. Physical Resource
QRs remain identities, not command labels. All controls also have a touch dialog.

| Payload | Function |
| --- | --- |
| `CFG:CMD:RESOURCE_CONTROL` | Open current Resource control; then scan its permanent QR. |
| `CFG:CMD:RESOURCE_EMPTY` | Choose Confirm Empty, requiring explicit zero balance count and reason. |
| `CFG:CMD:RESOURCE_CLEAN` | Choose cleaning confirmation, after empty gate. |
| `CFG:CMD:RESOURCE_DISCREPANCY` | Report a discrepancy and block use. |
| `CFG:CMD:RESOURCE_HOLD` | Supervisor Maintenance Hold. |
| `CFG:CMD:RESOURCE_RECONCILE` | Supervisor verified-count reconciliation/hold clearance. |
| `CFG:CMD:RESOURCE_OUTFLOW` | Supervisor Sample/Loss/Reject/Residual outflow. |
| `CFG:CMD:RESOURCE_DISPOSE_QC` | Supervisor close QC of fully disposed, unconsumed material, without QC release. |
| `CFG:CMD:RESOURCE_QC` | Open exact current occupancy Process Task; it does not auto-start or approve QC. |

A command can open the dialog first; scan its Resource next. Within the dialog choose a
numbered action with `CFG:SELECT:1`–`10`, or its Resource command. For Record Outflow,
numbered choices become 1 Sample / 2 Loss / 3 Reject / 4 Residual. Use
`CFG:QTY:MATERIAL:<quantity>` (including `CFG:QTY:MATERIAL:0` for empty), then scan a reason,
then `CFG:CMD:CONFIRM`. `CFG:CMD:CANCEL` safely closes. Reasons may be entered by touch
or scanned from an approved reason label. Counts/outflows in this dialog use the displayed
balance UOM. No new tag, draw, withdrawal or operation is created merely by viewing/selecting.
Resource QC forms also use numbered visible fields: select the field, scan its value, then
Confirm/Cancel. QC Result accepts `Pass`, `Fail` or explicitly permitted `Conditional Release`;
checklist fields accept `1`/`0`; numeric fields accept their value or Material Qty after selection.
`CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS` page forms with more than ten fields.
Hidden dynamic fields cannot receive scanner values. Retest uses the same scanner-ready reason
and explicit confirmation flow. Approved sample/result/reason value labels can be prepared for
scanner-only work; they are input values, not automatic approval commands. Existing evidence
capture still uses its approved camera/upload interface. The existing scanner dialog safeguards
restore focus after success, error and cancellation.

## 6. Supervisor exception and recovery

| Situation | Controlled route |
| --- | --- |
| Wrong resource reserved; no progress | Cancel/release the unused Material Run through existing Material Run recovery. Confirm physical empty and cleaning gates. Never delete the reservation history. |
| Incomplete filling | Report only authoritative actual good/reject quantities through the existing run. That occupancy is then finalized; do not top it up. Cancel unused runs rather than entering invented output. |
| Capacity breach | Report is refused before write. Correct input or reserve another suitable empty resource; never increase occupied capacity to bypass it. |
| QC fail / missing verification | Packaging refused. Existing independent verification/retest actions and evidence remain required. |
| Samples, losses, rejects, residuals | Override-authorized outflow with reason and positive exact quantity. Existing WIP Rejected references the occupancy and changes canonical Fill.cleared_qty once. No extra ERP Stock Entry is created here. Reconcile actual ERP production losses using the owning process. |
| Whole failed fill disposed | Record full WIP outflows; no consumption/reservation may remain. An authorized independent verifier uses Close Disposed QC. Task becomes **Disposed**, retains actual Fail/Pending result and audit, never Pass/Completed; then physical empty/cleaning gates. |
| Incorrect consumption / quantity discrepancy | Report Discrepancy; use owning native production recovery/correction and investigate physical material. Clear Operational Hold only when recorded evidence and verified physical count agree. No arbitrary add-back or quantity overwrite endpoint exists. Unsupported correction remains blocked for office review. |
| Breakdown | Maintenance Hold. Supervisor verifies matching physical/recorded quantity and supporting production evidence before clearing. Other QC/production holds remain enforced. |
| Replacement equipment | Close material and empty/clean gates; deactivate old Resource, register a new physical identity. Old history stays linked. |
| Cancelled execution / closed Work Order | Release unused runs through existing cancellation/recovery. Positive material cannot silently move to a new Work Order or resource; dedicated resources reject legacy hopper carry/move/reconstruction. Resolve under the native owning workflow. |
| Failed transaction / response lost | Native transaction rolls back incomplete writes. Retry original stable request; if inputs changed, reload/rescan and review actual outcome. Do not issue another arbitrary outflow to compensate. |

`Close Disposed QC` cannot dispose already consumed material: this needs a wider quality/
production investigation. It checks full matching WIP Rejected evidence, zero reservations,
and a different verifier from any failed-result completer. Source Cycle hold release never
clears unrelated exceptions. Generic forms and TV credentials cannot perform these actions.

## 7. Board configuration and displays

Create **CFG Kanban Dashboard Profile**, **View Type = Process Synchronization Board**:

- `company` is required; `access_mode` must be **Read Only**.
- Filters: `sync_master`, `sync_production_line`, `sync_resource_type`, optional enabled rows
  in `sync_resources` (**CFG Kanban Dashboard Resource**) with `production_resource` and
  `display_order`. Explicit selections must match Company/filter and native reader scope.
- `sync_layout`: Resource Tiles, Horizontal Rows, List or Process Stages.
- `sync_tiles_per_page` 1–12, `sync_tile_columns` 1–4; pilot **4 and 2**.
- `sync_sort`: Resource Sequence, Next Action Priority or State Age. Process Stages groups
  by actual state while preserving configured order within each stage.
- `sync_text_scale` 75–150 plus Network Display's existing display scale; adaptive pagination
  reduces visible tiles with large text. All records remain reachable on later pages.
- `refresh_interval_seconds`: pilot **5**; existing other views retain their minimum 10.
  Board accepts 5–300; refresh slower than 30 seconds intentionally allows blank stale
  periods rather than keeping old readiness live. Validate real server load before 5-second
  rollout across many TVs.
- `sync_columns` uses existing **CFG Kanban Dashboard Column** visibility/order/weight/
  alignment/format controls. Approved fields only; Resource Name, Current Status and Next
  Action stay visible. Width weights apply to List; tile details preserve field order.
- **Reset Default Columns** initializes the approved set. **Load Pilot Status Rules** fills
  editable `sync_rules` (**CFG Kanban Resource Display Rule**). With no rows, built-in defaults
  apply. Each actual status can have label, colour, next action, responsible operation/team,
  priority and warning/critical waiting minutes. Rules change presentation, never state.
  Custom labels also show the actual state; colour is accompanied by text. Warning uses an
  outline and message, not flashing. Priority 0 sorts first.

Approved fields are Resource Name/Type, Current Status, Reported Material Quantity, Configured
Capacity, Reported Fill Percentage, Batch, Current Operator, Current Operation, Responsible
Department, QC Status, Next Action, Time in Current State, Waiting Duration, Blocking Reason,
Resource Cycle, Work Order and Physical Location. No arbitrary DocType field discovery.
Actual current operator uses native execution/QC attribution; idle resources show Not started.

| Built-in state | Colour | Default next action |
| --- | --- | --- |
| Available | Blue | Ready to fill |
| Reserved for Filling / Filling | Yellow | Start selected operation / finish and report filling |
| Awaiting QC / QC Testing | Purple | Scan/start QC / complete occupancy test |
| Awaiting Verification | Purple | Independent supervisor verification |
| QC Released / Ready for Consumption | Green | Select for packaging / consumption |
| Reserved for Consumption / Packaging Consumption | Teal | Start consuming operation / report actual withdrawal |
| Empty Confirmation / Cleaning Required | Orange | Confirm physically empty / clean before refill |
| QC Hold / Maintenance Hold / Reconciliation Required | Red | Do not use; controlled review |
| Unavailable | Grey | Review active configuration and identity |

Use **Open Saved Screen** for `/app/kanban-floor?profile=<profile name>`. In **Kanban Display
Manager**, assign the same profile to a browser-paired TV at `/kanban-display`. Pairing,
Company/approver access, revocation, heartbeat/render receipts and automatic recovery remain
the existing system. Filling/QC/packaging profiles can use different rule priorities and sort
by Next Action Priority while viewing the same resource facts. TV access remains read-only.

### Security and performance

The bulk provider reads native row and field permissions as the approving office user;
HTTP TV requests remain device-authenticated Guest. Company, linked occupancy, Fill, Process
Task, Cycle, Work Order, operation, run and type evidence must be readable. Missing required
evidence fails closed. Employee lookup retrieves only approved name/reference data; there
are no contacts, salary, credentials, private QC media or raw reporting payloads in the display.
Generic Office/ERP permissions and existing operational authorization are not overridden.

Resources are bounded to 50 per profile. Facts are batch-read, with no per-resource Employee/
QC/WO lookup. A shared site/user/profile/filter/revision cache uses a two-second TTL and
best-effort after-commit invalidation. Each hit rechecks native source permissions using
bounded lightweight queries; it does not rerun the heavy projection for every TV. Identical
profiles under the same approver share cache builds. Different authorization scopes never
share cached authority. Production load acceptance still needs real SQL/Redis timing.

Polling is jittered. Default freshness limit is 12 seconds at five-second polling, derived
as `min(30, max(12, refresh * 2 + 2))`, and capped by the device limit. Provider cache age
and conservatively the request round-trip are counted. TV and Floor clear resource readiness
on failed refresh or expired freshness, including a hung request. Hidden TV pages clear data.
A slow response cannot reset stale material to Live. No readiness is stored in browser storage.

## 8. Pilot acceptance guide and recorded results

Example people (use real active Employee/operator profiles; sample names are not created):
**Rafi** filling, **Lina** packaging, **Mei** QC, **Sara** independent supervisor, **Other**
unassigned/out-of-Company test identity. Use one Master `PILOT-HOPPER`, its existing open
Work Order, four physical resources and actual Item capacity in Stock UOM. Keep production
BOM/certificate/crew rules valid. No test fixture should be imported into live stock.

Record: site ___; Company ___; deployed Git revision ___; Master ___; Work Order ___;
Resource IDs ___; test date ___; filling/QC/packaging/supervisor Employees ___; reviewers ___.

| Test | Expected result | Offline development result | Live/site evidence |
| --- | --- | --- | --- |
| Four independent fills under one Master/WO | Four occupancies and four fresh QC Tasks; no duplicate WO | Pass | Pending |
| Manual reserve versus Start | Reserved state before Start; actual execution actor after Start | Pass | Pending |
| Two concurrent filling claims | One wins, one rejected; one native fill and occupancy | Lock/uniqueness contract pass; real SQL isolation untested | Pending: two separate DB transactions/tablets |
| Capacity/UOM mismatch | Reject excessive/incompatible quantity before posting | Pass | Pending |
| Two QC outcomes | Pass/verify releases exact contents; untested/failed stays blocked | Pass | Pending, including shared source-Cycle Hold |
| Independent verifier and authorized retest | Self-verification denied; attempt history retained | Pass | Pending |
| Part withdrawal | 8 reported, consume 3 → 5 remains, no refill | Pass | Pending, compare WIP/ERP references |
| Simultaneous consume claim / gate changed after reserve | Conflicting claimant denied; Start/Report rechecks hold/QC | Pass | Pending |
| Empty + cleaning | Zero reported balance alone does not bypass physical gates | Pass | Pending, actual hopper inspection |
| Next occupancy | Different occurrence/QC; no prior approval reused | Pass | Pending |
| Response loss / duplicate-submit | Exact request replays once; changed token payload refused | Pass | Pending, network interruption |
| Sample/reject/disposal | One traced WIP outflow; Disposed is not a QC Pass | Pass | Pending, operational/ERP loss review |
| Hold/reconciliation / cancelled reservation | No direct quantity inflation; required gates/history retained | Pass | Pending |
| Source Card closes | Valid released WIP remains available under its open WO | Pass | Pending |
| Alternate resource type | Dedicated tank uses same lifecycle | Pass | Pending physical/type validation |
| Floor/TV views and rules | Same facts, separate priorities, textual status and readonly controls | Pass | Pending two actual paired TVs |
| Cache/permission revocation | One bulk build; unreadable evidence cannot show empty/ready | Pass | Pending native user rules / Redis / Company restrictions |
| Network loss/hung request/slow response | Stale readiness cleared, automatic recovery | Pass | Pending real network/device |
| Scanner-only kiosk path | Identity → numbered choice → quantity → reason → Confirm/Cancel | Automated dispatcher pass | **Pending physical keyboard-wedge scanner in fullscreen; mouse/touch/keyboard prohibited** |
| Existing production/QC/Service/dashboard behavior | Existing lifecycle and readonly routes unchanged | Focused regressions pass | Pending normal ERP production and scheduled Service Task smoke test |

Automated verification in this development workspace:

- Python: 432 focused tests run, 430 passed, 2 intentionally skipped integration tests;
  includes 38 resource workflow and 12 board provider checks. No live Frappe/MariaDB transaction
  or S3 site was connected. In-memory concurrency proves lock/uniqueness contracts, not DB isolation.
- JavaScript: 14 resource scanner/touch checks, 10 resource renderer/freshness checks, existing
  material-run/hopper/service/display-manager tests. Native Frappe normal/RTL Sass pipeline:
  5 tests passed using temporary build dependencies; generated assets are not committed.
- Real headless Chrome: existing 18 network-display behavior checks plus 60 layout/scale/theme
  combinations across production, Sales, Service and Resource views; All four Resource layouts verified
  at 1920×1080, 3840×2160 and 1080×1920 at 100%/150%, in Light and Dark themes. Screenshots inspected locally.
- Two existing string-only regression expectations were updated to their already-current
  grouped toolbar and compound Company/workstation checks; operational behavior was not loosened.

These results do **not** close live production acceptance. Before any production/go-live
recommendation, Package L1 same-Company Transfer Kanban remains partially tested and must
be completed against `TEST_PACKAGE_L1_TRANSFER_KANBAN.md`, including recorded deployed
revision, audit evidence and approved exceptions. The resource pilot has the separate live
checks above. Do not mark them passed based on offline fixtures.
