# Mirrored ERP Role Bridge acceptance

Status: implemented foundation and DocType Action adapter; **live ERPNext
acceptance not run**. No production permission removal is authorised by this
record. Record deployed revision and results below.

## Offline coverage

`test_permission_bridge.py` executes the real bridge/mapper/writer logic with
in-memory Frappe adapters and test records. It covers role unions/custom names,
Company/operation/workstation/date scopes, ownership and field levels, queued
execution, native terminal denial, executor permissions, source/role/session
revocation, fixed Company mappings, payload integrity, normal validation rollback,
idempotency, Supervisor recovery and minimal mapped Link queries. No ERP site,
stock, Google, S3, external account or printer is contacted.

`test_permission_bridge_ui.cjs` runs the actual Service Task form/post/poll
functions with offline DOM/RPC adapters. It verifies one enqueue, read-only result
polling, pending controls, successful readback, stale reply/operator switching,
page/dialog exit, mapped Link wiring and login retention after read denial.
Existing Action Engine, Service Task, authority, replenishment and packed-weight
regressions remain required.

## Development-site setup

Use a non-posting custom operational test DocType with Company, a mandatory
summary, an Employee context Link and a small child table. A submittable test
DocType allows both Draft and Submit cases. It must have no stock/accounting
hooks or external side effects. Add a test native role in Role Permission Manager
with Read/Create/Write/Submit at level 0, and a confidential level-1 field that
this role cannot read/write. Do not change production DocType permissions to
make the test pass. The built-in pilot's Kanban Terminal grants alone cannot
prove native denial; choose a target denied to the test terminal.

Follow [the setup guide](USER_GUIDE_PERMISSION_BRIDGE.md) with a separate test
terminal and private execution User. Keep a distinct actual System Manager
session. Use test Company A and B, two Employees/profiles, an approved Target
Policy and fresh pinned test Action Runs. The terminal must have no native
Create/Read on the destination and no ERP manager role.

## Required live checks

| Case | Expected result | Result / evidence |
|---|---|---|
| Defaults after migrate | Bridges off; Native ERP User unchanged; no User roles/User Permissions created or changed | Not run |
| Setup protection | Manufacturing Manager cannot assign mirrored roles, change bridge setup or transfer a privileged profile to another Employee; real System Manager can | Not run |
| Generic mirrored Draft | Assigned operator saves exactly one normal ERP Draft; owner is requesting terminal User; Job records Employee, executor, Company and result | Not run |
| Submit/required Task document | Normal ERP validation/Submit succeeds; exact target linked; task gate follows the recorded outcome | Not run |
| Separate custom Role | Existing custom native role works without a role-specific code change | Not run |
| Native ERP denial | Same terminal denied target form/list/REST/report/export/print except any pre-existing native rights; no native role assignment changed | Not run |
| Field levels | Unreadable/unwritable parent or child level-1 mapping rejected; only explicitly permitted mapped values returned | Not run |
| Company scope | Company B source/fixed mapping/target/Link refused by A bridge; applicable terminal/executor Company restrictions respected | Not run |
| Source scope | Unassigned Employee, wrong responsibility/operation/workstation, blocked/cancelled task and missing source-action flag denied | Not run |
| Current role definitions | Removing Create/Submit/field permission in native Role Permission Manager changes bridge outcome; no copied stale permission matrix | Not run |
| Queued revocation | Pause short worker, enqueue, revoke role/session or edit source/config, resume worker: no target posted | Not run |
| Native controller/hooks | Required fields, owning Company, unique checks, enabled target policy and workflow restrictions still reject invalid actions | Not run |
| Private identity | Executor interactive login, cookie-auth HTTP and API-token requests denied, including while bridge disabled; unrelated users unaffected | Not run |
| Safe Link search | Parent/child Link query exposes names only for pinned mapped fields and permitted Company, with no arbitrary DocType/field browse | Not run |
| Concurrent retry | Two simultaneous post requests and duplicate worker execution create one target and one outcome; altered payload rejected | Not run |
| Worker interruption | Interrupt after Running fence; retry stays uncertain, no duplicate target; Supervisor reconciles exact known outcome | Not run |
| Existing Draft recovery | Correct/retry exact linked Draft, no replacement; uncertain/missing/cancelled target cannot be silently accepted | Not run |
| Browser errors | Queued/Running form cannot repost; permission/network error retains QR login; switch operator/hide/page exit discards late result | Not run |
| Native workflows | Original Native Action Card, Service Task, Production/Stock/Driver, replenishment and Item packed-weight paths retain their existing behavior | Not run |

Inspect actual Job/Run/attempt logs, native docstatus and database transactions.
Do not infer concurrency safety solely from the in-memory test suite. Review
custom controller hooks for commits/external side effects before enabling a
new target. No generic bridge action may create a Stock Entry, BOM, Work Order,
Purchase Order, Delivery Note, Invoice or security configuration.

## Execution record

- Site / revision: —
- Tester / date: —
- Test-only Company / users / Employee profiles / target policy: —
- Native before/after role and User Permission evidence: —
- Action Run / Bridge Job / target evidence: —
- Accepted exceptions or remaining blockers: —
- Acceptance decision: **Pending**

## Local regression notes (4 December 2026)

The first unfiltered repository run also reproduced existing unrelated failures:
`test_certificate_print_identity` has an extraction-fixture NameError for
`tag_rotation_exclusions`; `test_customer_credit_naming` still expects the old
`ignore_permissions=True` insert; `test_logistics_foundation` requires a real
Frappe install. They were reproduced in the unchanged checkout. The independent
UI suites `test_direct_customer_return_ui.cjs` (missing fixture `active_loose_tag`)
and `test_hopper_recovery_ui.cjs` (outdated toolbar assertion) also fail identically
before this change. These files were preserved, not weakened to pass this work.
The initial temporary-copy run additionally lacked root `pyproject.toml`; that
fixture copy was corrected before the final regression run.
