# Stock Tag reconciliation after external ERP transactions

1 December 2026. This is an implemented correction workflow with offline tests. Native ERPNext acceptance is still required.

## Loading with unresolved ERP certificate allocation — 17 December 2026

The message **“ERP certificate movement totals differ from the ERP closing
balance”** means the current unbatched Item closing quantity and the historical
certificate movement totals disagree. A Stock Reconciliation reset can leave
that distinction; the message alone does not identify which certificate changed.
It is separate from mirrored-role permissions and tag-count validation.

**Load Kanban Tags (No Scan)**, Link selection and scanning now load the recorded
tags with an orange warning. The comparison shows:

- Each certificate's tagged quantity, with ERP quantity, excess and untagged
  stock shown as **Unresolved**. Unresolved does not mean zero.
- A separate **Overall Item stock (all certificates)** row showing the actual
  ERP closing total and total tagged quantity. Do not add this total to the
  individual certificate rows or treat it as stock assigned to a certificate.

You may still select physically verified **same-warehouse quantity decreases**,
including zero. Every selected correction must be a decrease or unchanged count
alongside a decrease; there must be an actual decrease. Other tags, their
certificate identities, ERP stock and certificate history remain unchanged.
Increases, relocations and no-op-only requests stay blocked until certificate
allocation can be verified. Known negative ERP totals/certificate quantities,
invalid stock facts, native permissions, Supervisor checks, reservations and
active-movement safeguards retain their existing protection.

Review and the Apply confirmation explicitly retain the allocation warning.
**Applied** means the selected decreases were recorded, not that ERP certificate
allocation was repaired. The review/event audit stores the warning, separate
Item total and exact certificate movement quantities used in the check. A change
to those facts invalidates an earlier Review, even when the Item total is unchanged.

After updating, choose Load again (bulk reload resets entered counts/selections),
enter verified counts, Save and Review before applying. Follow up the ERP
certificate allocation history separately before any increase or warehouse move.
Do not clear the Inventory Dimension or edit ledger/certificate facts to bypass
the warning.

## Correct individual tags while a warehouse excess remains — 17 December 2026

You can correct selected tags individually. When **every selected correction is a
same-warehouse quantity decrease** (or an unchanged count alongside a decrease),
the existing tag excess may remain while you work through the remaining tags.
No Item/Batch/certificate bucket may become more over-tagged. At least one selected
quantity must decrease. Increases and warehouse relocations still require all
affected scope totals to fit current ERP stock. Genuine negative ERP balances,
active reservations/movements, permissions, trace and certificate gates still block.

Example: active tags total **2,474 Nos** and ERP holds **2,121 Nos**. One physically
absent tag still records **300 Nos**. Select **Correct This Tag**, enter **Verified
Quantity = 0**, and leave **Verified Warehouse** at the source. Save and Review.
The review shows **Tagged before 2,474**, **Tagged after 2,174**, and **Remaining
Tag Excess 53**. Apply corrects only that 300-piece tag to Empty; other tags and
ERP stock remain unchanged. Continue verifying the remaining 53-piece difference
in a separate reconciliation when the affected physical counts are known.

Review and Apply show an orange warning when excess remains; the Apply confirmation
also warns about it. **Applied** means the selected corrections were recorded,
not that every warehouse tag now matches ERP. The reviewed residual is kept in
`review_json` and the reconciliation event audit. Old applied records remain
historical; they are not a live warehouse balance.

Deleting a row only excludes it from the draft; it does not remove its stock.
Use a verified zero to empty a tag and retain its identity/history. No other tag
is automatically reduced and no ERP Stock Entry is created. After this update,
choose **Review Corrections** again before applying any previously reviewed draft.

## ERP closing balance correction — 14 December 2026

**ERP comparison when tags were loaded** (`balance_json`) is a saved snapshot.
For an unbatched, non-serial Item, a lifetime sum of Stock Ledger Entry
`actual_qty` can differ from ERPNext's stock balance: Stock Reconciliation can
set an absolute `qty_after_transaction` without a matching movement delta.
The reconciliation now reads the latest active ledger closing quantity at the
current site date/time for that Company, Warehouse and Item. Cancelled and
future-posted rows are excluded. Review and Apply read the current balance again
under the existing stock locks; a changed balance still invalidates the Review.

Reported example: `KSR-2026-00001`, `NB1,5KG`, `F02 - FZD`, Company **Wasilah FZD
Trading Sdn Bhd**. ERPNext and Bin showed **0 Nos**, while the historical movement
sum was **−603 Nos** and Kanban tags held **600 Nos**. The correct comparison is
**ERP 0, Tagged 600, Tag Excess 600, Untagged ERP 0**. The ERP column is neither
−603 nor −600. Supplied history proves the two balance methods differ, but does
not identify a specific historical three-unit transaction. This is a calculation
correction, independent of mirrored roles; it requires no ERP stock adjustment.

Batch, serial and legacy Batch/bundle scopes never borrow the whole Item's
closing balance. Live Process Certificate Set quantities remain separate. If
their summed movements disagree with the Item closing balance, loading now
shows an unresolved-allocation warning and permits only the verified same-warehouse
decreases described above. Increases and relocations stop for certificate-history
review; the system cannot guess which certificate an absolute stock reset changed. If every named certificate bucket
is zero, the unassigned bucket can use the closing balance. Genuine negative
balances remain blockers and are never clamped to zero.

After the owner deploys this correction:

1. Open the existing **unapplied** reconciliation and record any entered verified
   counts you need to retain.
2. Choose **Load Kanban Tags (No Scan)** again. This refreshes the saved ERP/tag
   comparison and **resets entered counts and selections**. Merely reopening the
   form does not replace the old comparison.
3. Confirm the current comparison, then select affected tags and re-enter their
   physically verified remaining quantities. If none remains, zero is valid.
   Keep **Verified Warehouse** at the source for a count/consumption correction.
   Positive stock moved elsewhere still needs the submitted transfer evidence.
4. **Save → Review Corrections → Apply Tag Reconciliation**. All other tags in
   the same scope still count in the comparison. With the individual-decrease
   correction above, physically verified reductions may be applied one tag at a
   time even if other positive tags still exceed ERP zero; the residual remains
   visible. A zero correction empties only the selected tags and retains their
   identities/history; it posts no ERP movement.

Keep the existing reconciliation audit and never edit `balance_json` directly.
Applied records remain immutable. See the [balance acceptance
record](TEST_STOCK_TAG_RECONCILIATION.md#erp-closing-balance-regression--14-december-2026).

## Saving loaded counts — 14 December 2026 correction

The message **“Tag reconciliation facts are controlled; use Load, Review and
Apply”** is a protected-facts validation, separate from mirrored-role permission
checks. A normal loaded-record save could trigger it because Desk sends
`loaded_on` as datetime text while the saved document returns a Python datetime.
The exact same timestamp was incorrectly compared as a different value/type.

The guard now compares `loaded_on`, `reviewed_on` and `applied_on` as exact
datetimes, including microseconds. Actual timestamp changes, forged state/review
facts and edited loaded snapshots remain rejected. Editing verified counts still
invalidates the old review, and an Applied record remains immutable.

After the owner deploys the fix, reload the existing reconciliation, check or
re-enter unsaved verified counts, then **Save → Review Corrections → Apply Tag
Reconciliation**. Keep the existing record and its audit history. Saving itself
does not change tags or ERP stock. The fix requires no permission-matrix change,
new environment or schema field. Live Desk verification is recorded in the
[acceptance guide](TEST_STOCK_TAG_RECONCILIATION.md#loaded-record-datetime-save-regression--14-december-2026).

## Purpose and limits

Use this when a submitted ERPNext movement or consumption occurred outside Kanban and the physical Stock Tags no longer agree with ERP stock. **ERPNext remains the stock authority.** The action changes only the existing tags' operational quantities/warehouses and writes immutable Kanban quantity-ledger/audit entries. It creates no Stock Entry, Stock Reconciliation, Delivery Note, Purchase Receipt or Stock Ledger Entry and changes no ERP valuation.

The Supervisor verifies each affected tag's actual remaining quantity. CFG never selects tags to write down by FIFO/FEFO, distributes a shortage proportionally, or assumes that all ERP stock must have tags. A positive balance not assigned to tags remains visibly untagged.

Current eligibility is physical, Active ERP Stock Tags with positive starting quantity. Both batched and unbatched Items are supported. The exact Stock UOM is used; whole-number UOMs reject fractional counts. ERP v15 direct ledger Batch fields and Serial and Batch Bundles are both read, without double counting. The configured Process Certificate Set inventory dimension is included when active, supporting both native v15 target fieldnames.

ERP serial-controlled tags, internal virtual fills, Loose Tag packs and intermediate production WIP/hoppers retain their existing specialized recovery workflows. This page must not turn unposted WIP or customer-return custody into stock. Stock Tags inside reusable containers must first be released through **Release Stock Tag**; a complete physical tag can retain its identity and that release does not move ERP stock. For an ERP-posted internal quantity-bin fill, the existing Release Stock Tag action can create a physical tag using an unused preprinted Main Tag, retaining its certificate lineage; then reconcile that physical tag. Intermediate hopper WIP is not ERP-posted stock and must stay on its WIP recovery path. No automatic container-emptying or reservation release is performed here.

## Where to open it and permissions

- **CFG Dispatch Control → Stock Tag Reconciliation**, or search for **CFG Kanban Stock Tag Reconciliation** in Desk. It is a normal DocType page.
- From **Kanban Operational Inventory Balance**, authorized users can select **Reconcile Stock Tags**; Company, Warehouse and Item filters are copied to the new form. The full Warehouse scope is checked, even when a report quality/certificate filter previously hid other tags.
- The Desk user needs native create/write/read permissions on the new reconciliation DocType (Stock Manager, Manufacturing Manager or System Manager), and write access to the affected Handling Units. Native Company, Warehouse, Item, Batch and source-document read restrictions remain in force.
- Log in to **Kanban Logistics** with an active, unrestricted **Supervisor** profile, enable **Override**, and assign **Logistics Reconciliation** (an authorized view-all Supervisor is also accepted). Return to the Desk form using the same logged-in browser user. A restricted operation/workstation Supervisor cannot make warehouse-wide corrections. The same Supervisor session is checked for Load, Review and Apply.
- The reconciliation's User/Employee attribution Links ignore only attribution-related User Permission filtering; the business Company/Warehouse fields retain native restrictions.

## Correct a quantity

1. Create the reconciliation. Select **Company**, **Source Warehouse**, optionally **Item Filter**, and enter a reason describing the external ERP transaction and physical verification. Save.
2. Choose **Load Kanban Tags (No Scan)** to read the tags recorded in Kanban for this Warehouse, even when the goods/tags have physically left it. No Stock Tag scan is required. To add an individual recorded tag, choose it in **Select Existing Stock Tag**. Scanning in **Scan Stock Tag**, keyboard-wedge Tab/Enter and **Scan With Camera** remain optional alternatives. Loads are limited to 500 tags per document; use an Item filter or scan selected tags for a larger warehouse.
3. Inspect **ERP comparison when tags were loaded**: ERP quantity, total active tagged quantity, tagged excess and untagged quantity by Item/Batch/certificate dimension. Excess is highlighted. The total includes all tags in the scope, including tags not selected for correction.
4. Tick **Correct This Tag** only for affected tags and enter the physically verified quantity. Zero explicitly means no material remains under that tag. Leave its **Verified Warehouse** at the source for a consumption/count correction. Do not enter a transfer reference for a same-warehouse correction.
5. Save, then choose **Review Corrections**. Review shows old/new tag quantities, warehouse changes, tagged totals before/after, remaining tag excess and untagged ERP stock. Same-warehouse decreases can reduce an existing excess incrementally; increases or moves require complete ERP coverage. It is acceptable to leave ERP stock untagged.
6. Choose **Apply Tag Reconciliation** and confirm. The tag ledger receives Reconcile Increase/Decrease entries as needed. Zeroed tags become Empty; their printed identities and history are retained and are not made reusable. Expiry, certificates, Batch, quality and lineage are preserved.

Example: ERP has 15 Kg, while Tag A and Tag B each show 10 Kg. Physical verification finds 5 Kg on A and 10 Kg on B. Select A and enter 5; B remains unchanged. There is one 5 Kg Kanban decrease and no new ERP issue.

An upward correction needs ERP headroom, cannot exceed the greater of the tag's original trace quantity and its current quantity, and must fit the tag's intact issued certificate coverage. It does not create or extend certificates, expiry, quality release or original quantity. Use controlled receipt/retagging if new stock needs a new identity.

## Correct a warehouse after an ERP transfer

1. Open the reconciliation for the tag's **currently recorded Kanban warehouse**, even if the physical goods have already moved.
2. Load the recorded tags without scanning, or choose the individual tag in **Select Existing Stock Tag**, and enter its verified quantity and actual **Verified Warehouse** in the same Company.
3. Expand the row and select **Posted Material Transfer**, then choose **Transfer Item Row** from the available rows. Row labels identify Item, quantity, UOM and Batch/bundle. A partial quantity is permitted, and several tags can share a row only within its remaining evidence capacity.
4. Save, Review and Apply. CFG verifies submitted `Material Transfer`, Company, exact source/destination Warehouse, Item, stock UOM, Batch/bundle and certificate dimension, plus ERP stock at the destination. Kanban-controlled movements must use their original recovery workflow.
5. The existing tag retains its identity and metadata and gets an audited Location Transfer. Any verified quantity correction is recorded separately in the tag ledger. The ERP transfer is **not posted again**.

Evidence already used by applied tag reconciliations is deducted from that exact row/Batch capacity. Evidence cancellation is blocked after use; correct it through a new reviewed ERP correction and tag reconciliation. Do not cancel/edit applied reconciliation records or rewrite submitted ERP history.

## Blockers, retries and correction

- Resolve the exact open Manifest, active Dispatch Plan, Delivery Session, Material Run, Cycle allocation or tag reservation first. Release container membership before using this page. Existing recovery tools retain ownership of those transactions.
- Review detects changed tag snapshots. Reloading resets entered counts and captures fresh snapshots, so verify the affected quantities again.
- If ERP stock, another tag balance or transfer evidence changes after Review, Apply rejects the stale review without changing any tag. Review again if the loaded tag itself is unchanged; otherwise reload/recount first.
- A lost reply can be retried on the **same reconciliation and review**. A successful retry returns Applied without creating another ledger/event or moving stock twice. Reload the form to see the recorded outcome; do not create another document while the first result is uncertain.
- Applied records are immutable. For an incorrect non-empty tag count, use a new physically verified reconciliation. This general workflow does not reactivate Empty/Delivered/retired tags or recover ERP serials/WIP; retain their audit and use the applicable controlled recovery/retagging path.
- Saving, loading, reviewing and deleting an unused Draft/Reviewed record change no tag balance. Apply is the only balance-changing action. It is one normal Frappe transaction: failure rolls back the entire reconciliation, ledger and event.

## Migration and live verification

Deploy with the repository's normal CFG migration/build/cache/restart steps. Migration adds two Kanban DocTypes and exposes the form/shortcut. The Stock Entry cancellation guard affects only evidence already claimed by an Applied reconciliation. No dependency, Frappe/ERPNext version or existing stock document is changed.

Complete [the test checklist](TEST_STOCK_TAG_RECONCILIATION.md) using isolated test stock before relying on this action. Offline tests do not establish native MariaDB locking, permissions, v15 bundle behavior, mobile camera behavior or production acceptance.

## Manage the loaded draft list without scanning — 1 December 2026

- **Load Kanban Tags (No Scan)** reads the saved Kanban location. ERP stock may be zero at that Warehouse; the stale tags are still listed, with their excess shown. Keep the source at the Warehouse currently recorded by Kanban, rather than the unrecorded physical destination.
- **Select Existing Stock Tag** is a searchable Link showing the printed tag code. It adds one existing Active positive-balance tag from that Company/Warehouse/optional Item filter without a physical scan. Company, Tag write/read and Item restrictions remain enforced. Adding the same tag twice does not duplicate its row or discard its count.
- To remove rows from a Draft or Reviewed list, use the table's far-left row-selector checkboxes and **Delete**. This is separate from the **Correct This Tag** checkbox used for a stock correction. Save the form. It removes only those draft entries, never the actual Stock Tags, certificates, history or ERP stock.
- **Clear Draft List** confirms and saves removal of every draft entry. It clears the comparison/review facts and makes the empty draft scope editable again. No tag quantity/location, allocation or stock movement changes. Reloading the Warehouse or choosing an individual tag can add it back with a fresh snapshot.
- List changes invalidate the previous Review. Review again before Apply. Applied lists remain immutable and expose no delete/clear/add controls.
- Deleting a row does not repair its stale stock balance. If a tag's goods are gone, retain its row, tick **Correct This Tag**, enter the physically verified remaining quantity (zero when none remain), then Save → Review → Apply. For an existing posted warehouse transfer, retain the row and provide its exact transfer evidence.
- Excluding another tag from the draft cannot hide an ERP shortage. The remaining Item/Batch/certificate scope still includes all active Kanban stock, including excluded tags, when comparing the proposed balances to ERP.

This update adds one optional selector field and changes draft-list validation/UI. Run the normal migration/build/cache/restart sequence after deployment. Native permissions, Stock Tag immutability, transfer-evidence validation and posting rules are unchanged. Live UI/ERP verification remains required.
