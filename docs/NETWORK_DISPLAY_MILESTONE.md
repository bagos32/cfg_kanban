# Network Display — paired production browser and fleet monitoring

Milestones 1–2 implemented 2 December 2026. Basic paired rendering/refresh is user-reported working. Fleet monitoring is a development implementation, **not full production or Smart TV acceptance**. No operational records or stock are changed by displaying production data.

## What this milestone includes

One public HTTPS URL, `/kanban-display`, outside ERPNext Desk. An unpaired browser sees a five-minute six-digit code and no operational information. Office approval assigns that particular browser to a Company, physical Location and existing Dashboard Profile. The browser then displays production status, Work Orders/Job Cards, targets, good/rejected quantities, available input and upcoming queues. It refreshes without an ERP or Employee login.

Production profiles supported here: **Station Display**, **Plant Queue**, and the read-only projection of **Supervisor Sequence Control**. Supervisor/Operator access modes grant no TV write privileges. The profile must have an explicit Company, 1–50 enabled workstations, and queue depth 1–20. Existing Desk profiles and behavior are preserved. Profile filters, refresh interval, columns, statistics, completed work and alert visibility are reused. Warehouse, Customer, Item Group and Production Line filters retain their existing meaning.

Device settings provide Dark/Light theme, 75–150% text scale, page rotation (5–60 seconds), maximum stale-data age (30–300 seconds, default 90), and optional IP/CIDR restrictions. Screen shape automatically selects portrait/landscape layout. Upcoming work is limited by the profile queue depth; visible work is paginated, including multiple active operations. There is no document navigation, production command, editable quantity or private media on the TV.

The added **Sales Order Delivery Queue** profile also uses this same paired browser; see [its setup and supply definitions](USER_GUIDE_SALES_ORDER_DELIVERY_QUEUE.md). It requires no workstations and shares its provider/renderer with Kanban Floor.

The office page supports registration, profile/layout reassignment, disable/enable, revocation, re-pairing/credential rotation and an allowlisted reload. It also provides Company-scoped fleet summaries, connection colours, automatic refresh, credential warnings and sampled connection history. Hardware acceptance remains pending.

## Before the first live demonstration

1. Deploy this change using the normal CFG-only pull, **migrate**, **build**, clear-cache and restart workflow. No new Python/JavaScript dependencies or Frappe/ERPNext version changes are required. Migration adds four app-owned DocTypes, the office page and workspace link; it does not backfill or change production records. The feature is off by default.
2. Use an HTTPS site with its correct `host_name`. An administrator enables the site setting:

   ```bash
   bench --site site1.local set-config cfg_network_display_enabled 1
   ```

   Refresh/restart through the site's usual configuration workflow. This setting grants no device access by itself.
3. If a reverse proxy supplies client IPs, configure `cfg_display_trusted_proxies` with **only the actual proxy addresses**, as a comma-separated or newline-separated string. Example for a local proxy only: `127.0.0.1/32,::1/128`. Check the real deployment before copying an example. Do not list the whole factory network as trusted proxies. Untrusted `X-Forwarded-For` headers are ignored. Without this setting, network rules and rate limits use the direct socket address, which may be the proxy. Apply additional TV VLAN/VPN/firewall restrictions where appropriate.
4. Open **CFG Kanban Dashboard Profile** as the office authorizer. Create an active Station Display profile with the production Company and selected workstations. Start with refresh 30 seconds, columns 2 or 3, queue depth 5. The authorizer needs native read access to the Company, Profile, selected Workstations, Cycles, Masters, Process Executions, Dispatch Queue, Items, Work Orders and Job Cards. Customer/Production Line filtering additionally needs the referenced Sales Order access. No permissions are automatically broadened.
5. Open **CFG Kanban → Kanban Setup and Authorization → Network Display Manager**, or search **CFG Kanban Display Manager** (`/app/kanban-display-manager`). Existing **System Manager** or **Manufacturing Manager** roles manage displays, within their native Company/read permissions. The authorizer's scope is the ceiling for the display; disabling the authorizer or removing their permissions stops the display.
6. On a separate browser/TV, open `https://YOUR-SITE/kanban-display`. Do not log in. Keep the pairing code visible.
7. In Display Manager leave Existing Display empty, enter that code, Device Name, Company, physical Location and Dashboard Profile. Click **Register New Display** within five minutes. The display automatically loads its assigned production view.
8. Make a legitimate production change through the existing test operator workflow. Confirm the TV updates after its refresh/cache interval (normally within 30 seconds). **Do not change records merely to make the screen look correct.**

## Registering several physical TVs

Keep each TV's `/kanban-display` page open. Each independent browser has its own code and private cookie; a shared IP never selects or transfers authorization.

1. In Display Manager choose **New Display**. This clears the previous TV's identity/code/replacement intent while retaining Company, Profile and layout defaults.
2. Enter the code visible on that physical TV, a distinct Device Name (for example, Packing TV 1) and its physical Location. Leave Existing Display empty and the replacement checkbox unchecked.
3. Click **Register New Display**. Check that this TV loads the expected profile and shows its own Device Name/Location in the footer. Other waiting TVs must remain on their own codes.
4. Choose **New Display** for the next TV and repeat. The previously approved TV must remain active. Separate physical TVs do not need to be closed or paired one at a time.
5. Reserve **Re-pair Existing Display** for a deliberate browser/hardware replacement or credential renewal. Select that exact existing record, enter the new browser's code, check the explicit replacement confirmation, and provide a reason. Its old browser is then intentionally revoked. Without that explicit confirmation the server rejects replacement.

Tabs/windows of the same browser profile share cookies and represent one registered display. A copied browser profile also copies browser identity; independent physical TVs should use independent browser installations. Entering the wrong physical TV's code still targets the owner of that code, so verify the code and assigned name/location.

Offline checks cover distinct cookie jars and shared-IP setup, but actual multi-TV acceptance and native simultaneous database races must still be recorded on the test site. The Guest delegated-read fix must be deployed too; it is independent of pairing ownership.

## Daily administration

Select a row or Existing Display, change its saved settings, enter a reason and click **Configure**. The next protected refresh obtains the new configuration. Profile edits also take effect without visiting the TV.

- **Disable / Enable:** pauses/restores a still-valid credential; cannot restore a revoked/expired one.
- **Revoke / Require Re-pair:** immediately invalidates the credential on subsequent protected requests. An offline browser clears its last data by its stale-data deadline.
- **Reload:** requests a normal page reload at the next authenticated refresh. No arbitrary code or remote-control command is supported.
- **Rotate / renew:** request a new code on the same browser, select the existing Display in the office, enter the new code and a reason, then check **I intend to replace this existing Display browser** and click **Re-pair Existing Display**. Old credential hashes are revoked and the audit retained. Credentials last 30 days; seamless renewal is deliberately not implemented in this milestone.
- **Refresh Displays:** updates the office fleet immediately. It also refreshes every 15 seconds while the manager page is visible, with backoff after failures. Refreshing preserves unsaved setup fields and pairing codes. See the status definitions below; server contact alone no longer qualifies as Online.

If a paired display shows **Authorization Required**, keep the existing pairing. The office should review the assigned Profile, Company and approving user’s native read access. Do not grant ERP roles to Guest or keep issuing new pairing codes to resolve a read-access problem.

Once registered, return to the same URL after browser restart. Persistent cookies must be enabled. Clearing cookies, incognito session closure, another browser/profile or a factory-reset TV requires pairing again. A browser credential identifies a browser installation, not physical hardware. Do not copy browser profiles between displays.

## TV shows no work while the office floor has jobs

A Frappe v15 field-permission issue can produce this symptom even with the same
Company/Profile and an Administrator approval. Native query construction can use
the correct approving user while its later field filter defaults to the current
Guest session. The query then loses production links/quantities, so the read-only
projection cannot assemble the job cards and shows zero work.

The display reader now checks every requested column using the approving user's
native **Read** field rights explicitly. It accepts only plain named columns of
one DocType; aliases, joins, wildcards and expressions are rejected. Native role,
Company, record and permission-query conditions remain active. A missing required
field right rejects the read rather than silently stripping its column. Guest's
roles and the HTTP session are unchanged.

The shared snapshot cache generation is advanced so an old empty snapshot is not
reused after deployment. This correction has no schema/dependency changes. Deploy
and restart through the normal CFG workflow, then refresh the TV page. Keep its
existing pairing. Compare both views using the same Company/Profile, selected
stations, completed-work filter and queue depth. The TV rotates/paginates cards;
compare all its pages, not only the currently visible panel.

If a permitted office user sees a different scope than the approving user, their
views can still differ legitimately. Review the Display's approving user and
native permissions; do not give ERP document access to Guest to make it match.

## Fleet monitoring and connection history (milestone 2)

After this update, run the normal CFG-only **migrate, build, cache clear and restart**. Migration adds read-only health fields to the existing Display Device, an index for per-device history, and the minute monitoring job. No dependency, Frappe/ERPNext version, production-document or stock changes are required. Keep the existing site switch, approved profiles and paired cookies. Reload Display Manager **and each TV page** to load the new code; older TV code can display data but cannot send screen acknowledgements and will show Stale / waiting for acknowledgement.

Open **CFG Kanban Display Manager**. The top pills count registered Displays, each connection state and credentials expiring within seven days. Filter by **Company**, **Profile**, **Location contains** or **Connection Status**. Summary counts use the Company/Profile/Location scope; the Status filter narrows table rows without hiding the other status counts. All counts, rows, history and configuration remain limited by the current office user's native permissions. Only System Managers see the count of unassigned, unexpired browser codes, and only with no Company/Profile/Location filter; codes and browser identities are not listed.

The list has 50 rows per page, with Previous/Next controls. A structural scope is capped at 2,000 Displays with a visible warning to narrow the filters. This milestone's background monitor supports at most 2,000 registered Displays per site. Page/tab hiding pauses manager refresh. A failed poll clears potentially outdated readings; normal connectivity failures preserve unfinished form edits. A confirmed permission rejection clears the selected setup/history too.

| Colour / status | Meaning and next action |
|---|---|
| Green · Online | Recent authenticated contact and a fresh snapshot acknowledged by the browser after rendering, under its current assignment. |
| Red · Offline | No recent authenticated contact. Check network, browser, standby and server reachability; this does not prove the physical TV is off. |
| Orange · Stale | Contact continues but current data has not been acknowledged, is too old, the page is hidden, rendering failed, or settings changed. Read the row's diagnostic. |
| Blue · Pending | Newly approved browser has not connected yet (five-minute grace), or an older record is explicitly awaiting pairing. |
| Gray · Disabled | Display paused by office, or the site's display switch is off. |
| Red · Revoked | Browser authorization deliberately revoked. Use explicit re-pairing for a replacement. |
| Red · Expired | The credential expired. Use explicit re-pairing to renew. |
| Orange · Authorization Required | Review approving user, profile/Company access, or allowed network. Keep the pairing while correcting access. |

**Last Server Contact** is the time the server handled an authenticated display request. **Browser Screen Update** is the server time a device-bound render acknowledgement was accepted. **Snapshot** is the aggregation time of the data it acknowledged. These are different measurements; receiving an HTTP response is not proof of a rendered screen or visible physical panel. Browser-supplied clock timestamps are not used. The Offline deadline is at least 90 seconds, otherwise three times the last delivered refresh interval, capped at two hours. The separate stale-data deadline still clears TV production details after its configured 30–300 seconds.

Select a Display to inspect its connection and administration history below the setup form. History has 25 rows per page, actor, server time, outcome and sanitized diagnostic. Use the existing Configure / Disable / Enable / Reload / Revoke / Require Re-pair controls with a reason. The expiry pill warns seven days before the existing 30-day credential expires; renewal still uses explicit re-pairing. No automatic approval or silent credential renewal is introduced.

The existing scheduler and workers must run for **Connection State Observed**, **Display Diagnostic** and saved health fields to update. The minute job samples Redis, records observed changes and saves a summary at most every five minutes for unchanged devices. Brief interruptions between samples may not appear in history. The manager's live readings use Redis even between samples; the standard Display Device form shows the last persisted summary. No scheduled job means no durable connection history, even if live refresh is working.

Steady successful refreshes piggyback the previous screen's acknowledgement on the next data poll. First rendering and recovery send one immediate acknowledgement. Hidden/stale/render-error reports are small metadata calls. None creates operational records. Device-bound receipts are short-lived, cannot retrieve data, cannot be reused to extend freshness, and are rejected after authorization/configuration changes. Runtime persistence alone does not invalidate receipts.

Health metadata expires from Redis after 24 hours and falls back to the last persisted summary. The last client IP is diagnostic only, expires after ten minutes and is never saved by this monitor to SQL. A Redis outage/restart may temporarily require fresh acknowledgements. Sanitized observed events stay in the existing immutable Display Event history; this milestone introduces no automatic history deletion. Raw exception text, browser credentials, response snapshots and IPs are not written to that history. Existing server error logging remains separate.

## Security and data behavior

The six-digit code cannot retrieve a credential or dashboard by itself. Approval is bound to the originating 384-bit pending cookie. Its secret becomes the approved browser credential on claim; only SHA-256 hashes persist server-side. Pending and persistent cookies are host-only `__Host-` cookies with Secure, HttpOnly and SameSite=Strict. Neither raw credential is exposed in JavaScript, URLs, logs, DocType fields or browser storage. Pairing codes are not authentication secrets and may be held in the protected pairing record. Supporting Pairing/Credential DocTypes have no ordinary DocType permissions. Device/audit writes use internal guards; generic record editing cannot authorize a display.

Approval/claim use native current locking reads; code and pending/token hash uniqueness prevent duplicate registration. Pairing, polling and office approvals are rate-limited. Only same-origin HTTPS POSTs are accepted by device endpoints. The default is 60 new pairing requests per client IP per five minutes, so a group of factory TVs behind one NAT/proxy can obtain codes together. An administrator may set `cfg_display_pairing_ip_limit` between 3 and 120. Existing unexpired browser requests reuse their own code without taking another slot. Office approval attempts remain limited to ten per office user per five minutes. Active displays use separate device limits, jitter and bounded backoff.

The display cookie is accepted only by these display endpoints. It is not an ERP session, API key or operator login, and cannot authorize generic document/API writes. Configuration is server-assigned; callers cannot supply a different Company/profile to the data endpoint. Production views return no private images, financial/customer details, Employee identities or full ERP documents. The explicitly selected Sales Order Delivery Queue additionally shows permitted SO/customer/Item/date/quantity data. It returns no prices, account balances, addresses or ERP document bodies.

Production aggregation reuses the existing dashboard calculations and **pure** dispatch overlay. It does not call the existing floor's write-on-read queue maintenance. Cache keys include site, Company, complete profile/revision/filters and approving authority. Each delivery rechecks native source row and field permissions, including on warm caches. Permission rejection clears the screen rather than delivering a stale authorized projection.

Snapshot timestamps refer to actual aggregation, not each poll. Shared snapshots live for 10–30 seconds. Browser data exists only in memory. Failed refreshes show reconnecting/stale; the maximum stale deadline removes production details, including during disconnection. Hiding/leaving the page also clears the DOM. Responses are no-store and the page has a restrictive content policy. Revocation takes effect on the next authorization check; offline revocation cannot signal a disconnected TV before its local deadline.

Audits retain registration, authorization, claim, rotation, configuration, disable/enable, revocation and reload with actor/time/reason. Known-device authorization rejections are coalesced to one sanitized event per failure kind per five minutes. Normal polls create no SQL heartbeat/audit/business writes. The minute monitor writes only app-owned Display metadata and sanitized observed events, as described above. Unknown credentials return no device identity; their attempts are rate-limited rather than creating a database event each time.

## Acceptance boundary

Run [TEST_NETWORK_DISPLAY.md](TEST_NETWORK_DISPLAY.md) on a development site before any broader rollout. Offline tests do not establish Frappe migration, Redis serialization/locking, native role filtering, HTTPS cookie transport, proxy correctness, actual production changes or TV-browser compatibility. Hardware startup/full-screen/power management remain browser/TV responsibilities. Older browsers without ES2017, CSS Grid/custom properties and modern cookie support are not accepted by this milestone. No PC or external box is required for a compatible browser; that compatibility must be demonstrated on the chosen TV.

L1 same-Company Transfer Kanban remains partially tested; this display demonstration does not close that separate production gate.

After deploying this multi-TV update, reload Display Manager as well as the TV page so the separate New/Register/Re-pair controls are loaded. Older manager code cannot replace an existing browser without the new explicit confirmation flag.
