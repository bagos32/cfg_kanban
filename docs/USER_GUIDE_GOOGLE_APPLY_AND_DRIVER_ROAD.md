# Apply Google Proposal and view approved road legs

Prepared 1 December 2026 above `9e736f9`. Implemented with offline tests; native acceptance is pending. Company and site switches default to off. The owner's reported successful S3 snapshot save/reopen is a prerequisite result, not acceptance of this new Apply/driver feature.

## Setup and permissions

1. Keep the existing passing Company Google connection, separate Python runtime, reviewed road preview and private versioned S3 settings. No Frappe/ERPNext dependency upgrade is required.
2. In **CFG Kanban Route Planner Settings** for the Trip's Company, open **Apply Google Proposal and Driver Road View**. An administrator records the **actual Operational Google Review Reference and Scope**, then checks **Operational Google Use Reviewed**. Cover retaining accepted stop order in Trip/history/backups, normal route prints and operational documents, assigned driver/assistant and Supervisor Google Maps display, existing explicitly shared lorry GPS displayed on Google Maps, and the approved lifetime of road snapshots. Update the public Terms/Privacy notices to cover these operational uses before enabling them. A preview-only template or an internal sign-off does not itself extend Google's contractual permissions.
3. Enable **Apply Google Proposal** and **Assigned Driver Google Road View** only within that completed scope. Keep both off while the reference/scope is pending. Existing storage review/expiry remains independently required. Storage must last beyond the planned depot return; Apply does not extend retention.
4. After the real review, the administrator may enable the separate site switch with `bench --site site1.local set-config cfg_google_route_apply_enabled 1`. This command is a configuration step, not part of migration. Leave it absent/zero until reviewed. The existing Google preview switch and all Company/native permissions remain required for calculation. Revoking the Apply switch or operational/storage policy also stops new driver road access.
5. Use the existing restricted **Maps JavaScript API browser key** for this Company, limited to the actual dev/production website origins and that API. The server WIF profile remains separate. Driver devices need HTTPS, internet access and permission to fetch the existing private S3 origin under the existing CORS policy.
6. Office Apply uses the existing Trip editors (Stock Manager, Sales Manager, System Manager or CFG Kanban System Maintenance), native Trip write, Company and every source record read permission. Company/privacy controls require the existing administrator roles. Drivers/assistants use the existing assigned Trip, Operator session and Customer Delivery authorization; Supervisors retain their existing view-all rules. Do **not** give drivers general access to Planner Settings, Google requests or S3 artifact records. The dedicated read endpoint rechecks native Trip, Company, SO, customer-site and Warehouse access.

Changing planner settings modifies the calculation fingerprint. **Calculate a fresh road proposal after enabling the operational controls**; an old saved snapshot may correctly be rejected as stale. Do not increase retention or mark a review completed merely to pass a test. Approved API test budget remains RM500/month; this feature does not implement a currency-level billing hard stop. Map loads can incur Google charges independently of optimization requests.

## Office workflow

1. Open an unused, saved **Draft Delivery Trip**. Its original planning eligibility remains: one Company, one initially empty lorry, exact submitted SO assignments and one planning day. No generated/linked dispatch, started route, shared stock or follow-on work may exist.
2. Set verified depot/customer entrances, future departure date, receiving windows, standard/optional assisted service times, checked packed weights, lorry capacity and confirmed cost assumptions. Planned Order still enforces its sequence.
3. Open **Trip Tools → Google Road Planner**. Generate the intended driver-only/assisted route, or evaluate the saved order. Every calculation is still an explicit billable request under the existing limit.
4. Inspect the saved snapshot's actual road paths, stops, distance/time/cost assumptions and staffing scenario. Traffic infeasibility, timing warnings or unavailable traffic block Apply. Do not substitute a point-to-point navigation link for inspection of the calculated path.
5. In that request's history row choose **Review / Apply Google Proposal**. Enter the decision reason. For an assisted scenario, confirm staffing is arranged; the action does not assign assistants automatically or alter the standard service duration.
6. Confirm **Apply Reviewed Google Proposal**. The server reads and verifies the exact S3 version, then locks and rechecks the Trip, source SOs, stock, pins, settings and calculation. One transaction changes the stop order, child indexes, grouped SO rows and LIFO loading sequence; it also records an immutable **CFG Kanban Google Application** receipt and event. No Manifest, Stock Entry, Delivery Note or stock-ledger movement is created.
7. Return to the normal Trip form, reload, and inspect stops, SO quantities and LIFO. Continue the existing Mark Planned → Generate/Refresh Dispatch → pick/load → Start Route → delivery/proof flow.

For an uncertain response, **Check / Retry Original Apply** sends the same retained decision. Do not change it or prepare another decision until resolved. A recorded application is returned without rewriting a subsequently edited/started Trip or duplicating audit. An explicit server rejection rolls back the transaction; fix its stated cause and reopen the review. The browser stores only your decision/reason and retry identity in session storage, never Google geometry/estimates or signed URLs.

Selecting automatic dispatch, Dispatch Profiles, customer-Plan grouping or an Open Route Plan does not by itself change the approved road route. Extra route goods, actual warehouses, customers, order quantities and planner inputs remain part of the comparison. Later Draft edits are allowed through existing controls but can invalidate the approved road basis. Recalculate/review/apply a fresh snapshot while the Trip is still eligible. A started or loaded Trip cannot silently accept a different Google route. Existing flexible resequencing/cancellation still works through its own controls; if it changes the approved sequence the road view stops and requests office review.

## Driver and Supervisor workflow

1. Sign in as the assigned driver/assistant and open the Trip on **Driver Route**. An authorized Supervisor can also select it on **Trip Monitor**.
2. Choose **Open Approved Road Map**. The saved, approved road geometry loads directly from S3 into Google Maps. It makes **no new optimization request**. A normal map view may still be billable.
3. Use **Whole Route**, **Current / Next Leg**, **Selected Customer Leg**, or a journey-leg row. The displayed line follows the returned Google road polyline, including the depot-return leg. Kuala Lumpur is the empty-map default; opening/fitting a route or leg focuses its actual geometry.
4. The leg table shows road kilometres, planned driving minutes and current delivery status. Pins use the existing status colours. Existing lorry GPS appears only when genuinely shared; grey is last known. This does not request an additional GPS source or continuously recalculate ETA.
5. Continue delivery, refusal, return custody, proof and print actions on their existing stop controls. Completing a stop updates map/table status while retaining the map instance and viewport during refresh.

The viewer rechecks authority roughly every 30 seconds while visible. It clears road content when hidden/printed, logged out, switched to another Trip/operator, denied permission, stale, or after at most five minutes. Reopen the same snapshot if it is still authorized; no new solve is needed. Original snapshot expiry and hourly exact-key/all-version cleanup remain unchanged. Failed/expired/changed road access never draws Google results on the old Leaflet map; delivery controls remain available. Ordinary Trips keep their existing Leaflet location view, and the fleet overview keeps its own GPS data.

**Google Maps destination navigation may calculate a different path.** Waze links are suppressed for applied Google Trips; ordinary Trips retain them. Exact turn-by-turn navigation of the approved geometry, continuous traffic ETA updates, loaded-route replanning, multi-day optimization and truck restrictions remain separate future work. No road geometry is printed or added to ERP attachments by this feature.

## Installation and acceptance

Run the normal CFG-only migration/build/cache/restart sequence after deploying this code. Migration adds default-off Company fields, three read-only Trip references and the immutable Google Application DocType; it performs no Google request, stock movement or automatic enablement. No existing snapshot is auto-applied.

Complete [the new native checklist](TEST_GOOGLE_APPLY_AND_DRIVER_ROAD.md) on a test Trip before relying on Apply in production. A deployment is not proof of live behavior. Package L1 same-Company Transfer Kanban also remains partially tested; complete and record [its acceptance gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) before recommending production go-live.

## Existing approval blocked after dispatch setup — 1 December 2026

A previously approved Trip can retain its road snapshot when the office subsequently enables
**Auto Generate Dispatch** or selects the Customer/Open Route Dispatch Profiles, then marks the
Trip Planned. These settings choose the warehouse workflow; they do not themselves change the
saved customer sequence, loads or roads. Normal dispatch, native permissions and actual stop-order
validation still apply.

For older approvals, CFG reads this Trip's post-Apply Version history and reconstructs only those
dispatch-workflow fields on a temporary copy. The original complete approval fingerprint must
match exactly, including the current route inputs and pins. CFG never rewrites the Trip, approval,
change history or S3 snapshot to make it match. Missing, inconsistent or excessive history leaves
the map blocked for office review. No new optimization request or stock movement occurs.

After deploying this correction, reload the affected Trip, open **Trip Tools → Driver Route**,
then **Open Approved Road Map**. Keep the same approval and snapshot. If still blocked, retain the
error and ask the office to inspect the actual input/audit difference; do not clear the approval,
edit its hash or run another paid solve just to bypass the check. Original snapshot expiry remains
in force. This code correction adds no schema fields or dependency changes; live retest is required.
