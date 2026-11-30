# Google Trip proposal preview and comparison

30 November 2026. Prepared above `8bfaed0` in the existing checkout. This is an optional
office preview for a saved, unstarted Draft Delivery Trip. It does not apply a Google order,
change LIFO, create dispatch work or post stock. Existing Mock acceptance remains separate.

## Storage and map decision for this phase

Use a separate **Google Trip Preview** page with a comparison table and no map. Keep the saved
office order alongside Google's proposed order and estimated service/return times. Clearly
attribute the provider column to **Google Maps**. No traffic adjustment or road-savings baseline
is modelled. Do not infer savings from the mock's simulated legs.

Google output is held in the isolated helper, bounded pipe, worker memory, private realtime
pub/sub message and requesting browser component only. It is not saved in a Trip, Mock Run,
DocType response field, RQ arguments/result, Redis cache/key, browser storage or export. The
component clears its result when hidden, refreshed, printed, left, or after five minutes.
That timeout is a UI lifetime, not a contractual caching exception. Browser/infrastructure
debugging or observability tools can record payloads; review their capture settings before use.

**CFG Kanban Google Preview** retains our request metadata: Trip/Company, requester/time,
input/configuration fingerprints, connection/project alias, requested shipment count, attempt
number, status and fixed outcome code. No provider response, proposed sequence, estimated time,
distance, cost, polyline or hash of the output enters its history/backups. A sent result cannot
be reopened. A missed realtime message requires an explicit new paid request; status refresh
and retry of the original identity never run another solve.

Existing Leaflet driver/supervisor views continue to use saved office data and actual events.
This preview does not copy Google ordering into them, printed routes, Waze links or navigation.
Google-backed application and a Google Maps display are later work. A separate page, short
timeout or human review is not itself permission to retain or reuse provider content.

## Administrator setup

1. Owner deploys this source with normal CFG migration/build/cache/restart. Migration adds the
   metadata DocType/Page and four optional Settings fields. No stock backfill, new credential
   file, shared SDK upgrade or new map API key is needed. Restart workers so pending code and
   runtime fingerprints are current.
2. Reuse the Company connection already validated, for example **IJVALAI SDN. BHD. / ijv-dev**.
   Project `cfg-kanban-ijv` and the existing external-account configuration remain in private
   server configuration. Other Companies use their own allowed shared/separate profiles.
3. A System Manager or CFG Kanban System Maintenance user opens the normal **CFG Kanban Route
   Planner Settings** record for that Company. Keep the working mock/depot/lorry/weight/gate,
   receiving-window, Country and IANA timezone settings. The current pilot still requires one
   Company, one assigned empty lorry and confirmed customer orders within one day.
4. Under **Google Connection Preparation**, supply the actual published application Terms and
   Privacy URLs. Record the applicable agreement and **Agreement Review Reference** for the
   preview's transient handling, input-location provenance, notices and infrastructure capture.
   Review the actual billing agreement, including EEA/negotiated/reseller conditions; selecting
   a country or agreement grants no rights. Do not use fictitious notice URLs or tick review
   while it is still pending. The public notices must address the applicable Google terms and
   privacy requirements; URL syntax validation does not prove their content/publication.
5. Under **Google Trip Preview**, select **Preview Data Handling Reviewed**, then **Enable Google
   Trip Preview**. Set **Maximum Google Previews per Trip** (default 3, allowed 1–20), then Save.
   Only administrators can enable/change an active preview policy. Ordinary office editors
   retain existing Trip/Company/source permissions and can request within the approved cap.
6. Explicitly enable the server preview switch when the review/setup is complete:

```bash
cd ~/frappe-bench
git -C apps/cfg_kanban log -1 --oneline
bench --site site1.local set-config cfg_google_route_preview_enabled 1
```

The existing `cfg_google_route_probe_enabled` and isolated-runtime settings must also remain
configured. Turning the new site switch off blocks new/pending previews and discards an
in-flight result at the final check. Neither enable switch permits Trip acceptance.

### Incomplete Company setup

Use **Company Planner Settings** on the preview page to open the exact Company record. Each
missing prerequisite is listed by its field label. The configured request limit remains visible
while setup is blocked; **Not configured** means the saved limit is absent/invalid. The generic
Mock fixture warning is shown only in the Mock planner. Planned Order and other relevant safety
warnings remain visible in the Google preview.

For example, the owner reported **KTRIP-2026-00006 / RPS-00001** blocked with all five values unset:

| Setting | Action |
| --- | --- |
| Public Application Terms URL | Enter the real published application terms page URL. |
| Public Application Privacy URL | Enter the real published application privacy page URL. |
| Agreement Review Reference | Record the actual completed preview-handling review reference. |
| Preview Data Handling Reviewed | Check after completing that review. |
| Enable Google Trip Preview | Check after the prerequisites are complete. |

The owner's saved limit was **3**; the old `0 / 0` display occurred because the policy check failed
before the limit was returned. Keep the saved limit. Save the normal Settings form and reopen
the Google preview. No credential reinstall or new key is required. If application notices or
the review are still pending, complete them before enabling real requests; do not fill placeholders
or bypass the checks through the console.

## Office steps

1. Open an unused saved **CFG Kanban Delivery Trip**, with no generated dispatch work or existing
   lorry stock. Review its original stop/order assignments and packed-load checks as for the
   passing mock pilot. Preserve exact SO Item quantities. Standard Planned Order remains enforced.
2. On its **Route Planning** tab (formerly Mock Route Planner), choose **Google Preview / Comparison**. This opens
   the separate normal Desk page, not a popup. Check readiness messages, Company, timezone and
   request allowance. Realtime/socket connectivity is required before requesting.
3. Choose **Generate Google Preview** and confirm one billable request. The existing short worker
   uses the isolated Python/IMDSv2 helper. No request is made on opening or refreshing the page.
4. Keep the page open while the request is Queued/Running. On receipt, compare each exact stop
   and estimated time with the saved order. Either feasible order, including no change, is valid.
   Google constraints remain receiving windows, service durations, grams and the fixed vehicle.
5. **Back to Delivery Trip** returns to the saved office order. There is no Google Apply/Accept
   button. Leave existing dispatch/loading/delivery/proof/closure on their established workflow.

If the enqueue reply is lost, use **Refresh Status** or **Check / Retry Original Request**. The
original nonce is reused. History contains only metadata; never treat a sent status as proof
that a disconnected browser received it. Generating another request requires a new explicit
confirmation and consumes another allowance. Failed/interrupted requests count conservatively,
because a provider call may already have been billed. No automatic solve retry is made.

For a genuinely stuck Queued/Running request, **Mark Interrupted** becomes server-eligible only
after two minutes. This retains the original requester/outcome and records the interrupting
user. An old worker cannot publish over that state. Review the worker before requesting again.
No existing dispatch or stock recovery is performed by this action.

## Verification boundary

See [preview acceptance record](TEST_GOOGLE_TRIP_PREVIEW.md),
[Company connection evidence](TEST_COMPANY_ROUTE_PLANNING.md), and
[content review](GOOGLE_ROUTE_CONTENT_REVIEW_2026-11-29.md).
Offline tests do not establish native migration, database locking/rollback, realtime delivery,
actual Google route feasibility or the applicable agreement. Live Trip acceptance stays disabled.


## Detailed road-planning extension — 30 November 2026

The owner expanded the target to calculated road polylines, leg/route metrics, operating costs,
traffic and supervisor comparison, and selected the existing private S3 evidence bucket for
optional retained route artifacts. The original simple map-free preview remains unchanged by
default. The richer mode has separate default-off review controls. Its S3 files have their own
route-planning prefix, versioned references and explicit reviewed expiry; evidence storage and
retention are unchanged. Neither existing preview approval nor internal storage settings grant
Google retention or downstream-use rights. Operational Google Apply remains disabled.

See [road-planner setup/storage and boundaries](USER_GUIDE_GOOGLE_ROAD_PLANNER.md) and
[offline/native acceptance](TEST_GOOGLE_ROAD_PLANNER.md).
