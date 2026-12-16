# Paired TVs — Approved Companies, Stock Balance and Profile Sequence

Implemented 16 December 2026. Uses the existing Browser Pairing and
`/kanban-display`; no operator login, API key or new external service is needed
on the TV. Complete the normal owner-run migration, asset build and cache/restart
before configuring the new fields. Live-site/physical-TV acceptance is separate
from the automated demonstration.

## Example: Sales and Stock from two Companies

A TV can display Sales profiles from either Company and a Stock profile combining
both. Its Primary Company identifies the administrative owner; it does not
silently authorize the other Company.

1. Sign into Desk as the office user who will approve the TV. This user needs
   **System Manager** or **Manufacturing Manager**, native Read of the Device and
   selected Dashboard Profiles, and native Read of every approved Company and
   each selected source's required fields/records. Kanban mirrored roles are not
   used for TV authority. Do not log this user into the TV.
2. Configure the individual **CFG Kanban Dashboard Profile** sources first:
   - Sales A: **Sales Order Delivery Queue**, Company A, its saved filters and
     columns; Sales B can be another profile for Company B.
   - Stock A+B: **Stock Balance**, **Read Only**, explicit **Stock Companies**
     (`stock_companies`) A and B, and their selected or explicitly All Eligible
     Warehouses. Choose **Stock Items** (`stock_items`), columns and optional
     **Use ERPNext Company Abbreviations** (`stock_company_abbreviations`).
     The actual Stock Company rows authorize the stock scope; a blank optional
     Profile header Company is supported. If that header Company is filled,
     it must also be approved.
   - Check each source in signed-in Kanban Floor. Stock quantities are native
     posted Bin On Hand, by Item Stock UOM, including untagged stock. Safety
     Stock is the Item threshold shown once against Combined On Hand.
3. To rotate sources, create another named Dashboard Profile:
   **View Type = Profile Sequence**, **Active**, **Read Only**. Add 1–20
   **Profiles to Cycle** (`sequence_entries`), in display order. Each row links
   its `dashboard_profile` and **Seconds per Page** (`page_seconds`, default 15,
   whole seconds 5–300). Example: Sales A, Stock A+B, Sales B.
   The optional Sequence header Company can be blank. If filled, approve it too.
4. On the TV browser, open your site's HTTPS `/kanban-display`. Record its
   current six-digit pairing code. Use a separate browser profile/device for
   each physical TV; tabs in one browser profile share the same cookie identity.
5. In Desk, open **Network Display Manager** (`kanban-display-manager`) from
   **CFG Kanban → Setup and Permissions**. Choose **New Display**.
6. Enter the TV's code, name and physical location. Set **Primary Company** to
   the administrative owner, for example A. In **Approved Companies**, select
   **both A and B**. The primary must be included. Up to eight distinct
   Companies are supported. New registration with an empty selection defaults
   to the Primary Company only; it never means all Companies.
7. Choose the individual Stock profile or the combined **Profile Sequence** in
   **Dashboard Profile**. The controlled picker checks supported active sources
   against the full approved Company list. No need to duplicate the Device for
   the second Company. Several named combinations and several TVs may reuse
   the same individual profiles.
8. Choose theme, text scale, stale limit and, for a single profile, page rotation.
   Click **Register New Display**. Approval validates every selected source's
   read scope. The originating browser claims its own credential and starts
   displaying; other TVs' codes/credentials remain separate.
9. Watch one whole cycle. A source with five pages followed by one with two
   shows **A1 → A2 → A3 → A4 → A5 → B1 → B2 → A1**. The footer identifies the
   combination, source position and source page. A source's own saved filters,
   columns, headings, refresh interval and TV page capacity still apply.

The TV has no Stock warehouse breakdown, task/production actions, dispatch
controls, Employee details or private evidence links. Company quantities are
plain text. Dense or portrait TV lists adapt to labelled cards so many Company
columns do not become unreadably narrow; saved column order is preserved. Use
Company abbreviations or fewer visible detail columns for distant viewing. For warehouse detail, use signed-in Kanban Floor with its existing
native permissions.

## Change an existing TV without pairing again

1. Select the Device in Display Manager (the fleet Company filter is the Primary Company).
   The editor loads its saved Approved
   Companies through the controlled configuration endpoint. Fleet health polling
   preserves unfinished editor changes and pairing codes.
2. Adjust Approved Companies and/or Dashboard Profile. Keep Primary Company
   unchanged; it is not editable through Configure. Include every single-Company
   source's Company and every Stock Company's saved Company, plus any nonblank
   root/Stock header Company.
3. Enter **Reason for Change / Replacement**, then click **Configure**.
   The logged-in manager becomes the current approving authority. Every selected
   source is revalidated before saving. Audit history records the reason and
   approved Company IDs. The cookie stays paired; old render receipts no longer
   establish current screen health under changed authorization/settings.
4. The TV switches on its next refresh. Use **Reload** if replacing old cached
   browser code after deployment. Disable/Revoke still takes effect on the next
   authenticated request. A browser already showing data clears it at its bounded
   stale expiry if it cannot contact the server.

Re-pairing is for browser/hardware replacement. It still requires the existing
Device, same Primary Company, replacement confirmation and a reason. It revokes
only that Device's old browser credential. It is not needed to approve a second
Company or change a profile. Existing credential expiry/renewal remains unchanged
(30 days from registration/re-pair).

## Exact implemented configuration

| Record / field | Meaning |
| --- | --- |
| `CFG Kanban Display Device.company` | Required **Primary Company**, administrative owner. |
| `approved_companies` | Controlled Table MultiSelect **CFG Kanban Display Company** with required child `company` Link to Company. Canonical distinct scope, maximum eight, including primary. |
| `company_scope_hash` | Hidden, system-maintained hash of the approved list. Client settings cannot set it. Binds receipts and rejects unreviewed child-list changes. |
| `dashboard_profile` | One assigned root Profile. It can be an individual supported view or Profile Sequence. |
| `authorized_by` / `authorized_on` | Current office approving native user and approval timestamp. Never an operator identity or TV ERP login. |
| Display Manager **Approved Companies** | Native MultiSelectList editor; saves through register/configure only. Blank legacy Device records resolve to primary-only; no automatic scope expansion or backfill. |
| `sequence_entries` | Existing Profile table **CFG Kanban Dashboard Sequence Entry**. Sources may repeat, but nesting and self-selection are refused. |

Supported TV sources: **Station Display**, **Plant Queue**, **Supervisor Sequence
Control**, **Sales Order Delivery Queue**, **Service Task Floor**, **Process
Synchronization Board**, and **Stock Balance**. A **Profile Sequence** can combine
these sources. Other Desk-only dashboard types cannot be silently skipped or
included in a TV sequence.

## Security, freshness and performance

Every data/health request validates the hashed HttpOnly device cookie, site
switch, same-origin HTTPS requirements, expiry, network restriction, Device
state, and enabled approving user's manager authority. The HTTP session stays
Guest; the server delegates explicit native Read queries under the approving
user without switching identities, ignoring native query permissions or issuing
operator authority. Direct ERP forms, reports and Desk Stock drill permissions
are unchanged.

Each request checks the full Approved Companies list, root and selected source
Profile metadata and saved Stock Company scopes. The current source and the
previous receipt's source then use their existing native row/field/Company
checks. Missing required Company/Warehouse/Bin or an explicitly selected Item
fails closed. An unfiltered Stock list still follows its native Item visibility;
changed readable membership invalidates the previous receipt. A sequence cannot
request an arbitrary Profile or Company through its cursor.

Render receipts bind Device, approving settings, approved Company hash, source
configuration revision and readable source membership. They prove only a
reported browser render, not that the physical panel is powered on. Business
snapshots stay in their existing shared per-site/authority/profile/effective-scope
caches; devices do not get independent heavy quantity builds. Runtime metadata
queries are bounded; a poll loads business data for the current source and, when
acknowledging a transition, its previously displayed source. Full source
validation is done during office approval/configuration, not as 20 quantity
queries on every TV poll. Receipt/heartbeat telemetry remains in Redis with the
existing sampled SQL health worker.

Source page duration controls rotation; source refresh controls data fetching.
TV requests remain jittered. Switching waits until the current page has had its
full dwell and clears old business content while the next source loads. A failed
source stays selected for retry; it is not skipped. Regular refresh preserves the
page/dwell. Source/sequence revision changes restart at the first source/page.
Stock and sequenced views clear old business data immediately on request failure;
all views clear at stale expiry or authorization rejection. Source data age plus
request time counts against Stock/sequence freshness, bounded by the smaller of
the source and Device stale limits. A page transition cannot extend stock age.

If a profile is missing from the picker, check Active, supported view type,
Read Only where required, its full saved source/Stock Company list and the
approving user's native permissions. An **Authorization Required** screen with
an existing pairing needs office access/configuration review; it does not need
a new pairing code.

See [acceptance and repeatable test commands](TEST_NETWORK_DISPLAY_COMPANIES.md),
[Stock setup](USER_GUIDE_STOCK_BALANCE_FLOOR.md) and
[combined-profile setup](USER_GUIDE_DASHBOARD_SEQUENCES.md).
