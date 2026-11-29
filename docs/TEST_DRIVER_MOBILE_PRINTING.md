# Driver mobile printing and invoicing acceptance

Status: **development implemented; live native ERPNext and physical-device acceptance NOT RUN**.
Prepared 23 November 2026. Record site, deployed SHA, tester, native versions, device/browser,
Label Bridge version, printer model/DPI/printable width, and evidence for every test below.
Do not equate offline tests or the companion-app launch with physical printing or accounting acceptance.

## Delivery Note physical tag numbers — 29 November 2026

Base `7d5234c`. The shipped `CFG Delivery Note 80mm` format previously printed Item, Batch and
serial details but omitted its linked physical tag number. It now prints the Stock Tag number
under each Item. Loose Tag lines show their shared printed pack number; internal Quantity Bin
fills show the permanent container code. Untagged goods are labelled explicitly. The helper reads
only identities linked by the saved, authorised DN, without requiring HU browsing access or using
current stock quantities/ownership/bin contents. Native DN read/print and Company checks remain.
No posting, reservation, delivery or proof logic is changed.

Recorded offline verification:

- **121 Python tests passed** across `test_delivery_note_printing`, `test_mobile_print_templates`,
  `test_mobile_printing` and `test_dispatch_fulfilment`. Includes actual helper-to-Jinja rendering
  for two SKUs/quantities, physical versus internal IDs, multi-SKU boxes, Quantity Bins, historical
  moved/empty tags, native permission denial, forged caller rows, missing/mismatched links, HTML
  escaping, signature footer, amounts suppression and existing print-job content-change controls.
- **Two isolated Chrome 158 layout samples passed** at 80mm, with and without amounts. Long tag
  codes wrap in the Item column; Qty/Amount headings and quantities fit. Each sample renders the
  real Jinja body and tag helper against synthetic documents. Repeated renders were identical.

Deployment uses the normal app migration to sync the standard Print Format and refresh hooks/cache;
there are no new DocTypes/fields or data backfills. Custom format copies require the documented
Item-cell update. Changed output intentionally invalidates old prepared print content: close the
old job with a reason and review a new job using the existing workflow.

Native ERPNext permissions/rendering, PDF output, Label Bridge raster/handoff and physical paper
with a real DN remain **Not run**. Complete the new DN tag acceptance rows below on a test site;
these offline results do not establish live-site printing behavior.

## Isolated test-site prerequisites

Use a restorable test Company and completed/part-completed Driver Trip with lead and assistant,
known-customer tagged/untagged DNs, a visit-only optional sale, old-return Cases, native permissions,
configured custom mandatory scalar/table Invoice fields, and representative naming rules. Enable
only the explicit test Company's invoice policy. Confirm the office policy before testing automatic
submission. Do not send real accounting/e-Invoice integrations during an isolated test.

## Native installation, scope and ERP documents

| Test | Required result | Evidence |
|---|---|---|
| Migrate/build | Five print-related DocTypes including Print Browser, six Print Formats, workspace/setup links and assets load | Not run |
| Company profile | One per Company; Accounts Manager/System Manager policy; formats filtered by matching DocType | Not run |
| Company/User Permissions | Other Trip/Company/customer/documents cannot be enumerated, printed or invoiced | Not run |
| Native read AND print | Denial removes document / prevents preparation; Draft/Cancelled native Print Settings apply | Not run |
| Completed stop | Can select historical stop and print linked DN/Invoice without reopening delivery | Not run |
| Native format edit | Custom duplicate changes BOTH native print and direct raster; several layouts selectable | Not run |
| Invoice Draft default | Exactly one native SI; correct DN rows/taxes/currency/series/Document Naming Rule; no stock issue | Not run |
| Native mandatory data | Permitted scalar/Sales Team/custom values work; Item references/quantities/rates/accounts stay read-only; missing accounting defaults require office setup | Not run |
| Changed office policy | Stale Draft review cannot become auto-submit; original recorded result still reconciles | Not run |
| Native existing draft | Reused; not auto-submitted even under automatic policy; multiple drafts rejected | Not run |
| Partial billing/returns | Native mapper creates only remaining billable quantities; fully billed/returned creates none | Not run |
| Native custom workflow | Validation/workflow rejection rolls back invoice, command and driver receipt together | Not run |
| Authorized auto-submit | Explicit Company policy + named Employee + native Create/Submit + Kanban Complete required | Not run |
| No implicit credit/payment | Print does not create credit/invoice; Invoice action does not receive payment or post stock | Not run |
| Concurrent native office/driver | Race native office draft/submit with two driver tabs; no duplicate billing/extra stock; resolve DB deadlock/rollback via original token | Not run |
| Concurrent driver/assistant | Trip/DN locks and current reads prevent duplicate driver invoices and over-labelled returns | Not run |
| Lost response | Invoice, custody label and print confirmation replay exact request; changed payload conflicts | Not run |

Native billing protection is reused, not replaced by a second accounting ledger. Concurrency with
ERPNext Desk, hooks and custom apps requires the database tests above; mocks cannot establish it.

## Custody labels and QC

| Test | Required result | Evidence |
|---|---|---|
| Split returned row | Bundle labels sum to collected quantity; UOM/precision/Batch/expiry preserved | Not run |
| Illegal quantity/state | Zero/negative/NaN/over-quantity/fractional whole UOM/QC-started/uncollected/owned refusal rejected | Not run |
| No stock or credit | Creating/printing custody label adds neither HU stock, SLE, Stock Entry nor Credit Note | Not run |
| QR in Logistics | Opens exact live Case; native permissions and Company remain enforced | Not run |
| QR in QC page | Same Case/item lineage; case remains on QC worklist until normal follow-up | Not run |
| Reprint/replay | Same bundle label reprinted with reason; lost create/confirm response does not allocate/count twice | Not run |

## Printer and mobile acceptance

| Test | Required result | Evidence |
|---|---|---|
| Normal print | Configured ERPNext format/letterhead/80mm paper works using the installed system printer | Not run |
| DN tag verification | Each delivered row prints its physical Stock Tag number with the correct Item/Batch/quantity; repeated SKUs retain separate tags. Multi-SKU Loose Tag lines show the shared box number, Quantity Bin lines show the permanent bin code, and untagged lines say Untagged. Both print paths and recipient/office copies agree; no internal fill IDs or current-bin stock replace the delivered identity. | Not run |
| DN tag access/history | Normal DN user without HU browsing access can print saved tag identities; native DN read/print and Company denial still apply. Empty/moved/replaced source tags and later bin loads do not alter historical identity. Missing or mismatched linked identities fail with the exact DN row; no stock or source records change. | Not run |
| Direct protocol | Installed 0.4.0+ companion accepts v2 P-256/raw-signature jobs; explicit 0.3.0+ fallback still accepts signed v1 UTF-8-key HMAC; correct printer receives it | Not run |
| Short documents | DN, Draft/submitted SI, SI return/custom Credit Note and Temporary Return Note match native values | Not run |
| QR/expiry | e-Invoice QR and custody/Stock Tag QR scan on paper; Batch/expiry/UOM/serial text legible | Not run |
| Long documents | All rows/totals/terms/QR printed across segments; no missing tail or duplicate section | Not run |
| Multiple copies | Whole copies collated; each segment explicitly handed off and confirmed | Not run |
| Unknown output | App absent, Bluetooth off, paper out, device locked/backgrounded, app rejection: no automatic retry or false confirmation | Not run |
| Retry reason | Same uncertain segment needs reason; confirmed segment cannot be resent within job | Not run |
| Source/format changed | Cached preview cannot hand off changed document; close reason and new review required | Not run |
| Format version only | Save/migrate the selected format without changing this document's output: original job resumes and handoff revalidates identical HTML/CSS; original review remains immutable and handoff audit records both format versions; uncertain retry still needs a reason | Not run |
| Expired operator session | Preview, segment retry and pending readback rejection close stale controls, clear the transient key and restore operator-scanner sign-in; original Employee can sign in again and reconcile without duplicate preparation/handoff; stale old-token errors cannot sign out a replacement operator | Not run |
| Hidden unfinished job | Same document's job from another operator/stop/Trip is listed with original identity and Office Recovery link; no foreign Resume authority; unrelated documents/Companies remain absent | Not run |
| Office recovery | Native authorized office user closes original job with reason after Trip reassignment/closure; Closed By/On and event retained; segments/source stock/accounting unchanged | Not run |
| Recovery permissions | Ordinary driver, denied job/Trip/Company, missing Trip write, wrong Company and GET request cannot perform office closure | Not run |
| Closure concurrency | Changed job version requires reload; office close versus segment confirmation serializes; confirmed job stays confirmed; repeated close preserves first reason and one closure event | Not run |
| Recovery refresh | Documents refreshes after office closure; a stale preview still allows reason entry/close and restores Scanner Ready; no automatic preparation/handoff | Not run |
| Mac Chrome Prepare | Touch/click Prepare saves one job and displays preview; button action survives an event target being cleared/reused after dispatch; no automatic Label Bridge launch | Not run |
| Preview errors and stalls | Job number and actual error are visible; stalled rendering times out, removes its sandbox, retains Recorded preparation, enables closure and restores Scanner Ready without a duplicate job/handoff | Not run |
| Combined prepare | Prepare Print + paired key stages first part after the prior action lock releases; no separate segment-prepare click, duplicate mutation or automatic app launch | Not run |
| Separate recipient/office copies | Requested total 2; each handoff payload copies=1; first paper can be torn before second Print click; copy/part labels stay correct; no later copy before earlier parts confirmed | Not run |
| Signed DN policy | Profile defaults 2 copies/signature required; submitted proof required; selected format must contain its signature images; office can configure copies 1–5 and explicitly permit unsigned prints | Not run |
| Native/PDF signature | Preset/custom footer prints recipient, capture time and signature at bottom in normal ERPNext and direct 80mm; both copies show the same reviewed proof | Not run |
| Private signature access | Wrong Company/DN/Customer/session/proof/media/version/native permissions rejected; S3 GET CORS from exact origin; archived/missing/oversize evidence fails; arbitrary external image remains blocked | Not run |
| Changed proof | Updated proof/image reference invalidates old preview/segment even when DN modified timestamp is unchanged; closure/new review required | Not run |
| Chrome key autofill | Setup and preview use masked non-password inputs; saved-site credentials are not silently imported; unnoticed/replaced values rejected and cleared, no handoff; deliberately entered current app key still works | Not run |
| Key entry routes | Physical/virtual keyboard, paste and scanner key entry works; raw key cleared after attempts/Forget/redraw/close, absent from generic form snapshots, browser storage, receipts and errors | Not run |
| Firefox native print assets | Same-site native stylesheet/font/letterhead loads in sandbox and renderer clone; BMP decodes and visible ink is rasterized; script/external-origin restrictions remain intact | Not run |
| Image/CSS limits | External image fails visibly, same-origin/private/data assets render; complex format uses native fallback | Not run |
| Saved settings | Browser/Company printer preferences retained; legacy key never persisted; v2 non-exportable CryptoKey isolated by ERP origin/user in IndexedDB, restored only after initiating-session/print checks | Not run |
| Tablet/scanner | Camera, touch, Enter/Tab, printable commands, required ERP tables, Cancel/error/success focus | Not run |
| Page/operator change | Keys/preview removed, late callbacks ignored, active native app handoff not replayed | Not run |
| Two tabs | Device lock blocks simultaneous direct handoff; original pending driver identity retained | Not run |

## Offline evidence

### Label Bridge v2 browser approval — 24 November 2026

Baseline `f08f7b4`. The companion ERPNext README and Android `BrowserPairing.java` / macOS
`PrintJob.swift` sources were read as protocol references only. The companion workspace was not
modified, rebuilt, installed or connected to an ERP site/printer by this work.

Implemented a POST-only guest-capable endpoint at
`cfg_kanban.services.label_bridge_pairing.pairing`, with explicit authenticated browser actions
and ticket-only guest preview/approve. Creation requires native Read and Print. Status/revoke
require the initiating ERP user and cookie-session hash, and native Read/Print again. A guest
cannot request ERP documents or enumerate registrations through this method. The raw 256-bit
ticket is never stored in the registry; it expires in 120 seconds. Registry identities/public
keys are immutable, native validation rejects invalid/off-curve P-256 points, and approval/revoke
use row locks plus current document reads. Redis rate buckets use atomic increment/expiry and
the site's key prefix. These are implementation details, not real Redis/MariaDB acceptance.

The driver UI displays the exact endpoint and six-digit code, launches approval only from an
explicit click/scan, polls while visible and can check on return or Confirm/Refresh. It keeps
v2 private keys non-exportable in IndexedDB by origin/ERP user, signs the native raw 64-byte
ECDSA/SHA-256 contract, and retains explicit legacy pairing. Browser/account change, cross-tab
replacement and Forget invalidate prepared links. Approval never claims paper output. Device
trust removal remains a separate companion action because the native build has no remote
revocation. A new ERP cookie session requires a new approval.

New raster segmentation reserves room for v2 signatures. Existing jobs may resume only a
render matching their saved frame hashes, including the exact previous v1 split if necessary;
the code never replaces their recorded manifest or confirmations. An old over-limit v2 segment
can use the explicit legacy signer, or reasoned closure/new review if no safe layout reproduces.

New checks are in `test_label_bridge_pairing.py`, `test_label_bridge_pairing.cjs`, and the
`run_print_pairing_browser.mjs` / `print_pairing_browser.html` offline fixture. Existing printing,
signature, invoice and scanner checks remain required. Do not copy the fixture URL into an
ERPNext page: it uses demo data only.

- **216 Python checks passed, 10 skipped** (226 total), covering pairing endpoint authorization,
  real P-256 point validation, metadata, existing printing/signatures/invoicing, driver actions
  and installer/schema contracts. Frappe/database/Redis behavior uses explicit doubles.
- **137 JavaScript tests passed**, including actual Web Crypto signature verification, legacy
  HMAC, private-key isolation/restore, cross-tab races, rejection of cached approval after failed
  session/permission revalidation, blocked browser capabilities, old frame manifests and existing
  driver actions/printing controls.
- The new pairing fixture passed **21 checks in Chrome 158 and 21 in Firefox 153**, with actual
  IndexedDB CryptoKey persistence, non-exportability, P-256 signatures and the driver scanner UI.
  The existing print fixture passed **79 checks in each browser**, including rendering/private
  signature handling, uncertain retry/recovery, session errors and separate recipient/office copies.
- Browser fixtures run with demo accounts and simulated RPC/companion responses. They connect
  to no ERPNext site, native companion app or printer. No real migration, CSRF/session-cookie
  integration, MariaDB/Redis concurrency or Android/macOS Bluetooth acceptance was performed.

| Live acceptance still required | Expected result | Evidence |
|---|---|---|
| Native schema migration | New CFG Kanban Print Browser table/index syncs; registry offers no Guest/driver CRUD; no hidden-mandatory metadata error | Not run |
| Real endpoint, both companion platforms | Exact HTTPS/no-redirect endpoint; native guest JSON POST receives HTTP 200 with only matching kid/publicKey/six-digit code; body below 8 KiB | Not run |
| Browser authentication/CSRF | Guest create/status/revoke, missing/expired ERP session, wrong user/session and denied native Read/Print fail; normal authenticated `frappe.call` works with standard CSRF handling | Not run |
| Expiry/rate/concurrency | Expired/revoked/unknown tickets fail; Redis rate limits work; two native approvals serialize and retain first approval time; revoke racing approve cannot resurrect trust | Not run |
| Approval interrupted/lost response | Native retry within ticket window returns same approval; browser never auto-prints; incomplete native trust requires fresh pairing/first-print verification | Not run |
| Android/macOS hardware handoff | Both native builds verify v2 job signature, timestamp and replay nonce, use saved Bluetooth printer, and print a scanned/readable receipt | Not run |
| Reload/operator/account | Same ERP user/session restores approval; fresh ERP session or another account requires approval; changed operator invalidates old handoff and retains print request identity | Not run |
| Key loss/unpair/device removal | Clear local IndexedDB/Forget/server revoke behavior is truthful; old prepared links cannot be launched by the panel; separately removing native approvals disables saved native trust | Not run |
| Legacy and old print jobs | Older app can still use deliberate non-autofilled v1 key; saved frame manifests/history are preserved; no hidden reprint, auto-confirmation, duplicate segment or receipt tail loss | Not run |
| Tablet/scanner | Touch, camera, Enter/Tab, PRINT_PAIR/PRINT_OPEN/PRINT_PAIR_BROWSER/PRINT_PAIR_LEGACY/PRINT_FORGET, Confirm/Refresh and safe Cancel/error all restore Scanner Ready | Not run |

Normal delivery, QC, accounting and stock permissions remain consumer-owned; pairing does not
create a DN/Invoice/Credit Note, stock movement, print confirmation or delivery completion.

### Identical-output format revalidation and session recovery — 24 November 2026

Baseline `0edb336`. The owner's development-site console diagnostics for `KMP-2026-00012`
(`CFG Delivery Note 80mm`, Awaiting Confirmation) reported **document version matching, format
version different, rendered content matching**. The earlier all-matching diagnostic was for a
different job, `KMP-2026-00015` (Trip stock list). These are user-supplied diagnostic results,
not corrected-site or physical-printer acceptance.

The timestamp-only format rejection is reproduced against the baseline application functions.
The correction re-renders through native print checks and permits the existing job only when
the source version and complete HTML/CSS still match. It retains the original review and records
both format versions in the handoff event. Real output/source changes, revoked permissions,
invalid formats and missing uncertain-retry reasons remain rejected without altering job history.

Inactive/expired-session errors in print RPCs now use the route's operator sign-in recovery.
Customer/print content and paired key are cleared, Scanner Ready returns to sign-in and unresolved
action identity remains available to the original Employee with a new session. Ordinary print
validation failures and late errors from an old operator do not cause a new operator logout.

- **159 Python tests passed**, covering mobile printing/invoicing, DN signature scope, shipped
  template rendering and driver route/action regressions with native/database doubles. Includes
  the identical-output resume and explicit uncertain retry, immutable review/audit, changed source/
  layout/proof, revoked permissions and disabled/raw/wrong-DocType format checks.
- **116 Node entries passed**, covering route/session recovery, stale-token protection, pending
  action identity, scanner focus and the existing delivery/print/signing checks.
- **79 isolated Chrome checks and 79 Firefox checks passed**, including authentication rejection
  during preview read, explicit segment retry and uncertain-request readback; same-Employee
  re-sign-in/readback without duplicate preparation; key clearing and no automatic handoff.
- Syntax and intended-patch whitespace/applicability were checked. The browser fixtures use
  synthetic documents, print assets and backend adapters; no native app or printer is contacted.

Native Frappe database/concurrency, corrected live-site behavior and physical Label Bridge/printer
acceptance remain **Not run**. The owner's earlier diagnostics identify the failure; they do not
verify the undeployed correction. Both protected untracked documents remain outside this change.

### Firefox same-origin CSP correction — 24 November 2026

Baseline `a5b3b0c`. The owner's Firefox 153.5.0 ESR log showed CSP blocking the same-site native
print stylesheet and BMP letterhead. The earlier fixture had inline styles/data images and passed
65 checks in default Firefox; it did not cover these network resources. Adding a same-site stylesheet
and synthetic BMP reproduced an unavailable-image failure in Firefox while Chrome passed. Explicitly
allowing the normalized ERP site origin in the existing sandbox CSP corrected that reproduction.

- **112 related Node entries passed**, including origin normalization, rejection of non-web origins,
  and retention of script/frame/connection/form restrictions and external-resource rejection.
- **69 isolated Firefox checks and 69 Chrome checks passed**, including computed external CSS,
  decoded BMP, native resources retained in the renderer clone and visible raster ink. Existing
  pairing, private-signature, separate-copy, unknown-result and scanner checks remain included.
- Uses disposable profiles, synthetic localhost resources and native/backend doubles. No live ERPNext,
  actual site CSS/letterhead, S3, installed companion handoff or physical printer acceptance was run.
  The native acceptance rows above remain **Not run**. No browser privacy setting or server header
  change is required by this fix.

Run the shared fixture with Node 22+: `node cfg_kanban/tests/run_mobile_print_browser.mjs` for Chrome,
or `CFG_BROWSER=firefox node cfg_kanban/tests/run_mobile_print_browser.mjs` for Firefox. Set `CFG_CHROME`
or `CFG_FIREFOX` for another executable. Both runners use the same fixture and local resource routes;
Firefox posts its result to the localhost runner, while Chrome uses its existing CDP harness.

### Pairing input autofill mitigation — 23 November 2026

Built on `97a20c9` plus the pending separate-copy/DN-signature work, which remains preserved.
**110 related Node entries passed**, covering non-login attributes/masking, unnoticed autofill,
replacement after deliberate entry, keyboard/paste/mobile-composition/scanner entry, stale edit
intent, consumption and clearing. **65 isolated Chrome checks passed**, including both Setup
and job fields, simulated valid-shaped unnoticed fills, rejection with no segment request/handoff,
scanner selection/pairing, transient key clearing and existing separate-copy/signature regressions.
The fixture uses a fresh temporary profile. No real saved Chrome credentials or actual password
manager were accessed, and real-profile/Android keyboard/printer acceptance remains **Not run**.

### Separate copies and signed DN verification — 23 November 2026

Baseline `97a20c9` plus this change set:

- Delivery/returns/route/identity/naming and signature scope regression: **756 Python tests run;
  751 passed; 5 native Frappe naming tests skipped**. Includes required-signature policy and
  omission rejection, unsigned-policy opt-out, return-DN compatibility, native Company/read/print,
  exact proof/session/media/version linkage, archived/missing/oversize evidence, non-cacheable
  redirects and an acknowledgement footer rendered from native-format Jinja with escaped text.
- Related JavaScript: **105 Node entries passed**, including complete copy boundaries and
  recipient/office labels while an unknown part still blocks progress.
- Isolated Chrome: **57 checks passed**, including authorized synthetic signature rendering,
  rejection of a denied signature response, combined first-part preparation, independent recipient
  and office clicks, copies=1 in each Bridge payload and completion of the same original job.
  Click events are cleared after handlers return to retain the prior responsiveness regression.
- No real S3, ERPNext site, PDF engine, Android app or physical printer was contacted by these
  tests. CORS, cookies/native PDF, database concurrency and signed-paper/copy acceptance remain
  **Not run**. The Android 0.3.0 source/APK was inspected read-only and was not modified.

The image endpoint uses [Frappe v15's native Response passthrough](https://github.com/frappe/frappe/blob/version-15/frappe/handler.py)
for an authorized, non-cacheable redirect. No application binary proxy was introduced.

### Prepare Direct Print responsiveness — 23 November 2026

Baseline `4b2680a` plus this change set. Reproduced the old queued handler losing Confirm when
the event target changes after dispatch. The new handler captures the action/element immediately.
Related Node regression: **104 entries passed**. Isolated Chrome fixture: **45 checks passed**,
now clearing event targets after handlers return and exercising both renderer rejection and a
stalled renderer. These prove local control flow using native/backend doubles, not the exact
cause or corrected behavior on the reported Mac, native Frappe, Label Bridge or physical printer.
The live acceptance rows above remain **Not run**.

### Unfinished-job recovery verification — 23 November 2026

Baseline HEAD `87eaee4`, plus this print-recovery change set:

- Python delivery/returns/route/identity/naming regression: **740 run; 735 passed; 5 native
  Frappe naming checks skipped**. Includes cross-operator/Trip/stop blocker discovery, exact
  document-pair and Company filtering, original-stop ownership, office role/read/write gates,
  stale-version rejection, reasoned closure after reassignment/Trip closure, preserved segment
  history and idempotent office-close readback.
- Related driver/printing JavaScript: **103 Node test-runner entries passed**. Includes escaped
  blocker metadata, native office button authorization, segment-status display, exact job/version/
  reason submission, and no reload after rejected closure.
- Isolated Chrome fixture: **36 checks passed**, including visible office recovery for another
  operator, Documents refresh, closing a non-renderable stale job with its original stop,
  Scanner Ready restoration and no automatic preparation/handoff during recovery.
- Existing source/format/dimension hashes, copy limits, physical-outcome confirmation and receipt
  retry safeguards remain covered. No Frappe site, MariaDB concurrency, migration, Label Bridge
  or physical printer acceptance was performed. All native acceptance rows above remain **Not run**.

The service and UI checks below use doubles; these results do not establish native acceptance.

`test_mobile_printing.py`, `test_mobile_invoicing.py` and `test_mobile_print_bridge.cjs` exercise
actual application functions using explicit native/database doubles. Existing driver receipt,
delivery, return, naming and permission tests are regression checks. The browser fixture
`cfg_kanban/tests/fixtures/mobile_print_browser.html` runs the real raster/crypto/control modules
in isolated local Chrome with a lightweight native-control/backend adapter; it is not a Frappe site.
It never launches the real companion or sends a physical print.

The dependency is pinned html2canvas 1.4.1 (MIT), served locally. Distribution SHA256:
`e87e550794322e574a1fda0c1549a3c70dae5a93d9113417a429016838eab8cb`.
Native API references: [ERPNext v15 DN mapper](https://github.com/frappe/erpnext/blob/version-15/erpnext/stock/doctype/delivery_note/delivery_note.py),
[Frappe v15 print utility](https://github.com/frappe/frappe/blob/version-15/frappe/utils/print_utils.py),
[html2canvas limitations](https://html2canvas.hertzen.com/documentation).

Results and deployed SHA must be recorded here before acceptance. Existing L1 transfer acceptance
and other separately deferred logistics tests remain open; this phase does not close those gates.

### Recorded local verification — 23 November 2026

Baseline HEAD `0053bb5`, plus this uncommitted mobile-printing change set:

- Broader Python delivery/returns/route/identity/naming regression: **680 run; 675 passed; 5 native
  Frappe naming tests skipped** because Frappe/ERPNext is not installed in this local environment.
  This includes the seven shipped-template render checks using temporary Jinja2 3.1.6; no app
  dependency was added for this test runtime.
- JavaScript regression: **241 Node test-runner entries passed** (some existing entries wrap several
  assertions).
- Isolated Chrome fixture: **28 checks passed**, using the real rendering/crypto/action/scanner/
  required-field modules and explicit native-control/backend doubles. Includes native gutter/QR,
  long receipt and fractional-DPI tiling, explicit handoff, unknown output, memory key reuse/clear,
  frozen scanner retry identity, policy-change rejection, read-only financial fields, row bounds,
  custom mandatory input and lost custody-response reconciliation.
- Python/JavaScript syntax, JSON, intended-diff whitespace and vendored-distribution hash checked.
  Both protected untracked documents remain unchanged.

To rerun the standalone browser fixture, use Node 22+ with Chrome:
`node cfg_kanban/tests/run_mobile_print_browser.mjs` (set `CFG_CHROME` to another Chrome executable
when needed). It creates its own localhost server and temporary browser profile, and never opens
Label Bridge or an ERPNext site. Optional `CFG_PRINT_SCREENSHOT` saves a local test-only screenshot.

These results do **not** record a deployed revision or pass any native/database/device row above.
