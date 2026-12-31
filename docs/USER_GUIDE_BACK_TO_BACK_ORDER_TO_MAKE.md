# Development setup — Ijvalai → Wasilah Order to Make

This guide is for development acceptance. Application installation/migration leaves every new policy disabled and creates no SO/PO/WO or stock document. The user performs deployment commands. Never test by replaying `SAL-ORD-09710` or other live orders.

## 1. Verify development records

As Administrator, verify the exact Company IDs, their common currency, and permissions. Example Company labels from the handover are IJVALAI SDN. BHD. (seller) and Wasilah FZD Trading Sdn Bhd (manufacturer); use the actual dev names.

Verify `WIN1,5KG` is a stock Item, Stock UOM Nos, with Has Batch No and Has Serial No both off. Verify `BOM-WIN1,5KG-007` is submitted/active, belongs to Wasilah and this Item, has BOM quantity 5 Nos and valid operation/component sources. These values are supplied pilot facts, not automatic app configuration.

## 2. Configure internal parties and finance

Create/verify the Ijvalai-side internal Supplier representing Wasilah, and the Wasilah-side internal Customer representing Ijvalai. Their native **Allowed To Transact With** tables must permit the correct ordering Company. Resolve ambiguous duplicate internal parties; the app rejects a native mapper result that selects another party.

Finance must approve:

- One enabled internal Price List with both Buying and Selling checked, correct Currency and positive current Item Prices in Stock UOM.
- The seller receiving warehouse and manufacturer FG/supply warehouse, owned by the correct Companies.
- Buying and selling tax templates owned by their respective Companies; use explicit approved zero-tax templates if appropriate.
- The internal pricing/accounting policy and an approval reference. `JV FZD IJV` is an earlier route name, not a newly confirmed finance approval.

**Leave the new policy disabled until these values are approved.**

## 3. Prepare the dedicated execution User

Create a dedicated non-Administrator native ERP User. Do not reuse a terminal login, mirrored operator, Stock Manager or System Manager. Assign a narrowly maintained role matrix manually; the app assigns no User roles or native ERP rights.

| Permission | Required scope |
| --- | --- |
| Sales Order | Read, Create, Write, Submit in the approved Companies |
| Purchase Order | Read, Create, Write, Submit in the approved Companies |
| Company, Warehouse, Item, UOM, Customer, Supplier, Price List, Item Price | Native Read and necessary native link permissions; Company/Item/party restrictions must include the configured records |
| Buying/selling tax templates, tax Accounts, relevant native accounting defaults | Read for configured Company records and any native field/link validation |
| BOM and CFG Kanban Master | Read for the selected manufacturer records |
| Stock Entry, Work Order, Sales/Purchase Invoice, Delivery Note, Purchase Receipt | **No Create** for this ordering account |
| Native Company User Permissions | Explicitly include both Companies for SO and PO; use correct Apply To All / applicable-DocType settings |

Customer, Company, Item and field-level restrictions still apply. If the account lacks an additional native dependency, retain the Failed request, add only the reviewed missing permission and retry the same request.

Manufacturing approval uses a separate native Manufacturing Manager/System Manager with target SO Read, Company scope and the existing native WO permissions. Mirrored Employee permissions remain the existing floor execution authority, not automatic Demand or ERP authority.

## 4. Configure manufacturer Master and tag policy

Create/verify a Wasilah Production Master for `WIN1,5KG`, with the correct BOM, Stock UOM and warehouses. Enable Sales Order Trigger, choose **Production Policy = Sales Order Exact Quantity**, Demand Scope = Customer, and exact internal Customer as Scope Value. Leave extra tolerance zero. Configure operation profiles/material flow and use the existing operation Card/runtime allocation setup.

For Wasilah and this Item, set Material Trace Policy **Production Output Tags = Required Physical Tag**. Keep Batch tracking off. The release action checks this policy before creating production.

## 5. Create the disabled order policy

Open **CFG Kanban → Setup and Permissions → Intercompany Order Policies**.

Fill Source Company = Ijvalai; Manufacturing Company = Wasilah; approved Supplier/Customer, execution User, Price List/Currency, both tax templates, receiving/manufacturing warehouses and approval reference.

Add one Item row: source Item and Manufacturing Item both `WIN1,5KG`, Stock UOM Nos, selected exact-production Master. The pilot deliberately rejects different-Item conversion mappings.

Save with **Enabled unchecked** and **Finance Approved unchecked** until approval is complete. Set finance approval and enable only on dev after reviewed prerequisites. An enabled save validates setup/authority. No route is automatically enabled by migration.

## 6. Set Customer defaults

As Administrator/System Manager, open the approved external dev Customer and set Default Fulfilment Mode = Order to Make and Default Intercompany Order Policy = the new policy. The Customer remains the retail/customer-facing party on the seller SO; it is not copied as the manufacturer Customer.

A new Ijvalai SO inherits defaults. Existing line selections are preserved when Customer defaults are applied; blank/new lines inherit the header. Each line can explicitly select Stock or Order to Make before submission. Submission freezes those selections.

## 7. Test disabled behavior first

Create a **new** dev seller SO with one 100 Nos Order-to-Make line. Submit using a normal Company-authorized sales user while the policy remains disabled.

Expected: one durable **Pending Setup** request, no internal PO, manufacturer SO, WO, Stock Entry or invoice. **View Order Progress** shows the safe pending status. Record IDs; do not delete history.

After finance approval/enable on dev, use **Retry Order Automation** on that SO and supply a reason. The same request is resumed. Alternatively, use a fresh approved dev SO once setup is ready.

## 8. Verify the native order chain

Wait for the short worker or check retained request/error status as Administrator.

Verify exactly one submitted Ijvalai internal PO and one submitted Wasilah SO. The SO Customer represents Ijvalai; Company, 100 Nos, warehouse, internal rates, Currency and taxes must match the approved route. Check reciprocal `inter_company_order_reference` and each SO Item's `purchase_order` / `purchase_order_item`.

Verify one Wasilah Demand per routed SO line, **Waiting Approval**, exact quantity 100 and authorized maximum 100. No Batch or WO exists yet. Retry twice and confirm the same PO, SO and Demand IDs. Add a separate Stock line in a new test SO; it must not appear in the target. Repeat with two Order-to-Make lines for the same Item and verify separate row claims/Demands.

## 9. Approve and execute production

Sign in as the authorized manufacturer manager, open the Demand and select **Approve and Release**. Verify one Cycle, one WO target of 100 and the normal Job Cards. Original Master/BOM/warehouse and SO line must match. Confirm again: no second Cycle/WO.

Operate the existing Kanban operation Cards and scanner workflows. Record actual production and exact output tags/bins. For example, post 25 Nos through the normal partial Manufacture workflow, then the remaining 75 when ready. Verify cumulative accepted output becomes 25 then 100; attempting 101 must be rejected. Cancellation/reversal must reduce posted accepted quantity through normal ERP feedback.

Verify production output is not satisfied by pre-existing FG, tags retain exact source identity, same-WO top-ups work, and another order's stock cannot be mixed into the same tag. Certification against declared output retains its existing pending-stock/Repack gates. No new floor action or automatic production start is introduced.

## 10. Deliver, receive and fulfil

Use the approved existing intercompany Logistics Route/Manifest with the same internal parties, warehouses and Price Lists. Scan the exact posted output tag/bin. Wrong Company/party/warehouse/Price List must be rejected. Split to a compatible exact tag if only a partial quantity should move; one physical tag cannot occupy two warehouses.

Verify the DN rows refer to the exact manufacturer SO line and the PR rows to the exact internal PO line, retaining the original DN-row link. Native ERP delivery/receipt quantities must update correctly once. Verify committed order rates are retained even if the current Item Price changes.

Receive stock into Ijvalai through authorized ERP transactions, then deliver against the original retail SO through its normal workflow. Manufacturer production alone must not mark that retail SO delivered or invoiced.

## 11. Exceptions and acceptance

Test missing price/template, revoked permissions, queue outage, worker retry, manual target drift, source close/hold/cancel, amendment and concurrent confirmations. Use the retained request's real error and controlled source actions. Never edit Draws, stock quantities or request snapshots directly.

For automated native checks, prepare explicit **dev-only** site fixtures named `cfg_b2b_test_policy`, `cfg_b2b_test_customer`, `cfg_b2b_test_seller_user`, `cfg_b2b_test_selling_price_list`, plus `cfg_b2b_allow_test_transactions`. Then run the native test module through the site's normal test runner. It creates new records under FrappeTestCase rollback and does not enable policies or commit transactions. Real after-commit worker timing and independent-connection races still need manual acceptance. Never set these test flags on production.

Record deployed app/ERPNext/Frappe revisions and all document/row IDs in [the acceptance record](TEST_BACK_TO_BACK_ORDER_TO_MAKE.md). Before any later production recommendation, complete the separate Package L1 transfer gate in `docs/TEST_PACKAGE_L1_TRANSFER_KANBAN.md`; it remains partially tested.
