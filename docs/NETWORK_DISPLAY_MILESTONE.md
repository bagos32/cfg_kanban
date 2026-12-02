# Network Display — first development milestone

Implemented 2 December 2026. This is a browser demonstration, **not production or Smart TV acceptance**. No operational records or stock are changed by displaying production data.

## What this milestone includes

One public HTTPS URL, `/kanban-display`, outside ERPNext Desk. An unpaired browser sees a five-minute six-digit code and no operational information. Office approval assigns that particular browser to a Company, physical Location and existing Dashboard Profile. The browser then displays production status, Work Orders/Job Cards, targets, good/rejected quantities, available input and upcoming queues. It refreshes without an ERP or Employee login.

Production profiles supported here: **Station Display**, **Plant Queue**, and the read-only projection of **Supervisor Sequence Control**. Supervisor/Operator access modes grant no TV write privileges. The profile must have an explicit Company, 1–50 enabled workstations, and queue depth 1–20. Existing Desk profiles and behavior are preserved. Profile filters, refresh interval, columns, statistics, completed work and alert visibility are reused. Warehouse, Customer, Item Group and Production Line filters retain their existing meaning.

Device settings provide Dark/Light theme, 75–150% text scale, page rotation (5–60 seconds), maximum stale-data age (30–300 seconds, default 90), and optional IP/CIDR restrictions. Screen shape automatically selects portrait/landscape layout. Upcoming work is limited by the profile queue depth; visible work is paginated, including multiple active operations. There is no document navigation, production command, editable quantity or private media on the TV.

The office page supports registration, profile/layout reassignment, disable/enable, revocation, re-pairing/credential rotation and an allowlisted reload. It shows assignment and recent connection/IP information. Full fleet summaries, durable connection history, richer monitoring categories and hardware acceptance remain later milestones.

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
7. In Display Manager leave Existing Display empty, enter that code, Device Name, Company, physical Location and Dashboard Profile. Click **Register / Re-pair** within five minutes. The display automatically loads its assigned production view.
8. Make a legitimate production change through the existing test operator workflow. Confirm the TV updates after its refresh/cache interval (normally within 30 seconds). **Do not change records merely to make the screen look correct.**

## Daily administration

Select a row or Existing Display, change its saved settings, enter a reason and click **Configure**. The next protected refresh obtains the new configuration. Profile edits also take effect without visiting the TV.

- **Disable / Enable:** pauses/restores a still-valid credential; cannot restore a revoked/expired one.
- **Revoke / Require Re-pair:** immediately invalidates the credential on subsequent protected requests. An offline browser clears its last data by its stale-data deadline.
- **Reload:** requests a normal page reload at the next authenticated refresh. No arbitrary code or remote-control command is supported.
- **Rotate / renew:** request a new code on the same browser, select the existing Display in the office, enter the new code and a reason, then **Register / Re-pair**. Old credential hashes are revoked and the audit retained. Credentials last 30 days; seamless renewal is deliberately not implemented in this milestone.
- **Refresh Displays:** updates the office connection list. Online is derived from recent server contact (90 seconds), not a manually editable status or proof that the physical panel is powered on. Heartbeats/IP diagnostics expire from Redis after ten minutes. No successful-render acknowledgement is claimed.

If a paired display shows **Authorization Required**, keep the existing pairing. The office should review the assigned Profile, Company and approving user’s native read access. Do not grant ERP roles to Guest or keep issuing new pairing codes to resolve a read-access problem.

Once registered, return to the same URL after browser restart. Persistent cookies must be enabled. Clearing cookies, incognito session closure, another browser/profile or a factory-reset TV requires pairing again. A browser credential identifies a browser installation, not physical hardware. Do not copy browser profiles between displays.

## Security and data behavior

The six-digit code cannot retrieve a credential or dashboard by itself. Approval is bound to the originating 384-bit pending cookie. Its secret becomes the approved browser credential on claim; only SHA-256 hashes persist server-side. Pending and persistent cookies are host-only `__Host-` cookies with Secure, HttpOnly and SameSite=Strict. Neither raw credential is exposed in JavaScript, URLs, logs, DocType fields or browser storage. Pairing codes are not authentication secrets and may be held in the protected pairing record. Supporting Pairing/Credential DocTypes have no ordinary DocType permissions. Device/audit writes use internal guards; generic record editing cannot authorize a display.

Approval/claim use native current locking reads; code and pending/token hash uniqueness prevent duplicate registration. Pairing, polling and office approvals are rate-limited. Only same-origin HTTPS POSTs are accepted by device endpoints. Three new pairing requests per client IP per five minutes are allowed; shared NAT/proxy addresses may require staggered setup. Active displays use separate device limits, jitter and bounded backoff.

The display cookie is accepted only by these display endpoints. It is not an ERP session, API key or operator login, and cannot authorize generic document/API writes. Configuration is server-assigned; callers cannot supply a different Company/profile to the data endpoint. No private images, financial/customer details, Employee identities or full ERP documents are returned.

Production aggregation reuses the existing dashboard calculations and **pure** dispatch overlay. It does not call the existing floor's write-on-read queue maintenance. Cache keys include site, Company, complete profile/revision/filters and approving authority. Each delivery rechecks native source row and field permissions, including on warm caches. Permission rejection clears the screen rather than delivering a stale authorized projection.

Snapshot timestamps refer to actual aggregation, not each poll. Shared snapshots live for 10–30 seconds. Browser data exists only in memory. Failed refreshes show reconnecting/stale; the maximum stale deadline removes production details, including during disconnection. Hiding/leaving the page also clears the DOM. Responses are no-store and the page has a restrictive content policy. Revocation takes effect on the next authorization check; offline revocation cannot signal a disconnected TV before its local deadline.

Audits retain registration, authorization, claim, rotation, configuration, disable/enable, revocation and reload with actor/time/reason. Known-device authorization rejections are coalesced to one sanitized event per failure kind per five minutes. Normal polls create no SQL audit/business writes. Unknown credentials return no device identity; their attempts are rate-limited rather than creating a database event each time.

## Acceptance boundary

Run [TEST_NETWORK_DISPLAY.md](TEST_NETWORK_DISPLAY.md) on a development site before any broader rollout. Offline tests do not establish Frappe migration, Redis serialization/locking, native role filtering, HTTPS cookie transport, proxy correctness, actual production changes or TV-browser compatibility. Hardware startup/full-screen/power management remain browser/TV responsibilities. Older browsers without ES2017, CSS Grid/custom properties and modern cookie support are not accepted by this milestone. No PC or external box is required for a compatible browser; that compatibility must be demonstrated on the chosen TV.

L1 same-Company Transfer Kanban remains partially tested; this display demonstration does not close that separate production gate.
