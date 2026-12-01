# Google road planner: geometry, traffic, costs and existing S3 storage

Prepared 30 November 2026 above `2f29ab2`. Development implementation, not live acceptance.
The existing simple Google preview and Mock acceptance remain available. The 1 December extension implements separately gated Apply and driver road views; enablement remains off pending the actual operational review reference. See [Apply and assigned-driver road setup](USER_GUIDE_GOOGLE_APPLY_AND_DRIVER_ROAD.md).

## What this package does

Open a saved **CFG Kanban Delivery Trip → Trip Tools → Google Road Planner**, or use
**Route Planning → Google Preview / Comparison**. The normal Desk page adds:

- **Optimize Driver-only Route**: one explicit billable Google solve with the current Company options.
- **Evaluate Saved Driver-only Order**: a separate explicit billable solve, preserving the saved
  stop order. Planned Order is always enforced, including during optimization.
- Full calculated road polylines, every leg's road distance/driving/waiting/delay/break time,
  route service time and expected depot return. No straight-line substitute or Google Maps
  Directions re-solve is used to display the geometry.
- A Google Maps viewer with numbered stops/depot gates, street/terrain/satellite controls,
  whole-route fit, selected-leg inspection and an optional current traffic overlay. Kuala Lumpur
  is the empty-map default; calculated geometry determines the displayed route bounds.
- Traffic-adjusted planning estimates and explicit infeasibility/unavailable-traffic warnings.
  A moving traffic overlay is present conditions, not a guarantee about the requested departure.
- Operating cost from Company-currency kilometre and full-trip hourly rates, plus an explicitly
  manual toll allowance. Google's objective cost and actual expenses are not conflated.
- An optional saved, versioned snapshot in the existing private evidence bucket, reopened
  directly from S3 with a newly authorized, short-lived URL. ERP holds metadata only.

This package still models one Company, one assigned initially empty lorry, submitted assigned
customer-order deliveries and one planning day, up to 50 stops. Open-route sales, collected
returns, pickups, multi-day trips and fleet reassignment remain in their existing workflows;
they are not silently treated as zero-weight work. No Manifest, Stock Entry or Delivery Note
is created by these planning actions. Existing dispatch, loading, delivery, proof and closure
remain authoritative. It does not promise truck clearance, road-gradient safety, automatic
live-trip ETA refresh, alternative-corridor editing or turn-by-turn navigation of an approved path.

## Office and administrator setup

1. Keep the previously passing Company connection profile and isolated Google interpreter.
   No shared Frappe/ERPNext dependency upgrade or new Google worker credential is required.
2. In **CFG Kanban Customer Scan Point**, set **Standard Service Duration (Minutes)**. Set
   **Optional Assisted Service Duration (Minutes)** only at customers whose service changes with
   assistance. A blank/zero assisted value means the standard duration. These are service
   durations, separate from customer opening/closing windows. Defaults copy to new Draft stops;
   existing saved stop values and intentional blank assisted overrides are retained.
3. In **CFG Kanban Route Planner Settings** for the Company, retain the verified depot/customer
   entrance pins, future dated departure/return windows, service times, packed weights and lorry
   capacity. Road traffic requests reject a past departure before queueing. Manual planning and
   the older preview remain available independently.
4. Complete the actual expanded temporary-use review: geometry, leg metrics, traffic, Google
   Maps display, notices and input provenance. Record **Expanded Road Planning Review Reference**,
   select **Expanded Road Planning Handling Reviewed**, then **Enable Road Geometry and Detailed
   Planning**. These are separate default-off controls; the old preview template is not approval.
5. In the same Google Cloud project, enable **Maps JavaScript API**. Create a separate browser
   key restricted to that API and the exact permitted development/production web origins.
   This is a browser-visible key, not a service-account secret. Do not reuse the previously
   exposed key. Worker WIF credentials remain separate. Configure its Company mapping in private
   site configuration as `cfg_google_route_maps_browser_keys`, for example:

   ```json
   {"IJVALAI SDN. BHD.": "RESTRICTED_BROWSER_KEY"}
   ```

   Reload the page after changing the browser key or Google Maps project. The browser key is
   provided only through the authorized map endpoint, not in normal panels,
   Google optimize requests, history or stored route files. A map request loads Google Maps and
   may incur its own charges. Refreshing status preserves the existing map instance.
6. Select **Use Traffic Estimates**. If the Company confirms costs, select **Operating Cost Rates
   Confirmed** and enter **Vehicle Cost per Kilometre**, **Crew / Time Cost per Hour** and any
   **Manual Trip Toll Allowance**. Currency is the Company's default currency. Both rates cannot
   be zero when confirmed. Without confirmation, monetary cost remains unknown and distance is
   the optimization objective. Avoid counting the same expense in both rates. For an assisted
   monetary scenario, select **Additional Assistant Crew Cost Confirmed** and enter the total
   **Additional Assistant Crew Cost per Hour** for the compared assistants. It is added to the
   base crew rate across the entire trip, including driving, service, waiting and breaks.
   Zero requires explicit confirmation; it is not assumed. This does not assign Employee records.
7. Set toll/highway/ferry avoidance preferences as appropriate. These are preferences, not road
   guarantees. The toll allowance is a reporting constant; Google toll prices are not fetched,
   and it cannot distinguish two alternative toll-road prices. Height/bridge/road weight limits
   require verified truck-routing support and Malaysian coverage; the existing grams check
   only constrains cargo capacity.
8. Check **Maximum Google Previews per Trip**. Road and simple previews share the same limit,
   active-request lock and conservative attempt accounting. A two-scenario comparison needs two separate explicit requests. Four calculations are needed
   for driver-only/assisted × optimized/office-order; raise the cap explicitly if appropriate. Opening a page/map, refreshing status or reopening a saved S3 snapshot
   never triggers a Google optimization solve.

Changing Company clears the browser's review/enabling/rate choices. Server validation also
retains existing Company/history restrictions and administrator control of active policies.

## Reuse the existing evidence bucket

No new bucket, AWS key, media class or MIME allowance is introduced. The route service reads the
same **CFG Kanban Settings → Private Media Storage** values and emergency overrides through the
existing storage service: bucket, region, environment, workload identity and optional KMS key.
It does not change delivery/QC evidence configuration, object locks or retention.

A separate prefix is used:

```text
<environment>/cfg-kanban/route-planning/<site-and-company-hash>/<artifact-id>/proposal.json.gz
```

Disable or review infrastructure/SDK request-body tracing before use; this application does not
log provider output, but external capture can create additional retained copies.

Google outputs are normalized into a bounded report containing geometry, leg/route metrics,
objective breakdown, operating estimate, exact stop mapping and the original display labels.
The entire raw Google HTTP response and credentials are not retained. Each report is at most
512 KiB before gzip. The worker makes one compressed S3 upload; ordinary views download directly
from S3. No provider JSON/polyline enters a Trip, Version, request audit field, RQ result,
application log, browser persistent storage or ERP database backup. S3 snapshots themselves are
retained copies and must be covered by the actual applicable agreement.

Before enabling storage:

Use **Check Existing Route Storage** on the normal Company Settings form as System Manager or
CFG Kanban System Maintenance. This is read-only: it checks the existing bucket's versioning,
with no Google solve, upload, deletion or bucket-policy change. It does not prove PUT/KMS/CORS
or retention eligibility.

1. Establish the permitted fields, retention period, Company/geographic scope, version/backups
   handling and expiry deletion under the actual Google agreement. Internal sign-off cannot
   grant rights absent from that agreement. The existing copied preview template is insufficient.
2. Enter the actual **Route Storage / Backup Review Reference**, select **Route Retention and
   Version Cleanup Reviewed**, enter **Approved Route Retention (Whole Days)** and enable
   **Store Reviewed Route Results in Existing S3 Bucket**. No retention entitlement is assumed;
   the technical input range is 1–365 days and defaults to 0/disabled. This does not enable Apply.
3. Verify existing bucket versioning, encryption and public-access blocking. Keep existing
   evidence rules. The workload role needs route-prefix Put/Get/DeleteObjectVersion permissions,
   bucket GetBucketVersioning and prefix-scoped ListBucketVersions, plus appropriate KMS access.
   Do not grant bucket-wide deletion. Configure S3 CORS to permit GET from the exact ERP origin;
   the existing evidence CORS may already cover it.
4. Review any replication/backups/Object Lock for route copies. Do not place these route objects
   under immutable evidence retention. This package deletes exact route-key versions through the
   hourly scheduler; it cannot erase copies held by a separately managed backup/replication job.
   Include those systems in the approved retention/deletion process before enabling storage.
5. Run a small isolated native test before real customer data. Verify successful upload/version,
   direct browser read, cross-user rejection and expiry of every version. No live bucket or
   Google call was performed by the offline tests.

**CFG Kanban Route Artifact** contains only request/Trip/Company, identity, bucket/key/version,
size/integrity, dates/status, storage-policy identity and first-party source permission references.
The original review reference and approved days are captured with it. A changed policy revokes
new access; existing objects retain their original expiry, so changing a setting is not an
immediate deletion of older copies. Ordinary roles cannot manually write/delete it, print/export
it or read private reference fields.
A new view checks current Trip/Company and every original SO/site/warehouse reference. Expired,
failed, revoked-policy and incomplete-request artifacts cannot issue links. View URLs last at
most 60 seconds and are never stored. Browser downloads omit ERP cookies, verify the stored hash
and size, and show the saved result explicitly as historical/read-only. They do not refresh its
traffic or silently replace the current Trip plan.

Access is denied at expiry. Physical cleanup runs hourly in bounded batches and can be delayed
by scheduler/network/IAM failures; it is not a guarantee of a contractual deletion deadline.
Use an appropriate safety margin, monitoring and an approved independent route-prefix lifecycle
where needed. No bucket lifecycle, evidence rule or Object Lock setting is modified automatically.
If default bucket Object Lock/backup rules prevent timely route deletion, leave route storage off
until that conflict is resolved without weakening evidence controls.

Expiry cleanup removes all versions/delete markers of only the unique expired route key. Metadata and
business audit remain. Interrupted uploads/deletes remain discoverable; deletion failures show
**Deletion Failed** and retry hourly. Monitor Pending/Storage Failed/Deletion Failed records and
scheduler health. If the worker's S3 write succeeds but later source checks fail, access is denied
and the file remains tracked until cleanup. Review a storage failure before a further paid solve.

## Supervisor workflow

1. Save the Draft Trip and exact assigned orders. Open **Google Road Planner**.
2. Review readiness, request budget and Company options. Explicitly request **Optimize Driver-only Route** or **Optimize Assisted Route**.
3. Inspect the road route and each leg. Check customer entrance, traffic warnings, driving/service
   time and the cost assumptions. Missing traffic or infeasible timing must not be treated as a
   safe dispatch schedule. Standard driving routing is not certified truck routing.
4. Explicitly request **Evaluate Saved Driver-only Order** or **Evaluate Saved Assisted Order** if a comparable baseline is needed.
   Driver-only versus assisted comparisons show full-trip minutes saved and incremental route
   cost. Only customers with an assisted duration get a service-time change; assistant crew cost
   applies to every trip hour. Each scenario has independent readiness: a short receiving window
   can make driver-only infeasible while assisted fits. This does not hide the failed scenario or
   automatically authorize assistance. Baseline differences show only when the underlying model/options match and neither report is flagged
   infeasible. Separate requests are estimates at different calculation times, not proof of savings.
5. Change the saved Draft's stop order, windows, standard/assisted service minutes, departure or verified pins through
   the normal forms, then recalculate explicitly. Changed inputs invalidate the old live comparison.
   This is the available human-intervention path; free dragging of road geometry is not implemented.
6. If reviewed S3 storage is enabled, **Open Saved Road Snapshot** reopens the report without another
   optimization call. A historical snapshot is not current traffic or an executable plan.
7. Manual/Mock planning and normal dispatch controls remain available. The separately reviewed
   **Review / Apply Google Proposal** action can apply an eligible stored snapshot to an unused Draft
   Trip and rebuild LIFO atomically. It remains disabled until its additional operational scope and
   site/Company gates are completed. Follow [the Apply/driver guide](USER_GUIDE_GOOGLE_APPLY_AND_DRIVER_ROAD.md).

## Live traffic and navigation follow-ons

This package requests traffic estimates during explicit planning and can display Google's current
traffic layer. It does not poll Google for changing ETAs while the vehicle moves. A later bounded
Company policy should configure update interval/request budgets, GPS freshness, delay thresholds,
completed/locked stops and supervisor-approved remaining-route changes. Do not silently resequence
loaded cargo. Route Optimization traffic estimates can expose timing infeasibilities; do not assume
its traffic option is equivalent to every Routes API traffic-routing mode.

A Google Maps/Waze link containing destination points does not preserve this calculated path.
Navigation SDK route-token integration requires a separate mobile implementation and its own
review/setup. Large-vehicle routing access and Malaysian restrictions coverage remain unverified.

Primary technical references: [Google response fields](https://developers.google.com/maps/documentation/route-optimization/reference/rest/v1/ShipmentRoute),
[polylines and route tokens](https://developers.google.com/maps/documentation/route-optimization/polylines-and-route-tokens),
[request traffic option](https://developers.google.com/maps/documentation/route-optimization/reference/rest/v1/projects/optimizeTours),
[vehicle costs/preferences](https://developers.google.com/maps/documentation/route-optimization/reference/rest/v1/ShipmentModel),
[Google Maps script loading](https://developers.google.com/maps/documentation/javascript/load-maps-js-api).


## Saving service-duration changes after Mock acceptance

An existing unused Draft may retain its last accepted Mock proposal as history while the office
edits Standard or Optional Assisted Service Duration. The browser sends the saved approval
time as text; the database may return the same value as a datetime. These equivalent values
are compared consistently, so that normal edit no longer raises “Route planner acceptance
facts are controlled; use Accept Mock Proposal”. The approval fields are not cleared, rewritten
or automatically re-approved. Actual changes to the accepted Run, actor or timestamp remain
blocked. Planner inputs remain frozen after dispatch generation/departure or outside Draft.

After updating the server, reload the existing unused Draft, change the assisted duration and
save normally. No approval reset or schema migration is required for this correction. Existing
Google comparisons become stale after input changes and must be recalculated explicitly.
