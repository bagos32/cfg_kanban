# Existing-stock adoption: ERPNext v15 batch balance compatibility

Status: source fix and offline checks complete; native dev acceptance pending. No live stock, reservations or tags were modified during these checks.

## What changed

`cfg_kanban.services.stock_adoption._erp_balance(item_code, warehouse, batch_no=None)` is shared by:

- `get_existing_stock_adoption_context`: **Kanban Logistics → Tag Existing ERP Stock** preview.
- `adopt_existing_stock`: locked confirmation, immediately before checking current untagged stock.

The helper examines `inspect.signature(get_batch_qty)` at runtime, following normal decorated-function signatures. It supplies `ignore_reserved_stock=True` only when that named parameter accepts keywords. It retains the selected Item, Warehouse, Batch, `posting_date=today()` and `for_stock_levels=True`. It does not catch an unrelated ERP `TypeError` and retry it as a different API version.

ERPNext **15.65.1** does not accept that keyword. Its supported `get_batch_qty(..., for_stock_levels=True)` still calls `get_auto_batch_nos`, which subtracts Stock Reservation Entry and POS commitments. Therefore merely removing the unsupported keyword is insufficient for identity-only adoption.

On that older signature, the helper uses ERPNext's native pre-reservation readers from `erpnext.stock.doctype.serial_and_batch_bundle.serial_and_batch_bundle`:

1. `get_available_batches(scope)`: posted Serial and Batch Bundle quantities linked to non-cancelled Stock Ledger Entries.
2. `get_stock_ledgers_batches(scope)`: legacy direct-Batch Stock Ledger Entry quantities.

Both retain the same Item/Warehouse/Batch, posting-date and stock-level scope. Their matching Batch/Warehouse quantities are combined once. No reservation quantity is added back to a clamped availability figure. No warehouse-wide Bin value is used for a batched Item.

On newer v15, the supported keyword skips Stock Reservation Entries. Because native pending POS adjustments still affect that API, the same pre-reservation readers are used when POS commitments are returned. Where supported, `do_not_check_future_batches=True` prevents future-dated depletion from masking today's balance and `consider_negative_batches=True` keeps an existing negative discrepancy visible. These options affect this quantity inspection, not ERP reservations or movements.

For **unbatched** adoption, the existing Item/Warehouse `Bin.actual_qty` path is unchanged.

The existing operator responsibility, Item/Batch validation, warehouse/company validation, Bin/Handling Unit locks, current-balance recheck, positive-quantity rule, serial validation, tag identity checks, retry key and audit remain in place. No permission elevation, `set_user`, Stock Entry or ERP reservation release was added. **Available for New Tagging** is actual posted quantity less Active tagged quantity in this exact scope; it is not permission to dispatch ERP-reserved stock.

## Source verification

The published tagged source was retrieved and inspected for both releases; this is not a claim about a connected server's installed revision.

| Release | Named `ignore_reserved_stock` parameter | Supported default call with actual 45 and reserved 5 |
| --- | --- | --- |
| ERPNext 15.65.1 | Absent | Availability 40; the fix uses the native pre-reservation ledger readers for actual 45. |
| ERPNext 15.93.1 | Present | Default availability 40; the supported flag returns 45 for SRE-only commitments. |

Primary source: [15.65.1 Batch API](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/doctype/batch/batch.py), [15.65.1 batch/ledger orchestration](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py), [15.93.1 Batch API](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/stock/doctype/batch/batch.py), [15.93.1 batch/ledger orchestration](https://github.com/frappe/erpnext/blob/v15.93.1/erpnext/stock/doctype/serial_and_batch_bundle/serial_and_batch_bundle.py).

The downloaded `get_batch_qty`, `get_auto_batch_nos` and reservation-combination functions were also executed locally against controlled ledger/hold stubs: both source versions produced availability 40, while the fixed preview returned actual 45 and untagged 10; confirmation produced tagged 45 without a Stock Entry. This proves the source-level reservation distinction, not native database or site authorization acceptance. Downloaded upstream source is not vendored into CFG Kanban.

## Local tests

`cfg_kanban/tests/test_stock_adoption.py` executes the actual CFG preview and confirmation with SQLite-backed ledger fixtures and both verified API signature shapes. The actor is an ordinary **Stock Adoption** operator, `can_override=0`, using a terminal identity; no Administrator elevation is used. This models authorization boundaries and does not substitute for a real operator session on dev.

The 18 checks cover:

- 45 posted units and 35 Active tagged → preview 10 untagged → adopt 10 → actual remains 45 and tagged becomes 45.
- No Stock Entry or ERP balance/reservation write; original Stock Reservation Entry quantities are unchanged.
- Unsupported keyword never sent to the old API; supported keyword and exact scope retained on the new API, including a wrapped function.
- Old supported availability call returns 40 with a 5-unit reservation, demonstrating why it cannot be used as actual balance.
- Mixed legacy and Bundle stock; other Batch, other Warehouse, cancelled and future ledger rows excluded.
- Full reservations and pending POS commitments do not reduce the adoption balance.
- Above-balance confirmation, stale ERP/tagged balance, duplicate retry, missing/wrong Batch and unauthorized actor rejection.
- Unbatched `Bin.actual_qty`, negative discrepancy visibility and no broad catch/retry of internal ERP errors.

Related local verification: **113 targeted tests passed**, including the 18 adoption tests, stock-identity and dispatch checks, and the existing adoption schema/UI contract. A broader standalone Stock Tag Reconciliation run encounters `ModuleNotFoundError: frappe` at its certificate movement dependency; the same failure was reproduced on the unchanged checkout. That existing harness/environment limitation is not counted as a passing regression test and was not changed by this package.

## Dev acceptance — owner-run, pending

The requested environment is **dev**. This checkout has no installed ERPNext/Frappe Bench. The browser approval gate also denied access to `https://dev.fzd.alcazas.com` because of a saved permission policy. No bypass or alternate browser access was attempted. Native tests must be recorded after the owner deploys the patch and uses an authorized test session.

Repeat the following on **15.65.1 / Frappe 15.69.2** and on a newer v15 with the keyword (15.93.1 is the source-verified comparison). Record actual installed versions, CFG commit and operator Employee ID separately for each environment; do not treat a signature-shaped offline test as a second native server.

### 1. Inspect the installed function after deploying

In that dev site's Bench Python console, use this read-only check. It creates no documents and prints no tokens or rates:

```python
import inspect, erpnext
from erpnext.stock.doctype.batch.batch import get_batch_qty
from cfg_kanban.services.stock_adoption import _erp_balance
print('ERPNext / Frappe:', erpnext.__version__, frappe.__version__)
print('Installed signature:', inspect.signature(get_batch_qty))
print('Ignore-reserved keyword:', 'ignore_reserved_stock' in inspect.signature(get_batch_qty).parameters)
print('Adoption actual balance:', _erp_balance('KANBAN_CENDOL_RW1', 'F02 - FZD', 'CDL-26-10-28-005'))
frappe.db.rollback()
```

This Bench check verifies the installed callable and quantity, not normal-operator authorization. The remaining steps use **Kanban Logistics** with the ordinary authorized operator.

### 2. Prepare an isolated 45 / 35 test scope

1. Use dev-only test stock. If the original Item/Warehouse/Batch already has different balances or operational history, create a dedicated test Batch/Warehouse and retain a separate read-only reproduction using `KANBAN_CENDOL_RW1 / F02 - FZD / CDL-26-10-28-005`. Do not overwrite live balances or existing tags to force this fixture.
2. Use normal submitted ERP receipt/transfer documents to establish **45** stock-UOM units in the exact selected Item/Batch/Warehouse. Verify the Batch balance in ERPNext, including the posted Bundle or legacy Batch rows. Setup receipts are expected; the assertion later is that **adoption itself creates no additional Stock Entry**.
3. Register two unused Main tag identities using the existing active Tag Family/range setup. Use the normal adoption workflow to establish **35** already tagged units if no test tags exist yet.
4. Create a submitted ERPNext **Stock Reservation Entry** for **5** units through the existing Sales Order/Pick List workflow. It must reserve this exact Batch/Warehouse: `reservation_based_on = Serial and Batch`, with the matching `Serial and Batch Entry` children. A quantity-only reservation without Batch details does not exercise this original bug.
5. Verify ERP actual is still 45, tagged is 35 and the ERP reservation remains active. Record existing Stock Entry IDs/count and reservation quantities.
6. Add another Batch in the same Warehouse and the selected Batch in another Warehouse, with distinct quantities (for example 120 and 70). Those balances/tags must remain outside the selected scope's result.

### 3. Preview and adopt as a normal operator

1. Sign in to the terminal and scan a normal operator with **Stock Adoption** responsibility; no Supervisor Override is needed for identity-only adoption. Keep optional Cycle allocation blank.
2. Open **Kanban Logistics**, scan the exact Warehouse Operations Card, choose **Tag Existing ERP Stock**, then the test Item and exact Batch.
3. Expect **ERP Actual Stock = 45**, **Already Active under Tags = 35**, **Available for New Tagging = 10**. The 5-unit ERP reservation must not turn these into 40 / 35 / 5.
4. Before accepting 10, attempt **11** using an unused tag. Expect rejection with current untagged 10, and no adoption/tag activation.
5. Confirm **10** with the unused Main tag, physical quantity and adoption reason using the existing scanner/touch controls.
6. Refresh/reopen the preview. Expect ERP actual **45**, Active tagged **45**, untagged **0**. The original ERP reservation is unchanged. Confirm one adoption audit and one tag activation; **no new Stock Entry** since the recorded baseline.
7. Retry the exact recorded confirmation/event token where the test client permits: it must return the original adoption. Attempt a fresh additional unit: it must reject because untagged is now zero.

### 4. Recheck current balance and unbatched behavior

- With a separate fresh 45 / 35 fixture, preview 10. Before confirmation, use another authorized test action to adopt 5 or post a legitimate ERP outflow of 5. The original 10-unit confirmation must now reject against current untagged 5.
- Test a full 45-unit ERP reservation: physical ERP balance is still 45 for tagging; the reservation remains held for its original workflow.
- If POS is used, include an un-consolidated submitted POS commitment for the Batch and verify that ERP actual, rather than adjusted availability, is used. Preserve all native POS records.
- Repeat 45 / 35 → adopt 10 for an **unbatched** test Item. ERP `Bin.actual_qty` remains 45 and no adoption Stock Entry is created.
- Confirm Item/Batch mismatch, missing required Batch and a profile lacking Stock Adoption responsibility still reject normally.

| Native environment | Installed versions / CFG revision / normal Employee | Preview + confirm | Reservations + second scope | Over-balance + stale + unbatched | Stock Entry delta |
| --- | --- | --- | --- | --- | --- |
| Older dev | Pending | Not run | Not run | Not run | Not measured |
| Newer v15 dev | Pending | Not run | Not run | Not run | Not measured |

Native acceptance remains open until both rows contain actual results. Existing Package L1 Transfer acceptance in `docs/TEST_PACKAGE_L1_TRANSFER_KANBAN.md` remains independent and partially tested.
