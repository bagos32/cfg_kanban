# Google route content review and Company rollout boundary

29 November 2026, code base `1172733`. Engineering review of public material and the actual CFG
data flow, not a Google exception or approval of a customer agreement. The owner confirmed
**Malaysia billing / standard online terms** for project `cfg-kanban-ijv`, and subsequently
required settings usable by other Companies/countries. Existing uncommitted work is preserved.

## Decision

Keep **live Google Trip acceptance disabled**, with **Mock (test only)** as the Trip provider.
The isolated IMDSv2 connection pass establishes connectivity, not itinerary retention rights.
Implement Company/country preparation and scoped validation independently of that decision.
Do not copy a future Google response into the existing permanent Mock history path.

## Public sources checked

- [Non-EEA service-specific terms, section 19](https://cloud.google.com/maps-platform/terms/maps-service-terms):
  a mapless application is permitted; Google Route Optimization content must not accompany a
  non-Google map. The stated 30-day caching permission concerns latitude/longitude, not a
  general 30-day allowance for visits, estimates or itineraries. The reviewed Malaysia account
  uses this branch. Billing geography is distinct from operating geography.
- [Platform terms, sections 3.2.2–3.2.3](https://cloud.google.com/maps-platform/terms): caching
  needs an express exception; creating content from Google content is restricted. Application
  terms must notify users about Google features and link the relevant Google terms/privacy.
- [Route Optimization policies](https://developers.google.com/maps/documentation/route-optimization/policies),
  last updated 9 November 2026: apply Google Maps attribution to displayed provider content,
  preserve supplied third-party attribution, and distinguish provider content from other data.
  The documentation's summary also calls for public application terms/privacy. Public notice
  URLs remain preparation fields; syntax validation does not establish publication/accessibility.
- [EEA service-specific terms](https://cloud.google.com/terms/maps-platform/eea/maps-service-terms):
  a separate contractual branch applies to EEA billing. Its Route Optimization section and
  general map/navigation provisions differ from the non-EEA text; do not copy Malaysia's
  assumptions into an EEA deployment. The coordinate caching limit does not resolve itinerary
  history. Negotiated/reseller and transition arrangements need their actual agreement reviewed.
- [Google's route-plan lifecycle](https://developers.google.com/maps/documentation/route-optimization/route-plan)
  describes integrating plans into operations, numbered visits, navigation and dispatch. That
  establishes the intended workflow but does not specify a blanket archival permission.

The specific unresolved question is **long-term retention of an accepted visit sequence and its
use downstream**. This review does not assert that all operational use is prohibited. It finds
no explicit public exception sufficient to approve CFG's permanent history and Leaflet path.

## Actual CFG data flow

| Stage | Current code and facts | Consequence for a future Google provider |
| --- | --- | --- |
| Inputs | `route_planner._capture` snapshots ERP orders, stop keys, quantities, gates, pins and settings. | Keep provenance of these business inputs. A verified pin proves location review, not licensing origin; copied Google coordinates must not silently become company-surveyed data. |
| Adapter | `google_route_optimizer.parse_response` drops raw metrics but returns ordered visits and planned timestamps. | Dropping polylines/metrics does not remove the Google origin of the remaining proposed order/times. |
| Stored Run | `route_planner.solve_mock_run` saves `response_json`; retries retain prior responses in `attempt_history_json`. The Run tracks changes and can enter exports/backups. | This permanent Mock storage must not be reused for Google output without an approved content lifecycle, including copies and backups. |
| Acceptance | `decide_mock_proposal` rewrites Trip stop/order child indexes, rebuilds LIFO through native validation and records the decision. | A human click or conversion to CFG IDs does not by itself establish rights to archive the Google-derived sequence. |
| Driver/maps | `driver_routes` projects saved sequence; `delivery_maps.js` renders numbered stops in Leaflet. | Even a Google-derived order of company pins could become downstream Google content use. Removing route lines alone does not settle that question. |
| Printing/navigation | Trip sequence feeds lists/driver work; existing Google Maps/Waze links use the selected stop. | Review proposed-order printing, offline copies, navigation links and Waze handoff explicitly. Do not assume a separate page or Waze ownership removes restrictions. |
| Actual execution | Independently recorded deliveries, proof, GPS observations and actual visit events are operational evidence. | Preserve their independent provenance; do not relabel provider estimates as actual observations. |
| Current check | `google_route_connection` retains own status/runtime/Company metadata and calls VALIDATE_ONLY with synthetic visits. | It returns no itinerary, distance, ETA, polyline or provider response body. The connection test remains separate from Trip acceptance. |

Sources: [planner service](../cfg_kanban/services/route_planner.py),
[adapter](../cfg_kanban/integrations/google_route_optimizer.py),
[driver projection](../cfg_kanban/services/driver_routes.py),
[map component](../cfg_kanban/public/js/delivery_maps.js).

## Company/country option implemented in this phase

Each Company retains its normal **CFG Kanban Route Planner Settings** form. Configure operating
country and IANA planning timezone independently of Google billing country and agreement type.
Old planning records keep the Malaysia fallback; new foreign-country setups require an explicit
timezone. This is one planning timezone for the Company's single-day pilot, not cross-border
multi-timezone or multi-depot optimization.

A Company chooses a named server connection. An alias may list one Company or several, allowing
separate projects or an explicitly shared project/runtime. Native Company/settings read checks,
admin check roles, server allowlists, billing/agreement matching, scoped job IDs and configuration
fingerprints protect that selection. Technical sharing does not establish that a contract covers
all legal entities. Project/credential settings stay outside source and ordinary Desk fields.

The agreement selector records **Not Reviewed / Standard non-EEA / Standard EEA / Negotiated /
Reseller**. There is no country-based permission grant, approve-all switch or automatic legal
classification. No selection enables a paid solve, Google Trip provider or live acceptance.
The existing site-level administrator probe remains compatible and unscoped to customer work.

See [Company setup and verification](USER_GUIDE_COMPANY_ROUTE_PLANNING.md).

## Ready-to-copy clarification for the owner's Google account/legal contact

Do not send automatically. The owner can provide this concrete use case:

> Our Malaysia-billed project uses Route Optimization in an ERP logistics application. We send
> our own coordinates and opaque visit labels. We need an office user to accept the returned
> visit order, save that order against our delivery Trip and retain its decision
> history for audit. We would discard provider polylines, distances, estimated travel times and
> costs. Our driver and supervisor currently see our own customer pins and actual GPS in Leaflet;
> stop numbers would follow the accepted order. Drivers also print stock/stop lists and can open
> a Google Maps or Waze link for the next stop.
>
> Please confirm whether the standard agreement permits retaining that accepted visit order
> and planned timestamps; the applicable retention periods and treatment of audit/backups;
> whether showing numbered company pins in Leaflet or handing the next stop to Waze is allowed;
> and required attribution/notices. If these uses require a different display or licence, please
> identify the applicable terms. Please also identify the correct agreement for shared projects
> covering multiple Companies and for separately EEA-billed projects.

This is an unsent draft, not correspondence or approval. Store the actual answer/reference with
its project, Companies, agreement/version, permitted fields, retention/copy rules, map/navigation
scope and review date. A support connectivity answer is not a contractual exception.

## Next implementation after the retention/map decision

Use either an expressly reviewed retained-itinerary design, or a separate transient comparison
surface whose content lifecycle is approved before network exposure. Do not assume a Redis TTL,
short browser cache, mapless page, manual re-entry or acceptance click is a storage exemption.
Keep provider content out of logs, exception traces, RQ results, browser persistence, immutable
history, exports and backups unless specifically covered. Apply the appropriate attribution and
application notices to the eventual display.

Before live rollout, verify that content retention/cleanup, Company isolation, permission/retry
handling, native Draft acceptance/LIFO and the unchanged delivery/proof/reconciliation flow pass
on the test site. The separate Package L1 acceptance gate remains open. This phase performs no
paid solve and does not modify a live Trip, Company setup or server configuration.

## Preview implementation decision — 30 November 2026

Owner requested the smallest Google Trip preview/comparison phase after the Company-scoped
worker validation passed. Implement a separate map-free table, private one-shot realtime delivery
and no saved provider output. Metadata-only audit/usage records are retained. The five-minute
screen timeout is not asserted as a Google caching exception. A missed result is not replayed
from Redis/RQ/history; only an explicit further paid request can regenerate it within the cap.

Actual requests stay off by default behind site and administrator-controlled Company preview
enablement, an explicit transient-handling review acknowledgement/reference and real application
notice URLs. Agreement/country selection alone grants nothing. Review infrastructure tracing and
input provenance before enabling. No Google order enters saved Trip/LIFO, Leaflet maps, route
printing or Waze/navigation. A future retained itinerary or Google Maps feature needs its own
reviewed content lifecycle. This supersedes the validation-only implementation boundary, not
the unresolved operational retention/map decision or the disabled live acceptance boundary.

See [preview guide](USER_GUIDE_GOOGLE_TRIP_PREVIEW.md) and
[offline/native acceptance](TEST_GOOGLE_TRIP_PREVIEW.md).


## Detailed road-planning extension — 30 November 2026

The owner expanded the target to calculated road polylines, leg/route metrics, operating costs,
traffic and supervisor comparison, and selected the existing private S3 evidence bucket for
optional retained route artifacts. The original simple map-free preview remains unchanged by
default. The richer mode has separate default-off review controls. Its S3 files have their own
route-planning prefix, versioned references and explicit reviewed expiry; evidence storage and
retention are unchanged. Neither existing preview approval nor internal storage settings grant
Google retention or downstream-use rights. Operational Google Apply remains disabled.

See [road-planner setup/storage and boundaries](USER_GUIDE_GOOGLE_ROAD_PLANNER.md) and
[offline/native acceptance](TEST_GOOGLE_ROAD_PLANNER.md).
