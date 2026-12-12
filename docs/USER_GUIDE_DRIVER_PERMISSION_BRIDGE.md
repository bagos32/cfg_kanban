# Driver Route permission bridge

This is an opt-in Company adapter for the **Driver Route** page. It uses existing
ERPNext Role definitions and separate Employee Operator Profile assignments. It
does not grant those Roles or individual Employee User Permissions to the logged-in
ERP User. Office forms, reports, REST and normal ERP printview keep native rights.

## Delivery Note Posting Time and route Sales Team defaults

On **Driver Route → Driver route action → Confirm document details**, missing required
Delivery Note **Posting Time** (`posting_time`) defaults to the current site time when
the details form opens. An empty required **Sales Team** (`sales_team`) receives the
saved Trip's `driver`, followed by distinct `assistant_drivers.employee` rows. The
signed-in assistant is not substituted for the assigned lead.

Suggested `allocated_percentage`: driver only **100%**; driver/one assistant **55/45**;
driver/two assistants **40/30/30**. With more assistants, each receives `90 / crew_count`
and the driver receives 10 percentage points extra. Rounding is distributed in saved
crew order to total exactly 100%. Time, Sales Persons and shares remain editable;
the existing gateway still validates mandatory data and a 100% total. Confirmation is
explicit. An unknown request retry retains its original entered values and token.

One-time office setup: in ERPNext **Sales Person**, create/use an enabled, non-group
record and set its **Employee** (`employee`) to the route driver's Employee. Do the
same for each assistant. Defaults use this exact relationship, not matching names or
ERP User accounts. Native selection needs current Sales Person Read or Select. In
the Driver bridge, the selected mirror and private executor must also permit that
selection, with field/Company restrictions applied. No direct terminal Role or
general Sales Person listing is granted by the default helper.

If a mapping is missing, ambiguous, disabled, a group or not selectable, its row stays
blank with its suggested percentage and a visible setup/access warning. The driver
is the first row; assistants follow the Trip's order. Link the correct Employee or
complete the blank row through the existing permitted manual selection. Already
populated Sales Team rows and existing ERP drafts are retained. These are suggestions
for the missing Driver Route fields, not a rewrite of saved deliveries, customer
defaults, optional ERP fields, invoices or shared Logistics requirements.

Prepared-order delivery, Open Route sales, resumed deliveries and the paired mobile
Driver Route use the same authorised action-context defaults. Refreshing unsubmitted
details obtains a new current time; retrying an uncertain submission does not.

## Automatic customer documents: audit and visible recovery

The reported `KTRIP-2026-00008` / `MAT-DN-24482` had all three saved tasks Pending.
`DBJ-00089` / `DBJ-00090` failed while appending **Customer Stop Document Prepared**;
the later Invoice print failed because its prerequisite Draft was not retained.
The authorised stop-document service now appends its own attributed audit without
requiring generic **CFG Kanban Event Create**. Invoice/print rights, native document
validation and transaction failure/rollback still apply. This does not grant an
operator permission to insert arbitrary Event records.

If preparation fails, automatic continuation pauses, names the failed task/source and
brings its error into view. The checklist retains that task's message. An uncertain
request requires **Retry original request** or **Check saved outcome**. After a
confirmed rejection is resolved, **Continue customer documents** retries the pending
step; its optional task selector can deliberately choose an independent task.
The runner no longer automatically advances past a failed invoice into invoice printing.
If delivery is recorded but the document panel cannot open while the route is busy,
stale or viewing another customer, a visible notice directs the operator back to
**Documents / Print / Invoice** for the completed customer.

After owner deployment, open KTRIP-2026-00008's completed Golden Choice stop and
**Documents / Print / Invoice → Continue customer documents**. Use the retained
`KSD-2026-00024`–`KSD-2026-00026` checklist. Do not delete/recreate those tasks, the DN
or old bridge Jobs. Existing source/command identities prevent repeat invoice/print
preparation. The automatic invoice remains **Draft**; each paper copy still uses
its reviewed Print handoff and operator confirmation.

## Native ERP users and mirrored users on the same Company

Enabling the Company bridge does not require every authorised native ERP user to
have a mirrored assignment. On a shared Driver Route browser request:

- A current mirrored role matching the Trip Company and **Customer Delivery**
  context selects the existing private bridge and its role/field ceilings.
- Without a matching mirror assignment, a validated operator may use the original
  native Driver Route workflow only when the actual ERP login can read both the
  exact Trip document and its Company. The remaining source/document/action
  checks then run as that ERP login. This is not a private-executor grant.
- Driver/assistant assignment, Company User Permissions and operator action flags
  remain enforced. A Supervisor can use the existing View All scope only when
  that profile actually enables it. A Supervisor title alone supplies no ERP
  permissions.
- A terminal without native Trip/Company Read still needs an appropriate mirrored
  role. Blank Employee audit filters and other native record denials are not
  bypassed through the native path.
- Once a matching mirror is selected, a denied mirror permission or failed worker
  is not retried with native rights. Existing job results and paired-mobile
  requests remain tied to their current mirrored authority and cannot switch to
  native execution after revocation. An unfinished bridge job on the same Trip
  also blocks a new native mutation until it is resolved; native read/review can
  remain available.

There is no new setup field, no automatic ERP Role/User Permission assignment,
and no change to Office Trip forms, reports or generic ERP APIs. Native and
mirrored Trips can coexist in the same assignment-filtered Driver Route list.

## Why Stop Cancelled By could block a driver

The old route reader checked native Trip permission under the terminal User. With
strict Employee User Permissions, an optional blank Employee attribution field
such as **Stop Cancelled By** could reject the entire Trip. HR Manager does not
necessarily supply Trip Read and cannot substitute for a matching User Permission.

The new route adapter checks the mirror roles, actual Employee assignment and
Company, then checks the private executor's native rights. Its Company-scoped
execution User should have Company restrictions, not per-Employee audit filters.
The Stop field, source audit values and global strict-permission setting are not
changed. Ordinary ERP Trip access therefore retains its existing behavior.

## Set up on the development site

1. Deploy with the normal migration, app asset build, cache clear and worker
   restart. Reopen Driver Route. The feature defaults **off**.
2. As an actual **System Manager**, create or choose an ERPNext Role, for example
   **Trip Route Operator**, in **Role**. Configure its rights in **Role Permission
   Manager**. The name has no special meaning in code. HR Manager can be selected,
   but it will work only if its actual DocType permissions cover the required work.
3. Create a separate private **System User**, assign the reviewed native execution
   Roles and Company restrictions, and register it in **CFG Kanban Permission
   Bridge**. Registered execution identities cannot log in through browser/API.
   Do not use a person's normal account and do not grant this account's roles to
   the driver. An existing private execution User can be reused if its native
   permissions cover this adapter.
4. Open the driver's **CFG Kanban Operator Profile → Kanban-only ERP Role
   Assignments → Mirrored ERP Roles**. Add the Role and required Company Scope.
   For two Companies, use separate Company rows and a Company Bridge record for
   each. Optional validity, Operation, Workstation and Responsibility scopes still
   apply. Driver Route uses **Customer Delivery** as its responsibility context.
5. Retain the Profile's existing **Customer Delivery**, applicable Dispatch
   responsibility and Start/Complete/Override settings. Mirrored ERP Roles do not
   replace those business authorities. Assign the Employee as lead or an Assistant
   on the Office Trip. A Role alone does not grant access to another driver's Trip.
6. Open the Company **CFG Kanban Permission Bridge**, enable it and select
   **Enable Driver Route Bridge**. The separate DocType Action switch does not
   enable Driver Route. Use **Check Mirrored Permissions** for individual target
   DocTypes; it now distinguishes Driver Route support from generic Action targets.
7. Sign in as the limited terminal ERP User, scan the operator credential, and
   open **Driver Route**. Test listing and opening first. Enable additional action
   rights only after those pass. Repeat the test with an assigned assistant.

### Responsibility names during setup

Driver Route supplies the exact responsibility context **Customer Delivery**.
In **Check Mirrored Permissions**, select **Customer Delivery**. On the Profile's
**Mirrored ERP Roles** row, select **Customer Delivery** as Responsibility Scope,
or leave that optional scope blank to cover the configured Company. A scope such
as **Logistic / Driver** is a different value; it does not match automatically.
Keep **Customer Delivery** in the Profile's **Responsible Roles** as well. Other
responsibilities can coexist and are not renamed or granted by this adapter.

### Configure the Role by operation

Child-table rights follow the parent DocType; do not make unrestricted child-table
APIs a substitute for the parent checks. This table is a permission starting point,
not an instruction to grant every permission to every driver.

| Work | Mirrored rights needed |
|---|---|
| Find/open Trip | Read on CFG Kanban Delivery Trip and Company |
| Customer/order/load details | Read on the actual linked Customer, Address, Customer Scan Point, Sales Order, Item, Warehouse, Dispatch Plan, Dispatch Allocation, Movement Manifest and submitted Stock Entry sources |
| Delivery progress | Read on Delivery Session, Delivery Allocation, Delivery Note, Delivery Proof, Route Sheet/Route Stop, relevant Handling Units, Delivery Outcomes and Return Cases |
| Start Route / complete a visit | Trip Write plus the existing Start/Complete authority and route readiness rules |
| Begin prepared delivery / lorry sale | Session Create, Plan Write, Allocation Create/Write as applicable; existing reservation/loading rules still apply |
| Confirm/scan delivery goods | Session and Delivery Allocation Write |
| Record proof | Proof Create/Write, Session Write and Plan Write as applicable; native DN/proof requirements remain mandatory |
| Create DN | Delivery Note Read/Create; Write/Submit when the configured native posting path requires them. Draft DN is not delivery success |
| Collect old return | Return Case Read/Create, Location/Item/Batch Read as used, and the existing return responsibility/custody workflow; this grants no QC credit/stock-receipt shortcut |
| Custody label | Return Custody Label Read/Create and Return Case Read |
| Driver Invoice | Sales Invoice Read/Create; Write/Submit only when the office policy permits and the Role authorises submission |
| Print | Read/Print on the selected source, Read on its Print Format/Profile, and Mobile Print Job Create/Write for segment tracking |
| Photo/signature uploads | Delivery Proof and Media Read/Create/Write as used by the existing proof API |
| Request route/stop change | Trip Write and Route Change Request Create |
| Supervisor decisions | Relevant Request/Plan/Outcome Write and the existing Supervisor, View All, Complete and Override gates. A role name does not grant supervisor authority |
| Add assistant | Trip Write; only the current lead can add an active eligible Employee |
| GPS / journey | Relevant Trip GPS / Journey Stop Write; ETA requires Journey ETA Create/Write and existing reviewed settings, budget and provider gates |

Fields at higher native permission levels must also be readable/writable by the
mirror Roles. A private executor with broader rights cannot supply a missing
mirror permission. Printing rejects a source containing populated higher-level
fields the mirrored Role cannot read. Print Formats remain trusted office-managed
ERP templates; review their data access before exposing them to operators.

### Printing blocked by field-level Read permissions

Read/Print at permission level 0 does not grant Read at higher field levels.
For example, the reported Delivery Note blocked on **Ignore Pricing Rule**
(`ignore_pricing_rule`, level 1), including when its saved value is unchecked.
The guard checks the source document before rendering and preparing a print job.

As Administrator, review the private Driver Bridge Job diagnostic. A field-level
print denial now names each restricted DocType/field and permission level there,
without recording its value. The Driver Route message identifies field-level
Read as the cause and retains the Job reference; it does not reveal the restricted
field definitions or contents.

If the office authorizes that Read scope, use **Role Permission Manager** to add a
rule for the exact source DocType, the existing mirrored driver Role and the
reported permission level. Grant **Read** only at that level; leave **Write**
disabled. Review all fields assigned
to the same level because a level grant covers them together. Keep the existing
level-0 Read/Print rules and ensure the private execution user has the reviewed
Role. Do not add the Role to the driver's ERPNext User.

Refresh Driver Route and reopen Documents after saving the rule. A denied Prepare
Print request has not prepared a new KMP job. Submit a fresh reviewed preparation
after correcting the permission; retain existing confirmed print history. A
previously prepared/uncertain job still requires its normal Resume/Read Back or
reasoned office recovery, and must not be replaced by clearing browser storage.

### Signed Delivery Note preview receives 403

A Driver Route operator can have bridge permission to prepare a signed Delivery Note while
their ERPNext login still lacks native Read access. The old browser signature-image GET used
native permissions, which could stop direct-print preview after preparation succeeded.

The direct-print preview now requests the signature through a dedicated bridge read for the
same active KMP job. Assignment, Company, job owner/status, DN source version, submitted proof,
closed delivery session and exact signature media/version are rechecked. The private execution
user and mirrored Role must have the required Delivery Note Read/Print and Company, Proof,
Delivery Session, Media and Mobile Print Job Read permissions. No ERP manager role or direct
DN permission needs to be added to the terminal User for this preview.

After deploying matching server/client code and restarting workers, fully reload Driver Route.
Open Documents and **Resume / Review** the existing Prepared/Awaiting Confirmation job. Check
the signature at the bottom, then continue the original segment/copy sequence. A failed preview
retains the job, its segment history and pending recovery; it never prepares a replacement or
automatically opens Label Bridge. Preview errors are brought into view while scanner focus is
restored. Confirmed/abandoned jobs require the existing reviewed reprint flow.

S3 continues to send the image directly to the browser, using the existing private media storage
and CORS setup. Ordinary ERPNext printing and its native signature endpoint retain their native
permissions. Console warnings for `.css.map` source-map files are debugging-resource warnings;
the receipt stylesheet is loaded separately, and the sandbox CSP is not relaxed for source maps.

### Document list, colours and required reasons

**Available documents** reflects the same currently authorized documents and
numbering as the Document selector. It includes linked custody labels and stock
tags, alongside notes, invoices and the Trip stock list. Tap a row to select it;
selection alone prepares no print. Refresh Documents to discover newly created
sources or remove entries that are no longer available. The **Customer document
checklist** still shows the configured automatic tasks and their recorded status;
an available custody label does not become an extra automatic print task.

| Control | Colour / behavior |
| --- | --- |
| Print copy / Open Label Bridge | Green; explicitly opens the prepared copy |
| Copy printed / Confirm This Part Printed | Blue; use after checking the paper |
| Outcome Unknown | Orange; preserves the uncertain outcome for recovery |
| Pair Browser before approval | Green |
| Re-pair Browser after approval | Existing style retained |

A required reprint/retry reason highlights the reason field and scanner-selection
line in dark orange. A missing reason shows the explanation beside the bottom
scanner controls and selects the reason for scanner input, without jumping to the
page header. Scan the reason directly, or use the displayed `CFG:SELECT:1–10`
input number, then enter it. Touch users can fill the same reason field. The
highlight clears when a nonblank reason is entered. Blank reasons are blocked
before sending a new request when the rule is known; the server still rechecks
printed-tag and uncertain-segment rules. Closing an unfinished job also needs a
reason. Existing pending requests retain Retry / Read Back recovery first.

Existing commands remain: `CFG:CMD:PRINT_SEND` prepares, `CFG:CMD:PRINT_OPEN` opens
the ready copy, `CFG:CMD:PRINT_CONFIRM` records checked paper, and
`CFG:CMD:PRINT_UNKNOWN` records an uncertain physical result. No copy is confirmed
by its colour, by browser pairing or merely by preparing a handoff.

### Preparing a segment stops at the audit step

The DBJ-00017 development diagnostic identified a denied Create on CFG Kanban
Event while recording a print segment. The checked print service now appends
that audit internally, retaining the actual terminal user, Employee, session,
original print job and outcome. Stock-tag print-count audits use the same
controlled append after their Print check. Native Event Create permission is
not needed; do not add a manager role or broad Event access to the driver.
Assignment, Company, source Read/Print, mirrored job Write, segment order and
reasoned retry checks remain in force. Audit failures still fail the action and
use the existing transactional rollback/reconciliation.

After deploying matching code and assets and restarting workers:

1. Reload Driver Route, open Documents and resume the original unfinished KMP
   job. Keep the existing job and its history; do not clear browser storage.
2. Review the receipt. Tap **Prepare This Segment for Handoff**. After a successful
   response and signing, the screen says **Handoff ready** and scrolls the Print
   link into view. This step has not sent paper to the printer.
3. Tap **Print** to open Label Bridge. Check the paper, then confirm this segment.
   Separate recipient/office copies still need separate handoffs.
4. A failed browser follow-up now shows its error and original job while retaining
   the recorded action. Check paper before any retry. A previously attempted
   segment needs the existing reasoned retry; use **Retry original request** or
   **Read back result** for an unresolved request.
5. If the bridge still denies the action, retain the new DBJ number and let the
   office inspect its private diagnostic. A `.css.map` CSP warning is unrelated
   to Event creation and needs no relaxation of the print sandbox.

## Driver behavior

- The trip list includes assigned lead/assistant work, filtered by the Role and
  Company **before** pagination. Existing scoped Supervisor viewing remains.
- Opening a Trip rechecks assignment and all required linked records. Customer
  names, tags, quantities, Company and lead/assistant display use the existing
  route projection; no generic ERP document browser is exposed.
- Actions run through a private worker. The existing selected stop, QR policy,
  reservations, quantity/refusal checks, submitted DN/proof feedback, native ERP
  controllers, invoice policy and lead/Supervisor rules remain authoritative.
- Wait for the recorded result. A duplicate action retains its original event
  identity and cannot create another native posting. Another unfinished Driver
  bridge action for the Trip blocks a fresh action until resolved.
- Permission/network failure retains operator login. Switching operator, hiding
  or leaving the page discards late private results. Removing/replacing a team
  member takes effect on the next server request, including old-result readback.
- Normal ERP document links and `/printview` still require native permission.
  The Driver **Direct Print** path uses the bridge. Browser pairing uses a short
  source-specific ticket while staying on the real ERP browser session; it does
  not pair the private execution User or expose its credentials.
- A GPS device retains its existing lease rules, including the permitted inactivity
  timeout behavior. Explicit logout, operator replacement, removed assignment,
  disabled Employee or revoked mirror authority still prevents continued use.
- An ETA child worker is tied to its originating Driver Bridge Job and rechecks
  current authority before/after provider work. Existing Google policy and budget
  controls remain unchanged; installing this adapter makes no paid Google call.

## Refresh and operator login

The ERPNext login and the shared Kanban operator credential are separate. Native
Logistics and Service Task panels must not read or synchronize that credential
while another Desk page is active. Their late responses cannot clear a newly
scanned operator or restart a hidden page's loading flow. A panel load permission
or network error clears affected work data and reports the access/read failure;
it does not delete the shared operator credential. Driver Route retains its
signed-in identity on a route-read denial, marks the view stale and blocks work.
Actual session expiry, profile deactivation and explicit operator switching keep
their existing sign-in requirements. No timeout or server permission is extended.

Leaflet maps retain their map instance and viewport during ordinary refresh.
When a map is destroyed, callbacks already queued by wheel zoom or zoom animation
cannot operate on its removed panes. This is an instance lifecycle safeguard;
it does not change Google route geometry, navigation or the installed Leaflet.

## Audit, storage and recovery

Routine reads and frequent GPS telemetry use short-lived Redis receipts/results (five minutes),
not one permanent SQL Job per background refresh. Stored request bodies are encrypted; results remain in the site’s private Redis cache until expiry. The interface polls the same
receipt; it never repeats a posting to fetch a result. Expired reads need an
explicit refresh. Presigned URLs and rendered HTML remain temporary.

Other mutations use **CFG Kanban Driver Bridge Job**. GPS keeps its existing device-sequence idempotency and native lease/audit rules. It records the original Employee,
operator-session record, terminal User, private executor, Company, operation,
request/role hashes, state/times and recovery attribution. Requests are encrypted
with the site's existing Frappe encryption key. Queue arguments contain only a Job
ID; no raw QR token, ERP cookie or private execution password is persisted or
queued. Keep the site encryption key protected and backed up through the normal
site procedure. Only native System Manager can inspect private Job diagnostics.

For an interrupted action:

1. Keep the existing pending request in Driver Route.
2. Use **Retry original request** or **Read back / Reconcile**; do not enter a new
   event identity to bypass the fence.
3. If a native receipt is Recorded, the existing result is returned without posting
   again. Successful reconciliation also settles the bound bridge Job.
4. If no receipt is recorded, keep the request pending and let an authorised
   Supervisor inspect the exact ERP/session outcome. Only the existing supervised
   void workflow with a reason may explicitly void an unrecorded request. Never
   treat an uncertain DN/stock result as a new delivery.
5. Correct denied permissions/source data, refresh and continue the same eligible
   native workflow. A submitted DN, proof or movement is never replaced merely
   because the browser lost its response.

The adapter covers the fixed Driver page API surface, not arbitrary method calls.
Custom integrations should use `cfg_kanban.api.driver_bridge.dispatch` and poll
`cfg_kanban.api.driver_bridge.result`, preserving the original action event token.
Normal legacy ERP APIs retain their native permissions.

## Acceptance

See [TEST_DRIVER_PERMISSION_BRIDGE.md](TEST_DRIVER_PERMISSION_BRIDGE.md). Local
fixtures are development verification, not native ERPNext, concurrency, device,
S3, printer or Google acceptance. Do not remove production roles that other
unconverted Kanban panels still require.


### Shared operator login and refresh errors

Kanban pages in the same browser profile and site share one operator login.
A refused document read must show an access error and clear protected work while
retaining a valid login. It must not force the driver to scan again. The affected
panels now confirm suspected session expiry through a separate authenticated
server check before automatic sign-out. That check does not extend the idle
timeout or give any native/bridge document permissions. An unavailable check
keeps the credential, with work still blocked until access is confirmed.

Actual expiry, inactive profiles, wrong-terminal sessions, ended/switched
sessions and explicit logout still require identification. A recent confirmed
end reason can be shown on Driver Route when another panel ends the login.
The informational browser note contains only a status code, panel name and time;
it contains no credential or customer information and grants no access.
Unknown follow-on/delivery/print submissions retain their original requests for
controlled retry/read-back.

After deploying this correction, build the app and reload every existing page
or window of the same site once. Old pages can keep their previous refresh
handlers in memory. Sign in as the same limited ERPNext user, scan the operator
once, wait 45 seconds in Driver Route and Logistics, then switch panels. No
permission/mirrored-role changes are required merely to test login retention.
Legacy Logistics actions still require their existing native permissions; this
fix does not convert them to the Driver bridge.

The observed server session stayed active while the browser lost its credential.
That is separate from a genuine document-permission denial. If a read remains
denied with the login intact, inspect the exact document and add only the reviewed
minimum mirrored rights where that workflow supports the bridge. See the test
document for the recorded diagnosis and live acceptance steps.


## Mirror identity hint and Warehouse scanning

A small **Mirror configured** badge now appears beside the signed-in operator on
shared Production, Service Task, Logistics and Driver Route pages. It comes from
the validated operator profile and exposes no private executor or role names.
Its tooltip explains that supported actions check current Company, role and
operation scope. It is a configuration hint, not an approval or effective-access
indicator. Ordinary profiles without mirrored rows show no badge.

The optional Logistics live revision check no longer raises a Warehouse permission
popup after a warehouse/lorry Location Card scan when the terminal ERP user lacks
native Warehouse Read. It quietly omits that Warehouse's stock revision markers.
The operator login, other authorized work and normal refresh remain available.
Actual denied actions still block normally; no stock, Warehouse visibility,
Company permission, native role or User Permission is granted by this change.

Mirrored roles apply only to the bridge adapters enabled for the exact operation.
The existing Driver Route/DocType Action/mobile adapters remain intact. Legacy
shared Logistics stock/actions still need their existing native access or a
separately implemented adapter. **Mirror configured** must not be interpreted as
proof those legacy operations are bridged. Stock that is not readable remains
restricted in the inline view rather than being shown as zero.

No permission setup change is needed merely to remove this optional-probe popup.
Build and reload all affected terminal pages after deployment. For a real denied
operation, retain its action/Job diagnostic and review that adapter's actual
Company, role, field and action requirements rather than giving the terminal
ERPNext manager access.


## Mirrored old customer return inputs and waiting status

**Collect Old Customer Return** uses the existing Trip/stop return intake. A
standard Desk Link can call `frappe.client.validate_link` under the terminal ERP
login, even when that operator's mirrored role authorises the workflow. The
reported failure was Read/Select on **Location** when opening this form.

Within the private Driver Route worker, `driver_collections.context` supplies
`return_inputs` for **Location** and **Batch**, plus the live Item catalogue
described below. The inline form uses Autocomplete fields for
`inspection_location`, `lines.item_code` and `lines.batch_no`. Native Driver Route
requests retain Location/Batch Links and use the same live Item search under
their native permissions. No global Link endpoint or ERP permission is changed.

Setup and use:

1. Keep the existing Company **Enable Driver Route Bridge** setting and current
   operator's Company/**Customer Delivery** mirrored role. The operator must also
   satisfy the existing Customer Return intake responsibility and route rules.
2. Give the selected mirrored role and private execution user **Read** on Location,
   Item and any required Batch, alongside the existing return sources. The
   terminal login does not need direct Location access for this bridged form.
   Driver Route cannot create or edit a Location through these rights.
3. Keep the customer site's `return_inspection_location` configured. Readable,
   active same-Company Locations and shared Locations without a Company can be
   suggested. Disabled and other-Company Locations remain invalid.
4. Open the assigned Trip/customer, choose **Collect Old Customer Return**, and
   use the saved Location or choose, type or scan an exact Location/Item/Batch
   name. Location/Batch suggestions contain at most 100 names of each type; Items
   use live code/name search with up to 25 results per query. These are not a stock
   availability or Item-price browser. Exact codes outside the initial suggestions
   are allowed as input and validated on the server.
5. Enter the reason and actual stock-UOM quantities. **Review Collected Return**
   rechecks source Read, Company, Item and Batch; confirmation repeats the intake
   checks and uses the original action identity. The result remains temporary QC
   custody, without receipt, credit or automatic QC release.

The **Driver access** status beside the route toolbar and open action shows
**Checking permissions**, **Waiting for worker**, or **Processing**, with elapsed
seconds. It disappears when that request ends. Failures keep their normal error
message and recovery identity. User/page changes discard superseded results;
waiting status does not clear the operator login.

Only identical concurrent reads of route details, action context, print context,
GPS context or journey context share their outstanding transport. Each consumer
receives a separate data object. Completed responses are not retained for a new
read. Mutations are never combined; a mutation prevents subsequent reads from
joining an older in-flight request. ERP login and operator identity are part of
that scope.

Pending result polls still check the current operator, terminal, assignment,
Company, bridge/executor and Trip Read. The full DocType/field permission
fingerprint is checked before worker execution and before any terminal result or
error is released, instead of being rebuilt for every status-only pending poll.
No permission-decision cache or HTTP identity elevation is added.

The supplied twelve-job site sample measured **0.68–1.38 seconds queued** and
**0.31–2.79 seconds executing**. These are pre-change observations, not a measured
improvement. Chained document work and network/polling add to perceived delay.
Retest after owner deployment with the same actions and device. This change
targets the shared Driver Route bridge; other adapters require their own timing
evidence before claiming a site-wide improvement. Do not add a broad direct ERP
role as a speed workaround.

Standard owner-managed migration/build/cache-clear/restart and browser reload are
required. The Item Group increment adds one optional Settings field; it needs no
new Python environment, S3 or Google setup. Record the deployed
revision and live results in the
[acceptance guide](TEST_DRIVER_PERMISSION_BRIDGE.md#mirrored-old-return-and-response-time--12-december-2026).


## Old-return Item Group and live Item search

1. Open **CFG Kanban Settings → Customer Return Workflows** as the settings
   administrator. **Old Customer Return Item Group** (`old_return_item_group`) is
   an optional Link to ERPNext **Item Group**. Blank means **All Item Groups**;
   select **Products** or another existing group to include its complete subtree.
   This is site-wide, not a Company-specific setting. Save and reopen the return
   form. Existing return notes are not altered by changing the catalogue scope.
2. In shared **Driver Route → customer → Collect Old Customer Return**, add a
   line and click Item. Type a code or part of the Item name. A 350 ms typing
   pause starts a fresh search through the same Trip-bound bridge/native action
   context. The query searches the whole permitted catalogue rather than the
   previously downloaded first 100 codes.
3. Choose a result showing **Item code** and **Item name**. Each response returns
   at most 25 active, non-template Items, with an exact code match first. Narrow
   the text when more match. Item data includes no prices, stock balances or
   private Item fields. A scanner may still supply an exact Item code directly.
4. Review the returned stock-UOM quantities and explicitly confirm. Both review
   and collection recheck the currently configured group for new lines, along
   with source access and existing intake gates. Collecting an existing Temporary
   Return Note keeps that note's recorded Items even if the current group changed.
   Paired-mobile submissions use the same group validation; their existing exact
   code inputs remain available. The separate direct-customer/QC intake is unchanged.

The search accepts no caller-selected Company, Item Group, DocType or arbitrary
query. It resolves the saved Trip/customer stop and requires current operator,
assignment/Company and Customer Return access. Native users keep native Item
Read; mirrored users require both mirrored and executor Item Read, including
the Item Name field. No new Item Group Read grant is needed for the operator:
only the administrator-selected subtree's names are resolved internally as an
Item filter. No Group records are returned to the operator.

Typing is debounced. Old replies cannot replace a newer query or a selected
value, and replies are ignored after operator/page/form changes. An empty or
denied search clears its suggestions and shows a message; it never silently
retries with broader roles or another Company. Read results are not stored as
new return transactions.


## Resume an unfinished delivery from Driver Route

Use **Open existing delivery · DPL-…** on the customer's route card. It opens the
existing Driver Route action panel at that customer's saved Delivery Session;
it no longer navigates this button to the shared Logistics page. Opening the
panel only reads the next step. Review and Confirm remain explicit actions.
Close an already open action form before opening another session so its unsaved
inputs are retained.

The selected Trip, stop and Delivery Session stay bound through context refresh,
mutation, retry and reconciliation. A changed session/Plan/customer/Company is
rejected rather than selecting a different delivery. A consolidated Plan can
have a blank root `delivery_session`: its customer-scoped session is used. Do not
copy a child session into the root header to work around that design.

A submitted DN continues through the existing goods/proof/stop gates. An existing
Draft remains **Await ERP** for the normal authorised ERP submission path. A
closed session is shown as closed; this button does not start another delivery
or complete other Plans automatically. Resolve an older uncertain request before
opening new work; reading its outcome cannot automatically post the newly
selected session.

### Unchecked protected checkbox defaults during creation

Native Frappe inserts fill missing defaults before `before_insert`. For a new
Driver bridge document, an unchanged restricted **Check** field with disabled
zero default may remain zero without granting field-level Write. This resolves
`Delivery Note.ignore_pricing_rule` when its configured default is `0`.

This supplies no field Read, no permission to enable the checkbox, no permission
to disable an enabled default, and no permission to edit an existing protected
value. Non-Check fields and other restricted values retain their checks. Native
executor Create/Write/Submit, mirrored base rights and operational posting gates
remain mandatory. No broad level-1 or direct terminal-role grant is needed for
this disabled creation default.
