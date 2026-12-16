# Combined Dashboard Profiles — Profile Sequence

Implementation base: **321c039**. Owner commit/deployed revision: **Pending**.
This increment runs in the signed-in **Kanban Floor** browser, including Stock
Balance. It reuses the existing Dashboard Profile providers and renderers.

## Create a combined profile

1. After the owner runs the normal migration/build/cache/restart sequence, reload
   **CFG Kanban Dashboard Profile**. There is no new external service or Python
   environment. Migration adds a Profile view and child table; it does not copy
   dashboard transactions, alter stock, or replace existing profiles.
2. Confirm that the individual source profiles already work in **Kanban Floor**.
   Set their Item/Company/Warehouse filters, selected columns and rows/tiles per
   page. Those settings continue to determine what each screen shows.
3. Create a **new CFG Kanban Dashboard Profile**. Give it a distinct **Profile
   Name** (`profile_name`), for example `Combined — Finished Goods`, enable
   **Active** (`active`), choose **View Type** (`view_type`) = **Profile Sequence**,
   and keep **Access Mode** (`access_mode`) = **Read Only**.
4. Under **Combined Profile — Sequence** (`sequence_section`), add rows in
   **Profiles to Cycle (display order)** (`sequence_entries`). Each row is a
   **CFG Kanban Dashboard Sequence Entry** with:

   | Field | Internal name | Meaning |
   | --- | --- | --- |
   | Dashboard Profile | `dashboard_profile` | An active individual Dashboard Profile. |
   | Seconds per Page | `page_seconds` | 5–300 seconds for every page in this profile; default 15. |

5. Drag the rows into the desired order. Use 1–20 entries. A profile may appear
   in several combinations, or in several rows of one combination with different
   durations. A sequence cannot select itself or another Profile Sequence.
6. Save and choose **Open Saved Screen**, or open **Kanban Floor** and select the
   combined profile in **Display Profile**. Its URL remains
   `/app/kanban-floor?profile=<combined profile name>` throughout playback.
7. Create another new **Profile Sequence** with another name and different rows
   whenever a different combination is needed. Each saved combination has its
   own order and timing. Opening one does not change another or edit its sources.

The wrapper hides single-view filters, refresh, statistics and workstation
controls because those are configured on each source profile. The original
profiles retain their own settings and remain directly usable.

## Playback example

| Order | Source | Its current pages | Seconds per Page |
| --- | --- | ---: | ---: |
| 1 | Stock Profile 1 | 5 | 15 |
| 2 | Stock Profile 2 | 2 | 15 |

Playback is:

`Profile 1 pages 1 → 2 → 3 → 4 → 5 → Profile 2 pages 1 → 2 → Profile 1 page 1 …`

This example takes approximately 105 seconds per cycle, plus time loading the
next source. There is no fixed total duration per profile that cuts off its later
pages. The first page gets its full dwell after the screen/assets render.

The banner shows the combined name, source position/name, current page/total and
seconds per page. **Pause Sequence** holds the page while its data continues to
refresh. **Resume Sequence** starts a fresh dwell interval on that page. Existing
Previous/Next Page buttons remain available for list views; using them restarts
the current page's dwell interval.

The actual renderer determines the page count. Stock Balance, Sales Order Delivery
Queue, Service Task Floor and Process Synchronization use their existing list/tile
pagination. Existing station and Logistics Floor views currently present one
Floor screen each, so each occupies one sequence page. A tall screen is not
automatically scrolled. Set source rows/tiles per page to fit the monitor, or pause
when reading a long screen. An empty result still occupies one page before moving
to the next profile.

## Refresh, dialogs and changes

- Each source keeps its own refresh interval and caches. Refreshing data does not
  reset the sequence to the first page or restart the dwell clock. Only the active
  source's operational data is loaded; the other selected profiles supply small
  permission-checked metadata, not prefetched stock/production datasets.
- Page counts follow current filtered results. If a refreshed result shrinks below
  the current page, the last current page is shown, then playback proceeds. If it
  grows, the remaining current pages are visited before the next source.
- Opening Stock Warehouse Breakdown pauses refresh and rotation. It uses the exact
  active **source** profile, not the combined profile, and retains that source's
  snapshot token, Company and Item checks. Close the dialog to refresh and resume.
  Other visible modal dialogs also hold automatic page advancement.
- A hidden browser tab does not advance. Returning gives the current page a fresh
  dwell. Leaving the Floor page stops its background work and clears sequence
  data; returning reloads the current source under fresh server checks.
- Changing the combination's order/timing or a source Profile's configuration
  restarts the next fresh cycle at its first entry/page. Ordinary stock, progress
  and task data refreshes do not reset playback.
- A refresh/access/asset failure clears old quantities and pauses advancement.
  The Floor retries after 30 seconds; **Refresh** can retry sooner. It never
  silently skips an unreadable or inactive selected profile. Fix the saved setup
  or current native access before resuming. Source staleness limits remain in
  force, and all sequenced screens have a bounded freshness watchdog. An expired
  snapshot is cleared, including any open stock detail.

## Access and scope

The viewer uses their existing signed-in **ERPNext Desk** identity and Dashboard
entry role. Native Read of the combined profile, its Table/child fields and every
selected source Profile's metadata is required. The active source is then read
through its normal API/provider with its original Company, Warehouse, Item, source
field and role checks. A sequence grants no new data authority and does not invoke
Kanban mirrored roles or create User Permission records.

Even if a source uses Supervisor mode when opened directly, sequence responses set
**Read Only** and disable dispatch controls. Task/production/stock actions continue
through their existing authorized operational interfaces. No start, assignment,
approval, dispatch sequence write or stock posting is performed by playback.

Version 2.72 adds paired-TV playback through explicit Device **Approved
Companies**. The TV can combine Stock Balance and supported Sales/Service/
production/resource sources from those Companies, completing every page before
switching. Desk-only source types remain excluded. There are no TV pause, drill
or operational controls. Existing TVs stay primary-only until office review.
Follow [multi-company TV setup](USER_GUIDE_NETWORK_DISPLAY_COMPANIES.md) and
[TV acceptance](TEST_NETWORK_DISPLAY_COMPANIES.md).

Record native-site results in [the acceptance guide](TEST_DASHBOARD_SEQUENCES.md).
