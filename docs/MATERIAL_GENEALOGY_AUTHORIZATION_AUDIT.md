> Historical baseline audit, approved for implementation by the user on 31 December 2026.
> The findings below describe revision `4dc931c`, before this package. The approved implementation
> is documented in [Full Material Genealogy](FULL_MATERIAL_GENEALOGY.md); native acceptance remains
> [pending](TEST_FULL_MATERIAL_GENEALOGY.md). Historical audit statements below are retained.

# Material Genealogy — Stock User access audit and proposed permission matrix

**Status: audit and proposal only. Do not implement until reviewed.**

Audited 31 December 2026 at Git revision
`4dc931ccb9000fa866ab37168eb3a7ae31e9e640` — Add Inventory Viewer and fresh authorized reports.

Checkout: `/Users/BAGOS/.codex/worktrees/3243/g-p-6aa02b4ed18c8191a7352634cb6b3ecd`.
No application, permission, User, stock or live-site records were changed. This document is an
external review artifact, not an applied migration. Existing unrelated checkout changes were retained.

## 1. Finding and recommendation

The requirement is not currently satisfied. This needs a small, dedicated genealogy read adapter
and several missing evidence projections, rather than just another Page role or copying Stock
Manager permissions.

Three independent problems must be corrected together:

1. The standard Page admits only Manufacturing Manager, Stock Manager and System Manager.
2. The public genealogy API has no operator-session argument or Employee mirror adapter. Its
   misleading “Manager permission” message actually tests native Handling Unit and quantity-ledger
   Read, not membership of a manager role.
3. The existing graph, history and print paths do not implement one consistent Company/field
   visibility policy. They also do not assemble all the evidence requested here.

Recommended implementation: keep the existing Page, graph and print layout; resolve one current
actor and authorize the root first; project every section through a fixed read-only policy; and
use that same provider for scans, navigation, continuation and printing. Do not add a general
mirrored report runner, impersonate the browser user, or grant stock transaction permissions.

## 2. What was inspected

Repository line references are relative to the audited checkout:

| Surface | Code-verified behavior |
|---|---|
| Page loading | `cfg_kanban/cfg_kanban/page/material_genealogy/material_genealogy.json:8` lists exactly three manager roles. `CFG Kanban Stock User` and `Kanban Terminal` are absent. |
| Logistics entry | `cfg_kanban/cfg_kanban/page/kanban_logistics/kanban_logistics.js:1152` displays Full Genealogy; line 1175 routes the visible tag code to the Page. It performs no genealogy capability check. |
| Handling Unit entry | `cfg_kanban/public/js/cfg_kanban_handling_unit.js:203` adds Explore Material Genealogy without checking this Page's capability. |
| Frontend read | `material_genealogy.js:56–87` calls `cfg_kanban.services.genealogy.get_handling_unit_genealogy` with `scan_value` only. It has no operator identity/health lifecycle. |
| Public API | `cfg_kanban/services/genealogy.py:19–83` accepts `scan_value`, `handling_unit`, `max_depth`. No operator token or Employee context is resolved. |
| Initial native gate | `genealogy.py:148–154` requires native Read on `CFG Kanban Handling Unit` and `CFG Kanban Handling Unit Quantity Ledger`. The Page is not an API authorization boundary. |
| Root checks | `genealogy.py:157–186` checks native document Read for an activated HUT before walking. This useful safeguard must remain, with an equivalent explicit mirror check. Internal HUT IDs and printed identities are both entry paths. |
| Unactivated identity | The resolver returns registered/range identity metadata at lines 179–180 without a genealogy-specific issuer-Company authorization check. These responses also need scope protection. |
| Graph walk | `genealogy.py:189–224` traverses both directions before native row visibility is resolved. It combines confirmed/reversed production traces, quantity-ledger endpoints and parent/child families. |
| Production edges | `genealogy.py:227–280` uses SQL, `db.get_value` and `get_all`, without per-trace Company/Read checks. It returns ERP references, WO and Cycle identifiers from those records. |
| Ledger/family edges | `genealogy.py:283–346` uses SQL/private metadata reads. These do not become permission-aware merely because the root was readable. |
| Linked summaries | `genealogy.py:349–370` uses native `get_list`, so some linked tags are filtered. It then drops edges whose endpoint is missing at lines 373–387, rather than showing a restricted boundary. |
| Quantity/movement timeline | `genealogy.py:391–415` uses raw SQL over either endpoint of a visible tag. Returned data includes both internal endpoint IDs, Company/Warehouse sides, ERP references, operator and reason without per-row/field projection. |
| Manifests | `genealogy.py:418–440` checks native DocType Read and uses native `get_list`; there is no mirrored actor or explicit source/destination-side redaction policy. |
| Delivery history | `genealogy.py:96–137` uses native list reads for allocations and sessions. An allocation may remain in the result when its session is unreadable; the session ID, Delivery Note and release reason still need projection. |
| Container episodes | `cfg_kanban/services/container_contents.py:462–482` uses native `get_list`. A match on either container or content can return the opposite tag code, staff references and notes without independent endpoint projection. |
| Serial history | `cfg_kanban/services/serial_evidence.py:322–335` uses native `get_list`; assignment/release document references still need the shared visibility policy. |
| ERP form navigation | `material_genealogy.js:107–109,234–236` creates reference buttons whenever an ID is present. Native ERP forms do their own checks, but those checks do not undo data already sent in the genealogy response. |
| Print path | `material_genealogy.js:238–243` opens native `/printview` with HUT name and fixed format, without Employee context. The Jinja helper is registered in `cfg_kanban/hooks.py:102`; `genealogy.py:140–145` rebuilds the trace under native rights. |
| Printable contents | `cfg_kanban/cfg_kanban/print_format/cfg_kanban_genealogy_report/cfg_kanban_genealogy_report.json` prints focus, upstream/downstream, relationships, delivery allocations and timeline. It omits the manifest, container and serial sections returned to the screen, and inherited certificate data. |

`CFG Kanban Stock User` does not appear as a standard permission row or defined role in this
checkout's application JSON. Its actual effective matrix is site-maintained and cannot be inferred
from its name. This audit does not claim to have inspected the current site's Custom DocPerm,
Page Custom Role, shares, User Permissions or installed controller customizations.

## 3. Native framework checks

The external framework comparison was pinned to Frappe **v15.69.2**, rather than assuming that the
installed site's current version is identical.

- The [native Desk Page loader](https://github.com/frappe/frappe/blob/v15.69.2/frappe/desk/desk_page.py)
  checks the Page's permission method before returning its assets.
- The [Page controller](https://github.com/frappe/frappe/blob/v15.69.2/frappe/core/doctype/page/page.py#L108-L123)
  checks native roles and includes Page Custom Role additions. An Employee mirror is not a native
  role. Preserve existing standard and custom memberships when adding shell access.
- The [native print controller](https://github.com/frappe/frappe/blob/v15.69.2/frappe/www/printview.py#L367-L378)
  permits ordinary print rendering when native Read **or** Print passes, with additional website/share
  cases. Native print permission alone does not establish Employee scope. The genealogy Jinja helper
  currently imposes its separate native Read/root checks again.

For this version, it would therefore be inaccurate to diagnose every print failure as “missing
Print permission” or to assume adding HU Print solves the mirrored path.

## 4. Security findings

### High: widening the Page roles alone would expose inconsistent history

A native-readable root is checked today. This is not equivalent to authorizing every history row,
the opposite endpoint, source ERP reference or nested inherited certificate proof. The timeline
can include a foreign endpoint's data even after native summaries have removed that endpoint.

All IDs and fields returned in JSON count as disclosure, including fields the current UI does not
render. Native form denial after clicking a link is too late to protect those values.

### High: there is no genealogy-specific mirror boundary

The API cannot validate the active Employee, browser binding, current Company assignment, effective
dates, disabled role, terminal ceiling or bridge revocation. Adding a native role to the shared
terminal would be the wrong fix for an Employee mirror requirement.

The existing `stock_certificate_view.Reader` is useful precedent, but must not be reused unchanged:
its `read()` combines terminal native roles with selected mirror roles. Genealogy's mirror mode
must derive business authority from the Employee's selected Company roles and must not use a
broad terminal role to fill a missing Employee entitlement.

### High: sensitive data needs an explicit projection

Default exclusions should cover rates, valuation/cost, pricing and accounting fields, private
settlement authorization, operator-session/device credentials, private media/evidence URLs, and
unnecessary personnel/free-text notes. Do not serialize raw Documents or nested certificate JSON.

For example, inherited certificate snapshots retain source Draw, HUT, Run, Repack and proof IDs
under `source_proofs` (`finished_certificate_data.py:119–147`). A root field being readable does not
automatically authorize every referenced source Company or source document.

### Related Logistics risk

`cfg_kanban/api/logistics.py:663` validates an operator, but its activated-HUT branch at lines
771–831 builds basic HUT, serial, delivery and last-movement data without an evident equivalent
root Company/Read assertion. The certificate subsection has its own restrictions, which do not
protect the other fields already returned. Do not treat this lookup as proof that the root is
authorized for Full Genealogy.

The proposed implementation should apply a shared **stock-read Company/root guard** to this HUT
lookup before building its payload. Keep logistics eligibility separate from the new genealogy
role gate so other legitimately authorized logistics roles keep their existing workflows.

### Authorization freshness is incomplete on the client

The client protects against an older scan result replacing a newer scan. It does not bind results
to an operator or authorization generation. Returning to the same route skips a read when the
same tag is already loaded (`material_genealogy.js:51`). Switching Employee, logging out, session
expiry or permission revocation must clear protected data and invalidate late responses.

## 5. Evidence completeness findings

The present feature is not a complete implementation of the requested evidence set:

- **WO / Job Cards:** HUT summaries and transformation edges carry WO/Cycle identifiers. There is
  no Job Card traversal or dedicated WO/Job Card section. Exact links are available elsewhere in
  existing execution/Draw/progress records; Stock Entry's `cfg_kanban_job_card` is defined at
  `cfg_kanban/install.py:309–316`. Never infer a Job Card solely from the WO or Item.
- **Manufacture / Repack:** the current graph displays trace references/purpose, not a separately
  permission-projected document proof. Keep confirmed and reversed evidence distinguishable.
- **Certificates:** the graph does not assemble Certificate Set membership/history, issued
  certificates, revisions, revocation/supersession, Run Inputs/Outputs or partial reports. The
  source records already exist; do not create a second certificate ledger.
- **Expiry:** the screen displays the tag expiry and inherited values. It does not assemble the
  full typed provenance history. Reuse frozen capture schemas and exact saved source proofs;
  printed expiry, certificate validity and Batch expiry must remain different concepts.
- **Cross-company structure:** hiding a tag currently removes its relationships. Preserve an
  explicitly restricted segment instead of showing a misleading gap or exposing foreign details.
- **Quantity meaning:** `_production_edges()` labels each input/output link with the output row's
  quantity. That is not an exact allocation of each input to each output. Retain input and output
  quantities/UOMs separately; do not multiply or total duplicated transformation-edge quantities.
- **Limits:** the graph has a 100-node budget and depth 8 by default; print uses depth 12, with API
  requests clamped to 20. Reaching the depth limit does not currently set `truncated`. Several
  history/trace queries have independent caps without continuation. Edge fan-out is not bounded
  by the node budget. Provide explicit completeness/continuation instead of claiming a full trace
  from a silently shortened response.

Untagged materials can appear as **ERP document-row evidence** if an exact authoritative record
exists. They must not be presented as exact tagged genealogy. Pending declarations/claims must
remain visibly provisional, with no inference of Manufacture/Repack submission or stock release.

## 6. Proposed actor and action matrix — for review

| Authenticated identity | Page shell | Authorized root genealogy | Fresh genealogy print | Business scope | New stock/HU mutation authority |
|---|---|---|---|---|---|
| Personal native ERP User with enabled `CFG Kanban Stock User` | Yes | Yes, after native root Read and scope checks | Yes, same current scope | Explicit Company allowances plus native Warehouse/Item/document/field restrictions | None |
| Existing personal native Manufacturing Manager / Stock Manager / System Manager | Retain | Retain authorized access | Retain, through the same provider | Preserve genuine native scope; restricted managers remain restricted | None added; existing rights retained |
| `Kanban Terminal` with valid Employee session and current Company-scoped mirrored `CFG Kanban Stock User` | Shell only until identity is valid | Yes, with enabled Company genealogy bridge, selected-role Read and scope | Yes, Employee-bound fresh read | Employee Company assignment intersected with terminal ceilings and bridge limits | None |
| Terminal without a qualifying Employee session | Shell/login prompt only | Denied | Denied | None inferred from terminal stock roles | None |
| Expired/revoked/disabled or wrong-browser Employee session | Shell/re-authentication prompt | Denied; clear prior result | Denied | No native fallback after mirror denial | None |
| Supervisor profile / `can_override` without qualifying native or Company-scoped genealogy role | Shell only where independently eligible | No automatic entitlement | No automatic entitlement | Supervisor label is not Company authorization | None |
| Inventory Viewer alone, Guest or unrelated role | No new genealogy eligibility | No new entitlement | No new entitlement | Existing Inventory Viewer/report rules stay independent | None |

**Mixed-role terminals:** recommended strict rule: a login carrying `Kanban Terminal` uses an
Employee-bound genealogy route even if someone has also assigned native stock/manager roles.
Dropping the token must not switch that account to a broader genealogy mode. Preserve personal
native manager access; explicitly review any existing manager accounts also carrying the terminal
role before adopting this rule. This is a necessary policy decision, not a reason to silently
combine terminal and Employee privileges.

The native role is not converted into a read-only role across ERPNext. Existing site mutation
permissions, if any, remain existing permissions. This package adds only genealogy reads/printing;
it must neither add nor copy Create/Write/Submit/Cancel/Delete/Amend/Import/Share rights.

### Proposed source-permission changes

Add only missing approved Read rights to `CFG Kanban Stock User`, preserving the effective rows
of every other role and the role's existing mutation matrix. No automatic User assignment.
For mirrored use, evaluate the same current effective role/field definitions without adding any
role or User Permission to the terminal.

| Source | Proposed use/grant |
|---|---|
| Page `material-genealogy` | Add `CFG Kanban Stock User` and `Kanban Terminal` alongside existing manager roles. Shell access is never data authorization. |
| `CFG Kanban Handling Unit` | Read for root/linked tag metadata; no new modification/activation rights. Historical empty/replaced/void tags remain eligible for investigation when authorized. |
| `CFG Kanban Handling Unit Quantity Ledger`, `CFG Kanban Material Trace` | Read-only source evidence; child Trace Lines inherit parent authorization and field levels. |
| `CFG Kanban Container Content`, `CFG Kanban Handling Unit Serial` | Read-only episodes/membership, with independently projected related tags and references. |
| `CFG Kanban Movement Manifest`, `CFG Kanban Delivery Allocation`, `CFG Kanban Delivery Session` | Read-only handover/delivery evidence. Project each Company side and omit unnecessary customer/personnel fields. |
| `CFG Process Certificate Set`, `CFG Process Certificate Type`, `CFG Process Certificate`, `CFG Process Certificate Run` | Read-only approved certificate facts. Set members inherit parent access; no issuance, revocation, type editing or level-1 settlement authorization grant. |
| `CFG Certificate Input`, `CFG Certificate Output`, `CFG Certificate Process Progress` | Read-only exact claims, increment results and captured-value history. No close, retry, release or settlement action. |
| `CFG Kanban Process Execution`, `CFG Kanban Operation Material Run`, `CFG Kanban Operation Material Draw`, `CFG Kanban Operation Progress`, `CFG Kanban Output Declaration` | Only approved Read required for exact WO/Job Card/provisional provenance; never infer physical use or ERP posting from a visual state. |
| Company / Warehouse / Item / Batch | Use current native or bridge-approved Read and user-permission ceilings; add only specifically necessary Read if absent after metadata review. No inventory mutation. |
| Work Order / Job Card / Stock Entry / Purchase Receipt / Delivery Note | No broad new native document access solely for genealogy. Show permitted reference fields already recorded on authorized evidence. Only enable a native Form link when current native document Read passes. Fresh document details require their own current native or mirrored Read/field permission; otherwise show reference-only/restricted status. |
| Employee / User / Operator Session / Bridge configuration / File / private bridge jobs | No new general browsing, permissions or credential exposure. Operational identity labels need an approved projection; session/device credentials are excluded. |
| Print / export | Permit only the fixed genealogy report generated from a fresh authorized projection. Do not add global HU Report, Export, stock-document Print or arbitrary Print Format privileges to solve this Page requirement. |

Native Read grants also allow normal native document reading at their permitted field levels;
they are not a report-only field mask. Review level-0 fields and existing API/form exposure before
adding any such grant. Where only a narrow genealogy projection is justified, keep access in the
fixed adapter rather than granting unrestricted native Read to that source DocType.

## 7. Proposed Company and sensitive-field visibility policy

1. **Root:** require an authorized current/historical owning Company and applicable Warehouse,
   Item/Batch/tag restrictions before returning identity metadata or traversing. A known tag code,
   internal HUT ID or relationship link is not authority. No blank Company means unrestricted.
2. **Native:** use the real ERP user and native document/field permissions, plus independently
   enforced explicit Company/Warehouse ceilings. A Stock-User-only route should require explicit
   approved Company User Permissions, with a setup message when absent. Preserve the genuinely
   unrestricted native scope of existing managers. Shares cannot silently widen an explicit ceiling.
   Do not require an operator session on a personal non-terminal native route.
3. **Mirror:** validate the authenticated operator/browser/Employee and current enabled role,
   Company, effective dates and any operation/workstation/responsibility limits. Company-wide
   genealogy requires Company-wide authority, or a server-proved matching narrower context.
   Client-supplied context must not turn a narrow assignment into a general stock entitlement.
4. **Bridge:** propose one administrator-maintained `allow_material_genealogy` flag on the existing
   `CFG Kanban Permission Bridge`, default off. It allows only these fixed read/print operations.
   Reuse existing session binding, role selection, private executor restrictions and metadata/field
   checks. A private executor's broader rights are an upper implementation allowance, never the
   Employee's output scope. Do not reuse a driver Trip or Supervisor queue actor as a generic
   genealogy authority.
5. **Foreign segments:** preserve the proved chain using a collapsed, non-clickable **Restricted
   Company segment**. Do not return hidden HUT IDs/codes, internal foreign document numbers,
   warehouses, balances, people, notes or private certificate payloads. Internal topology reads
   must be limited to the authorized root's proved lineage, never a Company-wide browse. Show
   full foreign facts only when that Company/source is independently authorized. Missing proof or
   access must be explicit; never claim the displayed segment is a fully disclosed trace.
6. **Product attributes already inherited onto the root:** an authorized root expiry or approved
   copied certificate value can remain visible as that product's own attribute. Refer to restricted
   source evidence with an opaque marker. This does not grant access to the foreign source Run,
   its other products or its raw JSON. There is no existing certificate-field public/private flag
   in this repository: do not claim one exists or assume every captured field is public. The minimum
   certificate projection should allow approved certificate identity/revision/status/validity,
   quantities/UOM, printed expiry and printed boundaries, plus specifically approved inherited
   product attributes. Other captured fields require an explicit visibility decision; a field's
   presence in a capture schema alone is not that approval.
7. **ERP references:** safe reference-only labels may come from authorized source fields. Native
   document opening remains a separate native check. In mirror mode, show only explicitly approved
   linked-document summaries when target Read permits; never redirect through an elevated browser
   or grant native Stock Entry Read as a shortcut.
8. **Every request:** re-evaluate root, actor, bridge, Company and field permissions on scans,
   related-tag pivots, direct APIs, continuation and print. An opaque/restricted graph node is not
   an alternate scan credential. No cross-user result cache or old authorization snapshot.

This policy preserves evidence in storage and visible chain continuity while limiting disclosure.
If the business requires all foreign internal details, that requires explicit authorization for
those Companies; it must not be achieved by assigning native Stock Manager to a shared terminal.

## 8. Minimum coherent implementation package, after approval

1. **One actor/root guard:** add a narrowly scoped genealogy access module. Reuse
   `operator_auth.require_operator`, `permission_bridge_model.selected_roles/allowed/field_allowed`,
   current Company/warehouse checks and native permission-aware readers. Do not call the Inventory
   Report's report-specific authorizer or change existing Driver/Supervisor bridge behavior.
2. **One read provider:** refactor `genealogy.py` to carry that actor through all branches, with
   source-field allowlists and per-side projection. Continue to use actual Trace/Ledger/Family
   records. Add exact execution, certificate and expiry projections from existing saved evidence.
3. **Bounded complete investigation:** server-owned node/edge/time budgets, explicit incomplete
   reasons and scoped continuation for graph/history. Keep separate input/output quantities and
   actual UOMs. Use the same selection/completeness rules for screen and print.
4. **Native and mirror UI:** add Page eligibility and session-aware reads, scoped Full Genealogy
   capability, identity-change clearing, safe linked-root navigation and permission-aware ERP
   buttons. Preserve scan focus, existing Enter/camera/back-to-Logistics behavior and agreed scanner
   flows. Any new floor navigation/print commands must use the existing scanner-label/help standard.
5. **Fresh printing:** reuse one fixed genealogy template and the authorized provider. A fixed
   POST print-preview API can accept the current operator token in the normal request body and
   return sanitized fresh HTML for the browser to print. Do not put the operator token in URLs,
   weaken native print permissions or save public report files. Existing native Print Format calls
   must also use the root guard and projection; include every approved genealogy section.
6. **Additive setup/docs/tests:** only reviewed Read grants and the new Company bridge flag, with
   before/after mutation-matrix checks and no automatic User assignments. Update the canonical
   manual, role matrix, bridge setup, redaction examples and exact native acceptance results.

The access guard, projections and printing boundary must be in place before widening the Page
roles. No visual-only or role-only interim release.

## 9. Verification completed for this audit

**Eight existing repository tests pass:** the seven `test_genealogy_dates.py` cases and
`TestDocTypeSchema.test_material_genealogy_explorer_is_read_only_and_printable`.
The schema test currently asserts exactly the manager-only Page role set, so its expected matrix
must change with the approved feature. These tests are not authorization acceptance.

**Ten temporary read-only characterization tests pass against the actual checked-in functions:**

1. Standard Page excludes both requested roles.
2. Public API has no operator-session argument.
3. The initial native gate tests Read, not a manager role name.
4. A mirror assignment alone cannot satisfy that native Read gate.
5. An unreadable native root fails before graph traversal.
6. Actual timeline SQL returns the hidden endpoint's ID, Warehouse, ERP reference, operator and note
   in an isolated two-Company SQLite fixture.
7. Relationships remove an invisible endpoint instead of retaining a restricted boundary.
8. The depth limit can omit remaining lineage while returning `truncated = False`.
9. Production-edge construction has no per-trace permission call and reports output quantity.
10. Print uses depth 12 and omits existing manifest/container/serial and inherited-data sections.

These are demonstrations of current behavior using explicit native-permission/SQLite doubles,
not fixes, live-site exploits or proof of installed Frappe acceptance. The temporary script changes
no repository files and no ERP data. Native framework source inspection is separately documented
above. Current live role matrices and native database integration remain unverified.

## 10. Required acceptance after implementation

- Native `CFG Kanban Stock User`, without the listed broad native stock/manufacturing manager roles,
  can scan an authorized root, follow links, inspect all supported evidence and print.
- Mirror-only terminal can do the same under an active Company-scoped assignment and enabled bridge;
  no terminal native Role/User Permission is elevated.
- Terminal without a qualifying session, expired/wrong-browser sessions, changed Employee, disabled
  role, expired assignment, disabled bridge and revoked Company are rejected. Token omission cannot
  switch a terminal into broad native mode.
- Unauthorized root Company/Warehouse/Item/tag, manipulated internal IDs, arbitrary ERP references,
  unsupported print formats and forged continuation/context fail before data is returned.
- A → B → A and A → B → C handovers preserve proved chain continuity. Authorized Company segments
  are readable; restricted segments disclose none of the private fields listed above. Directly
  scanning a hidden segment remains denied.
- Exact WO/Job Card, Manufacture/Repack, certificate revision/set transitions, expiry provenance,
  incremental same-tag certification, pending claims, reversed/cancelled history, serial membership
  and container reuse are correct without inferring unsupported allocations or posting states.
- JSON, UI and printed output have the same scope and redactions; print rechecks changed rights.
  Old in-flight results cannot reappear after logout, Employee switch or navigation.
- Graph/history caps have accurate completion/continuation markers; large fan-out does not bypass
  request budgets or silently turn “Full Genealogy” into a partial report.
- Genealogy reads and prints create no stock entries, reservations, certificate releases, Work
  Orders, Job Cards or Handling Unit edits. Effective mutation rights before/after are unchanged.
  An isolated user without mutation authority still cannot call native stock mutation APIs.
- Existing authorized personal managers, Logistics scanning, Inventory Viewer reports and current
  Company-scoped Driver/Supervisor/dispatch/certification bridges pass regression testing.

## Review required before implementation

Review the actor/action matrix and source grants in section 6, the strict mixed-role terminal rule,
and the proposed restricted-Company/product-attribute policy in section 7. Approving those establishes
what “Full Genealogy within approved scope” means. No code or permission implementation is included
in this audit deliverable.
