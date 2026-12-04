# Driver Route assignment access

## Reported case confirmed — 4 December 2026

The user's read-only check on the affected site showed:

- Trip **KTRIP-2026-00003**, Company **IJVALAI SDN. BHD.**
- Assigned Driver **HR-EMP-00063**; Assistant Driver **HR-EMP-00089**.
- Terminal user **shah@fzd.alz-group.com**, active session **KOS-01451**:
  Employee **HR-EMP-00089**, unexpired; its active Operator Profile also resolves
  to **HR-EMP-00089**.

Shah is therefore an assigned assistant. The denial caused by native Trip Read
checking Assigned Driver HR-EMP-00063 is a permission-path defect. It is not an
assignment/profile mismatch and does not require an Employee User Permission
for the lead driver. This implementation has not changed those live records.

## Access model and scope

- An authenticated terminal user must provide a valid server-side Kanban
  operator session with Customer Delivery responsibility. Session Employee and
  current Profile Employee must agree. No Employee identity supplied by the
  browser or inferred from the terminal email grants access.
- Driver Route list queries use native permitted Companies plus explicit lead
  or assistant assignment. Every returned Trip is checked again. The driver
  receives the existing curated route header/stops/items/sources, not the raw
  office document. Assignment grants no access to another driver's Trip.
- Company User Permissions applicable specifically to **CFG Kanban Delivery
  Trip** remain enforced too, even when the Company document itself is readable.
  Their values use Frappe's native applicable-DocType permission helper.
- Direct opening, action context, writes, old action receipts and recovery all
  recheck the saved assignment. Writes lock the current Trip first. Reassignment
  or assistant removal takes effect on the next server request.
- A private, finally-reset request context carries the validated operator into
  existing nested delivery and stock-selection services. Only private Trip
  readers consult it. Each read still checks assignment and Company. It does
  not override Frappe permissions or grant generic DocType access.
- Customer, Company, Warehouse, Item, Sales Order, Plan/allocation, Delivery Note,
  proof, stock posting and action-specific permissions remain unchanged. Lead
  assignment is still required to add assistants. Supervisor actions retain
  their current operator/ERP gates. An unassigned Supervisor overview also
  requires native Trip Read.
- GPS retains its separately authenticated device lease and idle-timeout rules,
  while checking current assignment before status/read/write requests. Journey
  timing and queued ETA work also use the current assignment.
- For confirmed follow-on loads, the assigned follow-on driver may validate the
  immutable closed predecessor receipt internally. Company, closed state,
  reciprocal handover link and exact loading-receipt checks remain mandatory;
  the predecessor Trip document is not exposed. Office recovery still retains
  its native permissions.
- Office Trip forms, generic document/list/export/report APIs and installation
  permissions are unchanged. No User Permission records or roles are created.

## Deployment

This correction adds no schema, fixture or migration patch. Use the normal
code deployment/cache clear/restart process and reload Driver Route. No Google
credential or external service setup is required. If deploying the other pending
Item-preset changes in the same release, their normal migration is still needed.

## Native-site acceptance — pending after deployment

Use dedicated test Trips and test users; do not execute or alter the reported
live Trip solely for this test. Record deployed revision, tester and results.

1. Give a normal authenticated terminal user the existing driver Page and native
   Company/source rights. Keep the user out of ERP manager roles. Do not add an
   Employee User Permission for the lead/assistant merely for Trip visibility.
2. Assign the scanned session's Employee as lead on a test Trip. Verify My Trips,
   its direct Driver Route URL, action context and a permitted Start Route action.
3. Use another terminal/session Employee listed as assistant. Verify list, open,
   start/continue permitted delivery actions and proof. **Add Assistant Driver**
   must remain lead-only. Keep a different lead Employee permission on the terminal
   account if needed to reproduce the original native denial.
4. Use an unassigned operator. Verify the Trip is absent from My Trips and that
   its direct URL, action context, mutation, quantity/return preview and action
   readback APIs reject access. No delivery, audit or stock mutation should occur.
5. With the page still open, change the driver on an editable test Trip or remove
   the assistant through an allowed office path. The old operator's next read,
   fresh action and retry/recovery request must reject access. The newly assigned
   operator should find it immediately. Do not bypass runtime team-edit guards.
6. Deny the Trip Company for a matching operator. Verify list exclusion and direct
   read/action denial. Restore Company access and separately deny a source record;
   its normal permission check must still apply.
7. Confirm the same user still cannot open/list/export the **Office Delivery Trip**
   DocType when native Trip permissions deny it, despite Driver Route access.
8. Exercise Add Product / Scan Stock for an Open Route sale, native confirmation,
   DN feedback and proof, including an allocation retry after reassignment. Check
   no duplicate allocation/posting and no old receipt disclosure to a removed driver.
9. Verify GPS and Journey timing with an assigned driver, then revoke assignment
   and verify the next protected request fails. Recheck a confirmed follow-on load
   without granting access to the predecessor driver's Employee.

Browser behavior and live ERPNext permissions/posting remain **Not run** in this
checkout. Automated tests use fixture documents and mocked ERP posting only.

## Automated results — 4 December 2026

- **574 Python tests passed**: focused assignment/session/revocation tests;
  driver list/projection/actions; assistants; shared-pool stock selection;
  approved route maps; GPS and Journey monitoring; route sequence/approval;
  known/open deliveries and Route Sheets; follow-on receipts; mobile printing,
  stop documents and Loose Tags. Office Trip, pending replenishment permission
  and Item packed-weight regressions also passed.
- **188 Node UI tests passed**: Driver Route/actions, native route-stock selector,
  GPS, Journey, Loose Tags, approved Google map and mobile print bridge.
- **8 authentication tests passed**. The **21 native-site audit-permission
  tests were skipped** because this checkout has no connected Frappe site; they
  remain required live verification rather than an offline acceptance claim.
- Tests reproduce Shah's HR-EMP-00089 assistant session with lead HR-EMP-00063,
  while native Trip Read remains denied. They cover successful driver actions,
  denial after reassignment/removal, native recovery receipt protection,
  Trip-specific Company permissions, native Office denial and finally-reset
  request scopes. No actual Google, S3 or ERP stock operation was performed.

## Follow-up: request audit Employee blocks Driver Route

Reported after `33c9e83`: **KRC-2026-00003** was rejected for Shah because
**Requested By** was **HR-EMP-00001**. Driver Route's route-sequence projection
still used native Request Read; approved cancellation history and withdrawal
setup had the same gap.

The private workflow reader now rechecks the current Trip assignment, Company
and exact Request → Trip/Company relationship. Company User Permissions scoped
specifically to the Request DocType also remain enforced. It supplies only the
existing driver summary/history. Native Request forms, lists and reports keep
their existing permissions; Requested By and Decision By remain unchanged audit
fields. No Employee grant, Property Setter or migration is added.

Use test data to verify the following after deployment:

1. Create a request under a different operator/Supervisor, then open the Trip as
   its assigned assistant with no Employee grant for that creator. Verify the
   route and request summary load, including pending and completed requests.
2. Repeat with an approved customer-stop cancellation. Its history must display
   without changing cancelled stock, audit events or ERP documents.
3. An assistant who is neither requester nor lead must not withdraw the request;
   an ordinary driver must not review/approve it. Authorized Supervisor review
   and its existing View All/Override/Complete and source-policy gates remain.
4. Verify lead/requester withdrawal, including a Draft cancellation request, and
   repeat the same request: no duplicate audit or stock posting.
5. Remove the assistant, deny the Company, apply a Request-specific Company
   restriction, or substitute a different Trip/Company's request: reject access.
6. Opening the standard Request DocType still follows native ERPNext permissions.

The new `test_driver_route_request_access.py` covers these paths using fixture
records. Live KRC-2026-00003 has not been read, altered, approved or cancelled by
this implementation.

Follow-up automated verification: **538 Python tests passed**, including the 11
new request-access cases and the existing driver, route approval/cancellation,
Company, reassignment, delivery, return, printing, GPS/Journey and follow-on
regressions. **103 UI tests passed** for Driver Route, its action panel and stop
cancellation. These are offline checks; native-site verification remains pending.
