# Item packed-weight preset for Office Delivery Trip

Implementation verification uses offline fixture documents. Native ERPNext site
acceptance has **not been run**. This feature posts no ERP documents, reserves no
stock and makes no Google request.

## Setup and operator steps

1. Deploy the code with the normal CFG Kanban migration, build, cache clear and
   restart. Migration installs the Item custom field and the child-row
   initialization field. Reload Desk so it receives the updated Item metadata
   and Office Trip helper. No new dependency, Google setup or data backfill is
   required.
2. A user with native **Item Write** permission opens the Item master and enters
   **Default Packed Grams per Stock UOM**, beside **Weight per Unit**. The new
   field is optional. Enter only a positive number in grams, including packaging,
   for one **Item Stock UOM** (up to six decimal places).
3. For example, a packed carton weighing 6 kg and containing 12 Nos means
   `6000 / 12 = 500 g/Nos` when Item Stock UOM is Nos. Enter **500**, not 6000.
   The preset does not use or convert ERPNext Weight per Unit / Weight UOM.
4. Use the usual native **Office Delivery Trip** form and SO Inbox. Add a stock
   Item to its exact customer stop. The new assignment copies the preset once
   into **Packed Grams per Stock UOM**. Expand the assignment row to review it.
5. Staff with native Trip Write permission may change this saved row weight
   while the Trip is an editable Draft without generated dispatch work. Use the
   actual packaging for that shipment. Save explicitly. Refresh Orders,
   Assign / Update, recalculation and reopening preserve the row's weight.
6. If there is no Item preset, enter the shipment weight manually. Existing
   assignments, including old blank ones, are never backfilled from Item. A
   deliberately cleared default also stays unset. The planner continues to
   require valid weights, confirmed load assumptions and a sufficient payload.
7. Later Item edits affect only new assignments on eligible Drafts. Planned,
   dispatch-generated and started Trips retain the existing planner editing
   restrictions. The copied weight does not verify the load automatically.

The SO Inbox uses the user's native Item Read permission, as the Trip save path
already does. Company, Sales Order, customer-stop and assignment-quantity checks
remain in place. No new role or permission bypass is introduced.

## Live acceptance checklist — test data only

Use a stock Item with Stock UOM **Nos**, a submitted Sales Order with enough
undelivered quantity, and otherwise valid Draft planner inputs. Do not use a
live delivery or generate dispatch merely to test these defaults.

| Test | Expected | Live result |
| --- | --- | --- |
| Save Item preset 500; assign 24 Nos to a new Draft Trip | Assignment weight 500; planner load 12000 g / **12 kg** | Not run |
| Override to 550; save, reload and recalculate | Weight **550**; load **13.2 kg** | Not run |
| Change Item preset to 625; reopen the existing Trip | Existing weight remains **550** | Not run |
| Add 24 Nos to another new Draft Trip | New row **625**; load **15 kg** | Not run |
| Leave another Item preset blank, even with ERP Weight / Weight UOM set | New row unset; manual 550 saves and is used by the planner | Not run |
| Clear a copied preset before first save, then save and reopen | Still unset; no silent re-default | Not run |
| Save blank Item preset / zero / negative / text | Blank allowed; zero, negative and invalid text rejected | Not run |
| Refresh Orders / Assign Update / change assigned quantity | Saved manual weight unchanged; total uses the new quantity | Not run |
| Save several newly assigned rows together through the API/bulk path | Each blank new stock row receives its own Item preset once | Not run |
| Edit weight after Mark Planned or dispatch generation | Existing planner guard rejects the edit | Not run |
| Run the normal migration again | One optional Item custom field; saved Item and Trip values preserved | Not run |

## Implementation and automated verification

- `install._custom_fields()` and `after_migrate()` use native custom-field
  installation; the Item validate hook enforces a positive finite decimal.
  The optional preset uses validated Data rather than Float because Frappe v15
  serializes an empty Float as zero. This preserves the distinction between
  **unset** and a forbidden explicitly configured **0**.
- SO Inbox provides the permitted Item preset. The shared client assignment
  helper copies it for newly created rows only. The common server validator also
  covers multiple new rows saved together and the follow-on Trip builder.
- A hidden initialization flag preserves a user's intentionally cleared default
  before the first save. Existing assignments are detected by their exact Sales
  Order / Sales Order Item identity, including legacy rows without this flag.
- Planner inputs and calculation remain unchanged: saved stock quantities times
  saved packed grams, then the existing payload and readiness checks.
- `test_item_packed_weights.py` exercises the real office/planner functions with
  fixture documents, including 24 Nos × 500, manual overrides, Item edits, bulk
  and follow-on rows, blank legacy rows, permissions, frozen inputs and repeated
  installation. `test_office_delivery_trip_ui.cjs` covers the client defaults,
  refresh/update preservation and deliberate clearing.

Record deployed revision, tester and results in the table before marking live
acceptance complete. Offline fixtures do not establish production acceptance.

Automated results (4 December 2026): **301 Python checks passed** across the new
packed-weight tests, Office Trip, planner model/service, Mark Planned, Google
route basis, dispatch generation, follow-on Trips, installation/schema and
pending replenishment permission regressions. **74 Node UI checks passed** for
Office Trip, route planner/settings and follow-on controls. Office Trip helper
JavaScript syntax validation passed. No Bench site or production data was used.
