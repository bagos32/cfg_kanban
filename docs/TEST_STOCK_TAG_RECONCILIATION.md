# Stock Tag reconciliation acceptance

Prepared 1 December 2026 above `e102bd5`. Test data only. Native ERP site and physical scanning were not accessed. No real stock/document or ERP version was changed.

## Certificate-allocation Load correction — 17 December 2026

Working base **`630dd08`**. Correction pending owner commit/deployment. Reported
scope: **F02 - FZD / WR1,5KG**. Load formerly called the strict certificate quantity
resolver and rolled back the tag list when named certificate movements did not
sum to the authoritative unbatched ERP closing balance.

`_erp_comparison` now returns the distinct stock facts and a specific allocation
warning; `_erp_quantities` retains its strict contract and still rejects unknown
certificate quantities. No broad exception handler converts permissions, invalid
ledger data or configuration errors into warnings.

Loaded/reviewed per-certificate rows have `allocation_unresolved = true` and null
ERP/excess/untagged quantities when allocations are unknown. One distinct
`is_scope_total` row records the actual Item closing quantity, aggregate tag
quantities, `allocation_warning` and `certificate_movement_quantities`. This row
is an overall total, not an extra certificate bucket. Review additionally records
`has_unresolved_allocations`. Stock and certificate history are not rewritten.

Only gross same-warehouse decreases may use an unresolved comparison; any selected
increase or relocation blocks the request even when another decrease or total
ERP headroom could mask it. A known negative closing total still blocks; known
certificate balances keep the existing negative-stock and capacity gates. The
warning remains in an Applied audit even when all selected tags become empty.
Raw certificate movement quantities participate in the review fingerprint, so a
history change with unchanged closing stock still requires another Review.

Prepared offline validation: **96 Python reconciliation tests** and **30 form/UI
checks passed**. New coverage includes the reported Load failure; exact unbatched
Item total versus unknown certificate quantities; 300-piece zero correction with
53 remaining total excess; idempotent Apply; all tags zero with allocation still
unresolved; rejection of increases, valid-evidence relocation, no-op and negative
total; changed/repaired allocation history; Link/scan and native permissions;
invalid/missing closing facts; actual SQLite query predicates and non-finite
certificate movements. UI checks cover explicit Unresolved values, separate total
labelling, warning/confirmation persistence, old audits and HTML escaping.

| Live check after owner update | Expected | Result |
| --- | --- | --- |
| Load WR1,5KG in F02 - FZD with the reported mismatch | Tags load; orange warning; real overall ERP total shown separately | Not run |
| Inspect each certificate row | ERP/excess/untagged values are Unresolved, never guessed or replaced with zero | Not run |
| Verify an absent selected tag at zero; Save, Review, Apply and retry | One audited decrease; other tags, certificates and ERP stock unchanged | Not run |
| Zero all selected tags | Applied history still states certificate allocation was unresolved | Not run |
| Increase or relocate with unresolved allocation | Rejected before tag ledger updates | Not run |
| Change raw certificate quantities without changing ERP closing total | Earlier review invalidated; no partial correction | Not run |
| Repair certificate history through authorized ERP procedures, then review again | Current known buckets shown; old warning remains historical only | Not run |
| Wrong permissions, active movement/reservation, genuine negative or invalid closing facts | Existing blockers remain enforced | Not run |

Related runnable regression: **181 Python tests passed** across reconciliation,
container repacking/release and stock identity; all **30 form/UI checks passed**
against the applied working files. Python/JavaScript syntax and changed-line
whitespace checks passed. Native ERPNext, MariaDB concurrency and physical-device
acceptance remain **Not run**.

## Individual-decrease regression — 17 December 2026

Individual-decrease implementation: **`630dd08`**. The separate allocation-warning correction above is pending owner deployment.
Reported scope: **F02 - IJV / LS1,5KG / No Batch / blank certificate dimension**.
After a selected 300-piece tag was verified at zero, the review still found
2,174 tagged against ERP 2,121 and blocked the reduction. The new policy allows
same-warehouse decreases to reduce an existing discrepancy incrementally; it
never changes unselected tags or posts ERP stock.

Each review retains `tagged_before`, `tagged_after`, `tag_excess_before` and
`tag_excess_after` per exact Company/Warehouse/Item/Batch/certificate bucket.
`reductions_only` records the exception's eligibility and `has_remaining_excess`
records the outstanding gap. A request containing an increase or relocation
still has to fit ERP in every affected scope. No-op-only requests cannot use the
exception. Genuine negative ERP, transfer proof, original trace, issued coverage,
Company/native permissions, Supervisor and active-reference checks remain enforced.
Review/Apply stock locks, fingerprints, rollback and retry keys are unchanged.

Focused offline validation: **84 Python reconciliation tests** and **26 form/UI
checks** passed against the prepared correction. These include the exact
300 / 2,474 / 2,174 / 2,121 / 53 unbatched Nos arithmetic, a later separate
correction clearing the gap, excluded/unselected tags, exact certificate buckets,
masked increases, covered increases, relocation/negative-stock rejection, stale
ERP/tag facts, two reviewed corrections and idempotent Apply. The form covers the
visible excess, confirmation warning, older audits, escaping and scan focus.
Related runnable regression: **169 Python tests passed** across reconciliation,
container repacking/release and stock identity. An additional
`test_logistics_foundation` suite could not import because this checkout has no
Frappe installation (`ModuleNotFoundError: frappe`); it was not counted as passed.
Native ERP, MariaDB concurrency and physical device acceptance remain **Not run**.

| Live check after owner deployment | Expected | Result |
| --- | --- | --- |
| One absent 300-piece tag; total before 2,474, ERP 2,121; verify 0 at same warehouse | Review accepts; after 2,174, residual 53 is highlighted | Not run |
| Apply and retry the same record | One 300-piece decrease; selected tag Empty; all other tags and ERP unchanged | Not run |
| Correct the independently verified remaining 53 in a new record | Residual becomes zero; first applied record stays unchanged | Not run |
| Same-warehouse partial decrease against ERP zero | Allowed with residual explicitly shown; no claim of full warehouse reconciliation | Not run |
| Increase hidden behind a larger decrease, or relocate while any scope still exceeds ERP | Rejected before any tag ledger update | Not run |
| Genuine negative ERP; active movement/reservation; unauthorized user | Existing blockers remain enforced | Not run |
| ERP or another tag changes after review; two different reviewed corrections | Apply requires a fresh review; no partial writes | Not run |
| Delete an unselected draft row | Its actual quantity remains in the review's residual and is never changed | Not run |

## ERP closing balance regression — 14 December 2026

Working base **`57fe370`**; correction pending owner commit and deployment. The
owner supplied read-only production evidence for **KSR-2026-00001**, Company
**Wasilah FZD Trading Sdn Bhd**, Warehouse **F02 - FZD**, Item **NB1,5KG**, Stock
UOM **Nos**, without Batch/serial control. The active certificate dimension is
`cfg_process_certificate_set`, with the reported stock in its blank bucket.

| Supplied fact | Value |
| --- | --- |
| Native `get_stock_balance` and `Bin.actual_qty` | Both 0 |
| Sum of active `Stock Ledger Entry.actual_qty` | −603 |
| Saved `balance_json`: ERP / tagged / excess | −603 / 600 / 1,203 |
| Latest SLE `MAT-SLE-2026-31232`, DN `MAT-DN-27360-1` | 14 December 2026; actual −1,000; closing 0 |
| SLE `MAT-SLE-2022-17859`, Stock Reconciliation `MAT-RECO-00024-1` | 30 November 2022; actual 0; closing 1,726 |

This establishes that the historical movement sum is not the native closing
balance. It does not isolate the exact older three-unit difference. The expected
fresh comparison is **ERP 0, Tagged 600, Excess 600, Untagged ERP 0**. No stock or
tag was changed while obtaining these diagnostics.

The corrected reader uses the latest active `qty_after_transaction` only for
unbatched, non-serial Items without legacy Batch/bundle history. It respects one
as-of site datetime per scope, exact Company/Warehouse/Item, posting/creation
ordering and cancelled/future exclusions. Named certificate quantities remain
separate; an unexplained mismatch is never repaired by redistributing stock
across certificates. The allocation-warning correction above permits loading and
verified same-warehouse decreases, while increases/relocations remain blocked.
Batch and bundle scopes keep their exact movement reader. All reads keep `FOR UPDATE` and
the existing Bin/tag lock order; no permissions or posting guards changed.

Local results: **169 Python tests passed**, including **73 reconciliation
tests**, and **21 reconciliation form/report JavaScript tests passed**. New
coverage consists of three service-flow regressions and ten SQL-semantics tests.
The latter execute the application's actual SELECT statements against SQLite
ledger fixtures with parameter adaptation and `FOR UPDATE` removed. They verify
the presence of the locking clauses but do **not** establish MariaDB locking or
native concurrent transaction behavior. Synthetic older rows reproduce a −603
movement sum with a zero closing balance; they are not asserted as the actual
missing production history.

Covered offline: zero versus genuinely negative closing stock; positive tags
against ERP zero; same-timestamp ordering and the inclusive current-time boundary;
cancelled/future and foreign-scope rows; exact direct/bundled Batch quantities
without duplication; serial fallback; distinct and negative certificate buckets;
global reset ambiguity; zeroed named certificate buckets; invalid closing facts;
full Load → Review → Apply zero correction and retry, with one Kanban ledger
entry and no ERP stock mutation. Related container/ledger and DocType schema
regressions also pass. Changed sources parse and changed-line whitespace is
checked before handover.

| Live check after owner deployment | Expected | Result |
| --- | --- | --- |
| Reopen unapplied KSR-2026-00001 without loading | Original load-time comparison stays visible; opening is not a recalculation | Pending |
| Record entered counts, then Load Kanban Tags (No Scan) again | Fresh comparison is 0 / 600 / 600 / 0 if ERP and tags remain as reported; counts/selections reset | Pending |
| Select physically absent affected tags, enter verified zero, Save and Review | Same-warehouse decreases accepted individually with any residual explicitly shown; no tag or ERP change before Apply | Pending |
| Apply and retry on the same reconciliation/review | Selected tags Empty; one audited Kanban correction; ERP/Bin/SLE unchanged | Pending |
| Leave a positive tagged quantity against ERP zero | Reduction-only corrections retain a visible residual; increases, moves and no-op-only corrections still blocked | Pending |
| Use a genuinely negative ERP balance | Review blocked without a stock change | Pending |
| Isolated Batch/bundle and certificate stock | Exact quantities stay separate; no whole-Item quantity borrowed or duplicate counting | Pending |
| Live named certificate totals disagree with an overall reset | Load warning and explicit unknown buckets; verified same-warehouse decreases allowed; increases/moves blocked; no automatic allocation | Pending |
| ERP posting races with Review/Apply | Native stock locks and fresh review reject stale results; no partial correction | Pending |
| Native permissions, transfer evidence and previous datetime-save checks | Existing restrictions and immutable Applied audit remain effective | Pending |

Record the deployed revision, actor, actual counts and before/after evidence.
Reload the saved comparison through **Load**, not a direct JSON or quantity edit.
These results cover Stock Tag Reconciliation; other stock dashboards and Trip
Handover readers were not changed by this correction. Native acceptance remains
pending.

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
