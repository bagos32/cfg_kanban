# Pending Certificate Settlements and History

This changes the existing Finish Once settlement browser on **Kanban Operator**. It retains the existing `CFG Process Certificate Run` audit records and operational endpoints. Base revision: `ff93d66`; record the deployed feature revision for live acceptance below.

## Open and use the list

1. Sign in with the Kanban Employee, scan the reusable **Certificate Process** Card and select **Certificate Settlements**. Existing `CFG:CMD:CERTIFICATE_SETTLEMENTS` labels still work.
2. **View = Pending Settlements** is the default. It contains physically finished, deferred Runs whose lifecycle status is neither Completed nor Cancelled, including queued work, failures, source waits and Drafts awaiting ERP submission.
3. Choose **History** to inspect completed/cancelled Runs. History review is read-only. The Run, progress, claims, Repack and audit events remain stored; switching views does not archive, delete or alter them.
4. Optionally enter **Search Run / Cycle / Repack / Output Tag**. Partial IDs are accepted, including a visible output tag such as `103-25`. Percent and underscore characters are treated literally.
5. Optionally choose **Physical Finished From** and **Physical Finished To**. These filter `physical_finished_on`, rather than the later ERP posting date. Both dates are inclusive; either end may be blank. Use **Apply Filters** after entering search/dates. Changing View loads that view immediately with the same filters.
6. Use **Next Page / Previous Page**, or the displayed numbered page choices. Each request loads eight rows. The list header shows the page and matching count. **Refresh** applies the current filters and returns to page one. **Clear Filters** clears search/dates while retaining the selected view.
7. Select a displayed Run and choose **Review Selected Settlement** / scan Confirm. No Run is selected automatically. The existing Supervisor reason/retry/cancellation form remains authoritative for pending work. Closing it returns to the same browser view/filters and refreshes its page safely.

With an unfiltered empty Pending queue the message is **All certification settlements completed.** Filtered empty results say **No pending settlements match these filters**, so a narrow search cannot be mistaken for completion of all work. History and its filters remain available even when Pending is empty.

Pending sorts oldest physical finish first. History sorts latest physical finish first. Run ID is the stable tie-breaker. Paging uses the last row's immutable finish time/ID, so completing earlier pending rows does not shift an offset and skip later work. No full-history client array or total-record cap is used. **Refresh** is the way to pick up newly added rows ahead of the current page.

This remains scoped to deferred/Finish Once settlement on the selected Card. Ordinary active Certificate Process completion/ERP actions continue through their existing panels. The browser does not combine independent Runs into a single Repack or change saved Draft Review/automatic posting policies.

## Hands-free commands

Print labels from **Scanner Help → Print Command Labels → Certificate Process**.

| Action | Payload |
| --- | --- |
| Open default Pending list | `CFG:CMD:CERTIFICATE_SETTLEMENTS` |
| Switch/open Pending | `CFG:CMD:SETTLEMENT_PENDING` |
| Switch/open History | `CFG:CMD:SETTLEMENT_HISTORY` |
| Arm the next search text/ID scan | `CFG:CMD:SETTLEMENT_SEARCH` |
| Arm the next From date | `CFG:CMD:SETTLEMENT_FROM_DATE` |
| Arm the next To date | `CFG:CMD:SETTLEMENT_TO_DATE` |
| Apply search/dates | `CFG:CMD:SETTLEMENT_APPLY_FILTERS` |
| Clear search/dates | `CFG:CMD:SETTLEMENT_CLEAR_FILTERS` |
| Reload the first matching page | `CFG:CMD:SETTLEMENT_REFRESH` |
| Next / previous page | `CFG:CMD:SETTLEMENT_NEXT` / `CFG:CMD:SETTLEMENT_PREVIOUS` |
| Select a displayed row or page choice | `CFG:SELECT:1` through `CFG:SELECT:10` |
| Review selected choice / confirm the current operational form | `CFG:CMD:CONFIRM` |
| Close current dialog safely | `CFG:CMD:CANCEL` |

For example: open settlements, scan **History**, **Search**, plain ID `103-25`, **From Date**, plain ISO date `2026-12-26`, then **Apply Filters**. Use a suitable actual date for the test. Scan a numbered Select and Confirm to inspect a result. Search text can be numeric with leading zeroes; arming Search prevents a raw numeric search from being interpreted as a row selection. Dates use `YYYY-MM-DD`; invalid scanned dates keep the prior filter value. Raw numbers remain numbered selections when no filter is armed. Enter and Tab wedge suffixes use the same existing confirmation handler and immediate input clearing.

The existing **Certificate Settlement: Scan Supervisor Reason** label (`CFG:CMD:CERTIFICATE_SETTLEMENT_REASON`) applies after opening a pending Run's review. Retry/cancellation still requires the same scoped Supervisor/Override authority and detailed reason. History never enables those controls. Opening another Certificate operational form requires leaving the browser/review first; filter/page changes do not run in the background while a reason form is open. Operator, login or Card changes discard late responses and prevent reopening old review data.

## Server and metadata contract

- No new DocType or lifecycle status. Runs keep their original `status`, `settlement_state`, `physical_finished_on`, claims and evidence.
- `cfg_kanban.services.certificate_deferred.get_settlement_page` is the new read-only POST endpoint, backed by `certificate_settlement_history.page` and the existing `settlement_access` checks. Every page/count resolves the current Card/Master/Company and active operator scope. Ordinary operators see only `physical_finished_by = current Employee`; scoped Supervisors with Override see eligible employees for that Card.
- Arguments: `card_name`, `operator_session_token`, `view` (`Pending` or `History`), optional `search` (100 characters maximum), `from_date`, `to_date` (ISO dates), `cursor`, and `page_size` (1–100; UI uses 8).
- Response: `rows`, `total`, `has_next`, `next_cursor`, `view`, normalized `filters` and `page_size`. Only the established display fields plus `can_retry` are returned. Authorization JSON, ERP credentials, private evidence and media are excluded.
- Cursor data is a paging boundary, not authorization. It is validated against the current scoped filters, view and page size. Invalid/cross-filter cursors require Refresh. Card/Company/Employee authorization is checked independently on every request.
- Each page uses a scoped count and a bounded row query, with one extra row to detect Next. Tag search uses `EXISTS` so several matching output groups do not duplicate a Run. There are no per-result Employee/stock/audit lookups.
- The existing migration hook adds `cfg_certificate_card_status` on `CFG Process Certificate Run(kanban_card, deferred_settlement, status, physical_finished_on, name)`, alongside existing card-history/queue indexes. Migration updates indexes only.
- The older `get_settlements` list endpoint remains a capped Pending-only compatibility read for older browser assets. Current UI uses the paged endpoint for both views. Reload after the owner builds/clears cache so the new `certificate_settlements.js` asset is loaded.

## Verification and site acceptance

Verification for this increment: **330 Python checks** and **172 UI/scanner checks passed**. Python/JavaScript syntax and code-whitespace checks also passed. These results describe local code verification; the native site/device checklist below remains open.

Offline verification executes the actual reader SQL in SQLite and the actual browser controller with the existing scanner handlers. Coverage includes more than 1,000 Runs in each view, stable ties, pending rows finishing between pages, inclusive end dates/microseconds, literal wildcard search, Company/Card/Master/Employee scope on counts/pages, cursor misuse, invalid inputs, read-only History, default empty queue, request failures, user switching and existing operational retry tokens. SQLite/adapters do not establish native MariaDB plans, transactions, kiosk focus or date-picker behaviour.

Record deployed revision, tester, site/app versions and results:

- [ ] Default list shows only pending work; completed/cancelled Runs remain searchable in History and native audit records.
- [ ] Empty Pending shows the completion message; filtered emptiness uses the distinct no-match message.
- [ ] Search finds Run, Cycle, Repack and visible output-tag IDs; unrelated Company/Card/Employee rows and counts are denied/hidden.
- [ ] Date-picker and scanned ISO dates cover the full final day and reject invalid/reversed ranges.
- [ ] Next/Previous reaches records beyond the old 80/20 limits, including identical finish timestamps; processing earlier pages does not skip later pending work.
- [ ] Touch and fixed-scanner navigation, numeric searches, Apply/Clear/Refresh, Confirm, Cancel and return from review work in kiosk/full-screen without focus loss.
- [ ] A form awaiting retry acknowledgement retains its reason/request token; late responses and operator switching cannot update another employee's view.
- [ ] History is read-only. Pending retry/cancellation, exact source stock, shared-tag holds and saved Repack posting policies retain their existing server checks.
- [ ] Migration adds the index successfully; native database timing and query plans are acceptable with representative history volume.

No live records were changed while preparing this increment. Owner-managed commit/deployment applies. Package L1 transfer acceptance remains separate and open.
