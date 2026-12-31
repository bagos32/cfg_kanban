# Back-to-Back Order to Make — acceptance record

Approved for development implementation. Production acceptance is **not** claimed. No policy was enabled and no server transaction was run by Codex.

## Local checks — completed

- Related backend run: **500 cases, 498 passed, 2 native Bench tests skipped**. This includes **37 new B2B fixture tests**. No native site result is implied.
- Scanner/UI regression run: **19 Node test-runner cases passed**, including embedded command, certificate setup and scanner contract checks.
- Python/JSON parsing, JavaScript syntax and `git diff --check`: passed.
- Known baseline exclusion: `test_doctype_schema.TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue` expects a direct approval API string replaced by the existing Supervisor signal client. Confirmed against unchanged HEAD JavaScript; neither that page nor its assertion was changed here.
- The older standalone `test_logistics_foundation` module imports Frappe-dependent container code and cannot be loaded in this Mac checkout without Bench. It is not counted in the offline run above.
- All native dev matrix entries below remain pending; no routes or transactions were enabled by these checks.


- `test_order_to_make.py`: isolated fixtures cover native-permission call sites, durable disabled requests, retries/rollback, duplicate demand prevention, mixed lines, UOM, Company rejection, private actor enforcement, contract drift, exact tag identity and Manufacture caps. Results are recorded at delivery.
- `test_order_to_make_native.py`: opt-in; skips outside Bench or without explicit dev fixtures. No native acceptance result is inferred from fixture tests.
- Related demand, stock adoption, top-up, certificate and logistics regressions: results recorded at delivery.

## Native dev matrix — all pending

| Check | Expected evidence | Result |
| --- | --- | --- |
| Versions/deployed revision | App SHA, ERPNext/Frappe versions, installed app/customization list | Pending |
| Disabled route | Pending Setup; no target or stock/accounting docs | Pending |
| Normal sales user | Customer defaults, per-line modes and authorized source Company | Pending |
| Finance/permissions | Native dependencies, explicit Company scope, no stock/WO authority on ordering User | Pending |
| Native v15 targets | Submitted PO/SO, exact reciprocal header and row references, correct parties/price/taxes/warehouse | Pending |
| Mixed/two same-Item lines | Only routed rows; distinct claims and Demands | Pending |
| Request/worker race | Two independent DB connections/submit retries: one active chain and no orphan records | Pending |
| Manager approval race | Two independent confirmations: one Cycle/Signal/WO | Pending |
| No forced Batch | WIN1,5KG flags unchanged; exact 100 Nos Demand/WO | Pending |
| Partial output | 25 then 75 posted; 101 rejected; cancelled quantities reconciled | Pending |
| No stock substitution | Existing FG does not reduce exact committed production | Pending |
| Identity | Tag/bin, split, same-WO top-up, certification/Repack and handover retain exact claim; cross-order mix rejected | Pending |
| Intercompany fulfilment | Exact manufacturer SO DN row and seller PO PR row update once; committed rates retained | Pending |
| Retail fulfilment | Seller SO delivered/billed only by its real native customer documents | Pending |
| Recovery | Queue outage, denied rights, missing finance setup, drift, amendment/cancellation; retained audit and no duplicate targets | Pending |
| Regressions | Batch MTO, Stock/Purchase Replenishment, existing floor/scanner/bridge functionality | Pending |

For each row record actors/Company scope, exact document/row IDs, before/after quantities, rejected attempts and controlled cleanup/reversal IDs. Do not delete transactional history or test by replaying a live SO. Run on older and later supported v15 environments before declaring cross-patch acceptance.
