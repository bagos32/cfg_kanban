# Operational Inventory Balance — Inventory Viewer and fresh results

Guide 3.00. Code implementation complete; native site acceptance is pending.
This package changes report access and read authorization. It creates no stock transaction,
reservation release, certificate posting or automatic User role assignment.

## 1. What is implemented

**CFG Kanban Inventory Viewer** is a dedicated native ERPNext role for
**Kanban Operational Inventory Balance**. The report still references
**CFG Kanban Handling Unit** and uses its existing Script Report and UI.

Every execution derives its permitted scope from the authenticated ERPNext user. Search filters
can narrow that scope, including in Tag Detail, pending certification and Operation WIP; they cannot
widen it. Company and Warehouse allowances are independently enforced before quantities are grouped.
Summary cards are calculated from authorized rows, including after native custom-column filtering.

The normal report, direct report API, internal native Report reads and authorized CSV/Excel exports
use fresh results. The role does not provide Stock Entry mutation permissions.

## 2. Deploy and check setup

The owner commits/pushes and performs the normal server pull, site migration, asset build, cache
clearing and restart. Reload the browser afterward. Do not enable access before a successful
migration and native acceptance.

Migration creates the Role if absent and adds only its approved Read permissions. It preserves
the effective permission rows of other roles and appends this role to any existing Custom Role
override for this report. It does not reset site permissions, change Employee mirror assignments,
assign a role to any User, or grant anything on Stock Entry.

The native Report, File and Prepared Report controllers receive targeted extensions. Existing
compatible controller overrides are inherited for unrelated records; unrelated native report/API
overrides are delegated. The Inventory guards must be the effective last hooks. If another app
overrides them afterward, migration stops with an integration message. Resolve hook/controller
ordering with the installed apps before continuing. Do not work around that error with broad stock
roles or disabled permission checks.

The migration checks for mutation permissions on an already-existing role of the same name. If
found, it stops for an administrator to review that conflicting role matrix.

## 3. Assign a personal Viewer

Use an administrator account for these steps:

1. Open the intended person's ERPNext **User**. Add **CFG Kanban Inventory Viewer**, then save.
   For `HR-EMP-00071`, use her approved linked ERPNext login. Her Employee mirror assignments remain
   separate from this native role.
2. Open **User Permission**. Add **Allow = Company**, **For Value = the approved Company** for that
   ERPNext User. Prefer **Apply To All Document Types**, so the same Company bounds all involved
   sources. Company permissions specifically applicable to **CFG Kanban Handling Unit** also form
   the report's overall Company ceiling. Add each approved Company separately.
3. A Viewer-only account must have explicit Company allowances. Without them, the report says to
   configure Company User Permissions; it does not silently open every Company.
4. If the user is limited to particular Warehouses, add the corresponding **Warehouse User
   Permissions**. Use native tree/descendant settings for a permitted Warehouse group. Frappe's
   expanded permitted descendants are honored. Shares cannot widen the explicit report Company or
   Warehouse ceiling. A warehouse-less row cannot evade a configured Warehouse restriction.
5. Check for other applicable User Permissions, field restrictions and shares. Existing restrictions
   on Items, certificates, HUs or production sources still apply. Employee audit-link restrictions
   are not silently ignored by this native report.
6. Sign in as that normal user, reload Desk and open **CFG Kanban → Operational Inventory Balance**,
   or use `/app/query-report/Kanban%20Operational%20Inventory%20Balance`.
7. Start with blank Company/Warehouse search filters. Only authorized scope should appear. Selecting
   an unauthorized Company/Warehouse produces a permission message rather than exposing its data.

Permissions are additive. Adding the Viewer does not remove mutation rights provided by another
role or customization. To validate a read-only account, inspect its complete effective permission
matrix, including All/Desk User and any existing roles. Do not add Stock User, CFG Kanban Stock User
or Stock Manager just to make this report open.

## 4. Exact new role policy

| Native DocType / surface | New default grant |
|---|---|
| Kanban Operational Inventory Balance and its derived Custom Reports | Report eligibility, subject to native report controls. |
| CFG Kanban Handling Unit | Read + Report. |
| Company, Warehouse, Item, Bin, UOM, Batch | Read. |
| CFG Process Certificate Set | Read. |
| CFG Certificate Process Progress, CFG Process Certificate Run | Read. |
| CFG Kanban Operation Material Draw | Read. |
| CFG Kanban Operation Hopper Fill, CFG Kanban Hopper Carry In | Read. |
| Work Order, CFG Kanban Process Execution, CFG Kanban Master | Read, for WIP and its source provenance/fallback. |
| Stock Entry / Stock Entry Detail | No new permissions. |
| Create, Write, Submit, Cancel, Delete, Amend, Import, Share | No new grants. |
| Export, Print, Email | Not added by this package. |

Read is native DocType Read at the applicable field levels. This also permits normal document
reading; it is not a report-only field mask. Hidden fields are not an access-control boundary.
The dedicated role's HU Report bit does not open unrelated HU reports with empty role lists:
independent native HU Report authority is required for those. Existing native managers retain
their own unrelated report access.

Existing manager permission matrices are unchanged. A manager's genuinely unrestricted native
scope remains unrestricted; Company/Warehouse restrictions still constrain restricted managers.
If a manager lacks Read on a newly checked source, the report must not bypass that denial. An
administrator can grant the approved specific Read or add the same Viewer role as a read-only
supplement, without assigning a broad stock role.

## 5. Read the report correctly

- **Summary / Tag Detail:** both enforce the same server scope. View Tags remains a drill-down to
  a newly authorized execution; editing its URL/filter payload cannot widen access.
- **Pending ERP Consolidation:** requires readable exact certificate Progress/Run sources. Pending
  contents are never treated as posted stock by this change.
- **Operation WIP:** uses authorized Fill/HU/Work Order/Item sources and consistent Company and
  current Warehouse ownership. The existing private hopper snapshots used by other Kanban flows
  keep their previous calling boundary.
- **ERP comparison:** requires a unique readable Bin balance and complete eligible tag visibility
  for the same Company/Warehouse/Item. All Active Tagged retains its cross-certificate/quality-group
  meaning. A permission-truncated subset is not reported as untagged ERP stock.
- **Unavailable:** missing source/field permissions or incomplete reservation/tag visibility produce
  an explanatory message and unavailable figures. Those values are not zero. A genuine authorized
  numeric zero still displays as zero. Summary cards omit quantities whose completeness is unknown.
- **Existing controls:** reconciliation appears only when the ERP user already has its native Create
  permission. This role adds no reconciliation or stock-posting action. Floor scanning, Card
  activation, production and certification controls are unchanged.

Refresh to execute another current read. A normal report is a view of its last execution; this is
not an automatically updating TV readiness board.

## 6. CSV and Excel

The Viewer has no native Export grant by default. An attempted native export is denied until an
administrator explicitly approves Export on the reference **CFG Kanban Handling Unit** for an
appropriate role. The package does not remove an existing separately authorized Export grant.

An authorized export reruns the scoped report with the real user and current permissions. It does
not export an old prepared file or trust a supplied filtering username. Company/Warehouse filters,
source-field rights and incomplete-comparison handling apply equally to exported rows. CSV/Excel
generation uses the native Frappe formatting/writer helpers. Unavailable quantities remain blank,
not invented zeros.

Canonical report columns may be selected/reordered. Arbitrary new linked-DocType fields are not
accepted by the fresh Inventory adapter. Normal unrelated reports retain their previous behavior.

## 7. Saved results and audit retention

Prepared mode is disabled for this report and its derived Custom Reports. The native slow-report
auto-promotion timer is suppressed only for this report. Old prepared-result URLs prompt for a
fresh execution rather than displaying old stock as current.

Existing Prepared Report records and attachments remain stored for audit. Their ordinary read,
download, file-owner/share, ZIP/content, alias and delete paths are blocked for this report. Native
prepared-report cleanup skips these protected records and continues with unrelated reports.
Administrators can inspect retained metadata through authorized server-side audit procedures;
this package does not provide a historical-stock download action.

If a historical saved attachment was nonstandard/public, migration makes it private using the
native File controller and records an Info comment. Its content/hash is retained. Validate this
behavior on the site's actual storage/controller integration. No Stock Entry or inventory ledger
is created or rewritten by that privacy correction.

## 8. Shared terminals and Employee bridges

This is native ERPNext report access. An Employee's mirrored role does not become an ERPNext User
role, nor does scanning an operator QR automatically authorize or narrow the native report.

Existing Supervisor, Driver Route, dispatch and other Company-scoped permission bridges keep their
current action, Company, operator-session and private-executor checks. No bridge operation was
added to permit arbitrary report execution.

Prefer a personal ERPNext login for a personal Viewer. A shared terminal's native report scope
belongs to its shared ERP login, so everyone using that login shares its approved report scope.
Do not give a multi-Company terminal a native Viewer role as a substitute for per-Employee report
authorization. A fixed per-Employee report bridge remains a separate package. Do not narrow or
broaden existing terminal Company User Permissions without reviewing the effect on its current
Company-scoped bridges.

## 9. Verification and limitations

The implementation is covered by offline actual-report SQL, server adapter/controller, additive
permission setup and UI tests. They include two Companies, multiple Warehouses, malformed/direct
requests, post-filter summary recalculation, partial visibility, source revocation, exports,
canonical report identity, saved files/aliases and compatibility delegation.

Native database, ERP permission, private storage and installed-app integration acceptance remains
pending. Use [TEST_INVENTORY_VIEWER.md](TEST_INVENTORY_VIEWER.md). No production roles, User
Permissions or live stock records were changed in the development session.
