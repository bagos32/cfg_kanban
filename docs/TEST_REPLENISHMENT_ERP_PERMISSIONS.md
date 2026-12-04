# Replenishment approval and ERP action permissions

4 December 2026. Code/fixture verification; native development/production-site
acceptance is **Not run**. Existing live Cycles and ERP documents are not changed.

## Confirmed defects

1. Purchase approval could create/complete its Material Request, catch a failed PO
   creation, retain the valid MR and return `Purchase Attention Required`. Signal
   and Supervisor clients ignored that result and displayed green success. Automatic
   card activation also dropped its continuation result. The Signal's Completed
   status represented the MR command, not successful PO submission.
2. Native ERP documents in the shared gateway used `insert(ignore_permissions=True)`
   or `save(ignore_permissions=True)`. Frappe v15 retains that flag on the document;
   a later Submit on the same object can bypass its normal permission check too.
3. A failed gateway command could leave partial ERP/app mutations when its caller
   caught the exception and allowed the transaction to commit.
4. A value-limit-held PO could be reported as a normal draft. Completed command
   replay discarded its stored attention detail. The old submission retry reset a
   completed command without updating its originally captured Draft policy.

Reference: native Frappe [v15.69.2 Document](https://github.com/frappe/frappe/blob/v15.69.2/frappe/model/document.py),
particularly `has_permission`, `insert`, `_save`, and normal submission checks.
No Frappe core or ERPNext package is changed.

## Resulting behaviour

- Manager/Operator authority still controls the Kanban action. The authenticated
  **ERPNext user**, including a shared terminal user, also needs native authority
  for the configured ERP action. An Employee QR does not grant ERP permissions.
- Before approving a purchase/production release, check the effective automation
  ceiling and the required Create/Write/Submit rights. A predictable denial occurs
  before validating/releasing that Signal, changing its Card or creating its MR/WO.
  An already-existing waiting Signal/Cycle is retained; it is not deleted or restarted.
- **Material Request Only** requires no PO permission. **Create Draft Purchase Order**
  requires PO Create, not Submit. Requested automatic submission requires Write and
  Submit too. Existing submitted documents need Read for reuse; submitting an existing
  draft needs Write/Submit and does not require permission to create a second PO.
- Native inserts/saves now use `ignore_permissions=False`. Actual document/controller,
  owning Company, Supplier/Customer, Warehouse, Item, Batch, field and User Permission
  checks remain ERPNext's. Preflight on a DocType is not proof of a future document's
  Company/row access: later document validation can still reject it.
- Each ERP command has its own database savepoint. A caught failure rolls back that
  command's partial writes, retains its Failed/error audit and leaves earlier valid
  completed commands, such as the MR, intact. An uncaught request exception still
  follows Frappe's ordinary request rollback.
- A later PO failure becomes explicit orange **Purchase Attention Required**, showing
  the reason and existing MR/PO/Cycle references. The Cycle remains open. Scanner
  activation receives the same outcome without adding a modal/focus target; its Card
  shows a persistent purchase status and existing document numbers after refresh.
- Value-limit attention and replay retain their actual outcome. Authorised retry
  continues the same Cycle/MR/PO. A draft-to-submit or explicitly changed policy gets
  a separately identified command; the old approval payload is not overwritten.
- Neither command replay nor retry authorises a duplicate stock movement. Replay
  requires native target Read. A successful retry clears the Signal's old attention
  message and reports the real ERP draft/submitted result.

## Related permission paths reviewed/corrected

| Area | Correction |
|---|---|
| Shared ERP gateway | Work Order, Material Request, Purchase Order, Purchase Receipt, customer/intercompany DN/PR, returns/credit drafts, Stock Entry/Batch creation and Job Card saves use native Create/Write. Native Submit retains those checks. Result/replay requires Read. |
| Direct production stock writers | Material Run, trace quantity correction, manufacture reconciliation, WIP-bin consumption/return and certificate-process Stock Entries use native Create/Write. |
| Signal rollback | Native Read and Delete/Cancel are preflighted for every linked MR/WO before app holds/projections change. |
| Controlled production/certificate recovery | Native Job Card/Work Order/Stock Entry Cancel and draft Job Card Write are required. Existing deliberate audit-link preservation/reversal guards remain. |
| Selecting an existing PO | Public selection requires Cycle Read and native PO Read/Write before its app-owned trace links change. Native PO-submit feedback remains usable. |
| Driver Sales Invoice / custom Credit Note | Existing explicit policy/native checks remain; the shared command transaction/result checks apply too. |
| App-owned records / installation | Server-controlled Commands, Events, ledgers, queues, reservations and setup metadata retain their existing controlled writes. These are not blanket ERP permission grants. |

This is a scoped review of these shared ERP/action paths, not proof that every custom
controller, third-party hook or unrelated app permission policy has been accepted.
The earlier DN/PR audit-Link exemptions remain unchanged; see
[TEST_OPERATOR_AUDIT_PERMISSIONS.md](TEST_OPERATOR_AUDIT_PERMISSIONS.md). Do not repair
an action denial by exempting owning Company or disabling strict permissions.

## Recover an existing attention Cycle

1. Open the existing Card's **CFG Kanban Cycle**; record its MR, PO, purchase status
   and Failed ERP Command. Do not consume another card for the same demand.
2. Use a buyer/manager with the appropriate Kanban source Read and native MR/PO,
   Company, Supplier and Warehouse rights. Grant only the required actions through
   normal ERPNext permissions, or deliberately choose MR-only / Draft automation if
   that is the intended separation of duties. A Kanban manager role alone is insufficient.
3. If the existing MR is still Draft, an authorised user reviews/submits that same
   MR in ERPNext before attempting PO mapping. Complete required ERP fields normally.
4. In the Cycle, choose **Purchase Replenishment → Retry Purchase Automation**.
   Resolve any reported permission, required-field, value-limit or source mismatch;
   keep using the same Cycle. A fully cancelled/completed Cycle cannot resume.
5. Confirm **Purchase Order Draft** means ERP `docstatus=0`, and **Ordered** means a
   submitted PO. Open the linked PO and verify Company, Supplier, Items, UOM and quantity.
   A retained MR or an approved Signal by itself is not a completed supplier order.
6. If the demand was mistaken, use the existing controlled cancellation/recovery
   workflow, with native reversal permissions and no downstream activity. Do not
   delete transactional history or manually clear the Card's active Cycle.

## Deployment

No new DocType/field, automatic role grant, transaction backfill or special Google
setup is required. Use the normal owner-run CFG-only deployment/migration/build,
clear-cache and restart. Reload existing Desk/operator pages so their content-hashed
field bundle contains the shared purchase feedback. Keep all other app/core/package
versions unchanged.

## Automated verification

The new transaction fixture covers denied MR/PO/WO Create/Write/Submit, MR-only and
Draft policies, Company denial at actual insertion, permission flags, Job Card timer
rollback, direct DN/PR/Stock Entry creation rejection, read-restricted replay,
PO controller failure after insertion, retained MR/Failed audit, authorised retry,
value-limit replay, separately audited submission/policy change, cancelled-Cycle
rejection and reversal denial before touching linked audit rows.

UI checks cover orange attention, explicit draft/document identity, escaped validation
text/record links, scanner activation without a new modal and all four feedback clients.

Recorded local results:

- **288 Python cases: 287 passed, 1 skipped**. The skipped pre-existing purchasing
  math wrapper requires an installed Frappe runtime; pure purchasing/UOM checks ran.
  This includes **26 new** transaction/permission regression cases and the relevant
  purchasing, credit/invoice, production/certificate, stock/trace, output and schema suites.
- **54 UI checks passed**: 6 new purchase feedback, 12 shared field/navigation,
  12 custom Credit Note, 9 material receipt scanner and 15 output declaration checks.
  Node's TAP runner reports 21 entries because three legacy files have internal checks.
- The content-hashed field JavaScript bundle compiled with esbuild 0.14.54 / ES2017;
  both original field navigation and new purchase feedback exports were verified.
  Modified page/form scripts passed syntax checks.

These fixtures do not execute MariaDB, real GL/SLE/controllers, third-party hooks
or a live ERP user.

## Native site acceptance — use test documents and restricted test users

| Check | Expected | Result |
|---|---|---|
| Draft-PO Master; approver lacks PO Create | Clear denial; waiting Signal/Card/Cycle unchanged; no new MR/PO | Not run |
| Missing MR Create / auto Submit / Write | Clear denial before release | Not run |
| MR-only approver lacks PO Create | MR-only policy succeeds without PO | Not run |
| Draft-PO user has Create but lacks Submit | One Draft PO; UI explicitly says Draft | Not run |
| Auto-submit user lacks Write/Submit | Clear denial before release | Not run |
| Company/party/item/warehouse restricted | Native denial; no partial document/movement commits | Not run |
| Late PO validation failure after valid MR | Existing MR retained; Failed command/Cycle attention visible | Not run |
| Buyer repairs and retries twice | Same Cycle/MR/PO; correct docstatus; no duplicate ERP posting | Not run |
| Value cap and repeated review | Attention stays orange until actually resolved; old command facts retained | Not run |
| Native PO submitted through ERP panel | Its normal linked-cycle feedback succeeds with legitimate authority | Not run |
| Start/progress/stock posting/certificate action lacks its native right | Clear denial; native source/state remains valid | Not run |
| Cancellation lacks native Cancel/Delete/Write | No reversal, unreservation or Card release | Not run |
| Existing ERP DN/PR lists and normal forms | Previous audit-Link fix still works; owning Company stays restricted | Not run |
| Kiosk/scanner ACTIVATE success / rejection / retry | Existing scanner commands and Ready focus still work; no new modal | Not run |

Deployed revision / site / tester / evidence: **Pending**.
