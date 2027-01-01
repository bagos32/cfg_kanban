# Full Material Genealogy — verification and native acceptance

31 December 2026. Baseline revision: `4dc931ccb9000fa866ab37168eb3a7ae31e9e640`.
Implementation is prepared on the existing checkout/branch; no live site, stock, User permissions,
operator credentials, role assignments or ERP records were changed by development.

## Offline coverage

The actual authorization/traversal/projection/print code runs against isolated SQLite and native
permission/browser/session adapters. These tests are not substitutes for native Frappe execution.
`genealogy_fixture.py` loads the actual existing operator-session service; its stock resolver and
native permission calls are adapters. SQL adapters reject business writes; only normal operator
session activity refresh is permitted. Setup tests exercise the actual additive installer with
native permission-utility adapters.

- `test_genealogy_access.py`: native and mirrored roots/printing, strict mixed-role terminals,
  Company/Warehouse/Item limits, executor Read, role/bridge/Employee/browser denial, opaque
  continuation, reference protection, foreign A→restricted B→authorized C structure, independent
  consumption/Manufacture WO evidence, depth limits, escaping and no-store responses.
- `test_genealogy_evidence.py`: independent pending/posted certificate increments, exact claims,
  certificate set/revision/supersession history, frozen printed expiry/serial data, masked foreign
  source proofs, scope-limited certificate records, continuation, malformed snapshots, parent
  Table field levels, session/profile/executor/dated-role denial, narrowed operation mappings,
  ambiguous scans and preserved authorized pending Logistics views.
- `test_genealogy_setup.py`: Read only, existing mutation/other-role/higher-level preservation,
  no ERP stock-document/User/Employee/File grant, idempotence and rejection of unexpected utility
  changes.
- `test_genealogy_dates.py`: mixed/missing Date/Datetime sorting and fixed screen/print behavior.
- `test_genealogy_client.cjs`: late results, changed Employee/ERP user/route, revoked root,
  60-second expiry, fresh printing, safe native-reference navigation, cursors, existing command
  catalogue/global dispatch, numbered choices and Enter/Tab/camera/clear contracts.

The existing Hopper API fixture now supplies explicit read/section adapters for its WIP-only
wiring test. It continues using the actual WIP SQL query; actual genealogy authorization is tested
separately above. Original schema tests asserted the original five approved Page roles, shared fixed
print renderer and current evidence provider rather than removed private helper names.

**Original package offline results:** 36 focused backend checks and 16 focused client/command checks passed.
The selected broader backend run passed 439 cases with 3 native field-permission checks skipped
and the single verified baseline schema failure excluded (442 executed). JSON/Python/JavaScript
syntax validation and reviewed-change whitespace checks passed before application.

## Native acceptance — pending

Use an authorized development site and disposable test records. Record its installed ERPNext,
Frappe and CFG Git revisions, effective Custom DocPerm/Page Custom Role matrices, Company tree
permissions and test evidence before declaring acceptance. Do not test by changing live stock.

| Check | Required result | Result/evidence |
|---|---|---|
| Personal Stock User | Only native CFG Kanban Stock User and explicit Company A; no broad stock-manager role required to open and print A | Pending |
| Existing manager | Genuine unrestricted native manager retains scope; restricted manager still cannot read excluded Company/Warehouse | Pending |
| Shared terminal | Kanban Terminal shell opens, but no data/API/print without active Employee session | Pending |
| Mixed-role terminal | Adding direct manager rights does not bypass missing/expired Employee mirror | Pending |
| Employee mirrors | A-only mirror, valid dates, default-off genealogy flag enabled for A, private executor current Read; A works, B denied | Pending |
| Terminal ceilings | Employee A+B mirror with terminal limited to A cannot read B; warehouse/item/tag restrictions survive shares and altered API arguments | Pending |
| Current authority | Disable bridge/flag/role/Employee/profile/executor or expire session; reads/pages/prints denied; old screen cleared within freshness checks | Pending |
| Browser binding | Same operator token from another authenticated browser rejected; no native fallback | Pending |
| Foreign lineage | A→B→C history with A/C approved: B hidden, chain remains linked through non-clickable opaque marker; inspect response JSON and print, not just UI | Pending |
| Local sensitive fields | No rates, valuation, private authorization/credentials/media URLs or unnecessary personnel/notes/proof JSON in any DTO/print | Pending |
| Production | Separate consumption and Manufacture linked by exact recorded WO; Job Card from actual execution/Draw/ERP reference, not guessed by Item | Pending |
| Material quantity meaning | Input/output quantities and units separate; WO-scope use not falsely allocated to each output; untagged ERP rows clearly labelled | Pending |
| Certificates | Repack, same-tag increments, pending inputs, sets/revisions/revocation/supersession and printed expiry/boundary reports retain separate history | Pending |
| Expiry | Current tag expiry vs printed expiry vs certificate validity distinguishable; inherited values visible, foreign proofs masked; invalid frozen snapshots refused | Pending |
| Containers/serials | Current loaded identities and historical episodes/ERP serial memberships visible only within current Company/source/field scope | Pending |
| Logistics | Normal authorized Stock/Driver/Manufacturing roles retain their legitimate lookup/action flows; denied root returns no payload; permitted pending declaration still shown | Pending |
| Mutation matrix | Before/after matrices show only intended source Read; no new Stock Entry Create/Submit/Cancel/Delete, HU Write or native terminal grants | Pending |
| Direct API/reference | Alter root IDs/cursor/reference target; cannot read or open unrelated/foreign target; personal native forms require own Read; terminal form delegation rejected | Pending |
| Print | Fresh Page POST succeeds for native/mirror; credential never appears in URL; terminal native printview cannot obtain delegated data; fixed native PDF rechecks scope | Pending |
| Freshness/races | Switch Employee/User/route during slow scan/print, return from background tab, revoke access; late results cannot restore old facts; snapshots expire | Pending |
| Paging/performance | Over 100 tags and 50 history rows paginate; over-budget graphs/500-row print state limits; measure query counts/latency on representative production history | Pending |
| Kiosk scanner | Entire read/navigation/print initiation by wedge Enter and Tab, numbered choices/paging, camera and safe Cancel; no lost focus after success/error/cancel | Pending |

## Running the focused offline checks

From the checkout, use a Python/Node runtime available on the workstation:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest cfg_kanban.tests.test_genealogy_access cfg_kanban.tests.test_genealogy_evidence cfg_kanban.tests.test_genealogy_dates cfg_kanban.tests.test_genealogy_setup
node --test cfg_kanban/tests/test_genealogy_client.cjs cfg_kanban/tests/test_field_ui.cjs
```

## Broader baseline findings

The whole Node `.cjs` sweep, using the same existing exclusion for the outdated Supervisor Dispatch
fixture, reported 948 registered cases: 931 passed, 11 failed and 6 native-build-dependency skips.
All 11 failures were reproduced on the **unchanged baseline checkout** before applying this package:

- `test_direct_customer_return_ui.cjs`, `test_dispatch_fulfilment_ui.cjs`,
  `test_dispatch_recovery_ui.cjs`, `test_dispatch_review_ui.cjs`,
  `test_finished_certificate_ui.cjs`, `test_route_delivery_ui.cjs`,
  `test_vehicle_overview_ui.cjs`, `test_warehouse_fulfilment_ui.cjs`: extracted-function fixtures
  omit existing `active_loose_tag` / `active_reservations` or related enclosing state.
- Two `test_shared_operator_session_ui.cjs` cases omit existing `active_reservations`.
- `test_supervisor_route_changes_ui.cjs` lacks the existing short-close `supervisor` namespace.

The separately excluded `actual Supervisor Centre wiring filters Dispatch Approval...` fixture has
the same pre-existing missing Supervisor namespace. The old backend schema case
`test_supervisor_action_centre_exposes_visual_approval_queue` also fails unchanged because it
expects the prior direct `api.operator.approve_signal` literal rather than the current signal
client. These are recorded baseline issues, not a claim that the entire repository suite is green.
Native build checks requiring installed Frappe/esbuild are explicitly skipped, not passed.


## Permission migration correction — 31 December 2026

The reported migration failed in `genealogy_setup.ensure_genealogy` at its preservation guard.
The original test double supplied only Read for a newly added permission, whereas pinned Frappe
v15.69.2 `Custom DocPerm` defaults also enable Export. This correction does not remove the guard.

New `read_permission_fixture.py` executes the actual pinned v15 `setup_custom_perms`,
`copy_perms`, `add_permission` and `update_permission_property` bodies with isolated permission
persistence, Query Builder and validation-boundary adapters. The fixture defaults come directly
from the pinned framework metadata. Test fixtures include source/license attribution and never
fetch code at runtime. They are not a full installed Bench or live-site acceptance test.

`test_genealogy_setup.py` now checks:

- The old native add helper creates Export=1 and changes the protected signature.
- The corrected path explicitly enables only Read on new Genealogy rows.
- Existing matrices, mutations, owner and higher-level rights remain unchanged.
- A native existing-row update changes only the exact intended Read; whole-matrix validation is
  not invoked. Inventory Viewer Read/Report uses the same explicit flag path.
- Repeated setup is idempotent with no duplicate rows or repeat writes.
- Adversarial metadata defaults cannot activate additional rights on a new row.
- An unintended late flag change or insert/update hook failure triggers rollback of all grants
  and the newly created Role in this Genealogy invocation, retaining the guard and prior data.

Inventory Viewer setup tests use the shared helper and continue verifying no new generic Export,
transaction permissions or User role assignments, other-role preservation and fresh-only report
controls. Existing unrelated rights are not automatically revoked by this correction.

Native acceptance remains pending: run the corrected migration on `site1.local`, retain the
installed Frappe revision, compare effective permission rows before/after, confirm a retry makes
no further rights changes, then repeat native/mirrored genealogy view/print tests. No live stock
or permission edits were performed by development.


Correction verification: **15 targeted installer checks passed**. The selected wider backend suite
executed 448 cases: **445 passed, 3 native-only checks skipped**, with the same documented
pre-existing Supervisor schema literal test excluded. The native migration on the reported
server has not been rerun by development. No frontend or runtime genealogy authorization policy
was changed by this correction.


## Driver Full Genealogy and shared master Read — 31 December 2026

Approved extension: native and Company-scoped mirrored **CFG Driver Route Operator** can view
Full Genealogy and use its fresh fixed print. **HR Manager alone does not qualify.** This is a
read capability; no Stock Entry mutation, tag update or stock adjustment right is introduced.

The original mirrored Reader omitted authenticated **All / Desk User** common-master Read,
which could reject an otherwise authorized tag where, for example, UOM Read came from All.
The corrected Reader adds only the login's enabled baseline Read roles after a current scoped
mirror matches. It still independently checks executor document/field Read, qualifying genealogy
role, bridge capability, Company/Warehouse/Item/Batch/tag ceilings and valid Employee session.
Terminal Stock/Manager business roles cannot supply missing Employee rights.

The additive installer now supplies Read for both approved Stock/Driver source matrices. New rows
explicitly zero unrequested flags; existing mutations, owner and higher-level permissions remain
unchanged. Custom Page overrides append Driver only and retain existing members. The whole feature
savepoint also restores Page membership on failure. It assigns no role to a User or Employee.

`test_logistics_stock_read_access.py` executes the actual Reader and Logistics lookup with isolated
native/SQLite adapters. Optional certificate/activity displays are separate adapters. Coverage
includes Driver native/mirrored root and print, exact production/certificate evidence, HR-only
denial, terminal-without-Employee denial, dated/disabled/context-limited mirrors, independent
executor/field/Company/Warehouse/User Permission checks, fresh revocation and no business writes.
The reported STK0188 shape is tested as registration only, never activated stock, with a foreign
issued Company denied. Existing certificate-projection tests explicitly isolate their authorized
root; real lookup/root security is exercised in the new integration tests.

Installer regressions include Driver mutation/owner/higher-level preservation, idempotence,
protection against leaked Export/Submit flags, rollback of late failures and preservation of
custom Page roles. Schema coverage expects six Page roles including Driver. Existing UI tests
exercise Employee-bound API arguments, race/revocation clearing, fresh printing, field navigation,
Enter/Tab, numbered choices, camera, Cancel and focus contracts; no frontend controls were changed.

**Latest focused results:** 143 backend checks, one Page/schema check and 38 UI/scanner checks
passed. These are offline tests, not native migration, browser hardware or production acceptance.
Existing broader baseline findings above remain historical and were not rerun as an all-suite claim.

Run the focused checks from the checkout:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest cfg_kanban.tests.test_logistics_stock_read_access cfg_kanban.tests.test_genealogy_access cfg_kanban.tests.test_genealogy_evidence cfg_kanban.tests.test_genealogy_dates cfg_kanban.tests.test_genealogy_setup cfg_kanban.tests.test_stock_certificate_view cfg_kanban.tests.test_inventory_viewer_setup cfg_kanban.tests.test_inventory_report_access cfg_kanban.tests.test_inventory_report_routes cfg_kanban.tests.test_doctype_schema.TestDocTypeSchema.test_material_genealogy_explorer_is_read_only_and_printable
node --test cfg_kanban/tests/test_genealogy_client.cjs cfg_kanban/tests/test_stock_certificate_view_ui.cjs cfg_kanban/tests/test_field_ui.cjs
```

### Native Driver acceptance — pending

Record the deployed Git revision, ERPNext/Frappe versions and before/after effective matrices.
Use controlled dev identities/stock; do not change production stock to test viewing.

| Check | Required result | Result/evidence |
|---|---|---|
| Native Driver | Driver with Company A and source Read opens/prints A without Stock User/Manager or HR; B denied | Pending |
| Mirrored Driver | Kanban Terminal plus active Employee with Driver A mirror and enabled A genealogy bridge opens/prints A; no native Driver grant on the terminal required | Pending |
| HR isolation | HR-only native User and HR-only Employee mirror cannot obtain genealogy, even on a terminal with native Driver/manager roles | Pending |
| Company/context limits | Foreign Company/root/print/direct API denied; Warehouse/Item/Batch/tag/field constraints and unknown narrow scope remain enforced | Pending |
| Shared master Read | Actual All/Desk User UOM Read works with a qualifying mirror; missing mirror/executor Read still denies | Pending |
| Page override | Existing custom Page members remain; Driver is appended once and repeat migration adds no rows | Pending |
| Effective permission matrix | Only approved source Read is added; existing Stock/Driver mutations unchanged; no new Stock Entry rights, User role assignments or HU Write | Pending |
| Reported Employee | HR-EMP-00044 on saba@fzd.alz-group.com reidentifies after hard refresh; current Wasilah Driver mirror works; HR mirror needs no change | Pending |
| Unused label | STK0188 shows permitted registration only; no HUT/stock/genealogy is fabricated or activated | Pending |
| Scanner and revocation | Actual kiosk scan, Full Genealogy, linked-tag navigation, paging, print, Cancel and operator switch keep focus and current permissions | Pending |
