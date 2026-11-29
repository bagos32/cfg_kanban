# Driver documents and 80mm printing

Development implementation, 23 November 2026. Native ERPNext/site, companion-app and physical
printer acceptance remain pending. This guide does not declare production readiness.

## Office setup on a normal DocType page

1. Open **CFG Dispatch Control → Mobile Print Setup → New** (or search **CFG Kanban Mobile Print
   Profile**). An Accounts Manager or System Manager creates one profile for each Company.
2. Enable the profile. Set paper width, printer DPI and **printable width in dots** from the
   printer specification. Defaults are **80mm paper / 203 DPI / 576 printable dots**, not a claim
   that every 80mm printer uses these values. Printable width must be divisible by eight.
3. Select the native **ERPNext Print Format** for Delivery Note, Sales Invoice, custom Credit Note,
   Temporary Return Note, Trip stock list, existing Stock Tag and Return Custody Label.
4. Keep **Invoice creation = Draft** initially. **Disabled** prevents new driver invoices.
   **Automatic Submission** requires a named Employee authorization list and the terminal user's
   native Sales Invoice **Create / Submit** permissions. The assigned operator must also have
   Kanban **Complete** authority and Customer Delivery responsibility. Being an assistant alone
   does not confer accounting permissions. Normal native Company/User Permissions still apply.
5. In the already installed **Label Bridge companion app**, pair/select the physical Bluetooth
   printer. CFG does not select a Bluetooth MAC address or install a Bluetooth driver.
6. For no-copy browser approval, use **Label Bridge 0.4.0 or newer** (Android build 6 or newer
   for 0.4.0). In **Driver Route → Printer Setup**, copy the displayed **ERPNext pairing
   endpoint** into the companion's setting of that name. It is the current HTTPS site followed by
   `/api/method/cfg_kanban.services.label_bridge_pairing.pairing`. Use the exact URL: the native
   app rejects redirects. Enable **Accept browser jobs**, and print the companion's own test first.
   Each device trusts one pairing endpoint at a time. Changing it removes its previous browser
   approvals, so pair again when switching between development and production sites.

**Print Format is the layout source for BOTH print paths.** The app ships `CFG Delivery Note 80mm`,
`CFG Sales Invoice 80mm`, `CFG Return Note 80mm`, `CFG Trip Stock 80mm`, `CFG Stock Tag 80mm` and
`CFG Return Custody 80mm`. Duplicate a preset as a custom ERPNext Print Format, edit the copy and
select it in the profile. Keep your custom format under its own name so app updates preserve it.
Several enabled formats of the same DocType can be selected on the driver page. The driver’s
last format choice is saved for that browser and Company.

**Delivery Note tag numbers:** `CFG Delivery Note 80mm` prints the physical **Stock Tag** number
beneath each Item, beside that row's delivered quantity/UOM and Batch. Several tags of the same
Item retain separate DN rows. A multi-SKU box shows its **Loose Tag** number on each contained
Item; a Logistics Quantity Bin shows its permanent **Container** code. Internal `LOOSE-LINE-`
and `QBIN-FILL-` identities are not customer-facing tag numbers. Goods with no linked tag show
**Untagged**. These details appear in both normal ERPNext printing and direct receipt printing,
including recipient and office copies. Reprints use the saved DN's linked identity, never the
tag's current stock balance or a bin's later contents. Existing DN read/print and Company access
remain required; no Handling Unit browsing permission is needed just to print these codes.

For a custom DN format, set `{% set item_tags = delivery_note_item_tags(doc) %}` before the Item
loop, then put this inside the Item cell:

```jinja
{% set tag = item_tags.get(item.name) %}
{% if tag %}
<br>{{ _(tag.label) | e }}: <b>{{ tag.code | e }}</b>
{% elif not item.get('cfg_handling_unit') %}
<br>{{ _('Untagged') | e }}
{% endif %}
```

Normal app migration syncs the supplied standard format; separately named custom copies remain
under office control. A print job prepared with the old layout must be closed with a reason and
prepared again when its rendered content changes; it is not silently replaced or reprinted.

A custom **Credit Note** remains optional. No mandatory custom-app dependency or custom DocType
is installed. If it exists, select an existing format with **DocType = Credit Note**, or duplicate
and adapt the Sales Invoice receipt format for that DocType. An empty format setting uses the native DocType default Print Format, falling back to
`Standard`. For credit returns recorded as Sales Invoice, use a Sales Invoice format.

Native ERPNext Print Settings control whether a Draft may be printed. CFG does not enable draft
printing or override cancelled-document restrictions. If allowed, the supplied financial presets
show **DRAFT — NOT POSTED** on drafts.

## Driver workflow

1. Open the assigned Trip on **Driver Route**. On the current customer stop choose
   **Documents / Print / Invoice**. Completed stops retain this button, so a driver can print an
   invoice after delivery. The page-level button also opens Trip documents.
2. Select the exact document. Available documents are linked to this Trip and selected stop:
   Delivery Notes, their native Invoices, the stop’s Return Cases and linked Return/Credit documents,
   existing allocated Stock Tags, created custody labels, and the current lorry stock list.
   This is not a search of every invoice for that Customer.
3. Choose an **ERPNext Print Format**, letterhead choice and complete copy count.
4. **Normal ERPNext Print** opens the native print view with that format. Use the browser/system
   printer dialog as usual. Opening it does not certify that paper was printed.
5. For direct printing, use **Printer Setup** to save this device’s printer alias, paper width,
   printable dots and DPI. Choose **Pair Browser**, then **Open Label Bridge to Approve**.
   Compare the six-digit code in both apps and approve it in Label Bridge. Return to ERPNext;
   **Check Approval** / Confirm / Refresh can read the result if automatic visible-page polling
   has not done so. This is approval only: no receipt is printed by pairing. Bluetooth printer
   selection stays inside the companion app.
   The non-exportable signing key is kept in this browser's IndexedDB for the current ERPNext
   origin and ERP user. It can be restored after a refresh or panel reopening in the initiating
   ERP session, without copying the app's Browser key. A new ERP login/session requires fresh
   approval. Other ERP users do not inherit it. Check the first actual print in Label Bridge;
   interrupted native approval can require a fresh pairing even if the server recorded approval.
6. Choose **Prepare Print**. It saves and previews the job, then prepares the first part when the
   browser is approved. On first use, approval or legacy **Pair Key** also prepares that part. There is no separate normal
   "prepare segment" click. Inspect the image and click **Print Recipient copy · Open Label Bridge**
   (or the displayed copy/part button). Ordinary printing opens the companion on this fresh click/scan;
   the optional custody-label creation policy below can attempt its first handoff automatically.
7. Check the paper and choose **Recipient copy printed** / **Confirm This Part Printed**. CFG
   prepares the next part or office copy, but waits for its own Print button. Tear off the complete
   recipient copy before clicking **Print Office copy · Open Label Bridge**. Confirm the office
   copy after checking it. **Complete copies** is the total number for this job; every Bridge
   payload requests one physical copy. Select 1 for a single copy. No second copy prints by itself.
8. If uncertain, select **Outcome Unknown**. An explicit retry needs a reason. Confirmed parts
   cannot be resent within the same job. Lost responses keep the original request; after readback
   or reopening, the recovery path may require explicit preparation instead of the normal shortcut.
   A deliberate complete reprint is a new reviewed job.

Long receipts are split to the existing bridge’s **4096-row / 48,000-character URI limits**.
Every segment needs a separate handoff and paper confirmation. Multiple copies are collated as
all segments of copy 1, then all segments of copy 2. No receipt tail is silently truncated.
The companion protocol has no physical-print acknowledgement or automatic cut/receipt commands.

### Older companion: legacy Browser key

Label Bridge **0.3.0+** remains supported through **Use Legacy Browser Key**. Deliberately type,
paste or scan its 32-character lowercase hexadecimal Browser key, then **Pair Key for This Tab**.
The legacy key remains only in tab memory; it is not put into IndexedDB, the ERP database, generic
form snapshots or the print URI. Existing masked non-password controls and autofill rejection
remain in place. The key input is cleared after each attempt/redraw/close. Pair it again after
route departure, operator/Company/ERP-user change, browser refresh or explicit forgetting.

The owner previously reported basic 0.3.0 handoff after updating from 0.2.1. That report does not
accept the new v2 pairing. Both paths still require an explicit app launch and truthful paper
confirmation. No silent background printing or automatic return-to-browser is added here.

### Forgetting approval and interrupted pairing

**Forget Browser Pairing / PRINT_FORGET** invalidates prepared handoffs, removes this ERP user's
local private key and requests revocation of its own server registration. It also clears a legacy
memory key. To remove the device's saved trust, separately choose **Remove approved browsers** in
Label Bridge. The current companion has no automatic remote revocation; deleting an ERP record
cannot make a device forget a public key it already approved. Other same-origin scripts share the
browser security context, so use only the trusted ERP site and verify the endpoint host and code.

Pairing tickets expire after two minutes. Their raw bearer stays only in the active pairing link;
the server stores a SHA-256 hash. Interrupted/lost creation, expired requests, mismatched codes,
invalid saved keys or a new ERP session require a fresh **Pair Browser** request. They never
automatically resend a receipt or mark paper printed. The server's approval retry is idempotent
within the original ticket window. Ordinary native printing remains available independently.

New receipts reserve URL space for v2 signatures. When resuming an older job, CFG accepts only a
render that matches its recorded frame hashes, trying the original v1 split layout if needed.
No saved segment history is replaced. If an old segment cannot fit a v2 link, select the legacy
key for that job; if neither render matches, review/close the original job with a reason and
prepare a new print after checking the paper. Native format/source/signature checks still apply.

## Signed Delivery Note copies

For future deliveries, set the site's **CFG Kanban Customer Scan Point → Proof Policy** to
**Required** and enable **Require Signature**. Complete the existing proof-capture/submission
workflow before printing. Existing Delivery Sessions retain their saved proof policy; printing
does not add a retrospective acknowledgement to an old session that recorded no proof.

In **CFG Kanban Mobile Print Profile**, **Delivery Note copies** defaults to 2. It supplies the
initial total; the driver can choose 1–5 for an individual job. **Require signature for direct DN
printing** defaults to enabled. Capture and submit the customer proof before preparing either
copy. The signature requirement is checked again on preview/resume and segment recording.
Both copies use the same frozen render; changing a proof or format requires closing the old job
with a reason and reviewing a new one.

Select **CFG Delivery Note 80mm** as the profile's DN Print Format. Its acknowledgement footer
prints recipient name, capture time, proof number and available submitted signature images below
the document terms. Missing recorded evidence fails visibly. A draft, return DN or document without
submitted proof does not invent an acknowledgement. Native ERPNext print remains available under
its own permissions/settings; turning off the direct-signature policy permits unsigned direct prints.

Custom DN formats stay editable in ERPNext. Include the footer when duplicating the preset. The
Jinja helper below supplies only authorized metadata and stable image references; an enabled
signature policy rejects a direct format that omits its images:

```jinja
{% set acknowledgement = delivery_note_acknowledgement(doc) %}
{% if acknowledgement %}
<p>{{ acknowledgement.recipient_name | e }} · {{ acknowledgement.captured_on | e }}</p>
{% for image in acknowledgement.signatures %}
<img src="{{ image.src | e }}" alt="Recipient signature" style="max-width:100%;max-height:35mm">
{% endfor %}
{% endif %}
```

Signature references are scoped to the submitted DN, Company, Customer, exact closed Delivery
Session/proof and available signature media version, with native read/print permissions rechecked
at image access. The image endpoint redirects to an ephemeral private S3 view; it does not proxy
or store bytes. The browser downloads PNG/JPEG/WebP images up to 512 KB into transient data images
for rasterization. No presigned URL is stored in jobs or embedded as a durable format value.
The existing S3 CORS policy must permit GET from the exact ERPNext origin. Other external format
images remain rejected. Native ERPNext HTML/PDF printing follows the same authorized image reference;
verify cookies, S3 access and PDF output on the actual site.

## Create an Invoice

**Create Invoice** is a separate, explicit action. Select a submitted non-return Delivery Note
from this exact stop, enter any native mandatory fields and confirm **Create Invoice Draft** or
**Create and Submit Invoice**, according to office policy. It uses ERPNext’s Delivery Note → Sales
Invoice mapper: native remaining billing quantity, tax calculation, commercial values, naming
series and Document Naming Rules apply. It never sets `update_stock` or creates a second issue
of the delivered goods. It does not take payment or produce a POS receipt/payment transaction. Missing accounting,
pricing or currency defaults must be configured by the office. Drivers cannot edit rates,
quantities, accounts or currency through the mandatory-field editor; mapped Item columns remain
read-only while any permitted custom mandatory values are entered.

An existing office Invoice draft for that DN is reused and is **never automatically submitted**.
Multiple existing drafts require Accounts reconciliation. Partially submitted billing and returned
quantities are handled by the native mapper. An all-billed DN has no new billable quantity.
Native validations, workflows and required custom fields can still reject creation/submission.
A changed office Invoice policy invalidates the reviewed request; refresh and review it again.
The server locks and rechecks the policy version before creating/submitting, so a Draft review
cannot silently become an automatic submission.
The print action itself never creates an Invoice or Credit Note. Customer credit remains in the
existing Return Case accounting-decision workflow.

## Create an at-site return custody label

First collect old customer goods through **Collect Old Customer Return**, which creates or links
the Temporary Return Note. Then choose **Create Return Custody Label**, select its exact Item row
and enter the quantity on this physical bundle. Several labels may divide the same row, but their
combined quantity cannot exceed its collected/claimed quantity. New labels are available only
before QC receipt begins. Company-owned goods refused before delivery use their existing stock
identity and refusal QC Case, not this old-return label.

The label is marked **Pending QC — not available stock** and identifies the Return Case, Item row,
quantity, UOM, Batch and expiry. Its QR uses a separate `CFG:RETURN-CUSTODY:` namespace. Scan it in
Kanban Logistics or the Customer Return QC page to open the live Case. It is neither a Stock Tag,
stock receipt nor Credit Note. QC and the existing controlled stock/accounting workflows remain
necessary. Never place this label over an active Stock Tag in a way that loses the original trace.
Reprint an existing label rather than creating another allocation for the same bundle. A reprint
of an already confirmed label requires a reason.

Existing Stock Tag presets show effective expiry (earliest tag/Batch/certified printed date),
certificate set, active ERP serials and captured source printed serial boundaries when available.
Source printed ranges are provenance, not invented individual-unit assignments for a split tag.

## Recovery and format limits

- **Prepare Print** first saves the print job and renders its 80mm preview. It does not
  open Label Bridge. The panel shows checking, preparation, rendering and preview-ready messages.
  If preview generation fails, it shows the job number and actual error, retains the recorded
  preparation and permits reasoned closure. Rendering has a 60-second elapsed-time limit while
  the browser is running; a failed preview never automatically creates another job or sends it.
  Use **Documents** for native printing or to resume/review the original job. Button actions are
  captured before entering the asynchronous queue, so later changes to the browser click event
  cannot silently discard the selected action.

- New invoices, labels, print jobs and print confirmations use the existing durable driver action
  identity. After a lost response, use **Retry original request** or **Read back result**. Do not
  create a new request to bypass uncertainty. Another operator cannot retry your retained request.
- If the server rejects a print action because the operator session is inactive or expired, the
  panel closes its stale controls, clears the transient signing key and returns focus to operator
  sign-in. Scan the original operator's QR again, reopen the Trip's documents and read back any
  retained unresolved request before continuing. Existing jobs and segment history remain intact;
  signing in does not automatically send a print. A normal permission or changed-print error does
  not sign the operator out.
- **Unfinished print jobs** can be resumed. If the source document version or rendered print content changes, close the
  unfinished job with a reason and prepare a new reviewed print. Closing a job preserves audit
  history and does not cancel or change the source document. A changed raster manifest also
  cannot silently replace previously prepared segments. Printer dimensions are frozen per job; changed device defaults apply to new jobs.
- A Print Format save or migration that changes only its version can continue the original job
  when the source document version and complete freshly rendered HTML/CSS still match its saved
  review. The original job versions/hashes stay immutable; a segment handoff records the original
  and revalidated format versions. Native read/print permission, format validity, signature policy
  and any uncertain-segment retry reason still apply. A real mismatch identifies the exact job and
  whether the source version, selected format or rendered content changed.
- If preparing a print reports an unfinished job, return to **Documents / Print / Invoice**.
  **Unfinished print jobs** also lists jobs for the displayed documents that were prepared by
  another operator, at another stop, or on another Trip. It shows the original job, operator,
  Trip and stop. **Documents** refreshes this list after office recovery.
- For your own job on the current Trip (including another stop), choose **Resume / Review**. Check the physical paper
  before confirming any segment. If the preview cannot open because the source or format changed,
  enter a reason and choose **Close Unfinished Job**; this remains available without a preview.
- For another operator or Trip, use **Open Print Job for Office Recovery**. An office user
  with a Trip-editing role (Stock Manager, Sales Manager, System Manager or CFG Kanban System
  Maintenance), read access to the job/Company and read/write access to the original Trip can
  open **CFG Kanban Mobile Print Job**, review it and choose **Close Unfinished Job** with a reason.
  This works after Trip reassignment or closure. An ordinary driver cannot resume another
  operator's job. If native permissions hide the job, the error identifies its job number for
  the authorized office user to find.
- Closing records **Closed By**, **Closed On**, the reason and an audit event. Original operator,
  source/version hashes and segment confirmations remain intact. It does not confirm printing,
  cancel the DN/Invoice, change stock, or automatically send another print. A changed job must
  be reloaded and reviewed before office closure; retrying an already closed office request
  preserves the first closure. Prepare a new print only after reviewing any physical output.
- Direct print requires HTTPS, Web Crypto, browser storage and Web Locks. One printer panel owns
  the device handoff lock at a time. V2 also requires IndexedDB and browser tab messaging; its private key is non-exportable
  and isolated by origin/ERP user. In-memory signing authority is invalidated when leaving the
  panel or changing operator/ERP user; the same ERP user/session may restore an approved key.
  Legacy keys remain memory-only. Prepared app links are never restored or automatically opened.
- Native format HTML and raster remain transient. The database retains source/version hashes and
  operator confirmation metadata, not images, private/legacy signing keys, print URIs or durable
  presigned URLs. The separate **CFG Kanban Print Browser** record retains a public key,
  verification code, ticket/session hashes, initiating user, authorization reference, expiry and approval/revocation
  times. System Managers may inspect it; browser/device state changes use the controlled endpoint.
- Direct rendering supports static HTML/CSS and same-origin/private/data image assets, plus the
  exact authorized delivery-signature endpoint described above. An arbitrary external
  QR/letterhead image is rejected rather than silently omitted. Use normal ERPNext print or adapt
  the format asset. Complex CSS, script-rendered widgets and very large documents may need normal
  print. Always inspect the raster, especially an e-Invoice QR. A signed bridge handoff is not proof
  that the companion app version, Bluetooth model, cutter, fonts or printed QR are accepted.
- The sandbox CSP explicitly permits the current ERP site origin for stylesheets, images and
  fonts, as well as the existing inline/data assets. This avoids Firefox's blocked same-site
  resources in `srcdoc`/renderer clones, including native print CSS and BMP letterheads. Scripts,
  nested frames, connections and unrelated external origins remain blocked. No global Firefox
  privacy setting or server CSP is disabled. After deployment, reload Firefox without cache and
  resume the existing unfinished job; if a prepared raster manifest changes, use reasoned closure
  and a reviewed new job rather than bypassing the duplicate-print safeguards.
- Keep format values stable during a job. For an optional prepared timestamp in your format use
  `doc.flags.cfg_mobile_print_on or frappe.utils.now_datetime()`; source posting dates/times are
  preferable to a fresh current timestamp. Dynamic content can invalidate a resumed render.
- The Trip stock list shows **current whole-lorry custody**, including other commitments and QC
  holds. ERP and tag quantities describe the same material; do not add them. It does not authorize
  selling every printed quantity. Existing delivery allocation/FEFO/QC controls still decide usage. Collected old customer goods
are documented by their custody labels/Return Notes; they remain outside ERP stock until QC disposition.

At departure, **Start Route** fills the Trip's **Lorry Warehouse** from the verified loading
lorry. For older started Trips with a blank header, the stock-list rows and supplied format
heading use the frozen departure lorry. Custom formats may use `trip_vehicle_warehouse(doc)`
for the same heading. An office planner can reload the Trip and press **Sync Lorry Assignment**
to restore its stored header, including for custom formats that still read
`doc.vehicle_warehouse`. This does not change stock or the frozen route. Conflicting lorries,
changed source scope and missing permissions require reconciliation; no substitute lorry is guessed.

## Assigned Trip driver name and Employee ID

The supplied 80mm Trip stock format shows the assigned **Name (Employee ID)**. Trip forms,
driver/assistant labels, route views and Supervisor/GPS views retain the Employee IDs beside
names. Delivery Note, Invoice, Credit Note, Return Note and custody-label formats keep their
existing content. For a cloned Trip stock format use `{{ trip_driver_display(doc) | e }}`.

## Scanner and tablet controls

The panel has an Enter/Tab scanner input and a camera button. Scan an existing document/tag code
or use numbered fields (`CFG:SELECT:1`–`10`) and exact values. Document and return-row choices have
visible numbers. For required ERP tables the existing `DELIVERY_ADD_ROW`, `DELIVERY_NEXT_ROW`,
`DELIVERY_PREVIOUS_ROW` and `DELIVERY_INPUTS` commands remain supported.

Printable labels are in **Kanban Operator → Scanner Command Labels → Driver Mobile Printing**:

| Command | Action |
|---|---|
| `CFG:CMD:MOBILE_PRINT` | Open the selected stop’s document panel |
| `CFG:CMD:PRINT_SETUP` | Device printer setup |
| `CFG:CMD:PRINT_NATIVE` | Open native ERPNext print |
| `CFG:CMD:PRINT_SEND` | Prepare the direct job / current segment (never automatically resend) |
| `CFG:CMD:PRINT_OPEN` | Open the approval link in pairing mode, or the fresh segment in print mode |
| `CFG:CMD:PRINT_CONFIRM` | Operator confirms physical output of the current segment |
| `CFG:CMD:PRINT_UNKNOWN` | Record an uncertain physical result |
| `CFG:CMD:PRINT_PAIR` | Start browser approval, or pair a deliberately selected legacy key |
| `CFG:CMD:PRINT_PAIR_BROWSER` | Explicitly select browser approval from either pairing mode |
| `CFG:CMD:PRINT_PAIR_LEGACY` | Show the legacy key input for older companion builds |
| `CFG:CMD:PRINT_FORGET` | Remove this user's local approval/key and revoke own server registration; remove device trust in the companion too |
| `CFG:CMD:CREATE_DRIVER_INVOICE` | Open the separate Invoice action |
| `CFG:CMD:CREATE_RETURN_LABEL` | Open the custody-label action |
| `CFG:CMD:MOBILE_PRINT_BACK` | Return to document choices |
| `CFG:CMD:CONFIRM` / `CANCEL` / `REFRESH` | Confirm/check approval / close safely / read back result or check approval |

See [native/device acceptance](TEST_DRIVER_MOBILE_PRINTING.md) before accepting this phase.

## Customer QR document automation (26 November 2026)

Open the customer's **CFG Kanban Customer Scan Point** on its normal DocType page. Under
**Driver Documents After Delivery / Return Collection**, choose independently:

- **Auto Print Delivery Note — 2 Copies**: queue the submitted DN after delivery and required
  proof finish. The Company's configured Delivery Note Print Format and signature requirement apply.
- **Auto Create Draft Sales Invoice**: use the existing native Delivery Note mapper. This action
  always creates/reuses a **Draft**, including when the Company's manual driver invoicing policy
  permits automatic submission. It never posts another stock movement or changes naming rules.
- **Auto Print Draft Sales Invoice — 2 Copies**: print the single exact linked Draft. Enable the
  creation option too if the system should create it; print-only never creates an invoice.
- **Auto Print Return Custody Note — 2 Copies**: queue the existing **Temporary Return Note** for
  a collected old return or QC refusal case. This is the Return Case document, not a new stock
  tag, custody label, customer credit, or QC receipt.

All four options default **off**. They apply when a stop completes or a return is collected;
changing a profile does not backfill past deliveries. Each source gets a durable
**CFG Kanban Stop Document Task**. A stop with several DNs gets separate document steps per DN.
A fully refused delivery without a DN does not generate an invoice.

Stock/Sales/System Managers who can edit Customer Scan Points select these options. The existing
Company **Mobile Print Profile**, native source-document Read/Print permissions, Sales Invoice
Create permission, operator Complete authority and assigned-Trip access remain required. Disabled
Company invoicing stays disabled. If the Company's policy is Automatic Submission, its existing
named-operator/Submit authorization still applies; the automatic customer task nevertheless stays
Draft. Assistants use their own operator session; they cannot resume another person's print job.

After completion the customer stays selected. The document panel opens, creates the selected Draft Invoice first, and prepares the next
selected print step automatically. Draft creation does not wait for paper copies. **Print / Open Label Bridge** sends only the current copy; inspect the
paper and choose **Confirm Segment Printed**, tear it off, then tap **Print** for the office copy.
Long documents still require their existing segment confirmations. Opening the companion app is
not a printer acknowledgement. No copy is silently resent.

A failed setup step remains pending on the checklist. Other independently usable steps may proceed
following a confirmed rejection. An uncertain network outcome freezes the original request: use
**Read back result / Retry original request**. Do not prepare a replacement job. If ERP requires
custom mandatory invoice data, use the existing **Create Invoice** editor or let Accounts prepare
the exact linked Draft, then continue the checklist. Existing unfinished manual jobs must be
resumed by their owner or closed by authorized office staff with a reason. Closed automatic jobs
are not recreated automatically; use the existing reviewed manual reprint if needed.

Drivers may close the panel and select any other allowed customer. Printing does not introduce a
travel/stop gate. Return later through **Documents / Print / Invoice → Continue customer documents**;
use its optional **Customer document task** selector for a particular pending step. Confirmation
updates come from the original mobile print job, not from opening the preview.

**Current Customer**, at the top of Driver Route, scrolls past the map to the selected customer's
details and restores scanner focus without scrolling back up. The selected stop is remembered per
operator and Trip and is validated against the currently authorized Trip. Office route order and
next-stop recommendations remain separate from this viewing preference.

Scanner Help / printable **Driver Mobile Printing** commands:

- `CFG:CMD:DRIVER_CURRENT_CUSTOMER`: scroll to customer details, including from a document/action panel.
- `CFG:CMD:PRINT_STOP_DOCUMENTS`: open/resume the current customer's checklist; within Documents it
  continues the selected task or the next pending one. Close an unfinished delivery action first.
- Existing `PRINT_OPEN`, `PRINT_CONFIRM`, `PRINT_UNKNOWN`, numbered `CFG:SELECT:1`–`10`, camera and
  `CANCEL` continue to operate the same print jobs and retain unresolved requests safely.

Run the normal app migration/build/cache steps to install the new task DocType and four default-off
fields. No ERPNext/Frappe upgrade, document renumbering or stock conversion is needed. Live native
ERPNext, multi-tab/multi-operator, signature, Bluetooth and kiosk acceptance remain separate from
offline development tests; record them in [the acceptance checklist](TEST_CUSTOMER_STOP_DOCUMENTS.md).

## Return custody form controls — 27 November 2026

**Create Return Custody Label** now completes its form even when the native Select fires a change
while controls are still being constructed. The notice is informational. Beneath it, choose the
collected return Item and enter its stock-UOM label quantity. A single eligible Item is selected
and its remaining unlabelled quantity is suggested; several Items need an explicit choice.

Open the exact customer stop where the goods were collected. Only old customer-return goods
Awaiting QC Receipt are eligible. Existing custody labels reduce the unlabelled balance; reprint
those labels from Documents. Company-owned refusals and returns already received by QC retain
their separate workflow. No stock or credit is created by a custody label. Offline Chrome and
Firefox tests cover synchronous Select initialization and lost-response readback; live device and
printer checks remain pending. See [field acceptance](TEST_DRIVER_FIELD_WORKFLOW.md).

## Optional custody-label auto print — 27 November 2026

Office enables **Customer Scan Point → Driver Documents After Delivery / Return Collection →
Auto Print Custody Label After Creation** for the exact site. It defaults off. Set the Company's
**Mobile Print Profile → Custody Label Print Format** to the desired ERPNext Print Format.

On Create Custody Label, the driver sees whether this policy is On or Off. On creation, an enabled
policy prepares one copy of exactly that new label. A paired/approved Label Bridge receives the
first handoff automatically when browser permissions permit. Otherwise use the ready Print button;
an unpaired device must pair first. Check the physical output and confirm Printed. Extra long
labels retain normal segment confirmations. This is the only creation-time automatic handoff in
this print panel; ordinary documents and reprints retain their explicit Print buttons.

A label that was created remains available if print setup or rendering fails. Do not create the
same physical label again to work around a print failure. Recover its existing job from Documents.
Lost-response recovery never automatically resends a label. Native permissions, Return Case/Item
quantity checks, reprint reasons and unfinished-job ownership remain. No stock or credit is posted.

Deploy with normal CFG migration/build/cache clear, then hard-refresh the browser. Real Android/
Label Bridge/physical-printer and live ERPNext acceptance remain pending.
