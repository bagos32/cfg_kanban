# Supervisor Dispatch Approval — setup and acceptance

Date: 11 December 2026. Base revision: `888f976`.
Implementation: working changes, not yet committed/deployed by the owner.

## Scope

On `/app/kanban-supervisor`, **Signal Type → Dispatch Approval** lists pending
Dispatch Plans and allows review/approval on that same page. Each signal is a
projection of the original `CFG Kanban Dispatch Plan`, not a second approval
transaction. Ordinary CFG Kanban Signal records and their approval APIs retain
their current behavior. The existing Logistics approval uses the same locked
state transition as this queue.

Approval does not reserve stock, generate dispatch, load a lorry or post ERP
documents. No dispatch-point scan is needed for this office approval. No new
Python environment, Google setup or external service is required.

## Owner deployment

Use the repository's normal owner-managed commit/push, server pull, migration,
app build, cache clear and restart sequence. Migration imports the updated Page
roles and Permission Bridge checkbox. Reload the browser for matching JS/CSS.
Record the deployed commit below before live acceptance. Do not edit server
source manually or add ERP manager roles to terminal accounts for this test.

## Configure a mirror-only supervisor

Example data: Company `IJVALAI SDN. BHD.`, terminal account with **Kanban
Terminal**, Supervisor Employee Sara, Responsibility **Logistics Dispatch**.
Use real site Employee/Profile IDs in place of names in this example.

1. As System Manager, open **CFG Kanban Operator Profile** for Sara. Ensure the
   Employee and profile are active. Set **Kanban Role = Supervisor**, **Can
   Override** (`can_override`) on and add the required **Responsibilities** row.
   Alternatively use deliberately authorised **View All Responsibilities**.
2. Open **CFG Kanban Permission Bridge** for the test Company. Keep **Enabled**
   (`enabled`) on and its dedicated **Private ERP Execution User**
   (`execution_user`) configured. Do not use Administrator or the terminal
   account as this identity.
3. Enable **Enable Supervisor Dispatch Approval Bridge**
   (`allow_dispatch_approvals`), then save. Other bridge switches are independent.
4. In Sara's **Mirrored ERP Roles** (`erp_bridge_roles`), assign the intended ERP
   Role and this exact Company. Give it a valid date range. A configured
   **Responsibility** must match the Plan. Leave **Operation/Workstation** blank
   for this office action.
5. Check the role matrix: the selected role needs **Read** on **CFG Kanban
   Dispatch Plan** and **Company**. Parent review fields and Plan Line fields
   must be readable at their effective permission levels. Generic Write is not
   required on the read-only Plan DocType. An existing correctly scoped mirror
   of Stock Manager can provide Read; no new role is created automatically.
6. Check the private execution user's native Read on this exact Company and
   Dispatch Plan. Its native Company restrictions still apply. Do not create
   per-Employee User Permissions on the terminal account to bypass audit links.
7. Check the terminal account's existing Company User Permissions. They remain
   an upper bound even when Sara has a matching mirrored Company row.

With this Company switch enabled, this adapter always requires its mirror gates;
it does not silently fall back to a native role if a mirror grant is revoked.
With the switch disabled, a supervisor can still use the native path if their
terminal has native Plan/Company Read. Linked Employee restrictions apply there.

## Basic test

1. In the existing Office Trip/Logistics flow, generate and submit two test
   Dispatch Plans using a Dispatch Profile with **Supervisor Approval Required**.
   Confirm both Plans are **Awaiting Approval**. Do not load or dispatch them.
2. Log into ERPNext with the limited terminal account, open **CFG Kanban →
   Production Supervisor Action Center**, or visit `/app/kanban-supervisor`.
3. Select **Signal Type = Dispatch Approval**. Identify Sara using her operator
   credential and PIN, if required. The existing active Supervisor session may
   load automatically. The dispatch-point Card is not scanned.
4. Confirm both readable plans appear, each with Company, customer/business
   label, linked Trip when present, warehouses, required date and priority.
   Use **Find** with a DPL number and linked Trip number, and **Priority**.
5. Select **Review / Approve Plan** on the first Plan. Inspect requested Item,
   customer/Sales Order, Batch, quantity and Stock UOM in the review table.
6. Select **Approve Plan**. Expect a visible success message. The Plan changes
   to **Approved**, drops from the pending queue and leaves the other Plan alone.
7. As an authorised office user, inspect the Plan's approved Employee, operator
   session and timestamp and the **Dispatch Plan Approved** Event's terminal user
   and request token. Confirm no new Stock Entry, reservation, load or dispatch.

## Permission, concurrency and recovery checks

| Check | Expected result |
|---|---|
| Ordinary operator or Supervisor without Override | Listing/review/approval refused; no Plan changes |
| Other Responsibility without View All | Plan absent; direct review/approval denied |
| Other Company or Company User Permission restriction | Plan absent; direct requests denied |
| Mirror expires, is removed, disabled or no longer matches scope | Next server request denied, including an open review |
| Private executor loses Read, is disabled or becomes a Website User | Review/approval denied |
| Parent or child review field Read is restricted | Restricted data not returned; review/approval denied |
| Direct ERP Plan, Employee or report opening as terminal | Native permissions continue to apply |
| Other Action Centre queues as mirror-only terminal | No native manager signals/tasks/route-change data returned |
| Double tap or retry an uncertain approval | One Plan transition and one approval Event |
| Two separately logged-in supervisors approve simultaneously | Row lock serializes; one Event; other result says already approved |
| Authorised office change after opening review | Approval refuses stale reviewed facts; close and reopen review |
| Plan cancelled or moves past approval while dialog is open | No additional approval transition |
| Leave page, change operator or change filters during a slow response | Stale result discarded; no cross-identity approval |
| Keep review or credential entry open beyond refresh interval | Refresh preserves form/dialog; no auto-approval |
| Permission/network error | Visible queue/dialog message; existing operator login retained |
| More than 30 candidate Plans | Previous/Next work; count is explicitly current-page rows |
| Background refresh | New pending Plan appears within 30 seconds when idle; inactivity is not renewed |

Repeat approval once through **Kanban Logistics → enter DPL → Approve Plan** to
check the original path. Repeat existing replenishment Signal approval and a
Delivery Route Change review with their authorised native roles. TV and paired
mobile routes have no new mutation capability.

## Local verification and live record

Local verification: **377 Python tests passed**, **32 Node test entries passed**.
This includes 29 focused Dispatch Approval backend tests and 18 focused UI/page
tests, alongside existing dispatch, schema, supervisor and permission-bridge
regressions. No live ERP site or physical tablet was accessed for these checks.

Automated tests exercise the real adapter and shared transition with in-memory
Frappe/transaction doubles, role/Company/field denials, idempotent retry, stale
review, filtering and UI timing. The lock fixture is not MariaDB acceptance.

Required live checks: actual Frappe custom role metadata, Company/Employee restrictions,
two independent browser/DB transactions, tablet touch/camera/credential/PIN,
theme layout, audit persistence and original Logistics behavior.

- Deployed revision: pending owner deployment
- Tester/date: pending
- Native supervisor path: pending
- Mirrored terminal path and direct-ERP denial: pending
- Concurrent approval and audit: pending
- Tablet and safe refresh/user switch: pending
- Existing Signals/route-change/Logistics regression: pending

Production go-live remains subject to the separately recorded Package L1
same-Company Transfer Kanban gate in `TEST_PACKAGE_L1_TRANSFER_KANBAN.md`.
