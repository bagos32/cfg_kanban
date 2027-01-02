# Genealogy G1: live contents and five latest activities

> Current UI update: [G2 paged History](GENEALOGY_G2_PAGED_HISTORY.md) replaces the Explorer's former full-graph load and hard sixty-second blanking. The original G1/audit history below is retained. Native G2 acceptance remains pending.


Prepared for development testing, 2 January 2027. Native Bench and physical-scanner acceptance
remain pending. Production has not been changed by this implementation.

## What changes

The existing **Logistics → Full Genealogy**, Handling Unit **Explore Material Genealogy** and
`/app/material-genealogy` entry points now open a small **Current Overview** first. The initial
stock scan does not call the existing full genealogy graph or collect unopened history tables.

- A Stock Tag shows its permitted live tag balances, Item/Batch/UOM, expiry, certificate Set,
  compact shared inherited attributes and current origin references.
- An ordinary Logistics Container, Production Output Container or Logistics Quantity Bin shows
  current Loaded members and their actual content-tag balances. Each Item/Batch/fill stays separate.
  The permanent physical identity's own zero is not its contents. The original membership quantity
  is not substituted for a missing live balance.
- Current contents use ten-row pages with **More contents / Previous contents**. No complete total
  is asserted for a partial or restricted page. Duplicate loaded members on a page are flagged
  rather than counted twice. Missing, inaccessible or inconsistent fills say unavailable.
- The five latest permitted **quantity/movement activities** concern the exact scanned identity
  and its current members, including members outside the visible content page. This is not every
  kind of Event/Task history. Another tag's unrelated WO is not expanded on the normal scan.
- Declared/Bound to Draft production output is shown separately as **Pending ERP** and is excluded
  from posted balances. An unactivated registered output label may show an authorized pending
  declaration, without becoming a Stock Tag. Pending certification output keeps the destination
  tag blocked. Displayed tag availability does not authorize a stock operation; its existing
  material, isolation and ERP validation still applies at that operation.
- Standard/Loose WIP bins, dedicated production resources and operation hoppers are not ordinary
  Container Content. G1 does not infer an empty bin or an ERP balance from their physical zero.
  Their controlled load/usage balance is marked unavailable in this overview; use the existing WIP
  workflow. Typed WIP load/usage history and any new source Read policy remain a later reviewed gate.

**Load Full Evidence** remains an explicit action. It retains the existing bounded graph/history,
source projection, related tags and page controls. It can still be a larger request; G1 does not
claim the later G2 filtered History, G3 one-generation trace or G4 date/episode report package is
implemented. No lifetime history is deleted or changed.

## Permissions and sessions

G1 uses the existing Reader and root resolver. Native CFG Kanban Stock User / Driver Route Operator,
existing managers, Company-scoped Employee mirrors, enabled genealogy bridges, private executor
Read, Company/Warehouse/Item/Batch/tag/field restrictions and actual browser binding retain their
existing meaning. No Role, User assignment, DocPerm or permission bridge is changed or added.
Terminals cannot use native manager authority to replace a missing Employee session.

Every scan, current-content cursor, print and native reference is freshly authorized. Current-content
cursors are opaque, short-lived and bound to root/browser/session/scope; they do not contain a
browser-visible stock DTO. The same no-store response headers apply. A current reference does not
open an arbitrary ERP document. Terminals retain reference-only browsing rather than native Form rights.

The scanner stays visible while a read is loading. An initial read failure clears unverified facts
and offers **Refresh / Retry** without removing the operator credential. A technical Full Evidence
failure retains the fresh overview and offers its own retry. Permission/session rejections clear
protected data. Scope checks remain every ten seconds, and displayed facts still expire after
sixty seconds: quantities/history are cleared, while the scan/retry shell remains. Refresh performs
a fresh authorized read. Actual operator inactivity expiry, deactivation and browser mismatch still
require the normal operator identification. There is no automatic session extension from polling.

## Development setup and operator test

1. Have the user deploy this commit to the **development site only**, with the usual user-run
   build/cache/restart workflow. Do not run a migration or restart on production for this test.
   The new providers require no schema or permission migration. Hard-refresh the development
   browser after the new assets are built so the cached Page uses Current Overview.
2. Keep the existing approved User/Employee Company scope and enabled **Allow Material Genealogy**
   bridge. Do not add broad Stock/Manager roles to the terminal. Sign in through the usual operator QR.
3. Open Logistics, scan a real dev Stock Tag/container and choose **Full Genealogy**. Alternatively
   open `/app/material-genealogy` and scan it there. Confirm native/Employee identity is correct.
4. For a Production Output Container, compare the live member HU with the overview. In the audited
   HOLDING TANK 2 example, the physical HU was 0, the membership original quantity 50 Kg and the live
   fill 45 Kg: the overview must use the current live fill, not a fixed expected 45 after later use.
5. In browser Network, a normal scan should call `get_handling_unit_overview`, not
   `get_handling_unit_genealogy`. The current activity list contains at most five permitted rows.
6. Use only the scanner for sections, tag selection, paging, scrolling, Refresh, Camera return and
   Cancel. Verify Enter and Tab each submit once and desktop focus returns without viewport jumping.
7. Explicitly choose **Load Full Evidence**, or scan `CFG:CMD:GENEALOGY_DETAILS`. Review its existing
   related tags/history pages. Scan `CFG:CMD:GENEALOGY_OVERVIEW` to unload that view and return to the
   small current overview. Selecting another tag always reauthorizes a new root.
8. Simulate a development network failure. The scanner/error/retry remains; a technical details
   failure keeps the current overview only while fresh. Wait past the freshness boundary, then
   Refresh: facts must be re-read, not silently restored from an old response. Do not reproduce a
   known freezing full-history case on production for this check.
9. Switch operator in another tab, revoke a test bridge/Company permission, and test expired or wrong-
   browser credentials. Prior data must clear; there is no native terminal fallback. Restore test
   configuration through its normal controlled UI afterwards.
10. **Print Current Overview** fetches fresh bounded HTML containing the visible current-content
    page, pending declarations and five recent activities. It is not a lifetime report. Within an
    explicitly loaded Full Evidence view, **Print Fresh Full Evidence** retains the older report.
    Cancel/clear and Back to Logistics must leave stock, history and reservations unchanged.

## Scanner commands

Print the existing **Read-only Material Genealogy** command group, including the two new labels.
Every suffix below uses `CFG:CMD:`.

| Suffix | Action |
|---|---|
| `GENEALOGY`, `GENEALOGY_REFRESH` | Open the Explorer / refresh or retry current facts |
| `GENEALOGY_DETAILS` | Explicitly load or retry Full Evidence |
| `GENEALOGY_OVERVIEW` | Unload Full Evidence and return to Current Overview |
| `GENEALOGY_SECTIONS` | Numbered Overview, Current Contents, Recent Activity, Full Evidence, current print; loaded legacy pageable sections follow |
| `GENEALOGY_TAGS` | Choose a permitted visible content tag or, within Full Evidence, a related tag |
| `GENEALOGY_NEXT`, `GENEALOGY_PREVIOUS` | Page current contents or the selected loaded evidence section |
| `GENEALOGY_PRINT` | Fresh print of the selected overview/full-evidence view |
| `NEXT_MATERIALS`, `PREVIOUS_MATERIALS` | Page numbered choices |
| `SCROLL_UP`, `SCROLL_DOWN`, `SCROLL_TOP`, `SCROLL_BOTTOM` | Scroll information; restore scanner focus without changing the investigation |
| `CANCEL`, `NEXT_CARD` | Clear investigation, not operator logout |
| `SWITCH_OPERATOR` | Clear prior protected facts and identify the next Employee |
| `CAMERA_CARD`, `HELP`, `LOGISTICS_PANEL` | Camera, Scanner Help, Back to Logistics |

Use `CFG:SELECT:1`–`CFG:SELECT:10` for visible choices. Enter/Tab, camera, safe cancellation and
the existing browser print-dialog interaction are retained. Camera permission/real scanner/kiosk
printing remain native device acceptance, not something adapter tests can certify.

## Code and regression scope

New bounded providers are `genealogy.get_handling_unit_overview`,
`get_handling_unit_overview_print` and `open_genealogy_overview_reference`; they share
`genealogy_overview.py`. The original full APIs are retained. A new overview transport wraps the
existing full transport only for explicit Full Evidence. No stock workflow is invoked by viewing.

Regression commands, from the app checkout:

```bash
python3 -B -m unittest discover -s cfg_kanban/tests -p 'test_genealogy*.py'
node --test cfg_kanban/tests/test_genealogy_client.cjs cfg_kanban/tests/test_genealogy_overview_client.cjs
node cfg_kanban/tests/run_genealogy_overview_browser.mjs
```

The browser runner uses installed Chrome, a temporary local synthetic fixture and no Frappe site.
Set `CFG_PYTHON` / `CFG_CHROME` for the local runtimes if needed. The 10k/100k provider baseline is
synthetic SQLite/permission adapters, not native MariaDB or a production crash reproduction.
Record native dev results in [TEST_GENEALOGY_G1_CURRENT_OVERVIEW.md](TEST_GENEALOGY_G1_CURRENT_OVERVIEW.md).
