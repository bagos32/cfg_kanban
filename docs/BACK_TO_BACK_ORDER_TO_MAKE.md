# Back-to-Back Order to Make — v15

Status: implemented in the existing application for development acceptance. Native development-site acceptance is pending. No route is created or enabled by installation/migration; no historical SO is replayed.

Approved flow: **Ijvalai customer SO → Ijvalai internal PO → Wasilah manufacturer SO → manufacturing-manager-approved exact Demand → existing production execution**. Company names and Items are configuration, not hard-coded constants.

## Records and configuration

New DocTypes:

- `CFG Kanban Intercompany Order Policy` (`policy_name`, `enabled`, `revision`, `source_company`, `manufacturing_company`, `internal_supplier`, `internal_customer`, `execution_user`, `finance_approved`, `finance_approval_reference`, `price_list`, `currency`, `buying_taxes`, `selling_taxes`, `receiving_warehouse`, `manufacturing_warehouse`, `items`).
- `CFG Kanban Intercompany Order Item`: `item_code`, `manufacturing_item`, `stock_uom`, `production_master`.
- `CFG Kanban B2B Order`: immutable source snapshot and source key; approved policy/BOM snapshot and revision; exact target contract snapshot; source/execution attribution; native PO/SO references; attempts, errors, retry and reconciliation evidence.
- `CFG Kanban B2B Order Line`: unique `claim_key`, `source_line`, Item/UOM/quantity/conversion/date, pinned Master, exact native PO/SO row IDs and Sales Demand.

Customer fields: `cfg_default_fulfilment_mode` (Stock / Order to Make), `cfg_b2b_policy`. Changes to these defaults require System Manager or Administrator and existing native Customer Write.

Sales Order fields: `cfg_fulfilment_mode`, `cfg_b2b_policy`, `cfg_manufacturing_company`, `cfg_b2b_origin`, `cfg_b2b_status`, `cfg_b2b_request`. Policy/Company/status/request are server-maintained displays. A seller chooses fulfilment mode; the Company-bound policy comes from the administrator-assigned Customer default. The policy name is a Data display, avoiding a native permission grant to private finance configuration. An administrator may choose another Company-valid policy before submission.

Sales Order Item has `cfg_fulfilment_mode`; target SO/PO item rows carry protected `cfg_b2b_source_line`. Purchase Order has protected `cfg_b2b_request`. Work Order has `cfg_sales_order_item_row` and, when available, native `sales_order` / `sales_order_item`. Demand adds Company, B2B Order and unique `source_claim`. HUT adds server-maintained `exact_sales_claim`.

The established Setup and Permissions workspace contains **Intercompany Order Policies** and **Back-to-Back Order Requests**. Raw policy/request records remain native System Manager-only; they contain private finance and external-customer context. Sellers view safe progress from their own SO without receiving raw-record access.

## Eligibility and posting boundaries

The initial pilot supports identical stock Items and Stock UOM on both sides, non-Batch/non-Serial production, one policy per seller SO and per-line Stock / Order to Make selection. Quantities are normalized from transaction UOM to stock UOM. Unsupported different-Item transformations fail validation; they are not silently treated as transfers.

Finance must explicitly approve an enabled Buying-and-Selling Price List, common Company/currency context, both tax templates (including explicit zero-tax templates where appropriate), internal Supplier/Customer and warehouses. Prices come from positive, date-valid internal Item Prices, not the retail SO rate. Ambiguous applicable rates are rejected. Existing committed SO/PO rates are used for later linked B2B delivery/receipt even if the current Item Price changes.

The execution User must be enabled, non-Administrator, without Kanban Terminal or System Manager and without Create for Stock Entry, Work Order, Sales/Purchase Invoice, Delivery Note or Purchase Receipt. Both Companies require explicit native Company User Permissions for the execution User. Native SO/PO Create/Write/Submit, Company/party/Item/Price List/Item Price/tax/account/UOM/BOM/Master Read and necessary native link/field permissions remain required. The app assigns no User roles and grants no native transaction permission. Employee mirrored roles do not become native roles.

Source SO submission records a durable request and schedules only after commit. A disabled/unapproved route stays pending setup without native target creation. The private worker validates current Company/mapping/authority, freezes approved configuration and creates/submits native PO/SO through `CFG ERP Command` (`Create B2B Purchase Order`, `Create B2B Sales Order`). No Stock Entry, WO, delivery or invoice is created by order linking.

Targets are first built as Drafts, validated and submitted using native controllers with `ignore_permissions=False`. The v15 adapter explicitly validates the internal party relationship. It then applies only the protected reciprocal order references through controlled native document feedback. This avoids the inspected older v15 mapper's invoice-named header and incorrect reciprocal-update target. Core ERPNext code is unchanged. Test both native references/rows on the installed version; Python fixture tests are not native compatibility acceptance.

## Non-Batch exact production

`CFG Kanban Master.production_policy` gains **Sales Order Exact Quantity**. It requires Production control and Customer scope, with the exact internal Customer. Its Item is non-Batch/non-Serial, zero extra tolerance, and its approved BOM must remain unchanged from the order snapshot. Existing **Customer Make-to-Order** still creates a dedicated Batch; **Stock Replenishment** retains projected-stock/whole-Card arithmetic.

One target SO line creates one source-claimed Demand for its approved stock quantity. Existing FG never reduces this commitment, and repeat evaluation never creates a replacement Demand merely because stock or delivery quantities changed. Manufacturing approval is separate and still requires native source Read/Company scope plus existing native WO authority.

Demand approval locks the Demand, rechecks the submitted open source and Company, then creates one Cycle/Signal/WO. No reusable physical Card is consumed or automatically duplicated by exact demand. A physical Card cannot create an unclaimed exact WO. Use the existing configured operation Cards/runtime allocations to select the released WO and its ERPNext Job Cards.

Require **Production Output Tags = Required Physical Tag** in the Item/Company Material Trace Policy before release. Submitted Manufacture quantities, including partial receipts and retained postings on a controlled replacement WO for the same SO line, are summed in stock UOM and cannot exceed the exact approved maximum. Cancellation removes posted quantity from that total through ordinary feedback. Physical progress is not ERP stock; existing QC, certification and closure gates remain authoritative.

Exact HUT identity is inherited from submitted Manufacture or its parent, carried through quantity-ledger splits/merges, certification and container content. Different orders and unallocated stock cannot be mixed into an exact destination. Certification checks pending declarations as well as ERP sources before accepting combined claims. Existing same-WO top-ups remain supported; cross-WO top-ups and existing-stock adoption are blocked for this policy.

For a B2B intercompany Manifest, the original claim determines exact SO/PO lines and committed rates. Company/party/warehouse/Price List mismatches are rejected. Delivery Note rows use `against_sales_order` / `so_detail`; Purchase Receipt rows use `purchase_order` / `purchase_order_item`, preserving existing exact DN/PR linkage. Internal same-Company movements retain identity without pretending to fulfil an intercompany order.

Seller fulfilment still depends on its real customer delivery. Manufacturer WO completion does not close the seller SO.

## Retry, concurrency and recovery

Database uniqueness protects the request/group key and each source-line claim. A claim excludes mutable Master/policy revision. The request and its B2B ERP Commands are locked during execution; Demand release is locked separately. Native targets are located by protected request identity and checked against the retained contract. Queue outages leave durable work; the five-minute sweep queues up to 20 eligible requests, with bounded automatic attempts. Manual retries require a reason and current source SO Write/Company authority.

Source and target edits, closed/on-hold orders, cancellation, mapping/BOM changes and changed native commitments produce **Needs Reconciliation** rather than silent replacement. Normal delivered/billed feedback does not count as a contract edit. Source cancellation before any target can cancel pending automation and retains all claims/history. Once targets exist, ordinary native/production cancellation and reversal workflows must reconcile commitments first.

Source SO actions:

- **View Order Progress**: safe status and counterpart identifiers; no executor, retail snapshot or retained private error is exposed.
- **Retry Order Automation**: reuses the same request, targets and demand; requires reason.
- **Cancel Pending Automation**: available only with no target documents; preserves audit.
- **Resume Reconciled Amendment**: native manager + reason; a new amended seller order can continue only after predecessor SO/PO and production commitments are cancelled/reconciled.
- **Verify Restored Order Contracts**: native manager + reason + source/target Write; only resumes when original native contracts and the approved policy exactly match. It cannot rewrite quantities, replace targets or repair stock.

Private failures remain on the retained B2B request and Error Log. They are not presented as successful targets. A submitted target with failed Demand evaluation stays **Demand Pending** and retries evaluation of that target, not target creation. Every native stock/accounting recovery remains in its authoritative workflow.

## Compatibility and acceptance status

Reference audit: ERPNext `v15.65.1` and `v15.93.1`; capability checks enforce required native order metadata. No v15 patch version is assumed from its name. Native Company, party, pricing, field-level and submission validation always applies.

Local coverage: 498 related backend tests and 19 Node-runner cases passed; two native Bench tests skipped and one pre-existing Supervisor schema assertion is recorded separately. `test_order_to_make.py` exercises 37 isolated transaction/permission fixtures; existing demand math and related regressions are run separately. `test_order_to_make_native.py` is opt-in and skips without an installed Bench and explicit dev fixtures. Native worker timing, two-connection concurrency, real Manufacture/tag/receipt and installed-app interactions remain development acceptance tasks.

See [development setup and pilot](USER_GUIDE_BACK_TO_BACK_ORDER_TO_MAKE.md) and [acceptance record](TEST_BACK_TO_BACK_ORDER_TO_MAKE.md). No route is enabled, no existing SO replayed and no production go-live claimed by migration.
