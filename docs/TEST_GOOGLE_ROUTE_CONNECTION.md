# Google adapter and queued connection check — acceptance record

29 November 2026. Base `7144f4e`. Development implementation; actual queued worker execution
and live Trip optimization acceptance are not established by offline tests.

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

## Recorded offline tests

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

## Native test-site acceptance — pending

Record deployed SHA, native/SDK versions, tester, site, check ID and exact result. Use development
and the two illustrative visits; do not substitute a live Trip.

| Check | Required evidence | Result |
| --- | --- | --- |
| Deployment | Modules import; approved SDK reused; no Frappe/ERPNext version change, schema or backfill. | Not run |
| Default off | Unconfigured site queues nothing; manual/mock planning remains usable. | Not run |
| Actual worker | Queued → Passed with real queue/host/PID/SDK metadata; request is VALIDATE_ONLY. | Not run |
| Worker environment | Approved service account/project; external config and IMDSv2/Google endpoints accessible from the worker. SSH-only success is insufficient. | Not run |
| Permissions | Ordinary/Guest users denied; another admin's ID denied; site isolation retained. | Not run |
| Duplicate/recovery | Repeated/concurrent retained ID enqueues once; failed/completed ID is not reissued; expired readback is not automatically a pass. | Not run |
| Changes while queued | Disable probe, revoke requester or change credentials before execution; no API request runs. | Not run |
| Errors | Missing/stopped worker, SDK failure, IAM denial, quota and timeout return safe metadata without tokens/signed AWS requests/provider bodies. | Not run |
| No ERP effect | No Trip/Run/SO/allocation/Manifest/Stock Entry/DN/SLE or stock-balance change; no Google route data in DB, RQ result or Leaflet. | Not run |
| Normal execution | Mock accept/LIFO and dispatch/loading/delivery/proof/reconciliation remain unchanged. | Not run |

The separate [Package L1 gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) remains open.
See [setup and recovery](USER_GUIDE_GOOGLE_ROUTE_CONNECTION.md).

