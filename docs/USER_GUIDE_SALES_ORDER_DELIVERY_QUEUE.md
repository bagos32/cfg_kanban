# Sales Order Delivery Queue — setup and first test

Implemented 3 December 2026 as the next read-only Dashboard Profile provider. This
is a development milestone; live ERPNext/TV acceptance is still required. Browser
Pairing remains the TV authentication method. No MAC, certificate or USB method
is introduced.

## What appears on the screen

One row represents **one Sales Order Item**, not a whole Sales Order. A Sales Order
with three Items/delivery dates can therefore appear three times. The default view
sorts by the earliest outstanding line delivery date. Counters count **lines**, not
orders or mixed-unit quantity totals.

| Field | Meaning |
|---|---|
| Ordered / Delivered / Outstanding | Quantities in that line's order UOM; outstanding is `max(0, qty - delivered_qty)`. |
| In production | Remaining quantity of submitted **In Process** Work Orders explicitly linked to this SO line, converted from stock UOM to order UOM. |
| Posted | ERPNext Work Order `produced_qty`; separate from in-production and not-started quantities. |
| Not started | Open quantity on explicitly linked submitted Work Orders in Submitted / Not Started states. |
| Allocated ready | Remaining exact order-line allocations in eligible prepared Dispatch Plans, capped to the SO's outstanding quantity. This can include goods already loaded on the assigned lorry. |
| Shared unallocated (small text) | Conservative free physical stock in this line's explicit warehouse after recorded commitments. It is shared across orders, not allocated to this customer. Do not add repeated hints across orders. |

Make-to-Order rows show **In production** prominently, with posted/not-started
quantities below. Standard stock rows show **Allocated ready**, with the shared
unallocated hint in smaller text. The separate **Allocated Ready** column is also
available if the office wants to display it alongside MTO supply.

Production is linked through native Work Order `sales_order` + `sales_order_item`,
or the existing exact MTO Kanban Cycle → Work Order relationship. A Work Order found
through both paths is counted once. Shared Stock Replenishment Cycles do not become
exclusive production for one SO. Unlinked production is shown as unknown/unlinked,
not invented as 0% or 100% complete.

In-production quantity is open ERP manufacturing supply (`qty - produced_qty` on
In Process Work Orders). Reported operation/micro-cycle output awaiting its ERP
manufacture receipt remains open supply; this is not a measurement of machine work
left, QC release or finished stock available to ship.

## 1. Deploy the change

Use the normal CFG-only pull, **migrate**, build, cache clear and restart workflow.
Migration adds `CFG Kanban Dashboard Column` and delivery-view settings on the
existing Dashboard Profile. No Sales Order, Work Order, stock or reservation data
is migrated or changed. No new Python/JavaScript dependency or ERPNext version is
required. Reload Kanban Floor, Display Manager and each TV page after building.

## 2. Create the office profile

1. In ERPNext search **CFG Kanban Dashboard Profile**, then **New**.
2. Set a clear Profile Name, for example **Delivery — next 14 days**.
3. Choose **View Type → Sales Order Delivery Queue**.
4. Use **Read Only**. This provider stays read-only even if a saved profile says
   Operator/Supervisor; it provides no dispatch/reorder/production commands.
5. Select the production/selling **Company**. Optionally set Customer, Item Group,
   Production Line and Warehouse. A selected Warehouse must belong to the Company.
   Workstation selection is not required for this view.
6. Start with:

   | Setting | Suggested first test |
   |---|---|
   | Delivery horizon | 14 days ahead |
   | Include overdue | Checked |
   | Include fully delivered | Unchecked |
   | Include on hold | Unchecked; enable only when you want visibly marked held orders |
   | Group / sort / direction | Delivery Date / Delivery Date / Ascending |
   | Rows per page | 8 maximum; TV reduces this for readability/portrait/large text |
   | Maximum queue lines | 200 |
   | Show explicitly linked MTO production | Checked if the reader has manufacturing access |
   | Only lines with linked Kanban Cycles | Unchecked, so standard Sales Orders remain included |
   | Refresh interval | 30 seconds |

7. In **Delivery Queue Columns**, tick the required columns, arrange their row order,
   and adjust **Width Weight**. Weights are relative and need not total 100. The
   preview shows the relative layout. Use **Reset Default Columns** to restore the
   eight-column order/quantity/supply layout. Save after resetting.
8. Save, then click **Open Saved Screen**. Desk provides Previous/Next Page controls;
   the TV rotates automatically using its existing page-rotation setting.

The general Warehouse, Customer, Item Group and Production Line fields filter the
order queue; they do not create a warehouse-stock table. A full warehouse stock
provider and dedicated QC panel remain separate follow-up work.

## 3. Permissions

The current office user's native read scope controls Kanban Floor. The approving
manager's native read scope controls the paired TV. For matching results, use the
same profile/Company and equivalent data access.

- Core order rows require native read/field access to **Sales Order** and its
  **Sales Order Item** table, plus the selected Company/filter references.
- Linked production needs read/field access to **Work Order** and **CFG Kanban
  Cycle**. Missing optional access produces an explanation; it grants no new role.
- Allocation/supply needs read access to the existing **Dispatch Plan, Plan Line,
  Dispatch Allocation, Delivery Allocation, Route Stop, Delivery Outcome and Route
  Change Request** records and their relevant child tables. Tagged/batched readiness
  additionally uses permitted Handling Unit / Batch records.
- The small unallocated hint needs permitted **Warehouse, Item, Bin, Handling Unit
  and Stock Reservation Entry** data. Complete scoped reservation visibility is
  required; partially hidden commitments must not inflate the hint.

Use native read-only permission configuration appropriate to the person's job.
No new write permission is required or automatically granted. Stock-role users can
see this profile in the selector when they also have native Sales Order Read;
production controls retain their existing manufacturing-role checks.

TV approval still uses the existing **System Manager / Manufacturing Manager**
authorization. A Sales Manager can configure a permitted profile, then have an
existing display manager approve/configure the TV. Guest receives no ERP roles,
ERP login or arbitrary document access. Field/Company/record access is rechecked
on cached snapshots too.

This new view intentionally displays approved SO numbers, customer names, Items,
dates and quantities. It does not request prices, invoice amounts, addresses,
Employee details or customer account balances.

## 4. Assign it to the TV

1. Open **CFG Kanban Display Manager**.
2. Select the intended existing Display.
3. Set Dashboard Profile to the saved Sales Order queue. Keep the same Company.
4. Enter a reason and click **Configure**. Reload the TV once after deployment to
   load the updated assets. An existing valid pairing can stay in use.
5. For a new TV, use its own Browser Pairing code and **Register New Display** as
   usual. Confirm the assigned device name/location in its footer.
6. For a text-heavy queue, start with 100% scale and 20–30 second page rotation;
   inspect readability on the actual panel. All source lines within the configured
   maximum rotate through the pages; a queue-limit warning identifies extra matches.

## 5. Supply rules and current boundaries

- Allocation readiness comes from recorded prepared Plan states, not merely a
  requested/picking quantity. Active review, completed/skipped/cancelled stops,
  cancelled lines, and held SOs do not claim dispatch-ready quantity.
- Released audit rows do not count. Delivered, pending-delivery, refused and
  cancelled portions are removed from their source, and allocation IDs are not
  summed twice. Expired/disabled Batches, held/expired or mismatched tags and
  unconfirmed loaded allocations do not claim ready quantity.
- Repeated SKUs on manual/non-office Plans need an unambiguous exact SO-row link.
  The view does not guess which date commitment an aggregated SKU reservation serves.
- The small free-stock hint subtracts tagged ownership, current untagged commitments,
  active delivery quantities and return holds. ERP stock reservations are subtracted
  conservatively too; overlapping ERP/CFG reservations can make this a lower figure.
- A detected ERP/tag/commitment mismatch makes the affected hint unknown and can
  mark same-warehouse readiness unknown pending reconciliation. It does not adjust
  tags or ERP stock.
- **Batch/serial free, unallocated availability is deliberately not inferred from
  warehouse totals.** It shows a separate-stock-view explanation. Explicit prepared
  allocation readiness still checks the known Batch/tag identity and expiry. The
  future stock panel needs its own batch/serial, QC, dimensional and stock-ledger
  acceptance before providing a complete unallocated figure for those items.
- Non-stock/Product Bundle lines from DN-required orders can appear as commitments;
  their component availability is not invented as a warehouse total.
- Header `skip_delivery_note`, draft/cancelled/closed orders, non-positive lines and
  supplier drop-ship lines are excluded. Fully delivered/billing-only records are
  excluded by default. Each line's delivery date takes priority; an order-header
  fallback is explicitly marked. Fully missing dates have their own counter.
- SO quantities remain the demand authority. Actual picking/loading, batch/QC,
  expiry, credit/permissions, stock posting and DN creation continue through the
  existing controlled workflows. This view reserves, releases and posts nothing.

## 6. First live verification

Use the development site and legitimate test transactions. Do not edit existing
production documents merely to change the screen.

1. Create a submitted SO with two dates on two lines and a partial posted delivery.
   Confirm due order, quantities/UOM and counts on both Floor and TV, across all pages.
2. Create a legitimate MTO Work Order linked to the exact SO Item. Compare in-process,
   not-started and posted quantities. A shared replenishment WO must not inflate it.
3. Prepare a standard customer's Dispatch Plan through the existing picking workflow.
   Confirm allocated-ready quantity, then partial delivery/refusal/cancellation and
   compare the reduction. Verify a QC-held/expired tag contributes no ready quantity.
4. Compare the faint unallocated hint against the scoped test inventory/reservations.
   Check a carton conversion and repeat the same Item on two SOs: the shared pool
   must not be treated as two independent supplies.
5. Try a Company-limited/read-only user and an authorizer with removed field access.
   Hidden commitments must not inflate supply; TV permission rejection clears its
   customer/order content. Keep browser pairing, CSRF, expiry/revocation and stale
   clearing checks intact.
6. Record deployed Git revision, profile, TV/browser, documents and observed results
   in [TEST_SALES_ORDER_DELIVERY_QUEUE.md](TEST_SALES_ORDER_DELIVERY_QUEUE.md).

Source reads are bounded: 1,000 matching SO parents, 5,000 source lines, 2,000 linked
WO/cycle/Plan scope and 5,000 supply records per read. Large optional supply scope
becomes unavailable rather than blocking the order list. Core scopes exceeding
bounds require narrower profile filters. Cache lasts up to 30 seconds and is scoped
to site, Company, reader, full profile configuration and site date. Warm-cache
permission checks still run. Measure native SQL/Redis/latency under the actual TV
count before accepting capacity; fixture timings are not production sizing.
