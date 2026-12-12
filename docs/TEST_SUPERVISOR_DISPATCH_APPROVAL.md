# Supervisor Dispatch Approval — setup and acceptance

Initial adapter: 11 December 2026, committed in `2c4fdca`.
Native permission coexistence: 12 December 2026, base `817b925`; pending owner commit/deployment.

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

A current matching mirror retains all its Read, field and private-executor gates,
even when the ERP login has broader native permissions. Its failure is not
retried through native access. Where no current mirror matches, an independently
authorised native ERP login can use its native Read on the exact Plan and Company,
including with the Company bridge enabled. A mirror-only terminal still needs
an enabled bridge and valid scoped role; it cannot borrow the executor's rights.

## Native ERP supervisor alongside an enabled bridge

1. Use an ERP login already authorised to read the exact Dispatch Plan and Company.
   Do not add or remove ERP roles merely to run the test. Native User Permissions
   and linked Employee restrictions remain applicable.
2. Identify a valid active Kanban Supervisor with **Can Override** and the Plan's
   dispatch responsibility, or authorised View All. The ERP login alone is not a
   supervisor/operator identity.
3. Keep the Company's bridge and **Enable Supervisor Dispatch Approval Bridge** on
   for mirror-only staff. This native supervisor needs no new mirror row. Existing
   mirror rows for other Companies/responsibilities do not match this Plan.
4. Select **Dispatch Approval**, **Priority = All**, find the test Plan and Refresh.
   Expect its card/review to show **Native ERP User**, then approve it and check the
   existing Plan/Event audit. The fixed flow posts no stock or ERP document.
5. Recheck the reported `DPL-2026-00034` after deployment if it is still **Awaiting
   Approval**. If it has already progressed, use a new disposable pending Plan.
6. In an authorised test setup, deny the native login Read on that exact Plan or
   Company after opening the dialog. The next approval must fail with no Plan
   transition; the private executor's rights must not satisfy this native check.
7. Separately test a native login whose operator also has a current matching mirror.
   Expect **Mirrored ERP Roles** and denial when that mirror's field/Read/executor
   ceiling fails, even though native rights are broader.

Rights are selected per request. Removing/expiring a mirror does not grant native
rights: only an ERP login independently passing the current native checks can use
that path. Native authority cannot be selected from a private worker, paired-mobile
execution context or another permission bridge actor.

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
| Mirror-only operator's role expires, is removed, disabled or no longer matches scope | Next server request denied, including an open review; no native rights are granted |
| Private executor loses Read, is disabled or becomes a Website User | Review/approval denied |
| Parent or child review field Read is restricted | Restricted data not returned; review/approval denied |
| Enabled bridge, no matching mirror, independently authorised native ERP login | List/review/approval work as Native ERP User; supervisor and Company scope still apply |
| Matching mirror fails while ERP login has broader native rights | Denied by the mirror; no native retry |
| Native exact Plan or Company Read revoked after review | Next approval denied; no executor rights borrowed |
| Native user lacks Override, Plan responsibility or active Employee identity | List/direct review/approval denied |
| Private worker, mobile actor, another bridge actor or mismatched HTTP login | Cannot select native authority |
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

Native coexistence verification (12 December 2026): **198 Python tests passed**
across Dispatch Approval, Driver bridge, permission bridge, supervisor approval
and workforce Action Centre coverage. This includes **40 focused Dispatch
Approval tests**. **52 UI checks passed**: Dispatch Approval 19, Driver bridge
15, permission bridge 9 and supervisor route changes 9. Coverage includes native
list/review/approval and retry, exact Plan/Company native denial and revocation,
HTTP identity binding, supervisor/Company/responsibility checks, field ceilings,
matching-mirror precedence and no retry after a mirror/executor denial.

Initial adapter verification (11 December 2026): **377 Python tests passed**,
**32 Node test entries passed**, including the original 29 Dispatch Approval and
18 UI/page tests with dispatch/schema/supervisor/permission-bridge regressions.
No live ERP site or physical tablet was accessed for these offline checks.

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
