# Logistics manual-transfer list correction

## Reproduced display issue

The Logistics panel listed recent submitted Material Transfers, including Kanban-controlled entries,
under **Manual Material Transfer Fallback**. It displayed **Not Started** when no separate
`CFG Kanban Material Trace` existed. Manifest transfers use their own controlled tag movement
feedback, so that label did not describe their ERP posting or receipt status.

The reported examples were `MAT-STE-12353`, `MAT-STE-12352`, `MAT-STE-12347` and `MAT-STE-12340`.
The screenshot shows submitted ERP status; it cannot establish each Manifest's current receipt
state. No live records were inspected or modified for this display correction.

## Implemented behavior

- `cfg_kanban.api.logistics._internal_transfer_summaries` excludes entries with
  `cfg_movement_manifest` set or `cfg_kanban_controlled = 1`, before the existing query limits.
- Draft manual entries remain in the working list (up to 50). The latest 10 submitted manual
  transfers appear in collapsed **Recently Submitted Manual Transfers**.
- ERP status and manual trace status have separate labels. A missing manual trace is **No manual
  tag trace**, never a declaration that the ERP transfer has not started.
- Existing dialog routes, allocation/removal actions, scanner handlers and authorization gates
  are retained. No posting, reservation, tag-location or audit record is changed by the list.
- Actual Manifest work remains under **Open Movement Manifests** / **Recently Completed**. Those
  lists retain their existing responsibility scope and display limits. Older records remain in
  their DocType lists; this change is not a new history engine.

## Local verification

`test_manual_transfer_list.py` executes the actual provider against scoped SQLite query fixtures.
It verifies exclusion of controlled Draft/submitted transfers, pre-limit filtering, manual trace
states, Draft-only scan eligibility, cancelled/other-purpose exclusion, the existing responsibility
gate, and absence of database mutations or per-entry lookups.

`test_manual_transfer_list_ui.cjs` executes the actual list/dialog renderers. It verifies the
collapsed history, distinct ERP/trace labels, existing click routing, submitted/cancelled read-only
messages and escaped display values. These are offline checks, not native ERP acceptance.

Results: 124 related backend tests passed, along with five new list/dialog renderer tests, nine
existing dispatch UI tests and six existing Logistics printing checks. JavaScript syntax checks
passed. No live stock or transaction acceptance is implied by these local results.

The separate existing `test_logistics_foundation` module cannot import in this Mac environment:
`container_contents` requires the uninstalled `frappe` module. This is an environment limitation,
not a passed test. Native acceptance remains pending.

## Development-site check after owner deployment

1. Sign in with an authorized Logistics operator. Refresh the panel after the asset build.
2. Confirm the reported submitted entries have their actual saved `cfg_movement_manifest` or
   `cfg_kanban_controlled` links. Such entries must not appear in the manual fallback.
3. Open the associated Manifest. Verify the actual saved state and submitted dispatch/receipt Stock
   Entries. For a finished Direct Transfer, inspect `state = Received`, `dispatch_stock_entry`,
   per-line received quantities, and the exact tag movement evidence. For Goods in Transit, check
   both submitted outward and receipt entries; an outward submission alone does not prove receipt.
4. Verify a genuine manual Draft entry remains selectable and retains its existing fixed-scanner
   and camera paths. Scan only as part of an authorized dev test; this display check does not
   require a repeat transfer of already submitted stock.
5. Expand **Recently Submitted Manual Transfers**. Check the ERP status and any real trace status
   against their saved documents. A **No Physical Tag** transfer may legitimately have no manual
   trace. The viewer must not describe it as unfinished.
6. Confirm older records and audit history remain accessible through their original DocTypes.

Do not create a second trace, repost a movement, or mark a Manifest received just to clear this
display. If saved ERP, Manifest or tag-location evidence disagrees, investigate that exact record
through its controlled recovery workflow.
