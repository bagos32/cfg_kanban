# CFG Kanban Take & Return Card

## Handover to the main development chat

Implement a configurable **Take & Return Card** for reusable items such as keys, radios, tools, and driver equipment. Give each individually tracked item a permanent QR. Each confirmed checkout opens a separate loan with a named holder, and each confirmed return releases the item for the next loan. The floor operator should be able to scan the same label to see the status and take the appropriate action. The first pilot is a store key issued and received at an office.

Read the repository's `AGENTS.md`, inspect the current worktree and in-progress work, and implement the packages below in order. Use [the acceptance guide](TEST_TAKE_AND_RETURN_CARD.md) to validate each package before reporting it ready for site testing. Follow the existing manual Git and deployment workflow. Preserve unrelated edits and use the working checkout's current interfaces where they differ from this reference.

## Card types and fields

Make **Card Type** an explicit setup choice based on the work being done. Show the configured type on the print label and the exact active workflow type on the scan result, list views, and transaction history. Due time, review dates, and expected return dates belong to the relevant card type's policy. All individually tracked workflows share the same item identity, availability, and custody history.

| Card type | Example | Type-specific fields | Operator flow |
| --- | --- | --- | --- |
| **Shared Item Loan** | Borrow a store key or pool radio. | Home return point, borrower eligibility, return confirmation rule, optional default due policy. | **Take** and **Return**. Show **On Loan** and flag overdue when a configured deadline passes. |
| **Shift Handover** | Outgoing driver passes a vehicle key or scanner to the next driver. | Current holder, incoming employee, optional shift, vehicle or station reference, condition or handover note. | **Propose Handover**, then **Accept Handover** by the recipient. Keep the current holder accountable until acceptance. |
| **Kit Loan** | Borrow a toolbox containing a meter, charger, and accessories. | Kit contents, counts, optional serialized components, issue or return checklist, missing or damaged items. | **Check Out Kit**, then **Check and Return Kit**. Put incomplete or damaged kits on hold when required. |
| **Repair or Calibration** | Send a weighing scale to an external provider. | Service reason, provider, internal accountable employee, external reference, expected return, inspection or clearance outcome. | **Send Out**, **Receive Back**, and **Clear for Use** where verification is required. |
| **Employee Assignment** | Issue a company phone or scanner to an employee. | Named assignee, issuer, issue condition, review date, optional planned return, hand-in condition. | **Issue**, **Accept Assignment**, and **Request Return**. Use **Review Due** for the review date and **Return Overdue** for a missed planned return. |
| **Reservation** | Reserve a trolley before the next shift starts. | Item, requester, reserved for, pickup window, expiry, release reason. | **Reserve**, **Confirm Pickup**, or **Release Reservation**. Confirmed pickup opens the configured custody workflow. |
| **Customer Returnables** | Leave crates at a delivery site and collect some on a later trip. | Company, customer site, item and UOM, quantity left or collected, trip/stop and applicable ERPNext references. | **Leave Returnables** and **Collect Returnables**. Show the site's outstanding quantity. |

Use registered type definitions in code with typed fields, allowed actions, and server-side validation. Show the fields needed by the current type and action. Validate required fields in both setup and transactional actions. Reject attempts to supply fields that would change another type's state or bypass its checks. Add new types by extending the registry and acceptance matrix. Keep unsupported types out of selectable setup options until their package ships.

Keep one permanent identity per physical item. Teams may configure a primary card type plus explicitly enabled linked workflows where appropriate. For example, a Reservation points to the same trolley as its Shared Item Loan and checks the same availability. A repair request links to the same scale and only puts it out of service after an authorized hand-in or custody transition. On a scan with active custody, show the current action first. If an available item has several permitted actions, show the authorized choices and require explicit confirmation.

Store the type and relevant policy on each transaction and identify the workflow on each event. Block primary type changes and removal of an in-use linked workflow during open custody, reservation, or pending issue. Future policy defaults can change while existing transactions retain their snapshots. After resolution, authorized administrators can change the primary type while keeping the same QR and past records. Reprint the human-readable label if its configured type changes.

## Scope and delivery sequence

| Package | Deliverable | Example |
| --- | --- | --- |
| 1. Office key pilot | **Shared Item Loan**, printable identity, checkout, self-service or custodian-confirmed return, overdue and open-loan views, and controlled exceptions. Start in the existing Service Panel on a shared terminal. | Key issued to an employee and physically received by the office. |
| 2. Handover and mobile | **Shift Handover** with recipient confirmation, plus scoped access in paired mobile My Tasks. Add optional condition or photo capture where justified. | One shift hands a key or radio to the next. A paired employee can see their outstanding loans. |
| 3. Other individually tracked items | **Employee Assignment**, **Kit Loan**, **Repair or Calibration**, and **Reservation**. Validate and release each type in its own slice. | A phone stays assigned to an employee. A scale sent out for calibration is held until inspection. |
| 4. Customer returnables | **Customer Returnables** supports quantity balances for identical crates or baskets by customer site, tied to relevant Driver Route and ERPNext references. Design and validate the company and stock reconciliation rules before posting. | Leave 12 crates today and collect 7 on the next trip. |

Build Package 1 first. Keep the later packages in scope for the handover so their requirements inform identifiers and history, and review the visible Package 1 workflow with the office before implementing later packages. Push notifications, stock receiving, and offline posting are outside this work. Existing Driver Route, Service Tasks, production, logistics, and mobile permissions must continue to work.

## Package 1 operator workflow

### A. Set up the item once

1. An authorized administrator configures `KEY-007` as **Shared Item Loan** with company, display label, home return point, permitted borrowers, named custodian or eligible custodian group, and due policy. For the pilot use a fixed duration, such as 60 minutes. End-of-shift defaults can reuse an existing reliable shift source when available.
2. Select **Custodian Confirmation** or **Self-service Return**. Allow a configured home location scan for self-service if a suitable location identity already exists. For the pilot, use custodian confirmation at the office.
3. Print a permanent item identity QR plus readable reference `KEY-007`. The identity must use a dedicated, collision-safe namespace and must reveal no private record information to an unauthenticated scan. Reprinting the same item identifier preserves continuity. Restrict replacement of compromised labels to authorized staff and audit it. For sensitive keys use a neutral physical label that does not identify the door it opens.

### B. Take the item

1. The employee signs in on the Service Panel and scans the object. The card shows the item, home point, **Available**, and **Take**.
2. The signed-in employee is the default borrower. If a custodian issues on someone else's behalf, require selection of one eligible employee and show that employee before confirmation. Record the issuer and borrower separately.
3. On **Take**, the server checks current permissions and availability and opens one loan. The card shows **On Loan**, the holder and due time as permitted. Scanning by itself only looks up the item.
4. **My Open Loans** shows the signed-in employee's loans, overdue first, then earliest due, with undated loans after dated ones. Repeat scans, reloads, and panel switches must recover the current server state.

### C. Return the item

- **Custodian Confirmation.** The custodian receives the physical item, scans it, checks the visible loan and selects **Confirm Return**. If the borrower leaves it at the office first, an optional **Report Returned** action can mark **Awaiting Return Confirmation**. The loan and holder remain accountable until receipt is confirmed. The custodian may confirm in one step without requiring a prior borrower report.
- **Self-service Return.** The current borrower scans the object, scans the configured location if required, and confirms physical return. The server verifies the return policy and the exact loan. A location scan identifies the return point. The borrower confirmation records the physical return.
- Successful return closes that exact loan, records who returned or accepted it where known, and releases the item. Return confirmation replays must never close a later loan for the same item. In the office flow, distinguish the named borrower or recorded hand-in employee from the custodian who accepted the return. Record an unknown hand-in actor honestly when appropriate.

### D. Exceptions and supervision

- Show **Open Loans**, **Overdue**, **Awaiting Return Confirmation**, and **Unavailable** to authorized custodians and supervisors, with company and return point filters. Show item, holder where authorized, checkout time, due time, state, and latest action. Calculate overdue from the due timestamp and outstanding state, including pending returns. Undated loans stay outside the overdue list.
- **Lost/Missing**, **Damaged**, and **Supervisor Correction** require scoped authority, a reason, and audit history. Marking lost or damaged prevents checkout. Give recovery an explicit **Found / Return to Service** path that records physical verification and preserves loan history. Define whether a found item still has its original loan open before closing it or releasing the item.
- An unconfirmed checkout can be dismissed. A confirmed loan requires confirmed return or controlled exception handling. Avoid generic Cancel or Delete as a substitute for physical accountability. Block silent retirement or deletion of an item with an open loan and keep historical item labels and events available to authorized readers.

## Records and transition rules

Use the final DocType and field names that fit current repository conventions. The following are proposed responsibilities.

| Record | Required information |
| --- | --- |
| Reusable card or item | Stable identity, readable reference, configured card type and any authorized linked workflows, owning company, home return point, active flag, borrower/custodian scope, and optional typed ERPNext Asset reference. |
| Custody transaction | Exact item and company, active card type, recipient, current holder, issuing operator, timestamps, current state, type-specific field values and policy snapshot, and return point or recipient where applicable. |
| Custody events | Exact item and transaction, workflow type, actor employee and authorized account/session reference where applicable, authoritative timestamp, action, previous and new holder/state, reason and optional evidence IDs. |

Separate the item availability shown to operators from custody history. Common states include Available, On Loan, Awaiting Return Confirmation, and Unavailable. Use workflow-specific states where needed, such as Awaiting Assignment Acceptance, Assigned, Sent Out, or Awaiting Inspection. The corresponding custody record stays open through an unconfirmed return or handover. Overdue and Review Due are indicators alongside the custody state. A blocked asset can retain an accountable open record, or the supervisor can resolve it under an explicit audited disposition while keeping the asset blocked.

- Use the current company, active operator profile, and item scope for every read and mutation. Snapshot the chosen return and due policies on checkout so settings edits do not change active loans silently. Current user and company access still controls who may act. Provide scoped custodian reassignment or supervisor recovery if the original custodian is unavailable.
- Serialize state changes on an authoritative per-item record. Enforce one active custody holder per item across all entry points. An unaccepted issue blocks competing custody, and a linked reservation must enforce its pickup window against the same availability. Use unique stable scan identities and restrict direct edits so alternate channels cannot bypass state transitions. Atomically persist the state, reference, and event.
- Carry the exact item, expected loan or availability version, action, and stable request identifier into confirmation. Reject stale confirmations after intervening activity. For a lost response or browser retry, replay the same action result without applying it again. Do not store raw tokens, QR scan secrets, or session credentials in the audit trail.
- Store server timestamps and display them in the site's timezone. Confirmations should clearly state the action, employee or recipient, and resulting status. Use explicit, readable messages for an existing loan, disabled item, invalid identity, wrong return point, insufficient access, or stale view. Reload the card after conflicts.
- Keep checkout/return records in Kanban. An optional ERPNext Asset link is for reference. The pilot does not generate Stock Entries, Material Issues, Purchase Receipts, Sales Invoices, or ERPNext asset accounting entries. Follow [the platform integration boundary](PLATFORM_INTEGRATION_BOUNDARY.md).

## Authorization, scanner, and integration

| Actor | Allowed in their configured scope |
| --- | --- |
| Borrower or named assignee | See availability and own custody details, take an eligible shared item or kit, accept an assignment or handover addressed to them, initiate own return, and confirm a self-service return if the applicable type and policy permit. |
| Custodian | Issue to an eligible employee under the configured card type, receive physical returns, and see relevant holder details and open loans or assignments for assigned points. |
| Supervisor | See scoped custody history, resolve lost/damaged and mistaken records through audited actions, and receive where explicitly authorized. |
| Administrator | Maintain card policies and print/replace identities. Setup access alone must not grant floor custody actions. |

- Do not grant permissions merely because someone knows a QR value, can open a Service Panel, or can view a record in Desk. Limit holder names and contact details to authorized operational need. Use equivalent checks for detail, list, search, reports, and print endpoints.
- Add the scan path and a **Take & Return** entry in the Service Panel. Use the existing scan routing and focus conventions. Keep item, employee, location, and command identities distinct. For any scanner-based confirmation support the normal cancel and confirmation flows and restore scanner focus after completion, rejection, or dismissal. Preserve camera/touch access. If a future variant introduces a Production Kanban floor action, apply the repository's Production scanner-first command, label, Help, User Manual, and kiosk acceptance requirements.
- The present Service Panel scan resolver for reusable DocType Action Cards in `cfg_kanban/api/doctype_action_run.py` and `cfg_kanban/cfg_kanban/page/kanban_tasks/kanban_tasks.js` supplies the lookup-then-confirm UX pattern. Implement custody as a narrow business service with its own checks. Generic allowlisted DocType writes cannot substitute for the custody transition service.
- Check `cfg_kanban/services/operator_auth.py` and `cfg_kanban/services/events.py` for the existing operator and audit conventions. For Package 2 inspect `cfg_kanban/services/mobile_identity.py`, `cfg_kanban/services/mobile_access.py`, and the existing paired mobile view. Reuse revocable paired identity and intersect the existing My Tasks company/channel access with custody permissions. A paired phone may run scoped custody actions without a Desk session only through the authorized mobile API. No offline posting, generic RPC delegation, or unscoped native DocType access.
- If evidence is enabled, keep it optional on routine key loans by default. Capture photos where condition handover warrants them. Optional voice may be considered for exception explanations once ownership and validation are approved. Use a registered media class scoped to the exact loan/action and follow [Shared Media Storage](SHARED_MEDIA_STORAGE.md), including private S3, authorized views, and media IDs without persisted signed URLs. If audio is added, align with existing server-side duration and format validation. A missing or disabled media service must not prevent an item whose policy requires no evidence from being returned.

## Later package behavior

**Shift Handover.** The current holder nominates a scoped recipient. The recipient signs in, verifies the item and accepts that exact request. Until acceptance, the current holder remains accountable. On acceptance update the holder and append one event on the same open custody record, preserving the original issue time, the applicable deadline, and history. Cancel, expiry, rejection, and competing requests must have explicit results. The completion of a trip or shift cannot accept a handover.

**Employee Assignment.** The issuer selects the employee, review date and any planned return date. An open issue awaiting acceptance blocks another issue or loan. The recipient signs in, scans and accepts the exact assignment. A rejected or expired issue returns the item to Available only after the issuer verifies it is physically back or never handed out. Record review and date changes with actor and reason, and retain the original issue record. When an employee leaves or changes roles, expose the open assignment for custodian follow-up and controlled return or reassignment. Show **My Assigned Items** and a supervisor **Active Assignments** view for this workflow.

**Kit Loan.** A kit may have one QR and a frozen checklist per loan. Independently issued or serialized pieces need individual identities, with availability enforced for both the kit and the piece. Missing parts or damage can route the kit to inspection or hold.

**Repair or Calibration.** Record an internal accountable employee, provider, handoff date, work reference and expected return. An inspection-required return remains unavailable until a scoped verifier clears it.

**Reservation.** A reservation has a window and owner. Check exclusive pickup windows and custody conflicts for the same item. Reservations expire or release explicitly. At confirmed pickup, fulfil the reservation and open the permitted custody transaction atomically.

**Customer returnables.** Keep this a quantity-based profile in the same operational family, backed by a quantity ledger rather than individual open loans for interchangeable units. Identify company, customer site, item and stock UOM. Link the exact Trip and stop, delivery or collection document where relevant, and actor. Separate balances by site and company. Define when a delivery, collection, and driver-to-warehouse receipt count as confirmed and who can do each. Allow partial collections, disallow collecting above the outstanding quantity unless a controlled reconciliation explains it, and handle document cancellations and duplicates without editing the original history. Keep reusable assets already represented by existing handling-unit/container logic linked to that identity rather than creating duplicates. If ERPNext tracks the crates as stock, reconcile or derive confirmed stock quantities from the designated native transaction and link its exact rows. Kanban provides site accountability and must not create a competing ERP stock balance. Review the design against `cfg_kanban/services/driver_routes.py` and the existing exact trip/stop context. The customer-reject handover in `cfg_kanban/services/return_custody.py` is a reference for scoped transport handovers. Continue to use it for existing customer return cases.

## Delivery checklist for the coding chat

1. Confirm the existing permission, scan, workspace, settings, and mobile integration points and report any scope conflict before implementing the affected part.
2. Deliver Package 1 through its normal entry points, including setup and print, shared Service Panel actions, current-loan and overdue views, and controlled recovery. Keep initial configuration opt-in.
3. Add regression coverage for concurrency, request replay, stale actions, authorization and exact loan linkage. Verify normal keyboard-wedge and camera/touch workflows and verify existing Service Panel scans continue to route correctly.
4. Update the User Manual and complete the relevant [acceptance cases](TEST_TAKE_AND_RETURN_CARD.md). Record tests run, confirmed results, live checks still outstanding, and proposed deploy revision. Site acceptance remains a separate step.
5. For later packages, extend the same test guide and recheck earlier scenarios. Before any broader CFG Kanban go-live recommendation, follow the repository's separate Package L1 acceptance gate.
