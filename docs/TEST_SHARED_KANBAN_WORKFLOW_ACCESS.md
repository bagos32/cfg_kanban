# Shared Kanban workflow access

Scope: operator-authenticated Kanban workflows only. Standard ERPNext forms,
DocType lists and reports retain their existing permissions. No Employee User
Permissions are created and no DocField or Property Setter is changed.

## What changed

The private reader has an explicit catalog of historical Employee fields on
Dispatch Plans/allocations, Movement Manifests/scan rows, delivery allocations,
proof/outcomes, Return Cases/custody labels, E5 reviews, D3 counts and route and
container history. A scan, approval or collection performed by a different
Employee must not itself hide these records from an otherwise authorized
operator.

The reader runs only within explicitly authenticated Driver Route, Logistics
console/lookup, Trip Handover, return/QC, mobile-print and E5/follow-on endpoints.
It does not replace Company permissions, native Read/Print roles, controller
checks, other User Permissions, native query conditions or the workflow's own
responsibility, assignment, action and approval gates. Native ERP documents still
require their normal access. Create, Write, Submit and Cancel are not granted by
this reader.

Native Read/Print succeeds normally first. A fallback is allowed only if all
remaining restrictions pass and an expressly catalogued Employee link caused the
denial. Child links are checked under their parent DocType, including strict
empty-link and applicable-for rules. Worklists use native DatabaseQuery with a
query-local metadata view; neither cached metadata nor global permission hooks
are modified.

Delivery Session's Started By is an owner field. An assistant can read another
operator's Session only if the existing owner/team check succeeds against the
current Trip assignment. It remains an ownership restriction in general lists.
Mobile Print Job operator, media owner, GPS publisher, competency Employee, Task
Assigned Employee, Process Execution operator and production job-owner fields are
not in the audit exception catalog.

## Audit findings outside this change

The schema audit found 129 Employee links across 71 CFG DocTypes. That count is
not a list of bugs. Service Task execution already checks the assigned Employee,
Responsible Roles, workstation and explicit Supervisor assistance. Schedules and
permanent cards do not grant execution merely because they are shared. Those
checks remain in place. Crew, workforce, competency, Action Run ownership and
ordinary office reporting retain their current scopes.

Trip Handover had a second instance of the native Trip Employee barrier. Its
assigned driver/assistant reads and list now use the saved assignment, preserve
Company permissions applicable to the Trip, and recheck assignment on every read.
Unassigned reconciliation Supervisors retain their existing native Trip access
requirement and reconciliation/override authority.

## Login retention

A failed worklist request must not revoke the shared operator login. Driver Route
keeps its authenticated identity while removing denied customer/Trip data and
showing the error. Logistics, Production and Service panel refresh handlers keep
the shared token on unrelated network or permission failures. Confirmed expired,
inactive or wrong-terminal sessions still require identification. Driver Route
no longer treats any message mentioning an Operator Session audit link as proof
that authentication expired.

The server timeout is unchanged (configured in minutes, minimum one minute).
Background refresh does not count as activity. Signing in elsewhere using the
same terminal login can still close earlier sessions according to the existing
terminal/station session policy; this change does not alter that policy.

## Automated checks

- `test_shared_workflow_access.py`: catalog/schema validation; every catalogued
  Employee audit link; native generic denial outside the workflow; roles and
  controllers; Company/Customer/Warehouse/self and child rules; strict blanks;
  Session ownership delegation; separate Print authority; scope reset; invalid
  identity/token; immutable metadata and worklist behavior.
- Existing Driver Route, requests, team, delivery, refusal/collection, printing,
  Trip Handover, E5, follow-on, GPS and Service Task regressions.
- `test_operator_session_retention_ui.cjs` and Driver Route UI tests: network and
  permission failures retain login; actual expiry signs out; denied customer
  data is removed; an error mentioning an audit Session does not log out.

Offline checks do not establish native-site acceptance. No live Company, Trip,
Employee, permission, stock or accounting record is used or changed by them.

## Native-site acceptance (test records only)

1. Use two distinct Employees with valid active profiles on permitted Companies.
   Keep an ordinary terminal user's own Employee restriction; do not add grants
   for the other Employee. Prepare all records below in a test Company.
2. Have Employee A prepare/approve/load dispatch, collect an old return and
   submit proof. Assign Employee B as the lead or assistant for the Trip.
3. As B, open Driver Route and Trip Handover: the assigned Trip, linked Plan,
   allocations, manifest, proof, pending requests and return summaries must
   display. Refresh repeatedly for 45 seconds after a fresh sign-in. Login must
   remain valid, and no stock/document/audit mutation should be caused by refresh.
4. Remove B or replace the lead and refresh the existing page. Customer data and
   action access must be revoked immediately, including direct links and retries.
   The valid operator login itself must remain available for other assignments.
5. Grant an authorized QC profile to B. The QC worklist totals, lookup and detail
   must include A's returns. Start/finish QC using normal quantities/evidence.
   A non-QC operator must still be denied inspection. A regular return collector
   must not gain another collector's case merely through the audit exception.
6. On a test E5 review, inspect the existing Plan, manifest and count prepared by
   A. Only the authorized reconciliation Supervisor may approve/settle it.
   Exact stock, evidence, document status, reason and retry checks must remain.
7. Print a permitted return/custody record. Read access alone must not grant
   Print. Another operator's print job cannot be resumed, confirmed or closed
   through this reader. Invoice creation/submission stays separately authorized.
8. Deny Company access, including a Company permission applicable only to a
   specific Plan/Return/Trip DocType. Also deny a source Warehouse/Item/Customer
   or controller permission. Reads/actions must remain rejected without leaking
   details. Native ERP forms and reports must retain their original results.
9. Simulate a temporary failed refresh in Logistics/Production/Service panels.
   Login must remain stored; show retry feedback and clear inaccessible work.
   A truly ended/expired session must still return to identification. A delayed
   response must not clear a replacement operator's login.
10. Record deployed revision, Frappe/ERPNext versions, users/Companies, actual
    results and accepted exceptions here. Do not test on live delivery records.

No schema migration is required for this change. Deploy/reload Python and browser
assets using the normal process. Live-site acceptance is pending.

## Local verification result — 4 December 2026

The focused/broad offline run completed **953 Python tests: 941 passed and 12
site-dependent tests skipped**. Nine related UI suites completed with **197
runner tests passed**, including their embedded Service Panel checks. No Google,
S3, printer, live ERP data or actual stock movement was used. The reported Plan
read failure followed by the browser losing its token is covered by the client
regression. Its deployed-site Read-role configuration still needs verification;
this fix deliberately does not create roles or Employee permissions.
