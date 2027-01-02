# Genealogy G2 — paged History and continuous reading

Prepared for development testing. Production is untouched by this change. Use this guide instead
of G1's former **Load Full Evidence** and hard displayed-facts-expiry instructions.

## Why the old screen disappeared

G1 deliberately cleared displayed facts after sixty seconds. The message said the operator
credential **has not been removed**. The live diagnostics showed an active operator session; this
message was a view-freshness boundary, rather than evidence of an ERP/operator logout. Scrolling
did not restart that timer.

The Explorer now revalidates current facts and the selected History page in the background.
Successful revalidation preserves the selected page, filters, scanner focus and scroll position.
Polling does not extend Employee inactivity expiry. A changed operator/browser, expired session,
revoked authorization or stale data that cannot be revalidated still clears protected facts and
leaves an explicit reason and retry controls. No localStorage credential is deleted by this view.

## Operator steps

1. After the user installs this change **on dev**, builds assets and restarts, hard-refresh the dev
   browser. Use the normal ERP login and, where required, scan the Employee operator QR.
2. In Logistics, scan the actual Stock Tag/bin and choose **Full Genealogy**. It still opens
   **Current Overview**: live contents and five latest permitted quantity/movement activities.
3. Choose **History / Evidence Pages**, or scan `CFG:CMD:GENEALOGY_HISTORY`. The old
   `CFG:CMD:GENEALOGY_DETAILS` label opens the same History view.
4. Choose one History section. The normal History page is **20 records** (fill episodes use **10**), defaulting to the last seven
   calendar dates in site time. Use **Next Page / Previous Page**; old pages are replaced, not
   appended to the DOM or accumulated in a browser cache. The server caps any API page at 50.
5. Use **All dates**, **Today**, **Last 7 days** or **Last 30 days**. Enter an **Exact document
   reference** to search that selected section's recorded references, including its evidence ID.
   Exact-reference search removes the implicit seven-day window; dates deliberately entered or
   chosen by the operator remain in force. It is an exact match, not a global fuzzy search.
6. Item, Work Order, Job Card and movement-type filters appear where the selected source records
   those fields. They use the recorded source fields; a hidden field cannot be inferred through
   filtering. The timeline's exact reference can find a recorded WO/Job Card reference, but it
   does not search otherwise-unreadable Stock Entry fields to infer indirect links.
7. A physical container's ordinary History concerns itself and its **current** loaded fills.
   Choose **Current / Previous Fill Episodes** for earlier loads. **Inspect Fill** scopes subsequent
   evidence to that exact recorded content identity. Original loaded quantity is historical, not
   its current balance. An inaccessible former fill remains an opaque boundary.
8. In **Manufacture, Repack and Material Trace**, use **Materials / Outputs** to inspect the selected
   root-related trace's input/output rows. In **Certification Runs / ERP Settlement**, inspect
   Inputs, Outputs or Reports for that exact root-related Run. These are separate bounded pages.
9. **Print Current History Page** performs a fresh authorized read of the selected section, date,
   exact reference, fill and page. It does not print an entire lifetime history. Native ERP forms
   require native document Read; Employee terminals stay within the read-only Explorer.
10. **Overview** returns to current facts. Scanning another tag authorizes it as a new root.
    **Cancel** clears this investigation without ending the operator session.

## Scanner-only controls

Print these from **Kanban Operator → Scanner Command Labels**. Every command below starts
with `CFG:CMD:`; printed Stock Tag/bin identities remain ordinary identity QR labels.

| Suffix | Action |
|---|---|
| `GENEALOGY` | Open Explorer / refresh current identity |
| `GENEALOGY_HISTORY` / `GENEALOGY_DETAILS` | Open the selected History section |
| `GENEALOGY_OVERVIEW` | Return to current contents and five latest movements |
| `GENEALOGY_SECTIONS` | Numbered section choices, including all History categories |
| `GENEALOGY_FILTERS` | Choose a supported filter; scan its value next |
| `GENEALOGY_SEARCH` / `CONFIRM` | Apply the captured filters |
| `GENEALOGY_ALL_DATES` / `GENEALOGY_TODAY` | Select all dates / today |
| `GENEALOGY_7_DAYS` / `GENEALOGY_30_DAYS` | Select the site-date window |
| `GENEALOGY_CLEAR_FILTERS` | Reset filters to the default seven-day selection |
| `GENEALOGY_NEXT` / `GENEALOGY_PREVIOUS` | Page current contents or the selected History |
| `GENEALOGY_INSPECT` | Select a visible fill, trace or Run; Run then offers Inputs/Outputs/Reports |
| `GENEALOGY_CONTAINER` | Return to the scanned container's fill episodes |
| `GENEALOGY_TAGS` | Choose an authorized tag from the currently visible page |
| `GENEALOGY_PRINT` | Fresh print of the selected overview / History page |
| `GENEALOGY_REFRESH` | Reload the root overview |
| `SCROLL_UP` / `SCROLL_DOWN` / `SCROLL_TOP` / `SCROLL_BOTTOM` | Scroll while retaining scanner input |
| `CAMERA_CARD` | Existing camera scan |
| `CANCEL` / `NEXT_CARD` | Clear investigation; keep operator credential |
| `SWITCH_OPERATOR` / `LOGISTICS_PANEL` | Identify another Employee / return to Logistics |

Use `CFG:SELECT:1` through `CFG:SELECT:10` for numbered choices.
`NEXT_MATERIALS` / `PREVIOUS_MATERIALS` page choice lists. Enter and Tab scanner terminators remain
supported. No arrow disclosure or mouse is required. Filter date payloads use `YYYY-MM-DD`.

## Implementation and authorization

- New POST methods in `cfg_kanban.services.genealogy` are `get_genealogy_history`,
  `get_genealogy_history_print` and `open_genealogy_history_reference`.
- `genealogy_history.py` builds only the selected table's root/fill-related query. SQL filters,
  a stable timestamp/name keyset and candidate limits precede document projection. There is no
  history COUNT, offset paging, graph traversal or eager `Evidence.collect()` in this Page path.
- All existing categories remain accessible as individual pages: movement, fill episodes, trace
  headers/lines, material draws, executions, untagged ERP-row evidence, issued certificates, Sets,
  certification Runs/inputs/outputs/reports, serial membership, manifests and delivery allocations.
- A per-request rejection budget is at most 150 candidates. A budget-limited page is labelled
  incomplete and permits continuation; it never claims an exhaustive private or authorized count.
- Opaque server continuations expire after ten minutes. They bind the ERP browser/Employee session,
  root, root context, exact fill identity, authorization stamp, filters, section, page size and query
  watermark. They carry no client-visible stock DTO. Live revalidation renews the current page's
  continuation. Changed/expired continuations require a fresh Search.
- Reader root, Company/Warehouse/Item/Batch/UOM, source document, association field and native
  reference checks still apply on every request. Foreign Company endpoints remain restricted.
  Permission Bridge executor Read never substitutes for the Employee's selected Company mirrors.
- No DocType, Role, DocPerm, User assignment, bridge setting, ERP document or stock/genealogy record
  is changed. The new providers are read-only and retain the existing no-store response policy.
- The legacy full graph APIs remain for compatibility. This Page no longer calls them. A lazy
  multi-generation graph (G3), full scoped report jobs (G4) and WIP-specific source policies remain
  separate work; no unverified WIP quantities or new grants are added here.

## Dev acceptance still required

Local SQL/permission-adapter, JavaScript and headless Chrome checks are recorded in
[the G2 test record](TEST_GENEALOGY_G2_PAGED_HISTORY.md). They are not native ERPNext/Bench or
physical-scanner acceptance. On dev, verify HOLDING TANK 2 and a representative heavily reused
container, current and former fills, a native manager, a scoped Employee and a foreign Company.
Read page two for over a minute without touching the screen. Confirm the row/page/scroll persist
while access remains valid, then verify actual expiry/revocation clears them with a reason.

Native MariaDB EXPLAIN/timings for the new filters and large histories remain pending. Candidate
materialization and browser pages are bounded, but these local adapters do not prove index usage
or production database latency. No index DDL or production migration was run.
