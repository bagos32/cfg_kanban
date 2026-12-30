# Operational Inventory Balance — authorization audit and minimum safe plan

**Status: historical authorization audit; approved implementation follows below. Native acceptance is pending.**

**Implementation follow-up:** The owner approved this proposal. Guide 3.00 implements the dedicated
Viewer role, native source scope and fresh-only report/export controls; native acceptance remains
pending. See [setup and exact implemented behavior](USER_GUIDE_INVENTORY_VIEWER.md) and
[acceptance record](TEST_INVENTORY_VIEWER.md). The audit and baseline evidence below are retained
as the historical review; they describe the code before this correction.

Repository reviewed: `09f65c9d1d64d504f4935de54a5c9a18f8cc166c` — Add Certificate Item Barcode verification.
The current report is **558 lines**, rather than the 546 lines in the request. All its functions,
the JavaScript/Report metadata, delegated hopper query, relevant permission bridges and native
report execution paths were inspected. No application code, permissions, users or live records
were changed for this audit.

## 1. Decision supported by the audit

**Proceed to review a dedicated read-only role plus authorization correction together. Adding a
Report role or Handling Unit Read alone is insufficient.**

The application report has no independent authorization boundary. Its Company/Warehouse predicates
come from caller filters. Standard Frappe does provide additional filtering, but that does not make
this report safe: totals are calculated before filtering, and prepared results take another path.

For `HR-EMP-00071`, the supplied native-access failure is consistent with the code. A mirrored
`CFG Kanban Stock User` assignment is not a native ERPNext role assignment. No existing
Operational Inventory Balance report adapter consumes that mirror. This package should provide an
explicit native **CFG Kanban Inventory Viewer** role, scoped using independently checked permissions,
while leaving existing Company-scoped Kanban bridges unchanged.

The role must not copy Stock User, CFG Kanban Stock User or Stock Manager permissions.

## 2. Evidence and limitations

The Employee's live permissions and the mutation rights of the live stock roles are **user-verified
facts**, not permissions queried from production during this audit.

The external execution review used official **Frappe v15.69.2** source, matching the earlier supplied
application versions. No installed Frappe Bench was available in this checkout. The current site's
exact framework revision, effective Custom DocPerm/Custom Role records, other installed-app hooks,
shares, User Permissions and Prepared Report settings remain live-site verification items. The
findings below distinguish repository behavior from that framework reference; they do not claim
that every deployment has identical customizations.

### Repository references

| ID | Source | Relevant evidence |
|---|---|---|
| R1 | [Report Python](../cfg_kanban/cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.py#L6) | `execute`, raw queries, comparison calculations, summaries and delegated WIP. |
| R2 | [Report metadata](../cfg_kanban/cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.json#L1) | Script Report; Handling Unit reference; five native roles; no persisted filter definitions. |
| R3 | [Report JavaScript](../cfg_kanban/cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.js#L1) | Optional filters, client Warehouse suggestions, drill-down and reconciliation button. |
| R4 | [Hopper inventory](../cfg_kanban/services/hopper_inventory.py#L6) | Separate raw SQL for Operation WIP, with caller-derived Company/Warehouse filters. |
| R5 | [Permission hooks](../cfg_kanban/hooks.py#L229) | Bridge masks require their private actor context; no native report override is registered. |
| R6 | [Mirrored-role decisions](../cfg_kanban/services/permission_bridge_model.py#L37) | Role selection requires an explicit Company, active assignment and applicable dates/scope. |
| R7 | [Bridge boundary](../cfg_kanban/services/permission_bridge.py#L1) | Dedicated adapters; no automatic native User/Role grants. |
| R8 | [Native read helper](../cfg_kanban/services/display_read_access.py#L21) | Existing permission-aware query/field-check pattern that can be reused without a new dashboard engine. |
| R9 | [Saved Stock Balance authorization](../cfg_kanban/services/stock_balance_floor.py#L167) | Native Company/Warehouse/Item/Bin checks and completeness checks already exist in a different provider. The audited report does not call it. |

### External execution layer: present, but insufficient

In the inspected [Frappe query-report implementation](https://github.com/frappe/frappe/blob/v15.69.2/frappe/desk/query_report.py):

- `get_report_doc` checks native Report eligibility and the reference DocType's Report permission.
- `generate_report_result` runs the script, then filters result rows using linked-DocType match
  rules. It returns the script's `report_summary` unchanged.
- `validate_filters_permissions` checks persisted Report filter metadata; the repository defines
  this report's filters in JavaScript instead.
- `run` accepts a separate `user` argument for filtering. This reference implementation does not
  bind it to the authenticated user at entry. Authorization in the correction must use the real
  session identity regardless of that parameter.
- CSV/Excel export checks native Export permission, then uses `run`; the report module's `execute`
  is not itself whitelisted. Export inherits report-path deficiencies.
- Prepared-result retrieval can return saved data without invoking the report or filtering it again.

The [Report controller](https://github.com/frappe/frappe/blob/v15.69.2/frappe/core/doctype/report/report.py)
uses native roles and permits Custom Role overrides. Its Script Report timer can enable prepared
mode after 15 seconds; a JSON setting of `prepared_report = 0` alone is therefore inadequate.

[DatabaseQuery](https://github.com/frappe/frappe/blob/v15.69.2/frappe/model/db_query.py) applies native
role/User Permission rules in permission-aware queries. Its `as_condition=False` match-list route
does not include arbitrary permission-query-hook SQL. This is another reason not to treat the
report post-filter as a complete replacement for authorized source reads.

The [Prepared Report implementation](https://github.com/frappe/frappe/blob/v15.69.2/frappe/core/doctype/prepared_report/prepared_report.py)
stores results in a private attachment. Normal lookup uses owner/filter/report references, while
the separate attachment endpoint checks Prepared Report Read. Its non-manager check concerns report
availability, rather than revalidating each saved inventory row. Cache use and file access need
their own current-scope controls; old data must not be treated as newly authorized.

## 3. Complete report-path audit

All SQL filter values are bound parameters. The defect is missing authorization, rather than a
demonstrated SQL-injection issue.

| Component | Current behavior | Authorization gap / required correction |
|---|---|---|
| `execute`, lines 6–90 | Builds posted summary, reads ERP Bin and all active tags, adds pending and WIP, returns summary cards. | No session/role/source-scope resolution before reads or aggregation. Resolve one trusted authorization context first. |
| `_conditions`, lines 118–144 | Filters active, non-container HUs; optional Company, Warehouse, Item, UOM, quality and certificate conditions. | These are search filters, not allowed values. Add independently verified Company/Warehouse pairs and source-row predicates even for blank filters. |
| `_material_run_join`, lines 94–115 | Aggregates active/unposted draw balances by source HU. | No authorization checks. Bound it to authorized sources; ensure a missing permission does not turn a real hold into a false zero. Preserve current double-reservation arithmetic. |
| `_tag_detail_data`, lines 147–243 | Separate posted detail query, container labels, inherited certificate fields; merges pending; adds WIP. | Detail cannot rely on summary filtering. Authorize HU and referenced container/certificate data before selection; retain the same scope for merged rows. |
| ERP Bin comparison, lines 72–87 | Reads `Bin.actual_qty` by Item/Warehouse. A second SQL query totals all active tags by Company/Warehouse/Item. | Neither is a permission-aware read. Verify Warehouse ownership, Item and Bin access, and complete eligible tag visibility before comparisons. |
| `_pending_conditions`, lines 365–386 | Optional `p.company` / `run.output_warehouse` and other search filters; excludes incompatible status/quality selections. | Build trusted scope independently; validate Progress and Run permissions and their Company/warehouse consistency. |
| `_pending_summary_rows`, lines 246–297 | Aggregates recorded certificate progress and result-set metadata. | Pending material has no guaranteed active HU. Its authorization must cover the actual Progress/Run sources, not just posted tags. |
| `_pending_tag_rows`, lines 300–362 | Lists pending/existing tag IDs, quantities, Batch and certificate metadata. | Apply the same pending scope before grouping, including when a pending addition is merged into an existing HU row. |
| `_operation_wip_rows`, lines 534–538 | Delegates to `hopper_inventory.report_rows(filters)`. | Merely changing the report's main `_conditions` misses WIP entirely. Pass the trusted context to the delegated query. |
| `hopper_inventory._rows`, lines 6–47 | Uses `fill.company`, HU's current Warehouse, Work Order/Item/source-operation joins; raw SQL. | Optional caller filters only. Enforce authorized Company/Warehouse pairs plus relevant Fill/HU/WO/Item permissions and consistent ownership. |
| `_columns`, `_tag_detail_columns`, `_wip_columns` | Declare Link and quantity/certificate columns. | Link formatting is not document authorization. Opening linked forms must retain native permission checks; displayed source fields also need permission. |
| `_summary`, `_tag_detail_summary`, WIP summaries | Compute counts and UOM-specific totals from the supplied rows. | Currently see the full raw dataset. Compute them only from fully authorized rows; never return global counts after hiding rows. |
| Client filters, R3 lines 2–22 | Company and Warehouse optional; Warehouse dropdown narrows by selected Company. | Browser suggestions can be changed or omitted. Validate Company/Warehouse ownership and permission server-side. |
| Tag drill-down, R3 lines 37–63 | Copies row values into editable filters and reruns Tag Detail. | No independent access token or trusted scope; direct detail requests must pass the same server boundary. |
| Reconciliation button, R3 lines 25–31 | Shows only when the native boot data allows reconciliation creation. | Keep the existing check. The Viewer role must grant no reconciliation Create or stock mutation rights. |
| Exports/direct report API | Standard Frappe routes; no report-specific adapter found. | Enforce real-session scope before returning rows, totals or exports; test manipulated filters, `user`, column customization and custom report derivatives. |

The default operational display can include WIP even when a caller has not explicitly selected
`Operation WIP`. Every data-producing branch must therefore be covered in the same change.

## 4. Findings by priority

1. **High — summaries can expose unauthorized Companies' quantities/counts.** Native row removal
   happens too late to correct the report's summary cards. This was reproduced locally using actual
   report SQL and actual framework result functions with explicit Company-A permission fixtures.
2. **High — there is no authorization-bound query scope in any report branch.** The framework
   reference's separate filtering identity, optional filter metadata and saved-result path make an
   assumption of complete external enforcement unsafe. Runtime exploitability on the live site
   depends on its installed framework and customizations; no live probing was performed.
3. **High — a main-query-only fix would leave pending certificates and hopper WIP unprotected.**
   Both have separate SQL paths. Comparisons and aggregate cards need the same scope too.
4. **Access correction — mirrored-only report denial is expected.** The five native Report roles
   and existing HU permissions do not include the proposed Viewer role. A mirror on an Employee
   does not satisfy those native gates. This is not a reason to add a stock mutation role.
5. **Deployment concern — effective permissions can differ from JSON.** Custom DocPerm and Custom
   Role records must be inspected and preserved. Simply shipping a new standard permission row may
   not alter the site's effective matrix.

## 5. Minimum safe implementation proposed for approval

### A. Native read-only access first

Create **CFG Kanban Inventory Viewer** and add it to this Report's allowed roles. Preserve all five
existing roles and their existing authorized behavior. Assign the new role to approved ERPNext
Users explicitly; do not assign it automatically from Employee mirror rows.

Proposed permission policy:

| Permission surface | New role grant |
|---|---|
| This Report | Explicit report eligibility. |
| CFG Kanban Handling Unit | Read + Report only. |
| Company, Warehouse, Item, Bin | Necessary Read for authorized source resolution and ERP quantity comparison; no mutation. |
| UOM, Batch, CFG Process Certificate Set | Minimum native reference/source Read or Select appropriate to displayed fields and link behavior. |
| CFG Kanban Operation Material Draw | Read of authorized reservation sources where its quantities are included. |
| CFG Certificate Process Progress / CFG Process Certificate Run | Read needed for the pending branch. |
| CFG Kanban Operation Hopper Fill / CFG Kanban Hopper Carry In / Work Order | Read needed for the WIP/provenance fields. Other planning-source reads are added only if a returned field requires them. |
| Stock Entry and Stock Entry Detail | **No new permission**, including no Create, Write, Submit, Cancel, Delete or Amend. |
| Export, Print, Email, Import, Share | No new grant by default. Existing separately authorized exports must still be scoped. |
| User, Role, permission setup and reconciliation controls | No new grant. |

A branch cannot query through missing native Read/field permissions. Report/source permission
failures must be clear; they must not appear as zero stock. Finalize the exact Read/Select field
matrix against effective native metadata during implementation, rather than copying another role.

Native DocType Read also permits the corresponding normal document views at the granted field
levels. It is not a report-only field mask; hidden fields are not a security boundary. Review these
read exposures with the role matrix. If strictly report-only access is required instead, that is a
different authorization design and must be approved explicitly.

For Viewer-only accounts, require explicit approved Company User Permissions during setup.
Warehouse allowances narrow them further when configured. An absent allowance must not accidentally
become an unrestricted new Viewer. Existing managers retain genuinely unrestricted native access
where their effective permissions allow it; a manager role name must never override an actual
Company/Warehouse restriction.

Frappe permissions are additive. The new role cannot revoke mutation rights already granted by
other roles, shares or customizations. Acceptance must use a normal user with only the Viewer and
required basic Desk access, and separately audit any additional roles on the intended account.

Use additive, idempotent permission setup that preserves the existing effective matrix, including
Custom DocPerm/Custom Role overrides. Never replace all site permissions with app defaults.

### B. One reusable server-side read authorization context

Suggested new module: `cfg_kanban/services/inventory_report_access.py`.

1. Resolve the authenticated ERP user from the server session. Reject Guest. Do not let request
   fields, another username, `can_override` or `view_all_responsibilities` supply ERP authority.
2. Verify native Report eligibility, HU Read/Report and the source/field rights required for the
   selected view. Reuse the permission-aware read patterns in R8/R9.
3. Derive authorized Companies, Warehouses and Items independently of caller search filters.
   Respect User Permission applicability, Warehouse tree rules, record/field permissions and
   denial hooks. A Company list alone is insufficient when a restriction applies specifically to
   HUs or another source DocType.
4. Intersect requested filters with the verified scope. Blank means all authorized values.
   Explicit unauthorized or contradictory values fail with a permission message. Empty authorized
   scope produces a denial/empty authorized result, never an omitted SQL restriction.
5. Preserve Company/Warehouse **pairs** and validate Warehouse ownership. Do not create a Cartesian
   product of independently allowed Company and Warehouse names. Decide warehouse-less operational
   records explicitly: they cannot evade a Warehouse restriction by being blank.
6. Pass this server-created context to every query builder. Obtain eligible source rows through
   native permission-aware reads, then apply parameterized restrictions **before aggregation**.
   Paginate/bound scope enumeration explicitly; a default 20-row list limit must not silently cut
   off authorized records. Do not use `ignore_permissions=True` or a browser user switch.

### C. Cover all data branches and keep accounting semantics

Wire the same context through `_conditions`, `_tag_detail_data`, `_pending_conditions`, both pending
queries, `_operation_wip_rows` and the report-specific hopper query. Bound Material Run aggregates
and ERP Bin/all-tag comparisons as well. Native checks must cover displayed container/certificate
references and relevant Work Order data.

Resolve authorization before reading or summing quantities. Compute summary cards from the fully
authorized final dataset, including all native restrictions relevant to the canonical report view.
Custom column/order requests cannot remove security predicates or introduce unapproved source data.

Preserve the current meaning of **All Active Tagged** across quality/certificate groups within its
authorized Item/Warehouse scope. Do not compare a permission-truncated tag subset with a complete
ERP Bin and label the difference “untagged.” If complete comparison access cannot be established,
mark that comparison unavailable or deny it with a clear explanation.

WIP uses Fill Company and the current HU Warehouse. Validate their ownership/consistency and the
linked source scope; do not accept a Company-A fill pointing into a Company-B Warehouse as valid
Company-A visibility. Keep other authorized hopper snapshot callers working: the change belongs at
the report adapter, not an indiscriminate global restriction on all private hopper reads.

No stock movements, reservation releases, certificate settlement, ERP balances or genealogy
calculations are to be modified by this package.

### D. Close entry-point, export and cached-result gaps

**Recommended first package: fresh results only for this report and its derived Custom Reports.**
This is the smallest proposed cache policy; it deliberately defers prepared-result reuse while
retaining authorized managers' fresh report access.

Use narrowly targeted adapters for native report run/export and prepared-result generation/read/
download entry points. Delegate unrelated reports unchanged. They must preserve native Report,
Read and Export gates, bind the real actor, and invoke the protected provider. Reject a foreign
filtering username. Native authorized CSV/Excel exports use the same freshly authorized data;
the Viewer has no Export grant by default.

Do not serve existing prepared results for this report as current inventory, or allow an explicit
Prepared Report ID to bypass the fresh provider. Include prepared attachments and their private
file access in the boundary. Keep saved records/files for audit; do not delete history. Prevent new
prepared generation for this report until permission-versioned caching is separately designed.
Disabling one UI option or setting one JSON flag is not enough because of native auto-promotion.
The report's UI/metadata response must also keep the normal user flow on fresh execution, so a
server-side rejection of prepared mode does not leave the report unusable.

Resolve derived report identity server-side. These guards and their compatibility with other
installed-app overrides need native verification before the new role is enabled. No global Frappe
monkey-patch or replacement dashboard/report engine is proposed.

### E. Preserve mirror boundaries

The minimum package is **native report access using an explicitly assigned read-only role**.
For the affected Employee, configure that role on her approved ERPNext User and configure its
Company/Warehouse scope. Leave her mirrored operational roles intact.

Do not make mirror assignments appear in `frappe.get_roles`, create native stock-role grants, or
turn an enabled Company bridge into permission for arbitrary reports. Existing Supervisor,
Driver Route, dispatch and other fixed adapters keep their current Company/session/executor checks.

A shared terminal's native report scope belongs to its ERP login; scanning an Employee does not
automatically narrow a native report. If mirror-only per-Employee access to this report is also
required, approve a separate fixed read-only adapter that validates the real operator session,
Company assignments, effective scoped mirror Read and executor permissions. It can reuse the same
provider/context contract, but must not elevate the terminal's native ERP permissions. No such
report adapter exists in the audited code today.

## 6. Validation already performed

The reviewed revision, characterization outcomes and test limitation are recorded in this document.
Source fingerprints are retained below for comparison with the audited checkout.

- **13 local characterization checks passed** using the actual report SQL against an isolated
  SQLite two-Company fixture and selected actual Frappe v15.69.2 result functions. Explicit
  permission adapters supplied Company-A match metadata.
- In Summary and Tag Detail, raw queries returned A and B. Native matching removed B's rows, but
  posted, pending and WIP summary counts remained 2. Requesting only B returned no visible rows
  while retaining B's summary quantities. A separate unrestricted filtering-user fixture returned
  both Companies. ERP comparison queries read both Company/Warehouse pairs before filtering.
- These checks characterize the current defect. They are **not native permission, export, cached
  file, or live-site exploit tests**.
- **28 unique existing offline material/report/candidate/WIP tests passed.** One unchanged Logistics
  lookup fixture could not run without an installed `frappe` module after importing its certificate
  details service; it was excluded from the final offline selection. No existing test or app code was altered.

## 7. Required acceptance after implementation

All results below are **pending**. A passing offline fixture does not close native acceptance.

| Test | Required result |
|---|---|
| Viewer-only normal ERP user | Opens the report and permitted views without a Stock User/Manager grant. |
| Native stock mutation | Create, Write, Submit, Cancel, Delete and Amend Stock Entry fail; no document or stock changes occur. |
| Blank filters | Only authorized Companies/Warehouses/Items and their counts/totals are returned. |
| Manipulated filters | Company B, another Company's Warehouse, malformed values and contradictory pairs cannot widen scope. |
| Warehouse-specific rights | A user limited to one Warehouse cannot see another Warehouse of the same Company; tree/applicable-for rules are honored. |
| Tag Detail and drill-down | Direct detail requests, links, container/certificate fields and inherited fields use the same authorization. |
| Pending certificates | Progress/Run joins, merged pending additions, counts and quantities stay in scope. |
| Operation WIP | Default inclusion and explicit WIP view obey Fill/HU/Warehouse/WO scope and ownership checks. |
| ERP comparisons | Bin quantities and all-tag totals cover the same complete authorized Item/Warehouse scope; incomplete access does not become a false zero/difference. |
| Direct API and customizations | Manipulated filtering username, columns, saved custom reports and direct native APIs cannot widen scope. |
| CSV/Excel | Viewer export is denied by default. A separately authorized exporter receives only permitted rows, fields and aggregates. |
| Prepared data | Explicit saved-result IDs, other owners' results, stale-scope results, generation, attachment download and private file paths cannot bypass current scope. |
| Permission changes | Revocation affects the next report request/export; no stale saved result restores access. |
| Managers | Unrestricted authorized managers see their intended scope; restricted managers remain restricted. |
| Mirrors and terminals | Mirror-only users do not gain native report/HU/Stock Entry rights; supported existing Company-scoped bridges still work. |
| Role setup and migration | Existing effective manager/site permission rows survive; only the approved new read-only grants are added. |

Use an isolated development site, normal non-Administrator test accounts, Company A/B and at least
two Warehouses in A. Record the deployed revision, framework version, effective roles/User
Permissions and positive/negative results. Check rows **and** report summaries and downloaded data.

## 8. Live checks needed before finalizing implementation

Confirm the installed Frappe/ERPNext revision; effective Report roles/Custom Role and persisted
filters; effective source DocPerm/Custom DocPerm and field levels; intended Viewer Company/Warehouse
allowances; relevant shares/other-app hooks; prepared-report status, existing saved results and
their attachment access; and existing exporter rights. This audit does not require stock changes.

**Review decision requested:** approve native read-only Viewer access, one authorization context for
all report branches, and fresh-only report/export handling for this initial package. A mirror-only
report adapter and permission-versioned prepared caching remain separate scope decisions.

## 9. Audited source fingerprints

SHA-256 values at the reviewed revision; these files were unchanged by the audit.

| Repository path | SHA-256 |
|---|---|
| `cfg_kanban/cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.py` | `ac801819b712f229f2581409c17021b96673cc4013884c8af412a2ac179ed75d` |
| `cfg_kanban/cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.js` | `6e2b498605818d423bcdb30bdc5c6b18bfebd0cb6acfa390f49a7211408cc2ab` |
| `cfg_kanban/cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.json` | `1d50e058e08927853e1ff4b875ac2808fefa4f6d49777eab5ec2454c804cd7c2` |
| `cfg_kanban/services/hopper_inventory.py` | `5b7dc79a7e7b100ed8558048fa0596f2817a5d07d440f7940379849d5d78f5a6` |
