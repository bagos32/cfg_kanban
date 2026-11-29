# Company and country route-planning setup

29 November 2026, prepared above `1172733`. This phase adds Company/country settings and named
Google **validation-only** connections. Trip proposals remain **Mock (test only)**. Selecting an
agreement/country never enables live Google Trip acceptance.

## Office setup on the normal DocType page

Open **CFG Kanban Route Planner Settings**, or **Company Planner Settings** in an office Delivery
Trip's Mock Route Planner tab. Keep one record per Company under the existing pilot limits.

1. Select the Company. **Operating Country** starts from its ERPNext Country for new setups;
   choose the actual pilot country if different. Native Company/Country permissions apply.
2. Choose **Planning Timezone**, for example `Asia/Kuala_Lumpur`, `Europe/Berlin`,
   `America/New_York` or `Asia/Kolkata`. This timezone applies to the optional planner's departure,
   return, receiving windows and comparisons. New foreign-country setups require an explicit
   choice. DST uses the Trip date; ambiguous/nonexistent local times block instead of guessing.
3. Configure the existing depot/lorry, payload, verified gates, same-day shift and mock limits.
   Select/verify actual customer pins and exact SO Item weights as before. Country selection
   does not validate road restrictions, border rules, physical load fit or the pin's data licence.
4. Save, then create/review the Mock proposal on a saved unstarted Draft with no generated dispatch.
   The comparison displays its captured timezone. Changing Company timezone makes prior unused
   proposals stale; generate a new one. Accepted history keeps its original timezone.

Existing records without a timezone use `Asia/Kuala_Lumpur`, matching their original model.
Saving a legacy setup fills that value. Review it explicitly before using a foreign-country
Company. An explicitly saved timezone cannot be cleared into the legacy fallback. Changing the
Company on an editable settings form clears its old country/timezone/Google selections; a Company
with planning history still cannot be changed through the existing backend guard.

The current pilot remains one assigned lorry, one Company setup, one timezone and one day.
Normal ERPNext currencies, taxes, Company/site configuration and other Kanban execution workflows
remain their existing settings. This is not cross-border/multi-timezone or fleet optimization.
Existing location maps retain their approved Kuala Lumpur empty-map fallback and fit saved pins;
this phase changes no map provider and adds no Google-generated content to Leaflet.

## Optional Google preparation

Under **Google Connection Preparation**, record:

- **Named Google Connection Profile**: a server-managed alias allowed for this Company.
- **Google Billing Country**: the actual account billing country, independently of operating country.
- **Google Agreement Type**: Not Reviewed, Standard non-EEA, Standard EEA, or Negotiated / Reseller.
  Record the actual agreement/transition conditions; selecting a label is not approval.
- **Public Application Terms URL / Privacy URL** and **Agreement Review Reference**: preparation
  metadata. HTTPS syntax is validated without fetching the URL. Publication, content, accessibility
  and actual contract rights still need review before a provider-content UI is enabled.

For example, a German operating Company may use a Malaysia-billed shared project if the actual
agreement and administrator's Company allowlist cover it. Operating location alone does not
select the applicable Google terms. Separate billing/projects can have separate aliases.

These fields are optional for Mock and manual operation. No credentials, private keys, browser
keys or credential-file contents belong in them. There is no live-provider/acceptance switch.

## Administrator: named connection profiles

Existing System Manager / CFG Kanban System Maintenance roles own checks. The server's
`cfg_google_route_probe_enabled` remains the master opt-in. Keep the existing isolated runtime,
pinned SDK and approved AWS IMDSv2 federation setup; no shared Bench SDK upgrade is needed.
This implementation retains that AWS authentication method; other hosting credential methods
need a separate adapter review.

Merge a `cfg_google_route_company_profiles` object into the site's private configuration, using
real Company names and approved project/file references. Do not replace the site's other keys
or commit site configuration/credential files. Example only:

```json
{
  "cfg_google_route_company_profiles": {
    "shared": {
      "enabled": 1,
      "companies": ["Company A", "Company B"],
      "project_id": "your-shared-project",
      "credentials_file": "/home/erp/frappe-bench/config/shared-route.json",
      "billing_country": "Malaysia",
      "agreement_type": "Standard non-EEA"
    },
    "separate": {
      "enabled": 1,
      "companies": ["Company C"],
      "project_id": "your-other-project",
      "credentials_file": "/home/erp/frappe-bench/config/other-route.json",
      "billing_country": "Germany",
      "agreement_type": "Standard EEA"
    }
  }
}
```

Each profile must explicitly name its project, credential file, billing country, agreement and
allowed Companies. It may optionally set `python` to another reviewed isolated venv; otherwise
it uses the existing `cfg_google_route_python`. A shared alias allows one common project/runtime;
separate aliases can use different Google projects/service accounts and separate credentials.
Technical sharing does not grant a licence to share across legal entities.

The Company form's billing/agreement values must match the chosen server profile. Unknown,
disabled, mismatched or unallowed profiles fail before reading credentials or contacting Google.
There is no fallback from a missing Company profile to the site-wide project's credentials.
Only allowed alias names appear in this Company's autocomplete; paths and other Company lists
are not exposed by that endpoint. Save/reload the form after administrator configuration changes.

## Validate the selected Company

After owner deployment/migration and configuration, use the development Bench console as an
authorised admin. Substitute the exact Company name:

Use a fresh console after saving the browser form. If this dedicated test console was already
open during that save, run `frappe.db.rollback()` before inspecting so an old database snapshot
does not produce a misleading profile mismatch. This is for the test console with no pending
document edits; it does not undo the separately saved site configuration file.

```python
from cfg_kanban.services import google_route_connection as g
g.inspect_runtime(company="Company A")
g.enqueue_check("company-a-check-20261129", company="Company A")
```

Read the same identity after the worker runs:

```python
g.get_check("company-a-check-20261129", company="Company A")
```

Expected: Passed / VALIDATE_ONLY / live_trip_acceptance False, the selected Company/profile,
project/service account, billing/agreement metadata, planning timezone, distinct worker/helper
PIDs, SDK versions and IMDSv2 proof. The request contains synthetic Klang Valley visits, not a
real Company Trip, customer/order or foreign-road model. The Company timezone is used for its
sample clocks; this checks connection/scoping, not geography or production route feasibility.

The same retained ID in the same Company replays without another request. Another Company has
a separate job identity and cannot read it through its own scope. User/site/Company access is
checked again, including in the worker. Changing setup/profile/project/credentials while queued
stops the old check. No Trip, order, reservation, stock or ERP posting changes are made.

Existing calls without `company=` still operate as the original site-level administrator probe;
they are not a fallback for Company work and do not prove any Company's deployment acceptance.
Existing retained results, including the owner-reported 1172733 pass, remain historical evidence.

## Migration and acceptance

Owner performs normal CFG migration/build/cache/restart. Migration adds optional settings fields
and changes planner time labels; no stock backfill, new mandatory Google configuration or dependency
upgrade is required. Earlier unaccepted proposals may become stale because the expanded Company
snapshot has changed; review a new Mock proposal rather than replaying an old acceptance.

Country/Company/profile behaviour is verified offline. Native new fields, actual Company user
permissions, foreign timezone behaviour, server profile configuration and Company-scoped queued
execution still require test-site verification. The earlier unscoped worker pass does not verify
this new Company-scoped package. Use test Companies/Trips; do not replan active live deliveries.

See [content/retention review](GOOGLE_ROUTE_CONTENT_REVIEW_2026-11-29.md),
[isolated runtime setup](USER_GUIDE_GOOGLE_ROUTE_CONNECTION.md), and
[Company test record](TEST_COMPANY_ROUTE_PLANNING.md).

## Recovery: URL field length migration error

If deployment of **3a7df1b** stops with `Length of google_terms_url should be between 1 and 1000`,
apply the subsequent source correction before retrying. Both public-notice URLs are limited to
**1000 characters**, matching Frappe v15's Data/varchar migration rule. The correction also aligns
backend validation. Do not change Frappe core or edit DocField/database records to bypass the rule.

A completed asset build or restart does not complete a failed migration. After pulling the fix,
run `bench --site site1.local migrate` successfully before proceeding with build, cache clearing
and restart. Stop on the first failure and retain its traceback. No dependency upgrade is needed.
Generated `cfg_kanban/public/dist/` files may remain untracked; preserve them and exclude them from
source commits. Native Company-scoped checks should follow the successful corrected migration.

## Optional Google Trip preview — 30 November 2026

The separate preview phase adds **Preview Data Handling Reviewed**, **Enable Google Trip Preview**
and a per-Trip preview attempt limit under **Google Trip Preview**. Both checkboxes default off.
System Manager/CFG maintenance controls enablement and changes to an active policy. The existing
Google review reference and public notice URLs are required before enabling it. The server's
separate `cfg_google_route_preview_enabled` switch must also be explicitly enabled.

These controls enable a map-free, transient comparison only; the existing Provider remains
**Mock (test only)** for saved proposals and live Trip acceptance stays disabled. Other Companies
and agreements have the same explicit review boundary. See the dedicated
[Google Trip preview guide](USER_GUIDE_GOOGLE_TRIP_PREVIEW.md).
