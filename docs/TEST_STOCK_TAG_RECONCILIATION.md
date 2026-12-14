# Stock Tag reconciliation acceptance

Prepared 1 December 2026 above `e102bd5`. Test data only. Native ERP site and physical scanning were not accessed. No real stock/document or ERP version was changed.

## Loaded-record datetime save regression — 14 December 2026

Working base `891522d`; fix pending owner commit/deployment. The reported action
was saving after loading/editing tag quantities. Offline reproduction serialized
the loaded document as browser JSON, kept the same timestamp and edited a
verified quantity. `loaded_on` changed representation from Python datetime to
text, raising **Tag reconciliation facts are controlled; use Load, Review and
Apply** before normal input invalidation. This guard does not evaluate mirrored
roles. The correction normalizes only the three protected datetime facts for
comparison, preserving their exact timestamps and microseconds.

Local results: **156 Python tests passed**, including six new timestamp/save
regressions and existing reconciliation, quantity-ledger/repacking and DocType
schema coverage. **21 reconciliation form/report JavaScript tests passed**.
Tests use offline ERP/SQL/permission/DOM adapters. No live record, role or stock
was changed. Actual Desk serialization/database and permission-engine acceptance
remain pending.

| Live test after owner deployment | Expected | Result |
| --- | --- | --- |
| Open an existing loaded Draft, edit selected verified counts and Save | Unchanged loaded timestamp is accepted; counts save; Stock Tags and ERP stock are unchanged | Pending |
| Review, reload and save without input changes | Reviewed state and review identity are retained | Pending |
| Change a count/reason after Review and Save | State resets to Draft and old review/hash/time are cleared; review again before Apply | Pending |
| Review and Apply valid corrections, retry the same review | One recorded Kanban correction/audit; no duplicate ledger entry or ERP movement | Pending |
| Controlled timestamp differs by one microsecond, invalid timestamp or forged state/hash/JSON | Rejected; no stock/audit update | Pending |
| Loaded before quantity or other snapshot altered | Existing snapshot protection rejects it | Pending |
| Applied record edited | Existing immutability rejection remains | Pending |
| Native Company/Warehouse denial or insufficient Supervisor authority | Existing access rejection remains | Pending |

Record the deployed revision, test reconciliation ID, actor and before/after
quantity-ledger/ERP evidence. Reuse the existing Draft after reload; there is no
data migration, permission grant or manual timestamp repair step.

## Required behavior

The owner approved Supervisor-entered verified quantities per tag, and relocation of selected existing tags using an already-submitted ERP transfer as evidence. There is no automatic FIFO/FEFO write-down. ERP remains stock/valuation authority; only Kanban quantity/location ledger and audit facts change.

Implemented: a normal Desk reconciliation form, Warehouse/Item filtering, selected-tag scanning/camera, initial ERP/tag/certificate comparison, per-tag corrections, reviewed balances, Supervisor Apply, exact source transfer row/Batch capacity claims and immutable applied audit. Read/Company/warehouse permissions and Supervisor Override are independently checked. Active reservations, Material Runs, Plans, delivery, Manifests and container membership retain their controlled owners. Existing ERP serial, virtual bin, Loose Tag and WIP workflows are not replaced.

## Offline verification

- `python3 -B -m unittest cfg_kanban.tests.test_stock_tag_reconciliation -v` exercises the actual service orchestration and existing `post_quantity_event` / balance math with synthetic SQL/ERP boundaries. It models POST rollback explicitly; it is not a database/concurrency test.
- `node --test cfg_kanban/tests/test_stock_tag_reconciliation_ui.cjs` exercises real form handlers with synthetic Frappe RPC, storage, scanner and grid controls. It covers save/review/apply separation, dirty-form rejection, same-review retries, double click, authority absence, scan/camera, focus restoration, safe display and the normal report/workspace entry points.
- Wider related tests cover stock identity/certificates, container repack/release, post-adoption return evidence, dispatch review/closure, Material Run report balances, audit permission contracts and all DocType schema contracts. UI regressions cover the existing QC monitor, repack and logistics printing entry points.
- Native permission-engine tests are explicitly skipped without Frappe. The older standalone `test_logistics_foundation` module cannot import its framework-dependent container module here; it remains a Bench-side check. Its pure quantity math is also exercised by the real quantity-ledger calls in the new behavior tests. Do not report the missing native runtime as a live pass.

Final prepared-copy results: **41 new backend tests passed**. Wider Python run: **325 tests, 304 passed and 21 native permission-engine tests skipped**, no failures. Related JavaScript run: **39 Node tests passed**, including **15 new form/report/schema tests**. The older standalone foundation module was not run successfully outside Bench because its container module imports Frappe; no framework installation or dependency changes were made to bypass that limitation. Python/JSON sources and changed-line whitespace passed validation.

These are offline results, not native ERPNext acceptance. The final copied-file hashes and focused actual-checkout run are verified before handover.

## Native checklist — all Not run

Record deployed Git revision, test Company/Warehouses, reconciliation IDs, original ERP document/row references, user/Operator roles and before/after stock and tag ledger evidence. Use new isolated test transactions, not customer production records.

| Test | Expected |
|---|---|
| Migrate/install with existing app | Two DocTypes synchronize; no hidden mandatory field error; existing ERP versions unchanged |
| Authorized form/report/workspace | Normal Desk form opens; loaded comparison uses correct Company/Warehouse/Item scope |
| Native ERP consume, two tags same Item/Batch | Only physically verified selected tag is reduced; other tag stays unchanged |
| Complete external consumption | Verified zero marks tag Empty without freeing its printed identifier for reuse |
| Untagged ERP remainder | Visible remainder is allowed; no automatic tag creation or forced equality |
| Upward count | Exact ERP headroom, original trace bound and issued coverage required; no certificate expansion |
| Already-submitted direct Material Transfer | Correct tag moves to verified Warehouse; no additional Stock Entry/SLE |
| Combined consume and transfer | Quantity delta and location change recorded separately in Kanban; ERP unchanged |
| v15 bundled Batch transfer | Exact Batch capacity is used; no duplicate direct/bundle quantity |
| Two tags / two reconciliation records use one transfer row | Combined claims cannot exceed the original row/Batch quantity |
| Wrong or cancelled/draft/foreign evidence | Rejected with no tag, event or stock mutation |
| Native Company/HU/source-document denial | No permission bypass; foreign warehouses rejected |
| Reserved tag, active Plan/Manifest/Delivery/Material Run | Exact controlled owner blocks correction; nothing auto-released |
| Container tag / serial / virtual WIP | Clear controlled recovery guidance; no silent balance rewrite |
| ERP or another tag changes after Review | Apply rejects stale result; no partial corrections |
| Selected tag changes since Load | Reload/recount required |
| Duplicate click, lost reply, two browsers | One applied parent/ledger/event; same receipt safely returned |
| Deliberate failure on later line or event | Native transaction rolls back every earlier tag adjustment |
| Direct API tampering with parent/child snapshots or Applied state | Rejected; applied records and audit cannot be edited/deleted |
| Cancel claimed ERP transfer | Blocked by the specific reconciliation evidence guard; unrelated transfers unaffected |
| Scanner / camera / tablet | Tag load works, quantity entry remains usable, focus returns after rejection/retry |
| ERP and Kanban reports after Apply | Exact Item/Batch/UOM/certificate balances agree, unrelated locations/stock unchanged |

No live acceptance is claimed. Complete and record the pre-existing Package L1 Transfer Kanban acceptance separately before recommending production go-live.


## No-scan loading and draft-list editing correction — 1 December 2026

The owner could not physically scan tags for stock that had already left the Warehouse and requested loading recorded Kanban tags with ERP stock, plus adding/removing/deleting draft entries. The initial API already supported Warehouse loading without scanning, but its UI offered only scanning for individual additions and both the parent validator and form prevented draft-row deletion.

The Warehouse action is now explicitly **Load Kanban Tags (No Scan)**. An optional **Select Existing Stock Tag** Link uses native tag permissions and Company/Warehouse/Item filters. The server independently validates its record name; it creates no new physical identity. Native draft row deletion permits only a subset of the saved snapshot rows. Forged additions, duplicate row identities and changed snapshots remain rejected. **Clear Draft List** is a normal native save; emptying it clears the old comparison/review metadata. Any list change invalidates the Review. Applied parent/child records remain immutable.

Removal means exclusion from the draft, not zeroing or deleting stock. The reviewed stock cap still counts every active tag in the actual Item/Batch/certificate scope, including excluded rows. An absent tag can be loaded from its recorded location and explicitly verified at zero without any scan. Relocations still require submitted transfer evidence.

The pinned [Frappe v15.69.2 Grid source](https://github.com/frappe/frappe/blob/v15.69.2/frappe/public/js/frappe/form/grid.js) was inspected: its delete-row controls read `grid.df.cannot_delete_rows`. The form now sets that native flag, alongside the existing grid property. Source inspection and synthetic form tests do not establish a real browser/ERP pass.

Additional native tests (all **Not run**): load stale tags with ERP zero and no physical tag present; search/add one recorded tag; delete one row and save; clear/save/reload a draft; re-add a deleted tag; verify exclusions cannot hide an over-tagged scope; attempt to clear an Applied document; verify Supervisor, native Company/HU and transfer permissions still reject unauthorized use. Migration adds the optional Link field. No ERP version/dependency change, stock movement or real record edit was performed during development.

Final offline run for list controls: **54 reconciliation backend tests passed**. Related Python regression: **338 tests run, 317 passed and 21 native permission-engine checks skipped**, no failures. Related JavaScript run: **45 tests passed**, including 21 form/report/schema checks. Python/JSON sources parsed, and changed-line whitespace passed. Native Frappe/ERP, SQL concurrency and tablet acceptance remain **Not run**.
