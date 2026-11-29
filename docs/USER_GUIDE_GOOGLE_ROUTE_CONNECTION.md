# Google Route Optimization connection and adapter

29 November 2026, base `7144f4e`. This package prepares the server-side adapter and an
administrator-only queued **VALIDATE_ONLY** check. The Delivery Trip provider remains
**Mock (test only)**. The owner explicitly chose **keep live acceptance disabled pending review**
on 29 November. Passing this connection check does not enable Google Trip proposals or acceptance.

## Implemented scope

The adapter projects the bounded model into one dated lorry request with opaque visit labels,
input coordinates, integer gram loads, receiving/service windows and hard capacity. Its nonzero
distance objective prevents warning 920; Planned Order uses delivery precedences. Required
visits have no optional skip penalty. The in-memory response mapper verifies labels against
indexes (including omitted index zero), exact vehicle, all deliveries, windows and planned order.

HTTP uses fixed Google endpoints, bounded authentication/request/response handling, no redirects
or automatic resubmission, and safe errors excluding tokens/provider bodies. The paid solve
adapter is not exposed by an office action. No Google response is saved to a Trip/Run or map.

The queued probe validates two illustrative Klang Valley visits on the current MYT date. It
reads no native Trip/customer/SO/stock records and creates no ERP document or stock movement.
Only its own diagnostic metadata is retained in RQ for the configured result TTL.

## Requirements and permissions

Use the approved AWS role, Google workload identity provider and service-account impersonation
bindings. The account needs Route Optimization and quota-project access. Store the generated
external-account JSON outside the app repository, readable by the Bench user and not writable
by other users. Only the reviewed AWS/IMDSv2 format is supported; private keys, executable
sources and arbitrary credential URLs are rejected. No browser API key is used.

Only **System Manager** or **CFG Kanban System Maintenance** can enqueue/read their own checks.
Frappe restores that User in the worker; authority and configuration are rechecked there.
Revocation, disabling or changed credential identity before execution stops the network call.
A direct synchronous call cannot masquerade as the queued check.

Google SDK libraries are an optional `google_route` extra, imported only during a request. The
owner's Bench has already passed the inline authentication test; reuse its existing packages.
This package installs/upgrades no server packages and changes no Frappe/ERPNext version. Resolve
any missing dependency against the Bench's approved constraints separately. Configuration is
app-specific; existing global ADC settings used by other integrations are not overwritten.

The owner subsequently reported a successful actual queued-worker probe with a **google-auth
1.29.0** distribution. That is outside the tested optional-extra range above. Keep the successful
validation result, but verify the loaded SDK/credential path before claiming IMDSv2-only support;
see [the recorded compatibility exception](TEST_GOOGLE_ROUTE_CONNECTION.md). Do not upgrade the
shared Bench SDK or change EC2 metadata policy from this diagnostic alone.

## Development setup after owner deployment

First deploy using the usual CFG pull/migrate/build/cache/restart procedure. There are no new
DocTypes, fields or stock backfills. Keep the approved federation file at its server path.
For the development setup used in this chat, run on the development server:

```bash
cd ~/frappe-bench
bench --site site1.local set-config cfg_google_route_project_id cfg-kanban-ijv
bench --site site1.local set-config cfg_google_route_credentials_file /home/erp/frappe-bench/config/cfg-route-dev.json
bench --site site1.local set-config cfg_google_route_probe_enabled 1
bench --site site1.local console
```

Then in the Bench console:

```python
from cfg_kanban.services import google_route_connection as g
g.enqueue_check("dev-probe-20261129-1")
```

Expected immediately: **Queued**, `mode: VALIDATE_ONLY`, `live_trip_acceptance: False`.
The health check queues immediately because it has no transactional ERP writes to commit.
Normal mock planning still uses its existing after-commit queueing.

After the short worker has had time to run, use the same console:

```python
g.get_check("dev-probe-20261129-1")
```

Expected: **Passed**, code **OK**, approved project/service account, worker hostname, queue,
process ID, checked timestamp and SDK version. No token, raw response, route, ETA or distance is
returned or saved. `checked_on` is UTC; the synthetic request uses dated MYT windows.

Readback is safe to repeat. Enqueueing the same retained ID reuses its queued/running/finished/
failed record without a new request; concurrent duplicates share a Redis lock. RQ uses its
normal result TTL (Frappe v15.69.2 defaults to ten minutes). Expiry cannot prove an old outcome;
use a new check ID explicitly if another test is needed. This is not permanent Trip history.

## Recovery

| Result | Action |
| --- | --- |
| Queued / Running | Check the short worker and read the same ID; do not repeatedly create checks. |
| DISABLED / CONFIGURATION | Check the three site settings, absolute path, file permissions and approved AWS/IMDSv2 JSON. |
| CONFIGURATION_CHANGED | Review the changed setup, then explicitly use a new check ID. |
| AUTHORITY | Restore the intended admin's authority or request as an authorised admin with a new ID. |
| DEPENDENCY | Inspect installed SDK/Requests packages; do not run a broad Bench update. |
| AUTHENTICATION | Check AWS role, provider condition, workloadIdentityUser binding and impersonation. |
| PERMISSION | Check API enablement and Route Optimization/quota-project permissions. |
| VALIDATION | Investigate the fixed sample; do not ignore warnings or switch the probe to a paid solve. |
| QUOTA / TIMEOUT / HTTP | Review service/worker health before an explicit new check. No automatic retry occurs. |
| WORKER_REQUIRED | Use enqueue_check; an SSH call to the internal function is not a worker test. |
| WORKER / Not Found | Review worker health/result expiry; an unknown outcome is not a pass. |

Set `cfg_google_route_probe_enabled` to `0` to disable new and pending probes. Original authorised
requesters can still read retained historical results.

## Remaining live integration

Google's published policies restrict storing route content and using it with non-Google maps.
This package adds no Google content to Leaflet and leaves the mock provider/Run workflow unchanged.
Confirm permitted accepted-sequence/history/map use, notices, attribution and retention before
connecting paid Trip requests or acceptance. No legal permission is inferred from authentication.
Then implement the provider/UI and approved content lifecycle with per-Company usage controls,
reusing existing permission/source/fingerprint checks, explicit retry, SO Item identities and LIFO.

See [test evidence](TEST_GOOGLE_ROUTE_CONNECTION.md),
[Google AWS federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-other-clouds),
[request schema](https://developers.google.com/maps/documentation/route-optimization/reference/rest/v1/projects/optimizeTours)
and [Route Optimization policies](https://developers.google.com/maps/documentation/route-optimization/policies).

