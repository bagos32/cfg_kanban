# Google Trip preview — tests and native acceptance

30 November 2026. Prepared above `8bfaed0`. Existing checkout/branch; owner changes preserved.
This phase implements preview/comparison only. No Google proposal can be applied to a Trip.

## Offline verification

- **526 Python tests passed**, including 23 new preview service/protocol/policy tests and the
  existing 503 Company/profile/connection/runtime/model/planner/office/dispatch/driver checks.
  No skipped SDK/process coverage. The actual isolated child loaded pinned google-auth 2.63.1
  and Requests 2.34.2, with every AWS/Google HTTP call intercepted. No Google project was used.
- **32 Node UI tests passed**, covering the new comparison/lifecycle plus existing mock and
  Company Settings behaviour. This includes original-token recovery, disconnected realtime,
  wrong user/Company/Trip, stale inputs, expired/hidden/printed/left result, permission rejection,
  escaping, missing assets and overlapping normal Page load/show callbacks.
- Compiled content-hashed browser fixture: **22 checks passed in Chrome 158** and **22 in
  Firefox 153**. Localhost/synthetic data only. The fixture's four request receipts are local
  simulations, not billable API calls. The screenshot was visually inspected.

Service verification uses real Trip readiness/capture with DB/RQ/socket doubles: exactly one
active request per Trip, bounded attempts, after-commit enqueue, duplicate token and worker
replays, metadata-only errors/history/RQ result, explicit private user room, source/settings/
configuration changes, revoked access, interruption, and no change to the Trip, SO assignments,
LIFO, Bin, Manifest, Stock Entry, Delivery Note or Stock Ledger data. The private room is explicit
because native Frappe v15 otherwise gives an active worker task_id precedence over user=.
These doubles do not establish native MariaDB/Redis behaviour.

## Native development-site acceptance — Not run for this phase

Record deployed SHA, site, tester, reviewed connection/policy and evidence. Use an unused test
Draft and small submitted test orders; do not replan active delivery Trips. The prior Company
VALIDATE_ONLY pass does not verify this paid preview path.

| Check | Required result | Result |
| --- | --- | --- |
| Migration/assets | Metadata DocType and Settings fields sync; new page loads its hashed bundle; existing forms still load. | Not run |
| Default off/policy | Both site and Company opt-ins, administrator role, review/reference/notices required. Mock/manual flow still works with preview off. | Not run |
| Company access | Denied Company, settings, Trip or source SO/Site rejected; other users cannot receive the private preview or bypass native audit access. | Not run |
| Two-stop solve | Explicit confirmation queues once; isolated worker returns both exact stops/vehicle and local estimated clocks; no skipped visit. | Not run |
| Planned Order | Required sequence is preserved; flexible route may return either feasible order. No road savings are claimed. | Not run |
| Realtime/capture | Result arrives only in requesting user room. No provider content in DB/Version/RQ arguments, results, error logs or infrastructure captures. Disconnected/lost messages are not silently rerun. | Not run |
| Duplicate/concurrency | Separate DB sessions: double click/duplicate job, two users, cap race, request rollback and lost reply produce one coherent metadata record/solve. | Not run |
| Stale/revoked | Change Trip/order balance/Site/pin/lorry/settings/profile or revoke access while queued/in flight; result discarded, no Apply. | Not run |
| Lifecycle | Tab hiding, refresh, route change, print and five-minute expiry clear provider content; no result can be reopened from metadata. | Not run |
| Failure/recovery | Quota, timeout, killed worker and interrupted request retain safe codes, count attempts and require explicit further paid requests. | Not run |
| No ERP mutation | Compare exact Trip stops/SO rows/LIFO, dispatch allocations, document counts and ERP stock/ledger before/after all paths. | Not run |

The owner-reported isolated Company connection pass on 30 November is recorded in
[Company tests](TEST_COMPANY_ROUTE_PLANNING.md). No server deployment or real paid solve was
performed by this implementation. Production recommendation remains outside this phase;
the separate Package L1 acceptance gate is still open.

See [setup/operator guide](USER_GUIDE_GOOGLE_TRIP_PREVIEW.md).
