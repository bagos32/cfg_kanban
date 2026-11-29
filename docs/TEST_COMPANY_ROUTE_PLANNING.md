# Company/country route planning and connection tests

29 November 2026. Prepared above `1172733` in the existing checkout/branch. Live Google Trip
acceptance stays disabled. The earlier owner-reported connection pass applies to the unscoped
1172733 probe; it does not accept this new Company/country package.

## Scope

Normal Company Planner Settings now have operating country, IANA timezone and independent
Google billing/agreement/profile/notice metadata. Named server aliases can be shared by explicitly
allowed Companies or resolve separate projects. Company-scoped checks retain native read access
and the existing administrator role, queue/worker, runtime, safe-error and duplicate controls.
No paid Trip solve, stock posting, new authentication method or shared dependency upgrade is added.

## Offline results

- **501 Python tests passed**: the 29 Company/country/profile tests plus the existing 472 adapter,
  runtime, model/planner, office Trip, dispatch/consolidation, locations, schema, order, sequencing,
  driver, continuation and E3 checks. No skips in SDK/process coverage.
- **17 Node UI tests passed**: planner rendering/actions plus normal Settings options, Company
  changes, Malaysia defaults, foreign/historical timezones, XSS and stale responses.
- Compiled local browser fixture: **23 checks passed in Chrome 158** and **23 in Firefox 153**.
  This includes hashed bundle loading, inline comparison, foreign/captured timezones, explicit
  reason/acceptance, stale/lost replies and no stock/driver-posting endpoint calls.

All Google HTTP is intercepted or mocked. Runtime SDK packages remain only in the separate local
test venv (google-auth 2.63.1 / Requests 2.34.2); no ERPNext site, Cloud project, stock or real
Company settings are changed by these tests. Browser fixtures use localhost and synthetic data,
not a native Frappe form/site. Documentation syntax checks are separate from application tests.

## Behaviour covered

- Legacy settings and history retain Malaysia timezone; new foreign-country setup needs an
  explicit valid IANA key. Operating and billing countries remain independent.
- Model requests cover Malaysia, Germany, India, New York and New Zealand, including different
  UTC dates/offsets, summer/winter DST, invalid/ambiguous/nonexistent local times and UTC replies.
- Captured timezone appears in historical comparisons. Changing current Company timezone stales
  unused proposals and blocks acceptance without mutating the Trip. Native LIFO/stock guards run.
- Normal Settings validate Country access, timezone, alias, agreement and notice URL syntax.
  Autocomplete choices are Company-scoped; changing Company clears old selections; late replies
  cannot overwrite another Company's choices. No provider/live-acceptance enable field is added.
- Shared aliases have distinct Company job identities. Separate projects select only their own
  credential file/service account. Missing/foreign/disabled/mismatched aliases never fall back
  to site credentials and fail before credential loading or a provider call.
- Company/settings permissions, requester/site/method, current worker context and profile/setup
  fingerprints are checked. Revocation, changed project/credentials/setup or allowlist removal
  stops pending work. Retained duplicate checks replay without another request.
- Result projection rejects wrong-Company job/result data. Profile-choice replies expose alias
  names only, not credential paths, other Company lists or secrets. No agreement label grants
  Google content storage/map rights or enables live acceptance.

## Native test-site acceptance — Not run for this package

Record deployed SHA, tester, site and exact evidence separately from the original worker pass.
Use test Companies/Trips and approved development profiles, not active customer deliveries.

| Check | Required evidence | Result |
| --- | --- | --- |
| Migration | New optional fields/labels load; existing settings retain behaviour; no stock backfill/dependency change. | Not run |
| Country setup | Malaysia and foreign Company normal forms show valid Country/timezone choices with native roles. New foreign setup cannot silently use Malaysia's clock. | Not run |
| Scope | A restricted Company A editor cannot read B options/settings/Run; denied admin cannot inspect/enqueue/read B checks. | Not run |
| Shared project | A/B explicitly listed in one test alias; independent jobs/results and selected local clocks. | Not run |
| Separate project | Company C uses its approved project/config; no fallback to another project's credential file. | Not run |
| Worker | Company-scoped Queued → Passed includes alias, country/agreement/timezone, correct service account, isolated helper and IMDSv2 proof. | Not run |
| Pending changes | Revoke access, remove allowlist membership, disable, change setup/project/credentials while queued; no old call runs. | Not run |
| Mock acceptance | Saved Draft with foreign timezone → comparison/accept → reload order/SO identities/LIFO; stale proposal rejected; no stock documents. | Not run |
| Recovery | Duplicate requests/lost reply reuse the same Company receipt; failures require explicit fresh identity; wrong scope denied. | Not run |
| Independence | Normal dispatch, driver delivery, proof, returns and closure remain usable with Google fields blank. | Not run |
| Content gate | Google provider unavailable; live acceptance false for every agreement/country; no Google route history/map content. | Not run |

See [Company setup](USER_GUIDE_COMPANY_ROUTE_PLANNING.md),
[public-material engineering review](GOOGLE_ROUTE_CONTENT_REVIEW_2026-11-29.md),
[original worker evidence](TEST_GOOGLE_ROUTE_CONNECTION.md).
The separate Package L1 acceptance gate remains open.

## Migration correction after owner deployment of 3a7df1b

The owner supplied a development-server log showing successful pull to **3a7df1b**, followed by
migration failure at **CFG Kanban Route Planner Settings** (CFG sync approximately 14%):
`Length of google_terms_url should be between 1 and 1000`. Both new notice URL Data fields had
incorrect metadata length 2000. The subsequent asset build completed, but that does not prove
schema migration completed; restart was at a sudo prompt in the supplied log.

Correction: set `google_terms_url` and `google_privacy_url` lengths to **1000**, and match backend
URL validation to that limit. The separate Small Text review-reference limit remains 2000.
No Frappe/ERPNext dependency or core-source change, SQL bypass or direct record update is needed.
Reference: [Frappe v15.69.2 DBTable.validate](https://github.com/frappe/frappe/blob/v15.69.2/frappe/database/schema.py)
and its [MariaDB varchar type map](https://github.com/frappe/frappe/blob/v15.69.2/frappe/database/mariadb/database.py).

The new schema regression failed on **both** URL fields before correction, matching the reported
constraint. It now checks all explicit varchar field lengths across app DocTypes against the
v15 1..1000 migration range. The new URL boundary test accepts exactly 1000 characters, rejects
1001 and 2000 for either URL, and confirms the Small Text reference is unaffected.

**503 Python tests passed** after correction, including the existing Company/connection/runtime,
planner, schema, office, dispatch, driver and continuation regressions. These are offline tests;
the corrected native migration is **Not run** until the owner retries and supplies its result.
No JavaScript or dependencies change in this correction. Earlier native Not run/Partial rows
remain open. Pull the corrective commit, rerun migration successfully, then build/cache/restart.
Keep generated `cfg_kanban/public/dist/` output untracked; it is not the migration blocker.
