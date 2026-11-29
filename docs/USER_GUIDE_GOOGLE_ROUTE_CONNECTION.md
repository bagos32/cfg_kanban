# Google Route Optimization connection and isolated runtime

29 November 2026. The queued **VALIDATE_ONLY** check now uses a separate Python environment
and helper process. Existing Frappe/ERPNext packages stay unchanged. Delivery Trip provider
selection remains **Mock (test only)** and **live Trip acceptance is disabled pending review**.
A passing connection check does not enable Google Trip proposals or acceptance.

## Why a separate environment

The owner's development server uses Frappe 15.69.2, which requires `google-auth~=1.29.0`.
Its google-api-python-client 2.2.0 also requires `google-auth<2dev`. The owner confirmed that the
loaded 1.29.0 AWS module lacks IMDSv2 support. Upgrading the shared Bench SDK conflicts with
these constraints. The earlier successful worker check remains recorded as historical evidence;
it does not prove an IMDSv2 credential path.

Install the reviewed packages only in the new runtime. The main app no longer exposes a Google
SDK extra that could upgrade Bench. The separate requirements file pins google-auth **2.63.1**,
Requests **2.34.2** and their transitive dependencies. Python **3.12** is the tested runtime.
The helper checks its SDK versions and library paths; missing/wrong packages fail without any
fallback to Bench, global ADC or environment AWS credentials.

## Implemented boundary

The RQ worker calls a fixed helper with `-I -B`, no shell, no inherited Python/ADC/AWS/proxy
settings, bounded JSON pipes, discarded stderr and a 75-second process deadline. Authentication
and the API call have a 60-second deadline inside the helper; native queue timeout is 90 seconds.
Timeout/error cleanup kills and reaps the child. No listening HTTP service is installed.

The helper permits **inspect** (no network) or **validate** only. It reads the approved external
AWS federation configuration, checks its queued identity again, and requires successful IMDSv2
token retrieval plus token-authenticated region, role and credential reads before Google token
exchange. Redirects, unauthenticated metadata fallback and repeated auth exchanges are rejected.
This proves the helper's observed credential path, not the EC2 instance-wide metadata policy.

The adapter sends dated synthetic Klang Valley visits, opaque labels, integer gram loads,
receiving/service windows, hard capacity and a nonzero distance objective. Planned Order uses
delivery precedences. The transient solve mapper remains unexposed. No paid solve, Trip/Run/SO
read, ERP write, stock movement, Google route history or Leaflet content is added by this check.
Only diagnostic metadata is retained in RQ for its normal result TTL.

## Permissions and prerequisites

Only **System Manager** or **CFG Kanban System Maintenance** can inspect/enqueue/read their own
checks. Worker execution rechecks the requesting User, site, role, queue context and configuration.
Changing the runtime path, application helper code or credential identity while queued stops
execution. Original authorised requesters may read their retained results after disabling probes.

Keep the reviewed federation JSON outside the Git repository, readable by the Bench user and
not writable by others. Only the approved AWS/IMDSv2 source and dedicated service-account
impersonation are accepted; private keys, executable sources and arbitrary endpoints are rejected.
No browser API key is used. Do not copy credentials or temporary tokens into chat or Git.

The helper must be able to reach EC2 metadata directly and the approved Google STS, IAM Credentials
and Route Optimization HTTPS endpoints. Ambient proxies, custom ADC and AWS profile/region/key
variables are deliberately not inherited. Keep existing AWS/Google IAM bindings and EC2 metadata
policy unchanged during this package's setup.

## Development setup after owner deployment

Use the existing development Bench/site. The following commands install packages only in
`/home/erp/cfg-google-route-runtime`; they do not update Frappe, ERPNext or Bench packages.
No new DocType, field, database patch or stock backfill is required. Keep the normal CFG deployment
procedure, finishing its restart after the settings below are ready.

1. Before deploying this change, disable new probes. Preserve existing check IDs as historical
   results; use a new ID for the separate runtime.

```bash
cd ~/frappe-bench
bench --site site1.local set-config cfg_google_route_probe_enabled 0
```

2. After the new CFG code is present, create the separate environment **without**
   `--system-site-packages`. Do not activate it in the Bench shell or install the main app into it.
   Run these with the normal Bench service account, not root. If this directory already exists,
   inspect it rather than overwriting an environment used for something else.

```bash
cd ~/frappe-bench
env/bin/python -m venv ~/cfg-google-route-runtime
chmod 755 ~/cfg-google-route-runtime
chmod 755 ~/cfg-google-route-runtime/bin
chmod 644 ~/cfg-google-route-runtime/pyvenv.cfg
~/cfg-google-route-runtime/bin/python -m pip install -r apps/cfg_kanban/cfg_kanban/integrations/google_route_requirements.txt
~/cfg-google-route-runtime/bin/python -m pip check
```

The three permission commands apply only to the new runtime directories and pyvenv.cfg. A
server using umask 0002 can create these as 775/775/664; the runtime guard rejects group/other
write access even when the interpreter path is correct. Do not change the base Python executable
or shared Bench environment. No SDK reinstall or restart is required solely for this permission
correction; repeat inspect_runtime, then enqueue only after inspection succeeds.

3. Configure the dedicated interpreter and the existing approved development federation file.
   The Python path must be absolute and must retain `venv/bin/python`; do not resolve its symlink
   to the base Python. Do not point this setting at `frappe-bench/env/bin/python`.

```bash
cd ~/frappe-bench
bench --site site1.local set-config cfg_google_route_python /home/erp/cfg-google-route-runtime/bin/python
bench --site site1.local set-config cfg_google_route_project_id cfg-kanban-ijv
bench --site site1.local set-config cfg_google_route_credentials_file /home/erp/frappe-bench/config/cfg-route-dev.json
bench --site site1.local set-config cfg_google_route_probe_enabled 1
bench restart
bench --site site1.local console
```

4. First check the subprocess/package boundary. This performs no metadata or Google request.

```python
from cfg_kanban.services import google_route_connection as g
g.inspect_runtime()
```

Expect `mode: INSPECT_ONLY`, `isolated: True`, `system_site_packages: False`, the separate runtime
path/prefix and SDK versions **2.63.1 / 2.34.2**. `live_trip_acceptance` must remain **False**.
A failure does not trigger shared-SDK fallback. The path check alone is not an authentication test.

5. Queue one explicit validation, then read its result in the same console after the short worker
   has had time to execute:

```python
g.enqueue_check("dev-isolated-20261129-1")
g.get_check("dev-isolated-20261129-1")
```

First expect **Queued**. Later expect **Passed**, code **OK**, `mode: VALIDATE_ONLY`,
`live_trip_acceptance: False`, `imdsv2_verified: True`, `credential_source: AWS IMDSv2`, and the
approved project/service account. The result includes the worker host/queue/PID and a separate
helper PID, runtime path and SDK versions. `worker_google_auth_version` is the Bench distribution
metadata (expected **1.29.0** on this server); `google_auth_version` is the actual helper SDK
(**2.63.1**). The worker never imports the Google SDK for its network operation.

Readback is safe to repeat. The same retained ID returns its queued/running/finished/failed result
without a new request; concurrent duplicates share a Redis lock. RQ's normal result TTL is used
(Frappe v15.69.2 defaults to ten minutes). An expired result is not a pass or permission to retry
silently. Use a new ID explicitly. Retained older probe results are not rewritten by this change.

Record the deployed Git SHA, runtime/Bench versions, exact result and tester in
[the acceptance record](TEST_GOOGLE_ROUTE_CONNECTION.md). The owner reported the first isolated
worker pass on deployed **1172733**, 29 November 2026, after the permission correction above. That
is owner-provided server evidence, separate from offline tests; broader native checks remain open.

## Company/country connections

The new [Company setup guide](USER_GUIDE_COMPANY_ROUTE_PLANNING.md) adds operating country/IANA
timezone and independent Google billing/agreement metadata on the normal Company Planner Settings
form. Named server profiles may be shared by allowed Companies or use separate Google projects.
The existing site-level calls above remain compatible; Company calls supply `company=` explicitly
and require the Company's allowed alias. No country/agreement selection enables live acceptance.
The [content review](GOOGLE_ROUTE_CONTENT_REVIEW_2026-11-29.md) records the remaining retention/map
question. The Company's operating location must not be used as a substitute for billing-country
and actual agreement review. New Company-scoped execution still needs native verification.

## Recovery

| Result | Action |
| --- | --- |
| Queued / Running | Check the short worker and read the same ID; do not repeatedly create checks. |
| DISABLED / CONFIGURATION | Check enablement, approved project, credential path/permissions and exact AWS federation format. |
| RUNTIME_CONFIGURATION | Check the absolute separate venv path, interpreter, pyvenv.cfg and ownership. Set the separate runtime and bin directories to 755 and pyvenv.cfg to 644 as above if group-writable. System-site-packages and Bench's own venv are rejected. |
| DEPENDENCY | Install the pinned file with the separate runtime's Python, then run its pip check. Do not upgrade shared Bench packages. |
| RUNTIME_PROCESS / RUNTIME_PROTOCOL | Check the configured interpreter and complete deployed helper source; use inspect_runtime first. SDK errors never expose raw output. |
| RUNTIME_TIMEOUT | The helper was stopped. Check metadata/network/worker health before an explicit new check. |
| CONFIGURATION_CHANGED | Review the changed runtime/code/credentials, then explicitly request a new check. |
| AUTHORITY | Restore the intended admin's authority or request as an authorised admin with a new ID. |
| AUTHENTICATION | Check direct IMDSv2 access, EC2 role, provider condition, workloadIdentityUser binding and impersonation. No IMDSv1 fallback occurs. |
| PERMISSION | Check API enablement and Route Optimization/quota-project permissions. |
| VALIDATION | Investigate the sample; do not ignore warnings or enable a paid solve. |
| QUOTA / TIMEOUT / HTTP | Review service health before a new explicit check. No route request retry occurs. |
| WORKER_REQUIRED / WORKER / Not Found | Use enqueue_check; inspect actual worker health or result expiry. A synchronous call/expired result is not a worker pass. |

Set `cfg_google_route_probe_enabled` to `0` to stop new/pending probes. Leave the shared SDK alone;
there is no automatic package uninstall, worker service installation or EC2 policy change.

## Remaining live integration

Google's content storage/non-Google map policies still require review. This package does not
store Google route content, change Leaflet views, wire a Google Trip provider or enable acceptance.
After the review, implement the separately approved provider/UI and content lifecycle with
Company usage controls, preserving permission/source/fingerprint checks, explicit retry, SO row
identities and LIFO. Neither the older worker pass nor isolated offline tests satisfy that gate.

References: [Python venv isolation](https://docs.python.org/3/library/venv.html),
[Python isolated mode](https://docs.python.org/3/using/cmdline.html#cmdoption-I),
[Google AWS federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-other-clouds),
[Route Optimization policies](https://developers.google.com/maps/documentation/route-optimization/policies).

## Subsequent preview phase — 30 November 2026

The connection APIs above remain validation/inspection only. The isolated helper now also has
a bounded preview protocol used exclusively by a separately enabled office request service.
It returns normalized proposal data transiently to a private realtime user event; the preview
worker's RQ result and audit contain request metadata only. No SDK installation or credential
change is needed for a working isolated connection. Saved Google Trip application remains
disabled. See [preview setup and lifecycle](USER_GUIDE_GOOGLE_TRIP_PREVIEW.md).
