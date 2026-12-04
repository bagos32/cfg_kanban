# Driver Route access rollback — 4 December 2026

Requested by the app owner to restore the earlier access behavior before a fresh
review of the Driver Route permission design.

## Reversed changes

- Driver Route assignment-based permission changes from `33c9e83` only.
- All of `09aeece` (shared route-request access).
- All of `7e6859f` (shared workflow access and false-logout handling).

Driver Route access/runtime/GPS/Google-source-reference/team code and their tests
are restored to the versions before `33c9e83` (`65f2722`). Files touched only by
the later follow-ups are restored to their pre-follow-up contents. The scoped
permission helpers, associated new tests and guidance are removed. This includes
reversing the follow-up login-retention behavior; no replacement access design
is introduced by this rollback.

## Retained changes

`33c9e83` also bundled unrelated features. These remain intact:

- Item **Default Packed Grams per Stock UOM** installation and validation.
- Once-only copy to new Draft Trip assignments, editable row overrides, retained
  saved values, planner capacity/weight calculations and Office Trip UI/tests.
- Replenishment ERP permission checks, visible purchase outcomes/recovery and
  related independent ERP posting/permission repairs.
- Existing Delivery Note/Purchase Receipt audit-field permission repairs.

The Item feature does not need to be reapplied to retain it. No Item preset or
saved Trip weight is cleared. No live ERP record, stock, User Permission or role
is edited. No rollback schema migration is required.

Unrelated local Google test documentation and untracked handover/output files
are preserved. Git history is not rewritten. These inverse changes are prepared
for a separate rollback commit and normal deployment by the user.

## Verification

- Restored runtime/test paths are byte-identical to the reviewed historical
  versions; the mixed User Manual retains the Item/replenishment sections.
- Item feature installation, code, schema, UI and tests remain byte-identical to
  the pre-rollback checkout.
- **1,033 Python tests passed; 33 framework/site-dependent tests skipped.**
- **215 UI runner tests passed**, including the packed-weight Office Trip checks.
- Python syntax and historical-content/retained-feature checks passed.
- Deployment and live-site verification remain pending. This restores prior
  behavior; the Driver Route permission issue will be reviewed separately.
