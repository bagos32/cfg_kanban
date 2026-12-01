# Live Journey Monitoring and Traffic-aware ETA

Implementation: first release; live acceptance pending. Ordinary delivery, refusal,
proof, printing and route closure remain available without these optional timings.

## Office setup — normal DocType form

1. As **System Manager**, use the Desk search to open **CFG Kanban Route Planner Settings**.
   Open the record for the Trip's Company (for example, RPS-00001).
2. Under **Live Journey Monitoring**, select **Enable Journey Monitoring** and save.
   This enables optional driver-confirmed **Arrived / Departed** and actual service
   minutes on **Driver Route** and **Supervisor Live Map**. Google is unnecessary for
   recording or viewing actual times.
3. Before enabling **Traffic-aware ETA**, complete the Company's live-location review.
   Its scope must cover current driver GPS and remaining customer/depot coordinates
   sent to Google, current receiving times and service durations, attribution, and a
   shared private cache lasting at most five minutes. Update the public Terms and
   Privacy URLs accordingly. The earlier office-preview notice explicitly excluded
   device GPS and does not by itself cover this use. Record the actual approval
   reference in **Journey ETA Review Reference**, then select **Live GPS and Traffic
   ETA Handling Reviewed**. Review cache-server persistence/backups too: ETA data
   belongs in the short-lived cache, not a durable archive or cache backup.
4. Reuse the Company's existing named Google connection, AWS federation and isolated
   Python runtime. No Frappe/ERPNext package upgrade, new API key, Routes API or new
   credential store is needed. The same Route Optimization API is used.
5. Verify the Company's return-gate pin and timezone. On the Trip, set each remaining
   customer's verified pin, **Standard Service Duration**, and receiving opens/closes.
   An applied, staffing-confirmed Assisted scenario uses each customer's optional
   assisted duration; otherwise standard duration applies. An assistant logging in
   does not silently change the planning scenario.
6. Select **Enable Traffic-aware ETA**. Start with automatic refresh **off** and the
   defaults: 20 requests per Trip, 100 per Company calendar month, 1,000 remaining-stop
   shipment units per Company month, 300-second automatic interval, and 10-minute
   receiving-window alert threshold. Company budget months use UTC. A displayed late
   value includes small overruns; the alert colour starts at the configured threshold.
7. After this setup and review, the administrator can enable the site switch manually:

   ```bash
   cd ~/frappe-bench
   git -C apps/cfg_kanban log -1 --oneline
   bench --site site1.local set-config cfg_google_journey_eta_enabled 1 --parse
   ```

   Refresh the operator page after the configuration is loaded. Leaving this flag
   absent/off prevents traffic requests. It does not block ordinary delivery or
   optional stop timing.

The controls default off on migration. Existing Google Preview, Apply, stored road
maps and S3 snapshot retention retain their separate policies. Enabling Journey
Monitoring does not enable Google Apply or change an approved route.

## Permissions

- Driver and assigned assistants: existing active operator session, Customer Delivery
  responsibility, native Trip/Company/source permissions. **Can Start** is required
  for recording optional stop times. Assignment and source permissions are rechecked.
- Supervisors: existing Customer Delivery, Supervisor/View All Responsibilities and
  native Company/Trip permissions to monitor or manually request an ETA.
- Automatic foreground refresh is limited to assigned driver/assistant pages.
- Interrupted-request recovery: **Stock Manager or System Manager**, plus Supervisor
  View All Responsibilities and Override, a reason, and a request at least three
  minutes old. No ordinary operator receives permission to edit monitoring records.
- Journey Stop and Journey ETA metadata are controlled, read-only audit DocTypes.
  Their list/read permissions inherit the native Trip/Company restrictions.

## Driver steps

1. Start Route using the existing workflow. One assigned driver/assistant device shares
   GPS using the existing GPS controls. ETA requires **Live** GPS, accuracy at most
   100 metres and a valid active-lorry lease. GPS publish interval and ETA calculation
   interval are separate controls.
2. At the current/next customer, optionally tap **Arrived** in **Live Journey / Traffic
   ETA**. This is a driver confirmation, not geofence evidence. Repeat taps retain the
   original timestamp. For another customer, use the existing permitted resequence /
   Supervisor approval workflow first.
3. Tap **Refresh Traffic ETA** for a paid estimate. Every remaining stop is mandatory
   and kept in the active delivery order. Completed/cancelled stops are omitted.
   Receiving opening times can cause waiting; closing times are reported as risks,
   rather than causing a late customer to disappear from the estimate.
4. Deliver, collect returns, capture proof and print through the existing controls.
   These operations never require Arrived or Departed.
5. Optionally tap **Departed** after unloading/printing. Arrival must already exist.
   The customer may remain selected after delivery completion; select it to record
   departure, including after the final delivery while the Trip is still open.
6. The table shows actual arrival/departure/service minutes, updated expected service
   start, receiving-window lateness and temporary remaining driving distance/time and
   depot-return ETA. The Supervisor sees the same shared result. If arrival was
   recorded at the active first stop, already elapsed service time is deducted from
   its remaining expected service duration.

Traffic estimates may choose different roads between the same stops. They do not
replace the approved polyline, reorder customers, update LIFO, authorize dispatch or
post stock. The approved road map remains the planning reference. ETA is not a
prediction of which exact road the vehicle must follow or certified truck navigation.
The current release estimates up to 50 remaining stops within a 36-hour horizon;
longer journeys need a subsequent explicit refresh, not a multi-day optimizer claim.
Receiving hours use the current local service day; a stop estimated on the next day
is flagged for office confirmation. Recurring daily calendars are not yet modelled.

## Request limits and recovery

- Checking status, opening a panel or viewing an approved map makes no paid request.
  An explicitly enabled automatic mode may request an ETA while an assigned driver's
  page is visible, GPS is fresh and its configured interval permits it.
- One request is shared per Trip. A second viewer or duplicate click uses its active
  request / still-current cached result. A manual new calculation waits at least
  60 seconds and cannot replace a still-current five-minute result. Each Google call
  counts its remaining stops as shipment units, including ambiguous/failed attempts.
- On a lost reply, **Retry Original ETA Request** retains the original identity across
  refresh/reopening. It resolves the same recorded request, including a shared
  request; it never resends an already-running/finished Google call.
- A failed request pauses automatic calculation. Inspect its recorded status, correct
  the cause and explicitly request a new manual calculation. A timeout may already
  have been billed; the app never refunds that usage or silently retries it.
- For a request stuck Queued/Running, a permitted Supervisor opens **Request status /
  interrupted recovery**, waits at least three minutes, then **Close interrupted
  request** with a reason. It becomes Failed/Interrupted and retains history. The
  original request cannot restart; a new calculation is a separate explicit action.
- Stale/low-accuracy GPS, changed source lease, completed Trip, changed stop state,
  revoked assignment, expired operator session or lost native permissions withhold
  the estimate. Hidden pages/navigation/logout clear its displayed content. Shared
  Redis content has a hard five-minute TTL; it is not saved to ERP, S3, attachments,
  RQ results, browser storage or route snapshot history. SQL retains first-party
  timing and request status/usage metadata, with no automatic audit expiry.

The request/unit caps are technical usage limits, **not an MYR billing hard cap**.
Keep Google Cloud billing monitoring for the owner's **RM500/month** testing
allowance, including other Google APIs/Companies sharing the account. Google bills
Route Optimization by shipments, rather than just number of HTTP requests. See
[Google usage and billing](https://developers.google.com/maps/documentation/route-optimization/usage-and-billing).
Traffic changes timings and may flag unavailable/inconsistent traffic; see the
[official API request reference](https://developers.google.com/maps/documentation/route-optimization/reference/rest/v1/projects/optimizeTours)
and [route response reference](https://developers.google.com/maps/documentation/route-optimization/reference/rest/v1/ShipmentRoute).
