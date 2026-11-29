# Google adapter and queued connection check — acceptance record

Subsequent evidence: the owner reported a successful Company-scoped isolated worker check on
30 November 2026 for **IJVALAI SDN. BHD. / ijv-dev**. Its exact runtime/identity evidence and limits
are recorded in [Company tests](TEST_COMPANY_ROUTE_PLANNING.md). This remains VALIDATE_ONLY,
not acceptance of the separately implemented [Google Trip preview](TEST_GOOGLE_TRIP_PREVIEW.md).

29 November 2026. Original adapter base `7144f4e`; isolated-runtime change base `873749e`.
Development implementation. Historical owner evidence is recorded separately from offline tests.
The owner reported a successful isolated server-worker check on deployed `1172733`; live Trip
acceptance remains disabled. This connection result does not close the remaining native checks.

## Owner-reported evidence before this package

- Project `cfg-kanban-ijv`: Cloud Shell validation returned HTTP 200 and `{}`; one solve returned
  the requested vehicle and both mandatory visits. The sample's default epoch dates were
  explained. No Google route/ETA/distance/matrix output is copied into this repository.
- The owner checked the development EC2 role and generated an AWS/IMDSv2 external-account
  configuration with dedicated service-account impersonation. Its format/endpoints were
  inspected read-only; no credential file was copied into application source.
- Development Bench Python reported **WIF authentication OK**. Its inline API validation first
  returned warning 920 because the supplied script omitted a nonzero objective; adding
  `costPerKilometer: 1` returned HTTP 200, `{}` and **Route API validation OK**.

These are owner-provided results, not independent live-site inspection or proof of the actual
short worker environment. On 29 November the owner selected **keep live acceptance disabled
pending review** of permitted content storage and map use. Mock remains the office provider.

## Owner-reported actual worker pass — 29 November 2026

The owner supplied enqueue/readback for `dev-probe-20261129-1`: **Queued → Passed**, code **OK**,
mode **VALIDATE_ONLY**, with **live_trip_acceptance: False**.

| Reported field | Value |
| --- | --- |
| Checked on | 2026-11-29 08:09:45 UTC / 16:09:45 MYT |
| Project | cfg-kanban-ijv |
| Service account | cfg-route-worker@cfg-kanban-ijv.iam.gserviceaccount.com |
| Worker | ip-172-31-4-211 |
| Queue | home-erp-frappe-bench:short |
| Process ID | 4064726 |
| Reported google-auth distribution version | 1.29.0 |

This records the owner's actual queued-worker result, not an offline-test inference. Local HEAD
at recording is `f8a42e7`; the server's deployed SHA and broader native acceptance evidence were
not supplied. Do not mark other acceptance rows complete from this single probe.

**Historical SDK compatibility exception:** the reported distribution is below the original optional extra's tested
`google-auth>=2.38,<3` range. The published
[1.29.0 AWS implementation](https://github.com/googleapis/google-auth-library-python/blob/v1.29.0/google/auth/aws.py)
does not implement IMDSv2 token retrieval. The successful probe does not identify whether AWS
environment credentials or legacy metadata were used, nor prove IMDSv2-only compatibility.
Verify the loaded SDK and credential path before treating that capability as accepted. Plan any
SDK change against the Bench's dependency constraints; no package upgrade or EC2 metadata-policy
change is made here. This exception does not erase the successful validation result.

Live Google Trip requests/acceptance remain disabled pending the previously recorded review.

## Owner-reported read-only dependency check — 29 November 2026

The server reported deployed `873749e`, Python 3.12, installed and loaded google-auth **1.29.0**,
AWS module under `frappe-bench/env/lib/python3.12/site-packages`, no IMDSv2 code marker, and no AWS
key/session/region variable names set in the SSH environment. Worker environment variables were
not independently inspected. Reported constraints include Frappe **15.69.2** requiring
`google-auth~=1.29.0` and google-api-python-client **2.2.0** requiring `google-auth<2dev`.
A shared SDK upgrade would conflict. The owner authorised a separate runtime/helper, preserving
shared dependencies and keeping live Trip acceptance disabled. No EC2 metadata-policy change
was authorised or made.

The new implementation removes the app's Google SDK extra. It uses a separate pinned runtime
and rejects Bench/shared-system packages or missing runtime setup without fallback. This
supersedes the original guide's instruction to reuse Bench SDK packages.

## Owner-reported isolated worker pass — 29 November 2026

Tester: project owner, reporting the development server console output in this chat. Site:
`site1.local`, development worker `ip-172-31-4-211`. Deployed Git revision: **1172733**,
`Isolate Google route integration runtime` (reported HEAD/main/upstream/main).

Initial inspection rejected the correctly configured runtime before enqueueing. The owner supplied
modes **775** on the runtime and bin directories, **664** on pyvenv.cfg, and **755** on the Python
symlink target `/usr/bin/python3.12`. The owner changed only the separate runtime directories to
**755** and pyvenv.cfg to **644**, then supplied **Queued → Passed**, code **OK**:

| Reported field | Value |
| --- | --- |
| Check ID | dev-isolated-20261129-1 |
| Mode / live Trip acceptance | VALIDATE_ONLY / False |
| Checked on | 2026-11-29T09:34:37.215456+00:00 / 17:34:37.215456 MYT |
| Project | cfg-kanban-ijv |
| Service account | cfg-route-worker@cfg-kanban-ijv.iam.gserviceaccount.com |
| Worker / queue | ip-172-31-4-211 / home-erp-frappe-bench:short |
| Worker process ID | 4067388 |
| Helper process ID | 4067390 |
| Helper Python | /home/erp/cfg-google-route-runtime/bin/python |
| Helper prefix | /home/erp/cfg-google-route-runtime |
| Helper google-auth / Requests | 2.63.1 / 2.34.2 |
| Bench google-auth distribution | 1.29.0 |
| Isolated / system site packages | True / False |
| IMDSv2 verified / credential source | True / AWS IMDSv2 |
| Message | Queued worker validation passed through the separate IMDSv2 Google runtime. |

The owner previously reported the separate environment's `pip check`: **No broken requirements
found**. The worker result identifies a distinct helper process, approved project/service account
and an observed IMDSv2 credential path, while the Bench SDK distribution remains 1.29.0. It does
not prove instance-wide IMDSv2 policy, every shared dependency/version, permissions for other
users, duplicate/concurrent requests, stock-ledger absence or real Trip optimization/acceptance.

This is owner-provided native evidence, not independent site access or an inference from offline
tests. No Google route content or tokens are recorded. A paid solve, Trip provider, retention/map-use
approval and live acceptance were not enabled. Remaining acceptance rows stay open.

## Isolated-runtime offline tests — current package

**472 Python tests passed**, with no skips: **64** Google adapter/connection/runtime checks plus
**408** existing planner/model, office Trip, dispatch/consolidation, locations, schema, ad hoc SO,
optional pool, sequence, driver execution, continuation and E3 regression tests. Separate-runtime
`pip check` passed. Packages were installed only in a temporary local venv; no shared Bench,
Frappe/ERPNext environment or server package was changed.

Tested Python **3.12**, google-auth **2.63.1**, Requests **2.34.2**, with the complete transitive
snapshot pinned in `cfg_kanban/integrations/google_route_requirements.txt`.

Coverage includes:

- A real `-I` subprocess loads the pinned SDK exclusively from its own venv, and an empty real
  venv fails without falling back to packages available to the parent.
- The worker test harness runs enqueue → actual helper process → real modern SDK → result
  readback. Its database/RQ context is doubled; every HTTP call is intercepted using synthetic
  metadata/STS/impersonation/API responses. It validates protocol and IMDSv2 behaviour, not a
  native ERP/RQ deployment or real IAM configuration.
- The real SDK retrieves IMDSv2 tokens, sends them on region/role/credential metadata reads,
  then impersonates and makes one VALIDATE_ONLY call. Token rejection cannot fall back to
  IMDSv1, and inherited environment credentials cannot satisfy the required metadata proof.
- Child environment excludes parent AWS/ADC/Python/proxy settings; parent environment remains
  unchanged. Bridge import does not import Frappe or the Google SDK.
- Missing/shared/misconfigured runtimes, changed configuration/code, malformed/oversized replies,
  unexpected data, SDK mismatch, process failure and timeout fail safely. Timeout kills/reaps the
  child. Fixed errors exclude stderr, tokens, signed requests and Google response content.
- Helper rejects solve/unknown operations; no new provider/acceptance/ERP posting path exists.
  Existing owner/site/role, duplicate/retry, queue and Mock/LIFO checks remain covered.

To run all Google tests locally, install the requirements in a separate test venv. Run the normal
unittest workflow using a parent Python with those test SDK packages available, and set
`CFG_GOOGLE_TEST_PYTHON` to the separate venv's absolute `bin/python`. This enables both real
subprocess checks; do not accept skipped SDK/process coverage as a complete run.

No local test contacts Google, EC2 metadata or an ERPNext site. The subsequent isolated server
worker pass is recorded above as owner-provided native evidence, separate from these offline tests.

## Original adapter offline tests

**445 Python tests passed**, with no skips: both new modules below plus the existing planner/model,
office Trip, trip/consolidated dispatch, Customer Site, schema, ad hoc SO, optional route pool,
sequencing, driver routes/actions, continuation and E3 regression modules.

The new tests include the real Google SDK **2.38.0** and Requests **2.32.3**, installed only in a
temporary local test folder. Actual AuthorizedSession/header and credential-construction paths
are exercised with every HTTP call intercepted by an in-memory adapter. Other tests use native
DB/queue doubles. No local test contacts Google, EC2 metadata or an ERPNext site.

```bash
python3 -B -m unittest cfg_kanban.tests.test_google_route_optimizer cfg_kanban.tests.test_google_route_connection cfg_kanban.tests.test_route_planner_model cfg_kanban.tests.test_route_planner
```

Coverage: dated MYT/finish windows; nonzero objective; integer gram capacity; same-pin distinct
visits; Planned Order; PII rejection; label/index/omitted-zero mapping; unknown, duplicate, missing,
skipped, wrong-vehicle, pickup and invalid-time responses; warning 920; default-off/credential
validation; missing SDK; safe errors; deadlines/size limits/no redirect/retry; admin/owner/site
scope; native v15 queue arguments; duplicate/concurrent fencing; changed config/revoked authority;
worker-context enforcement; token/body exclusion; and the unchanged mock-only office selection.

## Native test-site acceptance — partially recorded

Record deployed SHA, native/SDK versions, tester, site, check ID and exact result. Use development
and the two illustrative visits; do not substitute a live Trip.

| Check | Required evidence | Result |
| --- | --- | --- |
| Deployment | Separate runtime installed and inspected; shared SDK/Frappe/ERPNext versions unchanged; no schema/backfill. | Partial: owner reported deployed 1172733, separate pip check and working runtime; Bench SDK remains 1.29.0. Full environment/schema checks not re-run. |
| Default off | Unconfigured site queues nothing; manual/mock planning remains usable. | Not run |
| Actual worker | Queued → Passed through separate helper, distinct SDK/worker/helper metadata and imdsv2_verified; VALIDATE_ONLY. | Owner-reported pass on 1172733, 29 November; isolated check recorded above |
| Worker environment | Approved service account/project; external config and IMDSv2/Google endpoints accessible from the worker. SSH-only success is insufficient. | Owner-reported pass for this development worker and IMDSv2 path; instance-wide policy not verified |
| Permissions | Ordinary/Guest users denied; another admin's ID denied; site isolation retained. | Not run |
| Duplicate/recovery | Repeated/concurrent retained ID enqueues once; failed/completed ID is not reissued; expired readback is not automatically a pass. | Not run |
| Changes while queued | Disable probe, revoke requester or change runtime/code/credentials before execution; no API request runs. | Not run |
| Errors | Missing/stopped worker, SDK failure, IAM denial, quota and timeout return safe metadata without tokens/signed AWS requests/provider bodies. | Partial: group-writable runtime rejected before enqueue and recovered after permission correction. Other native error cases Not run. |
| No ERP effect | No Trip/Run/SO/allocation/Manifest/Stock Entry/DN/SLE or stock-balance change; no Google route data in DB, RQ result or Leaflet. | Not run |
| Normal execution | Mock accept/LIFO and dispatch/loading/delivery/proof/reconciliation remain unchanged. | Not run |

The separate [Package L1 gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) remains open.
See [setup and recovery](USER_GUIDE_GOOGLE_ROUTE_CONNECTION.md).


## Subsequent Company/country package

A later change prepared above `1172733` adds optional Company/country settings and named,
Company-allowlisted validation profiles. The existing unscoped API remains compatible. The owner
confirmed Malaysia billing under standard online terms for the development project; that fact is
not a default licence decision for other Companies/countries. The original worker pass above does
not verify the new scoped package. See [its separate test record](TEST_COMPANY_ROUTE_PLANNING.md)
and [the engineering content review](GOOGLE_ROUTE_CONTENT_REVIEW_2026-11-29.md). Existing native
Not run/Partial rows are not promoted by the new offline tests. Live Trip acceptance remains off.
