# Live Journey Monitoring — acceptance and offline evidence

Implementation is not production acceptance. Use synthetic/test Trips, operators and
stock only. Do not alter a customer's live Trip to run this checklist.

## Offline verification

- Actual journey service over the existing Trip/delivery/GPS test fixtures: optional
  timestamps, duplicate actions, current-stop authority, full native source access,
  post-call permission/session/input/lease rechecks, free status reads, shared request
  identities, exact retry behavior, limits, interruption and no stock/route mutation.
- Provider contract: opaque coordinates/time/service input only, fixed mandatory order,
  cross-UTC-midnight horizon, complete visits, bounded finite metrics, traffic risk
  flags and rejection of reordered/malformed/private protocol data.
- Real isolated child with pinned Google SDK and **all HTTP intercepted**: IMDSv2,
  one traffic solve, exact runtime protocol. Existing Bench requirements unchanged.
- JS controller/HTML tests and Chrome/Firefox synthetic browser fixtures: actual panel
  binding, optional times, one shared call, risk display, stale GPS clearing, escaped
  customer text, lifecycle clearing. No ERPNext site, Google billing, real GPS or S3.

Reproduce with the repository's Python unittest and Node test workflow. The separate
SDK tests use `CFG_GOOGLE_TEST_PYTHON` and the installed fixture SDK's `PYTHONPATH`.
`run_journey_browser.mjs` accepts `CFG_BROWSER=chrome|firefox` and `CFG_ESBUILD`.

Offline results from this development: 435 Python tests across the focused journey,
Google, driver, GPS, planner, office Trip and sequence suites; 204 Node tests; 11
synthetic checks each in Chrome and Firefox. The Google SDK child tests intercepted
all HTTP. Schema structure and hashed bundle builds also passed.

## Live test steps — not run by Codex

1. Record deployed Git revision. Migrate CFG schemas and build the hashed Google driver
   bundle. Confirm the two Journey DocTypes and Company settings appear; defaults off.
2. Enable **Journey Monitoring only**, on the normal Company settings page. On a test
   Trip run ordinary Start/Complete Stop with no optional timestamps. Verify delivery,
   proof, printing and closure remain unchanged and no Google request is sent.
3. Record Arrived twice, then Departed twice on the current stop. Verify original UTC
   times, Company-timezone display, actual minutes and one audit event per action.
   Try Departed without arrival, wrong stop, wrong Company and unassigned operator.
4. Complete a stop first, then record its departure while it remains selected. Include
   the final stop before office Trip closure. No timing becomes a delivery gate.
5. Complete the live-GPS/ETA review, update public notices, configure limits/Google
   connection and site switch per the operator guide. Keep automatic refresh off.
6. Start the single GPS publisher on a real assigned phone. Request one manual ETA
   with two remaining customers. Check returned order equals active order, assisted
   service is used only for the approved staffing scenario, opening wait and closing
   risk work, and the depot return/timezone are reasonable. The approved map/LIFO and
   posted documents must remain unchanged.
7. Open driver + Supervisor simultaneously and request refresh. Verify a single real
   Google request, shared result, call/unit audit and SQL metadata only. On MariaDB,
   race requests on **different Trips in one Company** at its last monthly unit to
   verify the Company lock permits only the remaining allowance.
8. Drop a response / reload and use Retry Original. No duplicate provider call. Let
   result expire; status history must not reopen content or make a request. Test a
   failed/ambiguous API call: no automatic retry or usage refund.
9. Stop GPS, revoke/replace its lease, use inaccurate/stale fixes, switch operator,
   remove source permission, complete/cancel a stop while a request runs, or disable
   Company/site settings. Verify no stale result is published or confidently shown.
10. Enable automatic refresh at 300 seconds on a test Company. Multiple visible views
    share one Trip calculation. Hide/lock the browser or lose GPS/session and confirm
    requests stop. A failed request pauses automatic mode until explicit manual work.
11. Stop a test worker after Running. A Supervisor closes the interrupted request with
    reason after three minutes. Restart the same job: it must not call Google again.
12. Inspect browser storage, queue arguments/results, logs, SQL, S3 and cache policy:
    no raw credentials, GPS in request audit, Google result archive or presigned URL.
    ETA cache expires within 300 seconds; cache backups must follow reviewed handling.

Outstanding: actual Frappe v15 migration/controllers/DocPerms, MariaDB transaction
rollback/locking, real RQ workers/cache TTL, real GPS background behavior, account
billing/quotas, traffic accuracy and operational acceptance. Real-browser fixtures
prove client behavior with synthetic services only.

Before a production recommendation, Package L1 same-Company Transfer Kanban remains
partially tested; finish and record `TEST_PACKAGE_L1_TRANSFER_KANBAN.md` separately.
