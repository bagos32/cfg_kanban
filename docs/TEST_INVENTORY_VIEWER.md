# Inventory Viewer — acceptance record

Implementation: Guide 3.00. Native result: **Pending**. Do not record this package as production
accepted from offline tests. Owner deployment and normal-user checks are required.

## Record the environment

Record the deployed Git revision, Frappe/ERPNext versions, installed Report/File/Prepared Report
overrides, actual storage backend, test ERP users, effective role matrices and User Permissions.
Use an isolated development site and normal non-Administrator accounts. Keep live records untouched.

Set up Company A and B, Warehouses A1/A2 and B1, the same test Item, posted tags, pending
certificate output and Operation WIP in both Companies. Use an explicit native Viewer-only user
for A/A1; a native manager with A restrictions; an authorized unrestricted manager; a mirror-only
Kanban terminal; and an exporter with an approved native HU Export grant. Verify stock through
ERPNext before and after testing. Reads/denials must create no inventory transaction.

## Mandatory native checks

| Check | Expected | Result |
|---|---|---|
| Migration repeated twice | One role/permission row per approved combination; other role matrices/Custom Role members unchanged; no User role assignments. | Pending |
| Viewer opens native report | Read succeeds without native Stock User/Manager or mutation grants. | Pending |
| Missing Company setup | Viewer-only user is denied with a setup message, rather than reading all Companies. | Pending |
| Stock Entry actions | Effective Create/Write/Submit/Cancel/Delete/Amend are false for Viewer-only user; direct native API attempts are denied. Test against disposable fixtures and roll back. | Pending |
| Blank filters | Only A/A1 data and its counts/totals appear in both Summary and Tag Detail. | Pending |
| Manipulated Company/Warehouse | B/B1, A/A2, contradictory pairs, lists/operators and malformed values cannot widen scope. | Pending |
| Warehouse tree permissions | Native allowed descendants work; excluded children do not; explicit Company/Warehouse ceilings survive document sharing. | Pending |
| Native source/field restrictions | Unreadable source rows/fields are not exposed. Optional figures are unavailable with notice, not zero. | Pending |
| Pending certificates | B's pending IDs, certificate details, quantities and counts are absent; merged pending additions cannot cross Company/warehouse ownership. | Pending |
| Operation WIP | Default and explicit WIP views obey Fill/HU/WO/Item scope; inconsistent current Warehouse/Company is excluded. | Pending |
| ERP comparison | Native Bin actual, complete tagged total, untagged and excess correspond only to the same authorized Item/Warehouse scope. Partial tag visibility produces unavailable comparisons. | Pending |
| Reservation visibility | Hidden/unreadable unposted draws produce unavailable operational figures; no false available quantity or summary card. Authorized arithmetic is unchanged. | Pending |
| Direct report API | Foreign `user`, explicit prepared-result ID, unsupported field/column and canonical-name spelling variants cannot bypass the scope. | Pending |
| CSV/Excel | Viewer default Export denial; separately authorized exporter gets fresh A/A1-only rows/fields. Repeat for Summary/Tag Detail, blank filters and revocation. | Pending |
| Prepared results | Generation, saved-result opening, queue listings, owner/share read, attachment/private download, ZIP/content and same-URL/hash aliases cannot expose old results. | Pending |
| Audit retention | Protected Prepared Report and original file deletion are denied; native prepared cleanup skips them and still handles unrelated reports. Retained bytes/history are unchanged. | Pending |
| Legacy public file | Native File privacy correction retains content/hash and adds its audit comment; verify actual storage URL/access, including the former public path. | Pending |
| Slow report | Native auto-promotion does not create prepared mode or a result attachment; UI continues on fresh reads. | Pending |
| Native internal Report reads | Internal `Report.get_data` uses current real-user scope and fresh results. Background callers must execute under their real authorized owner, not request an impersonated username. | Pending |
| Managers | Existing independently authorized managers retain their scope and unrelated report access; restricted managers cannot see B. Missing native source rights are explained without a bypass. | Pending |
| Unrelated reports/files | Existing APIs, custom controllers, private file storage and native exports retain prior behavior. | Pending |
| Dedicated report eligibility | Viewer alone does not gain unrelated HU reports via empty role lists. | Pending |
| Mirrors/shared terminals | No native User/Role grants from Employee mirrors. Existing Company-scoped Supervisor/Driver/dispatch bridges still operate within their existing ceilings. | Pending |
| Revocation | The next read/export honors updated Company/Warehouse/field permissions; old prepared records cannot restore earlier access. | Pending |

For stock mutation denials, inspect both native effective flags and actual controlled API denial on
disposable fixtures. Adding a read-only role does not revoke rights from other native roles or
customizations; do not use Administrator to prove these denials.

## Offline verification record

New feature suites:

- `test_inventory_report_access.py`: actual scope builder and report SQL on SQLite with explicit
  native permission-compiler/field adapters. SQL restricts scope before grouping.
- `test_inventory_report_routes.py`: actual route/controllers with report SQL, CSV and Excel
  writer adapters, stale artifacts and unrelated-controller delegation.
- `test_inventory_viewer_setup.py`: actual additive installer with permission utility adapters;
  checks other-role preservation, idempotency, mutation-role rejection, hook precedence and native
  privacy-repair invocation.
- `test_inventory_report_ui.cjs`: actual Report JavaScript for fresh mode, normal navigation,
  reconciliation visibility, drill-down and unavailable-versus-zero rendering.

The 45 new server tests and four new UI tests pass locally. Native framework export/storage and
permission APIs are represented by compatibility adapters; this is not a live ERPNext acceptance.

The final selected regression run executed 405 server cases: 402 passed and three native
field-permission checks were skipped because no installed Frappe source/Bench was supplied.
The UI selection passed all 56 Node test-runner entries. The known baseline cases listed below
were excluded from these selections; none was repaired or claimed as passing in this package.

Broader regression selection includes existing material-run arithmetic/candidate queries, hopper
inventory, Stock Balance, permission bridges, Supervisor mirrors, Driver Route, certificate runtime
and DocType schemas. The following existing limitations are recorded rather than repaired in this
package:

- `test_doctype_schema.TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue`
  expects an old Supervisor JavaScript API literal, already failing on the unchanged checkout.
- `test_hopper_inventory.TestHopperInventory.test_real_logistics_lookup_includes_wip_even_when_native_container_is_empty`
  requires installed Frappe through the existing certificate-details import; it cannot complete in
  this checkout's thin offline Logistics fixture.
- `test_supervisor_dispatch_approvals_ui.cjs` → `actual Supervisor Centre wiring filters Dispatch
  Approval and pauses its timer during review` fails on the unchanged checkout because its fixture
  lacks the newer `supervisor` wiring. Other cases in that file remain selected.
- Native-only tests that require an installed Bench remain skipped. Record deployed native results
  above before accepting the role for operational use.

No stock posting, role assignment, migration, build, server restart or live-site mutation was
performed by the assistant during local development.
