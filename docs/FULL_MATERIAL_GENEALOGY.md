# Full Material Genealogy — native and Employee-bound Stock Users and Drivers

> Current UI update: [G2 paged History](GENEALOGY_G2_PAGED_HISTORY.md) replaces the Explorer's former full-graph load and hard sixty-second blanking. The original G1/audit history below is retained. Native G2 acceptance remains pending.


Implemented 31 December 2026. Native ERPNext/Frappe v15 and kiosk acceptance remain pending;
no live permissions, sessions, stock or ERP records were changed during development.

The existing `/app/material-genealogy` Page and **Logistics → Full Genealogy** now first show a
small live Current Overview and five recent quantity/movement activities. **Load Full Evidence**
explicitly opens the earlier read-only investigation. Both fixed print paths rebuild their selected
evidence under current authorization. [G1 operation and development tests](GENEALOGY_G1_CURRENT_OVERVIEW.md).
The [approved authorization audit](MATERIAL_GENEALOGY_AUTHORIZATION_AUDIT.md) records the baseline,
findings and permission matrix. This package adds no stock transaction authority.

## 1. Identity and permission matrix

| Identity | Data/print access | Scope |
|---|---|---|
| Personal native `CFG Kanban Stock User` | Current native Handling Unit and source Read, plus explicit Company User Permissions | Company allowances intersected with Warehouse, Item, Batch, tag, document and field restrictions |
| Personal native `CFG Driver Route Operator` | Same read-only genealogy and fresh fixed print, with native source Read and explicit Company User Permissions | Same Company, Warehouse, Item, Batch, tag, document and field ceilings; no Stock User assignment needed |
| Personal native Manufacturing Manager, Stock Manager, System Manager / Administrator | Existing native Read and scope retained | A genuinely unrestricted manager stays unrestricted; restricted managers remain restricted |
| Any login carrying `Kanban Terminal` | Active Employee-bound operator session, current qualifying Company mirror, enabled genealogy bridge and executor Read | Selected Employee roles only, intersected with terminal ceilings and current source permissions |
| Terminal without an Employee session, or expired/revoked/wrong-browser session | Page shell only; no genealogy or print | No native-role fallback, even if the terminal also has native manager roles |
| Supervisor / `can_override` without qualifying roles | No automatic genealogy entitlement | Supervisor authority alone is insufficient |
| HR Manager alone / Inventory Viewer alone / unrelated role / Guest | No new entitlement | HR and inventory report authority remain separate from genealogy |

A qualifying mirror is `CFG Kanban Stock User`, `CFG Driver Route Operator`, or the existing
Manufacturing Manager, Stock Manager or System Manager membership allowed by the matrix. HR Manager
does not qualify. Effective dates and optional
Operation/Workstation/Responsibility restrictions apply. Unknown context does not satisfy a narrow
mapping. Profile operation/workstation constraints also apply; ordinary warehouse stock often has
no current production Operation, so an operation-only mapping may legitimately deny that tag.

**Terminals stay Employee-bound.** Do not add Stock User/Manager to the shared ERP login to solve
access. Omitting the operator token never switches a terminal to native genealogy access. The
existing operator session service checks the browser binding, active Employee/profile and expiry.
The adapter uses native `has_permission(..., user=execution_user)` and mirrored role/field checks;
it does not switch `frappe.session.user` or impersonate the browser user.

## 2. What migration grants

The install/migrate hook `genealogy_setup.ensure_genealogy` creates either approved role if absent,
then adds only missing, non-owner, level-0 **Read** for `CFG Kanban Stock User` and
`CFG Driver Route Operator` on these sources:

- CFG Kanban Handling Unit; Handling Unit Quantity Ledger; Material Trace (its child lines inherit
  parent/Table-field authorization); Container Content; Handling Unit Serial.
- CFG Kanban Movement Manifest; Delivery Allocation; Delivery Session.
- CFG Process Certificate Set; Certificate Type; Certificate; Certificate Run.
- CFG Certificate Input; Certificate Output; Certificate Process Progress.
- CFG Kanban Process Execution; Operation Material Run; Operation Material Draw; Operation Progress;
  Output Declaration.
- Company, Warehouse, Item, Batch and UOM.

All abbreviated names above retain their `CFG Kanban`, `CFG Process` or `CFG Certificate` prefixes
as written. The exact list is `genealogy_access.READ_TYPES`.

The hook preserves other roles and existing Stock User/Driver mutation permissions, ownership rows and
higher permission levels. A before/after guard rejects unexpected changes to protected rights.
It assigns no User roles or User Permissions. It grants no Work Order, Job Card, Stock Entry,
Purchase Receipt, Delivery Note, Employee, User, Operator Session or File access; no Create, Write,
Submit, Cancel, Delete, Amend, Share, Import, Export, Report or generic Print is added.

**Native Read is native document Read, not a report-only mask.** Existing site changes and custom
level-0 fields remain governed by the site's native permissions. This package does not convert an
already powerful Stock User or Driver role into a globally read-only role. Review the site's effective
matrix and custom fields before granting it to a personal User. The genealogy DTO itself excludes
rates/valuation, settlement authorization, credential/device fields, private evidence URLs,
unnecessary personnel and free-text notes, and raw nested proof JSON.

The Page includes `CFG Kanban Stock User`, `CFG Driver Route Operator` and `Kanban Terminal`
alongside the existing three manager roles. If a site has a Page Custom Role override, migration
appends Driver without removing existing members or adding unrelated roles. Page shell access is
not business-data authority.
No permission is added to the terminal by the migration.

## 3. Configure native access

1. After the user performs the normal app migration/build, sign in as Administrator.
2. On a personal ERP User, assign its approved **CFG Kanban Stock User** or
   **CFG Driver Route Operator** role. Do not use this native-only setup for a
   login carrying Kanban Terminal.
3. In **User Permission**, approve each Company that User may investigate. A global Company
   permission or one applicable to **CFG Kanban Handling Unit** supplies the root ceiling. A personal
   Stock User or Driver without an explicit Company allowance is refused; this does not change unrestricted
   legacy manager behavior.
4. Keep applicable Warehouse, Item, Batch, Handling Unit and source-document restrictions. Native
   descendant Warehouse permissions continue through Frappe's resolved User Permission values.
5. Open **Material Genealogy Explorer**, scan an authorized Stock Tag, and select **Print Current Overview**. Use **Load Full Evidence** for the earlier investigation/print.
   Test an unauthorized tag as well. No broad native ERP stock role is required solely for this Page.

## 4. Configure mirrored access

1. On the shared ERP login retain **Kanban Terminal** and its approved Company/Warehouse ceilings.
2. Open the Employee's active **CFG Kanban Operator Profile**. In **Mirrored ERP Roles** /
   `erp_bridge_roles`, assign enabled **CFG Kanban Stock User** or **CFG Driver Route Operator** for
   the exact Company and valid dates.
   Add another row only for another explicitly approved Company. The role's current effective
   level-0 Read matrix applies; a copied role with a different name is not automatically qualifying.
3. Open that Company's **CFG Kanban Permission Bridge**. Set **Enabled**, retain its approved private
   `execution_user`, and enable **Allow Material Genealogy** (`allow_material_genealogy`, default **off**).
   The executor must be an enabled System User with the necessary native Read and User Permissions;
   it cannot be Administrator, Guest or the terminal login. Existing bridge login/HTTP protections
   remain in force. No new worker, posting capability or mutation bridge is introduced.
4. Open the Page on the terminal. Scan the Employee's operator QR. If a PIN is required, use
   **Identify Operator** and the existing credential/PIN authentication. No credential goes in a URL.
5. Scan an authorized tag and print. The header shows the active Employee. Test another Company,
   bridge revocation, operator switch and expired session before accepting the setup.

A Company mirror does not grant native ERP roles to the terminal or unlock ordinary ERP forms.
The Logistics HUT lookup now performs a shared Company/root Read guard before building the stock
payload and shows **Full Genealogy** only when its stricter genealogy capability passes. Existing
legitimate Logistics roles retain their separate eligibility; they need no genealogy role merely
to perform their ordinary authorized actions. A terminal with configured mirrors cannot use broad
native terminal stock roles to fill an unmapped/expired mirror scope. Pending declaration views
are preserved after checking the declaration's actual Company/Warehouse and Read authorization.

Common-master Read inherited from the authenticated login's enabled **All** / **Desk User** roles
is retained after a current Company/context mirror has matched. These baseline roles do not qualify
genealogy, replace a missing/expired Company assignment or add terminal Stock/Manager authority.
The private executor must independently have native document/field Read. This applies to the shared
Logistics stock-read guard as well as Full Genealogy; an ordinary stock-read denial now identifies
Logistics read permissions separately from the stricter genealogy capability.

### Driver-only setup for HR-EMP-00044

The supplied production diagnostics show ERP login `saba@fzd.alz-group.com`, a current
`CFG Driver Route Operator` mirror for **Wasilah FZD Trading Sdn Bhd**, and an enabled Wasilah
genealogy bridge. Her `HR Manager` mirror is not a genealogy entitlement and needs no change.
After the user deploys/migrates the code, completes the usual build/cache/restart and hard-refreshes
the browser, scan her operator QR again and test an activated Wasilah tag. No Stock User assignment
or new transaction permission is needed solely for genealogy. Check the current mirror dates,
Company/context restrictions and private executor Read if the new guard still refuses a tag.

`STK0188` resolved to an **Unmaterialized Tag Range Candidate** issued to Wasilah, with no Handling
Unit. An authorized read must show registration only, with no stock quantity or fabricated history.
Do not activate it just to fix viewing. Use an existing activated tag to verify actual genealogy
and printing, then test a foreign Company root and an HR-only Employee as negative cases.

## 5. Operator workflow and interpretation

1. Open **Kanban Logistics**, identify the Employee and scan a Stock Tag/bin. Choose **Full Genealogy**
   when offered, or open the Page directly. A permanent bin resolves its current loaded stock and
   retains authorized container episode history; it is not itself an ERP Item quantity.
2. Scan the printed tag ID/UUID, internal HUT ID, or use **Scan with Camera**. The root is authorized
   before traversal. An unused registered identity shows only its permitted registration state;
   it does not imply activated stock or a material history.
3. Review the focus Item, Batch, Company, location, quantities, packed date, expiry and origin.
   Missing facts say **Unavailable**; a genuine zero stays zero.
4. Select **Load Full Evidence** to review upstream/downstream/related tags and the evidence tables: transformation and split
   relationships; Manufacture/Repack trace references; exact Job Card/operation links; material
   Draws; ERP rows without tags; certificate sets/revisions/status/history; exact certification
   input claims, output increments and reports; container/serial membership; manifests, deliveries
   and the quantity/movement timeline.
5. A related tag is a new root: selecting/scanning it rechecks authorization. **Restricted Company
   segment** is an opaque, non-clickable boundary, not an alternate tag ID. Authorized Companies
   on either side remain connected through the restricted segment without foreign business details.
6. Use a section's **Next Page / Previous Page**. Each history page contains up to 50 source rows;
   unauthorized rows may reduce the visible count. Tag pages show up to 100 authorized related tags.
7. Select **Print Current Overview**, or **Print Fresh Full Evidence** inside the explicitly loaded investigation. Allow its browser print window. Printing fetches fresh fixed,
   escaped HTML under the same current actor; it does not print previously cached screen HTML.
   A terminal must use this Page's print action; native printview cannot delegate Employee rights.

A recorded input quantity and output quantity are separate evidence. WO-scope use is labelled as
such and is **not** an allocation of each input to each output tag. Separate material-consumption
entries remain connected to the exact recorded WO's finished output. Untagged source rows are
labelled ERP document evidence rather than invented tags. Pending input/output claims and physical
finish remain visibly provisional until their exact native ERP posting. Reversed/cancelled history
is retained where recorded; the viewer cannot close, retry, cancel, release or post anything.

**Dates are different facts:** current tag expiry, printed expiry, Batch expiry and certificate
validity are not interchangeable. Frozen, hash-verified report schemas validate the projected
printed expiry/serial boundaries. Custom inherited product attributes on the exact tag are shown
from their verified snapshot; raw nested source proofs are omitted. Source Run/report evidence
has its own Company/document/field checks. This fixed report does not expose arbitrary custom
certificate capture keys beyond its approved printing/expiry keys; use a separately authorized
source document for other capture fields.

Local ERP document references may be **reference only** when the source evidence permits the
identifier but current target-document Read does not. A personal User receives a native Form link
only after a fresh read of a reference present in this root's current authorized projection.
Terminal references remain read-only in the Explorer; they cannot acquire ERP Form rights.
Foreign/missing references are masked. Rates, costs and private notes are never genealogy columns.

## 6. Hands-free commands

Print the **Read-only Material Genealogy** group from the existing Scanner Command Labels catalogue.
Use `CFG:CMD:` for each action below:

| Command suffix | Action |
|---|---|
| `GENEALOGY` | Open the existing Explorer from Production/Logistics/field navigation; refresh the current root inside it |
| `GENEALOGY_TAGS` | Show authorized linked-tag numbered choices |
| `GENEALOGY_SECTIONS` | Choose Overview, current contents, recent activity, explicit Full Evidence, print or a loaded pageable section |
| `GENEALOGY_NEXT`, `GENEALOGY_PREVIOUS` | Page current contents or the chosen loaded history section |
| `GENEALOGY_REFRESH` | Fresh scan of the current root |
| `GENEALOGY_PRINT` | Fresh authorized overview or selected Full Evidence report |
| `GENEALOGY_DETAILS`, `GENEALOGY_OVERVIEW` | Explicitly load Full Evidence / return to the small current view |
| `SCROLL_UP`, `SCROLL_DOWN`, `SCROLL_TOP`, `SCROLL_BOTTOM` | Scroll while retaining scanner readiness |
| `NEXT_MATERIALS`, `PREVIOUS_MATERIALS` | Page the current choice list |
| `SWITCH_OPERATOR` | Clear investigation and identify the next Employee |
| `CANCEL`, `NEXT_CARD` | Clear the investigation safely |
| `CAMERA_CARD`, `HELP`, `LOGISTICS_PANEL` | Camera, scanner instructions, return to Logistics |

`CFG:SELECT:1` through `CFG:SELECT:10` select choices. Plain 1–10 select only while a choice list
is open; otherwise they remain potential tag identities. Enter and Tab are both supported scanner
terminators. The scanner input regains desktop focus after success, error and safe cancellation.
Genealogy commands do not interrupt an existing transaction modal in another panel; finish/cancel
that modal first. Browser/OS print dialogs still need the device's configured printing interaction.

## 7. Freshness, security and performance

Every read, cursor, linked-root selection, reference navigation and print resolves current
permissions. No business-result cache is used. Opaque 10-minute full-investigation continuation tokens and 60-second current-content tokens are
stored server-side, bound to ERP User, actual browser, Employee session, scope fingerprint and
root graph digest for the full reader. Current-content cursors bind their ordering key and actual
root Company/location/context revision instead; they read live memberships, not a frozen count.
Changing actor/scope/root revision requires a fresh scan. Refresh restarts contents if loading or
unloading changes between pages. Tokens contain no
browser-visible scope, hidden stock IDs or serialized stock result.

The browser checks identity/root authorization every 10 seconds and clears changed/denied results.
Displayed facts also expire after 60 seconds even if permissions are unchanged. G1 leaves the
scanner and a refresh action visible without removing the operator credential. A technical details
failure retains only a still-fresh overview; real authorization loss clears protected facts. In-flight
responses from a previous scan/operator/page are discarded. This limits already displayed data;
no web application can revoke a printout/screenshot already obtained while authorized. API and
fixed/native genealogy print responses use no-store headers; there is no public saved genealogy
report or prepared-result download path.

The G1 normal scan does not traverse this graph or collect unopened history. The explicitly
requested Full Evidence traversal is bounded to 20 generations, 1,000 private graph nodes, 5,000 edges, bounded source
queries and a 5-second structural traversal budget. Foreign topology is only used privately to
preserve restricted boundaries. Source histories are separately paged; supporting evidence has
an explicit read budget. Print includes authorized graph nodes within that budget and up to 500
rows per history section from the selected offsets. Every remaining graph/history/supporting
limit is stated; a capped report is never labelled complete. Continue through history pages or
from an authorized related tag. There is no arbitrary SQL/filter/table/template parameter.

Native SQL query plans, current-site custom permissions, kiosk focus/camera/print behavior and
large genealogy response times require the [native acceptance checks](TEST_FULL_MATERIAL_GENEALOGY.md).


## 8. Fixed API surfaces

All data methods use `cfg_kanban.services.genealogy` and current operator/native authorization:

| Method | Purpose |
|---|---|
| `get_genealogy_access_context` | Current identity/scope marker and fixed section metadata; optional authorized root |
| `get_handling_unit_genealogy` | One scanned identity or exact HUT root, clamped depth and optional opaque continuation |
| `get_handling_unit_genealogy_print` | POST-only fresh fixed report for an authorized HUT; no client HTML/template input |
| `open_genealogy_reference` | Personal native navigation only to a currently permitted reference in that root's projection |

`operator_session_token` is required for terminal business reads and stays in request arguments.
The existing Jinja `get_genealogy_print_context` and new `get_genealogy_print_html` use the same
root/provider checks; neither accepts an Employee token through a native print URL. There is no
arbitrary genealogy export, mutation, source-table or role parameter.


## Migration stopped at the permission-preservation check

The original installer used native `add_permission(..., ptype='read')`. Frappe v15's
[Custom DocPerm metadata](https://github.com/frappe/frappe/blob/v15.69.2/frappe/core/doctype/custom_docperm/custom_docperm.json)
sets **Export's default to 1**. A newly created row that specifies only Read can therefore contain
an unrequested Export grant. The feature's before/after matrix guard correctly refuses that row.
The original offline setup adapter omitted this default and did not reproduce the installation
failure. The new regression executes the pinned native helpers with their actual Check defaults.

The corrected shared `read_permission_setup.ensure_read_permission` is used by Genealogy and
Inventory Viewer. For a missing target row it explicitly sets every permission flag, enabling
only the intended Read (and Handling Unit Report for Inventory Viewer). For an existing target
it uses the native exact-row update with `validate=False, if_owner=0`, adding only the requested
right. The native default validator can normalize the whole DocType matrix; this additive
installer deliberately leaves other roles, owner rules and higher levels unchanged. No blanket
permission reset or role replication is performed. Existing granted rights, including existing
Export grants, are retained; this correction does not revoke rights from an existing role.

The preservation guard is still enforced. Genealogy setup establishes a transaction savepoint
before creating its Role/grants. Any insertion failure or protected-right change rolls back this
setup's changes across all affected source types and clears their permission caches. Errors now
identify the affected DocType. Schema synchronization and other applications' prior migrations
are not undone by that feature savepoint. The installer does not commit or post stock.

**Safe retry for the reported server failure:**

1. Commit/push the correction, then update the affected app checkout through the normal manual
   workflow. Do not comment out the guard, reset role permissions or grant broad ERP stock roles.
2. Rerun `bench --site site1.local migrate` from `~/frappe-bench`. Keep the full output if it fails.
   The supplied `&&` deployment sequence stops at a failed migration, so later build/cache/restart
   commands may not have executed.
3. After migration succeeds, complete the normal app build, site cache clear and restart.
4. Compare the existing role matrix and test the native/mirrored genealogy paths. Company bridge
   flags remain at their saved values. Stock, Work Orders and Employee assignments are unchanged.
5. If the corrected guard still stops, send its **DocType-specific** error. That indicates another
   matrix change or installed customization requiring review; do not bypass the check.

The original generic exception does not identify the exact live DocType/row, so the offline
reproduction is not a claim to have inspected the server's retained permissions. Migrate can
commit earlier stages independently. No live permission rollback, restore or schema change was
executed from this development session; the corrected installer is idempotent for existing rows.
