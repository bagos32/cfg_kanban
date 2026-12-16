# Kanban Floor — multi-company Stock Balance

Implementation base: `5c08f7a`. Owner commit and deployment: **Pending**.
This increment is a signed-in Desk board. Multi-company browser-paired TV access
is a separate increment; existing paired displays keep their current behaviour.

To cycle several saved Stock Balance or other Dashboard profiles in one screen,
create a separate **Profile Sequence**. It completes every page of each source
before moving to the next and loops. Multiple named combinations can reuse the
same profiles; see [combined Profile setup](USER_GUIDE_DASHBOARD_SEQUENCES.md).

## Configure the saved screen

1. After the owner deploys the code using the normal migration, asset build, cache
   clear and restart, open **CFG Kanban Dashboard Profile**. Create a new Profile
   for this view rather than converting an operational workstation profile.
   No additional Google, S3, voice environment or external service is needed.
2. Enter **Profile Name**, enable **Active** (`active`), select **View Type**
   (`view_type`) = **Stock Balance** and keep **Access Mode** (`access_mode`) =
   **Read Only**. Generic single-Company, Warehouse and workstation filters are
   hidden for this view; the Stock tables below define the complete saved scope.
3. In **Stock Companies (display order)** (`stock_companies`, child DocType
   **CFG Kanban Stock Company**), add one row per Company. Drag rows to set the
   company-column order. Select **Warehouse Scope** (`warehouse_scope`) explicitly:
   **Selected Warehouses** or **All Eligible Warehouses**. There is no implicit
   all-company or all-warehouse fallback. Use 1–8 distinct companies.
4. For every **Selected Warehouses** Company, add its Company and Warehouse to
   **Selected Stock Warehouses** (`stock_warehouses`, child DocType
   **CFG Kanban Stock Warehouse**). Use active leaf Warehouses owned by that
   Company. Groups, disabled Warehouses and Warehouses whose **Warehouse Type**
   (`warehouse_type`) is **Transit** are rejected. For **All Eligible Warehouses**,
   leave that Company's selection rows empty: all its eligible leaves are resolved
   on every request, including newly created Warehouses. Each Company needs at
   least one eligible Warehouse. A lorry may be selected as an ordinary leaf
   Warehouse when its posted ERP balance is part of the intended scope.
5. In **Stock Items** (`stock_items`), select one or several active ERP stock
   Items. The native multi-select shows each choice as a removable pill. Leave it
   empty for all permitted Items within the existing **Item Group** (`item_group`),
   which includes subgroups. When both are set, every selected Item must match the
   group; clear Item Group to choose across groups. Only Items with **Maintain Stock** enabled
   (`is_stock_item=1`, `disabled=0`) appear. Non-stock Operational Inventory is
   deferred. **Show Items with Zero On Hand** (`stock_include_zero_items`) defaults
   on. Turning it off hides Items with zero in every selected Warehouse, including
   their safety-stock shortfalls; offsetting positive/negative positions remain.
6. In **Stock Balance Columns** (`stock_columns`), choose the details to display
   from the approved catalogue below. Drag rows to order, toggle **Show**
   (`enabled`), and set **Width Weight** (`width_weight`, 1–100). Open a row for
   **Alignment** (`alignment`) and **Format** (`display_format`). The default
   enables all six choices. **Reset Default Columns** restores them, and
   **Stock Balance Layout Preview** (`stock_layout_preview`) shows relative widths.
   Keep Item and Stock UOM visible so quantities can be interpreted correctly.
7. Keep **Highlight Below Safety Stock** (`stock_highlight_safety`) enabled to
   mark rows with text and a coloured edge. Set the threshold in the native
   **Item → Safety Stock** (`safety_stock`), as described below.
8. Start with **Refresh Interval** (`refresh_interval_seconds`) = **30** seconds,
   **Stock Rows per Page** (`stock_page_rows`) = **25**, **Maximum Stock Items**
   (`stock_max_items`) = **500**, and **Show Statistics** (`show_statistics`) on.
   Supported bounds are refresh 10–300 seconds, page size 5–100 and maximum Items
   1–2,000. There are at most 2,000 selected Warehouses, 50,000 source Bins and
   50,000 Item/Warehouse detail positions. An oversized scope is refused, never
   silently truncated. Narrow the Item Group, exact Item or Warehouse selection.
9. Save, then choose **Open Saved Screen** to open
   `/app/kanban-floor?profile=<saved profile ID>`. The Floor profile selector also
   lists readable active Stock Balance profiles. Wide screens use a table;
   small screens stack labelled company quantities within each Item row.

Enable **Use ERPNext Company Abbreviations** (`stock_company_abbreviations`) if
shorter company headings are wanted. It defaults off, retaining full names.
The full Company identity remains in the warehouse breakdown and permissions.

## Selectable list details

All choices use the existing **CFG Kanban Dashboard Column** child table, shared
with Sales Order Delivery Queue, Service Task Floor and Process Synchronization
Board. The Stock provider accepts only these six keys; arbitrary DocType fields,
pricing and valuation fields are not available.

| Column | Internal key | Meaning |
| --- | --- | --- |
| Item | `item_code` | ERPNext Item code; stable row identity. |
| Item Name | `item_name` | Native Item name, separately selectable from its code. |
| Stock UOM | `stock_uom` | The Item's Stock UOM for every quantity in that row. |
| Company Balances | `company_balances` | Expands to one column per saved Company, in Stock Companies row order. Its width is shared equally between those columns. |
| Combined On Hand | `combined_on_hand` | Sum of the complete saved company scopes, even when Company Balances is hidden. |
| Safety Stock | `safety_stock` | Native Item Safety Stock, shown once, not repeated or added per Company. |

Use 1–6 enabled choices with no duplicate configured columns. An empty column
table uses the defaults; an explicit table with every row hidden is invalid.
Auto/Left/Center/Right alignment is supported. Numeric columns accept Auto,
Text, Whole Number or One Decimal; text columns accept Auto or Text. Date formats
are invalid for this catalogue. **Auto** retains native stock precision (Bin
`actual_qty` precision, otherwise System Settings `float_precision`, otherwise 3).
Display rounding changes presentation only; calculations, safety comparison and
warehouse details use the underlying quantities. Warehouse details show ERP
precision even if a company column is deliberately rounded for the board.

## Safety Stock definition

Enter a zero or positive **Item.safety_stock** in that Item's **Stock UOM**. The
board uses this one Item-level threshold against **Combined On Hand** for the
selected Warehouses. It does not multiply the threshold by Company count and does
not substitute warehouse reorder levels, projected quantities or purchase UOMs.

Example: FLV_WATER has **Safety Stock = 2,500 Litre**. Selected Company A
Warehouses total **1,800 Litre** and Company B totals **600 Litre**. The row shows
**Combined On Hand = 2,400 Litre**, **Safety Stock = 2,500 Litre**, and **Below Safety
Stock**. At exactly 2,500 it is not below. Blank/zero is displayed as numeric zero
with **No positive threshold**; it does not generate a safety warning. Invalid or
negative threshold data makes the snapshot unavailable instead of inventing zero.

The optional Below Safety Stock statistic counts Items, never summed quantities
across different Items/UOMs. Hiding the Safety Stock column does not turn off its
highlight. If both the column and highlight are off, the provider does not read
or return the threshold. Whenever the threshold is used, native Item field Read
is required on every request, including cached requests. No Item preset, stock
movement, replenishment Card, purchase request or allocation is created or changed.

## Quantities and warehouse drill-down

The source is native **Bin.actual_qty**, one balance per Item and Warehouse,
aggregated once in Item Stock UOM. Bin represents the latest posted ERP quantity
on the supported ERPNext v15 release; its native implementation reads ledger
closing balances, not the lifetime sum of `Stock Ledger Entry.actual_qty`.
See the [version-pinned Bin implementation](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/doctype/bin/bin.py)
and [native Item metadata](https://github.com/frappe/erpnext/blob/v15.65.1/erpnext/stock/doctype/item/item.json).

- Tagged, untagged, batch and certificate-split stock contribute their ERP balance
  once. This provider does not add Handling Unit/tag rows to ERP stock.
- Draft receipts, draft Stock Entries, expected inbound quantities, provisional
  output and Kanban WIP are excluded. Intercompany receiving stock appears when
  its ERP receipt posts. Transit Warehouses remain outside Combined On Hand.
- On Hand is not free/available-to-dispatch stock. Reservations and holds are not
  subtracted. Use existing dispatch/availability controls to decide what can move.
- Negative posted stock remains negative. A readable selected Company with no Bin
  for the Item shows numeric zero. Missing permission or invalid source data is an
  unavailable/error state, never a fake zero.
- This is a latest posted balance, not a historical as-of report. A future-dated
  active ledger posting in the selected scope blocks display because native Bin
  may already include it; review that scope before comparison to today's report.

Tap/click a Company quantity to open **Stock Warehouse Breakdown** for that Item.
The dialog lists every selected leaf, including zero quantities, with Stock UOM,
Company total and snapshot time. The underlying warehouse quantities sum to the
company cell from the same snapshot. The request rechecks current access and
resolves the saved Profile; client-supplied Warehouses cannot extend the scope.
If the snapshot changed/expired, close and refresh before reopening it.

## Access, refresh and recovery

This first increment uses the signed-in **ERPNext Desk user**, the existing
Dashboard entry roles and native Read permissions on the saved Profile, Company,
Warehouse, Item and Bin. Profile child settings inherit parent access. This board
does not invoke the operator mirror or change direct ERPNext permissions.

Every saved Company, eligible selected Warehouse and source Bin must be readable
in full. A partial Company/Warehouse/source result is refused so a partial sum
cannot appear as Combined On Hand. Native Item restrictions filter visible Item
rows; an exact selected Item that cannot be read is refused. Item Group Read is
required when that filter is used. Restricted quantity/UOM/Safety Stock fields
are checked as well as document and Company scope. No costs, contact details,
credentials or private media are projected.

Results are cached per site, user, saved configuration and current source
membership for at most **30 seconds** (or the shorter refresh interval).
Permissions and membership are checked before every cache hit and drill-down.
Posted quantity updates can take one cache lifetime to appear. **Refreshed** is
the data-build timestamp, not just the time the browser contacted the server.

An open warehouse dialog pauses normal refresh; it does not keep data indefinitely
live. The Floor clears old balances on request failure, unavailable scope or
expiry. Expiry is twice the configured refresh, at least 30 and at most 300 seconds,
measured from the data age and request start. The same rule clears an open detail
dialog. Close it and select **Refresh** after resolving the cause. Late responses
from a different/older profile request cannot replace the current board.

Version 2.72 supports Stock Balance on `/kanban-display` after explicit Device
**Approved Companies** authorization. Select every saved Stock Company before
choosing this source, directly or in a Profile Sequence. TVs render quantities as
plain text; warehouse breakdown remains signed-in Desk only. Existing paired
TVs stay primary-only until configured. See [TV setup](USER_GUIDE_NETWORK_DISPLAY_COMPANIES.md)
and [TV acceptance](TEST_NETWORK_DISPLAY_COMPANIES.md).

Record native results using [the acceptance guide](TEST_STOCK_BALANCE_FLOOR.md).

## Administrator complete-scope denial — 16 December 2026 correction

If the original Stock Balance release reports **Stock Balance cannot read its
complete saved scope** even for Administrator, deploy the Profile Table Read
correction (base revision `1644b26`) and refresh the saved screen. No additional
role, User Permission or Company grant is needed to fix this code error.

The original check incorrectly required `stock_companies`, `stock_warehouses` and
`stock_columns` to appear in Frappe's permitted database-field catalogue. These are
Table containers, which that catalogue intentionally excludes. The correction
checks the containers' exact Table metadata and any higher Read permission level
separately. The child value fields still use Frappe's native parent-aware field
permissions. No Administrator bypass or unrestricted quantity query was added.
Genuine Company, Warehouse, Item, Bin, Profile and field restrictions continue to
reject incomplete scope. See the [regression and live retest](TEST_STOCK_BALANCE_FLOOR.md#profile-table-read-correction--16-december-2026).

## Multi-Item selection and Company abbreviations — 16 December 2026

Update base: **2090791**. Owner commit/deployed revision: **Pending**.

- **Stock Items** is `stock_items`, a native **Table MultiSelect** using the child
  DocType **CFG Kanban Stock Item**, whose required Link is `item_code` → **Item**.
  Choose the first Item, then search/select more. Remove a pill to remove that
  Item. Save before reopening the saved screen. The board keeps stable Item Code
  order; selection order does not reorder production or stock operations.
- The post-model-sync patch
  `cfg_kanban.patches.v1_12.migrate_stock_balance_item_selection` moves an existing
  Stock Balance Profile's single `stock_item` into `stock_items` and clears the
  hidden legacy fallback. Existing new multi-selections are preserved. Reruns do
  not add duplicates. Removing the final pill therefore selects all permitted
  Items within Item Group; it cannot resurrect an old hidden single selection.
  The patch only changes Profile configuration, never stock or tag records.
- Item Group and selected Items apply together. Invalid, duplicate, disabled or
  non-stock selections are rejected. Clear Item Group when selecting Items across
  different groups. Every explicitly selected Item must remain readable; a hidden
  selected Item refuses the snapshot, rather than displaying a partial list as
  the configured selection. Unfiltered profiles retain native Item row filtering.
- Summary, safety counts and warehouse source queries are limited to the saved
  selection. A direct drill request for an unselected Item is refused. Changing
  the selection invalidates the old stock snapshot/detail token. Maximum Stock
  Items and source bounds still apply.
- **Use ERPNext Company Abbreviations**, `stock_company_abbreviations`, is a Check
  field defaulting to **off**. Enable it to use the actual **Company.abbr** in
  company-column headings. Blank/whitespace-only abbreviations use full Company
  Name. Duplicate labels append Company Name so columns stay distinguishable.
  Native Read of `Company.abbr` is required when enabled; it is not read when off.
  Company identities, ordering, stock sums and drill requests continue to use the
  full Company record. This is a heading preference, not a Company scope change.

Use the normal owner-run migration/build/cache/restart sequence, then reload the
Dashboard Profile form. Live migration and native multi-select interaction remain
part of [site acceptance](TEST_STOCK_BALANCE_FLOOR.md#multi-item-selection-and-company-abbreviations--16-december-2026).
