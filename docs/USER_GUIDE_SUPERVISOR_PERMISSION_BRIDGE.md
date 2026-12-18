# Supervisor Panel permission bridge

Working basis: `acf7793` plus this uncommitted fix. No deployment or production
acceptance is implied. The owner commits, pushes and deploys under AGENTS.md.

## Confirmed cause

`cfg_kanban.api.supervisor.get_action_centre` previously returned empty operational
queues to every ERP login without a direct Manufacturing Manager, Purchase Manager,
Stock Manager or System Manager role. `approve_signal` and `cancel_signal` checked
those same native role names again. Mirrored roles were not consulted. A custom
Kanban Stock Manager role with an equivalent permission matrix could not pass.

All four native manager checks share that defect. Adding a role name to the set
would still miss Company, date, Employee and scope validation, and would not route
ERP writes through the private execution user. This fix adds the dedicated adapter.
It does not add roles or Employee User Permissions to browser users.

## Setup

1. Deploy the reviewed revision and run the normal migration, app build, cache
   clear and restart. Reload the Supervisor page on each terminal.
2. As built-in Administrator or a native System Manager, open **CFG Kanban → Setup
   & Permissions → Kanban Permission Bridge** for the operating Company.
3. Keep **Enabled** and the existing **Private ERP Execution User** configured.
   Enable **Enable Supervisor Panel Bridge** (`allow_supervisor_panel`). It defaults
   off; configure each Company independently. Driver Route and Dispatch Approval
   retain their separate switches. No switch changes another workflow's authority.
4. The execution user must be an enabled, dedicated System User, separate from
   Administrator, Guest and the terminal. Give it the native document permissions
   required by the intended ERP actions and its permitted Companies. It can use a
   custom job role matrix; its role need not literally be called Stock Manager.
   HTTP/browser/API authentication remains blocked for this execution identity.
5. Open the employee's **CFG Kanban Operator Profile**. Set **Active**, an active
   Employee, **Kanban Role = Supervisor**, and **Can Override** for signal decisions.
   **Can Verify Tasks** supports verification visibility and the existing task APIs;
   it does not authorize signal approval by itself.
6. In **Kanban-only ERP Role Assignments / Mirrored ERP Roles** (`erp_bridge_roles`),
   select the intended ERP Role or custom copied job Role. Set its exact Company,
   current effective dates and applicable operation/workstation/responsibility scope.
   Use another line for another Company. Disabled/expired/unmatched roles are ignored.
7. Keep operator responsibility, allowed operation/workstation and terminal Company
   restrictions appropriate. Master-wide signals have no implicit Operation or
   Workstation identity; a restricted profile cannot approve that broader scope.
   Service Task assignment and verification rules are evaluated independently.
8. Sign in to ERPNext as the ordinary **Kanban Terminal** user. Open
   `/app/kanban-supervisor`, select **Identify Supervisor**, and scan the employee QR
   (PIN if configured). Existing operator sessions from other Kanban panels also work.
   The page shows the Employee and **Mirror** when using this adapter.

## Permission matrix used by the adapter

Names do not grant authority: Stock Manager, Manufacturing Manager, Purchase Manager,
System Manager and custom copies all use their current effective DocType matrix.
A copied role does not copy other roles assigned to a native ERP user. If the native
account had several roles, reproduce the required combined matrix intentionally.

| Operation | Required mirrored rights and additional controls |
| --- | --- |
| Company | Read on the exact Company, terminal Company User Permissions and executor native Read |
| Signal queue | Read on displayed Signal fields and its Master; related Item/Cycle details are separately checked |
| Approve / cancel initial Signal | Supervisor + Can Override; Signal Read; Master Read/Write; Cycle Read/Write; matching Company/scope; reason for cancellation |
| ERP result | Required Work Order, MR, PO, Stock Entry or other workflow target Create/Write/Submit/Cancel/Delete/Read rights, according to the existing action and policy |
| Service verification queue | Task Read for approved fields, current Employee visibility, Company, responsibility and workstation; existing task verification flags and self-verification rules still decide the action |
| Process / QC verification queue | Process Task Read, Master Read, operation/workstation/responsibility and resource-specific QC access |
| Action recovery / exceptions | Approved summary Read plus a resolvable authorised Kanban source; unrelated or unresolved sources are omitted |
| Route changes | Request + Trip + Company Read; existing Supervisor View All, Override, Complete and Driver Route Bridge configuration; decisions still use the existing Driver Route action adapter |
| Generic forms, setup and controlled production cancellation | Existing native ERP permissions. Mirror summaries do not grant direct form or configuration access. |

Internal **CFG ERP Command** audit/dispatch rows are also Read-only in the installed
manager matrices. The adapter creates only system-marked command types bound to the
exact Signal/Cycle and permitted decision. The existing initial Transfer release may
create its exact Read-only Movement Manifest projection. Neither exception grants
browser CRUD or skips the actual ERP target Create/Write/Submit/Cancel checks.

Stock Manager's installed Signal matrix is Read-only. The native signal workflow
already uses Master/Cycle management authority for decisions. The adapter preserves
that behavior instead of fabricating a broad Signal Write grant. It also applies
field permission levels and executor rights. Giving an executor wider rights cannot
rescue a missing mirrored permission, and a mirror cannot rescue missing native
rights on the executor.

## Execution and audit

Signal decisions are fixed **Approve Signal** / **Cancel Signal** requests. The browser
never changes its ERP identity. A system-controlled **CFG Kanban Supervisor Bridge Job**
(`KSB-…`) saves Company, exact Signal, Employee, profile, original operator session,
terminal, executor, requested role/scope snapshots, request hash and authorization hash. No raw operator token is stored.
The short worker revalidates the original active session, role dates, Company and scope
before using the unchanged approval/cancellation workflows. A synthetic private action
credential cannot be reused for another Signal or action and is never sent to a browser.

Both the mirror matrix and native executor permissions constrain every ERP posting.
The extra hooks only deny authority inside this private worker. Outside it they return
no permission grant and leave native ERPNext forms, lists, reports and REST unchanged.
The ERP/Kanban workflows retain their gates, purchase ceilings, stock, QC, recovery and
idempotency controls. Audit records name the real Employee and terminal separately
from the ERP execution identity.

The browser retains the same request identifier after an unknown response and polls
its existing Job. It does not automatically submit another action. Switching employee,
leaving the page, background refresh or a timeout cannot turn a pending result into a
success or erase the operator login. A confirmed denied/failed Job is shown with its
KSB reference. An Administrator can inspect **Setup & Permissions → Supervisor Bridge
Jobs (Administrator Diagnostics)**. Private tracebacks are not returned to terminals.

## Acceptance guide

Use a safe test Company and test replenishment; approval may create ERP documents.
Record terminal, Employee, mirrored role, Company, Signal/Cycle, KSB and ERP references.

1. Give terminal `stock@…` only Kanban Terminal and permitted Companies. Leave direct
   Stock Manager / Manufacturing Manager / Purchase Manager / System Manager absent.
2. Give active Supervisor Sara the current Company-scoped copied **Kanban Stock
   Manager** matrix. Configure the private executor and enable this adapter.
3. Scan Sara in Supervisor Centre. Confirm eligible Signal rows, Employee identity,
   Mirror indication and role-appropriate buttons. Check the same native Signal/Item
   form or REST endpoint still denies the terminal if it has no native permission.
4. Approve a test transfer/withdrawal signal supported by the matrix. Confirm one Job,
   one controlled release, correct Company and real Employee audit. Retry/double tap
   the same request and verify no duplicate ERP/Kanban chain.
5. Repeat with the appropriate Manufacturing Manager, Purchase Manager and System
   Manager matrices, and with custom role names. Verify each role's actual document
   rights, including purchase automation ceilings and Work Order/PO permissions.
6. Remove Master Write, Cycle Write or the required ERP target permission. Approval
   must fail without an unauthorized document or partial state change surviving the
   failed transaction. A broader executor must not bypass the mirror denial.
7. Queue a request, then remove/expire its role, disable the profile, switch/expire the
   original session or change its Company scope before worker execution. It must be
   denied. Another employee/browser must not retrieve that Job's result.
8. Verify Company B, scoped operations/workstations and responsibility restrictions
   on listing, direct approval and cancellation APIs, not only visible buttons.
9. Check Service/Process verification visibility against authoritative tasks. Keep
   assigned-team, independent verifier, QC, resource and self-verification rules intact.
10. Review a pending or older route request. Confirm the exact summary can open without
    native Request Read on the terminal and that existing Driver Route checks decide
    every permitted route action.
11. Test lost acknowledgements, slow/failed short workers, reload, employee switching,
    an open modal and native manager login. Pending requests must remain explicit;
    no permission failure may clear the shared operator session.

Offline regression uses the real adapter, queue builders, approval API and ERP gateway
with DB/ERP substitutes. Cancellation side effects are simulated; existing native
reversal tests remain required. Live Frappe/MariaDB, concurrent workers, native ERP
controllers and kiosk/device acceptance remain pending. Before recommending production
mode, complete the still-open Package L1 gate in `TEST_PACKAGE_L1_TRANSFER_KANBAN.md`.

## Audit boundaries and remaining native manager checks

- Fixed here: main Supervisor Centre's four-role barrier, initial Signal approve/cancel,
  exact route-request summary, safe panel links, failure messages and request identity.
- Reused: Employee-based Service/Process verification, QC, Driver Route decisions,
  Dispatch Approval's separate native/mirror adapter and existing DocType Action bridge.
- Intentionally native: Bridge/Role/User setup, Card activation-policy configuration,
  bulk label/maintenance tools, unrestricted workforce reports, production cancellation
  and other manager tools without an approved operational adapter. Mirroring System
  Manager never grants system administration or arbitrary ERP method execution.
- This is not a global virtual-role injection. Further manager-only operational tools
  require their own exact source, Company, action and ERP posting adapter.
