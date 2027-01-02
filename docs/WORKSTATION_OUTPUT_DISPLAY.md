# Washing Workstation — output waiting to bundle or receive

## Finding and repair

The existing operator **Bundle / Tag Finished Output — Pending ERP** action already calculates
the final-operation good quantity, ERP-received quantity, outstanding declarations and remaining
quantity. Its settings and controls are in `services/output_declarations.py`.

Station Display / Plant Queue previously read only Process Executions. With **Show Completed** off,
completed Washing work disappeared even when its finished output still needed physical bundling.
Turning Show Completed on retained the execution card, but did not calculate an unbundled balance
or show the pending Manufacture documents. This was a display integration gap, not a missing operator setting.

The repair adds a separate, read-only **Output next actions** section to Station Display, Plant Queue,
Supervisor Sequence Control and their paired Network TV projection:

- **Waiting to bundle / tag:** the reported balance that has not been received or declared.
- **Waiting for Manufacture receipt:** physical bundles already declared but not yet posted to ERP.
- **Manufacture Draft awaiting submission:** the exact Draft reference is shown.
- **Receipt feedback pending / evidence needs review:** a submitted, cancelled, inaccessible or
  mismatched linked receipt is not described as an ordinary unsubmitted Draft.

The cards show Item, quantity/UOM, Work Order, declaration/receipt reference and physical tag/bin
when recorded. Bundling cards also show final-operation good, ERP received and declared pending ERP.
They stay visible independently of **Show Completed** and **Queue Depth**. TVs paginate all pending
output cards. Submitted/posted history does not grow this action list.

These cards are separate from dispatch entries and production KPIs. They do not reorder work,
create a declaration, reserve a tag, post ERP stock or authorize bundling. The actual operator action
still checks exact production tranches, certificate data/expiry, Batch, tag/bin compatibility and permissions.

## Settings for Washing

After the normal code update/migration, build and browser reload:

1. Open the **Production Kanban Master** for the washed finished Item.
2. Keep **Enable Station Output Declarations** enabled. Set **Output Packing Workstation** to the
   real Washing/bundling workstation if this physical work happens there. This existing setting is
   particularly important when ERP's final Job Card uses another workstation. When blank, the normal
   final Job Card workstation determines where reported output belongs; the display does not guess.
3. Check that the existing **Workstation Queue Card** has that **Current Station** and the correct
   **Queue Company**. Operators continue scanning this Card and using the existing Bundle / Tag action.
4. Open the relevant **CFG Kanban Dashboard Profile**. Select **Station Display**, **Plant Queue** or
   **Supervisor Sequence Control**, set Company, and enable the Washing row in **Selected Workstations**. Set **Column Count = 1** for a Washing-only screen; use more columns for multiple stations.
5. Leave the new **Show Output Bundling / Receipt Next Actions** checked (default enabled). **Show Completed**
   may stay off. Queue Depth continues to control upcoming executions only.
6. Review any Warehouse, Item Group, Customer or Production Line filters: a saved filter can legitimately
   exclude this Work Order. The reader must also have native read access to the underlying production
   documents. The display never substitutes a broader shared-terminal or worker identity.
7. Open **Open Saved Screen**. For an existing paired TV, use the corresponding approved Company/Profile
   and let it refresh; reload its browser after installing the frontend update.

For example, final good **100**, ERP received **0** and pending declarations **25** show **75 Nos waiting
to bundle/tag** and a separate **25 Nos awaiting Manufacture**. If those 25 are posted and the remaining
75 are declared, the unbundled card disappears and the 75-piece receipt action remains. A 10-piece
certification claim against a 75-piece declaration never changes the declaration's receipt quantity.

Multiple progress tranches and partial/top-up bundles use cumulative declaration quantities once.
The display's aggregate waiting balance is not a promise that different expiries or certificate groups
can share a bin. The existing operator preview still requires compatible exact source tranches.

## Audit of other current display features

This matrix distinguishes implemented settings from genuine Station Display gaps. It is based on
the repository, not an inspection of a live server or its saved profiles.

| Feature | Current display integration | Setting / next step |
|---|---|---|
| Active/paused operations and upcoming dispatch | Existing Station Display, Plant Queue, Supervisor Sequence Control and TV | Selected Workstations, Queue Depth, Company and saved filters; Supervisor access is required for dispatch controls |
| Output waiting to bundle/tag after final operation | Added by this repair | Production Master output declarations + Output Packing Workstation; Dashboard **Show Output Bundling / Receipt Next Actions** |
| Partial Manufacture and grouped/top-up output declarations | Added to output next actions | Uses the existing Work Order produced quantity and cumulative declarations; no new production setting |
| Declared output / Manufacture Draft not submitted | Added to output next actions | Same checkbox; exact declaration/receipt links remain visible until feedback posts |
| Operation allocation mirrors sharing one Job Card | Already deduplicated for production totals | Keep existing allocation/dispatch setup; follow-ups are not added to Good/Target totals |
| Resource/Hopper fill, QC, emptying and cleaning readiness | Existing **Process Synchronization Board**, not the execution queue | Configure Company, resource selection, status rules and Next Action columns in that Profile type |
| Service Tasks, overdue work and verification | Existing **Service Task Floor** | Configure task/status/assignment/date filters and visible columns in a Service Task Profile |
| Sales Order delivery queue | Existing **Sales Order Delivery Queue** | Configure order filters, horizon, columns and production visibility there |
| ERP Stock Balance, Safety Stock and Company abbreviations | Existing **Stock Balance** | Configure approved Companies/Warehouses/Items, columns, Safety Stock highlight and Company abbreviations; this remains ERP stock, not pending output |
| Cycling several saved screens | Existing **Profile Sequence** | Add the Station, resource, task or stock Profiles to Sequence Entries in order; TVs also need the saved scope approved |
| Standalone Certificate Runs / Repack waiting for submission | Not a current Station Display data source | Use the Certificate Card / Pending Settlements today. A future station integration needs explicit operation-to-workstation routing; no such mapping was added in this repair |
| Finish Once, automatic settlement failures and earlier shared-tag increments | Existing Pending Settlements workflow, not workstation tiles | Use Pending Settlements / History and the Master posting policy; no Dashboard checkbox currently adds these Run queues |
| Material Run unposted consumption / reservation owners | Existing Reservations / Consume Pending inspection, not workstation tiles | Scan the Card/bin/tag and inspect those controlled records; no automatic release from a TV |
| Supervisor short-close requests and replanning | Existing controlled short-close workflow, not station next-action tiles | Use its existing Supervisor action; the display does not adjust the original Work Order target |
| CMD bag data, printed Item Barcode checks, certificate inheritance and scanner popup layouts | Operator workflows, not unattended display commands | Keep the existing Card/Master/Certificate Type setup. TVs should show work status, not reproduce entry/approval controls |
| Full Genealogy / stock certificate inspection | Existing authorized tag/bin inspection and printable genealogy | Use the scanned identity and authorized native/Employee access; unrelated to a workstation queue Profile |
| Back-to-Back Order to Make finance/route setup | Separate order-to-production workflow | Use its pilot setup guide and route/finance settings; no new station action is implied |

## Read safety and acceptance

Both Floor and TV read the same projection through their native authorizing user. Company and saved
filters remain in force. No prices, Employee credentials, operator sessions or private certificate evidence
are exposed. TV caches retain the union of all read dependencies and recheck row/field permissions on
every delivery, including parent Work Orders. Failed/stale Floor refreshes clear the old displayed facts.

Automated coverage checks completed Washing output with Show Completed off, final Job Card scope,
dedicated packing stations, repeated operations, partial receipts, other-station declarations, cumulative
top-ups, posted/cancelled receipts, opt-out, scope rejection, warm-cache revocation and complete TV paging.
Native ERPNext and physical-scanner acceptance remain pending.

On dev, record the deployed revision and test with a normal authorized user:

1. Complete final Washing progress for 100 units; keep its Manufacture unsubmitted. Confirm the
   Workstation display shows the correct waiting balance even with Show Completed off.
2. Declare 25, then partially bundle/top up another declaration from compatible tranches. Confirm each
   unit appears in the correct waiting stage once. Verify another station's declarations reduce the total.
3. Prepare the exact Manufacture Draft and confirm its reference/state. Submit through the normal
   workflow; confirm the pending receipt card clears after Kanban feedback, and ERP stock changes once.
4. Use Queue Depth 1 and several declarations; confirm no output action is hidden and the paired TV
   cycles every page in landscape and portrait.
5. Verify Company/filter restrictions and revoked read access on a warm TV cache. Disconnect/reconnect
   the Floor and TV; old quantities must not remain presented as live.
6. Scan the Workstation Queue Card and execute Bundle / Tag with the original hands-free controls.
   Verify exact-tranche, quantity, certificate/expiry and tag/bin gates are still enforced.
