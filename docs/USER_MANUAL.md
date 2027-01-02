# CFG Kanban Code-Verified Operating Guide

**Application:** CFG Kanban for ERPNext/Frappe v15  
**Guide version:** 3.12

**Updated:** Reject-aware Job Card, Manufacture and physical Card completion (native acceptance pending)

**Scope:** Current repository code; Frappe/ERPNext v15

**Canonical file:** `docs/USER_MANUAL.md`

**3.12 Reject-aware completion:** A Job Card can complete at **99 good + 1 recorded reject/native loss = unchanged target 100**. Exact non-cancelled progress substantiates loss; an automatically inferred shortfall does not. Material-consumption readiness, auto/deferred native submission and final Card reconciliation use the verified balance. Accepted Manufacture quantity remains **99**; the native header is **100 gross**, loss **1**, actual finished-stock row **99**. Posted ERP quantities and all existing QC/material/Company/crew/Batch/certificate/tag checks are required before Card release. No target/progress/role changes or live recovery run occurs automatically. Use the printable `CFG:CMD:COMPLETE_JOB_CARD` plus existing Prepare Receipt, numbered Select/Confirm/Cancel and Submit Materials controls. [Exact MFG-WO-07219 recovery guide and boundaries](REJECT_AWARE_PRODUCTION_COMPLETION.md) · [Acceptance record](TEST_REJECT_AWARE_PRODUCTION_COMPLETION.md).

**3.12 consumption-validation follow-up:** Operation-owned Material Consumption Draft creation and native submission now use the same verified **good + reject/loss** balance. A completed Job Card with 99 good and 1 recorded reject can account for 100 processed without increasing input consumption or finished stock. An inferred or mismatched loss stays blocked. After deployment, retry the original consumption step; keep the existing progress, completed Job Card and target unchanged.

**3.11 Paged Genealogy History:** **History / Evidence Pages** replaces the Page's former full-graph load. One section loads 20 history rows or 10 fill episodes, with stable forward/back pages, a seven-site-date default, exact document reference search across older dates, applicable source-field filters, exact former-fill/trace/Run inspection and freshly authorized current-page printing. Successful background revalidation preserves the page and scroll after a minute; it does not extend Employee inactivity expiry. Revocation, a changed operator/browser and stale data that cannot be revalidated still clear protected facts with a reason. Existing native/Company-scoped mirror checks, foreign redaction and scanner controls remain. No audit records, stock records or permission assignments are changed. New printable `GENEALOGY_HISTORY`, `GENEALOGY_FILTERS`, `GENEALOGY_SEARCH`, date, inspect and container commands join the existing section, tag, page, print, cancel and scroll labels. G3 lazy graph and G4 scoped lifetime reports remain separate. [Operator/dev guide](GENEALOGY_G2_PAGED_HISTORY.md) · [Validation record](TEST_GENEALOGY_G2_PAGED_HISTORY.md).

**3.10 Genealogy current overview:** The existing Full Genealogy entry now first shows authorized live Stock Tag/container contents and five latest quantity/movement activities without traversing its graph. Original loaded quantity and the permanent container's own zero never replace a live fill. Pending ERP declarations stay separate; unavailable or restricted contents are not reported as empty. Ten-row current-content pages, a fixed scanner, clear loading/retry and explicit **Load Full Evidence** preserve access to existing histories. New `GENEALOGY_DETAILS` / `GENEALOGY_OVERVIEW` labels join existing choice, page, refresh, print, cancel, camera and return controls; SCROLL labels work here too. Current print is freshly authorized and bounded. The 60-second displayed-facts boundary and all native/Employee/Company/source/browser checks remain; a technical error or view expiry does not remove the operator credential. [Operator/dev guide](GENEALOGY_G1_CURRENT_OVERVIEW.md) · [Pending native acceptance](TEST_GENEALOGY_G1_CURRENT_OVERVIEW.md).

**3.09 Workstation output next actions:** Station Display, Plant Queue, Supervisor Sequence Control and paired TVs now show reported output **waiting to bundle/tag** and declarations **awaiting Manufacture**, even when the operation is complete and Show Completed is off. Enable **Show Output Bundling / Receipt Next Actions** in the Dashboard Profile and select the real Washing station; keep the Production Master's existing Output Packing Workstation aligned with physical work. Partial receipts, other-station declarations and cumulative top-ups are counted once. Pending receipt references and feedback exceptions remain visible, separately from dispatch and Good/Target KPIs. [Settings, feature integration audit and dev checks](WORKSTATION_OUTPUT_DISPLAY.md).

**3.08 Certificate Progress scan guidance:** **Report Certificate Progress** now uses the same fixed **Latest validation result / Next action**, visible micro-lot Good/Reject totals and scanner dock. All certificate fields, receiving-tag choices, balances and full diagnostics stay expanded below. The existing four SCROLL labels, configured compound CMD labels, certificate field selection and quantity/Confirm/Cancel controls retain their meaning. Saved-request locking, correlated rejection and exact retry across Cancel/reopen or reauthentication are preserved. Physical progress remains pending ERP; source Manufacture and submitted Repack still control certified stock release. [Operator steps and native acceptance](CERTIFICATE_PROGRESS_SCAN_COACH.md).

**3.07 Report Progress scan guidance:** Production and Process Cards now share the approved fixed **Latest validation result / Next action** layout, with visible Good/Reject totals and scanner dock. Supporting quantities, notes, material use and operation checks stay expanded below. The existing `SCROLL_UP/DOWN/TOP/BOTTOM` labels scroll these details too. Good/Reject increments, explicit material choice, stock UOM and zero-for-BOM behaviour retain their existing rules. New `PROGRESS_CHECKS`, `PROGRESS_MATERIALS`, `PROGRESS_YES` and `PROGRESS_NO` labels make configured visible/editable checks scanner-operable, with numbered/paged Select values and ISO date input. Required, conditional and read-only rules still apply; no report is auto-approved. Server denials remain red with complete messages and entered values retained; unknown submission outcomes require refreshing/checking recorded progress rather than automatic resubmission. Existing progress/WIP/ERP gates and permissions remain authoritative. [Operator steps, exact commands and native acceptance](REPORT_PROGRESS_SCAN_COACH.md).

**3.06 Material Run scan guidance:** **Start Material Run** keeps **Latest validation result**, **Next action** and its original scanner dock visible. Large symbols accompany green captured/checked, amber checking and red rejected/missing states. Supporting fields, the complete red/green checklist and full diagnostic text remain expanded below; no arrow or extra click is required. Print **Material Run Details Scrolling** labels: `CFG:CMD:SCROLL_DOWN`, `CFG:CMD:SCROLL_UP`, `CFG:CMD:SCROLL_TOP`, `CFG:CMD:SCROLL_BOTTOM`. They scroll details without changing selected inputs, quantities, armed boundary capture, CMD data or retry tokens. Scanner refocusing does not move the viewport. All original CMD/number/source-first/Hopper/choice/Confirm/Cancel rules and exact server checks remain in force; Start Operation remains separate. [Operator guidance, command scope and native checks](MATERIAL_RUN_SCAN_COACH.md).

**3.05 Driver genealogy access:** **CFG Driver Route Operator** now qualifies for read-only Full Genealogy and fresh fixed printing through personal native Company permissions or an active Company-scoped Employee mirror. **HR Manager alone does not qualify.** Shared terminals still require an authenticated Employee, a current qualifying mirror, the Company's enabled **Allow Material Genealogy** bridge and private executor Read. Migration adds only missing approved source Read, preserves existing role mutation rights and grants no User roles or stock transaction permissions. Authenticated All/Desk User common-master Read is retained only after a mirror matches; it cannot replace missing Company authority. Existing Company/Warehouse/Item/Batch/tag/field restrictions, foreign-segment masking and hands-free controls remain in force. An unused printed label has registration only, not stock genealogy. [Permission matrix and HR-EMP-00044 setup](FULL_MATERIAL_GENEALOGY.md#driver-only-setup-for-hr-emp-00044).

**3.04 Certification receiving-tag review:** In the existing shared **Start Certificate Process** dialog, select sources/quantities, then scan **Certificate Output Tag** (`CFG:CMD:CERTIFICATE_OUTPUT_TAG`) and the intended receiving tag before Start. The first pending top-up onto active stock now compares the incoming and existing original Work Orders through actual declaration/stock genealogy, even when the Certificate Cycle's WO is blank and expiry dates match. A mismatch names the tag, quantity and both WOs. **1. Use Separate Tag** is first; inputs stay selected while the replacement is scanned. **2. Continue With Standalone Top-Up** is available only when permitted and requires an explicit choice. Unknown/mixed genealogy requires a separate tag. Select 1–10, Confirm and Cancel reuse the existing scanner controls; focus is restored after warnings, scans and cancellation. Preview creates no claim, reservation or ERP posting. The acknowledgement is bound to the exact sources/tag/genealogy and rechecked under the destination lock when progress claims output. Existing pool join, Batch, expiry, certificate, exact-source and ERP-settlement gates remain in force. Already recorded claims/history are unchanged. [Operator steps, exact fields/API and dev acceptance](CERTIFICATE_RECEIVING_TAG_REVIEW.md).

**3.03 Back-to-back Order to Make:** An administrator-configured, disabled-by-default policy links a seller SO to one internal PO and manufacturer SO using native ERP authority and durable exact source-line claims. Finance approval, narrow execution User and Company scope are required before enabling. The manufacturer Demand waits for separate approval; **Sales Order Exact Quantity** uses no Batch, existing-FG substitution or cross-order pooling. Native partial Manufacture, exact tags/bins, certification and linked intercompany DN/PR preserve traceability. No route, User assignment, historical replay, production or invoice is created by migration. [Configuration and safeguards](BACK_TO_BACK_ORDER_TO_MAKE.md) · [Dev setup/pilot](USER_GUIDE_BACK_TO_BACK_ORDER_TO_MAKE.md) · [Pending native acceptance](TEST_BACK_TO_BACK_ORDER_TO_MAKE.md).

**3.02 Read-only permission migration correction:** Genealogy and Inventory Viewer setup now create new permission rows with every right explicitly set, avoiding native `Custom DocPerm` defaults such as `export=1`. Existing non-owner level-0 rows receive only the approved Read/Report additions, without normalizing other roles or changing owner/higher-level rules. The original preservation checks remain enabled. Genealogy setup uses its own savepoint and restores its Role/permission changes on failure; the error identifies the affected DocType. This fixes the installation path without assigning broad stock roles, changing Employee mirrors or changing stock. Native framework helper/default regressions supplement the original adapters. [Cause, safe retry and validation](FULL_MATERIAL_GENEALOGY.md#migration-stopped-at-the-permission-preservation-check).

**3.01 Full Material Genealogy:** Personal native **CFG Kanban Stock User** and active Company-scoped Employee mirrors can investigate and print authorized Stock Tags on the existing Explorer. The additive migration grants only approved source Read; no ERP transaction rights or User role assignments. **Kanban Terminal** always requires its Employee session, current qualifying mirror, **CFG Kanban Permission Bridge → Allow Material Genealogy** (`allow_material_genealogy`, default off) and executor Read; broad terminal native roles cannot supply missing Employee authority. Explicit Company/Warehouse/Item/tag/source/field checks apply to every scan, linked root, page and fresh fixed print. Foreign segments remain opaque, non-clickable boundaries. WO/Job Card/material-use, Manufacture/Repack, certificate set/revision/increment/report, expiry, container/serial, manifest/delivery and movement evidence are separately labelled and paged. No pending claim implies released stock. The browser clears revoked/changed/expired investigations and rejects late operator responses. Existing scanner controls remain available with the printable `GENEALOGY*` command group. [Setup and exact permission matrix](FULL_MATERIAL_GENEALOGY.md) · [Acceptance record](TEST_FULL_MATERIAL_GENEALOGY.md).

**3.00 Inventory Viewer:** **CFG Kanban Inventory Viewer** supplies dedicated native Read plus Handling Unit Report access, with no new stock-document mutation grants or automatic User role assignments. Operational Inventory Balance now applies current native Company/Warehouse/Item/source and field permissions to posted summaries, Tag Detail, pending certificates, Operation WIP, reservation figures and ERP Bin comparisons before aggregation. Summary cards use authorized results. Viewer-only users need explicit Company User Permissions; Warehouse restrictions and native tree descendants remain enforced. Native managers keep their existing permission matrices and authorized scope. Missing/incomplete optional access displays **Unavailable**, not zero. Direct report API, internal native reads and authorized CSV/Excel exports are fresh-only; saved results, files/aliases and deletion paths are guarded while audit records remain stored. The native slow-report timer cannot enable prepared mode for this report. Employee mirrors never grant native report/stock rights; existing Company-scoped bridges and scanner flows are unchanged. [Role matrix, setup and compatibility](USER_GUIDE_INVENTORY_VIEWER.md) · [Native acceptance](TEST_INVENTORY_VIEWER.md).

**2.99 Printed Item Barcode gate:** Certificate Process Masters can enable **Require Printed Item Barcode Before Start** (`certificate_process_require_item_barcode`, default off). **Item Code Shared by Brands / Print Variants** (`certificate_process_shared_item_code`) requires an explicit Card **Approved Printed Item Barcodes** (`certificate_item_barcode_allowlist`) list; `certificate_print_variant` is a display label. Released Runs freeze the expected Item and rules in `item_barcode_policy_json`. The existing Start dialog checks the printed ERPNext Item Barcode before each exact Stock Tag/bin source, displays **Item Barcode Verified**, and keeps mismatch warnings inline with scanner focus ready. `CFG:CMD:CERTIFICATE_ITEM_BARCODE` re-arms the step; existing quantity, Select 1–10, paging, Confirm/Cancel and Enter/Tab controls remain available. Quantity edits on the same source reuse its proof; changed source/Batch/bin contents invalidate it. Both server start paths check every source before any reservation. Accepted proof is retained in Run/Input `item_barcode_evidence_json` and existing Kanban Events. Pending production remains unposted until its original Manufacture and authorized Repack settle. Work Order operation controls are unchanged. [Setup, exact fields/APIs, scanner steps, scope limits and native acceptance](CERTIFICATE_PRINTED_ITEM_BARCODE.md).

**2.98 Reservations and Consume Pending:** **Kanban Logistics** scanned tag/bin views and **Kanban Operator** Cards now have **Reservations / Consume Pending**. The shared, read-only provider `cfg_kanban.services.reservation_inspection.inspect` shows current tag reservations, unused Material Draw holds and exact sources of recorded-but-unposted use. It identifies the Work Order, Job Card, Cycle, Material Run, Draw, trace/ERP Draft and native Standard Quantity WIP Bin supply/consumption records where authorized. A Card uses its current Cycle's exact WO, including shared operation cycles; a bin resolves only current Loaded content identities. **Consume Pending Only** filters recorded use; eight rows load per page. Authorized Supervisors with `can_override` and current native or Company-scoped mirrored Stock Entry Write permission can **Review Release → reason → Confirm** to cancel one Draft input trace reservation or invoke the existing whole-Run **Release unused** recovery after reviewing every affected source. Server locks, read/field/Company/operation/warehouse checks, stale-review rejection and stable retry tokens preserve used quantities and audits. No ERP entry is submitted/deleted and no stock balance is reset. Certification and logistics commitments keep their existing workflows. Print `CFG:CMD:RESERVATIONS` and the `RESERVATION_*` commands from Scanner Command Labels; Select 1–10, Enter/Tab, Confirm/Cancel, source/reason entry, pagination and focus restoration remain scanner-operable. [Panel steps, exact fields, tank example and site acceptance](USER_GUIDE_RESERVATIONS.md).

**2.97 Pending Settlements and History:** **Kanban Operator → Certificate Settlements** now opens **Pending Settlements** for the scanned Card. Completed/cancelled Finish Once Runs appear in **History**, with no audit deletion or status backfill. Search by Run, Cycle, Repack or visible output tag; filter inclusively by **Physical Finished From / To**. Each view loads eight rows per server page using physical-finish time and Run ID, so the previous 80-pending/20-history caps no longer limit this browser. **Next Page / Previous Page**, numbered Select 1–10, Confirm and Cancel remain scanner-accessible. Print the new `SETTLEMENT_*` filter/view/page labels from Scanner Help. Current Company, Card, Master, Employee and Supervisor access applies to every page/count. History is read-only; existing pending retry/cancellation and per-Run ERP posting policies are preserved. [Operation, exact API/fields, scanner labels and acceptance](CERTIFICATE_SETTLEMENT_BROWSER.md).

**2.96 Shared-tag continuation repair:** Shared pending output validation and release now copy locked Frappe Documents through `as_dict()` while retaining support for dictionary query rows. This fixes `TypeError: 'CFGCertificateOutput' object is not iterable` after the first increment posts. Original groups, claims and signed physical evidence remain intact. For **103-25**, the supplied diagnostics show **PCRUN-2026-00027 / MAT-STE-12364** already posted; retry failed **00028** through the existing authorized settlement action after deployment. Its saved **Create Draft for Review** policy still requires office submission of the prepared Repack. Continue **00029–00035** in order; the tag remains held until all pending increments settle. [Exact continuation steps and validation](CERTIFICATE_PENDING_TAG_SHARING.md#continuing-tag-103-25-after-the-document-conversion-failure).

**2.95 Certificate settlement with no expiry:** A certified output may inherit general fields such as `output_serial` without inheriting an expiry date. Repack submission now activates that output with `expiry_date` left blank when neither inherited nor printed expiry is present. When dates exist, the earlier applicable date is retained. Source stock, exact claims, submitted-Repack gating, evidence snapshots and retry accounting keep their existing rules. For the reported `MAT-STE-12363` failure (`ValueError: min() iterable argument is empty`), check the saved document status after updating: retry the same Draft rather than reporting physical work or preparing another Repack. A submitted entry uses the linked Run's existing **Reconcile Submitted Repack** action. [Cause and retry steps](FINISHED_CERTIFICATE_DATA.md#certificate-repack-with-general-fields-and-no-expiry).

**2.94 Material confirmation columns:** **Actual Qty** now appears beside **Item** in the Production material confirmation tables, including **Confirm Manufacture Receipt → Actual Input Consumption**. **Table Columns** lets each operator show/hide optional **Stock UOM, Source Warehouse, Available and Operation**, reorder all six columns and restore the default. Item and Actual Qty stay visible. Choices are saved per ERP login, Kanban Employee and table kind in that browser; they do not change material values, permissions or posting policy. Manufacture Receipt also supports numbered material selection and `CFG:QTY:MATERIAL:n` / `+n`, with ten choices per page. Exact recorded Material Run consumption remains outside the editable table. For the current usage example, enter **80** for **KANBAN_CENDOL_RW1** while keeping the separate **PLS_WR1,5 = 100** evidence. Print **Materials: Table Columns** and the four **Columns:** commands from Scanner Help; Confirm applies a layout and Cancel discards its unsaved changes. [Settings, commands and acceptance](MATERIAL_CONFIRMATION_COLUMNS.md).

**2.93 Reserved consumption and scan balances:** Submitting an existing ERP reservation now checks only its demand on unreserved stock. An older unposted Material Run still holds its quantity; it no longer prevents another Work Order from posting material already reserved on its own trace. Existing native stock/trace authority, idempotency and final-Manufacture exclusion remain in force. Certification source/output scans now display **Stock Balance and Linked Transactions**, and the same view appears when inspecting Stock Tags/bins in Logistics. Posted tag stock, trace/tag reservations, Material Run holds, pending production declarations and pending certified output stay distinct. Confirmed Certification inputs use their original claim/HUT/declaration, even after a physical bin is reused. Extra reads preserve scan commands, focus, staged quantities, retry identities and safe dialog/user switching. [MFG-WO-07216 retry, exact balance definitions and acceptance](MATERIAL_RUN_SETTLEMENT_AND_SCAN_BALANCES.md).

**2.92 Certificate display and operation-panel order:** In **Kanban Logistics**, scan a Stock Tag or reusable bin to see **Certificate Details** inline: issued name/code/revision, stored status, validity, configured captured fields and recent report quantities. A bin displays only its current loaded stock identities. Pending certification is explicitly unreleased, including pending additions to an existing tag. Printed expiry remains separate from certificate validity. Native and current Company-scoped mirrored Read permissions govern the additional data; private evidence and media are excluded. On **Kanban Operator**, Production **Job Card Execution Lanes** now follow the main Card details before material, ERP and summary sections. Lane order, controls, hands-free mode, scan commands, CMD handling, focus restoration and refresh safeguards retain their existing behaviour. No new setting or scanner command is required. [Operation and acceptance checks](STOCK_CERTIFICATE_VIEW_AND_OPERATION_ORDER.md).

**2.91 Shared pending certification tags:** Compatible physically finished cycles from the same original production WO can add to one pending output tag. Each keeps its own claims, typed reports, finisher and exact Repack. System-owned `CFG Certificate Output Pool` coordinates the hold; later `CFG Certificate Output` rows retain `output_pool`, `pool_sequence` and `output_tag_mode = Pending Top-up`. Submission follows physical increment order and the saved posting policy. The entire tag stays held until all pending additions settle or are physically reconciled through controlled cancellation. WO, Item, Company, UOM, Batch, certificate revision, shared fields and expiry must match; different per-report boundaries remain separate evidence. Existing commands/focus and native/mirrored authorization apply. Migration changes no live Run. [Setup, exact fields, 103-24 transition and acceptance](CERTIFICATE_PENDING_TAG_SHARING.md).

**2.90 Certificate Finish Once:** Enable `CFG Kanban Master.certificate_process_finish_once` for **Stock and Declared Output / Consolidated Partial Progress**. **Finish Physical Certification** / `CFG:CMD:CLOSE_CERTIFICATE_PROCESS` records the exact physical result once and releases the reusable Card while the old Run/Cycle remains pending ERP. Submitted exact-source Manufacture feedback queues a private settlement job. The saved `posting_mode` is followed: prepare a Draft for authorized office review, or submit under the recorded finish confirmation when current rights permit. Output remains blocked until native Repack submission. Mirrored execution additionally needs the Company bridge's `allow_certificate_settlement`; native permissions remain available. **Finished Certificate Settlements** / `CFG:CMD:CERTIFICATE_SETTLEMENTS` shows scoped history, with audited Supervisor retry/cancellation using a detailed reason. Later settlement never clears a newer Card Cycle. No existing Run is opted in by migration. [Setup and existing Run transition](CERTIFICATE_FINISH_ONCE.md) · [Acceptance](TEST_CERTIFICATE_FINISH_ONCE.md).

**2.89 Certificate settlement feedback:** Recording a micro-lot now acknowledges that progress was saved and its output remains pending ERP consolidation. **Close and Prepare Consolidated Repack** / **Check Stock / Prepare Repack** reports whether the exact source is still pending, a Draft Repack was prepared, or certification completed. The waiting popup and panel identify the pending claim quantity and original declaration; they do not change the source Manufacture quantity. Failed or unconfirmed requests remain visible and preserve recorded work. Existing scanner Confirm/Cancel use the same action. [Pending 5-piece top-up against a 75-piece Draft Manufacture](USER_GUIDE_CERTIFICATE_INCREMENTAL_OUTPUT.md#pending-top-up-with-an-existing-draft-manufacture).

**2.88 Skip-WIP source consistency:** A tracked Material Run must use the released ERP component Source Warehouse for its exact Item and operation; a general Master source does not replace a component override. Setup, release, preview, locked confirmation and progress use refuse conflicting scan/tag warehouses before use is recorded. Unposted draws hold their source against unrelated movements. **Review Material Source Recovery** / `CFG:CMD:MATERIAL_SOURCE_RECOVERY` offers a Supervisor-only, evidence-reviewed exception for exact already-used draws; it does not alter the WO, completed Job Card or original scans. Current tag and native warehouse history must agree first. Submitted consumption is excluded from final Manufacture even when the approved legacy source differs from the WO estimate. Settlement displays returned **100.0** directly and missing **Available** as **Unavailable**. [Configuration and MFG-WO-07214 recovery](SKIP_WIP_MATERIAL_SOURCE_RECOVERY.md) · [Acceptance record](TEST_SKIP_WIP_MATERIAL_SOURCES.md).

**2.87 Practical finished-output bundling:** **Bundle / Tag Finished Output** can combine compatible report tranches into one physical tag/bin, take a partial amount from a tranche and leave its exact remainder, and add compatible same-WO output to an unbound/unclaimed pending bin or an eligible ERP-backed fill. Enter the amount being added now. `CFG:CMD:OUTPUT_COMBINE` selects compatible sources; `OUTPUT_REVIEW` or first Confirm shows exact allocations, then Confirm records them. Multiple shared-value/expiry groups require a numbered choice. Existing QR/fill identity is retained; stock changes only after native Manufacture. `CFG Kanban Output Declaration.bundle_increments_json` preserves each addition and its sources, and `CFG Kanban Production Output Claim.physical_container` pins ERP-backed bin top-ups to the exact occupancy. Existing single-report declarations and the shared Certification Card remain supported. [Setup and operation](FINISHED_OUTPUT_BUNDLES.md) · [Acceptance](TEST_FINISHED_OUTPUT_BUNDLES.md). Early partial Manufacture remains separate.

**2.86 Controlled unproduced short close:** Enable `CFG Kanban Settings.enable_production_short_close` after reviewing the [operating guide](CONTROLLED_UNDERPRODUCTION_SHORT_CLOSE.md). A scanned, scoped Supervisor can request and approve an immutable `CFG Kanban Production Short Close`, replan eligible Draft Job Cards using native save/submit, then finalize only after exact Manufacture stock, material, output-tag and QC settlement. The original Work Order target is retained; the missing quantity is recorded as unproduced, never invented rejects/loss. Native users keep their native permission path. Mirrored users additionally need `CFG Kanban Permission Bridge.allow_supervisor_panel` and `allow_production_short_close`, the reviewed matrix and executor rights. **Production material control → Supervisor Short Close** and the Supervisor Centre queue use the same fixed worker. Scan `CFG:CMD:PRODUCTION_SHORT_CLOSE`, numbered choices, `CFG:QTY:GOOD:n`, reason and Confirm; Approve/Replan/Finalize/Withdraw each have printable commands. Safe Cancel retains pending retries. [Acceptance and explicit limitations](TEST_CONTROLLED_UNDERPRODUCTION_SHORT_CLOSE.md). No live records were changed; production acceptance remains open.

**2.85 Card-configured Material Run scan commands:** On `CFG Kanban Card`, open **Material Run Scan Commands** and select **Normal and CMD** to reuse the plastic-bag data QR accepted by Certification. Choose the same approved Certificate Type, boundary field and optional shared Date expiry field. `CMD:` fills reviewed label data; scans without that prefix retain normal boundary, additive-number, source, quantity and hopper handling. Existing runs keep their saved data. [Settings, workflow and acceptance](MATERIAL_RUN_COMPOUND_SCAN.md).

**2.84 Finished Stock Tag certificate fields:** In Production Master → Certificate Data Bindings, select **Finished Stock Tag**. Map a shared Date to `expiry_date`, or any configured Date/Data/Integer/Float capture field to `certificate_data`. Exact Material Run / Production Progress and station declarations bind the fields to each newly posted Stock Tag or permanent-container fill. No finished Batch is required. Logistics tag scans show expiry and inherited fields. See [setup and recovery](FINISHED_CERTIFICATE_DATA.md) and [live acceptance](TEST_FINISHED_CERTIFICATE_DATA.md). Early partial Manufacture remains a separate package.

**2.83 Shared-terminal supplier receiving:** Enable **CFG Kanban Permission Bridge →
Enable Supplier Receiving Bridge** for the receiving Company. Confirm Supplier Receipt
can queue the existing ERP Command through the private execution user with current
Company-scoped mirrored rights, while directly authorized users retain the native
workflow. See [setup and acceptance](TEST_SUPPLIER_RECEIVING_BRIDGE.md).

**2.81 Supervisor Panel mirrored authority:** Enable **CFG Kanban Permission Bridge →
Enable Supervisor Panel Bridge** (`allow_supervisor_panel`) per Company. A real
Supervisor operator can load authorised Centre queues and approve/cancel initial
Signals through the private execution user, using the current mirrored Role matrix.
Custom manager-role names are supported; no direct manager role is granted to the
terminal. The panel displays employee identity and **Mirror**, preserves pending
requests across retries, and reports denied/failed Jobs visibly. Supervisor task,
QC, Company and ERP settlement rules remain authoritative. Native ERP forms,
configuration and controlled production-cancellation tools keep native permissions.
See [setup, matrix and acceptance](USER_GUIDE_SUPERVISOR_PERMISSION_BRIDGE.md).

**2.80 Initial Card activation approval:** Physical Unit and Batch Cards now have
**Initial Signal Approval** (`signal_approval_policy`): **Inherit Master / Settings**
(default), **Require Supervisor Approval**, or **Automatic Activation**. A setup
manager can configure each idle Card independently. The existing Activate / Consume
scanner and touch actions use the effective policy and record it on the Signal.
Mandatory gates, ERP permissions, purchase limits, QC and later approvals still apply.
See [configuration and acceptance](USER_GUIDE_CARD_ACTIVATION_APPROVAL.md).

**2.79 Incremental production output:** **Bundle / Tag Finished Output** now accepts
compatible Active/Released main tags. Several immutable declarations under one
Work Order share a system-maintained `CFG Kanban Production Output Claim`.
Their quantities are added only by submitted Manufacture feedback, preserving
the existing tag's origin and earlier stock/certificates. The topped-up tag stays
held until ERP settlement; certification of those additions waits for Manufacture.
Separate new tags retain early handoff. Existing receipt/Job Card/QC gates remain.
See [setup and acceptance](USER_GUIDE_PRODUCTION_OUTPUT_TOPUPS.md).

**2.78 Incremental Certificate output top-ups:** the shared **Stock and Declared
Output** Card now supports repeated micro-lots onto one pending tag and compatible
Active/Released main output tags, including a prior Run's output. Each group saves
its original quantity and identity, remains movement-held while pending, and adds
only this Run's quantity after exact source stock and submitted Repack settlement.
Controlled reversal preserves the existing tag's earlier stock and evidence.
Ordinary production declaration/staging rules remain unchanged. See the
[setup and acceptance guide](USER_GUIDE_CERTIFICATE_INCREMENTAL_OUTPUT.md).

**2.77 Native Dispatch and stable operator browser binding:** An enabled
Dispatch bridge now retains native source/field and Stock Entry permissions when
no current matching mirror is assigned. Matching mirrors and existing queued
mirror commands keep their independent limits. Native Scan/Prepare/Confirm stay
under the original ERP user; no roles are added. Operator browser binding now
uses the authenticated ERP Session object's identity instead of mutable request
context, while retaining cross-tablet rejection and action/Company checks.
Reload and scan once after updating; live-site validation remains pending. See
[stock access](TEST_DISPATCH_STOCK_BRIDGE.md),
[posting](TEST_DISPATCH_POSTING_BRIDGE.md) and
[session isolation](TEST_PARALLEL_OPERATOR_SESSIONS.md).

**2.76 Certificate-allocation warnings during tag reconciliation:** Loading tags
now continues when certificate movement totals disagree with the unbatched Item
closing balance. The comparison shows each unknown certificate quantity as
**Unresolved** and the actual **Overall Item stock (all certificates)** separately.
Verified same-warehouse decreases remain possible, with the warning retained in
Review, confirmation and audit. Increases/relocations require resolved allocation;
ERP stock, certificate identities, permissions and active-movement controls remain
protected. See the [procedure](USER_GUIDE_STOCK_TAG_RECONCILIATION.md) and
[acceptance](TEST_STOCK_TAG_RECONCILIATION.md).

**2.75 Individual Stock Tag corrections:** Same-warehouse verified decreases,
including zero, can be applied one tag at a time while an existing warehouse tag
excess remains. Review shows tagged totals before/after and **Remaining Tag Excess**;
an orange warning and confirmation keep the unresolved gap explicit. Increases and
warehouse moves still require full ERP coverage. Only selected tags change; ERP
stock, native permissions, Supervisor checks and audit remain protected. See the
[procedure](USER_GUIDE_STOCK_TAG_RECONCILIATION.md) and
[acceptance](TEST_STOCK_TAG_RECONCILIATION.md).

**2.74 Shared Certification Inputs:** one opt-in Certificate Card accepts identified
pending output and existing ERP stock, including mixed inputs. Physical inspection and
new pending tags may be recorded before source receipt; final Repack, certificate issuance
and tag release require exact ERP settlement. Optional certification remains independent
of source WO completion. See [setup and acceptance](TEST_CERTIFICATE_SHARED_INPUTS.md).
The existing production receipt/Job Card gates remain in force; this is not a new
partial-Manufacture receipt feature.

**2.73 Plain-number QR entry:** Scanner Help → **Print Command Labels** now
has separate **Number Input Values** and selectable **Plain Numbers** / **Add
Numbers** labels containing raw `100` / `+5`. In **Start Operation Material Run**,
`100` sets **New Output Boundary** and `+5` adds five; explicit Boundary Next handles
codes that also identify physical sources. Existing quantity/selection commands,
source validation and final confirmation remain protected. See
[setup and acceptance](TEST_NUMBER_QR_MATERIAL_RUN.md).

**2.72 Paired TV Company scope and sequences:** Network Display Manager now
selects explicit **Approved Companies** per Device, including its administrative
**Primary Company**. Browser Pairing supports **Stock Balance** and **Profile
Sequence**, including Sales sources from different approved Companies. Every
source keeps native approving-user Read checks and existing shared caches. TVs
finish every source page before switching, show stock as read-only text, and
clear inaccessible or stale content. Existing devices stay primary-only until
reviewed. See [exact setup](USER_GUIDE_NETWORK_DISPLAY_COMPANIES.md) and
[acceptance](TEST_NETWORK_DISPLAY_COMPANIES.md).

**2.71 Combined Profile sequences:** Create separate named **Dashboard Profiles**
with **View Type = Profile Sequence**. Choose ordered source profiles in
**Profiles to Cycle (display order)** (`sequence_entries`), each with its own
**Seconds per Page** (`page_seconds`, default 15). Kanban Floor completes every
current page of a source before moving on and loops the full list. Multiple
combinations can reuse the same profiles. Refresh, pause, stock drill-down and
current native access remain protected. The original increment was signed-in Desk only; version 2.72 adds explicitly scoped paired TVs.
See [setup](USER_GUIDE_DASHBOARD_SEQUENCES.md) and
[acceptance](TEST_DASHBOARD_SEQUENCES.md).

**2.70 Stock Balance multi-Item selection and Company headings:** **Dashboard
Profile → Stock Items** (`stock_items`, Table MultiSelect **CFG Kanban Stock
Item.item_code**) now selects several active Items. Empty means all permitted
Items within the optional Item Group filter. Migration preserves existing
single-Item selections in this list. Enable **Use ERPNext Company Abbreviations**
(`stock_company_abbreviations`) to use native **Company.abbr** in company column
headings; full Company scope and Warehouse details remain unchanged. See
[the setup guide](USER_GUIDE_STOCK_BALANCE_FLOOR.md#multi-item-selection-and-company-abbreviations--16-december-2026).

**2.69 Stock Balance Profile Read correction:** Fixed the false complete-scope
permission denial, including for Administrator. Frappe's permitted database-field
catalogue excludes parent Table containers. Stock Balance now validates the
`stock_companies`, `stock_warehouses` and `stock_columns` containers using their
actual metadata and Read permission levels, while checking child value fields
through the native parent-aware catalogue. Native Profile, Company, Warehouse,
Item, Bin and field permissions remain required. Deploy the correction and Refresh
the saved screen; no role grant or stock change is needed. See
[the correction and checks](TEST_STOCK_BALANCE_FLOOR.md#profile-table-read-correction--16-december-2026).

**2.68 Stock Balance Floor:** A new read-only **Stock Balance** Dashboard Profile
shows current posted ERP quantities across explicitly selected Companies and
non-Transit leaf Warehouses. Company totals open their matching Warehouse detail.
Choose and order Item, Item Name, Stock UOM, Company Balances, Combined On Hand and
Safety Stock in the shared Dashboard Column table. Native **Item.safety_stock** is
shown once per Item and compared with Combined On Hand; below-threshold rows can
be highlighted. This first increment uses the signed-in Desk user's native Read
scope. Multi-company paired TV and non-stock Operational Inventory remain separate
increments. See [setup and definitions](USER_GUIDE_STOCK_BALANCE_FLOOR.md) and
[acceptance record](TEST_STOCK_BALANCE_FLOOR.md).

**2.67 Stock Tag Reconciliation ERP balance correction:** Unbatched, non-serial
stock without live certificate splits uses the authoritative ledger closing
quantity rather than a lifetime movement sum. Absolute Stock Reconciliation
resets can make those numbers differ. Batch/bundle and certificate scopes remain
separate; real negative stock still blocks correction. After deployment, use
**Load Kanban Tags (No Scan)** again on the existing unapplied reconciliation to
refresh its saved comparison; this resets entered counts/selections. Re-enter
physically verified quantities, then Save → Review → Apply. No ERP adjustment is
created. See [balance recovery and limits](USER_GUIDE_STOCK_TAG_RECONCILIATION.md#erp-closing-balance-correction--14-december-2026).

**2.66 Stock Tag Reconciliation save correction:** Saving loaded/edited verified
counts accepts unchanged protected timestamps received as browser JSON text.
`loaded_on`, `reviewed_on` and `applied_on` are compared as exact datetimes,
including microseconds. Changed facts and loaded snapshots remain protected;
count changes still invalidate the previous Review. This corrects the false
**Tag reconciliation facts are controlled** save error without changing roles
or stock posting. See
[recovery and acceptance](USER_GUIDE_STOCK_TAG_RECONCILIATION.md#saving-loaded-counts--14-december-2026-correction).

**2.65 Old-return Item Group and complete Item search:** **CFG Kanban Settings →
Customer Return Workflows → Old Customer Return Item Group**
(`old_return_item_group`) is optional. Leave it blank for **All** or select
**Products**/another existing Item Group, including its subgroups. Driver Route
now searches the permitted Item catalogue by code or name rather than searching
only the first 100 downloaded codes. Suggestions show code and name, with exact
codes first. New lines are checked against the current group at review and save;
existing return notes retain their saved Items. See
[configuration and checks](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md#old-return-item-group-and-live-item-search).

**2.64 Mirrored old-return inputs and Driver Route waiting status:** **Collect
Old Customer Return** now supplies readable Location, Item and Batch suggestions
inside the existing private Driver bridge, avoiding native Desk Link requests
under a limited terminal login. Exact codes can still be typed or scanned;
Review and confirmation retain current record, Company and intake validation.
Driver Route shows permission/worker progress, shares identical concurrent reads
and avoids recalculating the full permission fingerprint for status-only pending
polls. Completed data and errors still require the full check. See
[setup and scope](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md#mirrored-old-customer-return-inputs-and-waiting-status)
and [live checks](TEST_DRIVER_PERMISSION_BRIDGE.md#mirrored-old-return-and-response-time--12-december-2026).

**2.63 Driver Delivery Note defaults and customer document recovery:** Missing
required `posting_time` uses current site time. An empty required `sales_team`
uses the Trip's assigned driver and assistants, resolved through **Sales Person →
Employee** (`employee`). Suggested shares are **55/45** or **40/30/30**, with the
driver 10 percentage points above each assistant and a total of 100%. Values
remain editable; an uncertain retry preserves the original confirmed payload.
Missing/unselectable mappings show blank rows with guidance. Existing team values
and drafts are retained. The same Driver Route action covers prepared delivery,
Open Route sales, saved-session resumption and paired mobile.

The controlled **Customer Stop Document Prepared** audit no longer requires
generic Event Create rights, correcting the reported automatic Draft Invoice/DN
print preparation failure. Automatic documents pause with visible task/error
details on failure, and blocked panel launches show a recovery notice. Saved
checklists and ERP sources remain the recovery identity. See
[setup and recovery](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md#delivery-note-posting-time-and-route-sales-team-defaults)
and [acceptance checks](TEST_DRIVER_PERMISSION_BRIDGE.md#dn-defaults-and-automatic-customer-documents--12-december-2026).

**2.62 Native Dispatch Approval coexistence:** Enabling the Company Dispatch
Approval bridge no longer forces a native-authorised supervisor to configure a
mirror. With no current matching mirror, the actual HTTP ERP login must pass
native Read on the exact Dispatch Plan and Company. Matching mirrors retain
their field/executor ceilings. Supervisor Override, Company and dispatch scope,
fresh reviewed facts, locking and audit apply to both paths. See
[remote approval setup](#remote-dispatch-approval-in-the-supervisor-action-centre).

**2.61 Dispatch Review lorry count selection:** **Closed Lorry Stock Count** now
shows readable closed counts for the saved Plan's Company and lorry, closed after
the review began, newest first with the closing time visible. Choose or scan a
count explicitly. Refresh clears old suggestions; final stock/evidence validation
remains required. See [Dispatch Review guidance](USER_GUIDE_DISPATCH_E5A.md#end-of-trip-sequence).

**2.60 Existing delivery resume and disabled creation defaults:** Driver Route's
**Open existing delivery** opens its existing action panel for the exact saved
Trip/stop/Delivery Session, including per-stop sessions under a consolidated Plan.
The target remains pinned through retry/reconciliation; opening creates no work.
New Driver bridge documents may retain a restricted Check field's unchanged zero
default without receiving field Write. Enabled values, existing edits, field
Read and all native posting gates remain protected. See
[resume guidance](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md#resume-an-unfinished-delivery-from-driver-route)
and [acceptance checks](TEST_DRIVER_PERMISSION_BRIDGE.md#unfinished-dn-resume-and-native-check-defaults--12-december-2026).

**2.59 Native Driver Route coexistence:** A Company-enabled Driver Route bridge
now allows an operator without a matching mirror role to use the original native
workflow when the actual ERP login can read the exact Trip and Company. Existing
Supervisor View All, driver/assistant assignment, Company and action checks stay
in force. Matching mirrors retain their own restrictions; queued results and
paired mobile remain mirror-bound. Native responses are discarded if the page
or signed-in operator changes. See
[native and mirror setup](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md#native-erp-users-and-mirrored-users-on-the-same-company).

**2.58 Shared Logistics outbound posting bridge:** A separate Company checkbox,
`allow_dispatch_posting` (**Enable Internal Transfer Dispatch Posting Bridge**),
lets shared-terminal Confirm Dispatch use the existing ERP Command in a private
short worker for same-Company outbound Material Transfers. Current mirrored and
executor Stock Entry Read/Create/Write, Submit when applicable, source Company,
operator Complete and route responsibility are checked again before posting.
The terminal keeps its native ERP permissions. Pending/failure feedback is
visible; duplicate requests reuse the original command. Receipt, intercompany
and recovery posting keep their existing paths. See
[setup and acceptance](TEST_DISPATCH_POSTING_BRIDGE.md).

**2.57 Loading Manifest stock checks:** The existing Company stock bridge now
covers route Manifest tag/container scans and Prepare, plus Plan lorry claim,
physical loading and preparation stock rechecks. The shared ERP login can retain
Kanban Terminal; authorised input Read comes from the current mirrored roles and
private executor. The original `allow_dispatch_reservations` checkbox is retained
and labelled **Enable Dispatch Stock Reservation and Loading Bridge**. It does
not grant ERP posting or alter direct ERPNext visibility.

**2.56 Dispatch Stock Reservation mirror bridge:** Tagged Plan reservations can
use a Company-opted, quantity-only ERP stock read after validating the current
operator, source, mirrored role fields and private execution-user Read. The
same authority gates cover untagged Plan reservation. Native ERP access and
stock posting remain separate. See [setup and tests](TEST_DISPATCH_STOCK_BRIDGE.md).

**2.55 Supervisor Dispatch Approval:** The Action Centre has a **Dispatch Approval**
Signal Type backed by pending Dispatch Plans. A signed-in Kanban Supervisor can
review quantities and approve on the same page without a dispatch-point scan.
The optional Company bridge checks current mirrored Read, executor Read, Company
and dispatch-responsibility scope. Other Supervisor Centre queues remain under
their existing native permissions. See [the setup and acceptance guide](TEST_SUPERVISOR_DISPATCH_APPROVAL.md).

**2.54 Quiet optional Warehouse checks and mirror identity hint:** The Logistics
background revision probe skips Warehouse stock markers when the terminal lacks
native Warehouse Read, rather than raising a recurring permission popup. Shared
operator identities display **Mirror configured** when their server-side profile
has mirrored role rows. The hint does not claim current action authority or
enable unadapted Logistics operations.

**2.53 Home Point Contents and independent return receipt:** Logistics can scan a
home Location QR/UUID to list authorized custody items and recorded status. A
physical box, drawer or hanger board uses a Company-scoped Location Card without
a Warehouse. Borrower/holder privacy and existing custodian/supervisor scope
apply. A receiving role cannot confirm its own Custodian Confirmation return;
configured Self-service Return still follows its saved home-scan policy.

**2.52 Direct custody identity scanning:** The shared Take & Return panel now
routes Item QR scans into its open confirmation instead of dropping them. A saved
home Location Card's printed UUID/QR fills the return field directly, without a
numbered field choice. Identity checks are read-only; explicit Confirm still
records the return. Wrong identities cannot switch the open Item/Loan. Standard
scanner prefixes, uppercase UUIDs, refresh and cancellation safeguards are covered.

**2.51 Employee Assignment:** Custodians can reserve an item for a named Employee,
who accepts it with their own identity, the permanent Item QR and a physical
receipt confirmation. The same Loan records review dates, optional planned return,
condition, review, recall and custodian receipt. Rejected/expired issues require
physical recovery before becoming available again. Shared terminal and paired
My Tasks reuse existing permissions. See
[Package 3A setup and test](USER_GUIDE_EMPLOYEE_ASSIGNMENT.md).

**2.50 Recipient-confirmed Shift Handover:** The shared Service Task Panel and
paired My Tasks now offer a named-recipient handover on the same item QR and open
Loan. The current holder remains accountable until the recipient scans and
confirms physical receipt. Incoming/pending views, rejection/cancellation,
acceptance expiry and auditable exceptions share the existing Company/profile
rules. No new environment or ERP role is required. See the
[Package 2B setup and operating guide](USER_GUIDE_CUSTODY_HANDOVER.md) and
[H01–H16 acceptance](TEST_TAKE_AND_RETURN_CARD.md#package-2b--shift-handover-acceptance).

**2.49 Paired mobile Take & Return:** Existing paired **My Tasks** now has a
**Take & Return** entry using the same item, loan, borrower/custodian/supervisor
checks and exact-request protections as the Service Task Panel. My Tasks View and
Operate intersect those permissions. Recent device-bound receipts can be checked
without repeating a write. No new environment or ERP role is required. Shift
Handover remains a later increment. See the
[mobile configuration and test guide](USER_GUIDE_MOBILE_TAKE_AND_RETURN.md).

**2.48 Take & Return office pilot:** Opt-in individually tracked Shared Item Loans
now use permanent item labels, named Employee custody, exact-loan confirmations,
overdue views and audited supervision in the shared Service Task Panel. Setup and
native label printing are under **Take & Return Items** in the Setup and Permissions
workspace. That office-pilot increment added no stock/accounting posting or
paired-mobile custody; the mobile extension is described above. See
[setup and operating guide](USER_GUIDE_TAKE_AND_RETURN.md) and
[pilot acceptance](TEST_TAKE_AND_RETURN_CARD.md). Live-site acceptance remains pending.

**2.47 Setup and Permissions workspace:** Open **CFG Kanban → CFG Kanban Setup and
Permissions**, or use **Setup & Permissions** under **Configuration & Authorization** on the main
workspace. This directory collects existing permission, operator, production, service, logistics,
mobile, display and integration configuration screens. Each screen keeps its existing access checks.

**2.46 Process Synchronization Board:** Permanent reusable production resources now reference
existing Handling Units, incremental Material Runs and the authoritative hopper WIP ledger.
Each occupancy has independent controlled QC, physical empty/cleaning gates and audited
supervisor recovery. The shared read-only Floor/paired-TV view shows actual status, reported
material balance and next action. Cards and operations continue to start manually. See
[Process Synchronization Board setup and pilot acceptance](PROCESS_SYNCHRONIZATION_BOARD.md).
Live database concurrency, scanner-only fullscreen and actual floor/TV acceptance remain pending.

**2.45 consolidated Certificate Process progress:** A Certificate Process Master can select
**Progress and ERP Consolidation = Consolidated Partial Progress**. Every scanner-reported
micro-lot creates immutable Kanban progress against one controlled output tag and appears
immediately in **Kanban Operational Inventory Balance** as **Pending ERP Consolidation**. Pending
quantity is an operational state allocation, not additional stock: it is excluded from Total,
Available and ERP Actual quantities. Closing the Card creates one ERPNext Repack for the accumulated
good quantity; ERP submission then activates or increases the output tag, attaches the resulting
Certificate Set, changes each progress row to **ERP Posted**, and releases the Card. Report
Certificate Progress and Close Consolidated Certificate Process are both printable scanner
commands with scanner-ready Confirm/Cancel handling. The same source/output identities can be
captured with the dialog camera buttons on a mobile terminal.

**2.44 Certificate inventory and output-tag correction:** Certificate Process Repack output now
uses ERPNext's generated **Target Process Certificate Set** field so the positive Stock Ledger row
can be filtered by its exact certificate state. A partial result may be accumulated into an active
compatible output tag as well as a new unused tag; the Run snapshots mode and prior quantity so
controlled recovery removes only the new quantity. Start, Complete and Cancel dialogs now expose a
persistent **Scanner Ready** status and restore scanner focus after commands, errors and nested
messages. **Allow Partial Quantity** remains one authoritative micro-lot per reusable Card cycle;
multi-progress settlement inside one open Certificate Process Run remains a separate package.

**2.43 Certificate Process ERP feedback:** Submitting a no-BOM Certificate Process Repack directly
from ERPNext now invokes the same Kanban reconciliation as scanner-panel submission. The submitted
ERP transaction must release the source-tag reservation, activate or update the exact output tag,
issue its Process Certificates, complete the Run/Cycle, and release the Card as one feedback path.
For a Repack submitted before this feedback was installed, a Manufacturing Manager opens the
affected Certificate Process Run and uses **Recovery → Reconcile Submitted Repack** once.

**2.42 controlled Certificate Process recovery:** A no-BOM Certificate Process with an ERPNext
Repack now has a dedicated manager-controlled recovery. The request freezes the Run, Cycle and
Card; a submitted Repack must be cancelled through ERPNext; finalization verifies that the exact
output tag has not moved, been reserved or reused. It then restores the source quantity, Batch,
Warehouse and Certificate Set, voids a separate output tag where applicable, retains revoked
certificate and ERP audit history, cancels the Run/Cycle/Signal, and releases the Card. A Draft
Repack is discarded only through this recovery while its full JSON snapshot remains in the immutable
recovery record. Follow `docs/TEST_CERTIFICATE_PROCESS_RECOVERY.md`.

**2.41 Production operation certificates:** Normal **Production** Masters with BOM, Work Order,
and Job Cards can now enforce Process Certificate rules at their exact Operations. Prior operation
result Sets and source Stock Tags scanned through Operation Material Runs satisfy configured gates;
reusable Process/Station Card evidence follows the shared ERP Job Card and is not scanned twice.
Progress freezes the operation result Set. The final Manufacture entry requires complete physical
output-tag/container staging, writes the final Set into ERPNext's native Inventory Dimension, and
binds issued certificates to each confirmed output Handling Unit only after ERPNext submission.
Different parallel final Certificate Sets are blocked rather than silently merged. Cancelling the
authoritative output Stock Entry revokes its issued certificates without deleting their history.
Simple Masters without certificate rules are unchanged. Follow
`docs/TEST_PRODUCTION_PROCESS_CERTIFICATES.md`.

**2.40 no-BOM Certificate Process runtime:** A Kanban Master can now use **Certificate Process**
to operate on the same ERPNext Stock Item without a BOM, Work Order, or Job Card. A released
physical Card starts an immutable Certificate Process Run. The operator scans Material Quantity
and the exact source Stock Tag, reports Good/Reject quantity, and scans a separate unused output
tag whenever only part of the source tag changes state. CFG Kanban creates an ERPNext **Repack**
whose outgoing row carries the old Process Certificate Set and incoming row carries the new set.
The Handling Unit and issued certificate records change only after ERPNext submits that Repack.
Batch fields appear only when the Item's `has_batch_no` setting was enabled at run release; blank
output Batch preserves the source Batch, while a supplied Batch becomes the output identity.
Use the printable `CFG:CMD:START_CERTIFICATE_PROCESS`,
`CFG:CMD:COMPLETE_CERTIFICATE_PROCESS`, `CFG:CMD:SUBMIT_CERTIFICATE_PROCESS`, and
`CFG:CMD:CANCEL_CERTIFICATE_PROCESS` labels. Follow
`docs/TEST_CERTIFICATE_PROCESS_PRINT_PLASTIC_BAG.md`.

**2.39 Process Certificate foundation:** Approved revision-controlled Process Certificate Types can
be combined into immutable Certificate Sets, referenced from Production Master input gates and
output rules, and displayed on Handling Units. Migration creates ERPNext's native **Process
Certificate Set** Inventory Dimension for all stock documents, so Stock Ledger and Stock Balance
can filter an exact certificate combination even when a stock document is created directly in
ERPNext. Follow `docs/PROCESS_CERTIFICATE_ARCHITECTURE.md` and
`docs/TEST_PROCESS_CERTIFICATE_FOUNDATION.md`.

**2.38 Skip-WIP Material Run settlement:** Ordinary Skip-WIP inputs are now consumed once by the
final native ERPNext `Manufacture` entry. CFG Kanban no longer creates an intermediate
`Material Consumption for Manufacture` merely because the Work Order transfers against Job Card.
A separate consumption entry is used only when the Operation Profile explicitly selects **ERP
Settlement Timing = At Job Card End**. In both settlement routes, the final ERP Material Trace
adopts the source Stock Tags already scanned in Material Runs, including separate batch rows when
more than one input Batch was used; the operator must not scan those quantities again. Production
Cycle closure now rejects any linked Draft production Stock Entry or used Material Draw that has
not reached a submitted ERP entry, preventing silent orphan Drafts.

**2.37 Material Run source draws:** A BOM Component Material Flow row can now opt into
**Material Run Tracking = Source Tag Quantity**. The scanner captures Material Quantity followed
by the physical source Stock Tag inside `CFG:CMD:START_MATERIAL_RUN`; an immutable operational
reservation prevents parallel runs from declaring the same tagged balance. Progress consumes the
BOM-ratio quantity and can carry an unused balance to the next run. Simple materials remain **No
Run Tracking**. This package deliberately does not post ERPNext stock, mutate the Handling Unit
quantity ledger, reserve exact serial membership, or eliminate the final ERP Material Trace scan.

**2.36 Material Run progress routing:** The global `CFG:CMD:REPORT_PROGRESS` command now selects
the exact execution carrying the open Material Run before considering other active or downstream
Ready lanes. Without an open run it prefers In Progress/Paused work. If more than one equally safe
lane remains, the scanner presents `CFG:SELECT:n` choices instead of requiring screen selection.

**2.35 Operation Material Run foundation:** Operations that require high-frequency material
traceability can opt into an immutable Material Run boundary without changing ordinary production.
The printable `CFG:CMD:START_MATERIAL_RUN` command selects the exact active execution, captures an
output serial/boundary only when configured, and prevents two open runs on one execution lane. The
next progress record closes and links the run; `CFG:CMD:CANCEL_MATERIAL_RUN` safely cancels an empty
run started by mistake. Follow `docs/OPERATION_MATERIAL_RUNS.md` and
`docs/TEST_OPERATION_MATERIAL_RUN_DRAWS.md` for the current package boundary and acceptance.

**2.34 crew skill-profile compatibility:** Crew authorization now safely reads submitted Crew
Requirement Profiles whose Skill Requirement child rows are returned as Frappe dictionary values.
Starting an operation with workstation-, operation-, or card-level crew restrictions therefore
evaluates the configured skills instead of failing while normalizing the policy.

**2.33 repeated-cycle material transfer:** When a Job Card operation uses more than one Operation
Card cycle, ERPNext may rebuild the original Job Card material list for each transfer. CFG Kanban
now removes components already satisfied by an earlier submitted transfer and creates the next
Draft only from the remaining confirmed rows. For example, after WATER is fully transferred and
TPJ is only partly loaded in cycle 1, cycle 2 asks only for the remaining TPJ quantity; it does not
move WATER twice.

**2.32 incremental Loose WIP:** A Loose Multi-Item BOM row can now opt into **Incremental by
Operation Cycle**. A positive transferred bin balance is sufficient to start; each operation-card
cycle records its own use. **Operator Complete** may close a positive partial allocation, releases
the reusable card, and returns unfulfilled demand to the same Job Card queue. Accumulated Loose WIP
is posted when its owning Job Card completes, without waiting for downstream Job Cards. A partial
WIP transfer submits only the scanned Loose-bin quantity; the unallocated ERP row balance remains
pending for later cycles. Operation closure verifies only the ERPNext time-log evidence created by
that exact reusable-card Cycle, so other completed or pending allocations on the shared Job Card do
not incorrectly block an `Operator Complete` closure. If an older panel recorded physical Loose WIP
use without its requesting operation Cycle, the explicit close action may repair the link only when
the usage occurred after this execution started and no other runtime execution is active for the
Job Card; the repair is retained as a Kanban audit event.

**2.31 scanner control:** Standard Quantity WIP Bin floor-use reporting now has the dedicated,
printable `CFG:CMD:RECORD_WIP_BIN_USE` command. It opens the same authorized **Record WIP Bin Use**
dialog as the on-screen button and uses numbered scanner selection when several Job Cards qualify.

**2.30 correction:** A Production Material Trace popup now submits the exact Draft Stock Entry
shown in that popup instead of relying on a possibly older Card-context list. The popup exposes a
truthful tag/WIP staging-ready state and remains open when an ERPNext or Kanban submission gate
rejects the transaction.

## 1. Purpose of this manual

This guide explains how to configure and operate CFG Kanban from an empty installation through
the first production signal. It covers normal reusable-card replenishment, Sales Order stock
proposals, customer make-to-order production, operation reporting, production Process Tasks,
standalone Service Tasks, controlled QC, private media evidence, printing, handling-unit tags, and
audit records.

It also documents the protected configuration and runtime foundations for the Special DocType
Action extension. That extension is being delivered in serial gates: Gate 1A validates target
metadata and previews a mapped form, Gate 1B adds immutable Action Run and attempt audit records,
Gate 1C adds the controlled server mapper/writer, Gate 1D binds that engine to exact Service Task
events with a truthful closure gate, and Gate 1E supplies the phone/tablet operator form for mapped
parent fields and repeatable first-level child rows. Gate 1F pins authorized private-media registry
references and adds Employee-authorized supervisor recovery without replacing an existing target.
Gate 1G adds an explicit development-only draft/submission pilot so the complete parent/child,
permission, idempotency, evidence, and closure behavior can be accepted before a real target is
allowlisted.

Gate 2A adds the exact reusable **DocType Action Card** configuration and physical identity. It is
deliberately non-production: it has no Kanban Master or quantity and cannot create a Signal, Cycle,
Work Order, Job Card, stock movement, or logistics transaction. Gate 2B adds its scanner resolver
to **Kanban Service Tasks**. A scan only identifies the Card and shows authorized in-progress Runs;
the operator must deliberately choose **Resume** or **Start New Action**. A scan alone never creates
a target document or a new Action Run. Gate 2C adds private photo/file evidence owned by each
immutable direct Action Run, with timestamped/geotagged camera capture and an evidence freeze when
controlled document posting begins.

This file is designed to be usable by a person or by another LLM without access to the development
chat history. When this guide and an earlier chat answer disagree, use this guide for the code
revision in which it is shipped. When this guide and the running ERPNext site disagree, first verify
that the site has pulled this revision, migrated, built assets, and cleared cache; then treat the
running DocType metadata and server code as authoritative.

### How field names are written

Every configuration field is written as **Screen Label** (`internal_fieldname`) where ambiguity is
possible. The Screen Label is what a user normally sees in ERPNext. The internal fieldname is what
an administrator, report author, API client, or LLM should use when inspecting metadata or code.
Do not invent a similarly worded field when the exact label below is absent.

Records described as **system-created** must not be manually created merely to move a workflow
forward. Use the operator page, approval button, ERPNext document action, reconciliation action, or
controlled recovery action identified in this guide.

CFG Kanban is the process-control layer. ERPNext remains the official system of record for Items,
BOMs, Operations, Work Orders, Job Cards, Batches, Stock Entries, stock balances, deliveries, and
accounting.

> **Development-stage warning:** Use the app on a development server first and validate every pilot
> route, task gate, permission, ERP command, and recovery path before production rollout. Delivery
> Note batch enforcement and automatic batch selection in Manufacture Stock Entry are not yet
> implemented.

## 2. Choose the correct production flow first

Do not begin by creating a card. First decide which of these two policies applies.

| Question | Stock Replenishment | Customer Make-to-Order |
|---|---|---|
| Why production starts | Stock falls below a warehouse target or a reusable card is consumed | A particular customer submits an order |
| Quantity | Fixed quantity represented by one or more cards | Sales Order outstanding quantity, optionally including PO-authorized tolerance |
| Existing finished stock | May be considered | Prohibited by policy |
| Reusable card | Required for physical-card flow | Not reserved or consumed |
| Batch | Normal ERPNext batch practice | One dedicated Batch per Sales Order line |
| Order consolidation | May be possible operationally | Prohibited |

Use **Stock Replenishment** for products made repeatedly for inventory. Use **Customer
Make-to-Order** where every order must have its own batch and common expiry date, and unused stock
must not be supplied to that customer.

### Choose the card behaviour separately

Production policy and Card Type answer different questions. Production policy decides *why and how
much* to produce. Card Type decides *what a scan does*.

| Exact Card Type | What scanning it does | Creates a new Work Order? | Required setup |
|---|---|---|---|
| Physical Unit Card | Consumes a reusable replenishment card and creates a Signal/Cycle | Yes, after Automatic or Approval release | Production Master, BOM, warehouses |
| Physical Batch Card | Same trigger model for a batch-sized quantity | Yes, after Automatic or Approval release | Production Master, BOM, warehouses |
| Process Kanban | Selects an eligible open Job Card for the same Item and controlled Operation | No; allocates against an existing submitted Work Order/Job Card | Controlled Operation on Card and matching Operation Profile |
| Station Kanban | Same runtime allocation, restricted to one eligible Workstation | No | Controlled Operation and Eligible Workstation |
| Workstation Queue Card | Shows all operator-authorized active, paused, ready, waiting, and blocked work for one Company and Workstation | Never | Queue Company and Current Station; no Master |
| Asset Card | Finds open standalone Service Tasks for one Asset | Never | Asset; no Master required |
| Location Card | Opens service work, supplier receiving, or a warehouse operations view according to Location Purpose | Never | Location Reference and, for logistics purposes, Current Warehouse; no Master |
| Task Card | Finds open standalone Service Tasks from one Task Schedule | Never | Task Schedule; no Master required |
| DocType Action Card | Reusable identity for a controlled allowlisted DocType Action Profile | Never | Enabled and Valid DocType Action Profile; no Master or quantity |

A Purchase Replenishment, Transfer, or Withdrawal Master uses a **Physical Unit Card** or
**Physical Batch Card**. It never requires a Task Schedule. A **Task Card** is a separate service
identity whose QR is resolved in the **Service Task Panel**; it does not trigger stock movement and
must not be linked to a Kanban Master.

A Process/Station card is a reusable runtime allocation tool. It filters Job Cards by the Card Item,
Master Company, Card Operation, submitted Kanban-controlled Work Order, remaining Job Card demand,
and available upstream input. A Station Kanban adds an exact Workstation match. The system recommends
according to the audited supervisor dispatch sequence when eligible candidates belong to the same
Workstation and that sequence has a **Supervisor Override**. The configured **Runtime Selection
Priority** is the fallback when no supervisor sequence exists. An authorised operator may choose
another eligible candidate and must give an Override Reason. One card-sized Cycle is then created
for the effective quantity; it does not mirror every Job Card on that Work Order.

If the selected operation has an effective crew requirement, establish the workstation crew before
runtime allocation. On an available Process/Station Card, select **Set Workstation Crew**, or select
**Consume / Trigger** and use **Crew Controls** inside the allocation dialog. First select the exact
eligible Work Order / Job Card because a Process Card may resolve to more than one Workstation; CFG
Kanban never silently chooses an ambiguous crew scope. The allocation dialog shows **Crew ready**
only when the selected Job Card's Operation, Workstation, Operation Profile, Workstation rule, and
Card-specific crew rule are satisfied. The same flow is scanner-operable: scan numbered
`CFG:SELECT:n`, `CFG:CMD:CREW`, the required crew action and Employee labels, then
`CFG:CMD:CONFIRM`. The runtime Cycle is created only after the crew check passes.

When a supervisor uses **Pause and Give Way**, the paused Job Card is removed from new
Process/Station Card allocation choices. Its remaining quantity is already owned by the retained
paused execution and must continue through **Resume Paused Work**. The Ready replacement keeps the
supervisor queue recommendation; the paused row cannot lend its previous queue position or Urgent
override to another allocation. This prevents an operator from accidentally opening a second Cycle
for the interrupted Work Order while its original WIP remains paused.

A **Workstation Queue Card** is different: it is a permanent access identity, carries no item or
quantity, and never allocates work by itself. Scan it in the Production Operator Panel to see the
operator-authorized queue for its exact Company and Workstation. Select **Open** on a queue row to
load that row's own production Card and continue through the existing controlled actions. Select
**Crew Controls** directly on an Active or Ready queue row to prepare or adjust that Workstation's
persistent crew without opening the main Production Card. When `CFG:CMD:CREW` has more than one safe
queue target, scan a numbered choice first; CFG Kanban does not silently pick a Work Order or Job
Card.

## 3. Roles and responsibilities

### System Manager

- Installs and migrates the app.
- Maintains CFG Kanban Settings.
- Can configure Masters and perform supervisor approvals.
- Investigates technical failures and ERP Commands.

### Manufacturing Manager

- Creates and maintains Kanban Masters and Cards.
- Approves Signals and Sales Demand proposals.
- Replaces cards and handling-unit tags.
- Reviews and resolves operational Exceptions.

### Manufacturing User

- Uses the Kanban Operator page.
- Reads Signals, Cycles, progress, and exceptions allowed by role permissions.
- Starts or completes linked Job Cards and reports operation progress where authorized in ERPNext.

### Service and Maintenance Supervisor

- Configures Task Schedules, recurrence, Holiday Lists, permanent Service Point QR identities, and
  required evidence.
- Reviews maintenance records and private media evidence.
- Verifies, rejects, cancels, or bypasses task occurrences through controlled actions.

### Kanban Operator Profile roles

The Employee-based profile controls floor actions independently of the shared ERPNext terminal
login. **Operator** performs assigned work, **Senior Operator** may request unplanned Service Tasks,
and **Supervisor** may verify work, authorise QC retests, or apply task dispositions when the
corresponding permission is enabled.

**Kanban Responsibility** is separate from both the authority level above and ERPNext User roles.
Create operational responsibilities such as Housekeeping, Maintenance, Quality, Production,
Warehouse, or Safety in **CFG Kanban Responsibility**. Add one or more to the Operator Profile's
**Responsible Roles** (`responsibilities`) table. Task Schedule **Responsible Kanban Role**
(`responsible_role`) then controls which scanner-only Employees can see an unassigned occurrence.
An occurrence assigned directly to the Employee remains visible. Blank-responsibility tasks remain
generally available within workstation scope. A Supervisor can be scoped to several responsibilities
or enable **View All Service Tasks** (`view_all_responsibilities`). When it is unticked, the
Supervisor sees their own assigned tasks, eligible unassigned tasks, Awaiting Verification work
that they are authorized to verify, and matching active work started by an Operator or Senior
Operator. The latter is marked **Supervisor assist**: the Supervisor can see its live status, review
progress, add progress, and complete it on behalf of the assigned operator. Every added measurement,
note, attachment, completion, and event records the Supervisor's Employee identity; the original
Assigned Employee is preserved. This assistance does not permit the Supervisor to start or take over
an unstarted task, cancel/bypass the occurrence, or operate another Supervisor's assigned task. When
**View All Service Tasks** is enabled, the Supervisor can also fully control work assigned to other
Employees and work across all Kanban Responsibilities. An Operator Profile with an empty
**Responsible Roles** table now sees shared unassigned work and tasks directly assigned to that
Employee; it does not expose all role-specific unassigned work. Populate **Responsible Roles** to
match the Task's **Responsible Kanban Role**. **Job Codes** do not replace this responsibility list.

An explicit scan of a General Service Point Location Card, Task Card, Asset Card, or exact Task
identity can reveal other matching open tasks within Workstation scope (and the Card Company
when specified). Those outside the Employee's responsibility or assignment appear separately under
**Scanned Tasks — View Only**, with their Responsibility shown. They cannot be started, progressed,
completed, verified, cancelled/bypassed, or used to open private evidence/document forms through
that reference. Direct assignments, scoped Supervisor assistance and **View All Service Tasks**
retain their existing action authority. **Show All** returns to the normal responsibility queue;
Refresh and live updates retain an explicitly scanned context.

ERPNext permissions still apply. A Kanban role does not automatically grant permission to Items,
BOMs, Work Orders, Job Cards, Stock Entries, Warehouses, or Batches.

### ERPNext logistics audit fields and User Permissions

**Requested by Kanban Operator** (`cfg_requested_operator`) on **Delivery Note** and
**Purchase Receipt** records the Employee who requested the controlled transaction. It remains an
optional, read-only Employee Link. Normal ERPNext documents may leave it blank. This field has
**Ignore User Permissions** enabled so Employee self-access restrictions do not prevent an
otherwise authorized ERPNext user from creating or opening these documents, including when strict
User Permissions are enabled. Kanban documents retain their actual operator identity.

**Counterpart Company** (`cfg_counterpart_company`) on the same documents is optional,
read-only intercompany trace information. It also has **Ignore User Permissions** enabled.
Otherwise, native Company User Permissions add a second Company filter to the Delivery Note /
Purchase Receipt list: normal documents with no counterpart disappear under strict permissions,
and intercompany documents can disappear when the counterpart is outside the user's Company list.
Access remains governed by the document's standard **Company** field, together with its other
native permission checks. Do not enable Ignore User Permissions on the standard Company field or
grant another Company merely to make this audit field pass.

Installation and migration apply these properties to both audit Links on both document types.
Migration also repairs a field-specific Property Setter that would otherwise disable an audit
exemption. Neither audit Link grants access to its referenced Employee or Company record. ERPNext
role, owning Company, Customer, Supplier, Warehouse, Item, Batch, document-specific and controller
checks, as well as other business Company/Employee fields, retain their existing behavior.

Before deploying the code, an Administrator can apply the same immediate correction through
**Customize Form → Delivery Note / Purchase Receipt → Requested by Kanban Operator → Ignore User
Permissions**, and repeat for **Counterpart Company**, then **Update**. Keep both fields read-only
and leave the standard Company field unchanged. Reload the affected user's ERPNext session and
retry the list and document. See `docs/TEST_OPERATOR_AUDIT_PERMISSIONS.md` for regression checks,
the related-field risk review and the site acceptance record.

**CFG ERP Command → Requested by Operator** (`requested_by_operator`) uses the same
field-specific exemption by default. System-generated commands may have a blank operator
attribution, while operator-specific commands retain the real employee. Installation and migration
also repair a conflicting Property Setter on this audit field. Native Command role permissions
and the other Link fields continue to be evaluated normally.

### Workforce competency foundation (P01)

**CFG Kanban Skill** defines reusable, skill-specific capability identities and whether certification
or expiry evidence is required. **CFG Kanban Employee Competency** is a submitted manager approval
linking one Employee and their Operator Profile to one Skill at level L0–L4. Level alone does not
grant permission: independent-work and trainee-supervision authorization are explicit controls.

Submitted competency validity is evaluated from approval status, Effective From, Valid Until,
minimum level, and the explicit authorization flags. An expired authorization is ineffective even if
its stored approval status remains Active. Suspending, reactivating, revoking, or cancelling requires
a reason and records the responsible ERP User and timestamp. Revoked records cannot be reactivated.

Open an Operator Profile to see the read-only competency summary or use **Workforce → Employee
Competencies**. This P01 registry does not yet block production actions; crew requirements and
runtime enforcement are delivered sequentially in P02–P04. See
`docs/WORKFORCE_COMPETENCY_CREW_CONTROL.md` for the package boundary and acceptance test.

### Crew requirement policy foundation (P02)

Create and submit **CFG Kanban Crew Requirement Profile** records for approved staffing and
skill-specific safety rules. Available **Crew Mode** (`crew_mode`) values are Single Operator,
Multiple Operators, Supervised Operation, and Qualified Lead + Assistants. Configure **Minimum
Direct Workers** (`minimum_direct_workers`), optional **Minimum Assistants**
(`minimum_assistants`), **Trainee Policy** (`trainee_policy`), **Active Supervisor Presence**
(`supervision_presence`), **Maximum Trainees per Supervisor**
(`max_trainees_per_supervisor`), and the **Required Skills** (`skill_requirements`) table.

Apply the approved Profile at one or more levels: **Normal Crew Requirement**
(`crew_requirement_profile`) inside the Kanban Master's Operation Profile, submitted **CFG Kanban
Workstation Crew Requirement** records for equipment restrictions, and optional **Additional Crew
Requirement** (`crew_requirement_profile`) on Process or Station Cards. The resolver combines every
applicable rule conservatively; a Card cannot lower an Operation or Workstation safety minimum.

P02 is configuration and policy resolution only. It deliberately does not block an operator yet.
P03 supplies the persistent actual Workstation crew and P04 compares that crew with this effective
policy at every controlled runtime checkpoint.

### Persistent workstation crew registry (P03)

Create and submit **CFG Kanban Crew Template** only when a Workstation commonly uses the same named
team. Select Company, Workstation, optional Operation, and the expected Employees with their normal
roles: Main Operator, Supporting Operator, Senior / Overseer, or Temporary Support. Classify each as
Direct Participation or Oversight Only. A template must have exactly one direct Main Operator.

A template is not attendance. Opening a **CFG Kanban Crew Session** stores an immutable snapshot of
the expected roster but initially registers only the authenticated operator who opened it. Every
helper must still scan their own existing Employee/Operator Profile QR to join. The helper scan only
identifies that Employee; it does not log the helper in as the terminal operator and does not grant
the helper or main operator any additional action permission.

One active Crew Session persists for a Company and Workstation across successive production jobs.
Do not close and recreate it for every Card. Live membership is stored in **CFG Kanban Crew
Membership** with explicit Active, On Break, and Left intervals. **CFG Kanban Crew Event** preserves
Open Session, Join, Break, Resume, Leave, Change Main Operator, operation-context change, and Close
Session evidence with the acting Employee, terminal User, and Operator Session.

P03 exposes the authoritative actual crew to the P04 server authorization engine. Scanner buttons
and command labels for crew changes are delivered in P06; until then, the registry endpoints and
audit records form the controlled server backbone.

### Crew authorization and compliance holds (P04)

When an approved effective Crew Requirement exists, CFG Kanban checks the active Workstation crew
before runtime allocation, operation start, progress, completion, and WIP release, and after every
crew change. Only Active Memberships count; an Employee on break does not. The check covers minimum
direct workers and assistants, required skills and competency levels, explicit independent or
supervisor authorization, qualified lead, trainee policy and ratio, competency expiry, and one-
Workstation-at-a-time direct participation.

A failed check creates a persistent **Crew Compliance Hold** on the Process Execution and rejects the
requested floor action. Open **Execution Records → Crew Compliance Checks** to see the immutable
effective-policy snapshot, actual-crew snapshot, findings, checkpoint, acting Employee, terminal
User, and production references. Correct the actual crew or competency record; the next crew change
or controlled action rechecks coverage, resolves the crew-specific hold, and restores the prior
execution state when compliant.

An Operation with no effective submitted Crew Requirement remains backward-compatible and does not
require a Crew Session. ERPNext remains the Work Order/Job Card quantity system of record. If ERP
feedback arrives while the crew is non-compliant, CFG Kanban records the hold and withholds the
downstream WIP release; it does not alter or duplicate ERP quantity evidence.

Use `docs/TEST_WORKFORCE_P04_AUTHORIZATION.md` for the complete sample data, temporary pre-P06 crew
control calls, expected results, evidence checklist, and cleanup procedure.

### Employee Job Participation Ledger (P05)

When a Process Execution is In Progress, **CFG Kanban Job Participation** records a separate timed
interval for every eligible active person at that Workstation. Direct Participation becomes
**Production Labour**; Oversight Only becomes **Oversight**. A crew join or resume opens an interval.
A break, departure, role/category change, compliance hold, execution completion, or cancellation
closes it and stores the duration. Restoring compliant coverage opens new intervals for the active
crew instead of rewriting the earlier evidence.

For backward-compatible Operations with no effective Crew Requirement and no active Crew Session,
the authenticated operator who starts or reports the execution is recorded as an explicitly marked
Authenticated Operator Fallback. If a Crew Session exists, actual active Memberships are used.

Open **Execution Records → Employee Job Participation** and filter by Process Execution, Job Card,
Employee, Work Category, or Status. Participation rows contain no production quantity: ERPNext
still owns the Work Order and Job Card result, and adding three crew members never triples good
quantity. Direct labour duration and oversight duration remain separate facts. Use
`docs/TEST_WORKFORCE_P05_PARTICIPATION.md` for the full sample test.

### Scanner-first Workstation Crew control (P06)

Every Job Card Execution Lane in the Production Operator Panel shows a **Workstation Crew** strip.
It identifies the persistent Crew Session's Main Operator, active/break counts, and current crew
compliance. Select **Crew Controls**, or scan the printable `CFG:CMD:CREW` command, to manage the
crew for the panel's current execution. An available Process/Station Card also exposes pre-allocation
Crew Controls, and a permanent Workstation Queue Card exposes Crew Controls on each eligible work
row, so floor operators never need the main Production Card merely to establish workstation crew.

To work without a mouse, scan a Crew action command first and then scan the affected Employee's
normal operator QR. Supported actions are Open Crew, Join Direct, **Join / Set Direct Senior**, Join
Oversight, Join Temporary, Start Break, Resume, Leave, Change Main Operator, Use Current Operation
and Close Crew. `CFG:CMD:CREW_JOIN_SENIOR` creates or reclassifies an active membership as
**Senior / Overseer / Direct Participation**, allowing one genuinely qualified Employee to satisfy
both Qualified Lead and Active Supervisor policy rows. It does not grant competency: the Employee's
active independent-work and trainee-supervision approvals are still checked. Close Crew
requires a separate Confirm scan. Cancel closes the modal without converting the next scan into a
Card scan.

The Crew Controls roster includes **Role Qualification**. For every effective skill row applicable
to the member's live role, it shows the actual L-level beside the policy minimum. Only the **L0–L4**
badge is visually prominent for quick floor reference; the skill, live policy role, minimum level,
and authorization details use compact fine print so the roster remains usable on small terminals.
Green means the level and required independent/supervision approvals pass; red or **None** identifies
the exact qualification gap. Unrelated Employee competencies are intentionally omitted from the
floor popup.

Submitted **Crew Requirement Profile**, **Crew Template**, and **Workstation Crew Requirement**
records keep **Active** editable. Every change requires a new Activation / Deactivation Reason and
records the responsible ERP User and timestamp. Deactivating a Template stops future selection but
preserves historical Crew Session snapshots. Deactivating a Workstation rule immediately
re-evaluates live execution holds. A Crew Requirement Profile cannot be deactivated while an active
Kanban Master operation, Kanban Card, or submitted active Workstation rule still references it.
Use document cancellation only when an approved revision is invalid; use Active for normal
temporary retirement and later reactivation.

The Employee scan inside Crew Controls is identity evidence only. The terminal remains signed in as
the current operator, every crew mutation carries that authenticated Operator Session and ERP
terminal User, and helpers receive no terminal permissions. A submitted Crew Template may be chosen
as an expected-roster snapshot, but its people are not present until each one scans to join.

Crew changes are included in the production Card's live revision. An authorized change from another
terminal refreshes the lane and resolves or creates its crew hold without a Card rescan. Operations
with no approved effective Crew Requirement remain backward-compatible, while attendance may still
be recorded. Use `docs/TEST_WORKFORCE_P06_OPERATOR_UI.md` for the complete test.

## 4. ERPNext prerequisites

Complete these records before configuring CFG Kanban:

1. **Company** — the production company.
2. **Warehouses** — source/raw-material, WIP, and finished-goods destination warehouses.
3. **Item** — a stock Item with the correct Stock UOM.
4. **BOM** — active and default where appropriate, with the required materials and Operations.
5. **Operations and Workstations** — in the same sequence used by the BOM.
6. **Manufacturing permissions** — users must be able to access the ERPNext records their work
   requires.

For a batched MTO product, also configure the Item as follows:

- **Has Batch No:** enabled.
- **Shelf Life in Days:** set to the customer/product requirement.
- **Default BOM:** set and valid.

For stock-based Sales Order proposals, add a warehouse row under **Item → Reorder** and set the
**Warehouse Reorder Level** for the same warehouse used as the Master's Destination Warehouse.

## 5. Open the CFG Kanban workspace

From ERPNext Desk, open **CFG Kanban** in the sidebar. The workspace is organized into:

- **Daily Operator Work:** separate Production Operator and Service Task panels.
- **Production Supervisor:** visual Signal approval centre, production floor, dispatch sequence,
  cycles, demand, and production exceptions.
- **Service & Maintenance Supervisor:** service tasks, schedules, maintenance register, and
  compliance evidence.
- **Configuration & Authorization:** a **Setup & Permissions** shortcut to the complete setup
  directory, plus the existing frequently used configuration shortcuts.
- **Detailed Records & Audit:** production execution, WIP, ERP documents, operator sessions, and
  event history.

### Setup and Permissions workspace

Expand **CFG Kanban** in the Desk sidebar and select **CFG Kanban Setup and Permissions**.
Alternatively, open **CFG Kanban → Configuration & Authorization → Setup & Permissions**.
The direct Desk route is `/app/cfg-kanban-setup-and-permissions` on the current site.

The workspace has shortcuts for **Permission Bridge**, **Operator Profiles**, **Kanban Settings**,
**Mobile Settings**, **Dashboard Profiles**, **Network Display Manager**, **Pair Mobile Device**
and **User Manual**, followed by these grouped links:

| Group | Existing configuration screens |
|---|---|
| Permissions and Operator Access | `CFG Kanban Permission Bridge`, `CFG Kanban Operator Profile`, `CFG Kanban Responsibility`, `CFG Kanban Authority Role`, `CFG Kanban Job Code` |
| Core and Production Setup | `CFG Kanban Settings`, `CFG Kanban Master`, `CFG Kanban Production Resource Type`, `CFG Kanban Production Resource` |
| Cards and Service Task Setup | `CFG Kanban Card` for reusable Cards, Ad Hoc settings and reporting presets; `CFG Kanban Task Schedule` for scheduled work |
| Skills and Crew Setup | `CFG Kanban Skill`, `CFG Kanban Employee Competency`, `CFG Kanban Crew Requirement Profile`, `CFG Kanban Workstation Crew Requirement`, `CFG Kanban Crew Template` |
| Logistics, Routes and Printing | `CFG Kanban Dispatch Profile`, `CFG Kanban Logistics Route`, `CFG Kanban Customer Scan Point`, `CFG Kanban Route Template`, `CFG Kanban Route Planner Settings`, `CFG Kanban Mobile Print Profile`, `CFG Kanban Print Browser` |
| Tags, WIP and Certificates | `CFG Kanban Material Trace Policy`, `CFG Kanban WIP Bin Pool`, `CFG Kanban Tag Range Registry`, `CFG Kanban Tag Family`, `CFG Process Certificate Type`, `CFG Process Certificate Set` |
| Mobile and Floor Displays | `CFG Kanban Mobile Settings`, **Pair Mobile Device** (`kanban-mobile-admin`), `CFG Kanban Mobile Device`, `CFG Kanban Dashboard Profile`, **Network Display Manager** (`kanban-display-manager`), `CFG Kanban Display Device` |
| Controlled DocType Actions | `CFG Kanban DocType Action Policy`, `CFG Kanban DocType Action Profile` |
| ERPNext Access Administration | Standard **Role**, **Role Permissions Manager** (`permission-manager`), **User Permission** and **User** screens |

For Company bridge configuration, open **Permission Bridge**, then the Company's existing record.
Maintain an Employee's scoped mirrored ERP roles and mobile-panel permissions in **Operator
Profiles**. **Authority Roles** and **Kanban Responsibilities** remain their separate existing
configuration records. Adding this directory does not assign roles, create User Permissions, enable
a bridge or change Company, driver-assignment or operational authorization rules. Direct ERPNext
forms retain their existing permissions; the bridge remains scoped to its supported Kanban workflows.

Use an account already authorized for the screen being configured. For example, **Permission
Bridge**, **Mobile Settings** and **Pair Mobile Device** retain their System Manager access rules.
Links can be hidden or access refused according to the signed-in ERPNext user's existing rights.
Scanning an operator card does not grant access to administration screens.

**Kanban Settings and Private Media** opens the existing `CFG Kanban Settings` singleton, including
its **Private Media Storage** and **Upload and Retention Policy** sections. Company routing options
remain in **Company Route Planner Settings**. Server-only connection profiles, isolated Python
interpreters and credentials still use their documented server configuration; this workspace does
not copy them into menu content. **Paired Print Browsers** and certificate sets open their existing
registry/history screens and do not create records merely by opening them.

The standard child Workspace and main-workspace shortcut are delivered through the normal app
migration. After the owner deploys and clears the site cache, reload Desk and expand **CFG Kanban**.
Verify as Administrator that **Setup & Permissions** opens the child workspace, **Permission Bridge**
opens the existing Company list, the two Settings shortcuts open their forms, and the mobile/TV
management links open their existing pages. Then check an ordinary operator account: it must retain
its existing administration restrictions. Existing operational shortcuts on **CFG Kanban**,
**CFG Dispatch Control** and **CFG Job Architecture** remain available as before.

The separate **CFG Job Architecture** workspace appears under **CFG Kanban** after migration. Use it
for the implemented workforce and shared-execution foundation: operator identity, skills,
competency approvals, crew policy, live crew membership, authorization checks, Employee Job
Participation, Cycles, Process Executions, operation results, Events, and Exceptions. It is a
separate manager/auditor navigation surface inside the same app; it does not duplicate data or
introduce a second permission model.

The workspace deliberately does not show EODR, payroll export, a general capacity ledger, or
TrackQMS integration as completed features. Those remain controlled future packages. Their data
model must not be added merely to fill the workspace, and any conflict with the existing CFG Kanban
records requires an explicit product decision before implementation continues.

Open **Shared Job Register** from the **Execution Context** card for one read-only row per permitted
**CFG Kanban Cycle**. In this reuse-first model, the Cycle is the shared work instance, its **CFG
Kanban Process Execution** records are operation-level executions, and **CFG Kanban Job
Participation** records are worker contribution intervals. The report summarizes
open/completed/blocked operations, participants, active participants, participation segments, and
recorded participation hours without creating duplicate job or participation records. Recorded
participation time is operational evidence only and must not be treated as attendance, payable time,
payroll eligibility, or earnings.

### Optional Job Owner enforcement per Card

Use Job Owner enforcement only when one operator must be visibly accountable for the executed Card
Cycle. It is optional and is disabled by default, including for all existing Cards. This first
package applies to Production Cards; Purchase, Transfer, Withdrawal, service, location, and other
permanent identity Cards stay outside this ownership workflow.

1. In **CFG Job Architecture → Job Codes**, create an active Job Code such as `COOK-OWNER`.
2. Open each eligible Employee's **CFG Kanban Operator Profile** and add that code under **Job Codes**.
3. While configuring the production **CFG Kanban Card**, select **Enforce Job Owner** and set
   **Required Owner Job Code**. Leave the checkbox clear for Cards outside this job architecture.
4. Trigger and approve the Card normally. Approval does not assign the owner.
5. When the first eligible operator selects **Accept Ownership and Start**, the new Cycle records that
   Employee as its single **Operator-in-Charge** and creates an immutable Owner Assignment record.
6. Other authorized crew members can still contribute as assistants, trainers, supporting operators,
   or supervisors. Their work is recorded in Job Participation; it does not replace the Cycle owner.

The Production Operator panel shows **Job Code Required** instead of Start when the current operator
cannot accept an unowned enforced Cycle. Cards without enforcement continue to show the normal Start
action. The Shared Job Register exposes the enforcement snapshot, required Job Code, owner, and owner
assignment time for manager review. Fixed-scanner terminals may scan `CFG:CMD:ACCEPT_OWNER`; the
normal `CFG:CMD:START` command also accepts ownership when the Job Card still requires Start.

### Scoped multi-role authority foundation

The legacy **Kanban Role** (`kanban_role`) selection remains active for compatibility. Do not use it
as an Employee's organizational job title. A Junior Supervisor may retain that real designation in
ERPNext Employee while CFG Kanban separately records the work they are qualified to perform, their
competency, their scoped authority, and their role in one Cycle.

Managers configure reusable **CFG Kanban Authority Role** records from **CFG Job Architecture →
Authority Roles**. Each role contains an explicit capability bundle such as Perform Work, Lead Crew,
Supervise Trainees, Verify Work, Approve Progress, Close on Behalf, Correct Records, Override
Material, Cancel or Bypass, or Transfer Ownership. These capabilities never grant ERPNext User roles
or document permissions.

Add one or more rows under **CFG Kanban Operator Profile → Scoped Authority Assignments**. Each row
may be narrowed by Company, Operation, Workstation, Kanban Responsibility, Effective From, and
Effective Until. The same Employee can therefore be a qualified supervisor in one process, a normal
operator in another, and a supervised trainee for a newly introduced job.

Production Cards may declare several **Required Job Roles**. Each row identifies its assignment type
(Operator-in-Charge, Direct Worker, Assistant, Supervisor / Mentor, or Verifier), required Job Code
and/or Authority Role, head count, optional Skill and minimum competency, presence policy, trainee
policy, and separation requirements. The Card declares what the job needs; it does not grant those
rights to an Employee. Each new Cycle stores an immutable copy under **Cycle Job Role Requirement
Snapshot**, so later Card changes cannot rewrite historical requirements.

This release is the P07-0A configuration and snapshot foundation. Existing runtime authorization
continues to honor the legacy Kanban Role and permission fields. Do not treat the new Card role rows
as blocking enforcement until the later runtime-assignment and one-action supervisor-credential
package is deployed.

### Advisory runtime job-role coverage

P07-0B1 matches each immutable Cycle requirement to actual runtime people. The Cycle owner is the
Operator-in-Charge candidate; actively present workstation crew provide Direct Worker, Assistant,
Supervisor / Mentor, and Verifier candidates. Job Code, exact scoped Authority Role, competency,
crew role, work category, presence, and separate-approver rules remain independent checks.

The Production Operator panel displays **Job Role Coverage** above the execution lanes. `Compliant`
means every configured position currently has an eligible match; `Pending` identifies missing
coverage. These indicators are advisory in P07-0B1 and do not block production. Each match creates a
read-only **Cycle Role Assignment** audit interval in **CFG Job Architecture**. A crew break, leave,
scope mismatch, ownership change, completion, or cancellation ends the active interval while
preserving its evidence. Use `docs/TEST_WORKFORCE_P07_0B1_RUNTIME_ROLES.md` for acceptance.

### Exact-action supervisor pass for Cycle closure

P07-0B2 introduces the first controlled runtime use of the role snapshot. It is deliberately narrow:
only a non-owner attempt to close a runtime-selected production Cycle is covered. The pass is enabled
only when all of these conditions are true:

- the Card enabled **Enforce Job Owner** and the Cycle has an assigned operator-in-charge;
- the person closing the Cycle is not that owner; and
- the immutable Cycle snapshot contains a **Supervisor / Mentor** or **Verifier** requirement whose
  exact Authority Role enables **Close on Behalf**.

When required, the ordinary green close button becomes **Supervisor Pass & Close**. Open it, enter or
accept the approval reason, scan the eligible supervisor/verifier's existing Operator credential,
then scan Confirm / Submit. The credential scan does not log out or replace the active operator. It
creates a two-minute, single-use authorization bound to the exact action, Cycle, Process Execution,
requesting operator session, and terminal user. Any configured supervisor PIN is still required.

The approving person must satisfy the exact Job Code, scoped Authority Role, competency, active
presence, and separation rules of one matching snapshot row. Where Active Presence is required, the
person must also have the active **Cycle Role Assignment** produced by P07-0B1. The approval is consumed
before the Cycle changes state; a reused, expired, or wrong-context token is rejected.

Cards without owner enforcement, Cycles without a suitable Close-on-Behalf requirement, and closure
by the assigned owner continue through the existing close workflow. Managers audit every issued and
consumed pass in **CFG Job Architecture → Supervisor Action Approvals**. Use
`docs/TEST_WORKFORCE_P07_0B2_SUPERVISOR_PASS.md` for acceptance.

### Controlled live Cycle ownership transfer

P07-0D1 lets the floor transfer an active production Cycle from its current Operator-in-Charge to an
eligible replacement without editing or deleting the earlier ownership record. It is available only
when Job Owner enforcement is active and the immutable Cycle snapshot contains a **Supervisor /
Mentor** or **Verifier** requirement whose exact Authority Role enables **Transfer Ownership**.

Open the active production Card and select **Transfer Owner**, or scan
`CFG:CMD:TRANSFER_OWNER`. Enter the operational reason, scan the replacement operator credential,
then scan the credential of a separate eligible approving supervisor/verifier. Finally scan Confirm /
Submit. Both credentials are validated without switching the active terminal Operator Session.

The replacement must have the Cycle's Required Owner Job Code and satisfy every immutable
Operator-in-Charge Job Code, scoped Authority Role, and competency requirement. Where the operation
has configured crew policy, the replacement must already be an Active Direct Participation crew
member. The approver must satisfy the snapshot's exact Job Code, scoped Authority Role, competency, active
presence, and separation rules; the requester and replacement cannot approve their own transfer.

Approval produces a two-minute single-use token bound to the action, Cycle, Process Execution,
requester, terminal session, replacement operator, and exact reason. The server consumes that token
before ending the previous Owner Assignment and creating the linked successor assignment. The Cycle
timeline records the old owner, new owner, reason, assignment, and approval. Work Orders, Job Cards,
Stock Entries, production quantities, and participation records are not rewritten. Completed and
cancelled Cycles cannot be transferred. Use
`docs/TEST_WORKFORCE_P07_0D1_OWNER_TRANSFER.md` for acceptance.

### Controlled correction request and supervisor triage

P07-0D2A records a correction request without rewriting the original operational record. On an
active production Card, select **Report Correction** above Job Card Execution Lanes or scan
`CFG:CMD:REQUEST_CORRECTION`. Select the category and server-limited affected scope, explain what is
incorrect, state what should be reviewed or corrected, and optionally enter factual evidence notes.

The server resolves the current Cycle context and stores the affected DocType/document plus a JSON
snapshot of its values at request time. It also records the requesting Employee, Operator Profile,
Operator Session, terminal User, and timestamp. Double submission is idempotent. Direct editing or
deleting of a `CFG Kanban Correction Request` is prohibited.

Managers review active requests in **CFG Job Architecture → Workforce Supervisor Centre →
Controlled Correction Queue**. Each **Start Review**, **Approve Kanban Adjustment**, **Reject**,
**Require ERP Correction**, or **Resolve** decision requires the credential of a separate Employee
who satisfies an immutable Supervisor/Verifier requirement whose scoped Authority Role enables
**Correct Records**. Job Code, competency, active-presence, and separation requirements still apply.
The requester's own credential cannot authorize the decision.

Each decision creates and immediately consumes a two-minute exact-action approval bound to the
Correction Request and exact decision. **Approved** means that a Kanban adjustment may be prepared
and separately applied through the P07-0D2B workflow below; P07-0D2A itself applies no adjustment. **ERP Correction Required**
never cancels or edits ERPNext documents. To resolve that state, link the authoritative Stock Entry,
Work Order, or Job Card correction created through its proper ERPNext workflow. Original Cycle,
progress, ownership, participation, Work Order, Job Card, and Stock Entry history remains unchanged.

Use `docs/TEST_WORKFORCE_P07_0D2A_CORRECTION_REQUESTS.md` for acceptance.

### Controlled Kanban adjustment proposal

P07-0D2B1 adds a preview and audit stage after an Operation Progress request is approved. In the
Workforce Supervisor Centre, select **Prepare Adjustment**, enter signed **Good Quantity Delta** and
**Reject Quantity Delta**, state the verified preparation notes, and select **Preview Adjustment**.
The preview shows current, delta, and proposed Good/Reject/Processed quantities before any record is
created. Good `-5` and Reject `+5`, for example, represents reclassification without changing total
processed quantity.

Preparation is permitted only for an unfinished Kanban Process Execution. Proposed quantities may
not be negative, Processed may not exceed target, and Good may not fall below quantity already
released downstream. When an ERPNext Job Card is linked, Good quantity belongs to ERPNext and a
non-zero Good delta is blocked; use the authoritative ERP correction workflow. A Reject-only
proposal remains Kanban operational evidence and explicitly does not edit the Job Card.

Confirming the preview creates an immutable **CFG Kanban Adjustment Proposal** and a preparation
Event. It does not apply the proposal or change Process Execution, Operation Progress, Cycle,
handoff, ownership, participation, Job Card, Work Order, Stock Entry, or stock. A mistaken Prepared
proposal can be cancelled with a reason; it remains in history and a replacement is a linked new
revision. Preparation revalidates the consumed exact-action approval against the same request,
decision, and approving Employee. A request cannot be rerouted to ERP Correction until its Prepared
proposal is cancelled, preventing two active correction paths. Use
`docs/TEST_WORKFORCE_P07_0D2B1_ADJUSTMENT_PROPOSALS.md` for acceptance.

### Controlled Kanban adjustment application

P07-0D2B2 applies a **Prepared** proposal through **Apply Adjustment** in the Workforce Supervisor
Centre. Before applying, the server locks and rechecks the Proposal, Correction Request, Process
Execution, current Good/Reject/Processed quantities, target, released quantity, status, and last
modification. If production changed after preparation, application is blocked; cancel the stale
proposal and prepare a new revision from current values.

Application requires a second scanned Employee who satisfies the Cycle's immutable
Supervisor/Verifier requirement with **Correct Records** authority. The original requester cannot
apply their own correction, and the Employee who prepared the proposal cannot authorize its
application. The application pass is single-use and bound to the exact Proposal, Request, Cycle,
Execution, reason, terminal context, and applying Employee.

A successful application adds a new immutable **CFG Kanban Operation Progress** row with Source
**Correction** and the signed Good, Reject, and Processed deltas. Original progress rows are never
edited or deleted. The Process Execution and Operation Summary are recalculated, the Proposal becomes
**Applied**, and the Correction Request becomes **Resolved — Kanban Adjustment Applied**. Positive
Good corrections do not silently create a downstream handoff; normal controlled release remains
responsible for physical WIP movement.

This application affects Kanban operational production evidence only. It does not change an ERPNext
Job Card, Work Order, Stock Entry, Batch, stock balance, payroll, attendance, ownership, or
participation interval. A non-zero Good delta remains blocked when the execution has a Job Card;
correct that quantity through ERPNext and link its authoritative correction instead. Use
`docs/TEST_WORKFORCE_P07_0D2B2_ADJUSTMENT_APPLICATION.md` for acceptance.

### Workforce Supervisor Centre

P07-0C adds a separate manager page under **CFG Job Architecture → Live Workforce →
Workforce Supervisor Centre**. It combines existing records rather than creating another workforce
ledger. Use its Company, Workstation, competency-expiry window, and Find filters to review:

- open production Cycles with missing or attention-level role coverage;
- active Crew Compliance Holds and their latest findings;
- active Crew Sessions with scanned Active and On Break members;
- active Job Participation intervals and today's separated Production Labour/Oversight duration;
- active Employee Competencies that are expired or approaching expiry; and
- recent exact-action supervisor passes with their effective audit state.

Every ordinary workforce Review/Audit action opens the underlying authoritative record. P07-0D2A
adds one deliberately isolated **Controlled Correction Queue** where a credential-authorized reviewer
may change only the Correction Request's review state; it still cannot rewrite production or ERPNext
records. The centre does not close or submit production work. Its participation duration is operational evidence
only and is never attendance, payroll eligibility, or payable time. The page refreshes every 30
seconds while visible, pauses background requests while its browser tab is hidden, and refreshes once
when the user returns. Use `docs/TEST_WORKFORCE_P07_0C_SUPERVISOR_CENTRE.md` for acceptance.

The operator interface is available at:

```text
/app/kanban-operator
```

The manager-facing visual approval queue is available at:

```text
/app/kanban-supervisor
```

Open the workspace **Production Signals** shortcut to enter the **Kanban Supervisor Action
Centre**. Its Signal cards show company, priority, Item, Card demand in Stock UOM, supplier-order
quantity in Purchase UOM where applicable, supplier/BOM, warehouses, Cycle status, waiting time,
and any retry error. Manufacturing Manager, Purchase Manager, or System Manager may approve an
eligible card after confirmation. Approval creates the controlled Work Order or Material Request;
it does not replace the ERPNext document. **Cancel** uses the existing audited safe rollback and
requires a reason. Blocked Signals remain visible but cannot be approved until their blocking issue
is resolved.

The same page summarizes Service Tasks and production Process/QC Tasks awaiting verification and
open Exceptions. Verification still takes place through the corresponding Service or Production
operator panel because it requires an Employee-based Kanban supervisor session and independent
verifier identity. The Action Centre refreshes every 30 seconds; the conventional Signal list
remains available through **Open Signal List** for audit and advanced filtering.

Standalone housekeeping, maintenance, inspection, safety, and emergency work is available at:

```text
/app/kanban-tasks
```

The operator can identify themselves directly in either console by QR credential or credential/PIN.
Both consoles reuse the same Employee-based operator session; the shared ERP terminal login is not
changed. The Production, Service Task, and Logistics panels also share that browser-stored operator
session across parallel tabs. If an operator logs in or switches identity on one tab, select
**Refresh Session** on Production or **Refresh** on Service/Logistics to deliberately adopt that
latest identity. Refreshing operational data never signs the ERPNext terminal user out. A stale tab
cannot delete a newer session created in another tab.

### Live production-card updates and current-work navigation

After a production Card is scanned, the Production Operator Panel checks a lightweight change
revision approximately every 12 seconds. Supervisor approval, Cycle release, Job Card/operation
status, Process Task, ERP command, Work Order, and production Stock Entry changes therefore appear
without rescanning the Card. The complete Card context is downloaded only when that revision changes.

The compact sticky **Current action** strip shows **Connecting**, **Live**, **Checking**, or a retry
warning, followed by the next operator-actionable floor step. The guide follows process gates,
material shortage, the first incomplete operation's material issue or consumption, Draft ERP
material scanning/submission, Start, Report Progress, Job Card completion, WIP-bin consumption,
finished-goods receipt, and Cycle closure. A general Work Order warning is only a fallback when no
operator floor action is available. **Go to current work** scrolls directly to the exact operation,
task, Job Card material row, or Stock Entry action instead of sending a normal operator to the Work
Order link. When an external update changes actionable work, the panel flashes, shows a short update
alert, and normally scrolls to the new current action.
It preserves the operator's position instead when they recently touched or manually scrolled the
screen. Automatic checking also pauses while a dialog is open and resumes when the page is visible.
The first check always re-synchronizes the displayed Card context before accepting its revision
baseline. Therefore an approval completed while the operator tab was hidden or blocked by a dialog
cannot be silently absorbed as the baseline while leaving the old waiting-for-approval screen.
Use **Refresh** on the Current action strip for an immediate check; scanning remains available at all
times. Scanner focus is restored invisibly after live navigation without moving the page back to the
scanner field, so the operator remains at the selected current-work block.

On short or tablet-sized Production terminals, the sticky header uses a single compact
operator-and-station row. The Employee name remains prominent, the Station stays visible beside it,
and repeated scanner guidance and Current-action detail text are collapsed. Scanner state, the next
action title, **Go to current work**, and Refresh remain available without occupying most of the
working area. Before an operator is identified, **Scan Operator with Camera** is displayed directly
in this scanner header; it does not depend on finding the Desk page-menu action.

When a separate Process or Station Kanban Card reports against a Job Card belonging to an open
Production Card, ERPNext remains the quantity authority. The Production Card mirrors the cumulative
Job Card quantity into its own execution lane and Operation Result without writing the quantity back
to ERPNext again. Digital handoff quantities are released incrementally into the Production Cycle,
so dependent operations can become ready. **Overall route progress** shows cumulative progress across
all configured operations, completed-operation count, and the final operation's output separately.

### Operation work, production Process Tasks, and maintenance Tasks

These are different records and must not be used interchangeably.

| Work type | Use it for | Configured from | Operator interface | Official result |
|---|---|---|---|---|
| **Production Operation / Job Card** | Work that transforms material or reports manufactured quantity, such as cooking, filling, packing, or cartoning | ERPNext BOM Operation plus the Kanban Master's Operation Profile | **Production Operator Panel** | ERPNext Job Card, operation quantity, Work Order status, and Kanban progress/WIP records |
| **Production Process Task** | A non-quantity prerequisite or control that belongs to a production Cycle, such as pre-operation sanitation, line clearance, quality release, or post-cleaning | Process Task Profile inside the relevant **CFG Kanban Master** | Production Operator Panel for the active Cycle | CFG Kanban Process Task linked to the Cycle; it can block a configured production gate |
| **Standalone Service/Maintenance Task** | Independent housekeeping, preventive maintenance, inspection, safety, environmental, vehicle, or emergency work | **CFG Kanban Task Schedule**; no Kanban Master is required | **Service Task Panel** | CFG Kanban Task, structured checklist/measurement evidence, verification stamp, and maintenance reports |

Use this decision rule:

1. If the work produces or confirms production quantity, use an **ERPNext Operation/Job Card**.
2. If it does not produce quantity but must control a particular production Cycle, use a
   **production Process Task**.
3. If it exists independently of production, use a **standalone Service/Maintenance Task**.

Do not create an ERPNext Job Card for cleaning or inspection merely to obtain a task record. Do not
use a standalone maintenance Task to release production; a production Process Task must be linked to
the Kanban Master and Cycle for that control.

## 6. Initial system settings

Open **CFG Kanban Settings**. This is a Single DocType. Its explicit DocType permission is
**CFG Kanban System Maintenance**; the role is created by the app installation/migration hook.

Recommended pilot configuration:

| Screen label (`fieldname`) | Recommended starting value | Meaning |
|---|---|---|
| Enabled (`enabled`) | Yes | Global configuration flag; it is not a complete kill switch in every API |
| Default Company (`default_company`) | Production company | Default business context |
| Default WIP Warehouse (`default_wip_warehouse`) | Pilot WIP warehouse | Intermediate production location |
| Default FG Warehouse (`default_fg_warehouse`) | Pilot FG warehouse | Completed-product location |
| Default Automation Level (`default_automation_level`) | Approval | Used by Masters whose Automation Policy Source is **Use Global Default**. Options: Automatic, Approval, Signal Only |
| Allow Manual WO for Kanban Item (`allow_manual_wo_for_kanban_item`) | No initially | Policy flag against bypassing Kanban |
| Require Manual Override Reason (`require_manual_override_reason`) | Yes | Preserves exception reasons |
| Auto-submit Work Order (`auto_submit_work_order`) | No initially | When enabled, the created Work Order is submitted by the ERP gateway |
| Auto-start Job Card (`auto_start_job_card`) | No initially | When enabled, starts the selected Job Card when runtime production begins |
| Auto-submit Job Card at Target (`auto_submit_job_card`) | No initially | Submits only after verified completed quantity reaches the full Job Card target |
| Enable WIP Ledger (`enable_wip_ledger`) | Yes | Enables quantity handoff records |
| Enable Dynamic Forms (`enable_dynamic_forms`) | Yes | Enables Master/Schedule-defined fields |
| Operator Session Inactivity (Minutes) (`operator_session_timeout_minutes`) | 15 | Ends inactive operator sessions |
| Enable Administrator Operator Bypass (Development Only) (`enable_administrator_operator_bypass`) | No | Literal Administrator only; never enable for production |
| Command Retry Limit (`command_retry_limit`) | 3 | Retry policy value; full retry orchestration is not complete |
| Exception Email Role (`exception_email_role`) | Manufacturing Manager | Intended audience; full email automation is not complete |

Private media fields are also maintained here: **Enable Private Media Storage**
(`enable_private_media`), **Environment** (`media_environment`), **AWS Region**
(`media_s3_region`), **Private S3 Bucket** (`media_s3_bucket`), upload limits, allowed MIME types,
retention class, optional KMS ARN, and upload/view authorization lifetimes. AWS credentials are
intentionally absent; the server must use its workload/instance role.

Save the Settings before creating the pilot Master.

### Special DocType Action foundations (Gates 1A through 1F)

This is a system-maintenance function, not a production operator function. Only **System Manager**
or **CFG Kanban System Maintenance** can maintain its configuration records.

1. Create **CFG Kanban DocType Action Policy** for a deliberately approved operational target.
   Select **Approved Target DocType** (`target_doctype`), enable **Allow Create / Save Draft**
   (`allow_create`), and enable **Allow Submit When Authorized** (`allow_submit`) only if the real
   target is submittable and that future action has been reviewed.
2. Core ERP manufacturing, stock, accounting, payroll, User/permission, and system-configuration
   records are hard-denied even if an administrator attempts to add a policy. Existing dedicated
   Kanban integrations remain the only path for those records.
3. Create **CFG Kanban DocType Action Profile** and choose its allowlisted **Target DocType**
   (`target_doctype`). Configure **Parent Field Mappings** (`parent_field_mappings`), flat **Child
   Table Configurations** (`child_table_configs`), and flat **Child Column Mappings**
   (`child_column_mappings`). Nested child-table configuration is not supported.
4. Choose mapping fields from the target's live effective metadata. Supported first-pass value
   types are Data/text, Int, Float, Currency, Check, Select, Date, Datetime, and validated Link.
   Hidden, read-only, system identity/status, Dynamic Link, Attach, Code, HTML, Button, and nested
   Table fields are not accepted as writable values.
5. Select **DocType Action → Validate Configuration**. Validation checks the current allowlist,
   target submission capability, mandatory parent/child fields, Link/fixed values, row limits,
   safe JSON conditions, and a target-metadata fingerprint. Only then may **Enabled** (`enabled`)
   be selected. A material profile edit increments **Configuration Revision**
   (`configuration_revision`), disables the profile, and requires revalidation.
6. Select **DocType Action → Preview Operator Form** to inspect the parent fields and first-level
   child-row layout. The preview never creates a destination record.

#### Non-posting Action Run foundation (Gate 1B)

Gate 1B adds two **system-created** records:

- **CFG Kanban DocType Action Run** is the durable identity for one source occurrence, Action
  Profile and `primary` action slot. It pins **Profile Revision** (`profile_revision`), **Mapping
  Snapshot** (`mapping_snapshot`) and **Mapping Snapshot Hash** (`mapping_hash`), and separately
  records the acting **Initial Operator Employee** (`operator_employee`) and shared **Terminal
  User** (`terminal_user`).
- **CFG Kanban DocType Action Attempt** is immutable history for create, resume, state transition,
  retry, cancel and reconciliation attempts. Raw retry tokens are never stored; only a one-way
  hash is retained.

The source **CFG Kanban Task** has a read-only **DocType Action Run**
(`doctype_action_run`) link. **CFG Kanban Event** also links relevant events to the Action Run.
Both record lists are available in **CFG Kanban Workspace → Execution Records**.

Action Runs cannot be created or edited manually. A Supervisor with `can_override` authority may
open an existing run and use **Recovery → Cancel Run with Reason** only before any destination is
linked, or **Recovery → Mark Needs Reconciliation**. These actions require a current scanned
Supervisor session from the Service Task Panel and preserve an immutable attempt/event trail.
Submitted, externally linked, uncertain or already terminal results are never silently deleted or
cancelled.

#### Controlled target mapper/writer (Gate 1C)

Gate 1C adds the protected server operation that turns one authorized Action Run into at most one
destination record. It is intentionally not a generic ERP transaction endpoint:

- the destination DocType and mapped fields come only from the immutable validated snapshot on the
  Action Run; the browser cannot choose a target or add unmapped fields;
- `Operator Input`, `Service Task Field`, `Server Context`, and `Fixed Value` sources are resolved
  again on the server and converted using current target metadata;
- parent fields and one level of child-table rows enforce mapped columns, safe visibility/trigger
  conditions, mandatory values, Select/Link validity, text limits, and configured row limits;
- **Save Draft** and **Submit When Authorized** are separate policies. Creation, write and submit
  use the authenticated terminal User's normal Frappe permissions and the target controller's
  normal validation. The engine never bypasses destination permissions;
- the validated input snapshot and its hash are retained on **CFG Kanban DocType Action Run** as
  **Form Payload** (`form_payload`) and **Form Payload Hash** (`form_payload_hash`), together with
  **Last Input By** (`last_input_by`) and **Last Input On** (`last_input_on`);
- retries use an opaque one-use token, reuse the same linked draft, and never create a second target
  for the same Run. A missing, externally submitted/cancelled, or uncertain target is moved to
  **Needs Reconciliation** rather than silently recreated;
- a false configured trigger is recorded as **Skipped by Condition** without creating a target.

The terminal User still needs deliberately reviewed Create permission on the approved destination,
plus Write/Submit permission when the selected policy requires those actions. Granting access to an
Action Profile does not grant access to its destination DocType.

#### Service Task event binding and closure gate (Gate 1D)

Gate 1D adds an optional binding to **CFG Kanban Task Schedule**:

- **DocType Action Profile** (`doctype_action_profile`) selects one enabled, Valid Action Profile;
- **DocType Action Trigger** (`doctype_action_trigger`) is exactly **On Task Start**, **On Task
  Complete**, or **After Supervisor Verification**;
- **DocType Action Required** (`doctype_action_required`) decides whether the destination result
  must succeed before the task may advance to its intended completion/verification status.

Each generated **CFG Kanban Task** snapshots those three values. Editing the schedule later does
not rewrite open occurrences. At the configured event, the server creates or resumes the one
primary Action Run and every resulting Task event retains its **DocType Action Run** link.

Safety checks reject these premature combinations:

- **On Task Start** may use only an Action Profile with **Save Draft** posting policy;
- a profile whose **Verification Policy** is **Require Service Task Verification** must be paired
  with **Require Supervisor Verification** and **After Supervisor Verification**;
- a schedule requiring supervisor verification cannot use **Submit When Authorized** at **On Task
  Complete**. Submission must wait for the verification event.

For a required action, the Task becomes **Pending Document Posting** instead of falsely showing
Completed or Awaiting Verification. **Save Draft** is satisfied only by `Draft Created` (or a later
submitted result); **Submit When Authorized** is satisfied only by `Submitted`; a deterministic
false condition is satisfied by the audited `Skipped by Condition` result. The controlled writer
then releases the Task to its stored next status. Failed, unresolved or reconciliation-required
runs leave the Task pending. Supervisor Cancel/Bypass also routes an unposted linked Run through
its controlled cancellation rules rather than deleting its audit.

#### Service Task mapped document form (Gate 1E)

At the exact configured Start, Complete, or Verify event, the **Kanban Service Tasks** panel now
opens the mapped document form automatically. It shows the Service Task, Action Run, fixed
destination DocType and posting policy; an operator cannot choose a different destination.

- mapped parent fields use the administrator's **Operator Label** and approved type/options;
- operator-entered parent fields and repeatable observation fields use the same direct control
  renderer. This keeps Data, Select, and Notes controls genuinely editable on Frappe v15 while
  preserving server-context and explicitly read-only fields as display-only values;
- read-only values resolved from the Service Task, Employee, server context, or fixed configuration
  are visible but cannot be changed;
- structured JSON **Visible Condition** rules react to parent and row values without executing
  arbitrary JavaScript;
- each configured first-level child table appears as mobile-friendly numbered row cards. **Add Row**
  and **Remove** follow the configured row policy and minimum/maximum limits;
- **Save Document** means the profile policy is **Save Draft**. **Submit Document** appears only
  for **Submit When Authorized**. The authenticated terminal User must still have the normal target
  Create/Write/Submit permission and every destination controller validation still runs;
- the form reuses one opaque retry token after an uncertain browser/network result, so pressing the
  action again cannot create a second target. A controlled validation failure displays in the same
  dialog and permits a corrected retry;
- a successful Draft, Submitted, or conditionally skipped result releases a required Task gate.
  Failed or unresolved results remain **Pending Document Posting** and show **Complete Required
  Document** on the Task card;
- an Action Run in **Needs Reconciliation**, **Posting**, **Cancelled**, or an already successful
  state is displayed truthfully without offering another create/submit action. A linked target is
  identified and may be opened only if the terminal User has normal Desk access.

If **After Supervisor Verification** creates the Action Run, the verifying Employee can finish that
exact form even after the Task changes status. This resume right is limited to the immutable Run and
the Employee's allowed Workstation; it does not grant visibility to unrelated Tasks or Actions.

#### Private evidence and supervised recovery (Gate 1F)

When a Service Task Action is posted, the system snapshots every currently **Available** private
media object belonging to that exact Task occurrence. **CFG Kanban DocType Action Run** records
**Evidence Reference Count** (`evidence_reference_count`), **Evidence Snapshot On**
(`evidence_snapshot_on`), and **Stable CFG Kanban Media References** (`evidence_references`). These
are stable registry IDs and safe metadata only. The binary remains in private S3 under **CFG Kanban
Media**; no expiring view URL is copied into the Action Run or destination document.

The mapped operator form shows **Linked Private Evidence** before posting. Select **Open Evidence**
to request a short-lived authorized view URL. Evidence must already be confirmed `available`, use
the `maintenance-evidence` class, and belong to the same **CFG Kanban Task**. Pending, archived,
unrelated, or direct client-supplied media IDs are not linked.

The **Kanban Supervisor Action Centre** now includes **Document recovery** and a **Document Action
Recovery** queue for Runs in `Posting`, `Failed`, or `Needs Reconciliation`. The queue is an
attention view; recovery itself requires the Supervisor to open **Kanban Service Tasks** and use a
current scanned Supervisor profile with Override authority.

Inside the existing mapped document form, expand **Action attempt history** to review the sanitized
attempt timeline. A Supervisor may use only these controlled recoveries:

- **Return to Form** is available only when no target document exists. It keeps the same Action Run
  identity and returns it to `Form In Progress`; it never creates a replacement Run.
- **Recheck Linked Target** is available only when the exact target link already exists. It reads
  that document's real ERPNext `docstatus`. A submitted target reconciles to `Submitted`; a draft
  reconciles to `Draft Created`. For **Submit When Authorized**, that same draft may then be reopened
  and submitted—never recreated.

A missing or cancelled linked target remains under reconciliation. Every recovery requires notes,
an opaque retry token, the Employee identity and terminal User, and creates an immutable Attempt
and Event. If the target is valid but the Task gate cannot be released, the Run returns to **Needs
Reconciliation** rather than falsely completing the Task.

Gate 1F completed the Service Task parent/child data entry, stable private-media references, and
Employee-authorized supervisor recovery foundation. Gate 1G below supplies the controlled live
pilot targets needed to accept those paths before direct Action Cards are introduced.

#### Gate 1 live pilot fixtures (Gate 1G)

Gate 1G supplies two harmless app-owned destination records in the isolated **CFG Kanban Pilot**
module:

- **CFG Action Pilot Draft** is not submittable and proves the `Draft Created` path;
- **CFG Action Pilot Submission** is submittable and proves the `Submitted` path;
- both use **CFG Action Pilot Observation** to prove repeatable child-row mapping.

Nothing is automatically allowlisted during install or migrate. A System Manager or
**CFG Kanban System Maintenance** user opens the **CFG Kanban DocType Action Profile** list and
selects **Install Gate 1 Pilot**. This explicitly creates/restores the two named policies and Valid
profiles **CFG Gate 1 Pilot - Draft** and **CFG Gate 1 Pilot - Submit**. The normal shared terminal
User must hold the **Kanban Terminal** ERPNext role; the engine still performs the target's normal
Create/Write/Submit checks.

The complete independent acceptance procedure, sample values, expected states, negative cases,
evidence check, and recovery check are in
[`docs/TEST_GATE1_DOCTYPE_ACTION_PILOT.md`](TEST_GATE1_DOCTYPE_ACTION_PILOT.md). A code deployment
does not itself complete Gate 1: both live-site pilots must pass, and one Run must produce exactly
one linked target containing the expected parent values and child rows.

#### Reusable DocType Action Card operation (Gate 2B)

Use a direct Card only for an independent occurrence that does not require a generated Service Task.
Its Action Profile must use **No Additional Verification** and must not contain a **Service Task
Field** mapping. Use **Operator Input**, **Server Context**, or **Fixed Value** mappings instead.
New direct profiles may use the protected Server Context keys `source_name` or `card_number`.

1. Identify the Employee in **CFG Kanban → Kanban Service Tasks**.
2. Scan the saved Card's QR or enter its exact **Card Number** in the scanner field.
3. Review the fixed Card, Action Profile, destination DocType and posting policy.
4. If the occurrence already exists, select **Resume** beside its Action Run. Do not use Start New.
5. Select **Start New Action** only for a genuinely new business occurrence. This explicit action
   creates a fresh opaque Run identity and opens the same controlled mapped form used by Service
   Tasks.
6. Complete the form and save/submit. The target still uses the authenticated terminal User's
   normal ERPNext permissions and controller validation.

Closing the form before posting leaves the Run in progress. Scan the same Card again and select
**Resume**; the same Run and any persisted form result are reused. Repeated transport retries reuse
the same opaque request token and cannot create a second Run or destination document. A completed
**Save Draft** occurrence appears as `Draft Created`; a completed submit occurrence appears as
`Submitted`. A Supervisor with Override authority can see recent completed history and open linked
targets, while a normal operator sees only their own in-progress Runs. Another operator cannot open
an Employee's Run merely by knowing its name.

The reusable Card itself remains `Available` throughout. It never gains a Cycle or production
quantity. Direct-card evidence is deliberately not inherited from the reusable physical Card,
because that would mix files between separate occurrences. Instead, the form for each direct Run
shows **Action Run Private Evidence**:

- **Take Timestamped Photo** captures a new image, applies visible server time plus device GPS, and
  uploads it directly to private S3;
- **Upload Photo / PDF / File** accepts multiple existing files without altering their contents;
- **Remove** archives an accidental file while retaining its registry audit record, but only before
  document posting starts;
- **Open Evidence** requests a short-lived authorized view URL; no signed URL is stored;
- posting waits until every initiated upload is confirmed, then snapshots only `Available`
  `doctype-action-evidence` registry IDs and locks the Run evidence set permanently.

Closing the form before posting does not move these files to the reusable Card. Resume the same Run
to see them again. Starting a new occurrence creates a new empty Run evidence area. Manufacturing
Manager, CFG Kanban System Maintenance, and System Manager users with read access may open the
**CFG Kanban DocType Action Run** record to review its direct-media thumbnail gallery. Service Task
actions remain different: their evidence belongs to the exact generated Task occurrence and is
pinned from that Task when its Action posts.

The independent live test is in
[`docs/TEST_GATE2_DOCTYPE_ACTION_CARD.md`](TEST_GATE2_DOCTYPE_ACTION_CARD.md).

**Current Gate 2C boundary:** Gate 2B direct Card form operation and Gate 2C per-Run private media
have passed live-site acceptance. The repeatable procedure remains in
[`docs/TEST_GATE2C_DOCTYPE_ACTION_MEDIA.md`](TEST_GATE2C_DOCTYPE_ACTION_MEDIA.md). A direct
**DocType Action Card** can be configured, validated, replaced, printed, scanned and used to Resume
or Start separate Action Runs without entering any production lifecycle.

For a physical Unit or Batch Card, first check **CFG Kanban Card → Initial Signal
Approval** (`signal_approval_policy`). **Inherit Master / Settings** is the default
and keeps the existing Master resolution below. **Require Supervisor Approval**
overrides an Automatic Master with Approval; **Automatic Activation** overrides
Approval or Signal Only with Automatic. Only setup managers may change this field,
and only between active Cycles. Card Changes are tracked; the new Signal stores
`activation_policy_snapshot` and its effective `automation_level`.

For inherited physical Cards and non-physical inventory thresholds, resolve the
policy from the Kanban Master:

- **Master Override** (`automation_policy_source`) uses that Master's **Master Automation
  Override** (`automation_level`). This is the compatibility default for existing Masters.
- **Use Global Default** reads **Default Automation Level** from CFG Kanban Settings when the new
  Signal is created.

The physical Card setting applies only to the initial Signal; it does not control
Process/Station work, Service Task verification, QC, dispatch approval or ERP access.
The same **Activate / Consume Card** (`CFG:CMD:ACTIVATE`) scanner route and touch
button remain in use. Automatic still waits behind a closed **Before Cycle Start**
gate using the current Waiting Approval flow; resolve that gate and use the existing
approval action. It does not retroactively release an old Waiting Approval Signal.

The resolved value is copied into the Signal as an audit snapshot. A later global-setting change
therefore controls future Signals only and does not rewrite an existing Signal. `Automatic`
creates/executes the ERP command immediately only when the Before Cycle Start gate is open.
`Approval` creates a Waiting Approval Signal. In the current code, `Signal Only` also remains
Waiting Approval and can still be released through the same manager approval action; it is not a
hard technical prohibition against ERP document creation. Treat the distinction as policy until a
separate Signal-Only release restriction is implemented.

## 7. Guided setup: create the first stock-replenishment Kanban

Use one test product and one simple route. Do not start with multiple products.

### Step 1 — Create the Kanban Master

Open **CFG Kanban Master → New** and complete:

| Screen label (`fieldname`) | Example | Guidance |
|---|---|---|
| Kanban Name (`kanban_name`) | Chili Sauce 500 ml – FG Loop | Clear loop name, not only Item code |
| Active (`active`) | Yes | Only active Masters should be used |
| Company (`company`) | Your company | Must match BOM and warehouses |
| Item (`item_code`) | Finished Item | Item controlled by the loop |
| BOM (`bom`) | Active BOM | Required for production Work Orders |
| Control Type (`control_type`) | Production | Production creates Work Orders; Purchase Replenishment creates buying demand; Transfer creates a same-Company Movement Manifest; Withdrawal creates a controlled Material Issue without a Work Order |
| Card Representation (`card_representation`) | Batch | Options: Unit, Batch, Container |
| Replenishment Qty (`replenishment_qty`) | 400 | Nominal quantity represented by a card |
| Stock UOM (`stock_uom`) | Nos | Item/BOM stock unit |
| Number of Cards (`number_of_cards`) | 2 | Planned physical identities |
| Source Warehouse (`source_warehouse`) | Raw-material/source | Work Order source |
| WIP Warehouse (`wip_warehouse`) | Production WIP | ERP manufacturing WIP location |
| Destination Warehouse (`destination_warehouse`) | Finished Goods | Finished output/stock target warehouse |
| Automation Policy Source (`automation_policy_source`) | Master Override | Use this Master's policy, or select Use Global Default |
| Master Automation Override (`automation_level`) | Approval | Visible when Master Override is selected; choose Automatic to avoid routine signal approval for this Master |
| Default Priority (`default_priority`) | Normal | Low, Normal, High, or Urgent |
| Allow Partial Output (`allow_partial_output`) | As required | Loop policy |
| Use ERP BOM Operations (`use_erp_bom_operations`) | Yes | ERPNext route remains authoritative |
| Revision (`revision`) | 1 | Increase when controlled design changes |

The Replenishment Qty is the card quantity. It is not the warehouse minimum stock level.

### Step 2 — Add operation profiles

Add one row for every controlled operation, in sequence. For example:

```text
10 Cooking
20 Bottling
30 Cartoning
```

Important profile fields:

| Screen label (`fieldname`) | Purpose |
|---|---|
| Operation (`operation`) | ERPNext Operation used by BOM/Job Card |
| Sequence (`sequence`) | Unique route order |
| Workstation (`workstation`) | Preferred workstation |
| Reference Operation Time (Minutes) (`time_in_mins`) | Standard reference duration |
| Mandatory (`mandatory`) | Whether operation is required |
| Execution Mode (`execution_mode`) | Single Workstation, Parallel Workstations, or Sequential Split |
| Runtime Selection Priority (`runtime_selection_rule`) | Oldest WO First, Smallest Remaining First, or Largest Remaining First; used when no audited supervisor sequence controls the eligible Workstation queue |
| Interruption Policy (`interruption_policy`) | Controls supervisor pause/give-way behaviour |
| Setup Family (`setup_family`) / Cleaning Class (`cleaning_class`) | Required for compatible-item interruption checks |
| Dependency Operation (`dependency_operation`) | Upstream operation controlling readiness |
| Start Rule (`start_rule`) | Previous complete, quantity/percentage/full-batch threshold, or no dependency |
| Minimum Qty (`minimum_qty`) / Minimum Percentage (`minimum_percentage`) | Applicable start threshold |
| Output Reporting Mode (`output_reporting_mode`) | Completion Only or Incremental |
| Handoff Mode (`handoff_mode`) | Physical Card, Digital Quantity, Full Batch, or Automatic |
| Transfer Multiple (`transfer_multiple`) | Smallest digital release increment |
| Require Destination Scan (`require_destination_scan`) | Requires destination confirmation where used |
| Destination Operation (`destination_operation`) | Downstream Operation |
| Completion Rule (`completion_rule`) | Full Qty keeps the full-allocation gate. Operator Complete permits a positive partial card-cycle close and returns unfulfilled demand to the Job Card queue. Threshold currently retains the full-allocation closure gate; operation start thresholds remain separate. |

`Allow Parallel` (`allow_parallel`) still exists as a hidden legacy compatibility field. Configure
new Masters with **Execution Mode** rather than looking for a visible Allow Parallel checkbox.

Handoff modes:

- **Full Batch Handoff:** downstream waits for the complete upstream batch.
- **Digital Quantity Handoff:** reported good quantity is released in Transfer Multiple increments.
- **Physical Card Handoff:** a card scan creates the handoff ledger entry.
- **Automatic Handoff:** reserved for controlled automatic behavior; validate on the pilot before use.

Example pilot:

| From | To | Recommended handoff |
|---|---|---|
| Cooking | Bottling | Full Batch Handoff |
| Bottling | Cartoning | Digital Quantity Handoff; transfer multiple = carton size |
| Cartoning | FG | Full Batch Handoff |

### Step 3 — Add dynamic operator fields

Use **Operator Field Definitions** for process information not represented by standard ERPNext Job
Card fields. Example Cooking fields:

```text
Field Key: cooking_temperature
Label: Cooking Temperature
Field Type: Float
Mandatory: Yes
Unit: °C
Minimum Value: 85
Maximum Value: 95
Capture On: Progress
```

Rules:

- Field Key should be stable, lowercase, and use underscores.
- Select options must be one option per line.
- Select **Applies To = Operation** for Job Card execution fields or **Process Task** for a
  production prerequisite/post-task field, then select the corresponding operation or Task Key.

### Step 4 — Add production Process Task Profiles when required

Use Process Task Profiles for work that belongs to a production Cycle but does not produce quantity,
such as machine preparation, sanitation, line clearance, quality verification, and post-cleaning.
Choose the gate it blocks, the responsible workstation/asset, checklist, verification requirement,
and optional validity duration. Do not add a fake ERPNext Operation or Job Card for this work.

For a reusable sanitation or preparation result, enable **Reuse While Valid** and enter its validity
hours. The system reuses only a still-valid completion matching the configured Master and applicable
asset/workstation. A supervisor can invalidate valid completions when an operational event makes the
earlier result unsafe to reuse.

For cycle-specific quality checks, enable **Controlled QC Task** and configure:

- **Enable Sample Traveller QR** when the physical sample needs its own scannable identity.
- **Test Method** and **Specification Reference**. These are required for controlled QC.
- Dynamic Process Task fields for actual measurements and acceptance limits.
- **Allow Conditional Release** only where an approved procedure permits supervisor disposition.
- Independent supervisor verification when the task is a release gate.

Controlled QC results cannot be reused across production cycles. The outcome behaves as follows:

| Result | System action |
|---|---|
| Pass | Completes the task, or waits for verification when configured |
| Fail | Blocks the Process Task, places the Cycle on Hold, and creates a critical Exception |
| Conditional Release | Available only when configured and always waits for independent verification |

After a failure, a Supervisor can select **Authorise Retest** and must record the corrective action
or reason. The previous sample, readings, checklist, disposition, exception, and authorisation are
retained in the QC attempt history before the task returns to Ready. The production hold is cleared
only after the controlled QC path is satisfied and no failed QC task remains.

Every generated Process Task has a printable **Process Task QR**. A QC task may additionally print
a **Sample Traveller QR**. Open the saved **CFG Kanban Process Task** and use **Print Process Task
QR** or **Print Sample Traveller**. Scanning either identity in the Production Operator Panel loads
the owning card and exact task. Always confirm the prominently displayed Item, Batch, Cycle, Work
Order, and Operation before entering results.

### Optional — Configure standalone Service/Maintenance work

Create a **CFG Kanban Task Schedule** for independent housekeeping, maintenance, inspection, vehicle,
safety, environmental, or emergency work. Add checklist and dynamic fields using
**Applies To = Standalone Task**. Time Interval and Calendar Schedule records are generated by the
hourly scheduler. Meter, condition, emergency, and manual triggers create tasks through the controlled
request action/API.

For automatic recurrence, confirm the ERPNext scheduler is enabled for the site. A schedule cannot
generate tasks while the site scheduler is disabled or paused.

#### Optional permanent Service Point QR

The Service Point QR is optional. Use it for a stable physical location or asset—such as a toilet,
machine, inspection point, or utility room—where scanning should locate the current occurrence.
Tasks still generate and remain usable from the Service Task Panel when no QR is enabled.

To configure and print one:

1. Open the saved **CFG Kanban Task Schedule**.
2. Enable **Permanent Service Point QR**.
3. Set at least one Location, Asset, or Workstation.
4. Save and reload the schedule.
5. Select **Print Service Point QR**.
6. Fix the printed QR at the controlled location.

The permanent QR identifies the Schedule/location, not one individual occurrence. Scanning it in
the Service Task Panel resolves the oldest current open occurrence. If none exists and the schedule
is due, the server creates the due occurrence idempotently. If it is not yet due, the panel reports
the next due time and does not create an early task.

Use **Recurring Task Overlap Policy** deliberately:

- **Prevent While Open** keeps one actionable occurrence until completed or disposed. Its overdue
  Next Due On is retained, so the deferred occurrence may appear on the next scheduler run or
  Service Point scan after closure. This remains the default.
- **Skipped While Open** discards scheduled occurrences that fall while an older task is still open.
  It advances Next Due On along the original interval/calendar cadence and records a
  **Scheduled Task Skipped While Open** event against the Schedule and blocking Task. For example,
  an hourly task generated at 09:00 and closed at 11:20 skips 10:00 and 11:00; the next task is due
  at 12:00. Completion does not generate the skipped tasks or restart the interval from 11:20.
  Final completion, cancellation and bypass also advance missed slots if the scheduler has not run
  during the overlap. Awaiting Verification, Correction Required and Pending Document Posting still
  count as open work until resolved. Existing measurement and task history is preserved.
- **Allow Parallel Occurrences** preserves every scheduled occurrence independently.

To enable the new behavior, open **CFG Kanban Task Schedule → Recurring Task Overlap Policy**,
select **Skipped While Open**, and save. It applies to automatic Time Interval and Calendar
Schedule recurrence. It creates no placeholder Task for a skipped slot. Authorized manual requests
still resolve the existing open task instead of discarding the request. Already-generated tasks
are not removed; use the existing authorized Cancel / Bypass action for an unwanted occurrence.
Generation still runs on the hourly scheduler or a due Service Point scan, so Next Due On is an
eligibility time rather than a promise of execution at the exact minute.

For holidays, select **Skip Listed Holidays** and an ERPNext Holiday List. The scheduler advances
the recurrence and records a skip event without creating the holiday occurrence. If an occurrence
was already generated, an authorised Supervisor may select **Cancel / Bypass**:

- **Cancelled** means the occurrence should not be performed, for example because the site closed
  for a public holiday.
- **Bypassed** means an approved operational exception satisfied the control another way.

Both require a reason and preserve the record. Do not delete generated task history.

Operators use **Kanban Service Tasks** to start, complete, and—when separately authorized—verify the
work. These tasks never create or update an ERPNext Work Order, Job Card, or Stock Entry.

The Service Task Panel does not show every task indiscriminately. It excludes Completed, Cancelled,
and Bypassed occurrences. If the Operator Profile has Allowed Workstations, only tasks at those
Workstations are returned; a task with no Workstation remains eligible because it is not
workstation-specific. Responsibility, assignment, and Workstation access are applied before the
panel's 200-task display limit, so other teams' tasks cannot displace an operator's eligible work.
Every operator sees their own assigned tasks plus eligible unassigned tasks. A Supervisor also sees
matching active tasks started by an Operator or Senior Operator as **Supervisor assist**, even when
**View All Service Tasks** is unticked. Matching means the task passes both the Supervisor's
Responsible Roles and Allowed Workstations. If the Supervisor Profile has **Can Complete**, this
scoped access exposes **Report Progress** and **Complete** so a Supervisor who joins the work or
closes it after operator negligence can record the real outcome. The Assigned Employee remains the
operator, while progress and completion attribution identify the Supervisor. Another Supervisor's
assigned task remains hidden.
**View All Service Tasks** grants controlled operation of other Employees' tasks, while Awaiting
Verification remains available to a Supervisor authorized to verify it. Starting an unassigned task
assigns it to the starting Employee. Ordinary assigned work cannot be started, progressed,
completed, cancelled, or bypassed by another operator without the controlled Supervisor setting.

The Service Tasks page is optimized for phones and tablets rather than a fixed barcode terminal.
Both operator pages contain a prominent panel switch: **Open Service Task Panel** on the Production
Operator page and **Production Panel** / **Open Production Operator Panel** on the Service page.
They share the active operator-session token stored on that terminal, so an identified operator can
move between panels without scanning the credential again while the session remains valid.
The scanner and active-operator identity form a sticky header and remain visible while the operator
scrolls. Immediately below it, **Active Work** contains tasks already started and assigned to that
Employee. Starting a task reloads the panel, moves the task from **Ready / Open Tasks** into Active
Work, and scrolls to that section. Active tasks are ordered with the most recently updated first.
A Supervisor sees active operator work available for Supervisor assistance, authorized verification work, and—when
**View All Service Tasks** is enabled—other controllable assigned work separately under
**Supervisor Attention**. They are not mixed into the Supervisor's own active work.
The three behavioral sections use consistent visual meaning: a green-tinted block for Active Work,
a blue-tinted block for Ready / Open Tasks, and an amber-tinted block for Supervisor Attention.
Each individual task card repeats that contrast with a matching border, surface tint, and an
**ACTIVE WORK**, **OPEN TASK**, or **SUPERVISOR VIEW** chip. This remains identifiable after the
section heading scrolls away. Colors indicate operational state and do not replace written status.

On the Service Task Panel, **Scan Task QR with Camera** is the primary task-selection action and is
shown beside the Task/Card number field. **Find Task / Card** and **Show All** form a slimmer second
row. The number field remains available as a desktop or scanner-keyboard fallback; operators are
not expected to type Task IDs routinely. The active-operator **Switch** and **End Session** controls
are compact and side by side. **Production Panel**, **Refresh**, and **Scan / Switch Operator** share
one compact navigation row, while **Create Task** remains a separate prominent action.
On phone-sized screens the sticky scanner/operator header is deliberately compressed to roughly one
quarter of the usable viewport. Repeated scanner guidance is reduced to a single status line, while
**Scan Task QR with Camera**, the active Employee name, and **Switch Operator** remain prominent.
Find, Show All, and End Session remain available as smaller secondary controls.

The Service Task Panel performs a lightweight live revision check every 15 seconds while it is
visible. It does not reload the page or repeatedly rebuild the task list when nothing changed. If a
Supervisor approves, rejects, requests correction, or another operator updates an occurrence, the
panel refreshes the affected task view in place, preserves the current task filter and scroll
position, and shows a blue live-update alert. Checks pause while an operator dialog is open and
resume when the tab becomes visible again, so checklist or measurement entry is never interrupted.
The panel rechecks those protections after every background response. If a popup opens, the
operator scans/types, a frozen transaction starts, or the active credential changes while a check
is already in flight, that response is discarded without rendering or advancing the revision
marker; the next safe check retries it. Live refresh never moves focus back to the main scanner.
Operator Profile changes also invalidate the live revision so edited responsibilities and access
are rechecked without waiting for a Task update. Background checks do not extend the operator
inactivity timeout; an expired session still requires the operator credential.

Large touch controls for **Refresh**, **Scan / Switch Operator**, **Create Task**, and panel switching
appear after Active Work and before the ready queue. Each task is displayed as a separate touch card
with prominent **Start**, **Report Progress**, **Complete**, **Correct and Resubmit**, or **Verify**
actions according to its status. Urgent and high-priority work has a colored card edge. On a phone,
task forms use the full screen with a sticky action footer so the final action remains accessible
after scrolling through instructions and checklists. The operator can explicitly switch identity or
end the shared session from the active operator banner.

Work instructions, completion checklist, measurements, and notes are presented as separate sections.
Dynamic fields use their exact **Capture On** stage: Start appears in the Start dialog, Progress in
**Report Progress**, Complete in the completion dialog, and Verify in the independent verification
dialog. Every normal Service Task must be started before progress or completion can be reported.
Before Start, Planned, Due, Assigned and unstarted Overdue tasks show **Start** without
**Report Progress** or **Complete**. Once started, In Progress and Overdue tasks hide Start and
show Progress/Complete; started Correction Required tasks retain **Correct and Resubmit**.
The start timestamp, rather than Overdue status alone, controls these actions. Direct API
completion is also rejected before any completion evidence, Action Run or completion event
is recorded. A premature completion shows **Start the Service Task before completing it**;
keyboard-scanner focus returns after the dialog/message closes. Authorized Supervisor
**Cancel / Bypass** remains available before Start. DocType Action and verification gates
continue to apply, including completion on behalf of an operator. Every Progress submission is kept as
a separate timestamped measurement row. The task card shows **Progress Reports**, the latest
operator/time and latest summary. **View Progress** opens all timestamped Progress measurements and
notes, including while the task is still In Progress, so a Supervisor can monitor work before
completion. Completion is blocked until every currently visible mandatory Progress field has at
least one valid recorded value. Visibility is evaluated using the latest recorded Progress answers
for each controlling Field Key (or its configured default when no answer is recorded), with the same
conditions used by the Progress form. A field hidden by its condition does not block completion;
its previous measurements remain in View Progress. Start, Complete and Verify answers do not change
Progress-field visibility. Mandatory Check fields must be checked; zero remains valid for mandatory numeric
fields. A mandatory read-only definition must have a Default Value or the Schedule cannot be saved.

When **Require Supervisor Verification** is enabled, completion moves the Task to **Awaiting
Verification**. A different authorized employee must approve it. Rejection requires remarks and
moves it to **Correction Required** for correction and resubmission.
The assigned operator then sees the Supervisor's remarks on the task card and in the correction
dialog and uses **Correct and Resubmit**. The previous checklist, completion answers, and notes are
prefilled so only the rejected evidence needs editing. Numeric and Check answers are stored as stable
text values in the evidence child table, which preserves Frappe version history across the second
completion submission. The rejected verification remarks remain in the audit Event history; the
corrected submission returns to **Awaiting Verification** for a fresh independent decision.

Completed evidence is available from **Kanban Maintenance Register** and **Kanban Maintenance
Evidence**. The register provides one row per service record; the evidence report provides one row
per checklist result or dynamic value so variable forms remain exportable. Use **CFG Verified
Maintenance Record** when printing a Task for certification evidence and its completion/verification
stamp.

### Private photo, video, and document evidence

When private media storage is configured, Service and Process Task dialogs separate live capture
from ordinary upload:

- **Take Timestamped Photo** is available only after the task is **In Progress**. It opens the
  device camera, requires location permission, and renders server time, Task ID, GPS latitude and
  longitude, and reported accuracy visibly onto the photograph. The same proof is retained as
  structured media metadata.
- **Upload Photo / PDF / File** accepts multiple allowed JPEG, PNG, WebP, MP4, or PDF files. These
  existing files are uploaded unchanged and are not represented as live execution captures.

The binary uploads directly to the configured private S3 bucket. The task dialog shows the media
only after the server verifies the object and marks its metadata available. Multiple evidence files
may be attached to the same task.

Supervisors see the same evidence during verification. **Maintenance Register** includes the number
of available media records, and **Maintenance Evidence** includes Media rows linked to **CFG Kanban
Media**. Opening a media record requests a new short-lived private view URL; URLs are never stored.
Archiving removes evidence from normal task/report views without physically deleting retained S3
objects.

Use **Remove** for an accidentally attached photo or file. Removal is recoverable: it archives the
media registry record and hides it from active views but retains the private object and audit trail.
During verification, supervisors can see thumbnails, open the original file through a short-lived
URL, and review the recorded capture time and GPS coordinates.

Media storage is configured in **CFG Kanban Settings → Private Media Storage** by Administrator or
a user assigned **CFG Kanban System Maintenance**. AWS access keys are never entered in ERPNext;
the server uses its approved IAM workload role. If media is disabled or
incomplete, checklist and measurement evidence continue to work, but media upload reports a
configuration error. See
`docs/SHARED_MEDIA_STORAGE.md` for the required non-secret configuration names and ownership rules.

> A timestamp/GPS watermark documents the server confirmation time and device-reported location.
> It supports operational evidence but does not replace an approved calibration, chain-of-custody,
> or certification procedure where one is legally required.

Dynamic fields are displayed according to their configured capture stage:

- **Start:** pre-work condition or initial reading.
- **Complete:** work result, final reading, and completion evidence.
- **Verify:** an independent verifier's measurement or confirmation.

- Numeric minimum and maximum values are validated by the server.
- Mandatory fields must be supplied in the operator progress dialog.
- `Map to Job Card` and `Job Card Field` describe intended mapping, but generic automatic mapping to
  arbitrary Job Card fields is not yet complete.

Save the Master. Duplicate operation sequence numbers are rejected.

### Step 4 — Create the physical cards

Open **CFG Kanban Card → New**. Create the number of cards defined by the Master.

Complete:

| Screen label (`fieldname`) | Guidance |
|---|---|
| Kanban Master (`kanban_master`) | Required for production card types |
| Card Number (`card_number`) | Unique visible identifier, for example `CDL-001` |
| Card Type (`card_type`) | Use one exact option described below |
| Item (`item_code`) | Filled from Master for production cards |
| Kanban Qty (`kanban_qty`) | Normally Master Replenishment Qty |
| Controlled Operation (`operation`) | Required for Process Kanban and Station Kanban |
| Eligible Workstation (`workstation`) | Required only for Station Kanban |
| Asset (`asset`) | Required only for Asset Card |
| Location Reference (`location_reference`) | Required only for Location Card |
| Task Schedule (`task_schedule`) | Required only for a standalone service Task Card; leave it out of Purchase, Transfer, and Withdrawal cards |
| DocType Action Profile (`doctype_action_profile`) | Required only for DocType Action Card; the profile must be enabled, Valid, and backed by an approved target policy |
| Queue Company (`queue_company`) | Required only for Workstation Queue Card |
| Current Station (`current_station`) | Required only for Workstation Queue Card |
| Location Purpose (`location_purpose`) | General Service Point, Supplier Receiving, Warehouse Operations, or Dispatch Operations |
| Current Warehouse (`current_warehouse`) | Required for Supplier Receiving, Warehouse Operations, and Dispatch Operations Location Cards |
| Active (`active`) | Yes |
| Revision (`revision`) | Start with 1 |

Exact **Card Type** (`card_type`) options are: `Physical Unit Card`, `Physical Batch Card`,
`Process Kanban`, `Station Kanban`, `Workstation Queue Card`, `Asset Card`, `Location Card`, and
`Task Card`, and `DocType Action Card`. The first four card types are Master-backed operational cards; their Master Control
Type decides whether the Card controls Production, Purchase Replenishment, Transfer, or Withdrawal.
Workstation Queue, Asset, Location, Task, and DocType Action cards are permanent identities without a
Kanban Master. A DocType Action Card also carries zero Kanban quantity and stays `Available`; each
separate Action Run owns its own immutable lifecycle.
**Card Behaviour** (`card_behavior`), current state, QR, UUID, active Cycle, handoff mode, and most
location/status fields are derived or system-maintained.

UUID and QR Code are generated by the server if left empty. Do not copy a QR identity from another
card.

### Step 5 — Print and verify the card

Open any saved Card linked to a Kanban Master. Use the visible **Print Card with QR** action for the
single-sided operational format, or use **Print Kanban** for either format:

- **Print Standard Card:** reusable A6 landscape, two pages for front and reverse instructions.
- **Print Operational Card:** reusable A6 landscape, single-sided operational version.

For Standard Card on A4 stock, select four pages per sheet and duplex printing in the printer
dialog. Always test front/back orientation before a production print run.

The first print increments Print Count. Every reprint requires a reason and creates an Event.

For permanent access cards use their specific saved-card print action:

- **Workstation Queue Card:** Print Kanban → Print Workstation Queue Card.
- **General Service Point Location Card:** Print Kanban → Print General Service Location Card.
- **Supplier Receiving Location Card:** Print Kanban → Print Supplier Receiving Location Card.
- **Warehouse Operations Location Card:** Print Kanban → Print Warehouse Operations Card.
- **Dispatch Operations Location Card:** Print Kanban → Print Dispatch Operations Card.
- **DocType Action Card:** Print Kanban → Print DocType Action Card (CR80 horizontal).

Only **System Manager** or **CFG Kanban System Maintenance** may issue a new DocType Action Card.
Its linked profile cannot be changed after creation. Disable the card if the physical identity must
stop working; use **Replace Card Identity** for a controlled replacement with audit history. A
direct Card profile cannot require Service Task verification or use Service Task Field mappings;
the Card is rejected during save when either Task-only dependency is present.

### Step 6 — Trigger the first replenishment

Use either method:

1. Open **Kanban Operator**, scan the QR code or enter the Card Number, then select **Consume /
   Trigger**; or
2. Open the Card and use **Kanban Actions → Consume / Trigger**.

Expected result:

```text
Card: Available → Consumed → Signal Created
Cycle: New → Signalled
Signal: Waiting Approval
```

Repeated submission with the same request identity does not create another chain. A card with an
Active Cycle returns the existing Cycle and Signal.

### Step 7 — Approve and create the Work Order

Open the Signal and select **Approve and Create Work Order**. This action requires Manufacturing
Manager or System Manager.

Expected result:

```text
Card: Signal Created → Replenishment Requested → Production Released
Signal: Validated → Executing → Completed
ERP Command: Pending → Running → Completed
Cycle: Signalled → Released
ERPNext: one Work Order created
```

If Auto-submit Work Order is disabled, review and submit the Work Order in ERPNext. ERPNext then
creates the Job Cards according to its BOM and manufacturing rules.

## 8. Production operation workflow

When ERPNext creates Job Cards, CFG Kanban mirrors matching BOM Operations into **CFG Kanban
Process Execution** records. Operations missing from the Master profile are not mirrored.

### Configure material movement and consumption

ERPNext still owns every material transfer, consumption, and finished-goods receipt. CFG Kanban
adds a controlled floor workflow around ERPNext's native Work Order and Job Card mappings.

On a Production **CFG Kanban Master**, configure these exact fields:

| Screen label (`fieldname`) | Meaning |
|---|---|
| Production Material Mode (`production_material_mode`) | Selects native Work Order transfer, operation-specific Job Card transfer, direct consumption without WIP, or legacy ERPNext-following behavior |
| Material Transfer Posting (`material_transfer_posting_mode`) | Keeps each Material Transfer for Manufacture in Draft for review, or submits it after operator confirmation |
| Manufacture Receipt Posting (`manufacture_posting_mode`) | Keeps the Manufacture entry in Draft for Batch/tag review, or submits it after operator confirmation |
| BOM Component Material Flow (`material_flow_rules`) | Read-only BOM Item/Operation snapshot plus the controlled source Warehouse for every component |

Selecting a submitted BOM automatically synchronizes **BOM Component Material Flow**. New, removed,
or operation-reassigned components follow the selected BOM immediately; matching Source Warehouse
selections are preserved. Set the actual source Warehouse on every row. Use **Production Material →
Refresh BOM Material Flow** for an explicit refresh when reviewing an older Master.

For `Transfer to WIP by Job Card`, ERPNext's BOM **With Operations** must be enabled and every BOM
Item row must have **Item Operation**. Expand each BOM Item row to see that field. It means “this
component is first required by this operation”; the Operation table alone does not assign materials
to Job Cards. CFG Kanban deliberately refuses to guess this relationship. When the BOM's native
**Transfer Material Against** field is `Job Card`, the BOM form marks **Item Operation** mandatory
and both Save and Submit are blocked until every raw-material row is mapped to an Operation that
also exists in that BOM's Operations table. This catches the configuration error at its source;
the Kanban Master and Work Order checks remain as additional protection.

#### Optional restricted/secret BOM components

When the site provides **Hidden Item Settings**, CFG Kanban follows its existing User allow-list
without importing or depending on the customization app. Administrator and Users listed in that
setting see the complete BOM material mapping. Other users see only permitted components; the
Master editor and Operator Panel show a neutral restricted-material notice instead of the Item
identity, warehouse, quantity, or stock balance.

Restricted components are not removed from ERPNext. Work Orders, Job Cards and native Stock Entry
mappers still include them server-side. During a Kanban material transfer or Manufacture receipt,
ERPNext retains their mapped quantities and Warehouses while the operator confirms only visible
components. If a restricted component lacks an Item Operation, Source Warehouse, or sufficient
stock, the operator receives a generic attention message and an authorized material controller must
correct it. An unauthorized user cannot change a restricted component mapping or switch a Master
between BOMs containing restricted components.

If **Hidden Item Settings** is not installed, all components behave normally and no additional setup
is required.

The four modes behave as follows:

| Production Material Mode | Floor behavior |
|---|---|
| Follow ERPNext BOM / Work Order | Preserves the Work Order's native transfer policy. Existing Masters remain compatible; loaded component source rules are still applied. |
| Transfer to WIP by Work Order | **Prepare WIP Transfer** appears once for all required materials. Submit that ERP entry before starting a Job Card. |
| Transfer to WIP by Job Card | **Prepare Operation Materials** appears per Job Card and contains only BOM components assigned to its Item Operation. Submit that operation's transfer before starting it. |
| Skip WIP Transfer | No WIP transfer is made. Ordinary input consumption and finished-goods receipt are posted together by the final native `Manufacture` entry, matching ERPNext's normal Skip-WIP model. Material Runs configured **At Work Order Manufacture Receipt** reuse their earlier source-tag scans in that entry. Only Material Runs explicitly configured **At Job Card End** expose **Settle Material Runs** and create a separate Draft `Material Consumption for Manufacture`; CFG Kanban adopts the earlier scans into that Draft without rescanning. |

#### Standard-quantity reusable WIP bins — configuration and audit foundation

Some workstations use a physically dimensioned bin or tray whose full condition is an immediate
visual quantity check. CFG Kanban keeps this separate from an unrestricted loose or mixed bin.
Create each permanent physical identity as **CFG Kanban Handling Unit** with:

- **Tag Kind** (`tag_kind`) = `Reusable Container`;
- **Reusable Container Role** (`reusable_container_role`) = `Standard Quantity WIP Bin`;
- the exact owning **Inventory Company** (`inventory_company`); and
- the actual ERPNext **Current Warehouse** (`current_warehouse`) used as WIP.

When physical bins in the same pool have different capacities, add the applicable Item under
**Full-bin Capacities by Item** (`wip_bin_capacities`) on each Handling Unit. Enter the exact
**Full-bin Qty** (`full_bin_qty`); Stock UOM is copied from the Item. For example, configure Bin A
as RW-MATERIAL = 1 Unit and Bin B as RW-MATERIAL = 2 Units. Capacity is configuration, not live
stock, and cannot be changed while that bin has an active load or an Open reconciliation.

Then create **CFG Kanban WIP Bin Pool** for one Company, Operation, and WIP Warehouse, and add the
approved physical bins with each bin's Workstation. This supports one Operation running at two or
more parallel workstations without allowing a scanned bin to drift between them. One physical bin
can belong to only one pool. A standard WIP bin cannot allow mixed Item/Batch content, and a
logistics container with loaded Stock Tags cannot be converted into a WIP bin.

On the Kanban Master's **BOM Component Material Flow**, the optional fields are:

| Screen label (`fieldname`) | Meaning |
|---|---|
| WIP Presentation (`wip_presentation_method`) | Keeps the existing ERP/tag workflow or selects the visually controlled reusable-bin model |
| Loose WIP Release Policy (`loose_wip_release_policy`) | `Incremental by Operation Cycle` permits partial Loose WIP readiness for high-frequency reusable operation cards |
| Loose WIP Use Recording (`loose_wip_usage_timing`) | `Every Operation Cycle` keeps strict per-card use scans. `At Job Card End` allows incremental operation cards to close without a use scan and requires consolidated actual use before ERP consumption and Manufacture receipt |
| WIP Bin Pool (`wip_bin_pool`) | Approved physical bins for the component's exact BOM Item Operation |
| Fallback Qty per Full Bin (`standard_bin_qty`) | Optional backward-compatible capacity used only when the scanned bin has no active Item-specific capacity; leave it at zero only when every active bin in the Pool has an Item-specific capacity. This is not the total BOM/ERP row requirement |

The bin selection is valid only with `Transfer to WIP by Job Card`, and its Company, Operation, and
WIP Warehouse must match the Master. Different BOM component rows may use different presentation
methods in the same Work Order. For example, Flour can use a standard-quantity WIP bin while Water
and Oil remain on `Standard ERP / Tag Flow`. Only the explicitly selected Item/Operation component
uses the bin model.

At runtime, the ERP transfer row remains the total requirement. If that row requires 3 Units and
the operator scans Bin A (capacity 1) followed by Bin B (capacity 2), CFG Kanban allocates 1 then 2
and completes the row at 3. A full bin using its configured capacity is not a partial-bin exception.
The Master fallback applies only to legacy or unconfigured bins. A deliberate under-fill still
requires the existing Supervisor partial-bin authorization and reason.

This release also installs the system-created **CFG Kanban WIP Bin Load** audit record. Each record
is one immutable load episode and snapshots the physical bin, Item, Batch, standard/actual quantity,
Cycle, Work Order, Job Card, Operation, Workstation, source/WIP Warehouses, operator session, and
native transfer/consumption Stock Entries. A Draft transfer may reserve the bin, but the load can
become `Ready` only from submitted ERPNext `Material Transfer for Manufacture` feedback. Likewise,
it can become `Consumed` and the physical bin can become `Empty` only from submitted ERPNext
production-consumption feedback. Cancelling a linked ERP entry produces a visible reversal or
Exception state; it does not erase the episode.

The Draft transfer scanner is now available inside **Production Material Trace**. For each fixed-bin
row, select the numbered ERP material row, scan the source Stock Tag when required, and then scan
the Empty reusable WIP bin. If the Item permits an optional physical input tag, scanning
`CFG:CMD:NO_SOURCE` explicitly uses ERP-only source stock. The system reserves exactly **Qty per Full
Bin** from a larger source tag; for example, loading a 10 kg bin from a 25 kg tag leaves 15 kg on
that source tag after ERPNext submits the transfer. A Draft allocation can be cancelled and releases
its source reservation. Only submitted ERPNext transfer feedback deducts the reserved source-tag
quantity and marks the load/bin `Ready`; cancellation restores it through an auditable reversal.
The Material Trace dialog remains open after the source-tag scan so the same operator can scan the
destination WIP bin. Scanner Enter/Tab cannot dismiss the dialog, and clicking outside it has no
effect. Close it deliberately with its close control or `CFG:CMD:CANCEL`. This command only exits
the current Material Trace window; after the window finishes closing, focus is restored to the main
Operator **Scanner Ready** field. It does not reverse material already loaded into the Draft.
Use **Release Loaded Material** on an ordinary Draft material line to release that staged tag. Use
**Cancel Loaded Material** on a `Transfer Draft` or `Consumption Draft` WIP-bin row to reverse that
specific allocation while keeping Material Trace open. A transfer cancellation releases its source
reservation and returns the reusable bin to `Empty`; a consumption cancellation removes the bin
from the Draft consumption and restores it to `Ready`. These row actions remain bound after the
table refreshes and display a success message before the refreshed state is shown.
The Scanner Ready field captures Enter/Tab before the surrounding modal can handle it. If the next
different tag or command arrives while the source scan is still completing, it is retained and
processed immediately afterward instead of being silently discarded.
If a scanner does not transmit its configured Enter/Tab suffix, the completed code is automatically
accepted after a short scanner-input pause. This fallback applies equally to commands, source Stock
Tags, and reusable WIP-bin codes; the visible code must not remain idle in the Scanner Ready field.

After the submitted transfer makes one or more loads `Ready`, the exact Job Card shows **Record WIP
Bin Use**. Scan `CFG:CMD:RECORD_WIP_BIN_USE` to open that same action without touch input, then scan
each Ready bin once; do not scan its original source tag. CFG Kanban records the
physical use as `Consumption Pending ERP` without creating a Stock Entry, allowing that operation
and its card to close while later Work Order operations continue. **Undo Use** restores a mistaken
unposted record to Ready. As soon as that same owning Job Card is submitted and complete, use
**Prepare ERP Consumption**. CFG Kanban creates the native operation-owned Draft, automatically
binds the already-recorded bins, and exposes **Submit ERP Entry**. It checks only the owning
operation; a later operation neither enables nor blocks it. Only submitted ERPNext feedback changes
stock and makes the bin Empty (or starts its controlled unused-material return).

When the actual quantity used is lower than the prepared quantity, use the same visible quantity
control used for partial loading, or scan `CFG:QTY:MATERIAL:<quantity>` before scanning the Ready
bin. In this consumption context the field is labelled **Actual Quantity Consumed**; it never
rewrites **Actual Load Qty**. Enter a **Consumption Adjustment Reason**. If the Pool has **Require
Full-bin Consumption** disabled, this is a normal operator-reported actual. If it is enabled, a
lower quantity is accepted only when **Allow Supervisor Partial-bin Exception** is also enabled and
the active QR belongs to a Kanban Supervisor with Override permission. `CFG:CMD:FULL_BIN` clears the
reported adjustment and restores consumption of the full prepared quantity.

When **Submit ERP Entry** is scanned or selected, CFG Kanban reduces the native Draft `Material
Consumption for Manufacture` rows to the sum of the reported actual quantities before ERPNext
submits them. For every affected bin the immutable audit therefore retains three separate values:
prepared, consumed, and unused return. If unused quantity exists, submission creates a second Draft
native `Material Transfer` from the WIP Warehouse back to that load's original source Warehouse.
The bin becomes `Return Draft` / `In Use`, not Empty. Select or scan **Submit Materials** again to
submit the visible **Confirm Unused Material Return** entry. Only that submitted ERP return makes
the bin `Consumed` / `Empty`; when the original load came from a Stock Tag, its returned quantity is
restored to that source tag from ERP feedback. This preserves the physical and accounting sequence:
prepared to WIP, actual use consumed, unused balance returned.

After that unused-material return is submitted, the accepted return quantity is also treated as a
resolved actual-use variance when CFG Kanban prepares or submits the final native `Manufacture`
entry. ERPNext may otherwise map the returned balance again as an outstanding input because it was
not consumed. CFG Kanban removes only the quantity supported by the same Cycle's `Consumed` WIP Bin
Load and submitted return Stock Entry. The returned material is therefore not requested for a
second production-input scan and is not consumed twice. Any other outstanding input row retains its
normal ERPNext stock and physical-tag requirements. An existing Draft Manufacture entry is repaired
by this same check when it is submitted after the upgrade.

While the consumption is still Draft, **Current Trace Lines** deliberately displays all three
quantities instead of calling the complete prepared bin quantity consumed: **Prepared**, **Actual
Used**, and **Unused Return**. Treat **Actual Used** as the amount that will be posted when the
consumption entry submits; **Prepared** remains the immutable physical load audit value.

An incorrect Draft scan can be cancelled and the bin returns to `Ready`.
The fixed scanner may use either the persistent **Scanner Ready** field or the visible **Ready
Reusable WIP Bin** field. The direct field reads the browser's completed scan before allocation, and
any scan that falls back to the underlying Production scanner while Material Trace is open is
redirected into the same Material Trace workflow instead of being treated as a Kanban Card.

If the component normally requires a production-input Stock Tag, that policy is enforced when the
source material is allocated into the WIP bin. At consumption, the matching Ready WIP-bin scan is
the physical input evidence; the system does not require a duplicate ordinary input-tag allocation
for the same Stock Entry row. Every prepared bin represented by the Draft must be scanned. The
consumption row itself is then finalized to actual use, rather than falsely forcing the consumed
quantity to equal the quantity originally prepared.

ERPNext v15 permits its native Stock Entry **Job Card** field on `Material Transfer for
Manufacture`, but not on `Material Consumption for Manufacture`. Consumption therefore remains a
native Work Order transaction. CFG Kanban writes the operation owner to the read-only **Kanban
Material Job Card** (`cfg_kanban_job_card`) field and uses it for operation-card visibility,
duplicate-draft protection, WIP-bin matching, and consumed-quantity calculation. This is an audit
bridge, not a replacement for ERPNext stock authority.

Report the operation's completed quantity before preparing the consumption. ERPNext requires the
operation Job Card to complete before it accepts the matching production consumption. Therefore,
when **Auto-submit Job Card at Target** is enabled, reaching the target submits the Job Card while
its WIP-bin loads are `Ready`, `In Use`, or `Consumption Draft`. Only a `Transfer Draft` load or an
Open WIP-bin reconciliation defers Job Card submission.

For a sequential Work Order, ERPNext also validates a native `Material Consumption for
Manufacture` submission against every operation supporting the reported finished-good quantity.
The first operation therefore follows a two-stage close without waiting at the workstation:

1. Complete the Job Card and create its operation-owned consumption Draft.
2. Scan every Ready WIP bin. Each load becomes `Consumption Draft`; this is the immutable physical
   use record for that Job Card.
3. Close the operation Kanban Card/Cycle. The panel shows **ERP Posting Pending**, but the first
   operator is released for the next job.
4. The physical bin remains `In Use` and cannot be loaded again while ERP stock is unposted.
5. After every Work Order Job Card is Completed, submit each visible operation-owned consumption
   Draft. A successful ERP submission changes the load to `Consumed` (or `Return Draft` for unused
   balance) and releases the bin only after the required return is also submitted.

CFG Kanban checks both levels before enabling that submission: every Job Card header must be
`Completed`, and every native Work Order Operation row must show at least the quantity required by
the consumption Stock Entry. A Completed Job Card whose Work Order Operation quantity has not yet
updated is not treated as ERP-ready. The panel shows **ERP Work Order operation update required**
with the exact row, operation, completed/required quantity, and related Job Card instead of sending
an entry that ERPNext will reject.

This separation never represents the Draft as posted ERP stock. The final Manufacture receipt
remains unavailable until every related load is fully resolved, so operation closure cannot bypass
stock, costing, trace, or unused-material return controls.

Do not prepare the final Manufacture receipt while any WIP-bin load remains `Transfer Draft`,
`Ready`, `In Use`, `Consumption Draft`, or `Return Draft`. The Operator panel displays the blocking bin and keeps
**Prepare Manufacture Receipt** unavailable until the native Material Consumption entry is
submitted. If an older deployment already created a premature Draft Manufacture entry, select
**Discard Premature Draft**, record the reason, consume and submit the Ready bin through its exact
Job Card, and then create a new Manufacture receipt. The recovery discards only the unsubmitted ERP
draft; it preserves the WIP-bin load and the audit trail. If a Material Trace is already attached,
an authorized supervisor must discard that Draft trace first. Events previously linked to the
unposted Stock Entry keep its exact document number in audit notes and are relinked to the retained
ERP Command before the Draft Stock Entry is deleted.

Normal operation still uses full bins. A partial load is available only when **Allow Supervisor
Partial-bin Exception** is enabled on the exact Pool and the active operator QR belongs to a
Kanban **Supervisor** with **Override** permission. In Production Material Trace, scan a material
quantity command such as `CFG:QTY:MATERIAL:5`, confirm the mandatory exception reason, then scan
the source tag (when required) and Empty WIP bin. The quantity must be positive, below **Qty per
Full Bin**, and no more than the remaining ERP row quantity. The Load permanently records its
standard and actual quantities, reason, approving Employee, terminal ERP User, operator session,
and approval time. Downstream Job Card consumption uses that exact approved actual quantity.
`CFG:CMD:FULL_BIN` clears partial mode. Keep this Pool option disabled unless the physical
verification and supervisor exception procedure are approved.

Full consumption needs one successful ERPNext consumption submission to change the load to
`Consumed` and return its physical bin to `Empty`. Partial consumption first changes it to
`Return Draft`; the separate successful unused-material return submission completes the load and
empties the bin. The Job Card is blocked only by `Transfer Draft` or Open reconciliation;
`Ready`, `In Use`, and `Consumption Draft` loads permit Job Card completion. An operation Kanban
Card may close after every Ready bin is scanned and only valid `Consumption Pending ERP` or
`Consumption Draft` loads remain.
The Draft, its physical bin, and ERP stock remain visibly pending until that operation's own Job
Card is complete and the entry is submitted. The next operation is released by the completed
progress sequence, not by this material-posting status. Manufacture receipt remains blocked while
the Work Order has any unconsumed load. Cancelling a submitted transfer or consumption puts
the bin in `Exception`, creates a Critical Kanban Exception, and creates an Open **CFG Kanban WIP
Bin Reconciliation** rather than silently claiming that the physical bin is empty. The red recovery
block appears on the main Production Card and only on the matching Operation Card. A scanned
Kanban Supervisor with **Override** permission must rescan the affected bin and choose one factual
outcome. For a cancelled consumption:

- **Material Restored to Bin** — physically verify the exact Item, Batch and full reversed
  quantity. The original Load remains `Reversed`; a separately linked recovered Load becomes
  `Ready` and the bin returns to `Ready` for normal rescanning.
- **Bin Empty after ERP Correction** — first post a separate native ERPNext Stock Entry that
  removes the exact Item, Batch, Stock UOM and quantity from the WIP Warehouse. Link that submitted
  correction; only then can the bin return to `Empty`.

For a cancelled submitted transfer, ERPNext has returned stock to the source Warehouse but cannot
prove where the material physically sits. The bin stays `Exception`. When the transfer originally
used a physical source Stock Tag, CFG Kanban immediately reserves the restored tagged quantity so
another transaction cannot use it while the location is uncertain. The Supervisor chooses:

- **Material Returned to Source** — physically return the exact quantity, rescan the affected WIP
  bin, and rescan the original source Stock Tag when one was used. The source safety reservation is
  released and the reusable bin becomes `Empty`.
- **Material Remains in WIP after ERP Correction** — post a new submitted native `Material
  Transfer for Manufacture` containing one exact row for the same Work Order/Job Card, Item, Batch,
  UOM, quantity, source Warehouse and WIP Warehouse. Link that correction. CFG Kanban consumes the
  source-tag safety reservation when applicable, creates a separately linked recovered `Ready`
  load, and returns the reusable bin to `Ready`.

Both paths record the Supervisor Employee, terminal User, operator session, time, reason, evidence,
cancelled Stock Entry, and Event history. A normal Operator cannot release the hold, a cancelled
entry cannot be its own correction, and the original history is never deleted. The generic
`Stock Entry Cancelled` Cycle/Card hold is restored to its pre-cancellation state only after every
affected physical bin has been reconciled; an older unrelated hold is preserved. Work Order creation
is no longer blanket-blocked for a correctly configured WIP-bin Master.

The reusable operation Card also remains locked to its current Cycle while the selected Job Card
has any `Transfer Draft`, `Ready`, `In Use`, `Consumption Draft`, or `Return Draft` WIP Bin Load, or any Open WIP
Bin Reconciliation. The panel disables closure with the exact bin/state reason, and the server
applies the same rule to **Close Kanban Cycle** and `CFG:CMD:CLOSE_CYCLE`. Submit or cancel the Draft
movement, consume the Ready bin, or finish the controlled Supervisor reconciliation before the
operation Card can return to `Available`. This is intentionally Job Card scoped because the
physical bin load cannot be divided safely between reusable runtime Cards.

Supervisors can monitor the complete pool without opening each load from **CFG Kanban >
Production Supervisor > WIP Bin Control**. The read-only report includes permanent Empty bins,
active Draft/Ready/In-Use loads, production references, state age, configuration gaps, physical
state versus load-status mismatches, duplicate active loads, changed Pool/Workstation context, and
Open cancellation reconciliations. Use **Attention Only**
for exceptions and pending actions. Use **Include Disabled / Held Bins** only when investigating
inactive assignments or unavailable bin identities. The report never posts ERP stock or changes a
bin; follow the linked native Stock Entry, WIP Bin Load, or reconciliation workflow to correct the
condition.

Use `docs/TEST_STANDARD_QUANTITY_WIP_BIN_TRANSFER_GATE.md` for the complete transfer-and-consumption
acceptance test before enabling the method on a live production Master.

#### Loose multi-Item reusable WIP bins

Use a **Loose Multi-Item WIP Bin** when a workstation needs variable quantities, may prepare more
than one explicitly authorized Item in the same physical bin, and should not print or detach a child
tag merely to move material into WIP. This is separate from the visually fixed **Standard Quantity
WIP Bin**.

Create the permanent **CFG Kanban Handling Unit** with **Tag Kind** = `Reusable Container`,
**Reusable Container Role** = `Loose Multi-Item WIP Bin`, the exact Company and WIP Warehouse, and
one or more active **Allowed Loose WIP Items** (`loose_wip_allowed_items`). Serial-controlled Items
are rejected. Create a **CFG Kanban WIP Bin Pool** with **WIP Bin Mode** (`pool_mode`) =
`Loose Multi-Item`, assign the bin to its exact Workstation, and retain **Loose WIP Consumption
Posting** = `Accumulate until Work Order close`. On each applicable BOM component row choose **WIP
Presentation** = `Loose Multi-Item WIP Bin`, the matching Pool, and one **Loose WIP Release Policy**:
`Full Job Card Quantity Before Start` preserves the original gate; `Incremental by Operation Cycle`
allows a positive partial bin load to start and requires actual use evidence from each operation-card
cycle. The Master must use **Transfer to WIP by Job Card**.

The transfer scanner accepts an operator-entered quantity up to the remaining ERP row rather than
using a fixed capacity. A submitted ERPNext `Material Transfer for Manufacture` creates a separate
immutable **CFG Kanban WIP Bin Load** for every Item/Batch/load episode. Several episodes may share
one Loose bin only inside the same Company, Pool, WIP Warehouse, Work Order, Job Card, Operation, and
Workstation. No child Stock Tag is created; a source Stock Tag is reserved while Draft and reduced
only after ERP transfer submission.

The material-trace scanner identifies the physical tag type before choosing a field or ERP row.
An ordinary Stock Tag becomes a source; a Standard Quantity WIP Bin can select only a compatible
Standard row; and a Loose Multi-Item WIP Bin can select only an allow-listed Loose row in its exact
Pool, Workstation, Company, and WIP Warehouse. For Loose loading, scan
`CFG:QTY:MATERIAL:<quantity>`, then the source tag when required, then the permanent Loose bin. For
full Standard loading, scan the source when required and the Standard bin; its configured capacity
is the quantity. A WIP Bin scanned before its source is held safely instead of being written into
the source field. If several rows remain genuinely valid, scan the displayed `CFG:SELECT:n`; the
held physical scan then continues automatically.

Do not mix the three Loose WIP stages. **Loading** starts from a Draft Material Transfer and uses
`Scan Material Tags → Material Quantity → source tag when required → Loose WIP Bin → Submit
Materials`. **Floor-use reporting** uses `Record Loose WIP Use → Loose WIP Bin → numbered Select
when needed → Material Quantity → Confirm`; it records cumulative use without posting ERP stock.
**ERP posting** uses `Prepare Consolidated Loose WIP Consumption` after the owning Job Card is
complete. It consolidates that Job Card's recorded cycles, followed by Submit Materials and the
controlled unused-material returns. Downstream Job Cards are not a posting prerequisite.

Rapid physical scans are retained in an ordered material-scan queue while the preceding identity is
being classified. The popup reports queued scans, processes them in order, and shows a red message
containing any rejected scan rather than silently dropping it. Scanner Ready is restored after each
result.

Each operation-card cycle may select **Record Loose WIP Use**, scan the same permanent bin, choose
the numbered Item/Batch when the bin contains several choices, and enter actual use. Every scan
creates immutable **CFG Kanban Loose WIP Usage** evidence containing both the material-owner Cycle
and the requesting operation-card Cycle. Repeated cycles accumulate against the same Job Card.
**Undo** reverses only an unposted mistake with a reason; it never deletes the audit row or changes
ERP stock.

After the owning Job Card completes, its material block shows **Prepare Loose WIP ERP Consumption**.
It creates one native Draft `Material Consumption for Manufacture`, grouped by
Item, Batch, UOM, and WIP Warehouse. Only its submitted ERPNext feedback marks usage Posted. Every
unused load balance for that Job Card receives a separate controlled WIP-to-source return Draft, and the permanent bin
does not become Empty until every required return submits. Manufacture receipt remains blocked
until all Loose WIP consumption and return movements are resolved.

Supervisors can monitor both Standard and Loose bins in **WIP Bin Control**. Loose rows show bin
role/mode, multiple active load count, loaded Item/Batch identities, active loaded quantity,
accumulated reported use, and `Accumulating` or `Awaiting Consumption` state. Multiple active loads
are valid for Loose bins inside one production boundary; they remain a critical error for Standard
bins.

See `docs/LOOSE_MULTI_ITEM_WIP_BIN.md` for the design boundary and
`docs/TEST_LOOSE_MULTI_ITEM_WIP_BIN.md` for the complete acceptance test.

For **Transfer to WIP by Job Card**, both the main Production Card and the activated reusable
Process/Station operation Card can prepare the transfer. The operation Card is deliberately limited
to its runtime-selected Job Card: it cannot view or transfer another operation's materials and it
cannot create the final Manufacture receipt. The ERP Stock Entry remains linked to the main
production Cycle because that Cycle owns the Work Order; the operation Card Cycle is recorded as
the requesting execution for audit. If automatic Job Card start is enabled, start is deferred while
that Job Card still has pending material transfer. The operator prepares/scans/submits the material
entry first, then scans `CFG:CMD:START`.

After scanning the production Card, **Production Material Control** shows live ERP stock,
required/transferred/consumed/pending quantities, shortages, WIP Warehouse, and output Warehouse.
The operator verifies source Warehouses and actual quantities and must enter **Operator
Confirmation / Notes**. When a posting policy creates a Draft, **Submit ERP Entry** performs the
controlled submission; the app blocks a second draft for the same Cycle/purpose/Job Card.

The app blocks Job Card Start while the relevant submitted ERP material transfer is still pending.
After every Job Card is completed, **Prepare Manufacture Receipt** becomes available. The operator
confirms accepted output, output Warehouse, optional finished Batch, and actual input consumption.
For a batch-controlled finished Item, the operator may enter a Batch number to use or create that
exact Batch. If the field is left blank, CFG Kanban does not invent a number: ERPNext generates the
Batch during Stock Entry submission when the Item's native automatic Batch creation settings permit
it. A Cycle with a pre-approved planned Batch (for example, controlled make-to-order production)
keeps that Batch locked and cannot switch to a different one at receipt.
The resulting ERPNext Manufacture Stock Entry is the accounting event. Tagged and untagged
materials may coexist; physical-tag genealogy remains an additional trace layer and never replaces
ERP stock.

For **Skip WIP Transfer**, Job Card start is not blocked by a WIP prerequisite. At the point where
the operation physically uses material, the operator scans `CFG:CMD:PREPARE_MATERIALS`, chooses the
Job Card when necessary, and confirms actual quantities. CFG Kanban always creates a Draft native
**Material Consumption for Manufacture** first. This permits physical tags to be scanned before
stock changes. Scan `CFG:CMD:SCAN_MATERIALS`, then the input tags, then
`CFG:CMD:SUBMIT_MATERIALS`. Submission is the authoritative ERPNext consumption event. An input tag
may hold more than the actual usage: the trace reserves and consumes only the Stock Entry row
quantity, leaving the remaining quantity available on the same Handling Unit.

The main Production Card may perform the same consumption for all eligible Job Cards. A runtime
operation Card sees and controls only its selected Job Card. Submitted Job Card-specific
consumption is totalled back into the live **Required / Pending** display. A second draft for the
same Work Order, purpose, and Job Card is blocked until the existing draft is submitted or
cancelled.

For the complete two-operation WIP-transfer example, use
`docs/TEST_RW_NOODLE_TWO_OPERATION_BATCH.md`. For operation-time direct consumption without WIP,
use `docs/TEST_SKIP_WIP_JOB_CARD_CONSUMPTION.md`.

### Start work

In **Kanban Operator**, scan the reusable card and locate the Process Execution. When its status is
Ready, select **Start**. The app sends the action through an auditable ERP Command to the linked
ERPNext Job Card.

### Report progress

Select **Report Progress** and enter:

- Good Qty — accepted output in this progress entry.
- Reject Qty — rejected output in this progress entry.
- Notes — optional operator explanation.
- Dynamic operation checks — fields defined on the Master.

Progress entries are incremental. If the execution already contains 100 good units and the next
entry is 50, the execution total becomes 150. Do not enter the cumulative total unless it is truly
new output.

Progress records are immutable. Corrections require the controlled P07-0D2 workflow; it appends a
signed Source **Correction** row and never deletes or edits earlier production history.

For Digital Quantity Handoff, the app releases only completed Transfer Multiples. Example:

```text
Transfer multiple: 12
Total good output: 29
Eligible release: 24
Previously released: 12
New WIP release: 12
```

### Complete work

When a linked Job Card is In Progress and its good output plus verified recorded reject/native
loss accounts for its unchanged target, select **Complete** or scan `CFG:CMD:COMPLETE_JOB_CARD`.
A remaining quantity inferred by ERPNext alone is not proof of a rejected piece. For the
99-good/1-reject case and exact receipt steps, use [the reject-aware guide](REJECT_AWARE_PRODUCTION_COMPLETION.md). ERPNext Job Card feedback updates the Process Execution. ERPNext Work Order
feedback moves the Cycle into In Production and later Production Complete.

Every positive Kanban Good Qty creates an auditable **Update Job Card** ERP Command containing the
Job Card, Work Order, Cycle, Process Execution, optional Runtime Allocation, Operation Progress,
incremental quantity, operator Employee, terminal User, timestamps, notes, and retry token. The
gateway creates or closes an ERPNext Job Card Time Log and links it back through **Kanban Progress**
(`cfg_kanban_progress`). A retry of the same progress reference does not add the quantity twice.

If **Auto-submit Job Card at Target** is enabled, the gateway submits the draft Job Card only when
the verified good-plus-loss balance reaches `for_quantity`. Otherwise the Job Card remains draft until an
authorised Complete action or a valid manual ERPNext submission.

Submitting a linked Manufacture Stock Entry records an Event and moves the Cycle to **Waiting FG
Receipt**. A Physical Unit or Physical Batch production Card is then recycled automatically only
after ERPNext proves all of the following: the effective Work Order is submitted and Completed, all
of its active Job Cards are Completed, submitted Manufacture good output plus its verified loss balances
the unchanged effective Cycle quantity, and the **Before Cycle Close** Process Task gate is open. The Cycle is
marked Completed and the Card moves through In Production → Produced → Available with Active Cycle
cleared. If ERP events arrived in a different order, scanning the physical Card again performs the
same idempotent reconciliation; it never manufactures or completes ERP documents by itself.

### Close a Process/Station runtime allocation

Runtime-selected Process/Station cards have a separate implemented closure. **Close Operation Cycle**
is allowed only after all of these are true:

- the full allocation target has been reported in Kanban;
- the Before Cycle Close Process Task gate is open;
- the ERPNext Job Card is Work In Progress or Completed;
- the owning ERPNext Work Order is submitted and is not Stopped or Cancelled; `Not Started` does
  not block an individual operation allocation when its matching Job Card already contains the
  required authoritative progress;
- ERPNext Job Card completed quantity is at least this allocation's Kanban Good Qty.

Closure marks the execution/allocation/Cycle Completed and returns the reusable Card through
Production Released → In Production → Produced → Available. It clears Active Cycle. If several
card cycles feed one larger Job Card, the Job Card remains open until cumulative completed quantity
reaches its own full target. Closing an Operation Cycle does not complete the main production Cycle,
Work Order, downstream operations, material consumption, or manufacture receipt. Its completed
quantity remains available through the existing ERP Job Card progress and operation-handover ledger.
For a following operation that must start in several partial cycles, configure the source Operation
Profile with **Digital Quantity Handoff** and the required Transfer Multiple. **Full Batch Handoff**
deliberately keeps the following operation waiting until the full source operation is complete.

The operator no longer needs to revisit every related Process/Station Card after the main physical
production Card becomes ready to close. Main Cycle reconciliation first finds every runtime Cycle
for the same effective Work Order and pre-checks them as one set. Any operation Card whose full
Kanban allocation is reported, submitted Job Card is Completed, WIP-bin state is safe, and Before
Cycle Close task gate is open is completed and recycled together with the main Card. The automatic
closure retains separate Cycle, allocation, execution, Card-transition and Event audit records.
If even one related operation Cycle is genuinely incomplete or inconsistent, none of the remaining
operation Cards are auto-closed and the main Card stays open with the exact blocking Card/Cycle and
reason. The individual **Close Operation Cycle** action remains available when an operation Card must
be released before the overall Work Order and finished-goods receipt are complete.

## 9. Stock-based Sales Order proposals

This mode uses a submitted Sales Order as an evaluation event but still replenishes a warehouse
stock target.

### Master configuration

Configure:

- Enable Sales Order Trigger: Yes.
- Production Policy: Stock Replenishment.
- Threshold Source: ERPNext Warehouse Reorder Level, recommended; or Kanban Override.
- Demand Scope: General, Customer, Sales Territory, or Production Line.
- Demand Scope Value: exact value for a non-General scope.
- Master Priority: higher number wins where valid scopes overlap.
- Minimum Shortage to Propose: optional noise threshold.
- Maximum Cards per Sales Order: safety cap.

The app selects by Sales Order warehouse, then most-specific scope, then highest priority. It
rejects duplicate active Masters with the same Item, destination warehouse, scope, and scope value.
A remaining tie creates a configuration Exception instead of producing duplicate Work Orders.

### Calculation

```text
Shortage = inventory target
           − ERPNext projected quantity
           − open Kanban cycle supply
           − other waiting proposal supply

Cards required = shortage rounded up by Master replenishment quantity
```

Sales Order outstanding quantity is displayed for audit but is not added again because submitted
Sales Order demand is already represented in ERPNext projected quantity.

### Approve the proposal

Submit the Sales Order. Evaluation runs automatically. A manager can also use **Create → Evaluate
Kanban Demand** on the submitted Sales Order.

Open **Sales Demand Proposals**, review a Waiting Approval record, and select **Approve and
Release**. The app reserves the required Available cards, creates one Signal and Cycle, and creates
the Work Order through the ERP gateway.

If insufficient cards are available, the Demand becomes Blocked and an Exception is created.

## 10. Customer Make-to-Order workflow

Use this for a customer whose product is made only against an order, with a dedicated batch and
common expiry date.

### Master configuration

Create a Customer-scoped Master:

```text
Enable Sales Order Trigger: Yes
Demand Scope: Customer
Demand Scope Value: exact ERPNext Customer ID
Production Policy: Customer Make-to-Order
MTO Extra Production Tolerance %: maximum allowed by internal policy
Plan Work Order to Maximum Permitted Qty: Yes or No
MTO Batch Policy: One Batch per Sales Order Line
Existing Stock Usage: Prohibited
Order Consolidation: Prohibited
```

The same Master is reused for different order quantities. Do not create a new Master for every
quantity.

### Sales Order customer-PO controls

In the Sales Order's **CFG Kanban Demand** section, record:

- Customer PO Allows Extra Quantity.
- Customer PO Extra Tolerance %.
- PO Tolerance Reference — PO clause, amendment, or written authorization.

Effective tolerance is the lower percentage:

```text
Master permits 5%
Customer PO permits 3%
Effective tolerance = 3%
```

Without explicit PO authorization, effective tolerance is zero.

For an outstanding quantity of 1,000 and effective tolerance of 3%:

```text
Base order quantity:       1,000
Maximum authorized output: 1,030
```

If **Plan Work Order to Maximum Permitted Qty** is enabled, the proposal recommends 1,030. If it is
disabled, the proposal recommends 1,000 while still allowing accepted output up to 1,030.

### Approval and batch creation

Submit the Sales Order, open its CFG Kanban Demand, and select **Approve and Release**.

Expected result:

- No reusable card is reserved.
- One Cycle is created for that Sales Order line.
- One ERPNext Batch is created and linked to the Demand, Cycle, and Sales Order.
- Batch expiry is calculated from Item Shelf Life in Days.
- One Work Order is created for the recommended quantity.
- Work Order Production Origin is Sales Order.

Every Sales Order line has its own idempotency identity, so separate lines or orders are not
consolidated into one MTO Cycle.

### Manufacture Stock Entry control

When submitting an MTO Manufacture Stock Entry:

- The finished Item row must use the Cycle's planned Batch.
- Blank or different finished Batch is rejected.
- Cumulative accepted production cannot exceed Maximum Authorized Qty.
- Output above the base outstanding quantity but within the authorized maximum is recorded as
  PO-authorized excess.

The planned Batch is currently not filled automatically into the Stock Entry. Select it manually
and verify it before submission.

The app does not silently increase a submitted Sales Order. Delivery or invoicing of additional
quantity remains governed by ERPNext amendment and over-delivery controls.

## 11. Handling-unit tags

A Handling Unit identifies one physical pallet, mesh, tote, or container. It is different from a
reusable Kanban Card and cannot trigger replenishment.

For a one-off preprinted Stock Tag, register its exact visible number under **CFG Kanban Tag
Family**. For a large preprinted serial series, create one **CFG Kanban Tag Range Registry** instead;
do not import thousands of unused Tag Families. Then create **CFG Kanban Handling Unit → New**
after a Cycle exists and enter:

- **Preprinted Tag / Handling Unit ID** (`handling_unit_id`) by scanning the barcode/QR or typing
  the exact visible value.
- Handling Unit Type.
- Kanban Cycle.
- Quantity and UOM.
- **Inventory Company** (`inventory_company`) and **Current Warehouse** (`current_warehouse`).
  Current Warehouse is the ERPNext warehouse that physically holds the stock now; it is not the
  future Manifest destination.
- Carton/container count where applicable.
- Immediate Source and Immediate Destination.
- Sequence No. and Total Units, for example `1 of 3`.

When the scanned value belongs to an exact family, the form fills **Tag Family**, **Tag Kind**,
**Child Index**, and issuing Company. When it belongs to an active Range Registry, the form fills
**Tag Range Registry**, **Tag Kind**, **Child Index**, and issuing Company. Saving then atomically
creates only that exact Tag Family and its configured detachable child identities. Merely looking
up or scanning an unused range number does not create database records. Item, Batch, Work Order,
reusable Card, and description are copied from the Cycle when available. **Internal UUID Alias**
(`opaque_token`) is generated
automatically for compatibility and audit; users do not type it and it does not need to be printed.

### Print a Handling Unit, reusable bin, or bin-slot identity

Open the saved **CFG Kanban Handling Unit** and use **Print Labels**. Four audited choices are
available:

| Print choice | Physical size | Intended use |
|---|---:|---|
| Full Trace Tag | 45 × 250 mm | Existing detailed stock/handling-unit trace tag |
| Bin Slot Small | 50 × 30 mm | Compact thermal barcode label for a nearby fixed bin or narrow slot |
| Bin Slot Standard | 100 × 50 mm | Barcode and QR label with Warehouse, Operation, and bin/slot reference |
| Bin Slot Large | A6 landscape, 148 × 105 mm | Distance-readable workstation, rack, or large-bin card |

Every format encodes the permanent **Preprinted Tag / Handling Unit ID** (`handling_unit_id`), not
the internal opaque alias. The first print updates the Handling Unit print audit. Any later print,
including a different size, requires a reprint reason so physical duplicates remain traceable.

For a permanent workstation bin, fill **Container Reference** (`container_reference`) with the
human-readable rack/slot name before printing. The Standard and A6 formats also show the current
Warehouse, current Operation, reusable-container role, and current bin/identity state. These labels
identify the physical bin only; mutable Item and quantity contents must still be read from the live
Handling Unit/container record.

In the browser or printer driver, select media matching the named physical size and use **100% / no
scaling**. Do not use “Fit to page”, because it changes barcode dimensions and can reduce scan
reliability.

Existing preprinted stock tags are the normal operating method, so production does not depend on a
live tag printer. **Print Labels → Full Trace Tag (45 × 250 mm)** remains the optional
replacement/emergency trace label. Its PDF canvas is 45 mm × 250 mm for portrait-feed thermal
stock, with the horizontal design rotated onto that canvas. Both its QR and Code 128 encode the
visible `handling_unit_id`.

Handling-unit scan lifecycle:

```text
Issued → Attached → Dispatched → Received
   └──────────────→ Void
```

Received, Void, and Replaced are terminal states. A repeated terminal scan returns the existing
state without triggering production.

Reprints require a reason. Replacement creates a new tag identity and revision, marks the old tag
Replaced, and preserves the relationship between both records.

### Mixed tagged and ERP-only materials

Physical tags are optional per Item and Company. Open **CFG Kanban Material Trace Policy** only for
an Item that needs more physical traceability than its ordinary ERPNext stock record. If no enabled
policy exists, the Item defaults to **ERP Document Only** with **No Physical Tag** at receiving,
production input, and production output. Its Warehouse quantity, Batch where applicable, Work
Order, Job Card, Stock Entry, and virtual Kanban WIP continue to operate normally.

For a submitted ERPNext Purchase Receipt, **CFG Kanban → Tag Received Material** displays every
receipt row. Rows with **No Physical Tag** remain valid received stock and need no further action.
Rows configured as Optional or Required can activate one or more unused preprinted main Stock Tags.
The dialog derives Item, Company, accepted Warehouse, Stock UOM, Batch, Supplier, and expiry context
from the submitted Purchase Receipt and prevents the total activated tag quantity from exceeding
the confirmed receipt-row quantity.

The **Receipt Item** dropdown deliberately includes both tag-enabled and ERP-only rows. Select a row
to see its readiness message. If it says **ERP-only receiving**, create or open **CFG Kanban Material
Trace Policy** for the exact Purchase Receipt **Company** and **Item**, enable it, set **Trace Level**
to **Exact Handling Unit**, and set **Purchase Receiving Tags** to **Optional Physical Tag** (pilot or
selective use) or **Required Physical Tag** (the whole confirmed quantity is expected to be tagged).
Save the policy and reopen **Tag Received Material**. A tag-enabled row also needs an accepted
Warehouse and, when the policy requires it, completed ERPNext Batch information. Rows already fully
tagged remain visible with an explanatory status but cannot activate another tag.

Scanning a preprinted tag in this dialog only opens a separate review step. Confirm the receipt
row, Stock-UOM quantity, handling-unit type, and visible tag number, tick **I checked the tag,
receipt item, and quantity**, and then select **Confirm and Activate Tag**. The scanner's Enter
suffix cannot bypass this acknowledgement. Stock Manager, Manufacturing Manager, or System Manager
can use **Void Wrong Tag** while the newly activated tag is still untouched. A correction reason is
mandatory; the quantity returns to the row's untagged balance and the physical barcode is revoked,
not erased or made reusable. Remove and quarantine that label, then activate a new unused tag. Once
the tag has moved, split, been reserved, loaded, or consumed, this shortcut is blocked and the
controlled downstream reconciliation process is required.

Rescanning an already active receipt tag never adds or subtracts quantity. An exact repeat is
reported as an idempotent retry with **no quantity changed**; a different quantity is rejected.
Correct an untouched wrong total by voiding that tag and activating a new unused tag with the right
quantity. Do not use repeated activation as a basket-transfer method. Moving material between two
physical baskets in the same receiving Warehouse requires the controlled receipt-time split/repack
workflow so the decrease and increase occur as one balanced, audited event without an ERPNext stock
transfer.

For ordinary non-serial material, start that controlled transaction from either location:

- **Purchase Receipt → CFG Kanban → Tag Received Material → Active Tags → Split / Repack**; or
- the source **CFG Kanban Handling Unit → Kanban Actions → Receipt-Time Split / Repack**.

Enter the quantity moving, record the reason, and scan a different unused preprinted **main** Stock
Tag for the new basket. Scanning opens a review window; tick **I checked both physical tags and the
quantity** before confirming. The service posts one balanced Handling Unit **Split** ledger event:
the source decreases and the new destination tag increases by the same Stock-UOM quantity. Item,
Batch, Company, Warehouse and receipt lineage are retained, while ERPNext stock remains unchanged.
The source must still be at the original receiving Warehouse, quality released, unreserved, and not
loaded into another container. A full-quantity repack is allowed and leaves the old source tag Empty.
For serial-controlled Items, use **Split Exact Serials to Child Tag** instead.

When both physical baskets already have active Stock Tags, use **Move to Active Tag** beside the
source tag in the Purchase Receipt dialog, or open the source **CFG Kanban Handling Unit** and select
**Kanban Actions → Transfer Quantity to Active Tag**. Enter the quantity and reason, then scan the
existing active destination tag. Review and tick the physical-check acknowledgement before
confirming. The system records one balanced **Merge** ledger event: the source decreases and the
destination increases, but ERPNext Warehouse stock does not change. A full transfer leaves the
source tag Empty.

This active-tag transfer is intentionally strict. Both tags must have the same Item, Batch, Stock
UOM, Company, Warehouse, quality state, current operation, and movement state. Both must be quality
released, unreserved, outside open manifests and delivery allocations, and unloaded from reusable
containers. Serial-controlled tags require an exact-serial workflow. The destination's original
activation quantity remains immutable audit history; its live `Current Qty` reflects the combined
physical balance. Use **Split / Repack** instead when the destination tag is new and unused.

### Onsite retagging from the Logistics panel

For warehouse staff and drivers working from a phone or tablet, assign **Stock Retagging** under
**CFG Kanban Operator Profile → Responsibilities** and ensure the profile can start work. ERPNext
roles alone do not expose these floor actions. A Supervisor with **View All Responsibilities** can
also use them. Do not assign this responsibility to every operator: it authorizes physical tagged
quantity redistribution.

In **Kanban Logistics**, identify the operator and scan the source Stock Tag in normal lookup mode.
The tag status card shows a **Stock Retagging** block only for an authorized operator:

- **Split to New Main Tag** moves a stated quantity to a different unused main Stock Tag. Use this
  when one basket/bin is physically divided and the second basket uses an independent printed tag.
- **Split to Detachable Child** is shown for a main Stock Tag. It moves a stated quantity to one
  unused preprinted child from the same Tag Family, for example `STK1000` to `STK1000-1`. Scan the
  main tag first, select this action, enter the quantity, and then scan the detachable child. The
  child becomes an active Stock Tag with the same Item, Batch, Company, Warehouse, UOM, quality,
  cycle, and operation context. The main tag remains its genealogy parent.
- **Move to Active Tag** moves a stated quantity into another already-active matching Stock Tag.
  Use this when consolidating or moving loose quantity between two tagged bins.

Enter the physical quantity and reason, scan the destination with the camera or scanner field, then
confirm the separate physical-check acknowledgement. Both operations write one balanced immutable
Handling Unit ledger event and record the employee/operator session. They do not create an ERPNext
Stock Entry because Company and ERP warehouse do not change. If the physical bins are configured as
different ERPNext Warehouses, use the tagged Material Transfer workflow instead.

The Logistics panel rejects retagging when the source is reserved, loaded in a reusable container,
on an open Manifest or customer allocation, quarantined, serial-controlled, or otherwise in an
incompatible process state. A detachable child must be unused and belong to the scanned main tag's
Tag Family; another family's child and an already activated child are rejected. Serial-controlled
stock continues to use **Split Exact Serials to Child Tag** on the Handling Unit form so the exact
ERPNext Serial Numbers are preserved. Active-to-active transfer additionally requires matching
Item, Batch, UOM, Company, Warehouse, quality state, operation, and movement state.

In this first receiving slice, **Required Physical Tag** makes the missing tagged balance visible
but does not block native Purchase Receipt submission. Do not interpret it as an accounting hold.
A later controlled pending-tag workflow will add enforcement without affecting ERP-only Items.

### Production input, transfer, consumption, and output tags

The Stock Entry form exposes **CFG Kanban → Production Material Trace** after a supported Stock Entry
is saved. Supported exact Purpose values are `Manufacture`, `Repack`, `Material Transfer`,
`Material Transfer for Manufacture`, and `Material Consumption for Manufacture`.

For a Draft Stock Entry:

1. Open **Production Material Trace**. The summary lists every applicable source and target row,
   including rows configured as No Physical Tag.
2. Under **Allocate Tagged Material Input**, scan an active Handling Unit. In the floor Operator
   panel the scan automatically selects the remaining ERP input row whose Item, Company, source
   Warehouse, Stock UOM and Batch match the physical tag. Desk users may still select a row
   explicitly. The quantity is reserved against the Draft entry but ERP stock does not move.
3. Under **Stage Production Output Identity**, select a tag-enabled finished/repacked target
   row, scan either an unused main tag or an empty permanent **Production Output Container**, then
   enter its Stock UOM quantity and Handling Unit Type. The identity
   remains pending; no output stock tag is created while the entry is Draft. When the output is
   divided between several containers, enable **Allow ERP Quantity Across Multiple Tags** in the
   Item/Company Material Trace Policy, then repeat this step with a different unused main tag and
   the quantity physically placed in each container. The combined staged quantity cannot exceed
   the ERP output row quantity.
4. Use **Cancel** beside a staged line to release its reservation or discard the pending output tag
   before submission.
5. If the complete ERP draft will be discarded, select **Discard Entire Draft Trace**, enter the
   reason, and only then delete the Draft Stock Entry. This releases all tag reservations and keeps
   the Material Trace as Abandoned audit history without retaining a link that blocks ERP deletion.
6. Submit the Stock Entry through ERPNext or use **Submit ERP Entry** in the scanned Card's
   Production Material Trace section when the operator has the required action permission. Only
   then does the trace become Confirmed. For a Batch-controlled finished Item, the tags may be
   staged while the Draft output Batch is blank. ERPNext creates or assigns the Batch during the
   single Manufacture submission, and CFG Kanban copies that exact submitted Batch to every staged
   output identity before activating it. On ERPNext v15, CFG Kanban resolves the authoritative Batch
   from the saved Stock Entry Detail, its Serial and Batch Bundle, or the exact submitted Stock
   Ledger Entry row; it never guesses from the latest Batch. **Exact Output Serial Numbers** is only
   for ERP Serial Nos;
   never enter a Batch number in that field. Consumption
   reduces input-tag balance; Material Transfer for Manufacture updates the tag's Warehouse; and
   Manufacture/Repack activates output tags from the ERP-confirmed output. For a permanent output
   container, CFG Kanban creates a separate internal content identity for that exact Item, Batch,
   quantity, Work Order, and Stock Entry, and loads it behind the container's permanent QR.

#### Permanent Production Output Container

Use this when the same physical container or tray is reused from one production run to the next and
must also carry the semi-finished Item into the next production process:

1. Create **CFG Kanban Handling Unit** with **Tag Kind = Reusable Container** and **Reusable
   Container Role = Production Output Container**. Enter its permanent scan code, physical
   reference, Inventory Company, and current output Warehouse. Do not assign an Item or opening
   quantity to the container itself.
2. Print one of the Handling Unit / bin-slot formats and attach that permanent QR or barcode to the
   container. The printed identity is reused; it is not replaced for each Batch.
3. In the Draft Manufacture entry, scan a quantity command such as `CFG:QTY:GOOD:+50`, then scan the
   empty permanent container. Repeat with another empty production container when the ERP output is
   divided across several containers. Submit the Manufacture entry once.
4. ERPNext remains the stock and Batch authority. On submission, CFG Kanban creates a hidden,
   immutable fill identity for each scanned container and copies the submitted Item, Batch,
   quantity, Work Order, Warehouse, and Stock Entry origin into that fill. Container Content History
   records when that fill entered and left the permanent container.
5. At the next production process, scan the same permanent container as the material input. CFG
   Kanban resolves its one current fill and reserves/consumes that exact Item and Batch. A full
   consumption closes the fill episode and makes the permanent container empty and reusable. A
   partial consumption leaves the balance in the same container.

For a batch-controlled, non-serialized input, the permanent-container scan may bind its exact
manufactured Batch to a blank Draft Stock Entry input row. It never replaces an existing ERPNext
Batch or Serial and Batch Bundle. A genuine mismatch now reports the scanned and expected
Warehouse, stock UOM, and Batch separately; correct the ERP row or the physical-location record
rather than bypassing that rejection.

The system rejects a Production Output Container that is already filled, belongs to a different
Company or Warehouse, is on an open Manifest/delivery, is on Hold, or contains inconsistent content.
A normal Logistics Container and a Standard Quantity WIP Bin cannot substitute for this role. Never
reuse a Main Stock Tag for a new Batch: only the permanent container QR is reused; every fill remains
a separate auditable identity. Cancelling an untouched Manufacture entry voids its fill and empties
the container. Cancelling downstream consumption restores the fill only when the permanent container
has not been reused for later output.

For WIP-transfer-enabled manufacturing, scan the input tag on the Material Transfer for Manufacture
entry, then scan the same tag again from its WIP source Warehouse on the later Manufacture or
Material Consumption entry. For skip-transfer production, allocate the tag directly on the
Manufacture/Material Consumption entry.

An explicit **Required Physical Tag** production policy blocks Stock Entry submission until the
corresponding ERP row quantity is fully covered. Optional policies permit partial tagged quantities.
No Physical Tag rows never require allocation and continue as normal ERP stock. One trace may have
many input and output tags, so several raw-material containers can produce several semi-finished or
finished containers.

ERPNext v15 direct Batch values and single-Batch Serial and Batch Bundles are resolved. If one ERP
row contains multiple Batches, split it into a row/bundle per Batch before physical tagging. One
Handling Unit cannot represent several lots.

When a submitted Stock Entry is cancelled, the app reverses untouched tagged input/output balances
and marks produced tags Void. Cancellation is blocked if a produced tag has already moved, split,
reduced, or been reserved; resolve downstream activity first rather than deleting trace history.

The same Draft trace is available from the floor Operator panel without giving the operator general
Stock Entry access:

1. Create and save the correct supported Stock Entry against the effective Work Order. Do not
   submit it yet.
2. On `/app/kanban-operator`, identify the operator and scan the production Kanban Card.
   Scanner-initiated material preparation always creates a Draft Stock Entry first—even when the
   Master normally auto-submits—so physical tags can be captured before ERP stock changes.
3. Scan the printed `CFG:CMD:SCAN_MATERIALS` command. If several Draft entries are eligible, scan
   `CFG:SELECT:1` through `CFG:SELECT:10` for the numbered entry, then scan
   `CFG:CMD:CONFIRM`. The matching trace dialog opens without mouse or touch input.
4. For an input row, scan the Handling Unit with a fixed scanner or **Camera Scan Input Tag**. The
   tag selects the matching ERP input row automatically. Leave
   **Stock Quantity (0 = automatic)** at zero to allocate the available tag quantity up to the ERP
   row balance, or enter a smaller explicit quantity for a permitted direct-consumption allocation.
   Material Transfer for Manufacture still requires the complete physical Handling Unit.
5. For an output row, scan an unused preprinted main tag or an empty permanent Production Output
   Container, confirm quantity and Handling Unit Type,
   and select **Stage Output Tag**. Output quantity cannot be inferred when several physical
   containers may divide one ERP row. For scanner-only staging, first scan a routine Good command
   such as `CFG:QTY:GOOD:+50`; inside Production Material Trace this sets the quantity for one
   output identity rather than reporting Job Card progress. Then scan the unused output tag or
   empty permanent output container to stage it.
   The same armed quantity remains available for the next container, while the remaining ERP row
   balance continues to prevent over-staging.
6. Scan `CFG:CMD:SUBMIT_MATERIALS` to submit the single eligible entry. When several entries are
   eligible, scan its numbered Select label and then Confirm. Submission remains governed by the
   operator's Material Transfer or Production Receipt permission and ERPNext validations.

The server accepts this route only when the Stock Entry Company and Work Order match the scanned
Card's active Cycle. Operator authorization, allowed Operation, allowed Workstation, and session
expiry are enforced on every write. A submitted trace is view-only in the floor panel.

### Same-company tagged Warehouse transfer

Use this workflow to move tagged stock between two Warehouses belonging to the same Company without
using an intercompany Movement Manifest:

1. Create and save an ERPNext Stock Entry with Purpose exactly **Material Transfer**. Select the
   Company and complete each row's source Warehouse, destination Warehouse, Item, Batch where
   applicable, Stock UOM, and quantity. Leave it Draft.
2. Assign the operator the Kanban Responsibility **Internal Warehouse Transfer** in **CFG Kanban
   Operator Profile → Responsible Roles**. A Supervisor with **View All Service Tasks** can also
   access this assistant.
3. Open `/app/kanban-logistics`, identify the operator, and find the Draft under **Manual Material
   Transfer Fallback**. Submitted manual entries are in the collapsed **Recently Submitted Manual
   Transfers** list (latest 10), rather than the Draft work queue.
4. Select the entry and choose the matching ERP transfer row. Scan the active Handling Unit with the
   fixed scanner or **Scan Tag with Camera**. Quantity zero means the complete physical tag.
5. Repeat for all tagged rows. Rows whose policy is **No Physical Tag** require no Kanban scan.
6. A Stock/Manufacturing user reviews and submits the ERPNext Stock Entry. Submission changes the
   authoritative ERP stock location and confirms the Material Trace; the Handling Unit then shows
   the destination Warehouse.

One tag cannot be split across two Warehouses. If only part of the physical container moves,
activate a detachable child tag for that physical portion before allocation. The logistics operator
cannot submit the Stock Entry. Removing a Draft trace line releases its reservation. Cancelling a
submitted untouched transfer reverses the tag location; later movement or reservations block unsafe
reversal.

The fallback list excludes Stock Entries linked through `cfg_movement_manifest`, and other entries
with `cfg_kanban_controlled` enabled. Their owning Kanban workflow manages the movement. Transfer
Manifests appear under **Open Movement Manifests** or the collapsed **Recently Completed** list
(latest 10). Older audit records remain available in **CFG Kanban Movement Manifest** and ERPNext
**Stock Entry**; a display list is not the complete transaction history.

**Submitted** is ERPNext's `Stock Entry.docstatus = 1`. **Tag Trace: Draft / Confirmed / ...** is the
separate manual `CFG Kanban Material Trace.status`. **No manual tag trace** only means this manual
trace record does not exist; it is not an ERP posting status or proof that stock is missing. A
Manifest-controlled transfer can be fully submitted and received without creating a second manual
Material Trace. Do not repeat a transfer because the earlier panel showed **Not Started** beside
**Submitted**. Inspect its actual Stock Entry, Movement Manifest and tag movement evidence if the
saved states disagree. This display correction does not repair or repost any transaction.

### Scan-any-tag Material Genealogy Explorer

Open **CFG Kanban → Material Genealogy Explorer** or `/app/material-genealogy`. Personal native
**CFG Kanban Stock User** or **CFG Driver Route Operator** needs approved source Read and explicit
Company User Permissions. HR Manager alone does not qualify. Existing native managers retain
their authorized scope. A login carrying **Kanban Terminal**
always needs an active Employee session, a current Company-scoped qualifying mirror and that
Company bridge's **Allow Material Genealogy**. Native terminal roles never replace Employee scope.
See [Full Genealogy setup and permission matrix](FULL_MATERIAL_GENEALOGY.md).

1. Scan an authorized Stock Tag, internal HUT ID or UUID; camera scanning is available. The root is
   checked before returning a small Current Overview. No full graph/history is fetched on this scan.
2. Review live content-tag quantity, Item/Batch/UOM, expiry, Company/location and origin. Containers
   use current Loaded members, not their own zero or the original loaded amount. Missing/hidden
   facts say **Unavailable**. Pending ERP output is separate and never added to posted quantities.
3. Review up to five latest permitted quantity/movement activities. Current contents page ten at a
   time. WIP/hopper/resource balances use different controlled records; G1 marks these unavailable
   instead of inferring an empty container from zero. It adds no WIP source permission.
4. Choose **History / Evidence Pages** for additional evidence. Only the selected section's 20-row
   page loads, defaulting to the last seven site calendar dates. **All dates** or an exact recorded
   document reference can find older history. Item/WO/Job Card/movement filters appear where the
   source actually records those fields. Use fill episodes and trace/Run Inspect to narrow scope.
5. **Print Current Overview** or **Print Current History Page** rebuilds that bounded selection under
   current authorization. Native references require target-document Read; terminals remain within
   the read-only Explorer. Successful background revalidation preserves page and scroll. Actual
   session expiry/revocation or stale facts that cannot be revalidated clear them with a reason.
   See [G2 scanner and setup guide](GENEALOGY_G2_PAGED_HISTORY.md) for the complete flow.

The investigation never reserves, moves, consumes, posts or modifies stock. `CFG:CMD:GENEALOGY`
opens it from field/production scanners. `GENEALOGY_DETAILS` / `GENEALOGY_HISTORY` opens paged History and
`GENEALOGY_OVERVIEW` returns. `GENEALOGY_TAGS` / `GENEALOGY_SECTIONS`, numbered Select 1–10,
`GENEALOGY_NEXT` / `GENEALOGY_PREVIOUS`, `GENEALOGY_REFRESH` and `GENEALOGY_PRINT` use the selected
view (each suffix prefixed `CFG:CMD:`). SCROLL_UP/DOWN/TOP/BOTTOM, Enter/Tab, camera, Cancel and
Back to Logistics remain available. The scanner stays visible while reading. Scope and active-source
access are checked every ten seconds; the current page is freshly revalidated at sixty seconds.
Success preserves page and scroll. Revoked/expired access or stale facts that cannot be revalidated
clear protected results with a reason and keep a scan/retry shell. Polling does not extend Employee
inactivity expiry or remove the operator credential.
See [G2 guide](GENEALOGY_G2_PAGED_HISTORY.md) and [native/dev acceptance](TEST_GENEALOGY_G2_PAGED_HISTORY.md).


### Reusable containers with one or many Stock Tags

Use **Tag Kind** (`tag_kind`) = **Reusable Container** for a permanent tote, basket, cage, or box
identity. It is not an Item balance. Each Item or Batch inside remains represented by its own Main
or Child Stock Tag and remains backed by ERPNext stock.

1. Create and save the reusable-container Handling Unit. Enable **Allow Mixed Item / Batch Content**
   (`allow_mixed_content`) only when the physical container may hold different Items or Batches.
2. Give the operator **Container Loading** responsibility, or use a Supervisor/manager account.
3. Open **CFG Kanban → Logistics Operator Panel** and identify the operator.
4. Keep the scanner in normal **Tag lookup ready** mode and scan the reusable-container code.
5. Select **Manage Contents**. Scan a complete active Stock Tag and select **Load Tag**. A fixed
   scanner may submit with Enter; a phone or tablet can select **Scan Stock Tag with Camera**.
6. Repeat for every complete Stock Tag physically placed in the container.
7. Before physically removing a Stock Tag, select **Unload**, enter the reason, and then remove it.

The first content tag assigns a blank container's **Inventory Company** and **Current Warehouse**.
Every later content tag must match them. When mixed content is disabled, it must also match the Item
and Batch already inside. Loading/unloading does not create Stock Entry quantity: it records a
physical membership episode. The scanned container card and the Handling Unit form dashboard show
the **computed live quantity, Item, and Batch of the loaded Stock Tags**, grouped when necessary.
If several Batches are loaded, every distinct Batch is shown rather than assigning one misleading
Batch to the reusable-container identity. The
container's own **Current Qty** remains zero by design; copying the same quantity onto both the
container and its Stock Tags would double-count operational stock. A Stock Tag cannot be consumed,
transferred, dispatched, received,
replaced, or voided independently while loaded, and a nonempty container cannot be replaced or
voided. Managers can review **Container Content History** or **Reusable Container Episodes** in the
Material Genealogy Explorer.

### Reusable logistics quantity bins without disposable child tags

Use **Reusable Container Role** (`reusable_container_role`) = **Logistics Quantity Bin** for a
permanent lorry compartment, delivery basket, or controlled loose-stock bin whose printed QR should
temporarily identify a selected quantity. This differs from an ordinary **Logistics Container**:
the ordinary container groups complete visible Stock Tags, while a Logistics Quantity Bin receives
quantity directly from one source Stock Tag without printing or scanning a child tag.

1. Create a **CFG Kanban Handling Unit** with **Tag Kind = Reusable Container** and **Reusable
   Container Role = Logistics Quantity Bin**. Set its permanent scan code, Inventory Company,
   Current Warehouse, container/vehicle reference, and print its reusable label.
2. Give the operator **Container Loading** responsibility.
3. In **Kanban Logistics**, scan the permanent bin QR and select **Manage Contents**.
4. Scan the physical source Stock Tag, enter **Quantity to Load** and the loading reason, then select
   **Load Quantity**. No unused main tag or detachable child tag is requested.
5. The source tag balance decreases and the bin immediately displays its Item, Batch, UOM and live
   quantity. Additional loads are permitted only when Item, Batch and UOM match the existing fill.
6. To undo unused quantity before the bin enters a Manifest or Delivery Session, select **Return to
   Source**, enter the quantity and reason. The quantity returns only to its exact original Stock Tag.
7. To move the filled bin, open the correct Movement Manifest and scan the bin once. Dispatch and
   receipt continue through the normal ERP-confirmed Manifest workflow.

The reusable bin record itself still carries no Item balance. The system creates an unprinted,
immutable content identity behind the permanent QR and transfers quantity through the Handling Unit
ledger. This prevents double counting while preserving source genealogy, idempotency, Company,
Warehouse and Batch traceability. The internal `QBIN-FILL-...` code is audit evidence only; the
operator continues scanning the permanent bin QR. Serialized stock is excluded from this workflow
because it requires exact-serial allocation. A quantity bin cannot mix Item, Batch or UOM, cannot be
changed while reserved by a Manifest or Delivery Session, and must be emptied before it is reused
for a different Item or Batch.

#### Dispatch and receive a complete reusable container

When every Stock Tag currently inside the reusable container must travel together:

1. Create or open the correct Draft **Movement Manifest** in the Logistics Operator Panel.
2. Select **Start Dispatch Scanning** and scan the reusable-container code once.
3. The app expands the container into one Manifest line per contained Stock Tag. The container is
   physical grouping evidence only; ERPNext Delivery Note and Purchase Receipt rows continue to
   use each Stock Tag's Item, Batch, UOM, and quantity.
4. Review the expanded lines. Each line displays **Inside container** and the permanent container
   code. **Remove Container** removes the complete group from a Draft Manifest.
5. Select **Prepare and Reserve**, then confirm the dispatch. The container contents are locked
   against load/unload changes while the Manifest remains open.
6. At destination, open the same Manifest, select **Start Receipt Scanning**, and scan the
   reusable-container code once. This confirms every listed tag still physically inside it.
7. Confirm receipt. Only the submitted ERPNext Purchase Receipt changes destination stock and
   updates the container and every contained Stock Tag to the destination Company/Warehouse.

Preparation is rejected if a tag was added to or removed from the container after its dispatch
scan. Scanning an individual loaded Stock Tag for dispatch remains blocked: either dispatch the
complete container or unload the tag with an audited reason before handling it independently.

### Exact Serial Numbers inside a Stock Tag

When ERPNext Item **Has Serial No** is enabled, CFG Kanban requires exact serial membership for
tag activation through the supported receipt and production workflows:

1. Complete the ERPNext row's **Serial No** or **Serial and Batch Bundle** first.
2. In **Tag Received Material** or **Production Material Trace**, choose the ERP row and tag
   quantity.
3. The **Exact Serial Numbers** field fills automatically when this tag takes all remaining serials.
   For several tags, keep exactly the serials physically placed under the scanned tag, one per line.
4. The number of serials must equal the whole-number tag quantity, and every serial must belong to
   the selected ERP row, Item, and Batch.
5. ERP submission activates production-output membership. A received tag is associated immediately
   because its Purchase Receipt is already submitted.

The Handling Unit shows **Active Serial Count** (`serial_count`). Managers can use **Exact Serial
Membership**, **Handling Unit Serial History**, or the Genealogy Explorer. Production consumption
must use the complete serial-controlled tag; partial consumption is blocked. Warehouse transfers,
container membership, and intercompany movement preserve the serial association. Replacement
transfers it to the new tag. Consumption or voiding releases it, while ERP cancellation restores
the prior input association. Cancelling a Purchase Receipt automatically voids its untouched
received tags and releases their serial memberships. The cancellation is blocked when a tag has
already moved, split, been loaded, reserved, or consumed; reconcile that downstream activity
first. Generic detachable-child creation remains blocked for a serial-controlled parent. Use the
controlled workflow below.

#### Split exact serials to a detachable child tag

1. Open the active main **CFG Kanban Handling Unit**.
2. Select **Kanban Actions → Split Exact Serials to Child Tag**.
3. Scan one unused, preprinted detachable child code from the same Tag Family.
4. Scan or enter the exact ERPNext Serial Numbers physically moving to that child, one per line.
5. Enter the operational reason and select **Create Controlled Child Tag**.

The child quantity is derived from the number of selected serials; operators do not type a separate
quantity. The app moves the same quantity in the Handling Unit ledger and moves only those exact
serial memberships. ERPNext stock, Warehouse, Item, Batch, and Serial No ownership do not change.
The parent must be Active, unreserved, unloaded from reusable containers, and its quantity must
match its active serial count.

If the split was a mistake and the child has not had any later activity, open the child Handling
Unit and select **Kanban Actions → Merge Untouched Child Back to Parent**. Both tags must remain
unreserved, unloaded, and in the same Company and Warehouse. The serials and quantity return to the
parent, while the used child identity becomes **Empty** and is not reusable. Later movement,
reservation, container loading, consumption, or other quantity activity blocks this shortcut.

### Permanent Customer Site QR cards

Create one **CFG Kanban Customer Scan Point** for every customer delivery address that drivers must
identify independently. In **Permanent Customer Site Identity**, enter a globally unique **Printed
Customer Site Code** such as `CUSTSITE-CUST001-MAIN`; this exact readable value is the QR and Code
128 payload. Complete the Selling Company, Customer, Delivery Address, selling Price List, Delivery
Note policy, and proof policy, then save.

On the saved form, select **Print Customer Site QR**. The A6 landscape card prints the site name,
Customer, exact delivery address, Selling Company, route, proof policy, QR, readable site code, and
Code 128 barcode. Fix the card permanently at the correct receiving location. Do not print or use
the hidden **Internal UUID Alias** as the operational code.

To test it, open the **Logistics Operator Panel** in normal lookup mode and scan the printed card.
The panel must identify the exact Customer Site and display its Selling Company, Customer, address,
route, proof policy, and eligible Company-specific vehicle Warehouses before it offers **Start
Customer Delivery**. Never allocate stock if the displayed Customer or address differs from the
physical site.

## 12. Scanner-first floor operation

The Kanban Operator page supports both a fixed USB/Bluetooth keyboard-wedge scanner and the device
camera. For a fixed floor terminal:

1. Configure the barcode scanner to append **Enter** after every scan.
2. Open `/app/kanban-operator` in browser full-screen or kiosk mode. This prevents accidental focus
   on the browser address bar, which a web page cannot control.
3. Scan the operator credential directly. The page automatically keeps its scanner input ready.
4. Scan a Kanban card. The previous scanned value is cleared automatically, so the next card can be
   scanned without touching the screen.
5. Watch the green/orange **Scanner ready** banner before scanning.

The scanner-status and active-operator identity stay pinned at the top while the page scrolls. The
scanned production card is presented as **Active Work**, including its Cycle, effective Work Order,
process tasks, operation results, and Job Card execution lanes. General camera and panel-navigation
controls follow the Active Work area so the current production context remains visually dominant.

The same actions can be performed with function keys or printed command QR/Code 128 labels:

| Key | Command payload | Result |
|---|---|---|
| F1 | `CFG:CMD:HELP` | Show the scanner guide |
| F2 | `CFG:CMD:SWITCH_OPERATOR` | Arm the next scan as an operator credential |
| F3 | `CFG:CMD:NEXT_CARD` | Clear the current card and wait for the next one |
| F4 | `CFG:CMD:CAMERA_CARD` | Open the camera scanner |
| F8 | `CFG:CMD:END_SESSION` | Ask for confirmation, then end the operator session |

Operational command labels have no function-key equivalent:

- `CFG:CMD:ACTIVATE` consumes/triggers the open Available Card. A Process or Station Card opens its
  controlled Work Order/Job Card allocation before activation.
- `CFG:CMD:START` starts the operation when exactly one execution lane is Ready.
- `CFG:CMD:REPORT_PROGRESS` opens progress entry when exactly one execution lane is eligible.
- `CFG:CMD:GO_TO_CURRENT_WORK` follows the same workflow-aware priority as the on-screen button and
  scrolls the open Card to the next actionable task, exact material/Stock Entry row, Start, Report
  Progress, completion, receipt, or closure stage while keeping the fixed scanner armed. A Work
  Order warning is not selected while an operator floor action is available.
- `CFG:CMD:CLOSE_CYCLE` opens the guarded final confirmation for exactly one eligible runtime
  Process/Station Cycle. It never closes immediately: scan `CFG:CMD:CONFIRM` to proceed or
  `CFG:CMD:CANCEL` to return. The server rechecks operator permission, full allocated quantity,
  Process Task gate, Work Order state, Job Card state, ERP-completed quantity, and incremental Loose
  WIP usage before closure. Full Qty still requires the allocation. Operator Complete permits a
  positive partial close and returns unfulfilled quantity to the Job Card queue.
- `CFG:CMD:PREPARE_MATERIALS` prepares a WIP transfer or selects an eligible completed Job Card
  whose Material Runs require Job Card-end settlement.
- `CFG:CMD:RECORD_WIP_BIN_USE` opens the eligible Job Card's Standard Quantity WIP Bin use dialog.
  If several Job Cards have Ready Standard bins, scan a numbered Select label and Confirm first;
  then scan each Ready bin. This records physical operation use but does not post ERP stock.
- `CFG:CMD:RECORD_LOOSE_WIP_USE` opens the eligible Job Card's cumulative Loose WIP use dialog. If
  several Job Cards are eligible, scan a numbered Select label and Confirm before scanning the bin,
  material choice, quantity, and Confirm.
- `CFG:CMD:PREPARE_LOOSE_WIP_CONSUMPTION` selects an eligible completed Job Card and opens its
  consolidated Loose WIP consumption confirmation. When several qualify, use numbered selection.
- `CFG:CMD:PREPARE_RECEIPT` prepares final manufacture receipt/direct consumption when ready.
- `CFG:CMD:SCAN_MATERIALS` opens the eligible Draft Stock Entry for raw-material tag scans.
- `CFG:CMD:SUBMIT_MATERIALS` submits the selected Draft production material entry.
- Where a scanner action has several safe candidates, the panel displays a numbered list. Scan
  `CFG:SELECT:1` through `CFG:SELECT:10` (or a plain number label while that selection dialog is
  open), then scan `CFG:CMD:CONFIRM`. A number scanned outside that dialog is never treated as a
  selection command.

Inside **Report Progress**, quantity labels can replace keypad entry. Examples:

- `CFG:QTY:GOOD:+1` adds one good unit.
- `CFG:QTY:GOOD:10` sets good quantity to 10.
- `CFG:QTY:REJECT:+1` adds one rejected unit, subject to operator permission.
- `CFG:CMD:CONFIRM` submits the progress form.
- `CFG:CMD:CANCEL` closes the progress form without submitting.

When printing the command sheet, enter the routine Good/Material Quantity values required by that
workstation, separated by commas—for example `1, 10, 50, 100`. The sheet is generated on demand, so
different operations may keep different laminated quantity sheets without changing the Kanban Card
or Master. A scanned absolute command such as `CFG:QTY:GOOD:100` sets the field to 100, while
`CFG:QTY:GOOD:+100` adds 100 to its current value. The same values also print absolute
`CFG:QTY:MATERIAL:<value>` labels that set a material quantity and
`CFG:QTY:MATERIAL:+<value>` labels that add to the currently armed material quantity. For example,
scan Material `+10`, `+10`, `+1`, then the physical tag/bin to arm an odd quantity of 21 without a
keypad.

**Plain number / +number QR labels:** In **Configure Command Labels**, set
**Number Input Values** independently of Good/Material quantities. For example,
`0, 1, 5, 10, 50, 100` produces selectable **Plain Numbers** (`100`) and **Add
Numbers** (`+5`). The raw QR has no CFG prefix. Up to 24 values, zero through
1,000,000 and six decimal places, are accepted. Blank omits them. Both value
lists, checked labels and custom titles are remembered by that terminal.

Inside **Start Operation Material Run → Scanner Input**, `100` sets **New Output
Boundary** to `100`; `+5` makes it `105`; another `20` replaces it with `20`.
**Scanner Input** clears after every scan. Repeatedly scan the same `+1` label
to add one each time: `100` → `+1` → `+1` → `+1` produces `103`. Enter and Tab
scanner suffixes are supported. If an older open panel accepts only one scan,
reload it after installing the repeat-scan correction; the QR labels are unchanged.
Blank addition starts at zero. Numeric padding and exact decimals are preserved;
addition to non-numeric text or an overlong result is refused. Raw numbers do not
edit Material Quantity: use the existing `CFG:QTY:MATERIAL:n` labels for that.
A numeric physical source ID is still resolved on the server before it can become
an unarmed boundary. Scan **CFG:CMD:MATERIAL_RUN_BOUNDARY** or touch **Scan Output
Boundary Next** to deliberately capture a conflicting numeric code. Multiple
operations still require prefixed `CFG:SELECT:n` choices. No-boundary operations
reject +boundary entry. Confirm alone saves the resolved value through the
existing authorized, idempotent run endpoint; uncertain confirmations freeze it.

These labels are reusable text; other pages keep their current meanings. The
pure Desk helper `window.CFGNumberInput.parse/apply` is available for explicit
future field integrations and installs no global input interception. Follow
[the complete guide and acceptance record](TEST_NUMBER_QR_MATERIAL_RUN.md).

If an error message is open, the operator may immediately scan the next card. The panel closes the
message and processes that scan. `CFG:CMD:DISMISS` closes the message without loading another card.
When a Yes/No confirmation is open, `CFG:CMD:CONFIRM` selects its primary Yes/Confirm action;
`CFG:CMD:CANCEL` or `CFG:CMD:DISMISS` closes it without approval. The same Confirm label continues
to submit the Report Progress dialog when that form is active. After the popup closing animation,
the panel repeatedly checks and restores the correct scanner focus. If another operational dialog
is still underneath the error, its scanner field is restored; otherwise the main card scanner is
restored. The operator does not need to touch the page before the next scan.

Production material confirmation dialogs always arm their own **Scanner Command** field, including
when the dialog was opened from an on-screen operation-card button. Scan `CFG:CMD:CONFIRM` to create
the transfer/consumption Draft or `CFG:CMD:CANCEL` to close it. Raw-material tags are intentionally not accepted
in that first confirmation dialog. After the Draft appears, scan `CFG:CMD:SCAN_MATERIALS`, then scan
the physical input tags, and finally scan `CFG:CMD:SUBMIT_MATERIALS`. A scanner-confirmed preparation
is held as Draft until this final submit command even if the Master normally auto-submits.

For hands-free material quantities, each confirmation row is numbered. Scan `CFG:SELECT:1` through
`CFG:SELECT:10` to select the Item row, then scan an absolute material quantity such as
`CFG:QTY:MATERIAL:5`. A `+` form such as `CFG:QTY:MATERIAL:+1` adds to the currently selected row.
The printable scanner command sheet includes Material Quantity labels using the same configurable
quantity values as the routine Good Quantity labels.

Open **Scanner Help → Print Command Labels** to build a paper-saving command sheet. The catalogue
groups every registered hard-coded command and quantity label and provides one checkbox per label.
**Print Selected** generates only the checked labels, while **Print All** generates the complete
current catalogue for the configured quantity values. The browser terminal remembers its most
recent selection. An optional custom or translated title may be entered beside any command. That
custom title prints prominently, while the original standard command name and exact QR payload
remain on the label for support and audit. Custom text never changes the action executed by the QR.

The **Production Material Trace** window has a dedicated **Scanner Ready — Scan Material Tag or
Command** field. Operators do not select an ERP row manually: each physical input tag is matched to
the correct Item, Warehouse, UOM, Batch, and remaining Stock Entry row and allocated immediately.
When all tagged inputs are complete, the same field advances to unused output-tag staging where an
output row exists. Scans captured before browser focus reaches this field are routed back into this
window instead of being interpreted as a new Kanban card. Rows marked **No Physical Tag** require no
scan and remain controlled by the ERPNext Stock Entry.

When controlled WIP rows are present, the same Scanner Ready field performs typed routing before
allocation. It distinguishes ordinary Stock Tags, Standard Quantity WIP Bins, Loose Multi-Item WIP
Bins, and unsupported reusable-container roles. A material quantity may be scanned before the
physical identity; CFG Kanban holds it until the source tag or bin identifies the correct row.
Loose WIP requires that quantity. Standard WIP takes its normal quantity from the scanned bin's
Item-specific capacity; a scanned quantity on Standard WIP remains a controlled supervisor partial
exception. An ambiguous physical match is held until `CFG:SELECT:n`, never assigned by the visually
selected default row.

The scanner determines the active stage from the Stock Entry's pending input/output rows, not from
the visual position of fields in the popup. If a scanned Handling Unit belongs to an Item outside
the remaining input list, the system identifies that Item and rejects it without allocating or
staging the tag. If the Item is expected but its Warehouse, UOM, Batch, or remaining quantity does
not match, the message identifies those conditions separately.

The camera scanner remains available over HTTPS. Offline queue and device enrollment are not yet
implemented.

The Production Operator scanner also recognises `CFG:PROCESS_TASK:<task>` and
`CFG:SAMPLE:<task>` identities. It loads the owning production card and opens the exact Process
Task action appropriate to its status. The Service Task scanner recognises permanent
`CFG:SERVICE:SCHEDULE:<schedule>` identities and resolves them to the current occurrence.
It also accepts **Location Cards → General Service Point**. Set the Card's **Location Reference**
to the exact **Location** used by its Service Tasks/Task Schedules, enable **Active**, and print
**Print Kanban → Print General Service Location Card**. Identify the operator, then scan that Card
with the camera or keyboard scanner. It opens existing tasks at that location, scoped to the Card
Company when set and to the operator's Workstations. Tasks outside the operator's responsibility
or assignment appear under **Scanned Tasks — View Only**; scanning does not grant action or private
evidence access. **Task Cards** similarly scope to one Task Schedule and **Asset Cards** to one
Asset. The scan context survives Refresh and live updates; **Show All** restores the matching
responsibility queue. No matching tasks gives an empty-view message, not an operator-credential
error. These Cards do not generate or start tasks. A Task Schedule Service Point QR can show an
existing occurrence for reference; due-occurrence generation additionally requires the matching
responsibility and Start authority.

The server scan APIs support stable event tokens for retry/idempotency. Custom scanner clients
must retain the same event token when retrying the same physical scan.

### High-frequency Operation Material Runs

For **Skip WIP Transfer**, match the exact released WO/Job Card Item and operation source, not the Master's general warehouse or just the workstation scanning location. The component's Source Warehouse, Material Run Scan Warehouse and tag inventory warehouse must agree. Unknown Items, ambiguous scopes and conflicting warehouses are blocked before a draw or progress use. To use another warehouse, record its actual ERP transfer and tag genealogy and configure the next WO's component source before release; do not edit a released WO to hide earlier use. For historical used draws, see [controlled source recovery](SKIP_WIP_MATERIAL_SOURCE_RECOVERY.md).

Use Material Runs only for an operation where small repeated floor batches need their own output
boundary and later raw-material Batch/serial evidence. In **CFG Kanban Master → Operation
Profiles**, set **Output Reporting Mode = Incremental**, then choose **Material Run Control =
Optional** for an advisory pilot or **Required Before Progress** after the source-draw acceptance
test passes. Leave it **Disabled** for straightforward operations.

For each material that must be declared at the micro-cycle boundary, use **CFG Kanban Master → BOM
Component Material Flow**:

- **Material Run Tracking** (`material_run_tracking_mode`) = `Source Tag Quantity`;
- **Material Run Scan Warehouse** (`material_run_scan_warehouse`) = the released ERP component Source Warehouse where
  the source tag is scanned;
- **WIP Presentation** (`wip_presentation_method`) = `Standard ERP / Tag Flow`.

The Master must use **Production Material Mode = Skip WIP Transfer**. **At Job Card End** works
with either ERPNext material-control scope: when native Job Card material rows exist, CFG Kanban validates that exact scope. With an empty
Skip-WIP Job Card material table or Work Order material control, it resolves the released WO
component by Item and operation. Used Material Draws remain the exact actual-use evidence and
the Job Card remains the Kanban audit owner.

The server calculates read-only **Material Qty per Output Unit**
(`material_run_qty_per_output`) from BOM component quantity divided by BOM output quantity. Keep
unrelated components at **No Run Tracking**. Reusable WIP-bin rows and ERPNext serial-controlled
Items remain on their dedicated evidence paths. The rule is snapshotted only when a new Process
Execution is released; an execution already open before deployment or before the Master change
keeps its original empty/older snapshot. Complete or safely cancel it and release a new execution
for the new rule.

After the operation is started, scan `CFG:CMD:START_MATERIAL_RUN`. When several enabled lanes are
active, scan `CFG:SELECT:n`. If the Operation Profile requires a boundary, scan the first output
serial or other printed production boundary. For each tracked component, scan an absolute or
additive `CFG:QTY:MATERIAL:n` command and then its physical source Stock Tag. The dialog shows the
resolved Item, UOM, Warehouse, visible tag and quantity. Scan `CFG:CMD:CONFIRM`. The open Material
Run is shown on the execution lane. A second start request returns the existing open run instead of
creating overlapping evidence. Cancel exits the dialog without creating a run, and scanner focus
returns to the main panel. The next progress report consumes `processed quantity × material quantity
per output unit`, links and closes the run. With **Allow Unused Material Carry-forward** enabled,
the balance is offered to the next run. With it disabled, the current run needs the exact required
amount. Before progress, `CFG:CMD:CANCEL_MATERIAL_RUN` cancels the run and its staged reservations
while preserving audit rows.

A Material Draw begins as an operational reservation, not stock posting. It does not reduce
ERPNext stock or the Handling Unit ledger when the Material Run is recorded. Settlement depends on
the immutable Operation Profile snapshot:

- **At Job Card End** exposes **Settle Material Runs** after progress has used a Draw and the native
  Job Card is completed/submitted. CFG Kanban creates one Draft `Material Consumption for
  Manufacture` for that Job Card and automatically adopts the original source-tag scans into its
  Production Material Trace. The action is shown prominently in Production Material Control and
  is also available by scanning `CFG:CMD:PREPARE_MATERIALS`. If it is unavailable, the panel now
  identifies either the unsubmitted ERP Job Card or the active Operator Profile's missing **Start**
  permission instead of showing a generic dead-end message.
- **At Work Order Manufacture Receipt** keeps the used Draws until the final `Manufacture` entry.
  Preparing that receipt automatically adopts the original scans. If the Master normally
  auto-submits Manufacture, it pauses at Draft so the complete input/output trace can be reviewed
  and submitted safely.
- Ordinary Skip-WIP materials with **No Run Tracking** remain on the native final Manufacture row.
  Scan them there only when their physical-tag policy requires it. Do not rescan a quantity already
  shown as an adopted Material Run trace line.
- When tracked source tags carry different Batches, CFG Kanban splits the native input row into the
  exact Batch quantities before adopting the scans. ERPNext remains the Batch and stock authority.

Submission changes ERPNext stock and the Handling Unit ledger and moves the linked Draw to **Bound
to ERP**. Cancelling or abandoning a Draft trace restores the Draw reservation for controlled
recovery; an authorized supervisor must then delete the unposted Draft Stock Entry before creating
a replacement. A Cycle cannot close while a production Draft or used-but-unsettled Draw remains. Exact
serial membership remains a later package; Material Run tracking is therefore rejected for
ERPNext serial-controlled Items. See `docs/OPERATION_MATERIAL_RUNS.md`,
`docs/TEST_OPERATION_MATERIAL_RUN_DRAWS.md`, and
`docs/TEST_OPERATION_MATERIAL_RUN_SETTLEMENT.md`.

### Optional operation hoppers and reservation release

Normal **Digital Quantity Handoff** remains quantity-only: keep **Operation Hopper Mode = None**
when there is no holding place. For a real hopper between operations in the same Work Order,
select **Fill Hopper** for the source operation and **Consume Hopper** for its destination, using
the same **Hopper Warehouse**, Incremental output and Required Before Progress Material Runs.
The source uses Digital Quantity Handoff; the destination depends on it with Minimum Qty Available.

Use a reusable Handling Unit, type **Hopper**, role **Production Output Container**. In
**Start Material Run**, scan the boundary, hopper, then component quantities/source tags and
Confirm. Start physical work only after preparation. Source progress loads Good Qty; destination
progress consumes Processed Qty. The screen and Handling Unit show loaded, reserved and available
operation WIP in the finished Item stock UOM. This is an intermediate Work Order handoff, without
an intermediate ERP Manufacture entry or a second consumption of the BOM raw material.

Close Operation Cycle releases unused **component** reservations and records **Unused Qty
Released**. Used components remain Consumed Pending ERP until settlement. Closing just a Material
Run retains component carry-forward inside the execution. Main-card closure provides a final
cleanup, while remaining physical hopper WIP blocks final closure. Old empty hopper records are
not automatically reconstructed. See `docs/TEST_OPERATION_HOPPERS_AND_RELEASE.md` and
`docs/SIMPLE_TWO_HOPPER_ONE_WORK_ORDER_SETUP.md` for configuration and pilot acceptance.

### PPHU trace boundaries

PPHU traceability uses the same fixed Production Operator scanner and operator session. Scan the
active production Card first, then use one of these printable commands:

- `CFG:CMD:PPHU_OUTPUT_SERIAL` records the initial output serial context;
- `CFG:CMD:PPHU_HOPPER_CHANGE` records an active Handling Unit configured as **Hopper**;
- `CFG:CMD:PPHU_BATCH_CHANGE` records an active released Stock Tag carrying the new Item and Batch.

If several operation lanes are active, scan `CFG:SELECT:1` through `CFG:SELECT:10` to select the
exact Operation/Job Card. For Hopper or material change, scan the physical identity next. Then scan
the first output serial affected by the change and scan `CFG:CMD:CONFIRM`. `CFG:CMD:CANCEL` exits
without recording. The scanner field remains armed throughout the dialog and is restored after an
error or cancellation.

These commands create immutable PPHU production evidence only. They do not post ERP stock, release
QC material, submit a Work Order/Job Card, or control a machine. The consolidated architecture,
warehouse-local FEFO rule, proportional partial-release formula, and future PLC/SCADA boundary are
defined in `docs/PPHU_HANDOVER_SPEC.md`.

### Production scanner-first development standard

Every new or adjusted Production Kanban floor action must include its scanner path in the same
development package. This includes a stable printable `CFG:CMD:*` label, global command dispatch,
context and authorization validation, numbered ambiguity resolution, scanner-operable dialog inputs,
Confirm/Cancel handling, focus restoration, Scanner Help, documentation, and automated contract
coverage. A production action that exists only as a screen button is incomplete. The complete
engineering and acceptance checklist is in `docs/PRODUCTION_SCANNER_FIRST_STANDARD.md`.

## 13. Production dashboard and dispatch sequence

The **Kanban Floor** page reads a saved **CFG Kanban Dashboard Profile**. A profile does not create
production; it controls which live executions are displayed and whether the screen is read-only,
operator-oriented, or supervisor-controlled.

Key exact fields are **Profile Name** (`profile_name`), **View Type** (`view_type`), **Access Mode**
(`access_mode`), optional Company/Production Line/Warehouse/Customer/Item Group filters,
**Selected Workstations** (`workstations`), **Queue Depth per Workstation** (`queue_depth`),
**Refresh Interval (seconds)** (`refresh_interval_seconds`), **Screen Columns** (`column_count`),
and the statistics/completed/alerts switches.

For supervisor sequence control, use **View Type = Supervisor Sequence Control** and **Access Mode =
Supervisor**. A Manufacturing Manager/System Manager can then:

- reorder work that is still queued and not started;
- mark queued work as expedited;
- pause the currently In Progress Job Card and give way to a Ready execution on the same Workstation;
- resume a paused execution when no competing execution is active.

Every change requires a reason and creates immutable Sequence Change/Event audit. Interruption is
also governed by the operation's **Interruption Policy**. `Compatible Items Only` additionally
requires matching Setup Family and Cleaning Class. The dashboard never rewrites Work Order planned
dates or ERPNext manufacturing history merely to change visual order.

## 14. Understanding system records

| Record | What it means | Normally edited by users? |
|---|---|---|
| CFG Kanban Master | Controlled definition of one replenishment or MTO loop | Managers only |
| CFG Kanban Card | Reusable physical/digital trigger identity | Managers create; operators scan |
| CFG Kanban Demand | Sales Order evaluation and approval record | Managers approve |
| CFG Kanban Signal | Validated request to initiate replenishment | Managers approve |
| CFG Kanban Cycle | One production/replenishment instance | Mostly system-controlled |
| CFG ERP Command | Audited instruction sent to ERPNext | Read-only investigation |
| Process Execution | Kanban view of one Job Card operation | Operated through console |
| Operation Progress | Immutable incremental operator report | Created, not edited |
| WIP Ledger | Quantity releases and handoffs | System-created |
| Event | Audit timeline entry | System-created |
| Exception | Something needing review | Managers acknowledge/resolve |
| Handling Unit | Identity of a pallet/container within a Cycle | Created and scanned operationally |

Additional records:

| Record | What it means | Creation/maintenance rule |
|---|---|---|
| CFG Kanban Operation Summary | Aggregate of one operation across one or more Job Card lanes | System-created/recalculated |
| CFG Kanban Runtime Allocation | One Process/Station card allocation against one existing Job Card | Operator confirmation creates it |
| CFG Kanban Process Task | Production-cycle prerequisite/control/QC task | Generated from Master when Cycle is created |
| CFG Kanban Task Schedule | Reusable definition for independent service work | Supervisor setup |
| CFG Kanban Task | One service occurrence | Scheduler, service-point resolution, or authorised request |
| CFG Kanban Media | Private S3 object registry and audit metadata | Upload workflow; not a normal attachment |
| CFG Kanban Dispatch Queue | Current workstation sequence entry | System-maintained from executions |
| CFG Kanban Sequence Change | Immutable supervisor sequencing audit | System-created |
| CFG Kanban Operator Session | Employee identity on a shared terminal | QR/PIN login creates it |

## 15. State references

Reusable Card states:

```text
Available
→ Consumed
→ Signal Created
→ Replenishment Requested
→ Production Released
→ In Production
→ Produced
→ In Transit
→ Available
```

Blocked can be entered from operational states. Inactive is used for retired/replaced cards.
Runtime Process/Station closure drives Produced → Available. The physical replenishment flow does
the same automatically after ERPNext Work Order, Job Card, finished-goods receipt, and Process Task
evidence are complete. Scanning an older stuck physical Card retries this reconciliation. Do not
force these states manually.

Cycle states:

```text
New → Signalled → Released → In Production
→ Production Complete → Waiting FG Receipt → Completed
```

Hold, Blocked, and Cancelled represent exceptions or stopped work. Runtime Cycle completion is
implemented; final physical replenishment completion remains under development.

## 16. Troubleshooting

### “Card cannot move from … to …”

The requested action skipped a controlled state. Open the Card, Cycle, Signal, and Event Timeline
to identify the last successful step. Do not manually overwrite the state. For approval flow, the
expected pre-Work-Order sequence is Signal Created → Replenishment Requested → Production Released.

### No Sales Demand was created

Check:

- Sales Order is submitted.
- Sales Order Item warehouse matches the Master Destination Warehouse.
- Master is Active and Enable Sales Order Trigger is enabled.
- Item matches exactly.
- Customer/Territory/Production Line scope value matches the Sales Order.
- There is no equally ranked matching Master.
- For stock policy, a shortage actually exists.

### Demand is Blocked because no reorder level exists

For Stock Replenishment, add the matching warehouse under Item → Reorder, or intentionally select
Kanban Override and enter a positive Minimum Stock Override on the Master.

### Demand is Blocked because cards are unavailable

Review Cards for the Master. A card must be Active, Available, have no Active Cycle, and not be
reserved for another Demand. Do not create additional cards merely to clear an unexplained block;
first reconcile the physical cards and active production.

### MTO approval says the Item must have Batch enabled

Open the Item, enable Has Batch No, set Shelf Life in Days, and confirm the BOM. Re-evaluate and
approve only after the product's batch policy is correct.

### MTO Manufacture Stock Entry rejects the Batch

Open the related CFG Kanban Demand or Cycle and use its Planned Batch on the finished Item row. Raw
materials may use their own appropriate batches; the restriction described here is for the MTO
finished output Item.

### MTO output exceeds authorized maximum

Do not bypass the validation. Obtain a revised customer PO authorization and update/amend the
commercial document through the approved ERPNext process. The current released Demand does not
automatically recalculate after approval, so supervisor/technical review is required.

### Work Order was not created

Open the related CFG ERP Command:

- Pending — not yet executed.
- Running — execution began but did not complete.
- Failed — review Last Error and correct the ERPNext prerequisite.
- Completed — open Target Document.

Common causes include missing/default BOM, company mismatch, warehouse configuration, ERPNext
permissions, or invalid Work Order data.

### Job Cards do not appear in Kanban Operator

Confirm the Work Order has generated ERPNext Job Cards and that each Job Card Operation exactly
matches an Operation Profile on the Master. Refresh or update the Work Order so ERP feedback can
synchronize them.

### Print format fails or shows A4

If PDF download reports **Invalid argument(s) parsed to --page-size**, update/migrate the
app-owned Print Formats and clear cache. The fixed-media Standard Card, Full Trace Tag and
Bin Slot formats use explicit PDF width/height; they must not send `page-size:Custom` to
wkhtmltopdf. A6 cards remain 148 × 105 mm and thermal labels retain their named sizes.
The explicit PDF Portrait orientation preserves the declared width/height even when the
site default is Landscape; it does not turn the A6 card into a tall card. Existing browser
`@page` dimensions and QR/barcode contents remain unchanged. No global Print Settings
change is needed. Reopen Print View and verify the selected format after deployment.
User-created/copied Print Formats need the same CSS correction separately. See
`docs/TEST_KANBAN_PDF_PRINTING.md` for the PDF download and physical-size acceptance checks.


Confirm the current app version is deployed, migration and build completed, cache was cleared, and
the correct CFG Kanban print format was selected with no letterhead. Browser preview may display
surrounding whitespace; verify the downloaded PDF page dimensions and printer scaling.

If a small label downloads across several pages or its QR is cut, update to the fixed-media
layout correction as well. The Bin Slot labels/card and Full Trace Tag are single-page;
the Standard Card has exactly two aligned front/back pages. These templates now set all
four PDF margins explicitly and use layouts supported by the older wkhtmltopdf renderer.
Print on matching physical media at 100% scale, then verify the entire QR/Code 128 scans
to the visible identity. A PDF downloading successfully does not establish layout or scan
acceptance. No stock or production quantities change when correcting a print template.

### Print Service Point QR button is missing

Open and save the Task Schedule, enable **Permanent Service Point QR**, and configure a Location,
Asset, or Workstation. Reload the form. Printing requires Manufacturing Manager or System Manager
access. The QR is optional; disabling it does not stop scheduled task generation.

### Scheduled Service Task did not appear

Confirm the schedule is Active, Next Due On is reached, and the site scheduler is enabled and not
paused. Review **Recurring Task Overlap Policy**: **Prevent While Open** intentionally suppresses a
new occurrence while an older occurrence remains actionable, retaining its overdue due time.
**Skipped While Open** instead drops those missed occurrences and advances Next Due On; check
**CFG Kanban Event** for **Scheduled Task Skipped While Open**, including the blocking Task,
skipped count, scheduled range and next due time. Also check whether **Skip Listed Holidays** matched
the occurrence date.

### Timestamp or GPS does not appear on a photo

The watermark is applied only through **Take Timestamped Photo**, and that action appears only when
the task is **In Progress**. A phone may offer its camera from the ordinary **Upload Photo / PDF /
File** picker, but that path intentionally preserves the selected file unchanged. Allow location
permission for the ERP site, take a new photo through the timestamped button, wait for upload
verification, and then open the original. Camera and geolocation require HTTPS.

### Location permission was denied

Enable location permission for the ERP site in the browser/device settings and retry. Timestamped
execution capture fails closed without a geotag. Use ordinary file upload only when the evidence is
an existing file and must not be presented as a live execution capture.

### QC failure placed the Cycle on Hold

Open the linked Process Task and Kanban Exception. Do not manually overwrite the Cycle status. An
authorised Supervisor records the corrective action and selects **Authorise Retest**. Enter the new
sample and measurements through the same controlled task. The hold clears only after the required
QC outcome and verification are satisfied.

## 17. Audit and control rules

- Do not manually create ERPNext Work Orders to bypass a blocked Kanban Signal.
- Do not duplicate or manually alter registered physical codes. A QR and Code 128 on the same tag
  may encode the same visible value; that is one identity, not two tags.
- Use Replace Card or Replace Tag so the former identity becomes unusable.
- Supply a stable event token when a scanner retries the same action.
- Review Events for who, when, state transition, quantity, device, and linked document.
- Review ERP Commands for every controlled ERPNext write.
- Treat WIP Ledger and Operation Progress as audit records, not editable worksheets.
- Resolve Exceptions with an explanation instead of deleting them.

## 18. Deployment and update procedure

Before every development-server deployment, take a site backup. Then update the server:

```bash
cd ~/frappe-bench/apps/cfg_kanban
git pull upstream main

cd ~/frappe-bench
bench --site site1.local migrate
bench build --app cfg_kanban
bench --site site1.local clear-cache
bench restart
```

After deployment, confirm:

```bash
bench --site site1.local list-apps
```

Then perform one controlled test before using the new behavior with production data.

## 19. First-pilot acceptance checklist

- [ ] Development site backup completed.
- [ ] App migration and build completed without errors.
- [ ] Settings configured in Approval mode.
- [ ] Test Item, BOM, Operations, and Warehouses verified.
- [ ] One Master created with unique operation sequences.
- [ ] Dynamic progress fields tested.
- [ ] Physical card identity printed and scanned.
- [ ] One Signal approved.
- [ ] Exactly one Cycle and Work Order created.
- [ ] ERPNext Job Cards mirrored as Process Executions.
- [ ] Progress and WIP releases verified.
- [ ] Reprint audit verified.
- [ ] Handling-unit tag printed and lifecycle tested.
- [ ] One optional permanent Service Point QR printed and resolved, if used.
- [ ] Holiday skip and Supervisor Cancel/Bypass disposition tested.
- [ ] Process Task QR and Sample Traveller QR tested, if used.
- [ ] QC Pass, Fail/Hold, and authorised retest path tested.
- [ ] Timestamped GPS photo, multiple-file upload, original view, and recoverable Remove tested.
- [ ] Stock Sales Order calculation verified, if used.
- [ ] MTO PO tolerance, dedicated Batch, and maximum-output validation verified, if used.
- [ ] Events, ERP Commands, and Exceptions reviewed.
- [ ] Known incomplete cycle-closure behavior understood by pilot users.

## 20. Shared-terminal operator access

The Kanban Operator page uses two separate identities:

- The shared terminal stays signed in to ERPNext with a restricted user that has the **Kanban Terminal** role.
- Each operator scans a personal Kanban QR. The operator is an ERPNext **Employee** and does not need an ERPNext User account.

**Several tablets using one ERPNext account:** each authenticated browser login is
now an independent Kanban terminal. New **CFG Kanban Operator Session** records
store hidden, read-only `terminal_browser_hash`, derived on the server from that
ERP browser session. Only its digest is stored; it is not an Employee identity,
station permission or reusable login credential. A scan/switch on tablet A closes
only A's prior operator session, even when Station is blank or all tablets use
the same Station label. Logging out A leaves the other tablets signed in.

Tabs in the same browser share the operator intentionally. Every tablet should
log into ERPNext normally. After deploying the correction with normal migration,
build, cache clear and restart, reload and scan the operator once per tablet to
create a bound session. Legacy sessions are not globally revoked or retroactively
assigned to a browser. The configured `operator_session_timeout_minutes` (default
15) and all existing role, Company, PIN and action checks remain in force; passive
health checks do not extend inactivity. No new environment or per-Employee ERPNext
User is required. Setup, safe diagnostics and ten-tablet acceptance:
[TEST_PARALLEL_OPERATOR_SESSIONS.md](TEST_PARALLEL_OPERATOR_SESSIONS.md).

An administrator creates one **CFG Kanban Operator Profile** for each Employee, selects the
operator permissions and optional workstation/operation restrictions, and uses **Credentials →
Issue New QR Credential**. The credential is shown once for QR-label generation; only its hash is
stored. Issuing another credential immediately invalidates the previous QR.

The credential dialog provides these outputs:

- **Print CR80 Horizontal Card (85.60 × 53.98 mm):** the landscape operator card with Employee
  photo, employee number, designation, department, Kanban role, and QR credential.
- **Print CR80 Vertical Card (53.98 × 85.60 mm):** the portrait version of the same secure operator
  credential for vertical badge holders.
- **Print Large QR Sheet:** a larger A4 presentation of the same card for enrollment or testing.
- **Download QR:** saves the QR image without the identity-card layout.

Maintain the operator photograph in the linked ERPNext **Employee → Image** field before issuing the
credential. If no Employee image exists, the card prints an initials placeholder. In the browser
print dialog use **Actual Size / 100%**, disable headers and footers, and select the correct CR80 card
media or card-printer driver. Because the raw credential is never stored, print or download it while
the issuance dialog is open; issuing it again creates a new QR and invalidates the old card.

The active operator is always displayed at the top of the Operator page. **Switch Operator (F2)**
arms the page for the next operator credential; a successful login replaces the previous active
session on that terminal/station. Sessions also expire after the
inactivity period configured in **CFG Kanban Settings** (15 minutes by default).

Kanban progress, events, and ERP commands retain both identities: the Employee who performed the
work and the ERPNext User used by the terminal. Job Card start/complete actions write the Employee
into ERPNext's standard Job Card time logs.

For repeated development testing, a System Manager may enable **Enable Administrator Operator
Bypass (Development Only)** in **CFG Kanban Settings**. This option is disabled by default and is
available only while signed in as the literal **Administrator** account. The Operator page then
allows Administrator to select any active Employee and start a development proxy session without
scanning an operator QR. The selected Employee and Administrator are both retained in the audit
trail, and the proxy is clearly marked in the Operator page. Disable this setting before production
use; disabling it also invalidates an active proxy session at its next server-authorized action.

## 21. Current limitations and planned manual updates

The following are not complete in the current build:

- Final FG receipt confirmation, Cycle closure, and reusable physical-card return for the normal
  replenishment flow. Runtime Process/Station allocation closure is implemented.
- Automatic planned Batch selection on Manufacture Stock Entry.
- Delivery Note enforcement of the Sales Order's dedicated MTO Batch.
- Controlled assistant for Sales Order quantity amendment/accepted excess.
- Underproduction and incomplete-batch supervisor disposition.
- PWA installation, offline scan queue, and device management.
- Full Start/Complete dynamic-field capture and arbitrary Job Card field mapping.
- Automated email alerts and complete command retry orchestration.
- Supplier Kanban and Sales Order fulfillment allocation beyond the implemented demand controls.
- Customer/vehicle delivery beyond the implemented intercompany Movement Manifest container flow.
  Purchase Receipt activation, reusable-container content episodes, complete-container intercompany
  dispatch/receipt, exact serial membership and controlled child split/merge, Stock Entry-confirmed
  production tracing, scoped scanner-first floor access, same-company tagged
  Warehouse transfers, and scan-any-tag upstream/downstream genealogy exploration are implemented.

This file is the maintained manual source. Update its version, date, affected sections, and revision
history whenever a user-visible workflow changes.

## 22. Exact configuration-field reference

This section exists specifically to prevent a user or an LLM from substituting a plausible but
nonexistent field name. Child-table rows are opened from their parent form; they are not separate
business documents to create from the workspace.

### CFG Kanban Master child tables

**Operation Profiles** (`operation_profiles`) uses the fields listed in Step 2. Its most important
exact Select values are:

- **Execution Mode**: `Single Workstation`, `Parallel Workstations`, `Sequential Split`.
- **Runtime Selection Priority**: `Oldest Work Order First`, `Smallest Remaining First`,
  `Largest Remaining First`.
- **Start Rule**: `Previous Operation Complete`, `Minimum Qty Available`,
  `Minimum Percentage Available`, `Full Batch Available`, `No Dependency`.
- **Output Reporting Mode**: `Completion Only`, `Incremental`.
- **Handoff Mode**: `Physical Card Handoff`, `Digital Quantity Handoff`, `Full Batch Handoff`,
  `Automatic Handoff`.

**BOM Component Material Flow** (`material_flow_rules`) is loaded from the selected ERPNext BOM.
Its exact row fields are **BOM Component** (`item_code`, read-only), **Item Operation**
(`operation`, read-only), **Source Warehouse** (`source_warehouse`), **BOM Qty** (`bom_qty`,
read-only), and **Stock UOM** (`stock_uom`, read-only). Edit the Item/Operation relationship in the
BOM, not in this snapshot. The Master refuses missing component rows after this table is loaded.

**Process Task Profiles** (`process_task_profiles`) exact setup fields are **Task Key**
(`task_key`), **Task Name** (`task_name`), **Sequence** (`sequence`), **Category**
(`task_category`), **Task Type** (`task_type`), **Linked Operation** (`linked_operation`),
**Trigger Point** (`trigger_point`), **Mandatory** (`mandatory`), **Blocking** (`blocking`),
**Responsible Role** (`responsible_role`), **Workstation** (`workstation`), **Asset** (`asset`),
**Checklist** (`checklist`), **Controlled QC Task** (`qc_controlled`), **Enable Sample Traveller QR**
(`enable_sample_traveller`), **Test Method** (`test_method`), **Specification Reference**
(`specification_reference`), **Allow Conditional Release** (`allow_conditional_release`),
**Require Supervisor Verification** (`require_supervisor_verification`), **Validity Duration
(Hours)** (`validity_duration_hours`), **Reuse While Valid** (`reuse_while_valid`), and **Completion Rule**
(`completion_rule`).

Exact Trigger Point values are `Before Cycle Start`, `Before Operation Start`,
`After Operation Complete`, `Before WIP Release`, `Before FG Release`, and `Before Cycle Close`.
An operation-specific trigger requires Linked Operation. Controlled QC requires Test Method and
Specification Reference, cannot be reused, and is the only valid basis for a Sample Traveller or
Conditional Release.

**Operator Field Definitions** (`operator_field_definitions`) exact fields are **Applies To**
(`definition_scope`: Operation, Process Task, Standalone Task), **Operation** (`operation`),
**Process Task Key** (`process_task_key`), **Field Key** (`field_key`), **Label** (`label`),
**Field Type** (`field_type`: Data, Int, Float, Check, Select, Date, Datetime, Text), **Mandatory**
(`mandatory`), **Capture On** (`capture_on`: Start, Progress, Complete, Verify), **Options**
(`options`), **Default Value** (`default_value`), **Precision** (`precision`), **Minimum Value**
(`min_value`), **Maximum Value** (`max_value`), **Unit** (`unit`), **Read Only** (`read_only`),
**Map to Job Card** (`map_to_job_card`), **Job Card Field** (`job_card_field`), **Display Order**
(`display_order`), **Visible Condition** (`visible_condition`), and **Validation Message**
(`validation_message`). Generic arbitrary Job Card field mapping is not implemented; the two mapping
fields are metadata for a controlled future mapping.

**Visible Condition** is a safe dependency expression referring to another **Field Key** in the
same task/operation scope and the same Capture On stage. Supported forms are:

| Condition | Result |
|---|---|
| `damage_found` | Visible when `damage_found` is checked/truthy |
| `damage_found == 1` | Visible when the Check field is checked |
| `damage_found == Yes` | Same Check-field test in human-readable form |
| `result == Fail` | Visible when a Select/Data field exactly equals `Fail` |
| `result != Pass` | Visible when the value is not `Pass` |
| `eval:doc.damage_found == 1` | Accepted compatibility form; behaves like `damage_found == 1` |

Do not enter arbitrary JavaScript. When a condition evaluates false, the field is hidden, its
Mandatory flag is disabled for that action, and it is excluded from submitted evidence. The form
reacts immediately when the controlling value changes. Unknown Field Keys, cross-stage references,
self-references, dependency cycles, and unsupported expressions are rejected when the Schedule or
Master is saved.

#### Copy dynamic field settings with native Download / Upload

Use ERPNext's standard child-table **Download** and **Upload** buttons at the bottom of:

- **CFG Kanban Task Schedule → Dynamic Form Fields** (`task_field_definitions`).
- **CFG Kanban Master → Operator Field Definitions** (`operator_field_definitions`, Production).

1. Open the source Schedule or Master and click **Download** below the field-definition table.
   The CSV contains the field settings, including Applies To, Field Key, label/type, Mandatory,
   Capture On, options/default, numeric limits, display order and Visible Condition. It contains
   definitions, not operators' recorded answers.
2. Open the destination Schedule or Master, including a new unsaved form, and click **Upload**
   below its field-definition table. Choose the downloaded CSV. Keep the template's preset header
   rows and internal field names intact; values can be edited in a spreadsheet if needed.
3. **Upload replaces all current rows in that destination table.** Download its current settings
   first if they must be retained. The upload updates the form; review the rows before clicking
   **Save**. Leave the form without saving to discard an unwanted import.
4. For Schedule-to-Schedule copying, keep **Applies To = Standalone Task**. For Master-to-Master
   copying, check that Operation and Process Task Key match the destination's configured route
   and Process Task Profiles. Download/upload does not create those profiles or convert scopes.
5. Save normally. Existing permissions and validation remain in force, including unique Field Keys,
   valid operation/task references and visibility conditions within the same capture stage/scope.

The buttons use the native **Allow Bulk Edit** Table option and CSV workflow. Upload is available
only when the destination table is editable under the user's existing permissions. No separate
configuration-import API or automatic save is used. Existing task answers and execution history
are not copied or deleted by transferring the definitions.

### Sales-demand fields added to CFG Kanban Master

These are Custom Fields installed by the app and therefore do not appear in the base Master JSON:

| Screen label | Internal fieldname | Exact choices / use |
|---|---|---|
| Enable Sales Order Trigger | `enable_sales_order_trigger` | Enables evaluation on submitted Sales Orders |
| Sales Trigger Mode | `sales_trigger_mode` | Proposal Only; Approval Required |
| Threshold Source | `threshold_source` | ERPNext Warehouse Reorder Level; Kanban Override |
| Minimum Stock Override | `minimum_stock_override` | Required only for Kanban Override |
| Demand Scope | `demand_scope` | General; Customer; Sales Territory; Production Line |
| Demand Scope Value | `demand_scope_value` | Exact matching value for a non-General scope |
| Master Priority | `master_priority` | Higher number wins after scope specificity |
| Production Policy | `production_policy` | Stock Replenishment; Customer Make-to-Order |
| MTO Extra Production Tolerance % | `mto_extra_tolerance_pct` | Master maximum |
| Plan Work Order to Maximum Permitted Qty | `mto_plan_to_maximum` | MTO planning switch |
| MTO Batch Policy | `mto_batch_policy` | One Batch per Sales Order Line |
| Existing Stock Usage | `mto_existing_stock_usage` | Prohibited |
| Order Consolidation | `mto_order_consolidation` | Prohibited |
| Minimum Shortage to Propose | `sales_minimum_shortage_qty` | Ignore smaller stock shortages |
| Maximum Cards per Sales Order | `sales_max_cards_per_order` | Recommendation safety cap |

### CFG Kanban Task Schedule

Use this record only for standalone service/maintenance work. Exact main fields are **Schedule Name**
(`schedule_name`), **Active** (`active`), **Company** (`company`), **Task Name** (`task_name`),
**Category** (`task_category`), **Trigger Type** (`trigger_type`), **Permanent Service Point QR**
(`service_point_enabled`), read-only **Service Point Code** (`service_point_code`), **Recurring Task
Overlap Policy** (`overlap_policy`), **Holiday Generation Policy** (`holiday_policy`), **Holiday
List** (`holiday_list`), interval/calendar values, **Next Due On** (`next_due_on`), **Complete Within
(Hours)** (`default_due_hours`), **Default Priority** (`priority`), **Responsible Kanban Role**
(`responsible_role`, linked to CFG Kanban Responsibility), responsibility/location fields,
**Checklist** (`checklist`), **Dynamic Form Fields** (`task_field_definitions`), **Require Supervisor
Verification** (`require_supervisor_verification`), and **Instructions** (`instructions`).

Exact Trigger Type choices are `Time Interval`, `Calendar Schedule`, `Meter / Usage`,
`Manual Request`, `Condition`, and `Emergency Event`. Only Time Interval and Calendar Schedule are
generated by the hourly scheduler. A Time Interval needs positive Interval Value and Next Due On; a
Calendar Schedule needs positive Calendar Repeat (Days) and Next Due On. The other trigger types
require a controlled manual/API event in the current implementation.

### CFG Kanban Operator Profile

Create one profile per Employee. Exact fields are **Employee** (`employee`), **Active** (`active`),
**Kanban Role** (`kanban_role`: Operator, Senior Operator, Supervisor), optional PIN controls,
permissions **Start**, **Complete**, **Verify Process Tasks**, **Report Reject**, **Partial Complete /
Progress**, **Override**, **Reopen**, **Responsible Roles** (`responsibilities`), **View All Service
Tasks** (`view_all_responsibilities`), plus **Allowed Workstations** and **Allowed Operations** child
tables. A profile role alone does not grant an action: the corresponding permission checkbox and
scope must also allow it. The terminal ERPNext user separately needs the `Kanban Terminal` role (or
manager/system-manager access).

### CFG Kanban Skill and Employee Competency

Create Skills before competency approvals. Exact Skill fields include **Skill Code** (`skill_code`),
**Skill Name** (`skill_name`), **Skill Category** (`skill_category`), **Active** (`active`),
**Certification Reference Required** (`requires_certification`), **Expiry Date Required**
(`requires_expiry_tracking`), **Default Validity (Days)** (`default_validity_days`), and neutral
**External Standard / SOP Reference** (`external_standard_reference`).

Create one submitted **CFG Kanban Employee Competency** per non-overlapping Employee/Skill approval.
Exact controls include **Employee** (`employee`), read-only **Operator Profile** (`operator_profile`),
**Skill** (`skill`), **Competency Level** (`competency_level`: L0–L4), **Authorized to Work
Independently** (`can_work_independently`), **Authorized to Supervise Trainees**
(`can_supervise_trainees`), **Effective From** (`effective_from`), **Valid Until** (`valid_until`),
assessment/certification references, and neutral external evidence/revision snapshots. Submit only
after manager review. Use the form's **Authorization** actions for controlled suspension,
reactivation, or revocation.

### CFG Kanban Crew Requirement Profile and Workstation Crew Requirement

Submit the reusable Profile before selecting it elsewhere. Exact Profile controls are **Requirement
Code** (`requirement_code`), **Requirement Name** (`requirement_name`), optional **Company**
(`company`), **Active** (`active`), **Revision** (`revision`), **Crew Mode** (`crew_mode`), **Minimum
Direct Workers** (`minimum_direct_workers`), **Minimum Assistants** (`minimum_assistants`),
**Trainee Policy** (`trainee_policy`), **Active Supervisor Presence** (`supervision_presence`), and
**Maximum Trainees per Supervisor** (`max_trainees_per_supervisor`).

Each **Required Skills** row records **Crew Role** (`participation_role`: Direct Worker, Qualified
Lead, or Active Supervisor), **Required Skill** (`skill`), **Minimum Competency**
(`minimum_level`), **Minimum People** (`minimum_people`), and the explicit P01 authorization flags.

A submitted **CFG Kanban Workstation Crew Requirement** contains **Company** (`company`),
**Workstation** (`workstation`), optional **Operation** (`operation`), approved **Crew Requirement**
(`crew_requirement_profile`), activity/effective dates, and approval audit. A blank Operation applies
the rule to every operation performed at that Workstation.

### CFG Kanban Material Trace Policy

Create at most one record per **Company** (`company`) and **Item** (`item_code`). Exact controls are
**Enabled** (`enabled`), **Trace Level** (`trace_level`: ERP Document Only, Batch Pool, Exact Handling
Unit), **Purchase Receiving Tags** (`receiving_tag_policy`), **Production Input Tags**
(`production_input_tag_policy`), **Production Output Tags** (`production_output_tag_policy`),
**Require Batch on Tagged Quantity** (`require_batch`), and **Allow Receipt Quantity Across Multiple
Tags** (`allow_partial_tag_quantity`). Each stage policy has exactly three choices: `No Physical
Tag`, `Optional Physical Tag`, and `Required Physical Tag`.

Do not create policies merely to confirm that tags are unnecessary. A missing or disabled policy is
the intentional non-blocking default: ERP Document Only and No Physical Tag at all stages. Exact
Handling Unit trace requires at least one stage to be Optional or Required.

### ERPNext Custom Fields owned by the app

- Work Order, Job Card, Stock Entry, Material Request, Purchase Order, and Purchase Receipt:
  **Kanban Controlled** (`cfg_kanban_controlled`), **Kanban
  Cycle** (`cfg_kanban_cycle`), and **Kanban Signal** (`cfg_kanban_signal`).
- Work Order also has **Production Origin** (`cfg_production_origin`), **MTO Sales Order**
  (`cfg_sales_order`), and **MTO Planned Batch** (`cfg_planned_batch`).
- Job Card Time Log has **Kanban Progress** (`cfg_kanban_progress`) for idempotent quantity sync.
- Sales Order has **Kanban Production Line** (`cfg_production_line`), **Customer PO Allows Extra
  Quantity** (`cfg_po_allows_extra_qty`), **Customer PO Extra Tolerance %**
  (`cfg_po_extra_tolerance_pct`), and **PO Tolerance Reference** (`cfg_po_tolerance_reference`).
- Batch has **Sales Demand** (`cfg_sales_demand`) and **Sales Order** (`cfg_sales_order`).

### User-entered versus system-maintained

Users normally create Settings, Masters, Cards, Operator Profiles, Task Schedules, Dashboard
Profiles, Handling Units, Logistics Routes, Customer Scan Points, and Tag Families. The app normally
creates Demands, Signals, Cycles, ERP Commands,
Process Executions, Operation Summaries, Runtime Allocations, Process Tasks, service Task
occurrences, Progress, WIP Ledger, Events, Sequence Changes, Operator Sessions, Route
Reconciliations, and Media registry
records. Material Trace records and Handling Unit Quantity Ledger rows are also system-created and
immutable. Supervisors
interact with those generated records only through their defined approval,
verification, disposition, reconciliation, recovery, or exception actions.

## 23. Buyer-owned purchase replenishment

## Automatic inventory threshold replenishment

Automatic threshold replenishment is optional. It creates a **digital Cycle and Signal** when the
destination Warehouse balance falls below a configured minimum. It does not consume, reserve, or
change the state of a reusable physical Kanban Card.

Configure these exact fields on **CFG Kanban Master**:

| Form label | Fieldname | Purpose |
|---|---|---|
| Enable Automatic Threshold Trigger | `enable_inventory_threshold_trigger` | Includes the active Master in hourly evaluation |
| Inventory Balance Source | `inventory_balance_source` | System-set from the Item type |
| Inventory Threshold Source | `inventory_threshold_source` | Use Master override quantities or the Item Reorder row for the destination Warehouse |
| Reorder Point (Stock UOM) | `inventory_reorder_point_qty` | Trigger when observed balance is strictly below this value |
| Replenish Up To (Stock UOM) | `inventory_target_qty` | Quantity the generated demand attempts to reach |
| Maximum Replenishment Quantities per Trigger | `inventory_max_cards_per_run` | Caps one generated Signal |
| Automation Policy Source | `automation_policy_source` | Select the individual Master override or the global default |
| Master Automation Override | `automation_level` | Automatic, Approval, or Signal Only; used when Master Override is selected |

For an ERPNext stock Item, the balance source is **ERPNext Projected Quantity** from the Item and
destination Warehouse `Bin`. The threshold can come from the Master override or from the exact
ERPNext **Item Reorder** row for that Warehouse. With the ERPNext source, the reorder point is the
Warehouse Reorder Level and the target is that level plus Warehouse Reorder Qty; when Reorder Qty is
zero, one Master Replenishment Qty is used. ERPNext remains the inventory system of record. Do not
enable ERPNext automatic reorder execution and CFG Kanban automatic threshold triggering for the
same Item/Warehouse pair, because both controllers could create purchasing demand.

For a non-stock Item, the balance source is **Kanban Operational Inventory**. It is the sum of
released, active and available CFG Kanban Handling Unit quantities for the same Company, Item, and
destination Warehouse. This balance never creates an ERPNext Stock Ledger quantity. Non-stock
threshold control is supported for **Purchase Replenishment** and **Transfer**, but not Production.

Only one active threshold controller is allowed for a Company, Item, and destination Warehouse.
While its Signal is Open, Validated, Waiting Approval, Executing, Blocked, or Failed, another
threshold Signal is not created. This prevents hourly duplicate demand. Cancellation or completion
allows a later evaluation to create a new episode when the balance is still below the threshold.

The requested quantity is calculated as whole Kanban replenishment quantities:

```text
required quantity = Replenish Up To - observed balance
number of replenishments = round required quantity upward / Replenishment Qty
requested quantity = number of replenishments × Replenishment Qty
```

The configured maximum limits the number created in one Signal. Purchase minimum order quantities,
pack multiples, and supplier UOM conversion are still applied later by the existing Purchase
Replenishment workflow.

The scheduler evaluates enabled Masters hourly. For setup and testing, save the Master and select
**Inventory Control → Evaluate Threshold Now**. The Master records the last check time, observed
balance, and result. Threshold-created Signals appear in the **Production Supervisor Action Center**
with the observed balance, reorder point, target, and balance source. Approval and cancellation use
the normal Signal controls.

Use **Control Type** (`control_type`) = **Purchase Replenishment** when the item is bought from a
normal third-party supplier. This V1 flow does not represent buyer-directed contract manufacturing;
that richer vendor execution model remains V2.

The Card's **Replenishment Qty (Stock UOM)** (`replenishment_qty`) is always canonical ERP stock
quantity. **Item Stock UOM** (`stock_uom`) is fetched from the Item and cannot be replaced with the
supplier unit. Configure the Item's UOM conversion table and optional **Default Purchase Unit of
Measure**, then select **Purchase UOM** (`purchase_uom`) on the Master. The app snapshots **Stock
Qty per Purchase UOM** (`purchase_uom_conversion_factor`) and displays **Calculated Replenishment
Qty (Purchase UOM)** (`purchase_replenishment_qty`). ERPNext's rule is preserved: Stock Qty equals
Purchase Qty multiplied by Conversion Factor.

For example, a 500 Kg Card with Purchase UOM Bag and conversion 25 creates a request for 20 Bags /
500 Kg. Card, stock, BOM, WIP, tag and genealogy quantities remain Kg. Purchase quantities, partial
receipts and tolerance entry use Bags. The Cycle records both units explicitly.

On **CFG Kanban Master**, also configure **Default Supplier** (`default_supplier`), **Destination
Warehouse** (`destination_warehouse`), optional **Supplier Pack Multiple (Purchase UOM)**
(`supplier_pack_size`), **Minimum Order Qty (Purchase UOM)** (`minimum_order_qty`), **Purchase Order
Multiple (Purchase UOM)** (`purchase_order_multiple`), **Submit Material Request on Approval**
(`auto_submit_material_request`), **Purchase Execution Mode** (`purchase_execution_mode`), optional
**Master Auto-submit PO Value Limit** (`master_auto_submit_po_value_limit`), **Receipt Posting Mode**
(`receipt_posting_mode`), **Allow Partial
Receipt** (`allow_partial_receipt`), **Kanban Over-receipt Tolerance %**
(`over_receipt_tolerance_pct`), and optional **Rejected Warehouse** (`rejected_warehouse`).

The operational sequence is:

1. Consume the reusable Card. The app creates a **Purchase Replenishment** Signal and Cycle.
2. For Approval mode, open the Signal and select **Approve Purchase Replenishment**. Automatic
   mode performs the same command immediately. Signal Only does not create an ERP document.
3. ERPNext Material Request is always the first purchasing record. **Material Request Only** stops
   here for manual buying; **Create Draft Purchase Order** maps the submitted MR and sets the Master
   supplier; **Create and Submit Purchase Order** also submits the PO when ERP prerequisites and the
   configured monetary ceiling permit it. **CFG Kanban Settings → Maximum Purchase Automation** is
   the global safety ceiling. A positive **Maximum Auto-submit PO Value** and the optional Master
   limit cause higher-value POs to remain Draft for review; zero means no monetary ceiling after
   Submitted PO automation is explicitly enabled.
4. A Purchase Order made from the linked Material Request is associated automatically when the
   link is unambiguous. Otherwise open the Cycle and use **Purchase Replenishment → Select Purchase
   Order**. The submitted PO must match Company, Supplier, and Item, and the reason is audited.
5. At receipt, open the Cycle and choose **Purchase Replenishment → Receive Purchased Item**. The
   dialog states the Purchase UOM, Stock UOM, conversion and both outstanding quantities. Enter
   Delivered Qty, Accepted Qty, and Rejected Qty in the displayed Purchase UOM, plus warehouses and
   Supplier Delivery Note. Delivered must equal Accepted plus Rejected and may not exceed
   outstanding PO purchase quantity plus the configured tolerance.
6. **Create Draft Purchase Receipt** leaves ERPNext submission to an authorised stock user.
   **Submit After Receiver Confirmation** submits simple items immediately. Batch-controlled,
   serial-controlled, or incoming-inspection items deliberately remain Draft until their standard
   ERPNext batch/serial/Quality Inspection information is completed. **Require Supervisor Approval**
   also creates a Draft.
7. Only a submitted Purchase Receipt updates ERPNext stock. Kanban separates physical delivery
   from usable replenishment: **Physically Received Qty** includes accepted and rejected material,
   while **Usable Fulfilment Qty** includes accepted material plus a later approved concession.
   Partial usable fulfilment leaves the Cycle and Card active as **Partially Received**. A receipt
   with rejected material becomes **Receipt Exception** and the Card does not recycle merely because
   ERPNext marks the PO physically received. Purchase Invoice and payment remain the later ERPNext
   accounts workflow.

### Rejected supplier material and usable completion

A non-zero **Rejected Qty** posts that stock into the Master's **Rejected Warehouse** through the
same submitted ERPNext Purchase Receipt. It does not mean the material was returned to the supplier
and it does not create a supplier credit. The app creates one **CFG Kanban Receipt Disposition** per
rejected Purchase Receipt row. Open it from the Cycle with **Purchase Replenishment → Open Receipt
Dispositions** and record one controlled decision:

- **Supplier Replacement**: create and submit ERPNext's Purchase Return from the rejected warehouse.
  The returned quantity reopens native PO receipt capacity; receive the replacement against the same
  controlled Cycle. The Cycle completes only when cumulative accepted replacement reaches the usable
  order quantity.
- **Supplier Credit / Return**: use the native Purchase Return for physical stock and let Accounts
  create the applicable Debit Note/Purchase Invoice Return. Do not update stock twice in the Debit
  Note when the Purchase Return already removed it.
- **Accept by Concession**: first submit a native Material Transfer Stock Entry from the exact
  Rejected Warehouse to the Cycle's Destination Warehouse. Then choose **Confirm Concession
  Transfer** on the disposition. The app validates Item, source, destination and quantity before
  adding the concession to usable fulfilment.
- **Scrap / Dispose**: move or dispose of the rejected stock through the applicable submitted native
  ERP document. Disposal does not satisfy the replenishment shortage.
- **Short Close**: a Purchase/Stock/Manufacturing/System Manager may use **Short-close Usable
  Shortage** on the Cycle with a mandatory reason. This releases only the replenishment shortage;
  it never moves rejected stock and never creates a supplier credit. Any open physical disposition
  remains visible until its native stock action is resolved.

Use **Refresh Receipt Result** after correcting or posting native ERP return/transfer documents.
The Cycle displays the exact labels **Accepted Qty (Purchase UOM)**, **Rejected Qty Awaiting Physical
Disposition**, **Approved Concession Qty**, **Usable Fulfilment Qty**, **Supervisor Short-closed
Qty**, and **Receipt Disposition Status**. Only usable fulfilment plus authorised short-close can
complete the purchase Cycle and recycle its reusable Card.

### Tablet receiving at the warehouse

Create a **CFG Kanban Card** with **Card Type** (`card_type`) = **Location Card**, **Location
Purpose** (`location_purpose`) = **Supplier Receiving**, and set **Current Warehouse**
(`current_warehouse`) to the exact ERPNext receiving Warehouse. Use **Print Kanban → Print Supplier
Receiving Location Card**. Assign **Supplier Receiving** under the warehouse employee's **CFG Kanban
Operator Profile → Responsibilities**.

At the Logistics Panel, identify the operator and either scan the original Purchase Kanban Card to
open its exact submitted PO item, or scan the permanent receiving Location Card to see all submitted
PO quantities outstanding for that Warehouse. After a warehouse scan, scan the original Purchase
Kanban Card to select the exact order. Only an operator with Override permission receives the
**Supervisor Select** fallback. Enter supplier Delivery Note and delivered, accepted and rejected
quantities in Purchase UOM. A submitted simple-item receipt immediately offers onsite preprinted-tag
activation. Controlled Batch, Serial, Quality Inspection, Draft or approval receipts must first be
completed and submitted in ERPNext; Kanban does not claim stock or release physical tags early.

Material Request, Purchase Order, and Purchase Receipt receive app-owned read-only trace fields
**Kanban Controlled**, **Kanban Cycle**, and **Kanban Signal**. Supplier/company/item mismatch,
fully received PO rows, and over-receipt create a visible **CFG Kanban Exception** and block the
purchase Cycle. A purchase Signal with an effective PO or submitted Receipt will not be silently
rolled back; resolve the ERP purchasing record and reconcile instead.

### Permanent warehouse operations card

For a broader warehouse view, create another **Location Card**, set **Location Purpose** to
**Warehouse Operations**, and select the exact **Current Warehouse**. Save it and use **Print
Kanban → Print Warehouse Operations Card**. Scan it only in the Logistics Operator Panel.

It displays data already authorized by the logged-in Operator Profile:

- submitted supplier orders awaiting receipt at this warehouse, when the operator has Supplier
  Receiving responsibility;
- open Movement Manifests whose source or destination is this warehouse and whose route is within
  the operator's responsibilities; and
- active Transfer and Withdrawal cards involving this warehouse.

The warehouse card is a read-only access point. Scanning it never receives stock, creates a
Manifest, or consumes a Card. The operator must open the exact listed transaction and explicitly
confirm its controlled action. For normal receiving, scan the original Purchase Kanban Card after
reviewing the warehouse queue; only an authorized supervisor receives cardless selection.

### Supplier receiving with mirrored ERP roles

For a limited desktop Logistics login, enable **CFG Kanban Permission Bridge → Enable Supplier
Receiving Bridge** for the receiving Company. The scanned employee needs Supplier Receiving
responsibility (or the existing Supervisor View All), Start and Complete, and current Company-scoped
mirrored roles with the required Purchase Order, Purchase Receipt and Kanban permissions. Cardless
receiving additionally requires Override and a reason. The dedicated private execution user must
have the relevant native ERP rights.

Open the original receiving order, verify the physical quantities and select **Confirm Supplier
Receipt**. A queued ERP Command displays its progress inside the dialog. Continue the same
request if its result is pending. When submitted, the existing approved tag activation flow opens.
A Draft needing office completion is identified by its Purchase Receipt number so an authorised
ERP user can finish it. An already native-authorized receiver continues through the normal
receipt path. For setup and verification see [Supplier receiving bridge acceptance](TEST_SUPPLIER_RECEIVING_BRIDGE.md).

## 24. Reconciliation and recovery decision table

| Situation | Correct action | Do not do |
|---|---|---|
| Accidental non-Sales Signal; no production activity | Open Signal → **Safe Cancel (No Activity)**; enter reason | Delete Signal/Cycle/Card |
| Sales Order Demand must stop before release | Cancel Sales Order or controlled Demand workflow | Use Signal rollback directly |
| More than one Work Order claims one Cycle | On Cycle select the effective submitted Work Order and reason; inactive WO must have no activity | Edit Cycle link directly |
| Submitted WO has operations/Job Cards but Kanban missed them | Use Work Order **Sync to Kanban** / reconcile action | Create Process Executions manually |
| Draft legacy WO was created without BOM rows | Use **Reload Draft Work Order BOM** after correcting BOM | Submit an operation-less WO |
| Submitted WO has no operation rows | Correct BOM/WO; ERPNext cannot generate valid Job Cards | Fabricate unrelated Job Cards |
| Legacy Process/Station Cycle predates runtime allocation and has no activity | Use **Release Legacy Runtime Card** with reason | Force Card state to Available |
| Any progress, WIP, submitted Stock Entry, Job Card time log, or production quantity exists | Use **Request Controlled Cancellation**, reverse ERPNext dependencies, reconcile physical material, then finalize | Delete audit/ERP records or force the Card to Available |
| Service occurrence falls on closure/holiday after generation | Supervisor Cancel or Bypass with reason | Delete occurrence |
| QC Result is Fail | Correct cause, Supervisor Authorise Retest, enter a new controlled result | Manually clear Cycle Hold |

Signal rollback cancels/deletes only activity-free ERP documents, marks Cycle and Signal Cancelled,
returns the Card to Available, clears Active Cycle, and records Events. A submitted Work Order can be
cancelled only while ERPNext permits it and the code has found no production/material activity.

### Controlled production cancellation after release or activity

Use this path when a Production Cycle already owns a Work Order and the simple **Safe Cancel (No
Activity)** safety test refuses cancellation. Only **Manufacturing Manager** and **System Manager** may
start or finalize it.

1. Open the Production **CFG Kanban Cycle** or its **CFG Kanban Signal**.
2. Select **Kanban Recovery → Request Controlled Cancellation** (Cycle) or **Actions → Controlled
   Production Cancellation** (Signal).
3. Select **Cancellation Reason Category** (`reason_category`) and enter **Detailed Reason**
   (`reason`). The request immediately sets the Cycle to Hold, blocks the reusable Card, blocks its
   active executions, attempts an audited pause of open Job Card timers, and raises a Critical
   Exception. Any active reusable Process/Station Card Cycle allocated to the same Work Order is
   frozen under the same control record. New floor progress, runtime allocations, Process Task
   changes, and production-tag changes are refused.
4. Open the created **CFG Kanban Production Cancellation**. Its **ERP and Physical Dependencies**
   (`dependencies`) is a live checklist, not a replacement for ERPNext. Resolve ERP dependencies in
   reverse production order: cancel submitted Manufacture entries first, then material-consumption
   entries, then material-transfer entries; discard unused Draft Stock Entries. Next use **ERP
   Reversal → Cancel Linked Job Card** for every listed Job Card. The assessment includes
   not-started downstream Open/Draft Job Cards with zero completed quantity and identifies linked
   Process Executions, because ERPNext must resolve them before cancelling the Work Order.
   Submitted Job Cards run ERPNext cancellation hooks; Draft Job Cards and their child rows are
   retained as Cancelled audit records rather than deleted. When no Job Card or Stock Entry blocker
   remains, use **ERP Reversal → Cancel Work Order**. These manager actions retain the
   Kanban-to-ERP links for audit, bypass only the circular
   link check, and still run ERPNext's applicable document cancellation hooks and validations.
   The controlled Work Order action also protects already-cancelled Job Cards from linked-document
   cleanup, then confirms their Work Order and Process Execution audit links remain intact.
5. Resolve every listed WIP Bin reconciliation and physical Handling Unit balance. Do not merely
   move or relabel material to clear the list—the ERP reversal and actual floor quantity/location
   must agree.
6. Select **Refresh Assessment** after each ERP or physical correction. Status moves from
   **Awaiting ERP Reversal** to **Awaiting Physical Reconciliation**, then **Ready to Finalize**.
7. At **Ready to Finalize**, select **Finalize and Release Card**, record exact document references,
   physical count/location, and verifier in **Final Reconciliation Evidence**, then confirm. The
   system marks Kanban projections Cancelled, resolves the cancellation Exception, and returns the
   main Card plus its related Process/Station Cards to Available. Original progress, Stock Entries,
   WIP ledgers, and Events remain as audit evidence.

If an older or interrupted cancellation already says **Completed** but its Card still opens the
cancelled Cycle or its operations remain Ready/Not Ready, open that cancellation and use
**Recovery → Verify / Repair Card Release**. Enter the observed mismatch and verifier. This recovery
does not alter ERPNext documents; it reconciles only the cancelled Kanban projections and refuses
to release a Card that has already been assigned to a different Cycle.

An active request is visible in **Production Supervisor Action Center → Controlled Production
Cancellation** and under **CFG Kanban → Production Records → Controlled Production Cancellations**.
Repeating the request opens the same control record; it cannot create a second cancellation for the
same Cycle. The Card is never released if it has become assigned to a different Cycle.

## 25. Multi-company logistics and customer allocation (Packages A-B, C1-C2B, and D1-D3)

Package A installs the configuration and physical-identity foundation. Package B adds the controlled
intercompany Movement Manifest, source-company Delivery Note, destination-company Purchase Receipt,
ERP feedback, and scan-first Logistics Operator Panel. Package C1 now adds Customer Site scanning,
Company-specific vehicle Warehouse validation, and an immutable Delivery Session. Package C2A adds
physical Stock Tag/customer allocation and reservation. Package C2B creates the controlled customer
Delivery Note and waits for ERPNext submission before changing tag stock. Package D1 captures and
validates customer proof before closing the session. Package D2A records a controlled post-delivery
return claim and inspection custody without adding available stock. D2B-D2C control accounting and
physical stock disposition after QC. D3 reconciles each Company-specific lorry Warehouse at route
end without changing ERP stock. Billing Batch grouping remains a later increment. The locked design is in
`docs/MULTI_COMPANY_LOGISTICS_ARCHITECTURE.md`.

### CFG Kanban Logistics Route

Create one directional route for each permitted movement. Select **Route Type** (`route_type`) as
**Intercompany Handover** or **Internal Warehouse Transfer**. Exact fields include **Route Name**
(`route_name`), **Active** (`active`), **Source Company** (`source_company`), **Source Warehouse**
(`source_warehouse`), optional **Transit Warehouse** (`transit_warehouse`), **Destination Company**
(`destination_company`), **Destination Warehouse** (`destination_warehouse`), **Internal Customer**
(`internal_customer`), **Selling Price List** (`selling_price_list`), **Internal Supplier**
(`internal_supplier`), **Buying Price List** (`buying_price_list`), **Handover Mode**
(`handover_mode`), **Auto-submit Dispatch Delivery Note** (`auto_submit_dispatch_dn`), **Auto-submit
Receipt Purchase Receipt** (`auto_submit_receipt_pr`), **Billing Frequency**
(`billing_frequency`), and the three Responsibility links. Internal routes instead expose
**Internal Transfer Posting Mode** (`internal_transfer_mode`: Direct Transfer or Goods in Transit),
**Auto-submit Internal Dispatch Stock Entry** (`auto_submit_internal_dispatch`), and
**Auto-submit Internal Receipt Stock Entry** (`auto_submit_internal_receipt`).

Intercompany routes require different Companies, the internal Customer/Supplier and both Price
Lists. Internal Warehouse Transfer routes require the same Company and never require those parties
or Price Lists. All route types reject Warehouses belonging to the wrong Company. For internal
**Goods in Transit**, the Transit Warehouse is mandatory and must differ from both endpoints.

### CFG Kanban Customer Scan Point

Create one record per physical delivery address. Exact identity fields are **Printed Customer Site Code**
(`site_code`), **Site / Branch Name** (`site_name`), **Active** (`active`), **Selling Company**
(`selling_company`), **Customer** (`customer`), **Delivery Address** (`customer_address`), optional
**Territory** (`territory`), **Route Reference** (`route_reference`), and **Default Selling Price
List** (`default_price_list`).

Set **Auto-submit Customer Delivery Note** (`auto_submit_delivery_note`) separately for each site.
When unticked, the floor action creates a Draft Delivery Note for ERP review. When ticked, the same
action submits only after all native ERPNext mandatory values pass validation. Operators cannot edit
Item rates; rates come from the locked Selling Price List and applicable Item Price.

Proof settings are **Proof Policy** (`proof_policy`: Required, Optional, Unattended Delivery
Allowed, No Proof Required), **Require Recipient Name**, **Require Signature**, **Require
Photograph**, **Require GPS**, and **Require Unattended-delivery Reason**. The printed `site_code` is
the primary scan value. **Internal UUID Alias** is generated automatically as a system fallback.

Return settings are **Enable Customer Return for QC** (`enable_customer_return_qc`), **Enable Wrong
Delivery Note Correction** (`enable_delivery_note_correction`), **Default Inspection Custody
Location** (`return_inspection_location`), **Delivery Correction Return Warehouse**
(`correction_return_warehouse`), and **Auto-submit Correction Return Delivery Note**
(`auto_submit_correction_return_dn`). The inspection Location is physical non-stock custody. Only
the separate wrong-DN correction workflow can post stock through an ERPNext Return Delivery Note.

### Customer Delivery Session, stock allocation, and customer Delivery Note

1. Open the ERPNext **Warehouse** representing the stock physically carried by the lorry. Set
   **Vehicle Warehouse** (`cfg_is_vehicle_warehouse`) and enter **Physical Vehicle Reference**
   (`cfg_vehicle_reference`), for example `LORRY-01`. The Warehouse must be active, non-group, and
   belong to the Customer Scan Point's **Selling Company**. When one physical lorry carries stock
   for two Companies, create a separate Warehouse for each Company and give both the same physical
   vehicle reference.
2. On the driver's **CFG Kanban Operator Profile**, add the Kanban Responsibility **Customer
   Delivery**. Migration creates this responsibility if it does not already exist.
3. Open **Logistics Operator Panel**, identify the operator, and scan the Customer Site's printed
   `site_code` in normal lookup mode.
4. Confirm the displayed Customer, exact Delivery Address, Selling Company, route, and proof policy.
   Select the correct Company-specific lorry Warehouse and choose **Lock Customer and Vehicle**.
5. The panel creates **CFG Kanban Delivery Session** and displays the locked Customer/site/Company,
   physical vehicle, lorry Warehouse, price list, and proof-policy snapshot. The operator cannot
   start a second active site session until the first is completed or cancelled.
6. An empty session in **Customer Identified** state may be cancelled with a mandatory reason. The
   session and its Event history are preserved; they are never deleted.
7. Select **Start Allocation Scanning**. Scan either one activated Stock Tag or one reusable
   container. The Stock Tag must be Active/Released, belong to the locked Selling Company, be in
   the selected lorry Warehouse, have matching ERPNext stock, and not be reserved by another open
   transaction.
8. For an ordinary non-serialized Stock Tag, accept the full available quantity or enter a partial
   quantity. A serialized tag is always allocated as one complete physical unit. The unallocated
   balance remains against the same physical tag in the same lorry Warehouse.
9. Scanning a reusable container expands every currently loaded Stock Tag and reserves every one at
   full quantity. A contained tag cannot be allocated separately; scan the container. Contents
   cannot be changed while any container allocation is active.
10. Stop scanning and select **Confirm Customer Allocation**. The session becomes **Awaiting
    Confirmation**. To correct it before ERP posting, select **Release**, enter a mandatory reason,
    adjust the allocation, and confirm again. Release creates an Unreserve ledger event and never
    deletes the historical allocation.
11. Select **Create Delivery Note**. If ERPNext requires extra parent fields or a child table such as
    **Sales Team**, the panel displays those exact mandatory inputs. Complete all rows; Sales Team
    percentages must total 100%.
12. With site auto-submit off, the session becomes **ERP Document Pending** and the panel links the
    Draft Delivery Note. Current Qty and Reserved Qty do not change yet. An authorized ERPNext user
    reviews and submits the Draft.
13. With site auto-submit on, the command submits immediately after validation. In both modes, only
    the submitted ERPNext Delivery Note changes the session to **Delivered**, changes each allocation
    to **Delivered**, reduces the Handling Unit Current Qty, and releases its reservation. A partly
    delivered ordinary tag remains Active in the same lorry Warehouse with its balance. A zero-balance
    tag becomes Empty. Complete reusable-container contents are unloaded and the container becomes
    Empty for reuse.
14. If the site's Proof Policy is **No Proof Required**, submitted Delivery Note feedback closes the
    session automatically as **No Proof Recorded**. For every other policy the session remains
    **Delivered** and is still active until the proof step is completed.
15. Select **Capture / Close Delivery**. The panel displays only dispositions allowed by the immutable
    site-policy snapshot. **Required** permits Attended only; **Optional** permits Attended or No Proof
    Recorded; **Unattended Delivery Allowed** permits Attended or Unattended.
16. For an attended delivery, enter the recipient and capture signature/photo/GPS according to the
    configured flags. **Take Delivery Photo** uses server time plus device geolocation, visibly stamps
    both onto the image, and uploads the original evidence through the private S3 registry. The
    signature pad is saved as separate PNG evidence. **Upload File** accepts supporting images, PDF,
    or video but does not substitute for a required timestamped photograph or signature.
17. For an unattended delivery, enter the reason when configured and supply required photo/GPS.
    Recipient name and signature are waived for that disposition. Select **Submit Proof and Close**.
    Server validation, not the browser, enforces every requirement. A successful submission creates
    **CFG Kanban Delivery Proof**, links it to the session, and changes the session to **Closed**.
18. Supervisors open **Customer Delivery Proofs** from the CFG Kanban workspace to see the immutable
    policy snapshot, recipient/disposition, submitter, capture time/GPS, thumbnails, and temporary
    **Open Original** links. Presigned URLs are generated on demand and are never stored. When GPS is
    optional and was not captured, **GPS Location Captured** is off; stored zero coordinate fields are
    only database-safe placeholders and must not be interpreted as a real `0,0` delivery location.
19. If ERPNext rejects creation or submission, the session becomes **Exception** without consuming
    tagged quantity. Correct the ERP prerequisite and retry **Create Delivery Note**.
20. Cancel a submitted controlled Delivery Note only after the goods are physically returned to the
    lorry. The cancellation restores the tag quantity and reservation, reopens the session as
    **Awaiting Confirmation**, raises a visible Exception, and increments the Delivery revision. The
    next **Create Amended Delivery Note** is linked to the cancelled document. Cancellation is blocked
    if a partly remaining tag or reusable container has already entered a later transaction. Once a
    Delivery Proof has been submitted, cancellation is blocked; use the later controlled customer
    return workflow so accepted-delivery evidence is never silently reversed.

### Customer Return and wrong Delivery Note correction (Package D2A)

There are only two floor choices. They must not be mixed.

**Customer Return for QC:** Enable Customer Return Workflows globally, enable the site workflow, set
the inspection Location, assign drivers **Customer Return**, and assign inspectors **Customer Return
QC**. The driver scans the Customer Site, selects **Customer Return for QC**, records Item, optional
Batch/expiry/tag, physical quantity, condition, details, reason and optional customer representative,
then issues the printable **CFG Temporary Return Note**. The open Return Case accepts multiple
timestamped/geotagged camera photographs and supporting files/PDFs through the private S3 registry;
files can be removed and replaced until QC completion, after which the evidence is read-only. No
previous Delivery Note or Sales Invoice is required. The note explicitly
says it is not a tax Credit Note, e-Invoice, or stock receipt. Its QR contains the Return Case number.

QC scans that QR, selects **Receive and Start QC**, then **Complete QC Result**. Received quantity
cannot exceed intake; Accepted plus Rejected must equal Received; every row needs a disposition.
Accepted quantity changes the case to **QC Completed - Accounting Pending**, but remains unavailable
ERP stock. Only afterward does a supervisor/accountant choose the exact Sales Invoice, approved
historical substitute, or No Credit and use the controlled ERPNext/e-Invoice workflow. Driver and QC
screens never choose or create accounting credit documents.

### Accountant decision after Customer Return QC (Package D2B)

After QC produces accepted quantity, an authorized **Accounts User**, **Accounts Manager**, **Sales
Manager**, or **System Manager** opens the **CFG Kanban Return Case** in Desk. The positive credit
path additionally requires Sales Invoice Create permission; No Credit does not. Select **Accounting
→ Prepare Accounting Decision**. This action is intentionally not available in the floor
Logistics/QC panel.

The dialog shows the immutable QC-accepted Item quantities and recent submitted, non-return Sales
Invoices filtered to the Return Case **Selling Company** (`selling_company`) and **Customer**
(`customer`). Choose one of these exact values in **Accounting Source Basis**
(`accounting_source_basis`):

- `Exact Sales Invoice` when accounting identifies the intended source invoice;
- `Substitute Historical Sales Invoice` when an older return cannot be traced and accounting
  approves another invoice for the same Company, Customer and sufficient remaining Item quantity;
- `No Credit` when the claim is rejected financially.

**Accounting Decision Notes** (`accounting_decision_notes`) are mandatory. Exact/substitute choices
also require **Source Sales Invoice** in the dialog. The server rejects a Draft, cancelled, return,
wrong-Company, wrong-Customer, missing-Item, or insufficient-uncredited-quantity source.

A credit decision creates one idempotent non-stock Draft ERPNext Sales Invoice Return. Its **Is
Return** is enabled, **Return Against** is the approved source, **Update Stock** is disabled, and its
negative quantities exactly equal the QC-accepted quantities. The Return Case records **Accounting
Decision By**, **Accounting Decision On**, **Accounting Decision Notes**, **Final Credit Document**
and **Credit Document Status**. Preparing the Draft creates no GL Entry, e-Invoice submission, or
Stock Ledger Entry. The accountant must open that Draft, complete all native/custom tax, account,
cost-centre and e-Invoice requirements, then submit it in ERPNext.

**Sales Return numbering follows native ERPNext/Frappe v15.** A missing **Series**
(`naming_series`) is resolved from a fresh native Sales Invoice's configured defaults, with
Frappe's naming-series fallback only if still empty. A value already selected by the native
return mapper/hooks is retained. CFG does not derive a Credit Note prefix from the original
invoice or add a separate return-series master.

Native insertion then applies enabled **Document Naming Rules** in descending priority and uses
the series fallback when no rule assigns the document number. **Is Return** (`is_return`) and
Company can be rule conditions. Existing native amendment naming takes precedence for a same-source
replacement; no number is generated during defaults/preflight. A naming rule can change the
**document ID** without changing the **Series** field, so verify the generated ID as well as that
field. The completed **CFG ERP Command → Result Payload** records `name`, `naming_series`,
`is_return` and `amended_from` separately. Retrying an existing Draft/submitted credit reopens it;
it does not renumber it. Existing documents retain their names.

See [D2B numbering acceptance](TEST_PACKAGE_D2B_CUSTOMER_RETURN_ACCOUNTING.md#10-native-v15-credit-return-numbering).
A return rule skipped on a development site is not reproduced or proven fixed by offline checks.

The dialog includes **Create Custom Credit Note**. Its initial choice is controlled by **CFG Kanban
Settings → Customer Return Workflows → Use Custom Credit Note by Default** (initially off). Enable
and Save that setting to precheck new dialogs; accountants may still change each decision. The
preselection is available only for an installed, migrated and permitted custom DocType. Existing
Drafts and recorded requests keep their original target. Check it to create the
site's separate **Credit Note** Draft instead of the initial Sales Invoice Return. The choice is
available only with the optional DocType, migrated trace fields and Credit Note Read/Create access.
Its own defaults/Naming Rules control numbering; no app-owned Credit Note prefix is introduced.
Existing active credit documents are reused or rejected as conflicts, rather than converted.

The supplied custom Credit Note controller creates a Draft Sales Invoice Return when the accountant
submits the custom Note. **Final Credit Document** retains that Note; **Accounting Sales Invoice
Return / Status** tracks the generated native invoice separately. **Accounting Status stays Credit
Pending until the native invoice is submitted.** Use **Open Accounting Sales Invoice Return** to
review/post it. Cancel or explicitly discard that native document before cancelling the custom
Note. Its normal ERPNext numbering, tax/e-Invoice and permission rules remain authoritative.
Repeated Item/UOM source rows are rejected by the custom path because its existing controller
cannot distinguish them; the default standard return path remains available for such invoices.
See [the optional Credit Note setup guide](USER_GUIDE_CUSTOM_CREDIT_NOTE_RETURNS.md).

On valid ERPNext submission, the Return Case becomes `Accounting Completed` / `Completed`. The
submission hook blocks Company, Customer, source, Update Stock, Item or quantity divergence. If the
submitted return is cancelled, the case reopens to `QC Completed - Accounting Pending`, records the
cancellation and increments its internal accounting revision so one controlled replacement Draft
can be prepared. `No Credit` creates no Sales Invoice Return and changes the case to `Accounting
Completed` / `No Credit Approved`; an active credit Draft must be cancelled before No Credit can be
chosen.

Package D2B is an accounting handoff only. Accepted goods still remain in inspection custody; a
separate controlled stock-disposition function posts quarantine, rework, disposal or accepted-stock
movement in ERPNext as described below. CFG Kanban Core does not depend on the external `bagos_changes` custom **Credit
Note** DocType. The driver-facing **CFG Temporary Return Note** remains the non-tax custody record,
and the final credit is a standard ERPNext Sales Invoice Return.

### Accepted return physical-stock disposition (Package D2C)

After QC completion, a **Stock Manager**, **Quality Manager**, or **System Manager** opens the **CFG
Kanban Return Case** and selects **Stock → Prepare Stock Disposition**. A Warehouse receipt also
requires Stock Entry Create permission. Accounting may still be pending: the accounting and physical
tracks are independent, and the case closes only after both are complete.

Every **QC Accepted Qty** must be conserved across one or more rows in **Accepted Quantity
Dispositions** (`disposition_lines`). Multiple rows may reference the same intake row to split its
quantity. Select one exact **Physical Disposition** (`disposition`) per split:

- `Receive to Quarantine` — receive into a non-group quarantine Warehouse;
- `Receive for Rework` — receive into a non-group rework Warehouse;
- `Return to Available Stock` — receive into an approved available-stock Warehouse;
- `Dispose Without Stock Receipt` — record controlled physical disposal without adding ERP stock.

Receipt choices require **Target Warehouse** (`target_warehouse`) in the Return Case **Selling
Company**, an approved **Valuation Rate** (`valuation_rate`), and **Disposition Reason** (`reason`). A
zero rate is allowed only when the ERPNext Item explicitly permits zero valuation. Disposal requires
a reason and must not have a Warehouse. **Overall Disposition Decision Notes** are also mandatory.
The server rejects missing/excess quantities, another case's row, wrong-Company/group Warehouses,
invalid rates, or any split total that differs from the accepted quantity.

When any split requires receipt, CFG Kanban creates one Draft `Material Receipt` Stock Entry. It
contains only receipt splits; disposal splits are excluded. **Customer Return Case**
(`cfg_return_case`) and the immutable disposition-row identities tie every Stock Entry Detail back to
the decision. The Stock Manager completes any ERPNext v15 Serial/Batch Bundle requirements and
submits the entry. Before submission, ERPNext stock does not change. The submit guard prevents
changes to Company, Stock Entry Type, Item, controlled quantity, Warehouse or approved valuation
rate. Submitted ERP feedback marks receipt rows `Posted`, disposal rows `Disposed`, and **Stock
Disposition Status** (`disposition_status`) `Completed`.

If every split is `Dispose Without Stock Receipt`, the decision completes without a Stock Entry or
Stock Ledger Entry. A linked Draft Material Receipt can be removed only through **Stock → Discard
Return Material Receipt Draft** with an audit reason; then a corrected decision may be prepared. A
submitted Material Receipt cancellation uses ERPNext's normal cancellation control, reverses its
stock effect, increments **Disposition Revision**, and reopens the physical track for one controlled
replacement.

The combined Return State is intentional:

- stock complete while accounting is pending: `QC Completed - Accounting Pending`;
- accounting complete while stock is pending: `Accounting Completed`;
- accounting and stock complete: `Closed`.

### End-of-route vehicle stock reconciliation (Package D3)

Use D3 at route opening and route closing for each Company-specific lorry Warehouse. The physical
lorry may be shared, but every Company Warehouse has its own ERP stock balance and therefore its own
`CFG Kanban Route Reconciliation`.

1. On the operator's **CFG Kanban Operator Profile**, add **Logistics Reconciliation** and permit
   Start and Complete. Give Supervisor Override only to supervisors who may cancel a count.
2. In **Logistics Operator Panel**, identify the operator and select **Route Stock Count**. Select
   the exact **Company-specific Vehicle Warehouse** (`vehicle_warehouse`). The app records **Opening
   Snapshot On** (`period_start`) and each Item/Batch **Opening ERP Qty** (`opening_qty`) from
   submitted ERPNext Stock Ledger Entries. Only one open count is allowed per Warehouse.
3. At route end select **Start Tag Count Scanning**. Scan every activated Stock Tag physically in
   that Warehouse. A reusable-container scan expands its currently loaded Stock Tags; do not scan
   those child tags again. A contained tag must be counted through its container. Duplicate, empty,
   unactivated, wrong-Company, and wrong-Warehouse tags are rejected. If a counted tag's quantity,
   Warehouse, identity state, or container membership changes, evaluation requires it to be removed
   and rescanned.
4. Stop scanning and select **Enter Loose / Untagged Count**. Select **Add Row**, choose **Item**
   and **Batch** if applicable, then type the counted quantity in the visible **Physical Qty**
   column, using the Item's stock UOM. Repeat for each Item/Batch and select **Save Loose Count**.
   Reopening retains saved loose quantities. Enter only physical quantity not represented by a
   scanned tag; do not copy the expected ERP balance. This lets ERP-only stock participate without
   forcing physical tagging.
5. Select **Evaluate against ERPNext**. The server refreshes submitted ERP stock at **Final Count
   Evaluated On** (`period_end`). For every Item/Batch it records:

   ```text
   Opening ERP Qty + Net ERP Movement = Expected Closing Qty
   Scanned Tag Qty + Loose / Untagged Qty = Physical Counted Qty
   Physical Counted Qty - Expected Closing Qty = Variance Qty
   ```

6. A zero variance changes state to `Ready to Close`. Select **Close Balanced Route**. The immutable
   record stores closing operator/time, and every exact scanned tag receives **Last Reconciled On**.
   Closure is blocked while that Company/Warehouse still has an unfinished Customer Delivery
   Session or physically open Movement Manifest.
7. Any variance changes state to `Variance` and creates a Critical `CFG Kanban Exception` with type
   `Route Stock Variance`. The app does not make a Stock Entry or alter Handling Unit quantity.
   Recount the physical stock, or let an authorized stock user post the correct ERPNext adjustment.
   Evaluate again. After balance is restored, closing requires **Recount / Resolution Notes**
   (`resolution_notes`) and may link **ERP Correction Document Type**
   (`correction_reference_doctype`) plus **ERP Correction Document** (`correction_reference`). The
   linked Exception becomes Resolved.
8. Use **CFG Kanban → Route Reconciliations** for audit and print **CFG Route Reconciliation
   Report**. It shows opening, ERP movement, expected, tagged, loose, counted and variance quantities
   plus the exact tag list and resolution evidence.

Counting is observational. ERPNext submitted stock documents remain authoritative. Never create a
fake Kanban ledger movement or delete delivery history merely to force a zero variance.

**Correct Wrong Delivery Note:** Retrieve the completed Delivery Session and select **Correct Wrong
Delivery Note**. The exact submitted Delivery Note is mandatory and reversal quantities cannot exceed
its remaining delivered rows. CFG Kanban creates only a Return Delivery Note against that DN. The
site controls Draft versus auto-submit and the selling-company return Warehouse. If a submitted Sales
Invoice already references the DN, the panel raises Accounting Attention and forcibly retains the
Return DN as Draft; accounting must be corrected separately before ERPNext permits final posting.

### CFG Kanban Tag Range Registry

Use this DocType for a controlled block of preprinted tags that already exists physically. One
registry can cover thousands of labels without creating thousands of database rows.

Example configuration:

| Screen field | Example | Meaning |
|---|---:|---|
| **Range Registry Code** (`registry_code`) | `FZD-STK-1000-1999` | Human-readable registry name |
| **Issuing Company / Number Namespace** (`issued_company`) | Manufacturing Company | Permanent issuer of the printed number series |
| **Printed Prefix** (`prefix`) | `FZD-STK` | Exact, case-sensitive characters before the number |
| **Starting Number** (`start_number`) | 1000 | First permitted main tag |
| **Ending Number** (`end_number`) | 1999 | Last permitted main tag |
| **Number Width** (`number_width`) | 4 | Required fixed number width, including leading zeroes |
| **Child Separator** (`child_separator`) | `-` | Separator before a detachable child number |
| **Detachable Child Count** (`child_count`) | 5 | Permits `FZD-STK1000-1` through `FZD-STK1000-5` |

After Save, verify **First Main Tag**, **Last Main Tag**, **Total Main Tags**, and **Potential Main +
Child Identities**. The app rejects overlapping or nested registry namespaces that could make one scan
ambiguous. One registry is limited to 100,000 main tags and twenty children per family.

An unused code inside an active range resolves as **Tag Range Candidate**. Lookup is read-only: it
does not create a Tag Family, Handling Unit, stock, or ledger entry. The first controlled Handling
Unit Save locks the registry row, creates that one exact **CFG Kanban Tag Family** plus its child
identities, and activates only the scanned identity. This makes repeated scans and simultaneous
activation idempotent while preserving the existing exact-family lifecycle.

After the first family is materialized, the prefix, range, width, separator, child count, and issuing
Company are immutable. Deactivate the old registry and create a new one for a changed print series.
Do not delete a used registry. **Materialized Tag Families**, **Last Materialized Tag Family**, and
**Last Materialized On** provide the audit summary; the form button opens the exact created records.

The issuing Company is the permanent identity namespace. It does not change during intercompany
handover. The Handling Unit's **Inventory Company** and **Current Warehouse** change only after
submitted ERPNext Delivery Note/Purchase Receipt feedback confirms the movement.

### CFG Kanban Tag Family

Enter **Preprinted Main Tag Code** (`family_code`), **Detachable Child Count** (`child_count`, zero
to twenty), and **Issuing Company / Number Namespace** (`issued_company`). The app registers the
visible main identity and numbered child identities and also creates hidden internal UUID aliases.
Example: `MFG-STK1000`, `MFG-STK1000-1` through `MFG-STK1000-5`. Both a printed barcode and QR may
carry the same visible code. The UUID does not need to exist on the physical tag.

Visible codes are unique across the whole ERP site. Use a controlled issuer/company prefix for
each number series, as logistics companies do with waybill numbers. The issuing Company remains
fixed while **Inventory Company** may change through later intercompany handover. Use an exact Tag
Family for a one-off or exceptional code. For a large serial block use **CFG Kanban Tag Range
Registry**; do not import every unused family. Child identities are generated automatically from
`child_count` in either workflow.

The printed number is an identity, not a password. Scanning it never bypasses the active operator
session, authorization, route/company validation, lifecycle rules, idempotency, or ERPNext stock
confirmation.

When a Handling Unit uses a registered family code, the matching identity is activated and cannot
be reused. A child Stock Tag requires a parent Handling Unit and transfers its starting quantity
from that parent through the immutable ledger.

### Extended CFG Kanban Handling Unit

**Tag Kind** (`tag_kind`) is Main Stock Tag, Child Stock Tag, or Reusable Container. Relevant new
fields include **Tag Family**, **Parent Handling Unit**, **Root Handling Unit**, **Child Index**,
**Inventory Company**, **Current Warehouse**, **Physical Custodian / Vehicle**, **Packing
Timestamp**, **Expiry Date Snapshot**, **Identity State**, **Movement State**, **Quality State**, and
the read-only original/current/reserved/available quantity caches.

A Stock Tag cannot be activated without Inventory Company and Current Warehouse. After activation,
these fields are not ordinary editable planning fields: ERPNext stock feedback and controlled
logistics movements own their changes. For a legacy Stock Tag that was saved with a blank warehouse,
use **Kanban Actions → Assign Initial Warehouse**. The recovery requires a reason, validates that the
Warehouse belongs to the Inventory Company, confirms sufficient ERPNext Item/Batch stock, and writes
an auditable location ledger event. It cannot be used to relocate an already assigned or reserved
tag.

The future destination is deliberately not fixed on the Handling Unit. Select a directional
**Logistics Route** when creating the Manifest; its source and destination Company/Warehouse values
are snapshotted onto that Manifest. The destination may remain undecided before the Manifest is
created, but it must be selected before dispatch is confirmed because ERPNext Delivery Note and
Purchase Receipt construction requires an unambiguous destination. Do not wait until Manifest close
to decide it.

A Reusable Container may exist without a production Cycle, Item, or opening quantity. It must be
loaded through controlled ledger events. Existing production Handling Units retain their internal
UUID aliases and old scan state; migration adds the new identity/state fields and an opening ledger
balance without deleting history. Scan resolution accepts the visible code first and old UUID
aliases second, so previously printed labels continue to work.

### CFG Kanban Handling Unit Quantity Ledger

Ledger rows are system-created, read-only, non-deletable, and idempotent. Do not create or edit them
from Desk. Current, reserved, and available quantities can be rebuilt from their signed source and
destination deltas. Package B uses these rows to reserve Manifest quantities and audit the
intercompany location/ownership transition.

### Kanban Operational Inventory Balance report

Open **CFG Kanban → Operational Inventory Balance** when a combined quantity is required rather
than one row per physical tag. The report groups active Handling Units by Inventory Company,
Current Warehouse, Item, Stock UOM and Process Certificate Set and displays:

- **Total Quantity** — combined current quantity across all included tags;
- **Reserved Quantity** — quantity committed to open controlled transactions;
- **Available Quantity** — total quantity currently free for another transaction;
- **Released Available** and **Hold / Restricted** quantities; and
- the number of physical tags included in the balance.

Certificate columns show the posted **Process Certificate Set**, its readable codes, and its posting
status. An open consolidated Certificate Process adds a separate **Pending ERP Consolidation** row
with **Pending Output Tags** and **Pending Certificate Qty**. This provisional quantity is visible
for floor control but is deliberately zero in Total, Reserved, Available and ERP Actual columns, so
one physical quantity is never counted twice before the final Repack is submitted. Filter by
**Process Certificate Set** and **Certificate Posting Status** to audit posted or pending state.

For an ERP stock Item the report also displays **ERP Actual Qty**, **All Active Tagged**,
**Untagged ERP Qty**, and **Tagged Excess**. These columns are the stock-adoption control:
`Untagged ERP Qty = max(ERP Actual Qty - all active tagged quantity, 0)`. A positive Tagged Excess
is an exception that must be investigated; it is not another source of stock.

The default **Inventory Control Mode** is **Kanban Operational Inventory** for Items whose ERPNext
**Maintain Stock** setting is disabled. Select **ERP Stock** for certificate-controlled native stock
Items, or clear the filter to review both modes. When all displayed rows use one UOM, the report
header also shows combined Total, Reserved, Available and separately labelled Pending Certificate
quantities. It deliberately does not combine unlike UOMs.

The default **Display Mode** is **Summary**. Select **Tag Detail**, or click **View Tags** beside an
**Active Tags** count, to list the exact active physical identities behind that balance. Drill-down
retains the current Inventory Control and Quality filters and narrows Company, Warehouse, Item and
UOM to the selected summary row. Each detail row begins with the human-readable **Container / Tag
Label** and the **Physical Scan Code**. For a manufactured fill inside a permanent Production
Output Container, the label comes from that container's **Permanent Container / Compartment
Reference** (falling back to its description or scan code), while **Physical Container** links to
the permanent container record. **Audit Identity Code** deliberately retains the immutable internal
fill identity such as `VCONT-...`; it is audit evidence and is not the operator-facing container
name. The remaining columns include Batch, current/reserved/available quantities, Quality,
Movement State, Custodian/Vehicle, immediate source/destination, last reconciliation and last scan
time. Use **Summary View** to return. Empty, Void and Replaced identities are not counted as Active
Tags. Give permanent output containers clear references such as `Container 1` and `Container 2` so
the report remains readable without weakening the unique audit identity.

### Tag finished goods that already exist in ERPNext

Use this procedure only when finished stock is already posted in ERPNext but has no physical CFG
Stock Tag. It creates identity and audit evidence; it never creates stock or records new production.

Prerequisites:

1. Register an active main-tag family or an active **CFG Kanban Tag Range Registry**.
2. Create and print a permanent **Warehouse Operations** Location Card for the exact Warehouse.
3. Assign **Stock Adoption** responsibility to the operator. A supervisor who may allocate the
   adopted tag to a Cycle also needs **Supervisor Override** permission.
4. ERPNext must show positive actual stock in that Company/Warehouse. Batch- and serial-controlled
   Items require their exact Batch and Serial Numbers.

Operator procedure:

1. Open **CFG Kanban → Logistics Operator Panel** and identify the operator.
2. Scan the Warehouse Operations Card. Select **Tag Existing ERP Stock**.
3. Select the finished Item and, when required, its exact Batch. Read the displayed **ERP Actual
   Stock**, **Already Active under Tags**, and **Available for New Tagging** values.
4. Scan one unused preprinted main tag, enter the physical quantity, Handling Unit Type, packing
   timestamp, expiry snapshot when applicable, and the reason why this stock was not already tagged.
   Enter only the quantity physically contained under that one tag. It may be lower than
   **Available for New Tagging**. Repeat the procedure with another unused tag for every remaining
   pallet, basket or container. For a serial-controlled Item, enter exactly one Serial Number per
   unit.
5. Confirm the physical Item, Batch, Warehouse, tag and quantity. The app locks the ERP Bin and
   matching Handling Units, recalculates the untagged balance, creates **CFG Kanban Stock Adoption**,
   activates the Handling Unit and posts one immutable quantity-ledger event.

The same retry event cannot create a duplicate adoption. A tag cannot be adopted if it is already
active, outside an active registered range, or would make active tagged quantity exceed ERP stock.

**ERPNext v15 batch compatibility:** preview and confirmation share
`cfg_kanban.services.stock_adoption._erp_balance`. It detects the installed
`get_batch_qty` signature and supplies `ignore_reserved_stock=True` only when supported.
On older v15 (including 15.65.1), the supported availability API still deducts reservations;
adoption instead combines ERPNext's posted Bundle and legacy direct-Batch ledger readers
for the exact Item/Warehouse/Batch and current stock-level scope. ERP reservations do not
reduce the actual quantity used for tagging and remain intact. Batched adoption never
uses warehouse-wide `Bin.actual_qty`; the unbatched Bin path is unchanged. Newer calls
retain supported actual-balance options and use the same posted-ledger fallback for POS
commitments. No Stock Entry or broader permissions are introduced.
[Compatibility evidence, 45 / 35 / 10 tests and pending native dev acceptance](STOCK_ADOPTION_V15_COMPATIBILITY.md).

An authorized supervisor may select an eligible Cycle while adopting, or later allocate the adopted
record through the controlled API. Allocation is limited to a Production Master using **Stock
Replenishment**, the same Company, Item, Stock UOM and destination Warehouse, an open Cycle without
a Work Order, and the remaining Cycle target. The entire tag is reserved; split it first when only
part is required. Make-to-Order Cycles reject existing-stock allocation. Allocation updates the
Cycle's **Existing Stock Allocated Qty** and status but deliberately does not update Actual Good Qty,
Job Cards or ERP production. Release the allocation with a mandatory reason before using the tag for
another purpose.

Desk audit is available at **CFG Kanban → Existing Stock Adoptions**. The Handling Unit retains
**Origin ERP DocType = CFG Kanban Stock Adoption**, and the Event History and quantity ledger retain
the operator, session, balance snapshot and reason.

### Remote Dispatch Approval in the Supervisor Action Centre

Open **CFG Kanban → Production Supervisor Action Center** (page
`/app/kanban-supervisor`). Select **Signal Type = Dispatch Approval**. It also
appears under **All**. These signals are live projections of
**CFG Kanban Dispatch Plan** occurrences in `state = Awaiting Approval`; no
additional CFG Kanban Signal or transaction is created. The ordinary **Open
Signal List** continues to list its existing replenishment/withdrawal Signals.

Identify a **CFG Kanban Operator Profile** using its operator credential/PIN or
camera. An existing valid Supervisor login is reused. The profile must have
`kanban_role = Supervisor`, **Can Override** (`can_override`) and either the
Plan's `dispatch_responsibility` in **Responsibilities**, or authorised
**View All Responsibilities** (`view_all_responsibilities`). The server checks
the current Employee identity on every list, review and approval request.

For a limited ERP user with **Kanban Terminal**, a System Manager configures the
Company's **CFG Kanban Permission Bridge**:

1. Keep `enabled` checked and select the existing dedicated **Private ERP
   Execution User** (`execution_user`).
2. Check **Enable Supervisor Dispatch Approval Bridge**
   (`allow_dispatch_approvals`; default off).
3. In the supervisor's Operator Profile, assign a current `erp_bridge_roles` row
   for that exact Company. If **Responsibility** is specified, it must match the
   Dispatch Plan responsibility. Operation/Workstation-specific rows do not
   authorise this office action, which has no production execution context.
4. The selected mirrored role must have **Read** on **CFG Kanban Dispatch Plan**
   and **Company**, including the approved review fields and child-line fields.
   The execution user must have native Read on the exact Plan and Company.
   Generic DocType Write is not needed: approval is the existing controlled
   Kanban transition authorised by Override. No roles are assigned to the
   terminal user automatically. Company User Permissions remain an upper bound.

Native ERP supervisors and mirror-only terminals can use the same enabled
Company. For each Plan, a current matching mirrored role takes precedence and
must pass all existing role, field and private-executor Read checks. Its denial
is never retried using broader native rights. If there is no current matching
mirror (including no rows, another Company/responsibility, expired dates or a
disabled role), the actual HTTP ERP login may use its own native Read on the
exact Plan and Company. Native field permissions and ordinary linked Employee
restrictions still apply. The queue/review displays **Native ERP User** or
**Mirrored ERP Roles** as the permission mode. The bridge checkbox is not a
requirement for native access; it enables the scoped mirror path.

Both paths require the validated active supervisor Employee, Override and Plan
dispatch responsibility (or authorised View All). Company User Permissions
remain an upper bound. Every list/review/approval rechecks the applicable rights;
an already-open dialog does not retain revoked access. Native routing is limited
to the actual HTTP terminal login, not a private worker, paired-mobile execution
or another permission bridge actor. Opening the page with **Kanban Terminal**
does not reveal legacy manager queues or grant direct DocType/report access.

The dispatch cards show Company, Plan, linked Office Trip if present, customer,
warehouses, required date, priority, submitted time and permission mode. **Find**
searches Plan/Trip/Sales Order/customer/Company/warehouse/business-label text;
**Priority** filters the dispatch queue. Plans are ordered oldest submitted
first with stable creation/name tie-breakers. Pages scan 30 candidates, return
only permitted rows, and offer **Previous/Next**; **Dispatch approvals (page)**
is the current displayed count, not a whole-site total.

Choose **Review / Approve Plan**, verify the dated context and each Item, Batch,
requested quantity and Stock UOM, then **Approve Plan** in that dialog. The
server locks the Plan, rechecks all authority and compares the reviewed facts
with the current Plan. Changed quantities, policy or other review facts require
closing and reviewing again. Duplicate submissions or two approvers serialize
on that Plan and append one **Dispatch Plan Approved** Event. The Plan retains
`approved_by_operator`, `approved_operator_session` and `approved_on`; the Event
retains the actual terminal user and request token. It disappears from the
pending queue after approval. No stock is reserved, loaded or posted by this
approval; physical logistics checks remain in their existing actions.

Thirty-second background refresh does not extend operator inactivity. Review
and credential entry pause refresh; errors remain visible, retain the current
operator login and allow a deliberate retry. Navigation/user switching discards
stale client responses. TV and paired-mobile credentials gain no new write API.
Run [the dedicated acceptance guide](TEST_SUPERVISOR_DISPATCH_APPROVAL.md)
after the owner deploys matching code, Page/DocType metadata and assets.

### Dispatch Stock Reservation with mirrored Item permissions

A Stock Tag scanned into a Plan's picking mode calls
`cfg_kanban.services.dispatch_planning.reserve_dispatch_tag`; it is a reservation,
not just a read-only tag lookup. The non-Batch ERP stock check previously called
ERPNext `get_stock_balance`, which explicitly requires native Item Read. A
mirrored Item role alone did not reach that native utility.

A System Manager may opt the Company into **CFG Kanban Permission Bridge →
Enable Dispatch Stock Reservation and Loading Bridge** (`allow_dispatch_reservations`,
default off). This is separate from `allow_dispatch_approvals`, Driver Route and
Mobile Logistics switches. In the picking employee's active Operator Profile,
configure a current Company-scoped **Mirrored ERP Roles** (`erp_bridge_roles`)
row and the Plan's **Dispatch Responsibility**. An explicitly scoped role row
must match that responsibility; operation/workstation-specific rows do not
cover this office/logistics reservation context. The operator needs **Can
Start**; Supervisor/Override is not required for routine reservation.

The selected mirrored roles and dedicated private execution user need Read on
the exact **CFG Kanban Dispatch Plan**, **Company**, **Warehouse**, **Item** and,
for tagged stock, **CFG Kanban Handling Unit**. A Batch requires **Batch** Read.
Required parent/child/input fields must also be readable. The adapter enforces
terminal Company User Permissions, current Employee/session/profile identity,
role dates/active state, Plan responsibility, exact saved line, source
Warehouse/Company, Item/Stock UOM and optional Batch. A disabled, group or foreign
source Warehouse is refused. No Role, User Permission or generic DocType Write
is granted to the terminal. An enabled bridge never silently falls back to
native rights after its mirror check fails.

The adapter is internal to these locked Plan reservation endpoints, not a new
browser Item catalogue or stock-balance API. For a non-Batch stock Item it calls
the same ERPNext `get_previous_sle` quantity source used by `get_stock_balance`,
with a locking current read after the existing Bin/Plan/tag locks. It returns
only `qty_after_transaction`, never valuation or stock value. Batch stock uses
the existing exact `get_batch_qty` calculation; non-stock operational inventory
retains its existing Handling Unit balance. The untagged reservation keeps its
current locking ERP/bundle/commitment calculation and receives the same bridge
authority checks.

The existing foundation comparison still rejects insufficient ERP quantity.
Tag availability, requested quantity, whole-UOM/serial requirements, prepared
commitments, expiry/QC, conflict checks, idempotency, Allocation/ledger writes
and actual operator/session/terminal Event audit remain in the original
reservation workflow. Approval, stock reservation and ERP posting remain
separate actions. The loading stock checks described below share this adapter;
other callers of `assert_erp_stock`, public ERP balance queries and direct
Item/Warehouse forms retain their native checks.

After the owner's normal migration/build/reload, enable this switch, verify the
input Read matrix and retry the same picking scan. A rolled-back permission
failure needs no stock adjustment. Keep the original request token for an
uncertain response. Use [the dedicated setup and regression guide](TEST_DISPATCH_STOCK_BRIDGE.md)
to record live limited-account, Batch/serial, two-tablet and audit checks.

### Loading Manifest stock checks with mirror-only ERP terminals

The stock bridge also covers **Kanban Logistics → scan goods onto a loading
Manifest → Prepare**. These are separate from picking a Dispatch Plan. Earlier
reservation-only code left their `assert_erp_stock` calls under the ERP login's
native Item permission, even when the operator's mirrored role could read Item.

On the source Company's **CFG Kanban Permission Bridge**, keep **Enabled** and
**Enable Dispatch Stock Reservation and Loading Bridge** checked. The internal
field remains `allow_dispatch_reservations`; previously saved values are
preserved. Configure each source Company separately. Selection uses the saved
Plan/Manifest source Company, never the ERP user's default Company.

For route-based Manifests, the adapter binds the exact active Logistics Route,
its saved source/destination Companies and Warehouses, source Item/Stock UOM,
optional Batch and tag. It requires the current route Dispatch Responsibility
(or authorised Supervisor View All), a valid operator session and current
mirrored/company/field Read. Include Read on **CFG Kanban Movement Manifest**
and the existing Company/Warehouse/Item/Handling Unit/Batch inputs in both the
mirrored matrix and private executor's native rights. Route configuration is
server-validated policy, not a client-selected role or user. Each contained tag
gets the same source-bound check when scanning a reusable container.

Scans use **Can Start**. Prepare uses **Can Complete**; it does not require Start
again from a completion-only operator. ERP stock shortages and existing tag
QC, identity, reservation, container membership and physical quantity controls
continue to reject work. New failures still roll back with the normal request.

Plan-linked E3 lorry claim, physical scan and Prepare likewise recheck the exact
saved Allocation/Plan line and Manifest relationship through the same stock
reader. Read on **CFG Kanban Dispatch Allocation** and its required fields is
needed there. Untagged loading keeps its ERP/tag/commitment comparison while
using an authorised quantity source. Revocation is checked at each new stock
read/loading confirmation; no browser credential is elevated or cleared.

Existing reviewed mobile/private-worker operations retain their current native
executor and mirror gates. ERP command creation/submission, recovery and other
unadapted operations retain their separate permissions. This stock-read adapter
is not a universal Logistics bridge. The limited shared ERP user does not need
`CFG Driver Route Operator` merely to pass these covered loading stock checks.
All scanner/touch actions, printable commands, request tokens, audit actors and
safe refresh behavior remain in their existing workflows.

After the owner's normal migration/build/reload, remove any temporary native
Driver Route Operator grant through normal user administration and test with
the terminal's intended native role set. Verify the original failure by scanning
the same eligible tag on a test loading Manifest, then Prepare. Follow
[loading acceptance](TEST_DISPATCH_STOCK_BRIDGE.md#loading-manifest-extension--12-december-2026)
for multi-company, container, shortages, revocation and Plan E3 checks. Native
Bench, MariaDB concurrency and physical-device acceptance remain site work.

### Dispatch Control E1–E3 — Plan, reservation, late lorry claim and loading

The separate **CFG Dispatch Control** workspace contains manager-facing policy, open Dispatch Plans,
reservation audit and existing logistics execution records. E1 adds the permanent entry card and
profile launcher. E2 adds controlled planning and picking reservation. E3 reuses the existing
Movement Manifest and ERP gateway for late lorry claim, physical loading confirmation and one
controlled same-Company direct Material Transfer. Customer fulfilment remains E4.

Manager setup:

1. Create a **CFG Kanban Card** with **Card Type** = `Location Card`, **Location Purpose** =
   `Dispatch Operations`, the exact **Current Warehouse**, and a human-readable **Location
   Reference**. Save and print **CFG Dispatch Operations Card** from **Print Kanban**.
2. Create an active **CFG Kanban Dispatch Profile**. Set the permanent card, matching Company and
   Source Warehouse, operator-facing label/instructions, Plan Type, Fulfilment Mode, destination,
   tag/FIFO policy, approval/proof policies, and an active Dispatch Responsibility.
3. Assign that Responsibility to the applicable Operator Profiles. Lower **Launcher Priority**
   values appear first. A Profile revision increases when its controlled policy changes.

Operator use:

1. Identify the operator in **Logistics Operator Panel**.
2. Scan the permanent Dispatch Operations card.
3. The panel shows only active Profiles and open Plans for that exact card, Company, Warehouse, and
   one of the operator's Responsibilities. If exactly one Profile is eligible it is marked
   **Recommended workflow**. When no open Plan is waiting, its Plan form opens automatically; the
   operator must still enter and deliberately submit the request. Existing open Plans remain the
   first choice. With multiple eligible Profiles, select **Create Dispatch Plan** on the correct
   business-language choice.
4. Select **Review** to inspect policy or **Create Dispatch Plan**. For **Customer Order**, select
   the Customer Site, optional submitted Sales Order, required date, priority and Item quantities.
   For **Open Route Stock**, select route or territory, trip date, priority and Item quantities.
5. Submit the Draft. A Profile with **Supervisor Approval Required** enters **Awaiting Approval**;
   a scanned operator with Override authority selects **Approve Plan**. Otherwise it becomes
   **Approved** immediately.
6. For each line, select **Scan Tagged Stock** and scan an active released Stock Tag in the exact
   Company/Warehouse/Item/UOM and optional Batch. Or select **Reserve Untagged** and enter a quantity
   verified against ERPNext stock. The line shows up to five FIFO/FEFO tag suggestions from the
   snapshotted Profile policy; these guide picking but do not bypass exact scan validation. A Mixed
   Profile accepts both. Full reservation changes the Plan to **Ready for Vehicle**; partial
   reservation changes it to **Picking**.
7. Use **Release** with a reason to undo one reservation. Use **Cancel Plan** with a reason to release
   every active reservation and preserve all Plan, Allocation, ledger and Event audit records.
8. For **Vehicle Delivery**, configure the Profile with an active same-Company **Direct Transfer**
   Internal Warehouse Transfer route. The source must match the Profile source Warehouse. Mark each
   lorry Warehouse as **Is Vehicle Warehouse**, give it a unique **Vehicle Reference**, and print a
   **Warehouse Operations** Location Card for that exact Warehouse.
9. When a Plan is **Ready for Vehicle**, open it and select **Scan Lorry Card to Claim**, then scan
   the actual lorry card. Alternatively, scan the lorry card first and select the correct entry under
   **Ready Loads for this Lorry**. The atomic claim creates one linked loading Manifest and locks the
   lorry Warehouse as destination; it still does not move ERP stock.
10. Open the loading Manifest. Select **Start Tag Loading Scan** and scan every exact reserved Stock
    Tag as it enters the lorry. For a reserved untagged line, physically pick/verify it and select
    **Confirm Physical Pick**. A partly reserved physical tag is rejected; split/repack the exact
    Plan quantity before vehicle claim.
11. After all lines show physical loading confirmed, return to safe lookup mode and select
    **Confirm Loading / Prepare Dispatch**. The Plan becomes **Ready to Dispatch**.
12. Select **Confirm Dispatch**. The ERP gateway creates the exact Material Transfer. With automatic
    submission enabled, submitted ERP feedback moves tagged identities to the lorry Warehouse,
    clears reservations and closes the Plan as **Loaded**. With automatic submission disabled, the
    Plan remains pending until the controlled Stock Entry is submitted and feedback is received.
13. Before any ERP document exists, an Override-authorized supervisor may cancel the linked
    Manifest with a reason. This retains the cancelled Manifest, returns the Plan to **Ready for
    Vehicle**, resets the active Allocation loading flags and vehicle claim, and preserves the E2
    stock reservations so another lorry may claim it. The cancelled Manifest retains the earlier
    loading evidence as audit. After ERP creation/posting, use controlled recovery instead.

E2 reservation still does **not** move stock. Tagged reservation changes only the Handling Unit
reserved balance through the immutable quantity ledger. Untagged reservation creates an audit
Allocation after deducting active tagged balances and other active untagged Plan reservations from
the ERPNext balance. E3 supports ERP-stock Items and Direct Transfer to a Company-specific lorry
Warehouse. Goods in Transit remains optional E6, and customer Delivery Note/proof execution remains
E4.

Run [the E1 launcher test](TEST_DISPATCH_E1_PROFILE_LAUNCHER.md) first, then
[the E2 Plan and Reservation test](TEST_DISPATCH_E2_PLAN_RESERVATION.md), followed by
[the E3 Vehicle Claim and Loading test](TEST_DISPATCH_E3_VEHICLE_LOADING.md).

### Intercompany Movement Manifest — exact operating procedure

The dedicated page is **CFG Kanban → Logistics Operator Panel** (`/app/kanban-logistics`). It accepts
a fixed keyboard-wedge scanner in **Logistics Scanner**, or **Scan with Camera** on a phone/tablet.
The preprinted value such as `MFG-STK1000` is scanned directly; no printed UUID is required.
The Production Operator and Service Task panels both provide a visible **Logistics Panel** link and
reuse the same active operator session.

The scanner is read-only by default. In **Tag lookup ready** mode, scanning a Stock Tag displays its
Item, Batch, live quantity cache, Company, Warehouse/custodian, lifecycle, last movement, and related
Manifest history. It opens the most relevant authorized Manifest in view-only mode but does not add,
reserve, dispatch, or receive anything. A transaction can occur only after the operator explicitly
selects **Start Dispatch Scanning** or **Start Receipt Scanning** for the displayed Manifest. Opening
another Manifest, switching operator, refreshing, or selecting **Stop ... Scanning** returns to safe
lookup mode.

The Logistics Operator Panel uses the same lightweight 15-second live revision check. An unchanged
check returns only an opaque revision marker; it does not reload Manifest lists or the page. When a
Manifest, linked ERP document, Delivery Session, Return Case, internal transfer, or route count
changes, the panel refreshes the relevant list and currently open work in place. A persistent
scanner message and blue alert tell the operator that a Supervisor or parallel operator changed the
work. Transaction scan mode is preserved, and polling pauses while a confirmation or data-entry
dialog is open. Background checks do not extend the operator inactivity timeout. If another update
makes the currently armed dispatch/receipt mode invalid, the panel safely returns to lookup mode.
The safety check is repeated after every background request, not only when polling begins. A popup,
tag scan, button/keyboard interaction, frozen ERP action, or operator-session change that occurs
mid-request prevents that response from changing the visible Manifest or scanner state. Its revision
is deliberately left pending for the next safe polling interval, and live refresh never claims the
scanner focus.

Selecting an entry under **Open Movement Manifests** or **Recently Completed** loads the Manifest
into the active-work card and automatically scrolls that card below the sticky scanner header. The
card receives a short blue highlight and the scanner status confirms **Manifest loaded**. This jump
occurs only for the operator's deliberate list selection; background live refresh continues to
preserve the operator's current scroll position.

Prerequisites:

1. Create and activate the directional **CFG Kanban Logistics Route** with both Companies,
   Warehouses, intercompany Customer/Supplier, selling/buying Price Lists, and dispatch/receipt
   Responsibilities.
2. Give the operators a valid **CFG Kanban Operator Profile**, the applicable Responsibility, and
   Start/Complete permissions. Cancellation also requires Override permission.
3. The Stock Tag must already be an active **CFG Kanban Handling Unit** with Item, Stock UOM,
   released quality state, source Inventory Company, source Current Warehouse, and positive
   Available Qty. ERPNext must hold at least the same Item/Batch stock in that Warehouse.
4. A valid positive ERPNext **Item Price** must exist for both route Price Lists and the applicable
   Item/UOM/Batch.

Dispatch steps:

1. Identify the operator in **Logistics Operator Panel**.
2. Select **New Dispatch Manifest**, then select **Logistics Route**.
3. Select **Start Dispatch Scanning**. Confirm that the scanner indicator names the intended Manifest.
4. Scan every full Stock Tag. Package B deliberately rejects partial use of one tag; split it to an
   activated child identity first.
5. Select **Stop Dispatch Scanning**, then **Prepare and Reserve**. The quantity ledger reserves every
   scanned tag.
6. Select **Confirm Dispatch**. The app preflights the Delivery Note. Editable mandatory ERP fields
   appear in **Required Delivery Note Details**; mandatory child tables such as **Sales Team** use a
   multi-row grid and Sales Team percentages must total 100%. The app then creates one source-company
   Delivery Note through **CFG ERP
   Command**. If **Auto-submit Dispatch Delivery Note** is enabled, it is submitted immediately;
   otherwise an authorized ERPNext user must review and submit the draft.
7. Only submitted Delivery Note feedback changes the Manifest to **Awaiting Receipt** and the tags
   to **Intercompany Transit**. A draft Delivery Note does not claim the stock moved.

Receipt steps:

1. The receiving operator opens/scans the Movement Manifest number, such as `KMF-2026-00001`.
2. Select **Start Receipt Scanning**. If the current operator lacks the route's Receipt Responsibility,
   switch operator. The panel always shows **Receipt scans: X of Y**.
3. Rescan every physical tag listed on the Manifest. Unlisted tags and missing tags are rejected.
4. Select **Stop Receipt Scanning**, then **Confirm Receipt** after all rows are confirmed. This is
   blocked until the source Delivery Note is submitted.
5. The app creates the destination-company Purchase Receipt. When its own auto-submit setting is
   disabled, review and submit the draft in ERPNext.
6. Only submitted Purchase Receipt feedback changes the Manifest to **Received**, transfers the
   tag's **Inventory Company** and **Current Warehouse**, and makes destination stock operationally
   available. The generated Purchase Receipt also retains ERPNext's native **Inter Company
   Reference** and line-level **Delivery Note Item** references, so the standard Connections tabs
   on both documents show the complete Delivery Note ↔ Purchase Receipt relationship.

The terminal remembers the last open Manifest in that browser so a refresh after manual ERP
submission can reopen pending work. A terminal-state Manifest is not restored as the active screen
after a later page reload. Select **Done — Clear Screen** on a completed Manifest, or the toolbar
**Clear Screen**, to return immediately to the neutral scanner. **Recently Completed** is collapsed
by default and contains only the latest 10 authorized terminal-state Manifests; clearing the screen
does not delete this audit history. Older history remains accessible by scanning a Stock Tag,
scanning/entering the Manifest number, or using the normal Desk list.

The full operator identity block stays in the normal page flow instead of permanently occupying the
sticky header. When it scrolls fully out of view, the scanner's compact sticky status footer retains
the active operator name (and the role where screen width permits); scrolling back up restores the
full block and hides the compact name. **Change Operator** and **End Session** have equal-width, equal-height
touch targets in the full identity block. **Change Operator** makes the next credential scan replace
the active identity; it does not end or alter the current Manifest. The separate Logistics toolbar
also retains its prominent operator-change action.

An unused **Draft** or **Prepared** Manifest can be cancelled by an override-authorized operator
with a reason; prepared physical-tag reservations are released. For a Card-triggered Transfer, this
controlled cancellation also cancels its Signal and Cycle and returns the Card to **Available**.
While a Manifest is still Draft, both a scanned Stock Tag line and an **ERP Stock without Physical
Tag** line have a **Remove** correction action. Removal changes only the draft selection; it does not
move ERP stock. After an ERP document exists, use controlled ERP cancellation/recovery. Movement
Manifests are audit records and cannot be deleted. Package B does not itself load a lorry or perform
later intercompany billing. Customer Delivery Notes are created separately from a confirmed Package
C2 Delivery Session as described above.

### Transfer Kanban — same-Company Warehouse replenishment

Use this workflow when one Company replenishes stock from one Warehouse to another. It is separate
from intercompany handover and separate from customer delivery.

Configuration:

1. Create **CFG Kanban Logistics Route** with **Route Type** (`route_type`) = **Internal Warehouse
   Transfer**. Set the same source and destination Company, the exact source/destination Warehouses,
   dispatch/receipt Responsibilities, and choose **Direct Transfer** or **Goods in Transit**.
2. For Goods in Transit, set a same-Company Warehouse whose ERPNext **Warehouse Type** is
   **Transit**. Direct Transfer does not need one.
3. Create **CFG Kanban Master** with **Control Type** (`control_type`) = **Transfer**, the Item,
   card quantity, source/destination Warehouses, and **Internal Logistics Route**
   (`logistics_route`). The form requires the route Company/Warehouses to match exactly.
4. Configure **Warehouse Transfer Tags** (`warehouse_transfer_tag_policy`) on the Item/Company
   material-trace policy. **No Physical Tag** creates one ERP-stock Manifest line. **Optional
   Physical Tag** lets the operator either scan tags or select **Use ERP Stock Without Tags** before
   preparation. **Required Physical Tag** permits only active Stock Tag scans.
5. Create the Cards normally and assign logistics operators the route Responsibilities.

ERPNext stock mode changes the posting boundary:

- When **Maintain Stock** is enabled on the Item, ERPNext Bin/Stock Ledger and submitted Material
  Transfer Stock Entries remain authoritative. Tags mirror the confirmed physical movement.
- When **Maintain Stock** is disabled, CFG Kanban treats the Item as **Kanban operational
  inventory**. Physical Stock Tags are mandatory, untagged selection is unavailable, and the
  Handling Unit quantity ledger and Current Warehouse provide the operational trace. Confirmation
  does not create a fictional ERPNext Stock Entry. Both Direct Transfer and Goods in Transit are
  supported, including destination receipt scans for the latter. The Manifest stores this inventory
  control mode as an immutable release-time snapshot, so a later Item setting change cannot switch
  an active or historical movement between ERP and Kanban inventory logic.
- A Manifest created directly from the Logistics Operator Panel has no Item at creation time. Its
  first accepted tag locks the Manifest to either **ERP Stock** or **Kanban Operational Inventory**.
  The panel rejects mixing those inventory authorities in one Manifest. Direct-created non-stock
  movement is supported only on an **Internal Warehouse Transfer** route; intercompany movement
  continues to require ERPNext stock documents.

Operation:

1. In **Logistics Operator Panel**, scan the Transfer Card and select **Trigger Transfer Card**.
   Automatic Masters create the Manifest immediately; Approval Masters wait in the Supervisor
   Signal panel for **Release Internal Transfer**. The operator does not need ERPNext Desk access.
2. In **Logistics Operator Panel**, scan the same Card or open its Movement Manifest from the open
   list. The Card scan is read-only and shows the exact linked Manifest.
3. If physical tags are used, choose **Start Dispatch Scanning** and scan only the correct Item tags.
   The prepared total must equal the Card/Cycle quantity. With No Physical Tag, the planned ERP-stock row
   is already present and ERPNext Warehouse availability is checked during preparation.
4. Stop scanning and select **Prepare and Reserve**. Tagged lines are reserved in the Kanban ledger;
   untagged lines remain ERPNext stock and are not given a fictional tag.
5. Select **Confirm Dispatch**. For a stock Item, CFG Kanban creates a native ERPNext **Material
   Transfer Stock Entry**. If auto-submit is off, an authorized ERP user reviews and submits the
   draft. For a non-stock Item, the panel clearly says **Kanban operational inventory** and updates
   only the tagged Handling Unit location after operator confirmation.
6. **Direct Transfer:** submitted Stock Entry feedback moves each tag to the destination, marks the
   Manifest Received, completes the Cycle, and recycles the Card.
7. **Goods in Transit:** the submitted outward Stock Entry moves tagged units to the Transit
   Warehouse and changes the Manifest/Card to in transit. At destination, rescan every physical tag
   (untagged ERP stock needs confirmation but no fictional scan), then **Confirm Receipt**. The linked
   receipt Stock Entry uses ERPNext's outgoing Stock Entry reference. Only its submission completes
   the Manifest/Cycle and recycles the Card.

Safety rules:

- Internal routes never ask for Internal Customer, Internal Supplier, Price List, Delivery Note, or
  Purchase Receipt.
- The panel displays the effective **Warehouse Transfer Tags** policy. **No Physical Tag** already
  represents the complete Card quantity with an `ERP STOCK` line and therefore disables physical
  tag scanning. To scan existing Stock Tags, configure the exact Item/Company policy as **Optional
  Physical Tag** or **Required Physical Tag**, cancel the unused Cycle, and trigger a new Card Cycle
  so its immutable Manifest snapshot follows the corrected policy.
- A card-linked Manifest accepts only its Cycle Item and cannot exceed its planned quantity.
- Every scanned Stock Tag moves in full. If its available quantity is greater than the Card's
  remaining quantity, first split the exact required quantity to another active tag or use a Card
  quantity matching that complete tag. One physical tag cannot remain in two Warehouses.
- Untagged Card transfer is limited to non-batch, non-serial Items because the Card alone cannot
  identify the exact ERP batch/serial stock. Use Required Physical Tags for exact identity, or the
  manual ERPNext Material Transfer fallback when native batch/serial selection is required.
- A submitted controlled Stock Entry cannot be cancelled directly; use controlled recovery so the
  ERP stock ledger and physical-tag ledger cannot diverge.
- A Draft/Prepared Transfer Manifest and its Signal may be cancelled with a reason before any ERP
  document exists; tagged reservations are released and audit history is preserved.
- The older **Same-Company Tagged Warehouse Transfer** Stock Entry assistant remains a manual
  fallback for movements that did not originate from a Transfer Kanban Card.

### Withdrawal Kanban — consumables and indirect stock use

Use this workflow when stock leaves inventory for operational use without becoming another
Warehouse balance and without belonging to a BOM/Work Order—for example rubber bands, cleaning
chemicals, labels, gloves, or workshop consumables. Do not use Withdrawal for Warehouse-to-Warehouse
movement; use Transfer Kanban for that.

Configuration:

1. Create or enable the **Stock Withdrawal** Kanban Responsibility and add it to the applicable
   **CFG Kanban Operator Profile**. The profile must also allow Start and Complete.
2. Create **CFG Kanban Material Trace Policy** for the Item/Company if its physical-tag behavior must
   differ from the safe default. **Stock Withdrawal Tags** (`stock_withdrawal_tag_policy`) supports
   **No Physical Tag**, **Optional Physical Tag**, or **Required Physical Tag**. No policy defaults to
   No Physical Tag.
3. Create **CFG Kanban Master** with **Control Type** (`control_type`) = **Withdrawal**. Set the exact
   Company, Item, Card quantity in Stock UOM, source Warehouse, **Standard Withdrawal Reason**
   (`withdrawal_reason`), Automation Policy Source, and (when applicable) Master Automation
   Override. Destination Warehouse, Logistics Route, BOM and WIP
   Warehouse are not part of this transaction.
4. Leave **Submit Material Issue on Operator Confirmation**
   (`auto_submit_withdrawal_stock_entry`) off during rollout. When enabled, the operator's final
   confirmation submits the native Stock Entry immediately.
5. Create/print the Card normally. A reusable physical Withdrawal Card represents the standard
   quantity. For a stock Item it returns to Available only after ERPNext confirms the Material
   Issue. For a non-stock Item it returns after the tagged Kanban withdrawal is confirmed.

For an Item with **Maintain Stock** disabled, physical Stock Tags are compulsory regardless of the
material-trace policy. No ERPNext Bin balance exists to support an untagged selection. The Handling
Unit ledger is operational traceability only; it does not create inventory valuation or accounting
stock. The Withdrawal Cycle stores this choice in its release-time Tag Policy snapshot, so later
changes to **Maintain Stock** apply only to newly released Cycles.

Operation:

1. Identify the operator in **Logistics Operator Panel**, then scan the Withdrawal Card.
2. Select **Trigger Withdrawal Card**. Automatic Masters release immediately; Approval Masters show
   a Waiting Approval Signal in **Kanban Supervisor**, where an authorized manager selects
   **Release Stock Withdrawal**. Scan the Card again after approval.
3. For **No Physical Tag**, the Cycle automatically selects the Card quantity from ordinary ERP
   stock. For **Optional Physical Tag**, select either **Add Stock Tag** one or more times or **Use ERP
   Stock without Tags**. For **Required Physical Tag**, scan active, released Stock Tags from the
   exact Item, Company, and source Warehouse. The selected total must equal the Card quantity.
4. Select **Prepare Withdrawal**. For a stock Item the app also checks ERPNext stock. Tagged rows are
   reserved in the handling-unit ledger so another movement cannot consume the same physical
   quantity.
5. For a stock Item, select **Create Material Issue**; the app creates one idempotent ERPNext Stock
   Entry. For a non-stock Item, select **Confirm Tagged Withdrawal**; it consumes only the Handling
   Unit balance and creates no Stock Entry. The stock-item path uses ERPNext's configured default
   **Stock Entry naming series** automatically; floor operators are not asked to choose document
   numbering. Administrators maintain that default in ERPNext Document Naming Settings.
6. With auto-submit off, an authorized ERPNext stock user reviews and submits the Draft Stock Entry.
   Draft creation does not reduce ERP stock and does not recycle the Card.
7. On submission, ERPNext reduces stock, tagged quantity is consumed and its reservation released,
   the Withdrawal Cycle/Signal complete, and the reusable Card becomes Available.

Safety and recovery:

- Untagged floor withdrawal is blocked for batch- or serial-controlled Items because the Card cannot
  identify the exact native batch/serial selection. Use Stock Tags for exact batch identity or use an
  authorized native ERPNext Material Issue when exact serial/bundle selection is required.
- A scanned Stock Tag must be active, released, outside a reusable container, and match Item,
  Company, Warehouse, and available quantity. Partial use follows **Allow Partial Tag Quantity**.
- Repeated scans and retries reuse the existing selection/ERP Command; they do not create a second
  Material Issue.
- Before any ERP document exists, the Supervisor can cancel the Signal with a reason. Prepared tag
  reservations are released and the Card returns to Available. An override-authorized operator may
  use **Discard Draft and Retry** for the linked unused Draft Material Issue, with a mandatory reason;
  its prepared reservation is retained for a safe retry. A submitted Stock Entry requires controlled
  recovery; do not delete history or manually edit Kanban status fields.

## 26. Process Certificates and native ERP stock visibility

Use Process Certificates when an operation changes the controlled usability/state of a physical
quantity without changing its accounting Item. For example, `PLS_ABC` may remain the same Item
while its exact stock state changes from blank, to `SANITISED`, to `SANITISED + PRINTED`.

Administrator sequence:

1. Create and submit each revision in **CFG Process Certificate Type**. Use the exact internal
   records `certificate_code`, `certificate_name`, `revision`, applicability, validity, evidence,
   supervisor verification, split inheritance, and merge policy.
2. Create each permitted exact combination in **CFG Process Certificate Set**. Its member revisions,
   signature, and set code are immutable after insert.
3. In a Production **CFG Kanban Master**, configure **Input Certificate Requirements**
   (`certificate_requirements`) and **Output Certificate Rules** (`certificate_output_rules`). Rules
   must reference Operations already present in that Master and submitted Active Certificate Types.
4. After migration, confirm ERPNext **Inventory Dimension** contains **Process Certificate Set**
   referencing `CFG Process Certificate Set`, applied to all inventory documents with negative-stock
   validation enabled.
5. In native ERPNext stock documents, select the exact **Process Certificate Set** on each stock row.
   A state change must conserve quantity and use an accepted stock movement (normally a same-Item
   Repack), with the old state in **Source Process Certificate Set** and the new state in **Target
   Process Certificate Set**. The positive Stock Ledger row is populated from the Target field.
6. Open native **Stock Ledger** or **Stock Balance** and filter **Process Certificate Set**. This
   works for submitted documents created directly in ERPNext, no-BOM Certificate Process Repack,
   and certified Work Order Manufacture entries.

For a no-BOM Certificate Process, the operator may scan either an unused main output tag or an
existing compatible output tag. Existing-tag accumulation is accepted only when Item, UOM,
Company, Warehouse, Batch, result Certificate Set and Released state match and the tag has no
reservation. The Run records **Output Tag Mode = Merge Existing** and the quantity that existed
before the merge. Controlled recovery removes only the quantity added by that Run and never voids
the older tag.

Use **Progress and ERP Consolidation = Single Completion** when each Card cycle should create one
Repack from one completion report. Use **Consolidated Partial Progress** for high-frequency
micro-lots: scan **Report Certificate Progress** after each partial result, always scanning the same
new or compatible existing output tag, then scan **Close Consolidated Certificate Process** once.
Each progress row is immediately visible in Kanban as pending certificate state, while one ERPNext
Repack is created only at Card closure. Enable **Allow Partial Quantity** when closure may leave part
of the selected source quantity unprocessed. ERP submission is still the only point at which
authoritative stock, tag quantity and issued certificates change.

Report Certificate Progress saves the micro-lot token, quantities and evidence in this browser
before sending. If acknowledgement is lost, the dialog locks those inputs: scan Confirm to retry
the original request, or Cancel and reopen it later. Refresh retains the request. A fresh operator
session must still be authorized for the operation. A confirmed server rejection enables corrections
and the next confirmation creates a new attempt. Network errors, unexpected responses, conflicts
and legacy rows without fingerprints never authorize a new attempt. Cancel does not discard an
uncertain request. After acknowledgement, reopen the dialog for the next physical micro-lot.

Use HTTPS (or localhost) and a browser supporting Web Locks; this serializes submissions across
tabs on the same browser origin. Browser storage must be available. Do not clear storage or switch
browser/device/origin to repeat an uncertain micro-lot. If storage is lost, corrupt, or a saved request
cannot be resolved, review immutable progress evidence with a supervisor before further reporting.
This safeguard cannot identify the same physical micro-lot submitted independently from another
device. A closed-run replay requires its saved request and the original Run context. If the Card
has already been released or reused and that context is no longer accessible, stop and have a
supervisor reconcile the saved Cycle/token against progress evidence; do not enter it as a new lot.

Start, Complete and Cancel Certificate Process dialogs show **Scanner Ready** and keep their
scanner field armed. Quantity, field-arm, physical identity, Confirm and Cancel scans restore focus
after success, validation error and message dismissal.

### Incremental production output onto an existing tag

Use the existing **Bundle / Tag Finished Output** station action and printed
`CFG:CMD:PACK_FINISHED_OUTPUT`, Good Quantity, `CFG:CMD:OUTPUT_TAG`,
`CFG:CMD:OUTPUT_BATCH`, Confirm and Cancel labels. Touch uses the same action.
Select the exact Work Order and reported-good quantity, then scan a compatible
**Active / Released main Stock Tag**. For a Batch-controlled Item the Batch is
prefilled from that tag, remains visible/editable, and must match at confirmation.
A main-tag top-up cannot move into a different output bin. A scanned **Production
Output Container** may instead top up its exact current fill from the same WO, including
an internal virtual fill; its occupancy, membership and stock hold are rechecked.
Detachable children, serial-controlled, isolated, held, empty or reserved stock requires
separate output identities. Item, Stock UOM, Company, output Warehouse, Batch, expiry and actual
production result Certificate Set must match. Known Customer Make-to-Order stock
must also retain its original Work Order; do not pool different customer orders. Certificate Block Merge and prior
coverage/validity rules still apply; uncertified output cannot enter a certified tag.

Each declaration preserves its exact source quantities. A physical bundle can combine
several compatible report tranches, and unbound/unclaimed pending bundles can grow by
audited increments in `bundle_increments_json`. Plain active-main-tag top-ups may
still have separate declarations sharing one claim; each retains its source evidence
and retry identity.
`production_output_claim` links reports to one
`CFG Kanban Production Output Claim`. Its `stock_tag`, `qty_before`,
`identity_snapshot`, `posted_qty`, `stock_entry` and unique `active_tag_key` are
system-maintained. One tag may have only one pending Work Order claim. Several
reports for that Work Order may share it before receipt preparation. Competing
Work Orders, certificate output claims and other stock allocations cannot take it.

Supervisor receipt preparation adopts each increment as its own Material Trace
Line using `production_output_claim` and `output_declaration`. A repeated adoption
returns that exact pending line. Manual active-tag staging without a bound station
declaration is refused. Native ERP submission revalidates every declaration,
quantity and destination snapshot. Only submitted Manufacture creates `Refill`
quantity-ledger entries for the increments; the tag is never activated again.
Original Work Order/receipt/packed-on attribution stays on the tag, while each
addition has its own Work Order, receipt row, declaration and ledger provenance.

The tag is held against Kanban quantity-ledger reservation/movement and cannot be
used as Certificate input/output while additions are pending. **Certification of
an active-tag top-up waits for its exact Manufacture receipt.** Separate unused
output tags retain their approved early-certification handoff. Existing partial
receipt, Job Card completion, QC, yield and Work Order closure gates are unchanged;
this feature adds no early Manufacture bypass or automatic Work Order closure.

Cancel one pending declaration with the existing reason-bound action after
physically removing that increment. Other declarations keep the hold. Cancelling
the last releases the claim without changing the tag's earlier stock. A bound
Draft must still match its remaining declarations after correction. Native
receipt cancellation can reverse untouched increments only; it does not void the
existing tag. Later use/reservations require downstream reconciliation first, and
later top-ups must be reversed before their original receipt. New production
certificate records retain `posting_stock_entry` and `production_trace_line` so
reversing a top-up revokes only its own issuance, including retained proofs.

Follow [the full acceptance guide](USER_GUIDE_PRODUCTION_OUTPUT_TOPUPS.md).

### Optional printed Item Barcode gate before Certificate Start

In **CFG Kanban Master → No-BOM Certificate Process Runtime**, **Require Printed Item Barcode
Before Start** (`certificate_process_require_item_barcode`) defaults to off. Register the actual
pouch/pack/carton codes in **ERPNext Item → Barcodes** first. With the gate enabled, the existing
Start Certificate Process dialog shows the released expected Item and saved brand/variant where
available. Scan its printed Item Barcode, set Material Quantity and scan the exact Stock Tag or
eligible single-fill production bin. Each selected source must display **Item Barcode Verified**
before Confirm. The printed barcode never selects another Item or changes quantity/UOM.

For several brands/prints sharing one Item code, enable **Item Code Shared by Brands / Print
Variants** (`certificate_process_shared_item_code`). On each physical Certificate Card, configure
**Certificate Printed Item Barcode Rules → Approved Printed Item Barcodes**
(`certificate_item_barcode_allowlist`), one exact registered code per line. **Printed Brand /
Variant** (`certificate_print_variant`) is an optional label. Missing shared-Item allowlists block
release; another brand's barcode on that same Item is rejected. ERP Item Barcode records do not
identify separate per-barcode brands, so the administrator must correctly declare this shared-Item
case. A nonempty Card list also narrows any enabled gate. Only setup managers may change these rules.

`CFG:CMD:CERTIFICATE_ITEM_BARCODE` re-arms the printed-code step. In shared inputs, select a numbered
source then use the existing Material Quantity command to edit that lot without rescanning its
barcode. Use `CFG:CMD:ADD_CERTIFICATE_INPUT` after editing to arm an additional lot;
`CFG:CMD:CERTIFICATE_ITEM_BARCODE` replaces the selected lot instead. Another lot, changed Batch or reused bin contents requires a fresh check. Correct/unknown/
wrong-brand results stay in the dialog, with scanner focus restored; no editable barcode field,
Item picker or Mark Verified button is added. The barcode-enabled Start scanner input accepts Enter and
Tab terminators; Confirm, Cancel, numbered choices and paging keep their existing command labels.

The released Run's immutable `item_barcode_policy_json` freezes the expected Item, required gate and
Card allowlist. Later Master/Card edits affect future Runs; historical Runs without the snapshot
keep their old rules. Single-source Starts store `item_barcode_evidence_json` on **CFG Process
Certificate Run**; shared Starts store it on every **CFG Certificate Input**. Existing **CFG Kanban
Event** records retain the accepted barcode, matched Item, exact source/Batch/container identity,
operator/session/terminal and timestamp. A server-issued proof is bound to one source lot; a
browser-supplied verified Boolean is never accepted. The single-source and unified Start paths
validate the whole selection before reservation. Subsequent progress reuses its saved source proof
and rechecks the physical identity of each lot it uses; changed contents blocks new reporting while
leaving recorded progress/retries intact. Exact original-declaration Manufacture binding is not a
new source lot and keeps its check.

This package adds no Work Order operation gate, order-specific packaging relationship or ERP stock
release. Pending declared output still requires its exact Manufacture binding and authorized Repack
submission. See [the setup and acceptance guide](CERTIFICATE_PRINTED_ITEM_BARCODE.md), including the
scanner-only kiosk test and the limitation that physical scanning cannot be distinguished from
typed keyboard input. Native site/kiosk acceptance is pending.

### Optional certification from declared output or existing stock

On a Certificate Master, **Certificate Material Inputs**
(`certificate_process_input_mode`) defaults to **Stock Tags Only**. Choose
**Stock and Declared Output** for one shared Card/workflow. Disable **Reuse Source
Tag** (`certificate_process_reuse_source_tag`). Use an unused main output tag or an
Active/Released compatible main output tag distinct from every selected source. For
micro-lots choose **Consolidated Partial Progress**. Source Item/Stock UOM and
Batch/result-Set compatibility remain enforced; source certificate prerequisites
and Retain evidence require eligible posted stock.

On the producing Master enable **Allow Declared Output for Optional Certification**
(`enable_certification_output_handoff`) alongside station declarations. The washing/output
operator reviews exact source allocations, combining compatible tranches or explicitly
choosing one Progress, and sets the planned Batch where required.
`CFG Kanban Output Declaration.bundle_increments_json` preserves all source quantities;
`source_progress` remains the first/legacy index and `planned_batch` preserves the Batch.
Several compatible groups require numbered choice. Source reductions, cancelled runs
and changed evidence are rechecked for every tranche at posting and certification.

With the optional printed Item Barcode gate off, in Start Certificate Process scan material
quantity then the actual mesh or Stock Tag. With that gate enabled, check the printed Item Barcode
for each source first, following the preceding section.
The server identifies its pending/posted state and exact occupancy. Add inputs in their
physical use order and Confirm once. `CFG Certificate Input` holds each claim, original
source snapshot, `released_qty` and later `bound_handling_unit`/`bound_stock_entry`.
`CFG Process Certificate Run.unified_inputs` snapshots the selected mode. The server
serializes claims and rejects stale container contents or duplicate source identities.

Progress stores immutable `input_allocations_json` and `output_group` on
`CFG Certificate Process Progress`. Several output tags may form separate
`CFG Certificate Output` groups within one Run. Repeated scans of the same pending
or existing output tag add new immutable micro-lots to that group. UUID and visible
code scans resolve to one canonical tag claim. Existing output must match Item,
Stock UOM, Company, Output Warehouse, Batch and result Certificate Set. It must
have no reservations and valid certificate coverage for its earlier quantity;
serial-controlled, isolated and virtual/container identities are not eligible for
this top-up path. Different printed expiry requires a separate tag.

Each group saves `output_tag_mode` (New Tag / Merge Existing),
`output_tag_qty_before`, and `output_identity_snapshot`. These are system-maintained.
The same destination cannot be claimed by another shared or stock-only Certificate
Run. It is held against quantity-ledger reservation/movement until settlement or
controlled cancellation. Its previously posted quantity is preserved; provisional
additions never become saleable through reporting alone. Reports, Close and native
Repack submission revalidate the exact existing destination. Changed quantity,
identity, reservation or certificate evidence requires reconciliation, not an
automatic rebase to the new balance. Only submitted Repack feedback adds the
increment and issues this Run's certificate evidence. Recovery returns that increment
only, retaining the tag's original stock, identity and earlier certificates.

Pending groups cannot activate stock. Close returns unused quantities and shows **Awaiting Source ERP Stock** where needed.
With **Finish Once and Settle After Source ERP** (`certificate_process_finish_once`)
enabled on the Master, use **Finish Physical Certification** once instead of returning
after every source receipt. Its controlled finish record frees the Card, retains the
old Run's exact claims/output holds and sets its Cycle to **Awaiting ERP Settlement**.
A later compatible same-WO cycle can scan the same pending tag after the earlier
cycle is physically finished. Separate output groups share a system-managed
`CFG Certificate Output Pool`; settlement follows increment order and the whole
tag stays blocked until all pending additions settle. Batch, revision, shared
fields and expiry still have to match. See [shared pending tag procedure](CERTIFICATE_PENDING_TAG_SHARING.md).
The post-commit worker prepares/submits under the Run's saved posting policy; Draft
Review still requires an authorized office reviewer. Normal operators can view their
own finished Runs; a scoped Supervisor can queue a reasoned retry. See
[Certificate Finish Once](CERTIFICATE_FINISH_ONCE.md). When the setting is off, the
existing manual continuation below remains unchanged.
The close confirmation explicitly identifies the still-pending source declarations and
claim quantities. A claim for 5 Nos from a 75-Nos declaration does not make its existing
Draft Manufacture a 5-Nos receipt. Complete that declaration's exact normal Manufacture
and trace workflow; do not re-report the certified work or substitute unrelated stock.
After exact Manufacture feedback binds/reserves the claimed HUT, use **Check Stock /
Prepare Repack**. Native Repack submission revalidates its approved rows and exact
sources. Only submitted feedback issues certificates, activates output tags and completes
the Run. Ordinary unselected FG and the production WO keep their existing lifecycle.
Later certification from remaining ERP stock uses a new Run on the same reusable Card;
it does not reopen that WO or manufacture the stock again.

Use `CFG:CMD:ADD_CERTIFICATE_INPUT`, `CFG:CMD:REMOVE_CERTIFICATE_INPUT`,
`CFG:CMD:OUTPUT_PROGRESS`, `CFG:CMD:OUTPUT_BATCH`, existing quantity/field-arm commands,
numbered choices and Confirm/Cancel. New labels are in Scanner Help's command catalogue.
Stock Tags Only retains the previous single-source/reuse/merge path. Controlled recovery
handles the shared path's exact multiple source/output allocations; direct source reversal
and pending output activation are blocked.

The normal all-Job-Cards receipt controls remain unchanged. Early physical work can wait
for the full receipt; final certified release during an unfinished WO needs the separately
audited controlled partial-Manufacture extension. The general independent-WO adapter and
serial-controlled shared inputs are outside this increment. See
[exact setup, restrictions and acceptance record](TEST_CERTIFICATE_SHARED_INPUTS.md).

### Production sequence

1. Keep **Control Type = Production**, select the normal BOM, and configure Operations normally.
2. Add certificate requirements to the exact Operation and gate stage. **Before Operation Start**
   supports both prior-operation certificates and certified raw source tags. **Before Progress**
   is also checked before each Material Run opens and before Operation Start, then checked again
   at Report Progress. It is not permission to use unverified material during the physical process.
3. Add each Production output rule with **Apply To = Finished Output**. Production does not permit
   Processed Tagged Quantity because an intermediate Job Card result has no independent ERP stock
   identity.
4. Enable Operation Material Run tracking for each raw material whose physical tag supplies a
   certificate gate. While the operation is **Ready**, scan **Start Material Run**, Material Quantity,
   the physical source tag, then Confirm. Both input-certificate gate stages must pass before the
   run opens. Preparation reserves sources but does not start the ERP Job Card or consume stock.
   Next scan **Start Operation**, then begin physical work. Report Progress checks the certificates
   again. Repeat Start Material Run when the source changes; an earlier used tag or another lane's
   scan cannot authorize the new source. Allowed carry-forward is rechecked. Cancel is scanner-safe.
   Automatic Job Card start waits for certificate preparation without discarding the allocation.
5. A Process/Station Card may execute the same Job Card. Its Material Draw evidence is joined by
   Job Card to the main Work Order Cycle; do not scan the material a second time from the main Card.
6. Complete the Job Cards and stage the entire manufactured output on physical Stock Tags or
   Production Output Containers through **Scan Material Tags**.
7. Submit the Manufacture entry through the Kanban panel. ERPNext posts stock and the Inventory
   Dimension first; CFG Kanban then binds the result Set and issued instances to each output tag.

The native report filters one exact Set. It does not mean “contains this one certificate” across
several Sets. That broader search belongs to the future CFG Kanban certificate inventory report.

### Controlled no-BOM Certificate Process recovery

Normal **Cancel Certificate Process** is available only while the Run is **Ready** or **In
Progress** and no ERPNext Repack exists. Once the Run is **Awaiting ERP Submission** or
**Completed**, use the following manager path:

1. Open the linked **CFG Process Certificate Run**.
2. Select **Recovery → Request Controlled Recovery**, enter the exact reason, and confirm. The Run,
   Cycle and reusable Card are frozen immediately.
3. Open the generated **CFG Process Certificate Recovery**.
4. For a Draft Repack, status is **Ready to Finalize**. For a submitted Repack, select **ERP
   Reversal → Cancel ERPNext Repack** first. Native ERPNext cancellation remains the stock
   authority and revokes issued certificate instances without deleting them.
5. Select **Refresh Assessment**. A moved, reserved, consumed, split, reused, Batch-changed, or
   certificate-changed output tag blocks recovery; reconcile the downstream activity rather than
   forcing the Card state.
6. At **Ready to Finalize**, select **Recovery → Finalize and Release Card**. Record the Repack
   reference, physical source/output count and location, and verifier in **Final Reconciliation
   Evidence**.

Finalization releases a Draft reservation or reverses the untouched submitted physical projection.
For full-tag reuse it restores the source tag's prior Batch, Warehouse and Certificate Set. For a
new output tag it records an audited Merge back to the source and marks that new tag Void. For an
existing compatible output tag it removes only this Run's added quantity and leaves the earlier tag
active.
The original Run, ERP document name/snapshot, certificates, quantity ledger and Events remain
available. If the reusable Card has already entered a later Cycle, recovery is refused until that
later Cycle is resolved.

Do not infer acceptance from code presence. Record scanner-only kiosk, ERP submission, output-tag,
Stock Ledger, negative-gate, and recovery results in the relevant test document. Split/merge,
revocation, genealogy, and any-certificate reporting must be treated as separate capabilities until
their own tests pass. See `docs/PROCESS_CERTIFICATE_ARCHITECTURE.md`,
`docs/TEST_CERTIFICATE_PROCESS_PRINT_PLASTIC_BAG.md`, and
`docs/TEST_PRODUCTION_PROCESS_CERTIFICATES.md`.

## 27. Guidance rules for another LLM

When using this file as context, an assistant must:

1. Name the exact Screen Label and internal fieldname from this guide; never invent a synonym.
2. First classify the request as physical replenishment, runtime Process/Station allocation,
   production Process Task/QC, standalone Service Task, Sales stock demand, or MTO demand.
3. Keep ERPNext as system of record for Work Orders, Job Cards, Stock Entries, Batches, and stock.
4. Never advise direct edits to system-created status fields or deletion of transactional history.
5. Ask for the Card Type, current Card/Cycle/Signal state, effective Work Order, Job Card state and
   docstatus, and relevant ERP Command before diagnosing a production flow.
6. For service recurrence, check scheduler state, Next Due On, overlap policy, and holiday policy.
7. For media, distinguish timestamped/geotagged live camera capture from unchanged file upload;
   never request AWS secret keys in ERPNext.
8. Treat Process Task and standalone Task as separate domains. Only Process Tasks gate production.
9. State an implementation limitation explicitly instead of proposing a field or button that the
   code does not contain.
10. Confirm the deployed Git revision/migration when the UI does not match this guide.

11. Treat customer Sales Invoice posting, loose-container delivery, and billing grouping as later
    increments. Packages C1-C2B identify the Customer
    Site, lock the Company-specific lorry Warehouse, reserve full/partial Stock Tag quantities, and
    confirm delivery only from submitted ERPNext Delivery Note feedback. Package B intercompany
    posting remains operational only through the Movement Manifest and submitted Delivery Note /
    Purchase Receipt feedback described above. D2A already covers Temporary Return Note custody,
    QC result handoff, and wrong-Delivery-Note physical correction; it never lets a floor operator
    select or post a Sales Invoice Return/Credit Note. D2B lets only an authorized Desk accounting
    user prepare the standard non-stock Draft Sales Invoice Return or record No Credit; ERPNext still
    owns tax/e-Invoice review and submission. D2C separately conserves accepted quantities across
    quarantine, rework, available-stock or disposal decisions; only submitted ERPNext Material
    Receipts change stock.

## 28. Revision history

| Version | Date | Change |
|---|---|---|
| 3.12 | Pending dev acceptance | Added recorded-reject-aware completion, native net/gross/loss mapping, consumption readiness and ERP-settled Card release; preserved original targets, normal checks and source history. New Complete Job Card scanner label. |
| 3.11 | 2 January 2027 | Added root/fill-bound paged History, date/exact-reference filters, bounded trace/Run detail and page printing, scanner commands and passive reading revalidation. No stock, audit or permission mutation; native dev acceptance pending. |
| 3.10 | 2 January 2027 | Added bounded Genealogy Current Overview, live fill balances, five recent movements, pending ERP separation, scanner/failure/freshness handling and explicit existing Full Evidence. Source/permission/session rules retained; native dev acceptance pending. |
| 3.09 | 1 January 2027 | Added read-only Workstation bundling/receipt next actions for Floor and TV, independent of completed executions and queue depth; recorded existing display settings and remaining integration gaps. Native acceptance pending. |
| 3.08 | 1 January 2027 | Applied fixed scan guidance, micro-lot totals and expanded scrollable details to Certificate Progress, preserving receiving-tag review, released certificate data, durable exact retry and ERP settlement gates. Native acceptance pending. |
| 3.07 | 31 December 2026 | Applied fixed scan guidance, Good/Reject totals and expanded scrollable details to Production/Process Report Progress; added scanner operation-check entry while preserving configured field rules, material-use semantics, backend validation and operator scope. Native acceptance pending. |
| 3.06 | 31 December 2026 | Added fixed Material Run next-action/result cues and scanner dock, expanded scrollable details with four printable scanner scroll commands, stable focus and persistent inline results. Existing input/validation/retry/operation-start rules retained; native scanner acceptance pending. |
| 3.05 | 31 December 2026 | Added native/Company-mirrored Driver Route Operator eligibility for read-only Full Genealogy/print, preserving terminal Employee binding, Company/source/field ceilings, existing role matrices and scanner controls. HR alone remains unqualified. Retained authenticated baseline master Read after scoped mirror selection and added Driver/HR/installer regressions; native acceptance pending. |
| 3.02 | 31 December 2026 | Corrected Genealogy/Inventory Viewer read-only grants to explicitly zero unrequested rights, update only exact existing non-owner rows without whole-matrix normalization, retain preservation guards and roll back failed Genealogy setup to its own savepoint. Added pinned Frappe helper/default and rollback regressions; native migration retry pending. |
| 3.01 | 31 December 2026 | Added native/Employee-bound Full Genealogy source Read, default-off Company genealogy bridge, strict terminal identity and per-source/field scope, restricted foreign segments, expanded exact production/certificate/expiry evidence, bounded paging and fresh fixed printing. Scanner catalogue, focus, revocation/race guards and regression coverage included; native acceptance pending. |
| 3.00 | 30 December 2026 | Added dedicated native Inventory Viewer Read/Report policy, authorization-bound Company/Warehouse/source SQL, current-scope summaries and comparisons, fresh-only report/export/internal reads and protected prepared-result/file audit retention. Existing manager matrices and Company-scoped bridges retained; native acceptance pending. |
| 2.99 | 27 December 2026 | Added optional release-snapshotted Certificate printed Item Barcode checks, shared-Item Card allowlists, exact-source audit proofs, all-source pre-reservation validation and scanner-led Start/mismatch/quantity/Confirm/Cancel controls. Historical/off workflows and existing settlement/WO controls retained; native site and kiosk acceptance pending. |
| 2.79 | 17 December 2026 | Added active-tag production output claims with separate incremental declarations, exact Manufacture trace adoption, movement/certification holds until ERP posting, increment-only receipt reversal and exact certificate posting attribution. Existing separate-tag and QC/WO gates retained; live acceptance pending. |
| 2.78 | 17 December 2026 | Added compatible active-tag top-ups to the shared Certification Card, canonical/repeated group claims, saved destination snapshots, pending movement holds, source-settlement and native-Repack rechecks, and increment-only recovery. Ordinary production declarations unchanged; offline checks do not replace live acceptance. |
| 2.77 | 17 December 2026 | Preserved native ERP authority for Dispatch stock reads/preflight/posting when no mirror matches; retained matching-mirror and saved-command ceilings, and used authenticated Session identity for operator browser binding. No direct ERP grants or live stock/session changes; live acceptance pending. |
| 2.76 | 17 December 2026 | Allowed tag loading and verified same-warehouse decreases under explicit unresolved ERP certificate-allocation warnings; separated Item totals from unknown certificate stock, retained strict increase/relocation gates and fingerprinted the allocation history. Live acceptance pending. |
| 2.75 | 17 December 2026 | Allowed individual same-warehouse tag reductions while retaining an explicit residual excess; preserved full ERP coverage for increases/relocations, current review locks, authorization, idempotency and immutable audit. Live acceptance pending. |
| 2.74 | 16 December 2026 | Added opt-in shared pending/ERP certification inputs, exact declaration/cohort claims, immutable micro-lot allocations and pending output groups, source receipt binding, native Repack settlement guards, scanner selection and controlled multi-source recovery. Existing production receipt gates remain unchanged; live acceptance pending. |
| 2.73 | 16 December 2026 | Added printable raw number/+number QR choices, exact output-boundary arithmetic, explicit scanner routing/source-identity priority and reusable opt-in numeric helper. Existing material/run confirmation and permissions remain unchanged. |
| 2.72 | 16 December 2026 | Added explicit Approved Companies to browser-paired TVs, delegated read-only Stock Balance and complete Profile Sequence playback, source-bound receipts, controlled manager setup and fail-closed freshness/access checks. |
| 2.71 | 16 December 2026 | Added independent read-only Profile Sequence combinations with ordered source profiles, complete page rotation, per-source page duration, pause/dialog/lifecycle safeguards, native permission checks and existing provider/cache reuse. |
| 2.70 | 16 December 2026 | Added Stock Items multi-selection with a preserving post-model-sync migration from the single-Item field, complete selected-Item permission checks and optional native Company abbreviation headings. |
| 2.69 | 16 December 2026 | Corrected Stock Balance parent Table permission checks that falsely denied Administrator and ordinary readers. Added native Frappe field-catalogue regression coverage and retained custom table/child field Read levels, full scope checks and cache revocation. |
| 2.68 | 16 December 2026 | Added the read-only Stock Balance Floor provider, explicit ordered Company/Warehouse scope, same-snapshot Warehouse drill-down, native Item Safety Stock comparison and selectable list columns. Added permission-aware caching, stale-data clearing and the Desk-first acceptance guide; multi-company TV remains deferred. |
| 2.67 | 14 December 2026 | Corrected unbatched Stock Tag Reconciliation ERP balances using the current ledger closing quantity; retained exact Batch/bundle/certificate scopes, negative-stock blocks and existing transaction controls. Documented reloading saved comparisons and verified-zero recovery. |
| 2.66 | 14 December 2026 | Fixed Stock Tag Reconciliation browser-save datetime comparison; retained exact protected facts, review invalidation, native permissions and Applied audit immutability. |
| 2.65 | 12 December 2026 | Added the optional All-by-default old-return Item Group/subgroup filter and bounded live code/name search across the permitted catalogue; current group is checked on new-line review/save, without refiltering existing notes. |
| 2.64 | 12 December 2026 | Added scoped mirrored old-return Location/Item/Batch inputs, visible Driver Route waiting status, concurrent-read sharing and lighter pending-result permission work; terminal results retain fresh full checks. |
| 2.54 | 11 December 2026 | Replaced the optional Logistics Warehouse revision exception with a quiet native Read gate; added a minimal configured-mirror hint to shared operator identities while preserving bridge checks, Company limits, session handling and direct ERPNext permissions. |
| 2.53 | 11 December 2026 | Added Logistics Home Point Contents by saved Location Card, box/drawer Company setup, authorized read-only status lists, scanner paging/refresh and independent custody return receipt across shared terminal and paired mobile. |
| 2.52 | 11 December 2026 | Fixed shared custody Item QR and home Location UUID routing; added scoped read-only confirmation recognition, scanner-prefix/UUID normalization and refresh/cancel protections while retaining explicit confirmation and existing permissions. |
| 2.51 | 11 December 2026 | Added Employee Assignment on the same Item/Loan in shared terminal and paired My Tasks: named issue/receipt, review versus planned-return dates, recovery of unaccepted issues, scoped follow-up and scanner actions. Corrected native Loan type options to admit all released primary types. |
| 2.50 | 11 December 2026 | Added opt-in recipient-confirmed Shift Handover on the existing Item/Loan in shared terminal and paired My Tasks; exact QR/physical receipt, incoming inbox, proposal expiry and audited rejection/cancellation without resetting the loan or due clock. |
| 2.49 | 11 December 2026 | Added paired My Tasks Take & Return over the existing custody service, intersected View/Operate and Company/item scope, QR normalization before queue storage, device-bound confirmation identity, fresh scoped receipt reopening and mobile acceptance guidance. No shift handover or new native permissions. |
| 2.48 | 10 December 2026 | Added opt-in Shared Item Loan custody: permanent item identity/label, named borrower and custodian scope, separate loans/events, Take, reported and confirmed returns, overdue views, policy snapshots, lost/damaged recovery, exact-request replay and scanner/touch controls in the shared Service Task Panel. Paired-mobile custody and later workflow types remain planned. |
| 2.47 | 9 December 2026 | Added the CFG Kanban Setup and Permissions child workspace and parent shortcut, grouping existing bridge, operator, production resource, service, logistics, mobile, TV and native ERPNext permission screens without changing authorization |
| 2.45 | 11 November 2026 | Added scanner-first consolidated Certificate Process partial progress, immutable micro-lot audit, one Repack at Card closure, immediate Pending ERP Consolidation visibility, compatible output-tag accumulation, and Process Certificate Set/posting filters in Kanban Operational Inventory Balance without double-counting provisional quantity |
| 2.44 | 11 November 2026 | Corrected Certificate Process Repack target Inventory Dimension, enabled compatible existing output-tag accumulation with recovery-safe prior-quantity snapshots, and restored persistent scanner-ready focus in Certificate dialogs |
| 2.43 | 11 November 2026 | Connected direct ERPNext submission of a no-BOM Certificate Process Repack to the authoritative Kanban reconciliation so reservation release, output-tag activation, certificate issuance, Run/Cycle completion and Card release cannot be skipped |
| 2.42 | 11 November 2026 | Added controlled no-BOM Certificate Process recovery: immutable manager request, Run/Cycle/Card freeze, Draft Repack snapshot/discard, submitted ERPNext Repack cancellation, certificate revocation retention, untouched-output safety checks, source tag/Batch/Warehouse/Certificate Set restoration, separate output-tag merge/void, audited final reconciliation, and Card release |
| 2.41 | 11 November 2026 | Extended Process Certificates to normal BOM/Work Order/Job Card production: operation-stage gates from prior results or scanned Material Runs, shared Job Card evidence for reusable Process/Station Cards, immutable execution result Set snapshots, final Manufacture output dimension assignment, mandatory exact output identity, submission-only certificate binding, and a dedicated acceptance guide |
| 2.40 | 11 November 2026 | Added the scanner-first no-BOM Certificate Process runtime: dedicated Master mode and Run audit, exact source-tag and certificate gates, optional Batch behavior inherited from ERPNext Item, full-tag reuse or mandatory partial output tag, quantity-conserving same-Item Repack, submission-only tag/certificate mutation, printable field-arm commands, cancellation safety, workspace visibility, and plastic-bag acceptance guide |
| 2.39 | 11 November 2026 | Added the Process Certificate foundation: submitted revision-controlled Certificate Types, immutable exact Certificate Sets and issued-instance schema, Production Master input gates/output rules, Handling Unit certificate-state visibility, automatic idempotent ERPNext `Process Certificate Set` Inventory Dimension creation for all stock documents, and native Stock Ledger/Stock Balance exact-set filtering including direct ERP documents |
| 2.38 | 10 November 2026 | Corrected Skip-WIP settlement so ordinary inputs are consumed once in the final Manufacture entry; added immutable Job Card-end versus Work Order-receipt Material Run settlement, automatic reuse of the original source-tag scans without double Kanban consumption, native input-row splitting for multiple scanned Batches, Draft/submit/reversal linkage, and closure gates for orphan production Drafts or unsettled Draws |
| 2.37 | 10 November 2026 | Added opt-in per-BOM-component Operation Material Draws: immutable release-time rule snapshots, scanner quantity plus physical source-tag capture inside Start Material Run, Warehouse/UOM/Company/quality validation, cross-machine over-reservation protection, BOM-ratio progress gating, FIFO carry-forward, safe pre-progress cancellation, focus recovery, and unchanged simple-operation defaults; exact serial membership and final ERP Material Trace/ERP settlement remain explicit next packages |
| 2.36 | 10 November 2026 | Corrected scanner Report Progress routing after a Material Run starts: the open-run execution has first priority, the sole In Progress/Paused lane has second priority, downstream Ready lanes no longer cause false ambiguity, and genuine multi-lane ambiguity uses scanner-only numbered selection instead of a screen-only instruction |
| 2.35 | 10 November 2026 | Added the optional high-frequency Operation Material Run foundation: revisioned Operation Profile policy, immutable Process Execution snapshots, one open run per lane, idempotent operator/session audit, live execution visibility, progress linkage/closure, empty-run recovery, and scanner-only actions through printable `CFG:CMD:START_MATERIAL_RUN` and `CFG:CMD:CANCEL_MATERIAL_RUN`, numbered ambiguity selection, configurable output boundary, Confirm/Cancel, and focus restoration; material draws, progress gating, exact serial reservation and ERP settlement remain explicitly deferred packages |
| 2.34 | 10 November 2026 | Adopted the PPHU V1.8 handover baseline and added the first scanner-first traceability slice: printable commands for initial output serial, Hopper change, and material Batch change; exact active-operation selection; physical Handling Unit validation; immutable idempotent event evidence with scanner/device source fields; recent event visibility and live refresh; and an explicit no-ERP-stock/no-QC/no-machine-control boundary for the future shared PLC/SCADA event contract |
| 2.33 | 6 November 2026 | Added the scanner-first Join / Set Direct Senior crew action so a new or active member can be audited as Senior / Overseer with Direct Participation and, when their competency approvals qualify, satisfy both Qualified Lead and Active Supervisor rows without requiring a fictitious second person; Crew Controls now gives only the policy-scoped L-level a prominent compact badge and keeps role/minimum/authorization details in fine print; submitted Crew Requirement Profiles, Crew Templates, and Workstation Crew Requirements now support reasoned Active lifecycle changes with user/time audit, reference safety, preserved historical snapshots, and live workstation compliance re-evaluation; available Process/Station Cards can establish the exact selected Job Card's crew before runtime allocation, while Workstation Queue rows expose the same persistent crew controls without requiring access to the main Production Card |
| 2.32 | 28 October 2026 | Added opt-in incremental Loose WIP release per BOM component, positive-load Job Card start readiness, per-operation-cycle usage closure evidence, Job Card-scoped consolidated ERP consumption and unused returns, and Operator Complete partial card closure with audited unfulfilled quantity returned to the Job Card queue while preserving independent handoff rules |
| 2.31 | 28 October 2026 | Added the dedicated printable `CFG:CMD:RECORD_WIP_BIN_USE` production command for Standard Quantity WIP bins, including single eligible Job Card routing, numbered multi-Job selection, Scanner Help, command-label catalog, and the existing audited no-stock-posting usage dialog |
| 2.30 | 28 October 2026 | Corrected Production Material Trace submission so the scanner posts the exact visible Draft Stock Entry instead of relying on an older Card-context list, exposes truthful physical-staging readiness, and keeps the popup open when a server gate rejects submission |
| 2.29 | 28 October 2026 | Separated reusable Process/Station operation closure from the main production lifecycle: a submitted active Work Order may remain Not Started while a card-sized operation allocation closes against authoritative Job Card progress, releases only its reusable operation Card, preserves cumulative handover, and leaves the main Cycle, Work Order, remaining Job Card demand, materials, and manufacture receipt open |
| 2.28 | 28 October 2026 | Added printable cumulative Material Quantity commands: absolute labels continue to set the quantity, `CFG:QTY:MATERIAL:+n` labels now add consistently across Production Material Trace and WIP usage dialogs, and repeated scans can build odd material quantities before the physical source/bin scan |
| 2.27 | 28 October 2026 | Corrected Production Material Trace field visibility refresh on Frappe v15 by normalizing Dialog field wrappers before toggling them; quantity → source Stock Tag → Loose WIP Bin now continues through allocation instead of stopping with `wrapper.toggle is not a function` |
| 2.26 | 28 October 2026 | Prevented silent Loose/Standard WIP material-scan loss by replacing the single pending scan slot with a bounded ordered queue, adding visible queued/rejected scan feedback, replacing the last no-row silent return with an explicit recovery message, and documenting the distinct load, floor-use, and final-posting scan sequences |
| 2.25 | 28 October 2026 | Implemented Dispatch E3: atomic late lorry claim through a Company-specific Warehouse Operations card, one linked loading Manifest, exact tagged loading scans, explicit untagged physical-pick confirmation, controlled same-Company direct ERP Material Transfer, Loaded feedback closure, and reason-bound pre-posting claim release that preserves E2 reservations; customer fulfilment remains E4 |
| 2.24 | 28 October 2026 | Implemented Dispatch E2 without stock movement: immutable Profile-snapshot Plans for Customer Order and Open Route Stock, operator submit and Supervisor approval, scan-first tagged and verified untagged/mixed reservations, Ready-for-Vehicle preparation state, reason-bound release/cancellation, quantity-ledger and Allocation audit, safe live refresh, Dispatch workspace visibility, and an independent acceptance test; vehicle claim and Manifest/ERP transfer remain E3 |
| 2.23 | 28 October 2026 | Implemented Dispatch E1 without stock mutation: manager-controlled revisioned Dispatch Profiles, permanent Dispatch Operations Location Card and A6 print, operator-responsibility filtering, priority ordering, single-choice recommendation, read-only Logistics-panel workflow review, separate CFG Dispatch Control workspace, and an independent acceptance test; Dispatch Plans and reservation remain E2 |
| 2.22 | 28 October 2026 | Established the mandatory Production scanner-first delivery standard and completed the Loose WIP command entry points: Record Loose WIP Use and Prepare Consolidated Loose WIP Consumption are now globally dispatched, selectable in Print Command Labels, documented in Scanner Help, and protected by the same context and authorization gates as their touch actions |
| 2.21 | 27 October 2026 | Added typed mixed-mode Production Material Trace routing: physical Stock Tags, Standard WIP Bins, and Loose WIP Bins now select compatible pending rows from live role/Pool/Workstation/Item/Company/Warehouse/UOM/Batch context; quantity-first scans are held until identity resolution, bin-first optional/required source flows are preserved safely, and ambiguous matches continue through numbered scanner selection without rescanning |
| 2.20 | 27 October 2026 | Added Loose Multi-Item WIP Bins: permanent allow-listed multi-Item bins, variable no-capacity Job Card transfer loads without child-tag splitting, repeatable operation-card usage accumulation, immutable per-cycle use evidence, final Work Order-level consolidated ERP consumption, controlled unused-material returns, supervisor report visibility, print identity, and a complete acceptance guide while preserving Standard WIP behavior |
| 2.19 | 27 October 2026 | Added Logistics Quantity Bins: a permanent lorry/bin QR receives a controlled partial Item/Batch quantity from a physical source Stock Tag without printing a child tag, preserves an internal audited fill identity and exact source genealogy, supports matching top-ups and controlled return-to-source, and moves through ordinary Manifest/ERP confirmation controls |
| 2.18 | 27 October 2026 | Corrected Pause and Give Way runtime selection: a paused Job Card is no longer offered for a second Process/Station Card allocation, its paused queue row cannot carry stale supervisor priority into the eligible-work list, the Ready replacement remains recommended, and interrupted work continues only through Resume Paused Work |
| 2.17 | 26 October 2026 | Closed the V1 in-flight production cancellation gap with manager-only freeze, audited Job Card timer pause, live ERP/physical dependency assessment, ordered ERPNext reversal guidance, WIP/Handling Unit reconciliation gates, protected floor writes, Supervisor Action Centre visibility, immutable evidence, and final Card release only after zero blockers |
| 2.16 | 26 October 2026 | Preserved an active supervisor WO/Job Card sequence across repeated reusable Process Card cycles so a newer system-generated runtime queue entry cannot silently restore the oldest-WO fallback |
| 2.15 | 26 October 2026 | Connected reusable Process/Station Card recommendations to the audited supervisor dispatch sequence for one eligible Workstation, displayed the recommendation basis and queue rank to the operator, and retained the Operation Profile runtime-selection rule as the no-override fallback |
| 2.14 | 26 October 2026 | Added P07-0D2B2 controlled Kanban adjustment application with second-person proposal-bound Correct Records authorization, live stale-value revalidation, immutable signed Correction progress entries, atomic execution/summary recalculation, resolved-request audit links, idempotent application, and explicit no-ERPNext/no-stock/no-payroll mutation boundary |
| 2.13 | 26 October 2026 | Added P07-0D2B1 immutable operation-quantity adjustment proposals with current-value preview, signed Good/Reject deltas, ERP Job Card ownership and released/target/terminal safety gates, cancellation/revision audit, and deliberately no operational or ERPNext mutation |
| 2.12 | 26 October 2026 | Added an early BOM guardrail for Job Card material control: Item Operation becomes mandatory on every raw-material row, Save/Submit rejects missing or off-route mappings, and downstream Kanban Master and Work Order validation remains in place |
| 2.11 | 26 October 2026 | Added P07-0D2A immutable correction requests with scanner/touch reporting, category-bound current-record snapshots, manager correction queue, request-and-decision-bound Correct Records authorization, ERP correction-reference resolution, terminal-state protection, and no mutation of original Kanban or ERPNext records |
| 2.10 | 26 October 2026 | Added P07-0D1 controlled live Cycle ownership transfer with scanner/touch workflow, replacement Job Code and configured-crew eligibility, separate Supervisor/Verifier approval using Transfer Ownership authority, two-minute single-use approval bound to replacement and reason, linked immutable owner-assignment history, Cycle timeline evidence, and unchanged ERPNext manufacturing records |
| 2.09 | 26 October 2026 | Added P07-0C read-only Workforce Supervisor Centre with permission-aware Company/Workstation filtering, missing-role and compliance-hold attention, competency expiry, actual live crew membership, operational participation-duration summaries, recent exact-action approval audit, authoritative-record links, and hidden-tab refresh suppression |
| 2.08 | 26 October 2026 | Added P07-0B2 exact-action supervisor pass for non-owner runtime Cycle closure: opt-in through immutable Supervisor/Verifier requirements with Close on Behalf authority, exact Job Code/scope/competency/presence/separation checks, two-minute single-use context-bound approval, scanner-first confirmation without operator-session switching, and read-only approval audit history |
| 2.07 | 26 October 2026 | Added P07-0B1 advisory runtime job-role coverage: Cycle owner and active crew matching against immutable role requirements, independent Job Code/scoped Authority Role/competency/presence/separation checks, read-only Cycle Role Assignment intervals, live operator visibility, and terminal-history closure without production blocking |
| 2.06 | 26 October 2026 | Added P07-0A scoped multi-role authority foundation: configurable capability roles, multiple Company/Operation/Workstation/Responsibility/date-scoped Operator assignments, production Card job-role requirements, immutable Cycle snapshots, workspace access, and explicit legacy-role fallback without premature runtime blocking |
| 2.05 | 26 October 2026 | Added optional per-Card Job Owner enforcement: stable Job Codes, Operator Profile eligibility, immutable Cycle policy snapshot, first-operation ownership acceptance, single Operator-in-Charge visibility, auditable Owner Assignments, and unchanged legacy flow for Cards that keep enforcement disabled |
| 2.04 | 26 October 2026 | Added the permission-aware Shared Job Register using the approved reuse-first model: CFG Kanban Cycle as shared work instance, Process Execution as operation execution, and Job Participation as contribution intervals, with operation/participant summaries and an explicit no-attendance/no-payroll interpretation boundary |
| 2.03 | 26 October 2026 | Added the separate CFG Job Architecture workspace inside the CFG Kanban app, grouping the existing identity, competency, crew-policy, live workforce, authorization, participation, Cycle, Process Execution, operation result, Event, and Exception records while clearly excluding unimplemented EODR, payroll, general-capacity, and cross-app schema |
| 2.02 | 24 October 2026 | Added lightweight 15-second live revision checks for Service and Logistics panels with in-place status refresh, persistent operator alerts, filter/scroll preservation and selected Manifest/ERP feedback monitoring; hardened the checks against dialogs or scanner/actions starting while a request is in flight by revalidating popup, input, frozen-action and operator-session state before every render; added deliberate Manifest-list selection scrolling with visible loaded-card feedback; also documented selective/full scanner-command printing with safe custom or translated display labels |
| 2.01 | 22 October 2026 | Added Workforce P06 scanner-first Workstation Crew controls to each Production execution lane: touch and printable QR commands for persistent crew open/join/break/resume/leave/main/context/close actions, existing Employee QR identity without terminal-login replacement, live crew/compliance status refresh, and controlled two-scan crew closure |
| 2.00 | 22 October 2026 | Added Workforce P05 Employee Job Participation Ledger: separate immutable participation segments for direct labour and oversight, crew join/break/resume/leave/role-change projection, compliance-hold stop/restart, completion/cancellation closure, explicit no-policy operator fallback, and no duplication of ERPNext Job Card production quantity |
| 1.99 | 22 October 2026 | Added Workforce P04 server authorization: effective competency/crew/lead/supervision/trainee/concurrency/expiry checks at allocation, start, progress, crew change, completion and WIP release; immutable Compliance Check snapshots; persistent Crew Compliance Holds with automatic resolution; unconfigured operations remain backward-compatible and ERPNext stays quantity-authoritative |
| 1.98 | 22 October 2026 | Added Workforce P03 persistent Workstation crew registry: approved expected-roster templates, one active Crew Session per Company/Workstation, scanned actual Membership intervals, break/resume/leave/main-operator/context controls, immutable Crew Events, and separate helper identity from terminal authentication |
| 1.97 | 22 October 2026 | Added Workforce P02: submitted reusable Crew Requirement Profiles, four crew modes, skill/level/role requirements, trainee and active-supervision controls, Operation/Profile assignment, Workstation safety restrictions, optional stricter Process/Station Card selection, and a conservative effective-policy resolver that never weakens a higher safety rule; runtime blocking remains P04 |
| 1.96 | 22 October 2026 | Added Workforce P01: manager-controlled Skill registry, submitted Employee competency approvals with L0–L4, explicit independent/supervision authorization, certification/expiry and overlap validation, controlled status audit, Operator Profile summary, workspace access, acceptance guide, and a neutral no-TrackQMS dependency boundary |
| 1.95 | 22 October 2026 | Separated operator-facing container identity from immutable production-fill audit identity in Operational Inventory Tag Detail: permanent output containers now show their human-readable reference and physical scan code while retaining the internal `VCONT-...` code and Handling Unit link for audit |
| 1.92 | 22 October 2026 | Corrected the Production Operator Panel's first live synchronization so supervisor approval or release performed while the operator tab is hidden, inactive, or blocked by a dialog reloads the Card instead of being silently accepted as a stale revision baseline |
| 1.91 | 22 October 2026 | Corrected ERPNext v15 generated-Batch binding for staged production outputs: submitted Stock Entry Detail, Serial and Batch Bundle, and exact Stock Ledger Entry evidence are resolved before output tags/containers are activated, without guessing from Batch recency |
| 1.90 | 22 October 2026 | Reconciled partial WIP-bin actual use with the final Manufacture receipt: a submitted unused-material return now resolves that exact input variance, removes only its supported balance from ERPNext's later Manufacture mapping, prevents a duplicate production-tag demand/double consumption, and repairs an existing Draft during controlled submission |
| 1.89 | 22 October 2026 | Added permanent Production Output Containers: one reusable QR can receive a new immutable manufactured fill on each ERP submission, then the same container scan resolves that exact Item/Batch as input to the next production process; full consumption empties the container for reuse, with guarded reversal and Container Content audit |
| 1.88 | 22 October 2026 | Reused printed Good quantity commands inside Production Material Trace as hands-free per-container output quantities: scan `CFG:QTY:GOOD:+50`, then scan an unused output tag to stage 50 units; added 50 to the default printable quantity set |
| 1.87 | 22 October 2026 | Allowed one or several production-output tags to be staged before ERPNext generates the finished Batch; on the single Manufacture submission, the authoritative ERP Batch is bound to every staged tag before activation, with clearer multi-container and Serial Number guidance |
| 1.86 | 22 October 2026 | Corrected Manufacture output scanning when optional input and output rows coexist: an active Handling Unit now routes to input allocation, an unused preprinted main tag routes to output staging, and the sole remaining ERP output row resolves safely even when the browser selection is stale; clarified that the Serial Number field is not a Batch field |
| 1.85 | 22 October 2026 | Exposed each Draft or submitted WIP-bin unused-material return on its related Operation Card using the existing Job Card linkage and submit action, while retaining the complete view on the main Production Card |
| 1.84 | 22 October 2026 | Added the missing handling-unit quantity-ledger event for submitted WIP-bin unused-material returns, restoring only the confirmed unused quantity to the original source tag |
| 1.83 | 22 October 2026 | Corrected WIP-bin Current Trace Lines to distinguish Prepared, Actual Used, and Unused Return quantities and to keep a linked Return Draft visible instead of displaying the original full prepared load as consumed |
| 1.82 | 22 October 2026 | Added context-sensitive actual WIP-bin consumption: the existing quantity command/control now records actual use separately from prepared quantity, applies Pool-based routine/supervisor rules, reduces the native consumption Draft before submission, automatically creates a WIP-to-source Draft for unused balance, keeps the bin In Use until that ERP return submits, and restores returned source-tag quantity from ERP feedback |
| 1.81 | 22 October 2026 | Added the missing General Service Point Location Card print action and dedicated A6 permanent-location QR format |
| 1.80 | 22 October 2026 | Added Item-specific physical capacity per reusable WIP-bin Handling Unit, allowing heterogeneous bins in one pool (for example 1 + 2 against an ERP requirement of 3); scanner allocation now uses the scanned bin capacity, permits a zero Master fallback when every active Pool bin is configured, and reserves partial-bin exceptions only for actual under-filling |
| 1.79 | 22 October 2026 | Added scalable Operational Inventory drill-down: Active Tags now count only active identities, the count opens exact Company/Warehouse/Item/UOM tag rows, and Tag Detail shows quantities, batch, quality, movement, custodian/location, reconciliation and scan evidence with a Summary View return action |
| 1.78 | 20 October 2026 | Corrected WIP-bin consumption to a true single-scan flow: the Draft Stock Entry purpose now controls the UI, source-tag/row-selection controls are excluded, and the scanned Ready bin securely resolves its exact Item, Warehouse, UOM, Batch, Cycle, Job Card and ERP consumption row before Draft binding |
| 1.77 | 20 October 2026 | Restored reliable Ready WIP-bin recognition in the full Production Material Trace dialog: direct-field Enter/Tab now synchronizes the completed browser scan before allocation, and scans reaching the underlying Production scanner are redirected to the open trace workflow |
| 1.76 | 20 October 2026 | Reverted the progressive Production Material Trace presentation from 1.74 after floor acceptance found scanner-command and field-visibility regressions; restored the previously proven persistent scanner dialog and full material controls while retaining later production-cycle closure work |
| 1.75 | 20 October 2026 | Added all-or-nothing main-production closure of related Process/Station runtime Cycles: eligible operation Cards are completed and recycled automatically, while incomplete quantity, Job Card, WIP-bin, task-gate or ownership conditions keep the main Card open with an exact blocker |
| 1.73 | 20 October 2026 | Added a persistent **Scan Operator with Camera** action directly in the Production scanner header before login and while switching operator, while retaining fixed-scanner and credential/PIN alternatives |
| 1.72 | 20 October 2026 | Compressed the Production Operator sticky header for 8-inch tablets: operator and Station now share one row, repeated scanner/current-action guidance collapses on short screens, and the essential scanner state, current action and navigation controls remain visible |
| 1.71 | 20 October 2026 | Separated scanner Cancel from material reversal: closing Production Material Trace now restores the main Scanner Ready field after the modal transition, while persistent Release/Cancel Loaded Material row actions reverse the selected Draft allocation without closing the dialog |
| 1.70 | 20 October 2026 | Added suffix-independent Scanner Ready processing and focus-time handler rebinding so a scanned reusable WIP-bin code is recognized and allocated instead of remaining as inactive text after the source-tag step |
| 1.69 | 20 October 2026 | Made the persistent Material Trace Scanner Ready field capture scanner suffixes directly and queue the next different WIP-bin tag or command instead of dropping it while the source scan finishes |
| 1.68 | 20 October 2026 | Kept Production Material Trace open across source-tag and WIP-bin scans, isolated scanner Enter/Tab from modal dismissal, and repaired both ordinary staged-material and Draft WIP-bin cancellation controls |
| 1.67 | 19 October 2026 | Corrected the ERPNext manufacturing order for WIP bins: Job Card completion now permits Ready/In-Use/Consumption-Draft loads so ERPNext can accept their material consumption, while Transfer Draft/Open reconciliation still block Job Card submission and Cycle/Manufacture closure remain blocked until every load is Consumed |
| 1.66 | 19 October 2026 | Removed the Standard Quantity WIP Bin progress/consumption deadlock: target progress now persists while Job Card auto-submit is deferred by active bins, submitted consumption retries deferred auto-submit, and Draft WIP-bin cancellation uses a refresh-safe non-submit button with visible confirmation |
| 1.65 | 18 October 2026 | Corrected Material Genealogy route refresh so opening Full Genealogy for a newly searched Stock Tag reloads that tag instead of retaining the prior cached result; stale slower lookups can no longer overwrite the latest selection |
| 1.64 | 18 October 2026 | Added the mandatory V2 planning reminder and exit checklist so TPS analysis plus WIP-bin ageing/andon escalation, supervisor notifications, utilization/capacity statistics, and optional controlled cleaning/inspection readiness cannot be silently omitted from future V2 scope |
| 1.63 | 18 October 2026 | Added the read-only Supervisor WIP Bin Control report with physical-bin and active-load state, production context, state age, configuration and state-mismatch warnings, Open reconciliation visibility, attention filtering, workspace access, and an acceptance test that preserves ERPNext as stock authority |
| 1.62 | 18 October 2026 | Added the server-enforced operation-card WIP-bin closure gate: both panel and scanner closure remain blocked while the selected Job Card has an active transfer/Ready/In-Use/consumption load or Open reconciliation, with exact physical bin/state guidance before Card reuse |
| 1.61 | 18 October 2026 | Extended controlled WIP Bin reconciliation to submitted transfer cancellation: the bin remains Exception, restored source-tag quantity is safety-reserved, Supervisor exact-bin/source verification releases material returned to source, and material left in WIP requires an exact later submitted transfer before a separately linked Ready load is recovered |
| 1.60 | 18 October 2026 | Added controlled WIP Bin cancellation reconciliation: submitted consumption cancellation now creates a Critical Exception and immutable reconciliation, blocks the bin, requires exact-bin rescan plus Supervisor Override, restores verified material through a separately linked Ready load, or permits Empty only against an exact later submitted ERPNext correction |
| 1.59 | 18 October 2026 | Added the controlled Standard Quantity WIP Bin partial exception: Pool opt-in, Supervisor QR plus Override authorization, scanner quantity support, mandatory reason, immutable Employee/User/session/time evidence, exact partial source reservation and downstream consumption, and corrected the Job Card active-bin completion guard |
| 1.58 | 18 October 2026 | Completed the Standard Quantity WIP Bin operation-consumption gate: Ready-load visibility by Job Card, scanner-created Draft consumption, exact Ready-bin/Item/Warehouse/UOM/Batch binding, cancellable Draft scans, submitted ERP feedback to Consumed/Empty, and Job Card/Manufacture completion blocks while physical bins remain unconsumed; removed the temporary Work Order safety stop |
| 1.57 | 17 October 2026 | Added audited Handling Unit print choices for the existing 45 × 250 mm trace tag plus 50 × 30 mm, 100 × 50 mm, and A6 permanent reusable-bin/bin-slot barcode cards; all formats encode the visible physical identity and keep mutable contents out of the fixed label |
| 1.56 | 16 October 2026 | Added scanner-first Draft transfer allocation for Standard Quantity WIP Bins: numbered row selection, optional/required/ERP-only source handling, partial reservation from a larger source Stock Tag, Empty pool-bin validation, cancellable Draft loads, source quantity confirmation only after submitted ERP transfer, reversal restoration, and complete-row submission gates; Work Order release remains safely blocked until operation consumption is delivered |
| 1.55 | 16 October 2026 | Added the immutable Standard WIP Bin Load audit backbone: per-load Item/Batch/quantity and production-context snapshots, one-active-load bin exclusivity, native ERP transfer/consumption row validation, submitted Stock Entry Ready/Consumed confirmation, cancellation reversal/Exception handling, and workspace investigation access; floor scanner allocation remains deliberately gated |
| 1.54 | 16 October 2026 | Added the safe configuration foundation for Standard Quantity Reusable WIP Bins: a distinct Handling Unit role, strict non-mixed fixed-bin identity, one-operation/workstation WIP Bin Pools, Item-specific full-bin quantity mapping on BOM material rows, compatibility validation, workspace access, and an explicit runtime safety stop until controlled fill/consume posting is delivered |
| 1.53 | 16 October 2026 | Added printable scanner commands for **Go to Current Work** and guarded runtime **Close Kanban Cycle**; closure now uses a scanner-ready confirmation and reuses all ERP, quantity, authorization, and Process Task gates |
| 1.52 | 16 October 2026 | Marked Gate 2C live-site accepted and added native Skip-WIP Job Card/Work Order material consumption: controlled Draft `Material Consumption for Manufacture`, operation-card scoping, partial tagged-bundle usage, remaining tag balance, live per-Job-Card consumed/pending quantities, explicit ERP submission, scanner row selection and printable material-quantity commands |
| 1.51 | 16 October 2026 | Marked Gate 2B live-site accepted and added Gate 2C isolated private media per direct Action Run: multiple photo/file upload, visible server-time/GPS camera stamping, recoverable pre-post archive, pending-upload guard, available-only immutable snapshot, post-snapshot lock, operator view, and supervisor Action Run gallery without attaching evidence to the reusable Card |
| 1.50 | 16 October 2026 | Replaced the DocType Action parent-field Dialog layout path with the same direct Frappe control renderer used by working child observations, restoring editable Summary, Outcome and Notes controls while retaining read-only context fields, reactive visibility, typed collection and server allowlisting |
| 1.49 | 16 October 2026 | Corrected DocType Action parent controls so Operator Input fields consistently remain editable when Frappe serializes Check values as strings or integers; server-context and explicitly read-only fields remain protected |
| 1.48 | 16 October 2026 | Added Gate 2B direct DocType Action Card scanning in Kanban Service Tasks, explicit Resume versus Start New intent, per-occurrence opaque Run identity, retry deduplication, operator ownership and Supervisor history scope, reusable-card form context, Task-only profile rejection, and production isolation; direct Action Run media capture remains a later package |
| 1.47 | 16 October 2026 | Added Gate 2A exact non-production DocType Action Card configuration, enabled/Valid profile validation, immutable profile identity, zero production quantity, explicit production/logistics isolation, controlled replacement support, and a dedicated CR80 QR print format; direct Resume/Start New scan resolution remains the next serial package |
| 1.46 | 16 October 2026 | Added Gate 1G explicit development-only draft and submittable pilot targets with repeatable observation rows, an administrator-triggered idempotent pilot policy/profile installer, exact-name-only engine isolation, normal Kanban Terminal target permissions, automated contract tests, and a standalone live acceptance guide |
| 1.45 | 16 October 2026 | Added Gate 1F stable private-media references and supervised recovery: available same-Task evidence is pinned by registry ID without copying S3 binaries or signed URLs; the mapped form opens evidence through authorized temporary links; the Supervisor Action Centre lists document recovery attention; and a scanned Supervisor can return an unposted Run to its existing form or reconcile the exact linked target docstatus with immutable attempt/event audit |
| 1.44 | 16 October 2026 | Added Gate 1E phone/tablet mapped document form in the Service Task panel: automatic exact-event opening, visible/read-only parent mappings, safe reactive conditions, repeatable first-level child row cards, Draft-versus-Submit controls, same-dialog failure/retry, pending-task resume button, terminal-state/target feedback, and exact-Run resume access for the initiating verifier |
| 1.43 | 16 October 2026 | Added Gate 1D Service Task binding: optional validated Action Profile plus exact Start/Complete/Verification trigger and required-closure setting on Task Schedule; immutable occurrence snapshot; automatic one-Run resolution; explicit Pending Document Posting status; posting-policy-aware release; premature-submit validation; linked Task events; and controlled Run cancellation on Task disposition. Phone/tablet mapped form remains Gate 1E |
| 1.42 | 16 October 2026 | Added Gate 1C controlled server mapper/writer: immutable-snapshot target selection, allowlisted typed parent/child values, Service Task/fixed/server sources, safe conditions, terminal-User create/write/submit enforcement, distinct Draft/Submitted results, persisted form-payload integrity hash, retry reuse of one linked target, and reconciliation for uncertain or externally changed targets; Service Task event/UI binding remains pending |
| 1.41 | 16 October 2026 | Added Gate 1B immutable, idempotent `CFG Kanban DocType Action Run` identity; pinned profile revision/mapping snapshot; immutable Action Attempts; separate Employee/terminal attribution; Service Task and Event links; database lock/uniqueness guards; sanitized errors; and controlled Supervisor cancellation/reconciliation while retaining the non-posting boundary |
| 1.40 | 16 October 2026 | Added the locked Special DocType Card source specification and Gate 1A protected target policies, metadata-driven parent/child action profiles, revision/fingerprint invalidation, server validation, and non-posting operator-form preview; explicitly documented that Action Runs, Service Task triggers, writes, and direct cards remain pending |
| 1.39 | 14 October 2026 | Added optional, dependency-free compatibility with Hidden Item Settings: user allow-list visibility, filtered Kanban BOM previews and Operator material responses, protected restricted Master mappings, neutral attention messages, and server-managed inclusion in native ERPNext production Stock Entries |
| 1.38 | 14 October 2026 | Added per-BOM-component source Warehouses, ERPNext Item Operation validation, Work Order-wide and Job Card-specific WIP transfer modes, Skip-WIP direct consumption, live stock/shortage display, operator-confirmed Draft/automatic posting, duplicate-draft protection, controlled Stock Entry submission, and the revised RW Noodle acceptance flow |
| 1.37 | 10 October 2026 | Added Warehouse-card adoption of already-posted ERP finished stock, locked ERP-versus-tag balance validation, preprinted tag activation, exact Batch/Serial checks, supervisor reservation to eligible stock-replenishment Cycles, allocation release, Cycle allocation indicators, audit records, and ERP/tag/untagged report columns |
| 1.36 | 9 October 2026 | Exposed QR printing on every master-backed Card, separated Card identity replacement from printing, recorded Card print time/user, and labelled Transfer and Withdrawal print formats correctly |
| 1.35 | 9 October 2026 | Added controlled Withdrawal Kanban for non-BOM consumables, independent Stock Withdrawal responsibility, optional tagged/untagged selection, tag reservation, native ERPNext Material Issue posting, submission feedback, Card recycling, cancellation safeguards, Logistics-panel operation, and an independent L2 system test |
| 1.34 | 9 October 2026 | Added Transfer Kanban release into Logistics Movement Manifests, explicit internal versus intercompany route modes, direct and Goods-in-Transit Material Transfer Stock Entries, optional no-tag ERP-stock lines, ERP-submission feedback, Card/Cycle completion, cancellation safeguards, and scan-card Manifest lookup |
| 1.33 | 9 October 2026 | Separated physical supplier delivery from usable purchase fulfilment, added rejected-warehouse disposition records, replacement/return reconciliation, validated concession transfers, controlled short close, Receipt Exception lifecycle and Card-release protection |
| 1.32 | 4 October 2026 | Added independent accepted-return physical disposition with quantity-conserving splits, Company/Warehouse/rate validation, controlled Draft Material Receipt, no-stock disposal, draft discard, ERP submit/cancel feedback, and combined accounting-plus-stock closure |
| 1.31 | 4 October 2026 | Added accountant-only post-QC source/no-credit decisions, same-Company/Customer and remaining-quantity validation, idempotent non-stock Draft Sales Invoice Return preparation, ERPNext-owned tax/e-Invoice submission, submit/cancel feedback and controlled replacement revision |
| 1.30 | 4 October 2026 | Replaced the draft return concept with two practical floor workflows: Customer Return for QC from a Customer Site without prior DN/invoice, optional customer acknowledgement, private timestamped/geotagged evidence, printable/scannable Temporary Return Note, QC receipt/disposition and accounting-pending handoff; plus exact submitted-DN correction through a controlled Return Delivery Note with invoiced-DN safety hold |
| 1.29 | 4 October 2026 | Initial return-intake draft (superseded by 1.30 before deployment) |
| 1.28 | 3 October 2026 | Added policy-controlled customer proof of delivery, attended/unattended/no-proof dispositions, private photo/signature/file evidence, server-time and GPS capture, supervisor thumbnail review, server-enforced closure, and safe post-proof cancellation blocking |
| 1.27 | 3 October 2026 | Added controlled customer Delivery Note creation from confirmed Stock Tag allocations, site-specific Draft/auto-submit policy, locked Item Price validation, mandatory ERP parent/child inputs, submission-only tag consumption, reusable-container completion, cancellation restoration, amendment revision, and Exception/idempotency audit |
| 1.26 | 3 October 2026 | Added customer Stock Tag allocation, partial/full quantity reservation, complete reusable-container expansion, audited release/reconfirmation, ERP stock validation, container safeguards, and Delivery Allocation genealogy history without prematurely moving ERP stock |
| 1.25 | 3 October 2026 | Added Customer Site scan resolution, Company-specific Vehicle Warehouse setup, immutable operator-scoped Delivery Sessions, idempotent start/cancel audit, workspace records, and the explicit no-stock-movement C1 boundary |
| 1.24 | 3 October 2026 | Added one-scan complete reusable-container dispatch and receipt through intercompany Movement Manifests while retaining every contained Stock Tag as the ERP-accounted Item/Batch/quantity identity |
| 1.23 | 3 October 2026 | Added controlled exact-serial splitting from main Stock Tags to preprinted detachable child tags, quantity-preserving ledger evidence, and safe untouched-child merge back to the parent |
| 1.22 | 3 October 2026 | Added ERPNext-referenced exact Serial Number membership for received and produced Stock Tags, whole-tag production validation, consumption/reversal/replacement lifecycle handling, serial history, and genealogy/logistics visibility |
| 1.21 | 3 October 2026 | Added reusable-container content loading/unloading in the Logistics panel, immutable membership episodes, mixed-content policy, movement safeguards, workspace history, and genealogy visibility |
| 1.20 | 3 October 2026 | Added the read-only scan-any-tag Material Genealogy Explorer, upstream/downstream Handling Unit lineage, ERP movement/Manifest evidence, related-tag navigation, Handling Unit and Logistics-panel entry points, and printable A4 exact-trace report |
| 1.19 | 3 October 2026 | Added the Logistics-panel same-company tagged Warehouse-transfer assistant backed by Draft/Submitted ERPNext Material Transfer Stock Entries, Internal Warehouse Transfer responsibility, full-tag movement enforcement, and ERP-confirmed Warehouse updates |
| 1.18 | 3 October 2026 | Added scoped Operator-panel production material tracing for Stock Entries tied to the scanned Card's active Cycle Work Order, including fixed-scanner Enter handling, mobile camera scan buttons, automatic input-tag quantity, and submitted trace visibility |
| 1.17 | 2 October 2026 | Added Stock Entry-confirmed production trace transactions, tagged input reservation/transfer/consumption, staged preprinted output activation, cancellation reversal guards, ERP-only coexistence, and ERPNext v15 Batch Bundle resolution |
| 1.16 | 2 October 2026 | Added optional Item/Company mixed material-trace policies, ERP-only fallback, submitted Purchase Receipt tag activation, immutable ERP-origin references, and explicit first-slice limitations |
| 1.15 | 2 October 2026 | Extended scoped Supervisor access to report progress and complete active Operator/Senior Operator Service Tasks with full acting-Employee audit attribution, without granting Start, Cancel/Bypass, or cross-Supervisor control |
| 1.14 | 2 October 2026 | Added scoped Supervisor monitoring of matching active Operator/Senior Operator Service Tasks, including live progress visibility, while preserving action isolation unless View All Service Tasks is enabled |
| 1.13 | 2 October 2026 | Corrected Service Task eligibility ordering so responsibility/employee/Workstation access is applied before the 200-row display limit, and blank-Workstation tasks remain visible to eligible profiles |
| 1.12 | 2 October 2026 | Corrected Dynamic Form interaction refresh so Check and Select controls remain clickable while dependent visibility still updates after each completed value change |
| 1.11 | 2 October 2026 | Implemented reactive Dynamic Form Visible Conditions in Service, Process Task, and production-operation dialogs; added safe syntax validation and server-side exclusion of hidden mandatory fields/evidence |
| 1.10 | 2 October 2026 | Required source Company/Warehouse on new Stock Tags, added controlled initial-Warehouse recovery for legacy blank tags, documented Manifest destination timing, and improved Operator Profile names and workstation/operation grids |
| 1.9 | 2 October 2026 | Corrected Service Task isolation: an unticked Supervisor no longer sees or operates another Employee's ordinary assigned work; direct APIs, media, schedule requests, service-point scans, and verification access now apply the same server-side responsibility rules |
| 1.8 | 2 October 2026 | Added serial Tag Range Registries, read-only candidate resolution, atomic lazy Tag Family/child materialization, range-aware Handling Unit activation and replacement, workspace access, and issuer-versus-inventory ownership guidance |
| 1.7 | 2 October 2026 | Made Production, Service, and Logistics refresh actions safely adopt the latest shared operator credential across parallel tabs without allowing a stale tab to erase a newer login |
| 1.6 | 1 October 2026 | Added safe default logistics Tag lookup, explicitly armed dispatch/receipt scan modes, mobile-first receipt progress, last-Manifest recovery, latest-10 completed history, mandatory ERP child-table capture, and cross-panel Logistics links |
| 1.5 | 1 October 2026 | Fixed Service Task correction/resubmission for numeric and Check answers; added persistent progress count/latest audit fields and live supervisor progress history |
| 1.4 | 1 October 2026 | Added Package B Movement Manifest dispatch/receipt, Logistics Operator Panel, guarded Delivery Note/Purchase Receipt commands, ERP feedback, cancellation, and exact operating prerequisites |
| 1.3 | 1 October 2026 | Corrected Package A scanning for preprinted logistics tags: visible code is primary, UUID is internal fallback, issuer/company number namespaces are explicit, form activation resolves scans, and replacement print QR/Code 128 use the visible code |
| 1.2 | 30 September 2026 | Added Package A multi-company Logistics Routes, Customer Scan Points, registered Stock Tag families, extended Handling Units, Company snapshots, immutable quantity ledger, migration, and explicit Packages B-C limitations |
| 1.1 | 25 September 2026 | Added buyer-owned Purchase Replenishment through Material Request, Purchase Order selection, guarded Purchase Receipt creation, partial receipt, ERP feedback, and Card recycling |
| 1.0 | 23 September 2026 | Re-audited repository code; added exact labels/internal fieldnames, card-behaviour split, runtime allocation/closure, Job Card sync, dashboard/dispatch, recovery table, and independent-LLM rules |
| 0.6 | 18 September 2026 | Added permanent Service Point QR, overlap/holiday policies, Supervisor cancellation/bypass, Process/Sample QR, controlled QC hold/retest, private multi-file evidence, timestamp/GPS camera capture, and recoverable removal |
| 0.5 | 18 September 2026 | Added private S3 media settings, task evidence gallery, mobile Service Task scanning, and scheduler guidance |
| 0.4 | 17 September 2026 | Added scanner-first focus recovery, command labels/function keys, and scan-driven progress quantities |
| 0.3 | 15 September 2026 | Added mobile camera scanning and the Administrator-only development Employee proxy |
| 0.2 | 15 September 2026 | Added Employee-based shared-terminal operator authentication, authorization, and audit attribution |
| 0.1 | 11 September 2026 | Initial manual covering the current stock, Sales Order, MTO, printing, scanning, execution, WIP, and audit functions |


## Warehouse-local FEFO and full Work Order override

Material Run source preview and final Start confirmation now reject expired source material.
For Batch-controlled Items, the Batch must exist, belong to the Item and not be disabled. When
both the tag and Batch have expiry dates, the earlier date wins; a later printed/tag date cannot
extend native Batch validity. An expiry equal to today's site date remains valid through today.
Carry-forward sources are checked again when starting a run and selected sources are checked
again before progress consumption, so an overnight run does not bypass expiry protection.

FEFO is evaluated inside the exact Company, Item, source Warehouse, stock UOM and compatible
Process Certificate Set. Held, inactive, unavailable, in-transit, incompatible Batch and active
manifest stock is excluded. Loaded production-container content is eligible only with a valid
single active fill in the same Company/Warehouse. Dates sort earliest first; undated stock is
last. Receipt/packed time and internal identity break ties. A smaller earlier balance is not
silently skipped to satisfy a larger requested quantity: use the smaller balance first.

An exception requires a supervisor with Override permission and unrestricted operation and
workstation scope, because the approval applies to the **entire Work Order**, including every
operation card, lane and later micro-run. It is not scoped to the initiating micro-run or Card.
It never allows expired/disabled/incompatible material or bypasses quantity/identity checks.
The approval is valid only while that exact Work Order is submitted and active. It does not
apply to another Work Order or automatically approve a new order when a reusable Card is reused.

On the active production Card, use **Approve WO FEFO Override**, or print and scan
`CFG:CMD:APPROVE_MATERIAL_FEFO_OVERRIDE`. If several orders are eligible, scan `CFG:SELECT:n`,
then scan the reason text and Confirm. Touch users can enter the same reason in the dialog.
The supervisor records one active approval; subsequent operators use it without repeating the
approval for each micro-run. The Material Run guide shows the active Work Order and reason.
Every draw that bypasses priority stores the approval link and immutable rotation evidence.

To stop the exception, use **Revoke WO FEFO Override** or
`CFG:CMD:REVOKE_MATERIAL_FEFO_OVERRIDE`, select the exact context, scan a revocation reason,
and Confirm. Revocation targets the exact displayed approval so a stale request cannot revoke
a newer replacement approval. Cancel safely exits either dialog. Scanner focus is restored
after errors/cancel, using the shared confirmation scanner. Approval/revocation records and
events remain in the audit history. Revocation affects new draws, not deletion/reversal of
previously authorized physical consumption.

## Material Run quantities in Operational Inventory Balance

Both Summary and Tag Detail show four additional quantities:

- **Material Run Reserved**: unused quantity held in active Material Draws.
- **Consumed Pending ERP**: used quantity not yet bound to a submitted ERP transaction.
- **Operational Remaining**: posted tag balance less consumption awaiting ERP.
- **Operationally Available**: tag availability less outstanding Material Run reservations,
  accounting for the used portion already reserved by a Draft Material Trace.

Example: posted tag quantity 1000, drawn 100, used 60, unused 40 gives operational remaining
940 and operationally available 900. ERP/tag quantity stays 1000 until submission. After the
60 units are adopted into an ERP Draft, the trace reserves those 60; the report subtracts only
the additional 40 and still shows operational availability 900. After submission changes
the tag to 940 and marks the draw Bound to ERP, it contributes no second deduction. Cancelled
draws contribute nothing. Unused balances on settled draws follow the existing release rules.

For raw materials controlled by ERPNext, select **Inventory Control Mode = ERP Stock**, or
clear that filter to include both inventory modes. The existing default **Kanban Operational
Inventory** excludes ERP Stock Items. Refresh the report after floor activity.

Existing Total, Reserved, Available and ERP Actual fields remain posted/ledger values. The new
fields are operational views and do not post stock. Certificate pending-output rows do not add
raw-material reservations again. Company, Warehouse, Item, UOM, quality and certificate filters
apply to the same source-tag scope. Quantity summary cards are suppressed for mixed UOMs.

Migration is required for the approval DocType and immutable draw evidence fields. Local tests
are not site acceptance: verify native transaction rollback, concurrent starts/revocation,
settlement/cancellation and scanner-only kiosk behavior on the isolated test site.


## Stock identity through logistics transfers

Dispatch/receipt must move the original physical stock identity, not a new uncertified quantity.
New Manifest lines snapshot Process Certificate Set, effective expiry (the earlier tag/native
Batch date), native Batch expiry, tag packing time, serial assignments, production origin and
issued certificate references. The Logistics Panel shows Certificate Set and Expiry per line.
Changing the snapshot or the source identity after selection blocks posting; remove/rescan a
Draft line or reconcile the controlled transaction instead of silently replacing its evidence.

Internal Direct Transfer, both Goods in Transit legs and Dispatch Plan lorry loading preserve
the certificate dimension on BOTH source and target Stock Entry rows. Intercompany Delivery Note
and Purchase Receipt retain the same exact certificate set, Batch and serial identity. Controlled
Material Transfers/Withdrawals and customer Delivery Notes retain certificate dimensions for
their selected physical tags. Native ERP validation, quantities and authorization still apply.
Serial-controlled transfers retain exact assigned serials; partial operations that previously
required a dedicated serial workflow remain restricted. Expiry is not reset by transportation.

Moving the same tag keeps its issued certificate records unchanged: Company/Warehouse at
issuance and original evidence remain historical facts. Logistics bin fills, main/child splits,
receipt-time repacking and physical tag replacement bind inherited proof to the new identity.
They retain original issued/valid-from/valid-until dates, approved revision, issuing actor and
evidence references; they do not certify a process again. Split-inheritance and merge policies
remain enforced. Whole-tag replacement is not treated as a partial split. Revoked ancestors
invalidate retained/inherited proof; disabling the unexpired requirement does not allow revoked
or not-yet-valid proof.

Quantity bins cannot silently mix different certificate sets or expiry dates. Existing-tag
merges/returns require compatible dates, certificate policies and matching certificate provenance.
Different certified source histories must retain separate tags/fills rather than merge into a
quantity whose certificate coverage cannot be established. Existing genealogy and quantity
ledger events retain the physical source/destination chain.

Untagged transfers cannot infer certification. If certified physical or ERP stock exists in the
selected source scope, scan/reconcile its exact tag rather than moving an ambiguous uncertified
line. Missing Inventory Dimension fields require normal owner-run migration before certified
stock can post; they must not be silently skipped.

Already submitted transfers are NOT rewritten by this change. A certified legacy Manifest lacking
a snapshot, or an outward ERP row whose certificate dimension was lost, requires controlled
reconciliation before further receipt. Do not add certificates, change old Stock Ledger rows or
create backdated certification merely to make downstream production pass. Use the actual source
proof and native ERP recovery path, retaining all original audit records.

Migration is required for the new Manifest line snapshot fields. Local dependency-double tests
do not verify live ERP dimension posting, serial/batch bundles, concurrency or scanner-only kiosk
operation. Complete the isolated-site scenarios in TEST_LOGISTICS_STOCK_IDENTITY.md.


Bulk splitting to a new main or child tag allocates certificate coverage across all intact
issued records for that source tag and certificate set. A certificate recorded for one micro-lot
does not have to cover the entire bulk split on its own. Each inherited portion retains its
original proof, dates and revision. Prior descendant allocations are deducted, including revoked
records, so revocation alone cannot make physical quantity available again. Returns to the
original compatible source retain a return-proof link that restores its allocatable coverage.
Production gates check the unallocated, valid coverage of the tag; one small valid certificate
cannot make a partly expired or revoked bulk quantity fully usable. Missing coverage still
requires evidence reconciliation and is never created simply to let the split proceed.


## Actual material quantities and Work Order yield approval

Material Run output checks use the snapshotted BOM component-to-output ratios in stock UOM.
On tracked operations, reporting output needing more than the scanned/declared material is
blocked by default. Good + Reject cannot exceed Processed quantity in the output stock UOM.
Raw material and output UOMs are not compared numerically without the BOM ratio.

An unrestricted supervisor can approve a **full Work Order Yield / Quantity Override** with a
reason. It applies to all that Work Order's operation cards and micro-runs, remains separate
from FEFO approval, and can be revoked. It permits a recorded variable-yield exception but
does not invent stock, bypass source availability, certificate/expiry checks, native ERP or
customer overproduction limits, or expand a Cycle's fixed allocation. ERP quantity limits must
still be resolved through the normal controlled planning process.

Report Progress has an optional Actual Material Used table. Each component uses its own stock
UOM. Zero/blank keeps normal BOM-based consumption; a positive amount records explicit use.
With several components, scan CFG:SELECT:n before CFG:QTY:MATERIAL:n, then scan Good/Reject
and Confirm. Lists have ten choices per page; CFG:CMD:NEXT_MATERIALS and
CFG:CMD:PREVIOUS_MATERIALS change pages in Progress and Correct Material Use.
Unused withdrawn material remains carry-forward; withdrawal is not automatically
consumption. Without an approved variable-yield exception, declared actual use must support
the reported output. With approval, a smaller available scanned quantity may support the
recorded yield exception, and the actual used amount and approval are retained in the audit.
No-tracking components cannot supply measured yield evidence; configure Source Tag Quantity
rules before expecting an automatic material-limited output check.

Settle Material Runs preserves used Draw quantities. If recorded usage is 5 bags and ERP mapped
only 3, the Draft input row is sized to the recorded 5 rather than clipping the trace to 3.
Over-BOM native posting requires the Work Order quantity approval, and ERP validates actual
stock and its own manufacturing limits. Generic Material Trace no longer silently uses only a
draft estimate when a larger tag is scanned: scan an explicit Material Quantity first. The
trace scanner accepts CFG:QTY:MATERIAL:n for ordinary input tags as well as WIP bins.

Supervisor correction before ERP posting is available through **Correct Material Use**:
select the operation, then the exact recorded draw/trace, scan Material Quantity and a reason,
then Confirm. Draw usage can be corrected only within its original scanned quantity; extra
physical material must be recorded first. A draw already adopted into an ERP Draft must have
that Draft discarded/cancelled first, then be corrected and settled again. For an ordinary
Draft trace, correction retains the original cancelled allocation, resizes the native input row
and reserves the corrected quantity on the same source tag. All corrections retain before/after
quantities, reason, actor and a stable retry identity. Submitted ERP entries require controlled
ERP cancellation/recovery; this function does not directly edit posted stock or history.

Scanner command labels (selectable in Print Command Labels):

- CFG:CMD:APPROVE_WO_YIELD — choose context, scan reason, Confirm.
- CFG:CMD:REVOKE_WO_YIELD — revoke the exact displayed approval with a reason.
- CFG:CMD:CORRECT_MATERIAL_USE — choose operation and allocation using CFG:SELECT:n, scan
  CFG:QTY:MATERIAL:n, scan reason and Confirm. Cancel exits safely; error/cancel restores focus.

Migration is required for the new Work Order approval DocType. No historical Job Card output,
Material Draw, trace or ERP posting is silently rewritten. Offline test success is not live
acceptance; verify stock posting, native ERP quantity tolerances, rollback, concurrent correction,
permissions and scanner-only kiosk behavior on the isolated test site.


### Unused BOM balance at Manufacture receipt

For fully tracked components with completed/submitted Job Cards and complete Material Draw
history, **Prepare Manufacture Receipt** uses recorded actual consumption. The confirmation
shows total used, already posted and still to post; those inputs are managed from the Material
Runs. Ordinary/untracked components remain in the editable actual-input table.

Example: BOM requirement 5 Kg, actual use 3 Kg, and Job Card-end ERP consumption already
submitted for 3 Kg. The remaining 2 Kg is unused, stays on its source tag and is excluded from
the Manufacture inputs. Do not scan or consume it merely to satisfy the BOM estimate. If the
3 Kg instead settles at Manufacture receipt, the receipt input and adopted trace are both 3 Kg.

Corrections belong in **Correct Material Use** before settlement, or controlled ERP recovery
for submitted entries. Incomplete tracking, mismatched/cancelled ERP evidence and unrelated
inputs retain normal validation. Required tags and certificates for actual consumption still
apply. No source-tag balance or submitted stock is rewritten by receipt preparation.

For an existing unsubmitted Manufacture Draft with this old residual, save the Draft and reopen
**Scan Material Tags** to refresh its inputs. The existing **Submit Materials** scanner action
also reconciles eligible actuals before native submission. Reconciliation retains existing valid
trace allocations and rejects a reduction below an allocation until it is cancelled properly.


### Printed expiry, Process Card cycles and optional finished Batch date

Certificate Process **Printed Expiry** and printed serial boundaries are separate from issued
certificate validity. Logistics resolves these captured values from the completed Run, submitted
Repack and exact certificate provenance, including inherited child tags. Dispatch/receipt snapshots
retain that evidence. The Manifest shows **Printed expiry** and **Printed serial boundaries
(source evidence)**. A boundary is not an invented list of ERPNext Serial Numbers for a split tag.
A certified No-Batch Item can therefore show its captured expiry without enabling Batch tracking.

Material Run FEFO includes captured printed expiry. Its effective stock expiry remains the earliest
of tag, native Batch and captured printed dates; certificate Valid Until is not substituted.
Within one **Process Card cycle**, printing dates must match across its Material Runs. A different
date is rejected before material use with suggestions for matching eligible tags in the same
warehouse, or guidance to report completed work and close the current cycle/batch through the
normal controls. A new Process Card cycle starts a new expiry group. A Work Order FEFO override does not permit
mixing printed dates in one Process Card cycle. FEFO/expired-stock rules and
native quantity/closure checks continue to apply; this warning does not automatically close ERP
Work Orders or create/split output Batches.

At **Prepare Manufacture Receipt**, **Use consumed material's printed expiry for Finished Batch**
is optional and defaults off. The finished Item must be Batch-controlled in ERPNext. Select/scan
a Finished Batch ID: a new Batch receives the single proven printed date; an existing Batch must
already have the same date. Existing Batch dates are never overwritten. Standard mode retains
normal Batch/shelf-life handling. Multiple consumed printed dates are rejected for automatic copy;
separate production batches and their source/output allocations first. Unused draws and BOM-only
quantities cannot provide finished expiry. The selection/evidence stays in the ERP Command audit
and is checked again when an opted-in Draft is submitted.

Scanner commands, available in Print Command Labels:

- CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY — opt in while the receipt dialog is open.
- CFG:CMD:RECEIPT_STANDARD_EXPIRY — retain ordinary expiry handling.
- CFG:CMD:RECEIPT_BATCH — scan this label, then the Finished Batch ID.
- Confirm submits the existing receipt action; Cancel exits safely.

For a Draft Manifest selected before this metadata fix, remove and rescan the affected line to
capture the date. Frozen prepared/submitted Manifest snapshots and historical ERP postings are
not silently rewritten. No re-certification is needed when intact posted evidence already exists.

### Supervisor Material Run recovery

Use **Recover Material Run**, or scan `CFG:CMD:RECOVER_MATERIAL_RUN`. Supervisor Override authority
is required for the exact source execution. Select the run using numbered choices (ten per page;
NEXT_MATERIALS/PREVIOUS_MATERIALS), or scan/enter its exact historical Material Run ID.

Select **Release unused** to return that run's unused component reservations without changing Used
Qty, production progress or ERP stock. An open, unreported run is cancelled and its hopper
reservation is returned. Cancel another open run in the execution first if it relies on this carry.

Select **Reconstruct hopper** for one untouched, already posted and fully released Rinse progress.
Scan the physical hopper, scan `CFG:QTY:MATERIAL:n` for the verified physical quantity, then scan
or enter a reason and Confirm. The quantity must exactly match the original Good Qty. The Work
Order must remain active without posted finished output or prior Packing progress. Configure the
paired Fill Hopper / Consume Hopper route first; old execution snapshots are retained. Continue
Packing through a newly released Consume Hopper execution on that same Work Order.

Reconstruction creates a linked operational fill and audit event, without replaying Rinse,
consuming raw material again, or creating ERP stock. Part-used/mixed/lost output, already occupied
hoppers and ambiguous evidence are blocked for separately reviewed reconciliation. Identical-token
retries return the recorded result; changed recovery data with the same token are rejected. Cancel
exits without recovery and scanner focus returns after errors/cancellation.

### Isolate an entire Batch from automatic FEFO / FIFO

Open the ERPNext **Batch** record. A Stock Manager, Manufacturing Manager or System Manager can
check **Exclude Batch from Automatic FEFO / FIFO**, enter **Isolation / Release Reason**, and save.
The Batch remains in stock with its original expiry, certificates and balances. All Stock Tags
and child tags linked to it are excluded from automatic Kanban rotation priority, dispatch
suggestions and matching-expiry source suggestions, across warehouses. Other Batches continue
normal FEFO/FIFO even when the isolated Batch is earlier.

An operator may still **explicitly scan a tag of the isolated Batch** for manufacture or transfer;
no temporary Work Order sequence override is needed for that deliberate selection. Normal expiry,
certificate, quality, warehouse, quantity and process-cycle expiry checks remain enforced. This
is selection isolation, not a quality hold, disabled Batch or ERP stock/valuation change.

When ready for general automatic selection again, uncheck the flag, enter a **new release reason**,
and save. Manager permission is required. Each change records the account, Batch, before/after
state and reason in Kanban Events. Source Draws retain an immutable snapshot of an explicit
isolated-Batch selection. Existing reservations/history are not rewritten.

Migration installs the Batch fields. The earlier uncommitted Item-wide exclusion draft has been
replaced; there is no whole-Item FEFO exemption in this change. Live and multi-tab acceptance remain
pending: test both automatic omission and explicit scan, multiple tags per Batch, release,
expired/held/certificate-invalid stock, a role without Manager authority and normal ERP receipt.



### Isolate one Stock Tag or a physical bin (with or without a Batch)

Keep **Batch → Exclude Batch from Automatic FEFO / FIFO** for Batch-wide issues.
For a smaller quantity, open **Kanban Logistics → FEFO / FIFO Isolation**, or scan a
Stock Tag/bin first and select **FEFO / FIFO Isolation**. The same action is available
under **CFG Kanban Handling Unit → Kanban Actions → FEFO / FIFO Isolation**.
Migration adds the read-only isolation status/reason fields to the Handling Unit.

1. Scan/read the physical Stock Tag or reusable bin.
2. If a bin is loaded, explicitly select the numbered target: the physical **Bin
   (current and future loads)**, or an individual **Stock Tag / Fill** inside it.
   The list shows Item, Batch (or No Batch), quantity and existing isolation reasons.
3. Choose **Isolate** or **Release**, enter/set a reason, and Confirm.
   Release requires a new reason. Refresh/reread the source to see the current state.

A **bin rule** stays on that physical bin, even while empty, and affects current and
future loads until explicitly released. Stock moved out is no longer affected by
that bin's rule; its own tag rule and any Batch rule still apply. A **tag/fill rule**
only excludes that stock identity, including its derived splits/replacement tags.
An unrelated new Item or another tag of the same Item is unaffected. To isolate only
part of a tag, split/move that portion into its own tag or bin first. Isolated and
non-isolated stock tags cannot be merged silently; align their local rules through
this controlled action before combining quantities. Two isolated tags can combine
subject to the normal certificate, expiry and identity requirements.

**Batch OR tag OR currently loaded bin isolation** excludes a source from automatic
production FEFO priority, dispatch FEFO/FIFO suggestions and matching printed-expiry
suggestions. Releasing one rule does not clear the others. Operators can still
explicitly scan the stock; expiry, certificates, quality, quantity, warehouse and
Process Card expiry-cohort checks remain enforced. Existing reservations/history are
not rewritten. Isolation does not move ERP stock or change certificates/expiry.
Intermediate Operation Hopper WIP and Standard/Loose WIP bins retain their separate
WIP controls; this action controls received-stock tag/container selection.

On the floor an **unrestricted Kanban Supervisor/Development Proxy with Override
permission** is required. On the Handling Unit Desk form, **Stock Manager,
Manufacturing Manager or System Manager** can use the same controlled action under
their ERP login. Each change records actor, reason, selected tag/bin, before/after
rule and observed effective rules in Kanban Events.

Scanner labels: `CFG:CMD:STOCK_ISOLATION` opens the dialog; `CFG:CMD:ISOLATE_STOCK`
and `CFG:CMD:RELEASE_STOCK` open/set its action. Scan the physical source, use
`CFG:SELECT:1`–`CFG:SELECT:10` for the exact target, scan a reason, then
`CFG:CMD:CONFIRM`. `CFG:CMD:NEXT_MATERIALS` / `CFG:CMD:PREVIOUS_MATERIALS` page longer
lists. `CFG:CMD:ISOLATION_SOURCE` arms another source; `CFG:CMD:CANCEL` exits safely.
These labels are selectable in Kanban Operator's printable command catalogue and
covered by Scanner Help. Touch uses the same controller and Read/Set controls.
An unacknowledged confirmation retains its exact payload/token while the dialog is
open. Retry that request, or Cancel and reread current isolation state before another
action. Confirmed server rejection permits corrections. Focus returns after errors,
success and Cancel. Offline checks do not establish deployed ERP or kiosk behavior.

### Intermediate Hopper visibility and recovery (including closed Work Orders)

Scan the physical Hopper in **Kanban Logistics** to see its Item, source/destination
operation, Work Order (including Completed/Closed), remaining, reserved and available
quantity. **Kanban Operational Inventory Balance** includes distinct **Operation WIP**
rows and totals. Select Inventory Control Mode = Operation WIP to isolate these rows;
filter Operation Hopper to find a particular hopper. These quantities are intermediate
process WIP; they are not additional ERP finished stock or raw-material consumption.
Recorded old fills are visible without reopening their Work Order. Material which was
never recorded as a Hopper fill still needs evidence-based Material Run reconstruction;
this display cannot infer a physical load from digital availability alone.

A supervisor can open **Recover Hopper** from the Kanban Operator toolbar without an
active Card. The printable command is `CFG:CMD:RECOVER_HOPPER`.

1. Scan the physical source Hopper. Review the Item, Work Order and remaining/reserved balance.
2. Select using touch or `CFG:SELECT:1` Transfer remaining, `CFG:SELECT:2` Confirm physically empty,
   or `CFG:SELECT:3` Discard remaining.
3. For transfer, scan a different empty Hopper in the same Company and Hopper Warehouse.
   Fills cannot be mixed. Only the full unreserved remainder is transferred.
4. Scan `CFG:QTY:MATERIAL:n`: the full remainder for transfer/discard, or **zero only after
   physically verifying empty** for Confirm Empty. Scan a reason.
5. Scan `CFG:CMD:CONFIRM` or `CFG:CMD:CANCEL`. Both restore scanner focus.

Open Material Runs/reservations must be cancelled/released through Recover Material Run
first. Reservation release does not discard physical WIP. Confirm Empty/Discard adds an
audited cleared quantity; original loads, used quantities, Progress, Job Cards and ERP
records remain intact. A transfer preserves the original fill identity and source
provenance, and changes only its current physical Hopper. ERP-posted container contents
are rejected by this WIP-only recovery action and require their ERP/container workflow.
After an uncertain response, retry the same recovery data; to change it, cancel and reload
the Hopper's current state first. Offline scanner tests do not replace kiosk acceptance.


### Carry old Hopper WIP into a new Work Order

For the two-operation Rinse → Hopper → Pack route, first create/release a **new
submitted Kanban Work Order** for the same Company, Item, BOM and Master, with
Skip WIP Transfer. Leave its Rinse Job Card untouched. The original owning Work
Order must be completed, closed or stopped, and the original tracked raw inputs
must have valid submitted ERP consumption. Cancel/release open Hopper reservations
before recovery. The full remaining Hopper quantity must fit the selected new
Rinse Job Card's remaining demand.

In Kanban Operator, open **Recover Hopper** or scan `CFG:CMD:RECOVER_HOPPER`:

1. Scan the loaded physical Hopper and review its remaining quantity.
2. Scan `CFG:SELECT:4` (**Carry into Work Order**).
3. Scan/enter the new Work Order number. Select its exact Rinse Job Card with
   `CFG:SELECT:n`; `NEXT_MATERIALS` / `PREVIOUS_MATERIALS` page long lists. Touch
   users select the same fields. No ambiguous Job Card is chosen automatically.
4. Scan `CFG:QTY:MATERIAL:n` for the full physical remainder, scan a reason, then
   `CFG:CMD:CONFIRM`. `CFG:CMD:CANCEL` returns scanner focus without changing WIP.
5. Activate the new Packing Process Card against the new order. Start Material Run,
   scan this Hopper and the certified bags, then record actual additional inputs.

The inherited quantity credits the new Rinse Job Card with an explicitly linked
**zero-duration** native time-log row and no employee labor time or new raw draw.
A fully credited Rinse Job Card is submitted through normal native quantity and
sequence checks. A partial credit leaves the remaining Rinse demand open: **3
carried units on a 5-unit order leave 2 to rinse**. Packing's material/certificate
checks remain in force. The final receipt removes only the inherited source input
estimate, keeps new actual raw use and bag use, and requires recorded consumption
of the carried Hopper quantity. It does not accept a native Packing quantity alone
as proof that the Hopper was consumed.

Original fill, Progress, Material Run, Work Order and posted raw input evidence
remain intact. Scanned Hopper/report rows show the current owning order and the
original order/carry record. Transfer to another physical Hopper and carry-in are
separate recovery actions; a physical transfer alone keeps the existing owner.
These are operational WIP quantity credits, not ERP stock/value transfers: previous
consumption and its valuation stay on the original order. New consumption stays on
the receiving order. There is no automatic redistribution of historical costs.

This path requires the matching two-operation Hopper route and complete tracked
source-input scope. Source sub-operations, source certificate gates and source
process tasks require explicit inherited-evidence reconciliation and are blocked;
they are never silently bypassed. Packing certificate gates remain supported.
An active carry-in cannot be erased with Confirm Empty/Discard; reconcile/cancel
its receiving Work Order first. Reversing original source evidence is blocked while
an uncancelled receiving Work Order depends on it. Migrate before using the new
Carry In DocType/fields. Live ERP and kiosk acceptance are still required.


### Material Run readiness checklist and flexible scan order

**Start Material Run** now keeps one ordered **Ready to confirm** checklist visible
before submission. A pending/invalid row is red and says Waiting/check. A checked
row is green and shows its quantity and physical source; color is accompanied by
text. The rows follow the released operation configuration:

1. **New output boundary**, when this operation requires one. Packing creates its
   own new boundary. The input materials' old boundaries remain source history and
   are not copied into Packing's new output field.
2. **Destination Hopper**, for Fill Hopper, showing its checked empty identity.
3. **Previous operation product / Hopper input**, for Consume Hopper, showing Item,
   the planned run quantity, physical Hopper, loaded and available quantities. This
   is intermediate WIP, not another raw-material ERP draw. The planned Hopper quantity
   comes from available WIP and the operation allocation; a material-quantity scan
   remains available for the next ordinary Stock Tag, not a hidden Hopper adjustment.
4. Each tracked material in its configured order: Item code, quantity and source tag.
   An existing carry-forward reservation remains visible without another source scan.

Follow boundary → configured Hopper → material quantity → source tag as the normal
sequence. A recognized physical source can also be scanned out of order: its Item
identifies the matching row, even while the boundary/Hopper row is still red.
Source-first scanning is supported: the source remains visible while waiting for
quantity. Several source-first scans stay in their own rows; `CFG:SELECT:n` selects
the material whose quantity you are entering. The latest source scan selects that
item for the following quantity. `CFG:CMD:NEXT_MATERIALS` and
`CFG:CMD:PREVIOUS_MATERIALS` page more than ten choices. Touch users can select the
item row, enter Material Quantity and press **Apply Quantity**, then enter the
physical code and press **Read Scan**. Both paths use the same source checks.

A quantity entered without an explicit material selection waits for the next physical
Stock Tag to identify its Item. Choosing a material explicitly binds that waiting
quantity to the chosen row. Its quantity cannot be stolen by a different item's tag.
Only one physical source per Item is supported in a Material Run. A different tag
cannot silently replace the first; cancel/rescan before confirmation, or complete
this run and start the next when the source changes.

Use `CFG:CMD:MATERIAL_RUN_BOUNDARY` (**Material Run: Scan Output Boundary Next**) to
explicitly arm the next scan as this operation's output boundary, including replacing
a mistakenly entered boundary. It is in the printable command catalogue and Scanner
Help. An unknown/unactivated printed identity can serve as a boundary only when the
operation's boundary policy allows one. A recognized but invalid material/Hopper
never becomes the output boundary after failing Item/warehouse/quantity checks.
For Packing that requires a new boundary on each run, retain **Material Run Output
Boundary = Every Material Run**. Existing executions keep their release-time settings.

Green indicates readiness for final validation, not permission for physical work.
Confirm is blocked while any required row is red or a quantity is unassigned. It
rechecks source identity, stock, FEFO and input certificates, creates the operational
reservations, and opens the run. **Start Operation** is still required when the
operation is Ready. Preview scans alone do not reserve or consume stock. A rejected
scan/error/cancel restores scanner focus; rapid scans are processed in sequence, and
Confirm waits for pending source checks. After an uncertain confirmation response,
retry the same data/token or cancel and reload the Card to reconcile its outcome.
Normal confirmed server rejection permits corrections. Offline tests do not verify
live ERP, browser layout or kiosk/scanner acceptance.


## Release Stock Tag directly from a reusable container

Use **Kanban Logistics → scan container → Release Stock Tag**, or **Manage Contents →
Release Stock Tag**. The top-level button also opens it without a preselected source.
This supports Logistics Containers, Logistics Quantity Bins and Production Output
Containers holding ERP-posted stock. It does not consume product, create ERP stock or
move stock to another warehouse.

1. Read the source container, or its already printed physical Stock Tag. When multiple
   fills exist, select the exact numbered stock option; never guess a mixed-bin Item.
2. Set **Quantity to Release**.
3. If releasing a complete existing physical tag, leave New Main Stock Tag blank to keep
   that tag. For an internal fill identified only by the container QR, or any partial
   release, read an unused preprinted **Main Stock Tag**. A complete physical tag may
   also be explicitly replaced with a new Main tag. Only unused Main tags are valid here; detachable Child tags are not replacement
   Main tags. Range registration alone does not activate stock.
4. Enter a reason, review, and **Release / Retry Original Release**. Then physically
   remove that tagged product from the container. The released tag is standalone and
   can be scanned independently into a warehouse-transfer Dispatch Manifest.

Partial release leaves the remainder attached to the original container. Full release
closes that membership episode; a container with no other contents becomes Empty. The
new tag retains Item, Batch, UOM, Company, Warehouse, packing date, certificates and expiry.
Certificate coverage/split policy is rechecked when a new tag is created. A whole existing
physical-tag release changes membership/history only, with no duplicate quantity ledger.
Reservations, held stock, pending Material Run use, open Manifest/delivery, serialized
stock and conflicting production fills must be reconciled before release. Intermediate
Hopper WIP has not become ERP stock and still uses its Work Order flow/Recover Hopper.

Scanner: `CFG:CMD:RELEASE_CONTAINER_STOCK` → source → `CFG:SELECT:n` if necessary →
`CFG:QTY:MATERIAL:n` → unused Main tag when required → reason → `CFG:CMD:CONFIRM`.
Use `CFG:CMD:REPACK_NEW_TAG` before an optional replacement tag, and existing SOURCE /
REASON arms and Next/Previous Material Choices for corrections/paging. Tab and Enter
suffixes work. Camera Source/New Tag buttons target those roles; `CFG:CMD:REPACK_CAMERA`
opens the general camera in this release dialog. `CFG:CMD:CANCEL` exits safely. Print
these commands from **Kanban Operator → Scanner Command Labels**. Touch uses the same
Read/Set, camera, choice and Confirm controls, with no destination-bin step.

An unacknowledged release retains its exact method, token, operator and payload across
Cancel/reopen/refresh. Reopen **Release Stock Tag** to retry it. An unresolved Move/Repack
must be reconciled in Move/Repack before release; neither action can overwrite or replay
the other as a different operation. Native ERP cancellation after tag conversion remains
subject to the normal produced-stock/reversal guards. Never edit membership/quantity
records manually to detach stock. Live tablet/kiosk and transaction acceptance is pending;
see `docs/TEST_CONTAINER_STOCK_RELEASE.md`.

## Move / Repack received stock between containers

The optional **Use New Tag / Clear if Blank** button starts hidden and appears for an
empty destination. It uses the same queued validation as the scanner new-tag command.
If opening this dialog reports `Cannot read properties of undefined (reading 'on')`,
deploy the hidden-button binding correction, rebuild assets, clear cache and reload
Logistics. That opening error occurs before a move is submitted; this UI correction
does not require changing bin balances or production records.

Use **Kanban Logistics → Move / Repack**, or scan `CFG:CMD:MOVE_CONTAINER_STOCK`
from the Production or Logistics panel. The operator needs **Stock Retagging** and
**Container Loading** responsibilities plus Start permission (or the corresponding
supervisor access). This works on existing posted/received stock, within the same
Company and Warehouse. Warehouse changes still use a Dispatch Manifest.

1. Read the source Stock Tag, or container A. Select the exact fill if several are
   displayed. A source tag may already be inside A; Return to Source is unnecessary.
2. Set **Quantity to Move**. Scan/read destination container B.
3. If B is loaded, select its existing compatible tag. The preview shows its combined
   total. That existing tag is reused; a new preprinted tag is disallowed here.
4. If B is empty, a whole physical tag can move unchanged. For a partial quantity,
   supply an unused preprinted Main Stock Tag in a Logistics Container. A Logistics
   Quantity Bin or Production Output Container can instead use its permanent QR,
   with the quantity held on an internal fill. An optional new Main tag is supported
   for either type of empty destination.
5. Set a reason, review the source/moved/combined quantities, then Confirm. Rescan B
   to see its current balance. Repeat for another source/portion if needed.

Item, Batch, UOM, certificate set, expiry, certificate provenance, operation and packing
date must agree before stock is combined. The move retains evidence/expiry and audit
history; partial moves respect certificate split policy and available coverage.
Blocked merges retain separate identities. Serial-controlled ERP stock needs its
exact-serial workflow. Reservations, pending Material Run usage and open logistics
transactions must first be settled/released. Total stock does not increase; this
same-warehouse action creates no ERP Stock Entry. A loaded physical receipt tag must
be unloaded/reconciled before cancelling its original ERP receipt.

For tablet operation, use **Scan Source with Camera**, **Scan Destination with Camera**
and, after selecting an empty destination, **Scan New Tag with Camera**. Each camera
result is read/validated in that named role. Set quantity and reason by touch, review,
then tap Confirm. **Scan with Camera** follows the same sequence as the hardware scanner;
`CFG:CMD:REPACK_CAMERA` opens it from Production/Logistics or inside Move / Repack. Allow
camera access when prompted. Cancelling the camera returns to the same move; it does not
cancel or submit stock. Repeated camera detections are accepted once per camera session.

A **Tag Range Registry** registers labels; it does not assign an Item/quantity or create
a reusable bin. **Destination Reusable Container** requires a saved reusable Handling
Unit with its permanent bin identity. For a new registered stock label, read an empty
reusable destination bin first, then use **Optional New Preprinted Main Tag**, its Read
button, or its camera button. A source must already hold stock. A registry-only identity
that is Used/Void/Replaced or has a missing Handling Unit link must be reviewed; it is not
silently treated as unused. Main-tag validity and final stock/certificate checks remain
mandatory. Intermediate operation Hopper WIP continues through Recover Hopper.

Move / Repack accepts a **Tab or Enter suffix** after each scanner code. Use the main
Logistics scanner to open the action, then keep scanning in the dialog's **Scanner**
field. A nonempty scan is read once, its field clears, and focus returns there after
validation. Blank Tab and Shift-Tab remain normal keyboard navigation; an extra empty
Enter suffix does not confirm the move. Source, quantity, destination, numbered choices,
new tag, reason, Confirm and Cancel all use this same scan path. Touch fields still use
their Read/Set buttons. The move requires the existing explicit Confirm command/button.

For scanner-only use: command → source → `CFG:SELECT:1`–`CFG:SELECT:10` if needed →
`CFG:QTY:MATERIAL:n` (or `+n`) → destination → numbered existing-tag choice if needed →
scan reason → `CFG:CMD:CONFIRM`. `CFG:CMD:NEXT_MATERIALS` and
`CFG:CMD:PREVIOUS_MATERIALS` page longer lists. Explicitly arm a replacement field with
`CFG:CMD:REPACK_SOURCE`, `CFG:CMD:REPACK_DESTINATION`, `CFG:CMD:REPACK_REASON`, or
`CFG:CMD:REPACK_NEW_TAG` before scanning that value. A new-tag scan is optional and
requires an empty destination. Print these selectable labels from **Kanban Operator →
Scanner Command Labels**; Scanner Help is available in both panels. Touch uses the
same controller through Read/Set buttons and numbered choices.

`CFG:CMD:CANCEL` closes the dialog safely. If confirmation loses its response, its
exact request is retained on this browser, including after Cancel/reopen/refresh.
The original operator must retry **Confirm / Retry Original Move** to reconcile it;
corrections unlock only after confirmed server rejection. HTTPS, local browser
storage and Web Locks support are required. Focus returns to the dialog scanner after
errors and to the Logistics scanner after success/cancel.

Intermediate operation Hopper WIP is separate from received stock. Use **Recover
Hopper → Transfer remaining** for that material, including closed Work Orders. Move /
Repack cannot convert intermediate WIP into ERP-posted stock.


## Finished output: station declarations before a Manufacture Draft

Enable **Declare Finished Output at Station Before Receipt** on the Production Master
and configure **Output Packing Workstation** for the physical bundling station. Use an
active **Workstation Queue Card** with Company/Station, registered main tags, an enabled
finished-Item Material Trace Policy with Required Production Output Tags and Allow ERP
Quantity Across Multiple Tags, and Production Output Containers for permanent bins.
An empty bin starts a new fill; an eligible same-WO bin can receive more compatible output.

In Kanban Operator, scan the station → **Bundle / Tag Finished Output**. Choose the exact
Work Order, set the quantity being added now and scan a main tag and/or bin. For several
source reports, review the exact compatible tranche allocation with `OUTPUT_REVIEW`
or first Confirm, then Confirm to record it. Partial amounts leave the exact remainder
available. Positive final
Job Card good output may be bundled while the operation is still running. Availability
deducts earlier receipts and active declarations; targets/rejects do not add quantity.
Declarations remain pending physical output, with no ERP stock or duplicate Job Card
progress. Logistics lookup shows the pending Item/quantity on its reserved tag/bin.

After all Job Cards finish, an unrestricted Supervisor prepares the Manufacture receipt
for the exact total of pending bundles. The tags/bins/quantities are adopted into its
Draft automatically; only native ERP submission activates stock and the final Batch.
The bundling timestamp is retained on posted tags/fills. Ordinary material, certificate,
Batch and optional printed-expiry checks remain in force. ERP unit-serial-controlled
finished Items retain the native Draft serial-staging workflow.

Scanner commands: `CFG:CMD:PACK_FINISHED_OUTPUT`, `OUTPUT_STATION`, `OUTPUT_TAG`,
`OUTPUT_BIN`, `OUTPUT_REASON`, `OUTPUT_COMBINE`, `OUTPUT_REVIEW`, `OUTPUT_PROGRESS`,
`CANCEL_OUTPUT_DECLARATION`, standard numbered choices,
Good Quantity, Next/Previous Material Choices, Confirm and Cancel. All named actions
use the `CFG:CMD:` prefix. Touch uses the same controller. An unacknowledged action is
retained across reopen/refresh for the original operator to reconcile. Cancel a wrong
bundle with a reason; a bound declaration requires Supervisor authority and its trace
and identity reservations are released together. Posted stock uses ERP reversal.

See `docs/STATION_FINISHED_OUTPUT_SETUP.md` for exact settings, operator/supervisor
sequences, recovery and current boundaries. Site/kiosk acceptance remains pending;
offline dependency-double tests are not proof of live ERP posting or physical scanning.


## Hopper available but Operation Card allocation complete

A Consume Hopper row can show **Loaded: 2 / Available: 2** while its usable run quantity
is **0**. Hopper WIP and Card allocation are separate limits. The checklist shows the
selected Card target, processed quantity and allocation remaining. Once that allocation
is complete it stays red and explains the next step: Cancel the dialog, **Close Operation
Cycle** (`CFG:CMD:CLOSE_CYCLE`), then allocate the reusable Operation Card's next cycle
against remaining Job Card demand. Complete any normal closure gates first. Do not report
the same work twice or reset the previous cycle's quantities.

The main Production Card covers the larger Work Order target, so the same Hopper may
show **2 ready** there while the smaller Operation Card allocation shows **0**. A second
Material Run within an allocation that still has quantity remaining remains supported.
Operator Complete allows early closure of a positive partial allocation; it does not
increase that allocation's upper quantity limit. No automatic expansion or stock reset
is performed. Existing scanner and touch controls follow the same checks.


## Direct Warehouse Delivery and Customer Pickup

A Customer Order Dispatch Profile can use **Direct Warehouse Delivery** or **Customer Pickup**.
Prepare the exact tagged/untagged quantities at its selling-company source Warehouse. Fully
reserved Plans become **Ready for Fulfilment**. Start/resume from the Plan or scan
`CFG:CMD:START_WAREHOUSE_DELIVERY`, then the Plan and exact Customer Site. Numbered choices resolve
multiple eligible Plans. The existing Delivery Session takes over one stock hold without a lorry,
loading Manifest or intermediate Stock Entry. Confirm allocations and create the Delivery Note;
only native submission posts delivery stock.

In the Profile, **Pickup Acknowledgement** offers **Recipient Name**, **Signature**, or
**Recipient Name and Signature**. Customer Site name/signature/photo/GPS requirements also apply.
Pickup always requires attended acknowledgement after posting, even when the general proof policy
says No Proof Required. Submit the private proof to close the Session and fulfil the Plan.

Scanner commands in the existing Session: `CONFIRM_CUSTOMER_ALLOCATION`,
`CREATE_CUSTOMER_DELIVERY_NOTE`, `CAPTURE_DELIVERY_PROOF`, `ACKNOWLEDGE_PICKUP`,
`DELIVERY_RECIPIENT` and `DELIVERY_CAMERA`, all with the `CFG:CMD:` prefix. Numbered choices select
mandatory ERP inputs; for tables use `DELIVERY_ADD_ROW`, `DELIVERY_NEXT_ROW`,
`DELIVERY_PREVIOUS_ROW`, numbered columns, scanned values and `DELIVERY_INPUTS`. Standard paging,
Confirm/Cancel and Enter/Tab suffixes apply. Tablets use the same controls plus the existing photo
and signature tools.

Before ERP creation, changing prepared quantities requires releasing all Delivery allocations,
cancelling the empty Session with a reason, and preparing the Plan again. Posted stock and
submitted proof retain the controlled cancellation/return protections. See
[the E4C setup/operator guide](USER_GUIDE_DISPATCH_E4C.md) and
[live acceptance checklist](TEST_DISPATCH_E4C_WAREHOUSE_FULFILMENT.md). Site migration, native ERP,
concurrency, private media and kiosk/device acceptance remain pending; offline checks do not prove
them. Route reconciliation/recovery remains the separate E5 package.


## Multi-day Dispatch Plans, trip reviews and overnight closing

One loaded Vehicle Delivery Dispatch Plan can cover a two-to-three-day trip. **Trip Date** is the
planned departure date. Keep that Plan active across days, complete a separate Customer Session/
Delivery Note/proof at each visit and reconcile at the actual trip end. Re-identify when the login
session expires. No automatic daily Plan closure or quantity reset occurs. An optional formal
overnight pause is separate from merely continuing a long trip.

At trip end, an operator with Plan responsibility and Logistics Reconciliation opens
**Review / Reconcile Trip** (`CFG:CMD:REVIEW_DISPATCH`) and confirms the summary. This creates a
Dispatch Review and freezes new fulfilment. Finish any required existing return/transfer movement,
then physically count and close the balanced D3 lorry reconciliation. **Finish Dispatch Review**
(`FINISH_DISPATCH_REVIEW`) selects one of: no prepared stock remaining; close trip with stock staying;
continue the same Plan overnight; returned stock; or transferred stock. Leftover decisions require
Supervisor Override and a reason.

**Close Trip - Stock Stays** releases this Plan's commitments without moving stock. **Continue Same
Plan Overnight** retains them and needs **Resume Plan** (`RESUME_DISPATCH_REVIEW`) before further
visits. Both are chosen at closing. A variance Hold (`HOLD_DISPATCH_REVIEW`) retains controls and
requires a counted disposition to resolve. New fulfilment or old Delivery Note reversal cannot
bypass a frozen/settled trip. A return/transfer needs exact submitted stock evidence, including the
completed manifest/ledger for tags; original vehicle history is retained.

All named commands use `CFG:CMD:`. Scan Plan/Review, numbered `CFG:SELECT:1`–`5` closing choice,
closed `KREC-...` count, `DISPATCH_REVIEW_MOVEMENT` then the Stock Entry when needed,
`DISPATCH_REVIEW_REASON` then reason, and Confirm. `DISPATCH_REVIEW_COUNT`,
`DISPATCH_REVIEW_CAMERA`, `DISPATCH_REVIEW_REFRESH` and Cancel are available. Touch and Enter/Tab
scanning share the same controls. A lost response retries its original details; reopen/read recorded
status before a correction.

The **Closed Lorry Stock Count** Link uses the saved review's `company`,
`vehicle_warehouse` and `opened_on` to restrict `CFG Kanban Route Reconciliation`
choices to `state = Closed` and `closed_on >= opened_on`. Choices are sorted by
`closed_on desc, name desc` and show the vehicle reference and closing timestamp.
It retains native count permissions and the operator's review scope. There is no
automatic choice or Trip-specific count: D3 still counts all stock in the lorry.
If no eligible count appears, close a current balanced count for that lorry and
**Refresh Recorded Review**. Scanned counts receive the same final evidence checks.

See [E5A setup/operator guide](USER_GUIDE_DISPATCH_E5A.md) and
[acceptance checklist](TEST_DISPATCH_E5A_RECONCILIATION.md). E5A creates no stock write-off or transfer;
guided transfer creation is available in E5B1 below. Mixed leftover dispositions and follow-on
recovery Plans remain later E5B increments.
Offline passes do not establish native ERP, concurrency, migration or kiosk/device acceptance.


## Guided dispatch leftover return / transfer — E5B1

Begin an E5A Dispatch Review, then select **Return / Transfer Leftovers** or scan
`CFG:CMD:RECOVER_DISPATCH`. A Supervisor with Override, the Plan/Reconciliation responsibilities
and both chosen-route responsibilities explicitly selects an approved same-Company Direct Transfer
route from the original lorry. Confirm its reason to create the recovery checklist. Scan each tag
or full reusable container; select each loose row, enter its exact counted Item/Batch/stock-UOM
quantity and Confirm. Untagged ERP stock has no QR: choose its numbered **Enter Count** row,
then type **Physically Counted Loose Quantity** and click **Confirm Counted Loose Quantity**.
The input updates immediately while typing, keeps focus for multi-digit/decimal values, and also
shows scanner-entered quantities. Confirm **Prepare and Reserve**, then **Post / Create ERP Movement**.
Native Stock Entry submission moves stock and updates tag/container locations. If the route creates
an ERP Draft, submit that existing document through authorized ERP review and Refresh.

If **Close Balanced Route** names an open Movement Manifest, complete that recovery until its
Manifest is **Received**, or use the authorized unused-recovery cancellation before ERP work starts.
Then recount the stock actually remaining on the lorry, evaluate and close the D3 count, and finish
its Dispatch Review. A loose count in D3 does not confirm a loose pick in the recovery Manifest.
See [the recovery troubleshooting steps](USER_GUIDE_DISPATCH_E5B1.md#open-manifest-blocks-close-balanced-route).

The scanner flow uses `RECOVERY_REASON`, `RECOVERY_SOURCE`, `RECOVERY_PREPARE`, `RECOVERY_POST`,
`RECOVERY_CANCEL`, `RECOVERY_REFRESH` and `RECOVERY_CAMERA` with the `CFG:CMD:` prefix. Use numbered
choices 1–10 and Next/Previous Material Choices, `CFG:QTY:MATERIAL:n`, Confirm/Cancel and Tab/Enter.
Mandatory ERP scalar/table inputs reuse the existing delivery-input scanner controls. Camera
buttons support tablets. Cancel closes safely; **Cancel Unused Recovery** needs a new reason and
releases reservations only before ERP work is created. Reopen/Refresh reads the saved Manifest;
an uncertain result retains the original action details for retry.

After posting, evaluate/close a fresh balanced D3 count and **Finish Dispatch Review** with its
linked Stock Entry before using recovered stock. The action moves the complete prepared remainder
to one destination and preserves certificates, expiry and original lorry/loading history. It creates
no receiving Dispatch Plan, reassignment, write-off or credit. Loose stock cannot infer certificate
identity, and serialized stock needs its exact tag. Mixed dispositions/destinations and follow-on
recovery Plans remain later scope. See [E5B1 setup guide](USER_GUIDE_DISPATCH_E5B1.md) and
[acceptance checklist](TEST_DISPATCH_E5B1_RECOVERY.md). Migration, native ERP/concurrency and real
scanner/tablet acceptance remain unverified by offline checks.


### Direct Customer Return without a Customer Site QR

Open **Kanban Logistics → Direct Customer Return**. This creates the existing
**Customer Return for QC** case; no Customer Scan Point or previous Delivery
Session is required. The Site QR intake and wrong-Delivery-Note correction remain
available through their existing actions.

1. Enable **Customer Return Workflows** in CFG Kanban Settings. Give the operator
   **Customer Return** responsibility and **Start** permission (or the existing
   unrestricted Supervisor authority). The terminal's ERP user needs Read access
   to the selected Company, Customer, Location, Items and any Address/Batch.
2. Select the **Selling Company**, **Customer** and **Inspection Custody Location**
   (an ERPNext Location). Customer Address is optional and must belong to that
   Customer. A company-specific Location must match the selected Company.
3. Enter the reason and physical returned Items/quantities in each Item's stock
   UOM. Batch, printed expiry, visible Stock Tag/reference, condition and details
   can be recorded. Customer representative acknowledgement is optional. Expiry
   is an intake observation; QC and later stock disposition govern acceptance.
4. **Review Return Details** shows Company, Customer, custody and quantities with
   their stock UOM. **Issue Temporary Return Note** records custody awaiting QC.
   **Return to Edit** changes details before submission. Print the note from the
   resulting Return Case; its QR identifies that Case, not a Customer Site.
5. Inspectors use **Receive and Start QC → Complete QC Result** with **Customer
   Return QC** authority. Accounts selects the invoice/credit decision; authorized
   Stock/QC staff records physical disposition using the existing Return Case.
   Intake creates no available ERP stock, Return Delivery Note or accounting credit.

Scanner path: `CFG:CMD:DIRECT_CUSTOMER_RETURN` opens from Logistics or Production.
`CFG:SELECT:1` through `CFG:SELECT:10` select a displayed header input; scan its
exact master code/value. `CFG:CMD:RETURN_ITEMS` selects the Items table;
`CFG:CMD:RETURN_ADD_ITEM` adds a row. Numbered choices select columns and
`CFG:QTY:MATERIAL:n` enters the current row's stock quantity. Use
`RETURN_NEXT_ITEM` / `RETURN_PREVIOUS_ITEM` to move rows, `RETURN_INPUTS` to return
to header inputs and `RETURN_REASON` to arm the reason. These action names use
`CFG:CMD:`. `CONFIRM` first reviews, then `CONFIRM` issues; `RETURN_EDIT` returns
to editing before submission. `RETURN_CAMERA` opens camera scanning. Standard
Next/Previous Material Choices page input lists; Tab and Enter suffixes work.
Print these labels from **Kanban Operator → Scanner Command Labels**.

If a response is lost, the original operator's pending payload/token remains in
this browser across closing/reopening or refreshing. **Retry Original Intake**
reuses it. `RETURN_RECONCILE` reads the recorded outcome. A “Not Recorded” status
alone does not permit correction: use `RETURN_VOID_REASON`, scan a reason, then
`RETURN_VOID_PENDING` to abandon only an unrecorded request. An already recorded
case opens instead; its intake snapshots remain immutable. `CANCEL` closes while
preserving a pending request. Submission requires HTTPS/localhost and Web Locks
(the previously confirmed supported-browser setup). Do not clear browser storage
to resolve an uncertain submission.


## Lorry stock, customer route sheets and the Logistics floor

A **Warehouse Operations** lorry card now shows current ERP stock independently of open loading
Manifests, including tagged coverage and untagged remainder. Loaded customer Plans, customer stops
and active Route Sheets remain readable after dispatch loading completes. Loaded quantities are
historical; current stock follows submitted ERP movements. Stock remaining after E5 settlement
can be visible without an active customer commitment.

Create an ordered **CFG Kanban Route Template** of existing Customer Sites. On **CFG Kanban
Dispatch Profile**, choose **Route Sequence Scope → Combined Lorry Trip** for one approved sequence
across Customer Order and Open Route Stock Plans on the same Company-specific lorry Warehouse.
**Per Dispatch Plan** is also available. Set the default template and **Customer Stop Sequence**
(Planned Order or Flexible Order). **Customer Verification at Stop** lets the Supervisor configure
mandatory Customer Site QR or permitted assigned-stop selection. Combined trips always require
route approval and apply the stricter member policies. Historical Plans retain their captured rules.

Select the customer template while operating the Dispatch Card. After E3 loading, a Supervisor
opens **Plan / Approve Route Sequence** from the lorry/Plan, explicitly assigns any ambiguous source
Plans, then drags stops or uses Move Up/Down and approves. Approved order is frozen. Drivers open
**Lorry Route Sheet**, read customer names/full addresses/sequence before arrival, select the exact
stop, scan its Site QR if required and Confirm. The existing Customer Delivery Session, allocation,
Delivery Note and proof steps continue. Multi-day trips remain active until explicit closure.
**Close Route** validates terminal visits, submitted delivery quantities, required proof and each
member Plan's remaining stock, then settles the Plans and closes the Sheet atomically. Fully
delivered routes need no E5 count of unrelated lorry stock. Existing completed E5 reviews remain
valid. A blocking document/quantity directs the Supervisor to controlled recovery; a reason and
the existing closure permissions remain required.

To stop an older Route Sheet, a Supervisor opens **Kanban Logistics → Plan / Approve Route
Sequence**, scans its Sheet number and chooses **Stop / Cancel Route** with a reason and Confirm.
Unstarted Sheets cancel immediately. Started Sheets enter **Cancellation Pending**, block further
visits and list their original Plans and outstanding Delivery Sessions. **Open Deliveries** and
**E5 Plan Reviews** open the existing controlled workflows using numbered choices. Finish/cancel
open Sessions appropriately and settle every original Plan through E5/D3, then reopen/Refresh the
Sheet and **Finish Route Cancellation** with a reason. Plans already **Reconciled / Settled** can
finalize directly. Continue Same Plan Overnight does not settle a Plan. Posted customer documents,
proof, stock movements and completed visits remain intact; newer lorry loads are not cancelled.
An active office Delivery Trip uses its own stop-cancellation workflow before historical Sheet
cleanup. See the [legacy Sheet recovery steps](USER_GUIDE_LORRY_ROUTES_AND_FLOOR.md).

For **Kanban Floor**, create an active **CFG Kanban Dashboard Profile** with **View Type → Logistics
and Delivery**, Company and optional source/lorry Warehouse. Leave Workstations empty. The read-only
board shows Upcoming Preparation, Ready to Load and assigned lorries; Stock/Sales terminal roles
and native Profile/Company/Warehouse read permissions apply.

Scanner entry commands are `CFG:CMD:VIEW_LORRY_ROUTE` and `CFG:CMD:EDIT_ROUTE_SEQUENCE` in both
Production and Logistics. Route Template/Add Stop/Assign Plan, numbered choices 1–10 with paging,
Move Up/Down, Save Draft, Approve, reason, Confirm/Cancel, Refresh/Reconcile, void-if-unrecorded and
camera controls are available through the printable command catalogue. Unknown submissions retain
the original actor, payload and event token across reopen/refresh; Not Recorded alone does not
permit corrections. Do not clear browser storage to resolve an uncertain request.

See [the setup/operator guide](USER_GUIDE_LORRY_ROUTES_AND_FLOOR.md) and
[the acceptance checklist](TEST_LORRY_ROUTES_AND_FLOOR.md). Local offline tests do not establish
native Frappe migration, stock posting, concurrency, permissions or scanner/tablet acceptance.


## Office Delivery Trip planning — Phase 1

Use **CFG Dispatch Control → Standard Routes / Templates** to configure Company, region/direction,
Delivery or Visit Only stops and their default order on a normal Desk form. Sales chooses
**Standard Delivery Route** on the Sales Order. Its saved draft/submitted lines and native Customer
PO reference appear in the route inbox; office staff explicitly assign submitted open SO quantities
to a dated **CFG Kanban Delivery Trip**.

For an ad hoc delivery, add its Customer Site as a **Delivery** stop on the Trip and refresh the
**SO Inbox for Trip Stops**. Matching submitted open SOs with **no Standard Delivery Route** are
also available, even when the Customer is absent from the reusable template. Unsaved added stops
can be selected. Company, Customer/address, exact SO row, planning balance and source permissions
remain checked. An SO explicitly routed elsewhere requires its normal route-change/release process.
The SO and reusable template are not rewritten; the ordinary template inbox stays route-specific.

The trip uses full-form tabs for stops, inline SO inbox, assignments, existing Dispatch Plan links,
and **LIFO Loading Sequence**. Last delivery stop loads first. Visit-only and non-stock Items create
no loading lines. Saved Draft/Planned quantities are planning commitments, checked against native
SO undelivered quantities and other trips, not stock reservations. Linked existing Plan allocations
show tagged/untagged source details alongside unprepared balances. Multi-day dates and optional
early vehicle assignment are supported.

Existing Dispatch Plans/E3 loading, approved Route Sheets, Delivery Sessions, proof and E5 remain
the execution authority. The trip's policy is an office instruction in this phase; it does not
replace the existing enforced customer sequence or enforce physical loading scan order. Source
execution freezes the office planning snapshot. Close/cancel needs a reason and settled/cancelled
linked Plans, preserves history and releases planning commitments without altering ERP stock.

See [office setup and use](USER_GUIDE_OFFICE_DELIVERY_TRIP.md) and
[Phase 1 acceptance](TEST_OFFICE_DELIVERY_TRIP_PHASE1.md). The Driver Route extensions below add departure, completion and refusal/old-return handling.
Live sequence approvals, customer maps/directions and Supervisor GPS visibility are described below. Offline checks do not
verify native migration, source posting, concurrency or device behaviour.


## Driver Route — departure and customer completion

Open **CFG Dispatch Control → Driver Route**, **Kanban Logistics → Driver Route**, or the saved
Delivery Trip's **Driver Route** button. The separate page shows the assigned multi-day trip,
next/current customer, instructions, SO/customer PO, product quantities, Stock Tags/Batch and
untagged sources. Native Company/source reads, assigned Employee, Customer Delivery, existing
Plan dispatch responsibility and start/complete flags apply.

The office marks the full-form Trip **Planned**, links exact Customer Order Vehicle Delivery
Plans, completes every physical quantity's E3 loading, and obtains any required existing Route
Sheet approval. **Start Route** records departure and freezes its execution snapshot; it creates
no customer Session or Delivery Note at the warehouse. Strict Trip/Sheet order and required Site
QR remain enforced. Flexible order permits an eligible alternative while preserving the current
customer/proof barrier.

At the customer choose **Complete Stop**, review prepared goods and confirm. The inline panel
uses the existing prepared Session, allocation confirmation, native DN and proof services. Routine
steps advance automatically; mandatory ERP inputs, a Draft awaiting authorized submission and
required recipient/signature/photo/GPS pause the flow. Several SO Plans retain separate native
DNs/proof records. The stop closes only after all submitted native delivery/proof feedback agrees.
Visit Only records notes and completion without ERP stock or financial documents.

**Continue / Check saved action** restores an uncertain request even after native completion.
Retries retain the original actor/payload/token across tabs and reopen. Not Recorded alone never
unlocks new details. A first explicit rejection permits correction; uncertainty followed by a
retry rejection remains locked. An authorized Supervisor may void an unrecorded request with a
reason. Scanner Confirm/Cancel/Refresh/Help, numbered inputs, ERP table row commands and tablet
camera/signature controls are available. Proof photos use the existing private S3 lifecycle.

Driver completion remains separate from E5 reconciliation. For an unfinished trip, settle/cancel
its linked Plans through existing controls, then an authorized office manager can close/cancel
with a reason, record Closed Incomplete and release the lorry without fabricating stop delivery.
Live route-order approvals now use the controlled workflow below. Customer maps/directions and Supervisor GPS visibility are described below; native-format mobile printing is described in the printing section below. Refusal/old-return collection extends this flow as described below. See [setup and operator steps](USER_GUIDE_DRIVER_ROUTE.md) and
[native execution acceptance](TEST_DRIVER_ROUTE_EXECUTION.md). Offline tests do not verify live
migration, ERP posting, concurrency or devices.


## Driver Route — accepted/refused delivery and old returns

In **Complete Stop**, review the exact prepared tag/untagged rows. Accepted defaults to Loaded;
reduce Accepted and enter condition/reason to declare Refused. Changed quantities require a
review and second confirmation before Begin Delivery. Only Accepted reaches the existing native
DN and required proof. An entirely refused Plan records the handled visit without a fictitious
DN or stock consumption. Refused stock stays company-owned and held on the lorry.

**Dispatch Profile → Sound Refused Goods** controls good order reductions: **Require Supervisor
Release** by default, or **Allow Resale After Delivery** once native delivery/proof is closed.
Existing Plans retain their captured policy. Damage/quality refusals create linked owned-stock
QC Return Cases. Enable Customer Returns, configure the Site's return-QC Inspection Location
and give drivers Customer Return responsibility. QC **Release Own Stock** plus Supervisor
release is required for resale; no customer credit or duplicate Material Receipt is permitted.
Existing E5 recovery transfers the held goods without losing their hold. QC-approved disposal
can be confirmed against an exact already submitted native Material Issue on the Return Case;
no second ERP movement is created.

**Collect Old Customer Return** at a saved stop either collects an existing unreceived Temporary
Return Note or creates one through the existing direct-customer intake. It records the saved
Company/customer, actual Items/stock-UOM quantities, reason and optional original reference,
collector, trip and lorry. It posts no receipt/credit. Warehouse QC receipt, QC result, accounting
source and physical disposition continue through existing Kanban Logistics controls. Old return
stock cannot be resold before that workflow. The stop displays all linked QC case progress and
print/open links; QC's existing open queue includes owned cases still awaiting stock disposition.

For mirrored Driver Route users, **Inspection Custody Location** (`inspection_location`)
and **Batch** (`batch_no`) use scoped Autocomplete inputs instead of native Desk
Links. Up to 100 readable names per type are suggested; type or scan an exact code
when absent. **Item** (`item_code`) uses live code/name search for both native and
mirrored Driver Route users. The selected mirrored
roles and private execution user require Read on those sources. Active shared
Locations without a Company remain eligible; another Company's or disabled
Location is rejected. Native users retain Location/Batch Link fields and native
Item access checks.
This provides no generic ERP browse or Location editing permission. Use **Review
Collected Return**, check quantities/stock UOM, then confirm once.

In **CFG Kanban Settings → Customer Return Workflows**, leave **Old Customer
Return Item Group** (`old_return_item_group`) blank for **All**. Select an existing
group such as **Products** to include that group and all its subgroups. This is
a site-wide catalogue setting for new Driver Route old-return lines, including
paired-mobile submissions. Reopen the return form after changing it. Existing
Temporary Return Notes and the separate direct-customer/QC workflows are retained.
Group restrictions are rechecked before a new intake is saved, including exact
codes typed or scanned outside the suggestions.

Click the line's Item field and type part of its code or name. After a short
typing pause, the shared Driver Route form searches all matching readable active,
non-template Items. It shows at most 25 results with code and name, exact codes
first. Refine the search if more match; this is a result-page bound, not a limit
to the first 100 Items. Selecting a suggestion stores the Item code. There is no
native Desk Link request under the limited terminal login. Normal migration adds
the optional setting; no role grants or Google/S3 environment setup are needed.

While Driver Route waits, **Driver access** shows Checking permissions, Waiting
for worker or Processing with elapsed seconds. It clears on completion and keeps
action failures separate. This is request status, not production/task progress.
Concurrent identical reads share one outstanding request; no completed result or
permission decision is cached by this change. Posting/retry identities remain
independent and retained for reconciliation. See the
[bridge guide](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md#mirrored-old-customer-return-inputs-and-waiting-status)
for scope and performance acceptance.

Read [setup, scanner and custody guidance](USER_GUIDE_DRIVER_ROUTE.md) and run
[refusal/old-return acceptance](TEST_DRIVER_ROUTE_REFUSALS_RETURNS.md) after owner-managed
migration/build. Offline tests do not verify live ERP, MariaDB locks or tablet/scanner behavior.
The original action token/payload remains mandatory for uncertain retries. A recorded decision
cannot be edited; existing Sessions and accepted-DN cancellation require supervised recovery.


## Delivery Trip — generated dispatch requests and shared no-order sales

On the normal **Route Template / Delivery Trip** form, enable **Generate Dispatch on Mark Planned**
and choose Company-matching **Customer Order Dispatch Profile** / **Shared Open Route Dispatch
Profile**, both Vehicle Delivery. Template loading copies these defaults. Add submitted SO rows
to their exact stops and optional **Extra Goods for Shared Open Route**, save Draft, then Mark
Planned. This creates one native Customer Order request per SO/stop. A shared Open Route request
is created for extra route goods, or when **Allow Sales from Existing Lorry Stock** is explicitly
selected on the Trip for eligible Visit Only Sites. That checkbox defaults off; informational
visits do not create empty stock requests. The office no longer needs to
create those Plans separately. Repeated saves reuse them; unused revisions preserve cancelled
history. Manual links remain supported with automatic mode off.

If **Generate / Refresh Dispatch** was used on a saved Draft, reload it and select **Planning
Status → Mark Planned**. The unchanged generated links/timestamp remain valid across browser
saves, and existing requests are reused. Keep the read-only generated fields intact.

At **Start Route**, the Trip's **Lorry Warehouse** fills from the verified actual loading lorry.
Older started Trips with a blank field can use **Sync Lorry Assignment** on the normal office
Delivery Trip form, after reloading, with planner/write permission. It restores the recorded
departure lorry and preserves the frozen route, pending deliveries, route-order decisions and
GPS binding. Driver status and **Current Lorry Stock** also resolve that recorded lorry. The stock print uses current ERP/tag balances;
historical loading quantities are not treated as current stock or added to the ERP balance.

The Profile's normal approval/picking/loading controls remain mandatory. LIFO lists ordered stock
last-stop-first and shared extra stock as an accessible common pool. When existing-lorry sales
are explicitly enabled without extra goods, the pool uses eligible stock already on the actual
lorry: **Ready for Fulfilment**, with no fabricated
Manifest/Stock Entry. Generation posts/reserves no stock and approves no operational Route Sheet.

An unused empty optional request already **Cancelled** does not block **Start Route**. Reload the
driver page after deployment and start against the actual loaded customer Plans. The cancelled
Plan/reference and audit are retained; it is not rebound, approved or recreated. Quantities,
reservations, Manifest/Session/activity, unresolved Exception/review or active Route Sheet still
require Supervisor recovery. Actual loading, driver authorization and approval gates remain intact.

On **Driver Route**, a no-order customer may **Sell from Lorry → Add Product / Scan Stock → Finish
Selection / Create DN**. Native prepared/unassigned tagged and untagged source checks, DN, pricing,
proof, strict sequence and required Site QR apply. Each sale has its own customer Session/DN. The
main stop shows selected/delivered products and tags. No-purchase visits complete with notes;
unfinished allocations/proof block completion. Customer-order stock, QC holds and old returns are
not free route stock. Settle the shared Plan through existing D3/E5 before office closure.

See [office setup](USER_GUIDE_OFFICE_DELIVERY_TRIP.md), [driver steps](USER_GUIDE_DRIVER_ROUTE.md)
and [native acceptance](TEST_TRIP_DISPATCH_GENERATION.md). This supersedes the earlier manual-link
and information-only Visit Only boundaries. Native migration/posting/concurrency/device acceptance
remains pending; offline checks are not live-site verification.


## Delivery Trip assistants

A Trip retains one lead **Assigned Driver** and supports several **Assistant Drivers**. Office
presets assistants on the normal Delivery Trip form before departure. The lead may also use
**Driver Route → Add Assistant Driver** before departure or during the active route, select an
Employee (or scan an Employee ID) and confirm. Assistants sign in with their own credentials and
find the same Trip in My Delivery Trips.

Members can continue its same stops, Delivery Sessions/DNs, proof, optional sales and return
collections under their own existing operator permissions and Company/source access. Membership
does not grant posting, Supervisor or QC authority. Each action records the actual Employee while
retaining the original Session creator, common stock balances, stop sequence and proof gates.
Only the lead can add assistants on Driver Route. Started office team rows and completed history
are protected; additions record actor/time/source and a separate team revision. Concurrent stale
requests refresh, and uncertain actions retain their original actor/payload/token.

See [office setup](USER_GUIDE_OFFICE_DELIVERY_TRIP.md), [driver steps](USER_GUIDE_DRIVER_ROUTE.md)
and [native acceptance](TEST_TRIP_TEAM.md). No live migration, stock posting, concurrency or tablet
acceptance is established by the offline tests.

## Change a live delivery order

After Start Route, **Driver Route → Change Stop Order** lets the lead or an assistant reorder
unfinished customers on a Flexible Order route using drag/drop, tablet arrows or the scanner.
A Planned Order Trip, native Route Sheet or participating Open Route Plan instead requires a
reasoned **Request Stop Order Change**. The current approved order continues until approval.

Review in **Kanban Supervisor Action Centre → Delivery Route Changes**. A Supervisor with
View All Responsibilities, Can Override, Can Complete and native source access chooses
**Next Customer Only** (then prior remaining order) or **Entire Proposed Order**, or rejects
with a reason. Captured Profiles must permit **Allow Controlled Supervisor Override** for the
affected customer Plans. Completed stops stay fixed; active delivery/proof blocks route edits.
The order change preserves office/LIFO/loading history and required QR/stock/DN/proof controls.

See [the driver and Supervisor steps](USER_GUIDE_DRIVER_ROUTE.md#change-a-live-delivery-order)
for setup, scanner commands, cancellation, stale-request handling and uncertain-result recovery.
Run [native route-order acceptance](TEST_DRIVER_ROUTE_SEQUENCE.md) after migration/build;
results remain **Not run**. Offline tests do not verify native site/device behavior.


## Customer location pins and driver directions

On the normal **CFG Kanban Customer Scan Point → Delivery Location Pin** form, enter Latitude
and Longitude, **Set Pin**, check the marker and Save, or keep one marker using the native map.
Clear Pin and Save removes it. Existing manager/source permissions apply. The Trip/Template
reuses its selected Customer Sites; legacy Sites may leave the optional pin empty.

Driver Route displays numbered customer pins, current status and SO/customer PO/product details.
Google Maps/Waze buttons navigate to the server's current next stop. Without a pin, the buttons
clearly use address search; no coordinate is guessed. Office corrections refresh on active Trips
without rewriting stock or execution history. Map taps never bypass route, QR, DN or proof gates.

See [pin setup and driver directions](USER_GUIDE_DRIVER_ROUTE.md#customer-pins-and-directions)
and [native acceptance](TEST_DRIVER_ROUTE_MAPS.md). Directions use universal links; explicit Trip GPS sharing and the Supervisor Live Map are available as described below. Native-site/mobile acceptance is **Not run**.


## Supervisor lorry GPS map and Kuala Lumpur defaults

Open **CFG Dispatch Control → Supervisor Live Map** (`/app/kanban-trip-monitor`) or use the saved
Delivery Trip / Supervisor Action Centre button. Identify a Kanban Supervisor with View All
Responsibilities and Customer Delivery; native Stock/Manufacturing/System Manager and Company,
Trip and lorry read permissions apply. Select a Trip to see its effective customer stop sequence,
status, products, tags, planned/loaded/delivered/remaining quantities and the last real device fix.
The active list includes multi-day Trips. Completed history is optional.

One assigned driver/assistant uses **Driver Route → started Trip → Share GPS** on the lorry's
HTTPS phone/tablet. Keep the page visible and grant location permission. Updates are scheduled
15 seconds after each sampling attempt, while the device permits them. Browser/OS background
or lock may pause them. The source has its own 12-hour Trip-only publishing permission; it does
not renew operator delivery-action inactivity or grant posting authority. Explicit operator change,
Stop, source release/replacement, revocation or Trip end prevents further updates.

Age/accuracy are always shown. Live is a fix at most 90 seconds old; poor accuracy over 100 m is
labelled Low Accuracy. Stale/paused/stopped/expired/ended positions are grey and last known.
Missing GPS creates no lorry marker. Source Start/Stop/release has audit/retry protection; only the
latest fix per Trip is retained, with no GPS trail. An Override-authorized Supervisor can release
a matching unavailable source with a reason before another assigned device starts sharing.

Empty/new maps, including the native Customer Site pin editor and existing Driver Route map,
now default to **Kuala Lumpur: 3.139, 101.6869; zoom 13**. Saved pins/selected Trips focus their
actual coordinates. Kuala Lumpur / Fit Locations controls restore the default or fit real points;
Follow Lorry is optional. Native tile provider/attribution remain configured by Frappe.

Map interactions do not approve a route exception, deliver, post stock, replace a Customer Site QR,
or satisfy proof. Google/Waze direction links retain their existing next-stop behavior.
See [driver/supervisor steps](USER_GUIDE_DRIVER_ROUTE.md#trip-gps-sharing-and-supervisor-live-map)
and [native acceptance checklist](TEST_SUPERVISOR_LIVE_MAP.md). Native GPS/map/site acceptance
remains **Not run**; offline tests do not establish live-site correctness.


## Cancel an unstarted customer stop

Every route requires Supervisor approval. On **Driver Route**, select the exact stop and choose
**Request Stop Cancellation** with a reason. Review it in **Supervisor Action Centre → Route
Change Requests**; an authorized Supervisor can also cancel directly from Driver Route. Loaded
goods require **Keep Reserved for Return** or **Release for Same-trip Sale**. No stock moves and
no SO, DN or credit is cancelled/created by this action. Existing ERP work/delivery/proof must be
resolved before cancellation. The SO stays outstanding for another Trip.

Cancelled visits leave the active route, map pins and LIFO list and remain in read-only history.
Tagged return holds reserve the actual tag; loose goods keep their Plan commitment. Recover them
through existing E5 Return / Transfer, then a fresh closed D3 count. Unused recovery cancellation
restores the hold, and overnight/Resume retains it. A Supervisor can **Unload** the exact whole
held physical tag from a mixed logistics container without unreserving its stock. Cancelling an
optional visit leaves the shared stock pool and other visits intact. Driver route completion is
separate from E5 and office Trip closure.

Scan **CFG:CMD:CANCEL_CUSTOMER_STOP**, **CFG:CMD:STOP_CANCEL_REASON**, a reason, and the existing
numbered inputs/Confirm. Supervisors use **CFG:CMD:STOP_STOCK_DISPOSITION** to choose the stock
outcome. Camera, safe Cancel, original-token retry/readback and unrecorded-request void use the
existing driver controls. Follow [the complete procedure](USER_GUIDE_DRIVER_ROUTE.md#cancel-a-customer-stop-safely)
and [native acceptance checklist](TEST_DRIVER_STOP_CANCELLATION.md). Offline checks do not verify
deployed behavior; native acceptance remains **Not run**.


## Customer Return QC monitor

Open **CFG Dispatch Control → Customer Return QC**, **Kanban Logistics → Customer Return QC**, or
its button on a saved Return Case. The dedicated normal page is `/app/kanban-return-qc`. Sign in
with Customer Return QC responsibility or an unrestricted Supervisor; native terminal user Company
and Return Case Read permissions still apply. Give the QC operator Start/Complete for inspection.

**Needs Follow-up** defaults to oldest intake first with pagination; **All Returns** and **Closed /
Cancelled** retain complete accessible history. Filter Company, Customer, inspection location,
Trip, state, workflow, dates and text. Counts cover the filtered permitted records across all pages.
Cases awaiting accounting and physical disposition stay visible until both tracks finish.

Select/scan a case to see exact Item/Batch/tag/expiry, received/accepted/rejected quantities by UOM,
QC reasons, status, age, owning team and pending next steps. Receipt remains unconfirmed until QC
acknowledges it. Company-owned refusals use their existing release/recovery/disposal and never a
new customer credit or duplicate stock receipt. Rejected/investigation work remains visible for
QC/Supervisor review.

**Open QC Inspection** rechecks identity/access and opens the existing inspector without starting
or completing QC automatically. **Open Return Case** and permitted document links continue through
existing accounting/stock controls. Start/Complete endpoints now recheck native Case and Company
Read permission before mutation. Passive refresh does not keep an unattended operator signed in.

Scanner commands: **CFG:CMD:VIEW_RETURN_QC_MONITOR**, **CFG:SELECT:1–10**, **CFG:CMD:NEXT_MATERIALS** /
**PREVIOUS_MATERIALS**, **CFG:CMD:QC_INSPECT_RETURN**, **CFG:CMD:RETURN_CASE_RECORD**, plus existing
**REFRESH/CANCEL/HELP** commands. Camera and Enter/Tab scans are supported. Print the monitor labels
from the Customer Return QC section of Scanner Command Labels. See [setup and operation](USER_GUIDE_CUSTOMER_RETURN_QC.md)
and [native acceptance](TEST_CUSTOMER_RETURN_QC_MONITOR.md); site acceptance remains **Not run**.


## Driver mobile printing, invoicing and return custody labels

Office Accounts Manager/System Manager: open **CFG Dispatch Control → Mobile Print Setup** and
create an enabled Company profile. Select ERPNext Print Formats for each document type; both
normal and direct print use these formats. Duplicate a supplied 80mm preset as a custom native
format to change the outline, then select it in setup. Operators can choose several enabled formats
of the matching DocType. Default printer settings are 80mm paper / 203 DPI / 576 printable dots;
adjust them to the actual printer specification.

On Driver Route, choose the customer stop's **Documents / Print / Invoice** button. **Normal
ERPNext Print** opens the native print view. For direct printing, set up the installed Label Bridge
printer in the companion app, approve this browser or select its legacy key, prepare and inspect the raster, explicitly
open each bridge segment and confirm the physical paper. Unknown output is never resent
automatically. A retry needs a reason. Unfinished jobs remain accessible for readback/resume or
reasoned closure. Changed sources/formats cannot silently replace prepared segments.

**Prepare Print** now combines job preparation, preview and first-part preparation after browser
approval or legacy key pairing. Review the image, then use the ready **Print … · Open Label Bridge** button. After
checking the paper, confirm that copy/part printed; the next waits for its own Print click.
For two receipt copies the panel identifies **Recipient copy** and **Office copy**. Tear off the
first before opening the second. Each Bridge payload requests one copy; long receipts may have
several parts per copy. The companion opens explicitly; no silent background path is added here.

**Label Bridge 0.4.0+ browser approval:** In **Printer Setup**, copy the displayed **ERPNext pairing
endpoint** into the companion's trusted-endpoint setting. Choose **Pair Browser**, then
**Open Label Bridge to Approve**. Compare the six-digit code on both sides and approve in the
companion. Return to ERPNext; Confirm/Refresh can check approval if visible-page polling has not
updated it. Pairing does not print anything. The non-exportable P-256 key is saved in IndexedDB
for the ERP origin/user and may be restored in the initiating ERP session after a reload. A new
ERP login/session requires fresh approval. Check the first actual print; interrupted native
approval can require pairing again. No browser password or copied app key is needed for this path.

**Forget Browser Pairing / PRINT_FORGET** removes the local private key and revokes its own server
registration. Also use **Remove approved browsers** in Label Bridge to remove the device's saved
trust: the companion does not implement automatic remote revocation. Older 0.3.0+ apps remain
available through **Use Legacy Browser Key / PRINT_PAIR_LEGACY**, followed by deliberate key entry
and **Pair Key**. The legacy key remains tab-memory-only. Neither path changes the existing
Job/segment audit, separate recipient/office copies, physical confirmation or uncertain-retry rules.

In **CFG Kanban Mobile Print Profile**, **Delivery Note copies** defaults to 2 and **Require
signature for direct DN printing** defaults to enabled. Submit the customer's proof/signature
before preparing both copies. **CFG Delivery Note 80mm** includes its recipient/time/proof/signature
footer. Custom formats can use `delivery_note_acknowledgement(doc)`; an enabled direct-signature
policy rejects formats that omit the captured images. Private images use authorized, versioned
references and transient browser downloads from S3. No stock, billing, signature or source record
is created by printing. Use the printer guide for permissions, CORS and native-PDF acceptance.

**Delivery Note tag verification:** `CFG Delivery Note 80mm` also prints each row's physical
**Stock Tag** number so the customer can match it to the goods and delivered quantity. Multi-SKU
boxes show their **Loose Tag** number on every included Item; Logistics Quantity Bins show their
permanent **Container** code. Untagged goods are labelled **Untagged**. Both normal and direct
prints, including both copies, use these details. Historical reprints do not use current stock
balances or a bin's later contents. Native DN read/print and Company checks still apply without
requiring Handling Unit browsing access. Custom DN formats can use
`delivery_note_item_tags(doc)`; see [the driver printing guide](USER_GUIDE_DRIVER_PRINTING.md)
for the Item-cell snippet. App migration updates the supplied preset and preserves custom copies.
If the changed output invalidates an unfinished print job, close that job with a reason and review
a new one through the existing controls.

Preparation shows its current stage and the preview's job number. A rendering error displays
the actual reason; a stalled preview stops after 60 seconds of browser execution. The recorded
job remains recoverable and is never automatically recreated or sent. Choose **Documents** to
use normal printing or resume/review the job; reasoned closure remains available without a preview.

Saving a Print Format without changing this document's rendered HTML/CSS no longer blocks an
existing job solely because its format version changed. The source document version must still
match, and permissions, signature policy and segment/retry checks still apply. Original review
metadata remains intact; handoff audit records the revalidated format version. Actual source or
rendered-content changes require reasoned closure and a reviewed new print; the error names the job
and the failed check.

An inactive/expired operator session closes stale print controls, clears the transient signing key
and returns Scanner Ready focus to operator sign-in. Scan the original operator's QR again, reopen
the Trip's documents and use readback for any unresolved request. Original request identity and
unfinished-job history are retained; re-signing in never automatically sends a print.

Firefox previews explicitly allow the current ERP site origin for native print styles, fonts and
letterhead images inside the sandbox, including BMP files. Scripts and unrelated external assets
remain blocked. After updating print assets, reload without cache before resuming an existing job.

The legacy **Browser key from Label Bridge** uses masked non-login inputs in Printer Setup and the preview,
with autocomplete/capitalization/spellcheck disabled. Paste, type or scan the current app key before
**Pair Key**. Unnoticed fills and replacements are rejected and cleared; key values stay outside
generic form/scanner snapshots and are cleared after attempts, Forget Key and redraw/closure.
Password-manager hints are best effort; verify the behavior with the actual saved Chrome profile.

The **Unfinished print jobs** list includes blocking jobs for the displayed documents even if
another operator, stop or Trip prepared them. **Resume / Review** is available for your own job
on the current Trip, retaining its original stop. Otherwise **Open Print Job for Office Recovery** opens the normal
**CFG Kanban Mobile Print Job** form. An authorized office user with read/write access to the
original Trip and read access to its Company/job can use **Close Unfinished Job** with a reason,
including after Trip closure or reassignment. The job retains the original operator and segment
history, records Closed By/On and an audit event, and changes no ERP document or stock. It does
not automatically print again. Choose **Documents** to refresh the list after office recovery.

**Create Invoice** uses native Delivery Note billing and naming rules, without another stock
issue or payment. Draft is the default. Office may disable it or explicitly allow Automatic
Submission for named Employees with native Create/Submit and Kanban Complete permissions.
An existing office draft is reused and is not auto-submitted. Printing never creates credit.

For old goods already collected on this Trip, **Create Return Custody Label** identifies the exact
Return Case Item row and bundle quantity, Batch and expiry. Label totals cannot exceed the
collected quantity. The QR opens live QC status in Logistics / Customer Return QC. It remains
**Pending QC — not available stock**, with no ERP stock or accounting posting.

The panel supports camera/Enter/Tab scanning. Its commands are selectable under **Scanner Command
Labels → Driver Mobile Printing** (`MOBILE_PRINT`, `PRINT_SETUP`, `PRINT_SEND`, `PRINT_OPEN`,
`PRINT_CONFIRM`, `PRINT_UNKNOWN`, `PRINT_PAIR`, `PRINT_PAIR_BROWSER`, `PRINT_PAIR_LEGACY`, `PRINT_FORGET`, `PRINT_NATIVE`,
`CREATE_DRIVER_INVOICE`, `CREATE_RETURN_LABEL`, `MOBILE_PRINT_BACK`). Standard numbered inputs,
ERP table row commands and Confirm/Cancel/Refresh retain scanner focus and pending request identity.
In pairing mode `PRINT_OPEN` opens approval and Confirm/Refresh checks its status; in print mode
`PRINT_OPEN` opens only the ready print part.

See [full printer/format setup](USER_GUIDE_DRIVER_PRINTING.md) and
[native/device acceptance](TEST_DRIVER_MOBILE_PRINTING.md). Direct rendering requires HTTPS,
Web Crypto, Web Locks and readable same-origin/private/data image assets. Complex formats may
need normal print. Device settings are saved per browser/Company; raster is transient. V2 keeps
only a non-exportable private CryptoKey in origin/user-scoped IndexedDB. The server keeps its public
key, hashed ticket/session and approval history, with no private/legacy key or print URI. Legacy
keys remain memory-only. In-memory signing authority and prepared links are invalidated on panel
departure, operator/Company/ERP-user change or forgetting; the same ERP user/session may restore
an approved browser key. No live-site or physical Bluetooth printer acceptance is claimed by offline tests.

## Route status colours, GPS choices and driver Name/ID

Driver Route and Supervisor Live Map include a customer-status legend: grey Pending, blue
Ready/Next, amber In Progress/Waiting/Refusal, green Completed, red Review Required and purple
Cancelled/Skipped. My Delivery Trips uses the same palette for Draft, Planned, In Progress,
Completed, Closed Incomplete and Cancelled respectively. State labels remain visible.

**Fit Locations** fits all points. Select a customer and use **Fit Selected Customer** to focus
only that saved pin; a missing pin leaves the button disabled. GPS refresh does not reset that
selected-customer focus. Empty maps keep the Kuala Lumpur default.

On **Route Template / Delivery Trip → Driver GPS**, select **GPS Publish Interval (seconds)**:
15/30/60/120/300. Longer intervals request location less often. Template loading copies its
settings. Office planners may save a new interval during an active Trip; the source adopts it at
its next publish or **Check Saved GPS Source**. Actual battery benefit depends on the device.

Enable **Auto-start GPS on Start Route** before departure to start on the assigned driver or
assistant device confirming Start Route. Default is off. Browser permission and foreground use
remain required; opening a Trip does not create a source. Manual Stop, one-source ownership,
uncertain-request recovery and the existing 12-hour permission remain in effect.

Driver, assistant and publisher labels use **Name (Employee ID)**. **Assigned Driver — Name and
ID** on the Trip form/list also supports older records. The Trip stock format includes this
identity; custom Trip stock formats can use `{{ trip_driver_display(doc) | e }}`. Delivery Note,
Invoice, Credit Note, Return Note and custody-label formats keep their existing content.


## Trip Handover: per-item returns and lorry leftovers

Open **CFG Kanban Delivery Trip → Trip Handover**, or the same button on **Driver Route**.
This is a normal full-page view, not a route-setup popup. It separates prepared loaded/delivered/
refused/remaining quantities from current ERP stock and old collected-return custody. Drivers and
assistants see assigned Trips; authorized reconciliation Supervisors make stock decisions.

Select a Plan, Begin Review and Confirm. Assign every remaining source quantity to an approved
same-Company route or Keep on Lorry, add a reason, approve and Confirm. Loose quantities may split;
whole physical tags and held sources stay together. Open each exact destination Manifest and use
existing scan/prepare/post controls. After all groups post, close a fresh balanced D3 count, then
Finish Review with Mixed Leftover Dispositions. Stock kept on the lorry releases the old Plan's
commitments only at settlement; continuing the same Plan overnight remains its existing action.

Old returns open existing QC Cases. Physical receipt is required before office Trip closure,
but inspection/credit/disposition may continue. Owned quality refusals retain their stock hold
and never create another receipt/credit. Unknown handover submissions retain the original payload
and event token across reopening; cancel/back does not imply failure. Only a whole unused
arrangement may be cancelled before ERP work; original loading, movements and audit remain.

Scanner: **CFG:CMD:TRIP_HANDOVER**, then Trip/Plan and numbered choices. **HANDOVER_BEGIN_REVIEW**,
**HANDOVER_ITEMS**, **HANDOVER_DESTINATION**, **HANDOVER_ADD**, **HANDOVER_CHOICES**, **HANDOVER_REASON**,
**HANDOVER_APPROVE**, **HANDOVER_MOVEMENTS**, **HANDOVER_CANCEL_DECISIONS**, **HANDOVER_RETURNS**,
**HANDOVER_COUNT**, **HANDOVER_FINISH**, **HANDOVER_CAMERA**, Confirm/Cancel and Next/Previous Materials
use the same page controls. **CFG:QTY:MATERIAL:n** enters the stock quantity. All named action
commands use **CFG:CMD:**. D3 **START_ROUTE_COUNT**, **ROUTE_COUNT_SCAN**, **ROUTE_COUNT_LOOSE**,
**ROUTE_COUNT_EVALUATE**, **ROUTE_COUNT_CLOSE** and shared numbered/table input commands make
opening, counting and closure scanner-operable. Print these from Scanner Command Labels.

See [the E5B2 guide](USER_GUIDE_DISPATCH_E5B2.md) for responsibilities, destinations, QR/tablet/scanner
steps and recovery limits. Follow-on Trips/reassignment and native/site acceptance remain pending.


## Follow-on Trip: unfinished deliveries and collected returns

Open the original **CFG Kanban Delivery Trip → Plan Follow-on Trip** / **Follow-on Trip** tab.
The setup lives on the normal DocType form. Settle all original Plans through E5 first; physically
transfer replacement-lorry stock through E5B2 before confirming it. Select only still-required
SO rows / unfinished visits, receiving lorry/card, active driver/assistants, exact whole tags or
loose Item/Batch quantities, and the complete still-unreceived customer-return Cases. Check every
return line/bundle, then scan the selected Case or its custody label. Nothing is auto-selected.

Review and Confirm creates one linked Draft Trip using existing lorry stock without another
loading Stock Entry. Mark Planned and obtain the normal route approval before Start Route.
Original deliveries/proof remain on the source; old-return Cases retain their collection facts
and QC state, with separate current custody and handover history. QC Monitor distinguishes
Original Driver Trip from Current Custody Trip. Return-only transport is also supported.

Scanner entry is `CFG:CMD:PLAN_FOLLOW_ON_TRIP`. In Operator/Logistics, select an exact Trip in
Trip Handover first. Follow-on Help lists numbered inputs, SO/visit/return/source selection, stock
quantity, preview/add/review/Create, camera and paging. Use Read Back after an unknown response;
keep the original request or reason/void only an unrecorded action before correcting it. Cancel
preserves pending details. See [full setup and scanner guide](USER_GUIDE_DISPATCH_E5B3.md).

Live E5B2/E5B3 acceptance is deferred at the owner's request until combined flow testing; offline
checks do not verify actual ERP stock posting, permission behavior, concurrency or physical custody.


## E5: recovery before departure and reliable retries

A confirmed follow-on Trip that never departed can be replaced after its Plans settle through
normal E5 recovery/counting. Use its Plan Follow-on Trip section and explicitly review the next
load/team and pending Cases. Custody transfer and closure happen together; no fake Start Route
is required. For standalone Cancel Planning / Close Planning, first physically receive outstanding
old returns. Original collection and stock/delivery history remains linked.

Dispatch reservation retries retain their original quantities. Release through the existing action
before changing quantity; prepared lorry stock cannot be reserved for another load. A source or
metadata change while waiting for a lock requires a new physical review. An expired operator
session clears prior details and prompts sign-in. Late replies after operator changes stay hidden;
unknown requests remain available to their original owner for Read Back/void. Recorded responses
that cannot clear browser storage retain their original request, avoiding a new stock/custody action.

See [one combined E5 acceptance procedure](TEST_DISPATCH_E5_COMBINED.md). Live testing remains
deferred; native transaction tests require an explicitly authorized isolated test fixture.

## Multi-SKU customer Loose Tag

A **CFG Kanban Loose Tag** identifies one box/pack for one saved Delivery Trip customer stop.
It can contain, for example, **3 cartons of SKU A and 2 cartons of SKU B**, with different
Batches on separate lines. Its QR starts with `CFG:LOOSE:`. Each line retains its exact source
Stock Tag, Item, Batch, stock UOM, quantity, certificate set and expiry. Internal line identities
keep the ordinary stock ledger and Dispatch Allocations accurate; they are not additional
physical labels to print. The original source balance decreases by the quantity physically packed.
Packing does **not** create an ERPNext Stock Entry or Delivery Note.

This is separate from the permanent **Logistics Quantity Bin** (one Item/Batch/UOM per fill),
**Logistics Container** (complete Stock Tags, possibly mixed), and **Loose Multi-Item WIP Bin**
(manufacturing WIP). Their existing rules remain in effect. A Loose Tag is one-use customer
custody, not a reusable bin or an available-stock receipt for a customer return.

### Setup and permissions

1. Prepare an office Delivery Trip and generate its Dispatch Plans. For a **Delivery** stop,
   use its exact Customer Order Plan. For a **Visit Only** stop, configure the Trip's shared
   **Open Route Stock** pool and the extra Items/quantities to load. No Sales Order is required
   for a Visit Only sale. The packing screen asks for the exact customer stop in a shared pool.
2. Submit/approve the Plan through the normal workflow. Its Profile must permit **Tagged** or
   **Mixed** stock. Pack before claiming a lorry or creating its loading Manifest.
3. Warehouse operators require **Start**, **Container Loading**, and the Plan's Dispatch
   Responsibility. The terminal user retains normal DocType, Company and Warehouse permissions.
   Loose Tag records are read/print audit documents for Stock/Sales users and managers;
   creation and changes happen only through controlled actions.
4. Drivers/assistants sign in separately, must be assigned to the Trip, and require the normal
   **Customer Delivery** and Plan responsibility permissions. Existing customer-site scanning,
   route sequence, proof, ERP required fields and Draft/auto-submit policies continue to apply.
5. Quality refusals require existing Customer Return intake permission and the Customer Site's
   **Customer Return QC / Inspection Custody Location** setup. Sound refusals follow the
   captured Profile policy: hold for Supervisor release or allow resale after delivery/proof.
6. Sources must be active, Released physical Stock Tags for stock-maintained Items in the Plan's source Warehouse, with
   free quantity. Unload a tag from its reusable container first. Use stock UOM quantities;
   whole-number UOMs cannot be fractional. ERP serial-controlled Items continue to use the
   existing exact-serial workflow and cannot be packed with this action.

### Warehouse: pack, print and load

1. In **Kanban Logistics**, identify the operator, stop other transaction scanning, and tap
   **Pack / View Loose Tag** or scan `CFG:CMD:PACK_LOOSE_TAG`.
2. Scan the `DPL-…` Plan. For a shared Open Route pool, choose the exact customer stop with a
   displayed numbered choice; Next/Previous Choices page lists longer than ten.
3. Scan the source Stock Tag. If more than one matching Plan/Sales Order row exists, choose
   its numbered row explicitly. Enter the packed quantity in stock UOM, or scan
   `CFG:QTY:MATERIAL:3`, then **Add Packed Line** / `CFG:CMD:LOOSE_TAG_ADD`.
4. Repeat for the next SKU/Batch/source. Each source appears only once in a pack; combine its
   quantity before adding. **Remove Last Draft Line** corrects an unsubmitted draft.
5. Review every source and quantity, then **Confirm**. The server checks current stock and
   Plan budgets, splits only the exact packed quantities and reserves each internal line
   through the existing Dispatch service. It refuses overlapping reservations and excessive
   quantities. If any line fails, the grouped action rolls back.
6. Select **Print Loose Tag** / `CFG:CMD:LOOSE_TAG_PRINT`. This opens the ordinary Loose Tag
   DocType; use **Print Loose Tag** and select **CFG Loose Tag** in ERPNext's Print Format
   selector. Administrators may copy/customize the preset through normal Print Format setup.
   The pack has one QR and a human-readable list of all lines and original source codes.
7. Claim the lorry and follow existing E3 physical loading, Manifest preparation and ERP
   Stock Entry submission. Scan the box QR once in loading mode to confirm all its reserved
   lines. Loading is complete only after the usual posting feedback.

**Unknown result:** cancelling/closing the dialog does not abandon an unacknowledged write.
Reopen as the same operator and use **Read Back** / `CFG:CMD:LOOSE_TAG_READBACK`, or retry the
original **Confirm**. The same event and payload are retained across reopening/refresh.
To abandon an unrecorded Create, enter a reason and **Void Pending Create** /
`CFG:CMD:LOOSE_TAG_VOID`. The server records a tombstone so a late original request cannot pack
again. If it already recorded a pack, readback returns that pack; correct it through cancellation.
Browser storage and Web Locks must be available for safe warehouse retries.

### Driver: scan one box at its customer stop

1. Start the loaded Trip normally and open the assigned stop in **Driver Route**. A Visit Only
   stop with assigned packs offers the existing optional-sale action with those packs.
2. Scan its `CFG:LOOSE:…` QR once, using the scanner field or camera. All packed lines appear
   on the same stop screen, including their original source codes. All assigned packs must
   be scanned; the wrong Trip/customer/stop, cancelled pack or processed QR is rejected.
3. For full acceptance, leave every **Accepted** quantity unchanged and **Confirm** once.
   The existing allocation and Delivery Note workflow continues. Required ERP fields, customer
   QR checks and proof still apply; a Draft DN awaits normal ERP submission.
4. For a partial refusal, reduce **Accepted** on the affected line and record its reason and
   condition on the same table. Confirm reviews the accepted/refused figures; confirm that
   review to proceed. For a shared Open Route pack sale, all assigned pack lines form this
   Session's reviewed selection; prepare any additional boxed products before departure.
5. ERPNext submission feedback consumes only accepted quantities. Refused goods stay on the
   lorry under the existing company-stock refusal hold/release and E5 recovery workflow.
   Quality refusals use the existing QC case without a duplicate stock receipt or credit.
   Complete any required delivery proof before closing the stop. Full refusal creates no DN.
6. **Collect Old Return** stays on its existing workflow and remains separate from today's pack.

Repeated box scans do not move stock. Delivery/ERP retries use the existing Session, command
and posting-feedback identities. A processed QR cannot start another delivery. Its remaining
stock can still be scanned with the box QR in existing Dispatch Recovery, receipt and lorry
stock-count screens; empty delivered lines are excluded. For another customer sale, use the
existing authorised release/recovery and physical retagging controls rather than reusing the box.

### Correct or cancel an unused box

Before vehicle claim, open **Pack / View Loose Tag**, choose **Cancel Unused Pack** or scan
`CFG:CMD:CANCEL_LOOSE_TAG`, scan the box, select `CFG:CMD:LOOSE_TAG_REASON`, scan the reason,
then **Confirm**. This releases all its native reservations and restores the exact quantities
to the original compatible source tags in the same Warehouse. The old QR becomes Cancelled;
rebuild a corrected box under a new QR. Historical records are retained. A reserved, moved,
changed or container-loaded original source must be reconciled before unpacking.

After vehicle claim/loading or delivery start, this action cannot merge stock back across
Warehouses. Cancel an unused loading arrangement through its existing controls first, or use
Supervisor customer-stop cancellation and Dispatch Recovery for goods already loaded. The
Supervisor's recorded disposition controls return versus same-trip release. For a Visit Only stop
with assigned boxes, cancel its unused packs first. Once loaded, accept/refuse the boxes through
that stop or settle its pool through E5 before cancelling the visit; cancellation cannot orphan
customer-bound pack stock. Never edit pack
lines, Handling Unit balances, allocations or ERP stock directly.

Scanner command labels are available in **Kanban Operator → Scanner Command Labels →
Logistics Loose Tag**. `LOOSE_TAG_PLAN`, `LOOSE_TAG_SOURCE`, `LOOSE_TAG_ADD`,
`LOOSE_TAG_REMOVE`, `LOOSE_TAG_CREATE`, `LOOSE_TAG_REASON`, `LOOSE_TAG_PRINT`,
`LOOSE_TAG_READBACK`, `LOOSE_TAG_VOID`, `LOOSE_TAG_CAMERA` use the `CFG:CMD:` prefix.
`CFG:SELECT:1`–`10`, Material Qty, Next/Previous Choices, `CFG:CMD:CONFIRM`,
`CFG:CMD:CANCEL` and `CFG:CMD:HELP` complete the scanner path. Tab and Enter suffixes are
supported; camera, success, rejection and cancellation restore Scanner Ready focus.

Installation requires the normal CFG-only schema migration and asset build. No historical
stock conversion or ERPNext version change is required. Offline checks are development evidence;
record live ERPNext posting, concurrency, printer and scanner/kiosk acceptance separately in
`docs/TEST_MULTI_SKU_LOOSE_TAG.md` before operational sign-off.

## “Sell from Lorry” stops after identifying the customer

A newly opened Open Route sale normally starts in **Customer Identified** with no goods yet.
Driver Route now resumes **Add Product / Scan Stock** for this state as well as **Allocating
Stock**, retaining the existing Session. This corrects the former generic “Use controlled recovery”
dead end. No Trip reset or reservation release is needed for a normal empty identified Session.

If the driver screen is blocked before the correction is deployed, open **Kanban Logistics**,
identify the same operator, select the matching row under **Customer Delivery Sessions**, then
**Add Route Stock**. Allocate each source/Item/Batch and Stock Quantity, confirm the customer
allocation, create/review/submit the existing Delivery Note, and complete required proof. Refresh
the existing Driver Route stop afterward. Frozen Loose Tag deliveries keep their pack controls.

The action now shows its Session number/state and links to existing ERP/exception records.
Genuine exceptions, existing Draft/submitted DNs, and cancelled attempts keep their native
recovery protections; no status or stock is reset. See
[the step-by-step Open Route Session recovery guide](USER_GUIDE_OPEN_ROUTE_SESSION_RECOVERY.md)
for normal resume, uncertain requests and the appropriate path for each actual state.

The printed command **Allocate Open Route Stock** (`CFG:CMD:ALLOCATE_ROUTE_STOCK`) works inside
the driver goods-selection screen; its older `ROUTE_ALLOCATE_STOCK` alias remains valid. Touch,
camera, numbered source choices, quantity and safe cancel retain the existing scanner workflow.

## Customer QR: automatic delivery/return documents and Current Customer

On **CFG Kanban Customer Scan Point → Driver Documents After Delivery / Return Collection**, four
independent default-off choices prepare **DN ×2**, create a **Draft Sales Invoice**, print the
**Draft Invoice ×2**, and print the existing **Temporary Return/Custody Note ×2**. The normal
Company Mobile Print Profile supplies native ERPNext Print Formats and invoice authorization.
Automatic customer invoicing always stays Draft and uses the existing DN mapper; no duplicate
stock issue, custom numbering prefix or invoice submission is introduced. Print-only invoice
selection requires one exact linked Draft. Old-return pickup, QC receipt and credit controls stay
on their existing workflow.

Completion/collection creates a source-linked **Stop Document Task** checklist. The driver panel
prepares the next configured step automatically. Each complete copy waits for its own **Print / Open
Label Bridge** tap, with the existing segment/paper confirmation between copies. An uncertain
outcome retains the original action/job for readback or retry. Setup failures remain visible;
print preparation alone does not confirm paper output. Another operator's unfinished job requires
its existing office recovery process. Old completed stops are not backfilled when settings change.

The completed customer remains selected; drivers can choose another allowed customer freely.
**Current Customer** at the top scrolls directly below the map. Resume documents later from the
customer's **Documents / Print / Invoice → Continue customer documents**. The optional task selector
is scanner-operable; native permissions and the original Trip/customer/source scope still apply.
Printable commands are `CFG:CMD:DRIVER_CURRENT_CUSTOMER` and `CFG:CMD:PRINT_STOP_DOCUMENTS`, alongside
existing `PRINT_OPEN` / `PRINT_CONFIRM` / `PRINT_UNKNOWN` and safe Cancel. See
[setup, permissions and recovery](USER_GUIDE_DRIVER_PRINTING.md#customer-qr-document-automation-26-november-2026)
and [live acceptance steps](TEST_CUSTOMER_STOP_DOCUMENTS.md).

## Sell from Lorry: find a Stock Tag by Product

**Add Product / Scan Stock → Product — Stock Tags or Untagged Stock** now lists eligible loaded
Stock Tags alongside prepared and unassigned untagged ERP quantities. Previously the Item lookup
searched only untagged quantities; tagged goods needed their physical QR scan. Every numbered tag
choice shows its exact visible code, Batch and available stock UOM quantity. Selecting a tag is an
explicit source choice, not an automatic FEFO/FIFO recommendation. Different unassigned tags have
distinct identities; they are not merged into one untagged balance.

A tag keeps its own Batch. Untagged stock still needs an exact Batch when required; serialized
Items can only use eligible complete tagged units. Reserved, wrong-lorry/Company, expired or
otherwise invalid sources cannot be allocated. For a tag inside a reusable container, the screen
explains that its physical container must be scanned: Quantity Bin partial delivery and mixed
Logistics Container full-content rules remain unchanged. Eligibility is checked again when the
allocation is confirmed; repeated/uncertain requests retain the existing native reservation and
Delivery Note recovery controls.

If the Batch input is armed after Item selection, scan `CFG:CMD:ROUTE_SOURCE` to return to
physical-source scanning before scanning a reusable container.

## Consolidated Customer Orders on an Office Delivery Trip

For a new Trip, select **Generate Dispatch on Mark Planned → Consolidated Customer Orders** before
generating dispatch work. This optional checkbox defaults off. It creates one Customer Order
Dispatch Plan and one normal loading Manifest for the Trip's customer demand. The linked Plan
covers **All Customer Stops**. Existing Trips and confirmed carry-in history keep their original mode.

Each picking row retains its Customer, Site, exact Sales Order row and stock UOM quantity. Select
that customer line before reserving tagged or untagged stock. **Pack Loose Tag** asks for its exact
customer stop; one box QR still carries multiple SKU/Batch lines for that customer. LIFO loading
instructions retain the delivery sequence. Optional Open Route stock keeps its existing shared pool.

At delivery, the existing stop screen opens only that customer's sources and creates its own
Delivery Note and proof. Refusals remain on that customer's outcome. Completing one stop cannot
release another customer's goods. When several orders share a stop, their currency/conversion,
Price List and Project must match; line prices and UOM conversions retain their exact order values.
Normal Company, document, responsibility, driver/team, Site QR and sequence permissions remain.

An unused pack can be undone. Supervisor stop cancellation releases only its unused demand or
places its loaded stock into the selected return hold/same-trip release workflow. A shared unused
lorry claim may require fresh physical loading confirmation. Posted loading history is retained.
The consolidated Plan has one E5 review covering all customer sources; held/cancelled/refused
quantities must be reconciled through the existing controls.

Scanner entry uses the existing `CFG:CMD:START_PREPARED_DELIVERY`, exact numbered customer scope,
Site scan and `CFG:CMD:CONFIRM`. Camera, paging and safe Cancel remain available. Unknown outcomes
retain their original request. See [setup, warehouse, driver and recovery steps](USER_GUIDE_OFFICE_DELIVERY_TRIP.md#consolidated-customer-orders--27-november-2026)
and [site acceptance](TEST_CONSOLIDATED_CUSTOMER_ORDERS.md). Schema migration and an asset build are
required; native-site acceptance is pending.


## Route closure and one shared E5 lorry count

For completed deliveries use **Lorry Route Sheet → Close Route → reason → Confirm**. The existing
posted documents and proof must pass server checks; another Plan's stock on the lorry is unchanged.
For a standalone **Open Route Stock** Plan already returned, **Kanban Logistics → Close Plan**
accepts its exact Received Movement Manifest and submitted transfer/ledger evidence, including a
return posted before its Review opened. Ambiguous returns require an explicit selection; unsupported
loose ownership stays in E5. No closure action posts stock or invents a customer delivery.

Stock loaded loose and later tagged with **Tag Existing ERP Stock** is traced through its immutable
Stock Adoption, activation ledger and submitted return. A whole unchanged tag can settle its
original loose allocation when ownership is unique. Loading history stays unchanged; the closure
audit links the tag to each original source. Competing loose stock or incomplete/changed identity
evidence requires E5. Use the existing received Manifest rather than tagging or moving stock again.

For audited leftovers use **Kanban Trip Handover → Next Guided Step**:
**open all Reviews → complete all returns/transfers → count this Company/lorry once → reuse the
same current count to settle each Plan → close Route / office Trip**. A Review opened after the
count or any later stock change requires a fresh count. Each native E5 validation remains intact.
Old customer-return pickups and QC receiving remain separate.

See [the operator steps and permissions](USER_GUIDE_LORRY_ROUTES_AND_FLOOR.md#8-close-route-using-posted-documents)
and [verification / live acceptance](TEST_DISPATCH_DOCUMENT_CLOSURE.md). Migrate adds the Review
settlement-basis and document-evidence fields; build the app assets and clear cache through the
owner's normal deployment workflow. No records or stock are automatically closed by migration.

## Driver field workflow and customer product checks — 27 November 2026

A Stock Manager, Sales Manager or System Manager edits the normal **CFG Kanban Customer Scan
Point** form. Enable **Require Product Check Before Delivery** for customers who require a drop
check. It defaults off and is captured when a **new Delivery Session** starts. Changing the site
later does not rewrite an active or historical Session's policy.

On **Driver Route → Complete Stop**, review accepted/refused quantities as usual. Before allocation
confirmation, the required product checklist lists every accepted Item/Batch, quantity, stock UOM
and assigned tag/container. Scan each Stock Tag; its saved check turns that exact row green. A
loaded Quantity Bin or complete mixed container can confirm its allocated contents. If a mixed
container includes goods outside this delivery, scan its individual assigned tags. A multi-SKU
**Loose Tag** already scanned at this stop covers its accepted lines without a second box scan.
For untagged goods, select the numbered Item/Batch, enter the **exact physically checked quantity
in stock UOM**, then Confirm. Counts are not prefilled. Wrong-stop tags and mismatched quantities
are rejected. Checks acknowledge identity/quantity only; normal ERP stock, expiry, reservation,
Company, customer, driver/team, document and proof controls still decide delivery.

The driver needs existing **Customer Delivery** responsibility and **Start** authority to record
checks. Allocation confirmation and DN creation retain **Complete** authority and native ERP
permissions. The server enforces the check on both the normal allocation/DN path and manual
submission of a linked ERPNext Draft DN. Ordinary non-Kanban Delivery Notes and correction returns
retain their existing workflows. No scan itself reserves, consumes, transfers or delivers stock.
Released allocation history stays in the audit; replacement allocations require fresh checks.

Use `CFG:CMD:VERIFY_DELIVERY_GOODS` from Driver Route or an open Customer Delivery Session in
Logistics. Untagged scanner sequence: `CFG:SELECT:1` through `CFG:SELECT:10`,
`CFG:QTY:MATERIAL:<count>`, then `CFG:CMD:CONFIRM`. Next/Previous Material Choices pages the Item
list. Scan with Camera uses the same identity validation. Cancel closes safely and returns scanner
focus. On an uncertain driver response, Retry retains the original request; Refresh/readback
reconciles it. Do not create a new delivery to work around a pending outcome.

The **Driver Route / Logistics** sliding switch identifies the current panel and remembers the
Trip per ERP user/operator in this browser tab. Commands `CFG:CMD:DRIVER_ROUTE` and
`CFG:CMD:LOGISTICS_PANEL` provide scanner access. Switching does not change the logged-in operator.
Finish or cancel an active dialog first; existing unresolved action records remain available for
recovery. Material Genealogy Explorer now has **Back to Logistics**, also available with
`CFG:CMD:LOGISTICS_PANEL`.

Manifest rows show a saved scan badge: green means this exact tag was registered or physically
confirmed for loading; receiving requires its separate receipt scan. Untagged loading becomes
green only after its physical quantity is confirmed. Scanning another tag or receiving a toast
alone does not confirm a row. Green scanning is not ERP posting confirmation.

For collected old goods, select their **customer stop → Create Return Custody Label**. The Item
selector and stock-UOM quantity appear below the information notice; a sole eligible Item is
selected automatically. Multiple Items require explicit selection. Already-labelled quantities
are deducted, and existing labels can be reprinted from Documents. Only collected old customer
returns **Awaiting QC Receipt** are eligible. Company-owned refusals, uncollected notes, other
stops and QC-received goods do not become new custody labels. The label remains **Pending QC —
not available stock** and creates neither stock nor credit.

Trip Handover highlights **green = Reconciled/settled**, **amber = still needs settlement**,
**red = Exception/recovery**, and **grey = Cancelled/history retained**. A Completed Review or
completed customer delivery alone does not mean its Plan is settled. Continue with **Next Guided
Step** for remaining work.

On the normal Delivery Trip form, secondary actions are grouped under **Trip Tools**. Production
uses **Operator Tools** for session/camera/help/recovery actions. Existing action names and scanner
commands remain. The scoped toolbar wraps and its dropdown stays inside the viewport; ordinary
ERPNext forms are not restyled.

Deployment requires the normal CFG schema migration, asset build and cache clear. It adds the
site/Session policy and read-only allocation check evidence; migration does not check old goods or
change stock. See [offline results and native acceptance](TEST_DRIVER_FIELD_WORKFLOW.md). Native
ERPNext, physical scanner/camera and real tablet layout acceptance remain pending.

## Compact field headers, readable Tools and Handover Plan colours — 27 November 2026

The Driver Route / Logistics switch now sits beside the native page title. It is approximately
210 × 34 CSS pixels on a full-width screen and 160 × 32 on narrow phones; it no longer adds a row
above the scanner. Active-panel labels, remembered Trip and scanner navigation commands remain.
On very narrow screens the native title can truncate to keep both switch buttons accessible.

CFG styles and shared navigation load through **cfg_kanban.bundle.css** and
**cfg_kanban_field_ui.bundle.js**. Frappe's asset build assigns content-hashed URLs, so new versions
do not reuse the old raw CSS/helper URLs. Logistics waits for the current helper before mounting its
switch; Driver Route explicitly loads both bundles, and Trip Handover uses the same helper. This
avoids mixing a newer Page with the older DOM-parent helper that throws `createDocumentFragment`.
After updating, run the normal CFG asset build and cache clear/restart, then reload Desk. The raw
CSS/JS remain build inputs. No schema or stock-data change is required for this loading correction.

The stylesheet source entry is **cfg_kanban.bundle.scss**. It inlines the existing CSS before
Frappe's PostCSS stage; its published bundle name remains **cfg_kanban.bundle.css**. If updating
from `062ff1e`, pull the corrected entry before retrying a build that reports a temporary-path
`kanban_operator.css` error. This fix requires no dependency or Frappe/ERPNext update. Finish the
asset build successfully before cache clearing/restarting; the Browserslist warning is separate
from that missing-file error.

Incognito uses a separate temporary browser session; operator identification and remembered Trip
data do not carry over from the normal window. Its site data is removed when that private session
ends ([Chrome Help](https://support.google.com/chrome/answer/95464)). The field pages must still open
and the switch must render in either mode. If a private or another PC's session shows the
`mountSwitch`/`prependTo` error, verify the deployed bundle build and reload that Desk session;
repeated refreshes alone do not repair a mixed asset deployment. Incognito is not required for
normal operation.

Trip Tools and Operator Tools now use the native Frappe `.custom-actions` toolbar layout. Their
header is above the sticky scanner/identity fields, while native modal backdrops remain above the
header. Dropdowns retain their viewport edge correction. This is scoped to the existing Trip and
Production pages; other ERPNext forms retain their native layout.

**Trip Handover** shows status colours on both its Plan summaries and the numbered Plan selection
buttons. Its legend is **green: settled/Reconciled; amber: settlement pending; red: recovery;
grey: Cancelled/history**. Loaded goods or a Completed Review alone do not mean settled. Text
labels accompany the colours; selection numbers, actions, permissions and stock posting rules
are unchanged. The page explicitly loads its status helper and its own colour stylesheet.

## Auto print a newly created return custody label — 27 November 2026

On the normal **CFG Kanban Customer Scan Point** form, under **Driver Documents After Delivery /
Return Collection**, enable **Auto Print Custody Label After Creation**. It defaults off. Existing
Stock/Sales/System Managers who can edit the Scan Point manage this option. In the Company's
**CFG Kanban Mobile Print Profile**, select the **Custody Label Print Format** and configure the
actual device's printer dimensions/pairing as usual.

Creating a custody label at that customer's stop then prepares **one copy of that new label**
using the configured native Print Format. With an approved/paired Label Bridge and a browser
that permits the app launch, CFG attempts its first handoff automatically. If browser user-gesture
permission has expired or an explicit permission rejection occurs, tap the ready Print button.
If unpaired, the job is still prepared; pair the device and tap Print. Long labels retain the
normal part-by-part confirmation workflow. Check the paper and confirm it; opening the companion
is not a printer acknowledgement.

This option applies to creation, not to reprints or resumed jobs. An uncertain preparation/segment
request keeps its original identity; read back or retry that request and review its existing job.
Recovery does not automatically resend paper. Already-open jobs and another operator's jobs retain
the existing resume/reasoned office recovery checks. Creation and print preparation use separate
controlled requests, so an unavailable format or printer does not invent stock or credit or erase
the created custody label. Return/QC eligibility, exact claimed quantities, native print authority,
operator permissions and source-document checks remain.

Migrate the new default-off Scan Point field, build CFG assets, clear cache and hard-refresh the
browser after deploying. This development is verified offline; native-site/device checks remain
in [the field-workflow acceptance record](TEST_DRIVER_FIELD_WORKFLOW.md).


## Mock Draft Trip route planner — 28 November 2026

The normal **CFG Kanban Delivery Trip** form has an optional **Mock Route Planner** tab. Configure
**CFG Kanban Route Planner Settings** for the Company, verify depot/customer entrance pins, and
enter per-visit service/receiving windows and per-SO-row packed grams per Stock UOM. Enable the
Trip pilot and confirm physical load/site fit, then save the Draft before requesting a proposal.
Both company and Trip enablement default off. Ordinary manual planning remains available.

This first package uses a clearly labelled fixture: Flexible Order reverses its visits, Planned
Order is preserved, and legs use simulated ten-minute durations. It makes no Google request and
claims no road or savings estimate. It supports one assigned empty lorry, one day and confirmed
customer stock orders before dispatch generation; shared stock, Visit Only and follow-on or
already-committed Trips keep their existing workflows.

Review the original/proposed order inline. An authorised native office editor must enter a
reason and explicitly accept. The server repeats permission, source SO balance, input fingerprint
and dispatch-stage checks, preserves exact stop/SO Item identities and quantities, and uses normal
Trip validation to rebuild LIFO. Run and Event history retain the decision. Duplicate requests
and acceptance retries reuse their original identity; changed inputs require a new proposal.
The planner creates no reservations, Manifest, Stock Entry, Delivery Note or stock movement.
**Mark Planned** and the existing dispatch actions continue to own preparation and execution.

See [Mock Route Planner setup, permissions and recovery](USER_GUIDE_MOCK_ROUTE_PLANNER.md) and
[offline tests / native acceptance](TEST_MOCK_ROUTE_PLANNER.md). Owner migration and CFG asset
build are required; no Google credential or dependency/version update is needed for the mock.
Native database, worker, browser and end-to-end execution acceptance remains pending.

## Google Route Optimization adapter and connection check — 29 November 2026

The optional Google backend now has a bounded request/response adapter and an administrator-only
queued **VALIDATE_ONLY** check. It now launches a separate Python venv/helper process, with
pinned modern SDK packages, isolated imports, restricted environment, bounded pipes/deadlines and
required IMDSv2 token-authenticated metadata. Shared Bench/Frappe/ERPNext dependencies stay unchanged.
It uses the approved federation file outside Git, sends two illustrative dated visits, reads no
customer/order/stock records, and retains only diagnostic metadata. The earlier owner-reported
worker pass used the old SDK. The owner subsequently reported a successful isolated worker
check on deployed **1172733**, with helper SDK **2.63.1**, Bench SDK **1.29.0** and
`imdsv2_verified: True`; see the acceptance record below. Broader native checks remain open.

After owner deployment, use [the Google connection setup guide](USER_GUIDE_GOOGLE_ROUTE_CONNECTION.md)
to create the separate runtime with directories 755 and pyvenv.cfg 644, set
`cfg_google_route_python`, run the no-network `inspect_runtime()`
check, then queue one fresh validation and read its original result. Results identify the helper
SDK/path/PID separately from the Bench SDK/worker PID and report `imdsv2_verified`. Only System
Manager or CFG Kanban System Maintenance can use their own checks. Duplicate retained IDs replay;
revoked authority or changed/disabled configuration prevents a pending network call. The adapter
has fixed endpoints, a nonzero distance objective, bounded requests, strict response mapping and
safe errors. No global ADC setting or Frappe/ERPNext version is changed.

**Live Google Trip acceptance remains disabled pending the owner's agreement/retention/map-use
review.** The normal Trip form still offers Mock only. This package adds no Google route content
to planning history or Leaflet and makes no ERP posting. Paid live Trip requests, approved
proposal retention/attribution, provider selection and live guarded acceptance remain later work.
See [offline results and native checks](TEST_GOOGLE_ROUTE_CONNECTION.md). No new schema or stock
backfill is required. Install Google requirements only with the separate runtime's Python; never
upgrade the shared Bench SDK. Missing/broken runtimes fail without shared-SDK fallback.


## Company/country route planner setup — 29 November 2026

Use the normal **CFG Kanban Route Planner Settings** form for each Company. Choose its Operating
Country and IANA Planning Timezone independently of Google Billing Country and Agreement Type.
Departure/return/receiving windows and proposal comparisons use that timezone; old Malaysia
setups/history keep their original clock. New foreign-country setup needs an explicit timezone;
invalid or ambiguous DST times block. Changing timezone stales an unused proposal, while accepted
history retains its captured timezone. The existing single-day, one-lorry pilot limits remain.

Optional named Google connections are configured on the server with an explicit Company allowlist.
Companies may share an approved project/runtime or use separate projects/configs. Only matching
Company billing/agreement settings can use an alias, and native Company/settings permissions plus
administrator check roles remain mandatory. No secrets are entered on the form. Scoped runtime
inspection and queued validation use `company=`; existing unscoped administrative checks still
work. Selecting a country or agreement never enables a Google Trip provider or live acceptance.

See [Company setup and test steps](USER_GUIDE_COMPANY_ROUTE_PLANNING.md),
[content/retention review](GOOGLE_ROUTE_CONTENT_REVIEW_2026-11-29.md) and
[offline results/native checks](TEST_COMPANY_ROUTE_PLANNING.md). Normal migration/build/cache/restart
adds optional fields and new labels. No stock backfill or shared dependency upgrade is required.
Native multi-Company/country verification remains pending; the earlier 1172733 unscoped pass does
not accept this package.

## Google Trip preview and comparison — 30 November 2026

From a saved unused Draft office Delivery Trip, open **Mock Route Planner → Google Preview /
Comparison**. The separate Desk page compares saved stops with Google-proposed stops and estimated
service/return times. An administrator must enable the Company/site preview after recording the
reviewed transient handling and actual public application notices. Each explicitly confirmed
request may be billed; the Company cap defaults to three attempts per Trip.

Results arrive once in the requesting user's open page. Provider output is not saved in the
Trip, Mock history, request audit, RQ result, browser storage or Leaflet maps. Refreshing, hiding,
printing, leaving or five-minute expiry clears it. **CFG Kanban Google Preview** retains our
request metadata and fixed outcomes only. Retry the original request identity after an ambiguous
enqueue; a lost published result needs an explicit new paid request. A stuck request can be
marked interrupted after two minutes, retaining its audit and conservative attempt count.

The simple transient preview has no Apply action; exact SO assignments, LIFO, dispatch and stock remain
unchanged. Separately reviewed saved road snapshots can use the default-off Apply extension described below. The existing Google connection check stays VALIDATE_ONLY. A passing Company probe is
separate from native preview acceptance. See [setup and recovery](USER_GUIDE_GOOGLE_TRIP_PREVIEW.md)
and [test results/native checklist](TEST_GOOGLE_TRIP_PREVIEW.md). Live Trip acceptance remains disabled.

If setup is incomplete, **Company Planner Settings** opens the exact settings record. The Google
page lists each missing field and shows the saved request cap while blocked, or **Not configured**
for an absent/invalid cap. A configured limit of 3 is not zero quota. Complete the actual notice
URLs and review reference, then enable the reviewed Company preview through the normal form.
The Mock fixture notice remains on the Mock planner; relevant Planned Order warnings still apply.


## Detailed Google road planning and existing S3 storage — 30 November 2026

Open a saved Delivery Trip through **Trip Tools → Google Road Planner** or the renamed
**Route Planning** tab. Separately reviewed road mode adds calculated road polylines on Google
Maps, per-leg distances/times, traffic availability/infeasibility warnings, Company-currency
vehicle/crew operating rates and a clearly manual toll allowance. **Optimize Driver-only Route**, **Optimize Assisted Route** and their saved-office-order checks are separate explicit paid requests under the existing cap.
A map displays the returned geometry without another Directions solve; status refresh preserves
the existing map. Human changes use the normal Draft Trip/settings forms before recalculation.

Optional reviewed storage reuses **Private Media Storage** bucket/region/encryption/workload
identity, under a separate `route-planning/` prefix. Compressed JSON stays in S3; ERP stores only
controlled metadata and exact source permission references. **Open Saved Road Snapshot** checks
current access and approved expiry, then downloads directly from S3. Snapshot estimates remain
historical. The hourly job deletes only expired route-key versions; it does not change evidence
retention. Real agreement scope, copies/backups, IAM/KMS/versioning/CORS and native acceptance
remain required. Google Apply, driver route-token navigation, continuous traffic ETA refresh and
truck-specific restriction validation are not enabled by this package.

See [complete setup and office/storage workflow](USER_GUIDE_GOOGLE_ROAD_PLANNER.md) and
[test results and native checklist](TEST_GOOGLE_ROAD_PLANNER.md).

Service-time planning distinguishes **Standard Service Duration** from **Optional Assisted Service
Time** at the Customer Scan Point and Trip stop. Receiving opens/closes remain separate. Only
customers with an assisted duration get a time change; a blank value uses standard time. The
assisted cost adds the confirmed total assistant hourly rate across the entire trip. Compare
minutes saved and added route cost before authorizing staffing; the scenario does not add drivers
or alter current orders. A short window may block driver-only while assisted remains feasible.


## Apply Google Proposal and driver road legs — 1 December 2026

After a separate completed operational review, an administrator can enable **Apply Google Proposal**
and **Assigned Driver Google Road View** for a Company, plus the independent site Apply switch.
Both are off by default. Use a fresh saved road proposal for an unused Draft Trip;
**Review / Apply Google Proposal** requires a reason, rechecks current SOs/stock/pins/settings,
and atomically saves customer order, child indexes, LIFO and an immutable application receipt.
An assisted scenario requires confirmation that staffing is arranged. It creates no stock document.

The assigned driver/assistant or authorized Supervisor can open **Approved Google Road Route**,
inspect the exact saved Google polylines and per-leg distances/driving times, fit a current or selected
customer leg and see current delivery status/real lorry GPS. Routine refresh retains the map;
access/identity loss, hiding, expiry or changed planning inputs clears the geometry. Opening the
approved S3 snapshot makes no new optimization request. Ordinary Trip maps remain unchanged.
Google Maps navigation may choose another path; Waze is suppressed on applied Google Trips.
This release does not supply exact-path turn-by-turn navigation or continuous traffic ETA updates.

See [setup, permissions, office and driver steps](USER_GUIDE_GOOGLE_APPLY_AND_DRIVER_ROAD.md) and
[native acceptance checklist](TEST_GOOGLE_APPLY_AND_DRIVER_ROAD.md). Migration adds fields and
controlled audit records; it does not enable Apply. Offline tests do not verify live ERPNext behavior.

Mark Planned preserves existing Google/Mock approval facts and planner-input locks. The server
compares equivalent browser/database number, time and checkbox representations by value, so a
status-only save does not treat `10.0` versus `10`, or `8:00:00` versus `08:00:00`, as a planner edit.
Real duration, receiving-window, weight or checkbox changes still require an editable Draft before
dispatch. After deploying this comparison correction, reload the Trip and retry Mark Planned;
existing applied approval references and snapshot fingerprints remain unchanged. See
[the correction and native retest](TEST_GOOGLE_APPLY_AND_DRIVER_ROAD.md).

Approved Google road maps use versioned value-based fingerprints so equivalent database/browser
formats of planner numbers, times and optional empty fields do not invalidate an unchanged route
after Mark Planned. Existing approvals retain their recorded hash; strict compatibility requires
an exact match under equivalent native field representations. Genuine input changes still block
the old geometry. After deploying this correction, reload the same Trip and reopen its approved
map; do not reset the RGA, edit its hash or recalculate solely to bypass a format mismatch. Policy,
permissions, snapshot expiry and actual stop sequence are still checked. See the approved-road-map
retest in [the acceptance record](TEST_GOOGLE_APPLY_AND_DRIVER_ROAD.md).


Selecting automatic dispatch or Customer/Open Route Dispatch Profiles after Google Apply does not
by itself invalidate the approved road map. New approvals compare road/load inputs separately from
dispatch workflow settings. For existing approvals, CFG must prove the original full fingerprint
using the Trip's post-Apply change history; it reconstructs only dispatch-workflow fields on a
read-only copy. Real changes to customers, quantities, extra route goods, warehouses, dates, driver,
receiving windows, service durations or customer pins still block the old geometry. Permission,
Company, active-sequence, policy and snapshot-expiry checks remain required. No approval or
snapshot is rewritten, and reopening creates no stock movement or new Google calculation. See
[the dispatch-setup correction and live retest](TEST_GOOGLE_APPLY_AND_DRIVER_ROAD.md).

## Stock Tag reconciliation after external ERP transactions — 1 December 2026

**ERP balance correction, 14 December 2026:** For unbatched, non-serial Items
without legacy Batch/bundle history, the ERP comparison uses the latest active
`Stock Ledger Entry.qty_after_transaction` at the current site date/time. A raw
sum of `actual_qty` can differ after absolute Stock Reconciliation resets.
Cancelled/future rows are excluded. Exact Batch/bundle and Process Certificate
Set quantities remain separate; unexplained live certificate totals block the
action for history review instead of assigning a global reset to one certificate.
Real negative balances are not converted to zero.

For the reported `NB1,5KG` case, native ERP balance 0 and Tagged 600 mean **ERP 0,
Tagged 600, Excess 600, Untagged ERP 0**. After deployment, open the existing
unapplied reconciliation and choose **Load Kanban Tags (No Scan)** again to replace
the saved `balance_json` comparison. Loading resets entered counts/selections;
record them first, then re-enter the physically verified quantities. Zero is
valid for a same-warehouse correction if all remaining tags fit current ERP
stock. Save → Review → Apply changes only selected Kanban tags/ledger/audit, with
no new ERP stock movement. Applied history remains immutable. See [recovery and
scope limits](USER_GUIDE_STOCK_TAG_RECONCILIATION.md#erp-closing-balance-correction--14-december-2026)
and [pending live checks](TEST_STOCK_TAG_RECONCILIATION.md#erp-closing-balance-regression--14-december-2026).

**Save correction, 14 December 2026:** A loaded record's unchanged timestamps can
arrive from Desk as strings. The guard now compares their actual datetime values,
preserving microseconds, instead of rejecting a harmless representation change.
If saving counts showed **Tag reconciliation facts are controlled; use Load,
Review and Apply**, deploy the correction and reload the existing Draft before
resuming Save → Review → Apply. Check/re-enter any unsaved quantities. Native
permissions, genuine controlled-field rejection and Applied immutability still
apply; a mirror-role change is not needed for this timestamp error. See the
[acceptance record](TEST_STOCK_TAG_RECONCILIATION.md#loaded-record-datetime-save-regression--14-december-2026).

Use **CFG Dispatch Control → Stock Tag Reconciliation** (a normal Desk form), or **Kanban
Operational Inventory Balance → Reconcile Stock Tags**, when ERPNext consumption/transfer took
place outside Kanban. Select Company/Warehouse and an optional Item filter, load or scan tags,
inspect the initial ERP/tag comparison, then select affected tags and enter each verified quantity.
Leave its verified Warehouse unchanged for a count correction; for relocation select the actual
same-company Warehouse and the already-submitted Material Transfer's exact item row. Save,
Review Corrections, inspect before/after and untagged totals, then Apply Tag Reconciliation.

For an absent 300-piece tag, tick **Correct This Tag**, enter **Verified Quantity = 0**
and keep **Verified Warehouse** at its source. If all selected corrections are
same-warehouse decreases, an existing excess may remain while tags are corrected
individually. Review records **Tagged before**, **Tagged after** and **Remaining
Tag Excess** and warns before Apply. For example, 2,474 tagged against ERP 2,121,
less the selected 300, leaves 2,174 tagged and 53 still to investigate. Other tags
remain untouched. **Applied** confirms the selected corrections, not full warehouse
agreement. Increases/moves still require every affected total to fit ERP; genuine
negative stock remains blocked. Deleting a draft row merely excludes it and never
zeros its Stock Tag. Re-review saved drafts after updating this correction.

If the certificate movement history disagrees with the unbatched ERP closing
quantity, tags still load. Per-certificate ERP/excess/untagged quantities display
**Unresolved**; a distinct **Overall Item stock (all certificates)** row shows the
known total. Never sum that total with certificate rows. Only verified same-warehouse
decreases can be applied while allocation is unresolved; increases and relocations
remain blocked. Review/confirmation/event audit preserve the warning and exact
certificate movement facts. An Applied correction does not repair or certify that
ERP allocation. Do not disable the dimension or edit certificate history to bypass
the warning; follow up the actual ERP allocation separately.

The Desk user retains native Company/Warehouse/Item/Handling Unit/source-document permissions.
Load/Review/Apply also require an unrestricted active Supervisor, Override and Logistics
Reconciliation responsibility. No automatic FIFO/FEFO tag reduction occurs. Current ERP stock
and all active tagged quantities in each affected Item/Batch/certificate scope are rechecked under
locks; leftover ERP stock may remain untagged. Transfer evidence cannot be claimed beyond its
posted row/Batch quantity. Tag counts/location change through Kanban ledger/audit only; no ERP
stock movement or valuation posting is created. Expiry, certificates, quality and lineage remain.

Reservations, active Plans/Manifests/delivery/Material Runs and Cycle allocations must be resolved
first; contained tags must be released through the existing container action. ERP serials,
virtual bin fills, Loose Tags, Empty/Delivered identities and intermediate WIP retain specialized
recovery. Upward counts require ERP headroom, the original trace bound and intact issued coverage.
Applied records cannot be edited/deleted. Retry an uncertain Apply on the same record/review;
repeated requests cannot duplicate the ledger or event. A claimed ERP transfer cannot be cancelled
without a new controlled correction path. Ordinary unclaimed ERP documents are unaffected.

See [setup, permissions and operator steps](USER_GUIDE_STOCK_TAG_RECONCILIATION.md) and the
[test checklist](TEST_STOCK_TAG_RECONCILIATION.md). Migration adds two Kanban DocTypes; no ERPNext
version or dependency change is needed. Offline tests do not verify live ERPNext operation.


Stock reconciliation supports recorded tags without a physical scan: **Load Kanban Tags (No Scan)**
reads the selected Kanban Warehouse and its ERP comparison even when those goods have left. Use
**Select Existing Stock Tag** to add a recorded tag by printed code/name. On an unused Draft or
Reviewed record, select table rows and **Delete**, or use **Clear Draft List** to exclude all entries.
These actions change only the draft list. To correct a genuinely missing quantity, retain the row
and explicitly verify its remaining quantity (zero if none remains); a relocation still needs the
posted transfer evidence. Save, Review and Apply remain required for tag-balance changes. Excluded
tags still count in the actual warehouse balance cap. List changes invalidate old reviews, and
Applied records retain their immutable audit. See the [no-scan list guide](USER_GUIDE_STOCK_TAG_RECONCILIATION.md).

## Live Journey Monitoring and Traffic-aware ETA

The Driver Route and Supervisor Live Map can show optional driver-confirmed Arrived /
Departed times and short-lived traffic ETA for the remaining stop order. Enable this
per Company in the normal **CFG Kanban Route Planner Settings** form. Monitoring and
paid Google requests default off; normal deliveries do not require these optional
buttons. Google ETA uses fresh GPS and a separately reviewed, limited connection;
refreshes do not change the approved route, LIFO or stock documents.

See [setup, permissions, driver steps and recovery](USER_GUIDE_LIVE_JOURNEY.md) and
[the live acceptance checklist](TEST_LIVE_JOURNEY.md). No live acceptance is implied by
the offline tests.

## Network Display — paired production browser and fleet monitoring

A compatible TV/browser can open `/kanban-display` without an ERP or Employee login. An office System Manager or Manufacturing Manager approves its five-minute code in **CFG Kanban Display Manager**, assigning Company, physical Location and an existing production Dashboard Profile. The browser then refreshes a strictly read-only production view. Profile filters and queue/layout settings are reused; device theme, scale, rotation and stale-data age are managed centrally.

The manager now shows coloured Online/Offline/Stale and authorization states, Company/Profile/Location/Status filters, 15-second refresh, expiry warnings and sampled history. Server contact and browser-reported screen updates are separate; a connection alone does not prove the TV rendered current data. Migration adds controlled health fields and the minute monitor; reload each TV after building the updated assets.

If the office floor has jobs but the paired TV shows zero work, deploy the Guest field-permission correction and refresh the TV. Its reader now checks required fields under the approving user's native Read rights; the existing pairing stays valid. Keep Company and record restrictions in place. See the setup guide's troubleshooting section.

See [Network Display setup and administration](NETWORK_DISPLAY_MILESTONE.md) for the site switch, permissions, pairing, remote changes, revocation and credential renewal. Use [Network Display verification](TEST_NETWORK_DISPLAY.md) for the development-site and TV checks. This milestone has offline browser coverage; live ERPNext/Smart TV acceptance is still required. It grants no stock, production or operator write authority.


## Sales Order Delivery Queue — Dashboard Profile and TV

Choose **Sales Order Delivery Queue** in **CFG Kanban Dashboard Profile**. It lists
submitted delivery commitments by **Sales Order Item date**, with configurable
columns/widths, horizon, grouping, sorting and due-date colours. Kanban Floor and
the existing paired TV use the same permission-scoped read-only provider.

The default supply cell separates **MTO quantity in production** (posted and
not-started quantities below) from **standard-order allocated-ready stock**.
Shared unallocated stock is a smaller conservative hint, never another allocation
for each order. Batch/serial free availability, restricted visibility or a detected
inventory mismatch stays unknown. The full warehouse stock and QC views remain
separate follow-up providers. The display changes no production sequence,
reservation, delivery document or stock balance.

See [setup, permissions and supply definitions](USER_GUIDE_SALES_ORDER_DELIVERY_QUEUE.md)
and [verification / live acceptance](TEST_SALES_ORDER_DELIVERY_QUEUE.md). Deploy with
migration/build/restart for the new Profile fields and Dashboard Column child table;
keep the current Browser Pairing and reload the TV assets.

## Network TV — Approved Companies, Stock Balance and Profile Sequence

The existing **Network Display Manager** (`kanban-display-manager`) configures
`CFG Kanban Display Device.company` as **Primary Company** and
`approved_companies` as **Approved Companies**, a controlled Table MultiSelect of
**CFG Kanban Display Company.company**. Select 1–8 distinct Companies, including
the primary. A blank legacy list means primary-only. The system maintains hidden
`company_scope_hash`; direct Device/child writes remain blocked.

Set Approved Companies before choosing `dashboard_profile`. The scoped picker
admits supported active individual views, **Stock Balance**, and **Profile
Sequence** combinations whose complete saved sources fit the list. Stock uses
all `stock_companies` rows, not an implicit primary-only filter. Optional
Stock/Sequence header Company may be blank; a filled header must be approved.
An ordinary single-Company source always requires its actual Company.

Browser Pairing, HttpOnly cookies, administrator approval, credential expiry,
network restrictions, revocation and read-only access remain standard. Native
Read checks run as the approving office user while the request stays Guest;
Kanban operator/mirror authority is not used. Existing source caches are shared,
with current source access revalidated before cached delivery. Receipts also
bind the approved Company hash, selected source revision and readable membership.
TV stock has no Warehouse drill buttons or operational actions.

A source's own columns/filters, TV page capacity, refresh and stale limit apply.
For sequences, child `page_seconds` controls each page's dwell: finish every page,
then switch sources, loop the full saved list. Page duration does not reset data
age. Next-source loading clears old values; failed sources retry rather than
skip. Stock/sequenced request failures, source expiry and authorization loss clear
business content. Device Configure validates all sources, requires a reason and
records the approved scope; it does not require a new pairing.

Use [step-by-step multi-company TV setup](USER_GUIDE_NETWORK_DISPLAY_COMPANIES.md)
and [the shareable acceptance record](TEST_NETWORK_DISPLAY_COMPANIES.md). The
normal owner-run migrate/build/cache/restart installs the child metadata and
browser assets; no new API key or external service setup is required.

## Stock Balance — Desk Floor and selectable list details

Create an active **CFG Kanban Dashboard Profile**, **View Type** (`view_type`) =
**Stock Balance**, **Access Mode** (`access_mode`) = **Read Only**. Add explicitly
ordered Companies and non-Transit leaf Warehouses using the Stock tables. Save
and select **Open Saved Screen** for `/app/kanban-floor?profile=...`. This view is
separate from Sales Order commitments and changes no stock or operational work.

| Setting / DocType | Exact field names and setup |
| --- | --- |
| Stock Companies (display order) | `stock_companies`, Table **CFG Kanban Stock Company**: `company`, `warehouse_scope` = Selected Warehouses or All Eligible Warehouses. Add 1–8 distinct Companies; drag rows to order company columns. All scope must be explicit. |
| Selected Stock Warehouses | `stock_warehouses`, Table **CFG Kanban Stock Warehouse**: `company`, `warehouse`. At least one selected Warehouse per Selected scope Company; none for an All scope Company. Active leaves must belong to that Company; disabled/group/Transit-type Warehouses are rejected. |
| Item scope | **Stock Items** (`stock_items`, Table MultiSelect **CFG Kanban Stock Item.item_code**) selects one or several active Maintain Stock Items; blank means all permitted Items. Existing `item_group` includes descendants and also restricts the selection. Clear Item Group to select across groups. Old `stock_item` values are migrated into the list and that hidden legacy fallback is cleared. Generic Company, Warehouse and workstation settings do not define this multi-company view. |
| Company headings | **Use ERPNext Company Abbreviations** (`stock_company_abbreviations`), default off. On uses native `Company.abbr`, requires its Read permission and falls back to full Company Name when blank. Duplicate headings include Company Name. Full Company records still control all totals, permissions and drill-down. |
| Zero balances | `stock_include_zero_items`, default on. Off hides Items with zero in every selected Warehouse; offsetting positive/negative positions remain. Keep on to see zero-stock safety shortages. |
| Stock Balance Columns | `stock_columns`, Table **CFG Kanban Dashboard Column**. Approved keys: `item_code` (Item), `item_name` (Item Name), `stock_uom` (Stock UOM), `company_balances` (Company Balances), `combined_on_hand` (Combined On Hand), `safety_stock` (Safety Stock). All six default on. No arbitrary fields. |
| Column order, visibility, width and format | Drag rows; `enabled` = Show; `width_weight` 1–100; `alignment` Auto/Left/Center/Right; compatible `display_format` Auto/Text/Whole Number/One Decimal. Enable 1–6 distinct choices. Company Balances expands to the ordered Companies and shares its width between them. `stock_layout_preview` previews the choices; Reset Default Columns restores them. Keep Item and Stock UOM visible. |
| Safety Stock | Native **Item.safety_stock**, in Item Stock UOM, once per row against Combined On Hand. `stock_highlight_safety` defaults on for a text/colour Below Safety Stock indicator. Blank/0 means no positive threshold; at the threshold is not below. No warehouse reorder-level fallback and no automatic replenishment. |
| Refresh and limits | `refresh_interval_seconds` 10–300 (start 30); `stock_page_rows` 5–100 (default 25); `stock_max_items` 1–2,000 (default 500); `show_statistics` controls counts. At most 2,000 Warehouses, 50,000 Bins and 50,000 Item/Warehouse detail positions. Oversized scopes are refused rather than truncated. |

Every row represents one Item and Stock UOM. Native **Bin.actual_qty** supplies the
latest posted quantity once per selected leaf; company sums add to Combined On
Hand. Real negative and fractional stock is retained. Auto uses native stock
precision; custom display rounding changes no calculation. Draft or expected
receipts, Transit, provisional WIP and extra tag/certificate rows add no on-hand
stock. Stock without tags is included. Reservations are not deducted: this is
not an available-to-dispatch calculation. Future-dated active ledger postings
make the scope unavailable for current-day comparison.

Click/tap a company quantity to open **Stock Warehouse Breakdown** for the exact
saved Item/Company snapshot. Warehouse rows, including zero, sum to that company's
underlying cell. Details show ERP precision and timestamp. An expired/changed
snapshot requires a fresh board. The saved Profile controls both APIs; the
browser cannot supply another Warehouse scope.

The signed-in Desk user's native Read on Profile/Company/Warehouse/Item/Bin and
needed fields is checked on every request, before cache hits. Missing Company,
Warehouse or source access rejects the whole combined scope; native Item
restrictions filter rows. An exact denied Item is refused. Safety Stock Read is
required whenever its column or highlight uses it. Hiding the column and disabling
the highlight stops reading/returning the threshold. No costs, confidential
personnel information or private media is exposed. This view does not grant or
invoke Kanban mirrored-role authority.

The data cache lasts at most 30 seconds per site/user/effective saved scope.
Permission and source membership changes are checked before reuse. The visible
timestamp is the build time. Request failure or stale expiry clears old quantities,
including an open breakdown; it cannot label them live. Close details and Refresh
after resolving the cause. At expiry, bounds are twice the refresh interval,
minimum 30 and maximum 300 seconds. Profile switches ignore old responses.

The original Desk-first Stock Balance view now also supports paired TVs through
explicit **Approved Companies** (version 2.72). TV quantities are read-only text;
warehouse breakdown remains signed-in Desk only. Non-stock Operational Inventory
remains a separate increment; existing TV Company scopes are not expanded. See [step-by-step setup](USER_GUIDE_STOCK_BALANCE_FLOOR.md) and
[native acceptance checks](TEST_STOCK_BALANCE_FLOOR.md).

## Combined profiles — Profile Sequence in Kanban Floor

Create another **CFG Kanban Dashboard Profile**, give it a distinct **Profile Name**
(`profile_name`), choose **View Type** (`view_type`) = **Profile Sequence**, enable
**Active** (`active`) and keep **Access Mode** (`access_mode`) = **Read Only**.
Create as many separate named combinations as needed; they reuse saved profiles.

| Setting | Exact field / behaviour |
| --- | --- |
| Combined Profile — Sequence | `sequence_section`, shown only for Profile Sequence. |
| Profiles to Cycle (display order) | `sequence_entries`, Table **CFG Kanban Dashboard Sequence Entry**. Add 1–20 rows and drag them to order. |
| Dashboard Profile | Child `dashboard_profile`, Link to an active individual **CFG Kanban Dashboard Profile**. A source can be reused in several combinations or repeated in one. Self-reference and nested sequences are rejected. |
| Seconds per Page | Child `page_seconds`, whole seconds 5–300, default 15. Applies to every rendered page in that row's source. |
| Saved screen | **Open Saved Screen** opens `/app/kanban-floor?profile=<combined name>`. The URL/selector retain the combined profile while its sources cycle. |

For source A with five pages and B with two, playback is **A1 → A2 → A3 → A4 → A5
→ B1 → B2 → A1**, repeating. Existing source settings determine columns, filters,
grouping, rows/tiles per page, refresh and actual page count. Unpaginated station
and Logistics Floor views each count as one existing screen; tall pages are not
automatically scrolled. Adjust source rows/tiles per page to fit the monitor.

The banner shows combination, source position/name, current page and duration.
**Pause Sequence** holds a page while data refresh continues. **Resume Sequence**
and manual page changes begin a fresh dwell. Routine refresh keeps the page and
playback clock; settings/order changes restart the next fresh cycle. Stock detail
dialogs pause both refresh and rotation and keep the actual source Profile's
snapshot/Company/Item checks. Modal dialogs, browser hiding and leaving the Floor
cannot consume pages unattended. Source failure or stale expiry clears old values
and holds advancement instead of silently skipping a failed selection.

Native Read of the combined Profile, its Table/child fields and all selected
source Profile metadata is required. The current source then uses its exact
existing API/provider, roles, Company/record/field restrictions and cache. Only
that source's operational data is loaded. Sequence responses always disable
dispatch controls; direct operational interfaces retain their existing authority.
No User Permission, operator mirror grant, stock/work record or assignment is
created by playback. Version 2.72 also permits a **Profile Sequence** on
`/kanban-display` when every supported source fits the Device's explicit
**Approved Companies** and the approving user's native Read scope. Other
Desk-only source types remain excluded from TVs.

See [complete setup and limits](USER_GUIDE_DASHBOARD_SEQUENCES.md) and
[native-site checks](TEST_DASHBOARD_SEQUENCES.md). Normal owner-run migration/build/
cache/restart adds the new view/table; no external service setup is required.

## Service Task Floor — shared configurable Dashboard lists

**Service Task Floor**, **Sales Order Delivery Queue** and **Stock Balance** use the same configurable
**CFG Kanban Dashboard Column** table, relative-width preview, formatting, pagination,
TV scaling and shared cache helpers. They have separate approved data providers;
Service Task layouts all use `cfg_kanban.services.service_task_floor.snapshot`.
These views create no transaction records and do not change operational sequencing.

### Configure a Service Task screen

1. Open **CFG Kanban Dashboard Profile**, create a profile, set **View Type**
   (`view_type`) to **Service Task Floor**, choose **Company** (`company`), keep
   **Access Mode** (`access_mode`) at **Read Only**, and enable **Active** (`active`).
2. Choose **Layout** (`service_layout`): **Service Task List**, **Operator
   Responsibility Board**, **Supervisor Responsibility Board**, **Location Board**
   or **Category Board**. The boards group the same Task occurrences; they do not
   create queues or assignments. Employee groups use Employee IDs, so people with
   identical names remain separate. Group counts cover all matching permitted Tasks.
3. Configure filters below. Start with **Refresh Interval**
   (`refresh_interval_seconds`) = **30**, **Upcoming Task Horizon** = **24** hours,
   **Include All Actionable Overdue Tasks** enabled, and **Task Rows per Page** = **8**.
4. In **Service Task Dashboard Columns** (`service_columns`), select approved
   columns. **Assigned Operator** and **Assigned Supervisor** are on by default.
   Drag child rows to change display order, enable/disable **Show** (`enabled`),
   and set **Width Weight** (`width_weight`, 1–100). Open a column row for
   **Alignment** (`alignment`: Auto/Left/Center/Right) and **Format**
   (`display_format`: Auto/Text/Date Only/Date and Time/Whole Number/One Decimal).
   Date/number formats require a compatible column. Use 1–15 visible columns;
   choose fewer for portrait TVs or large text. **Reset Default Columns** restores
   this view's defaults. The column selector comes from the approved provider
   catalogue and actual Task metadata, not arbitrary DocType fields.
5. Set **Highlight Task Follow-up** (`service_highlight`) and the `service_color_*`
   Color fields for urgent/emergency, overdue, due soon, correction, verification,
   in-progress, waiting, completed and unassigned work. Colours do not change status,
   priority or assignment. The stored priorities are Low/Normal/High/Urgent;
   Emergency category work is also highlighted as urgent. No new Critical status
   or priority is invented.
6. Save and choose **Open Saved Screen** for `/app/kanban-floor?profile=...`.
   All task actions remain in **Kanban Service Tasks** and existing supervisor
   interfaces. The monitor has no Start, Complete, Verify, Reject or Assign action.

| Filter / setting | Internal field(s) and behavior |
| --- | --- |
| Company | `company`, required; native reader Company permissions also apply. |
| Category / location | `service_task_category`, `service_location`; exact saved Task values. |
| Asset / workstation | `service_asset`, `service_workstation`; exact links. Blank means all in scope. |
| Assigned operator | `service_assigned_operator` filters `CFG Kanban Task.assigned_employee`. |
| Assigned supervisor | `service_assigned_supervisor` filters the occurrence's `assigned_supervisor` Employee Link. Empty historical assignments show Unassigned; publisher and verifier are never substituted. |
| Schedule | `service_task_schedule` filters the actual occurrence's `task_schedule`. |
| Priority / lifecycle status | `service_priority`, `service_status`; All or an actual stored value. Private **Ad Hoc Draft** is always excluded. |
| Verification status | `service_verification_status`: blank, Not Required, Pending, Approved or Rejected. |
| Assigned/unassigned | `service_assignment_filter`: All, Unassigned Only or Assigned Only. |
| Occurrence date range | `service_date_from`, `service_date_to`, inclusive datetimes. Current schema uses `requested_on`; an actual `scheduled_for` Datetime field is recognized if provided by later preassignment/scheduling development. It never uses a Schedule's moving `next_due_on` as historical fact. |
| Upcoming horizon | `service_horizon_hours` (0–8760); upcoming due times within this horizon, plus undated Tasks within the selected occurrence period. It does not generate future occurrences. |
| Older overdue work | `service_include_overdue` includes all actionable overdue Tasks matching other filters, even outside the date range. `service_only_overdue` shows just these Tasks. |
| Due Soon | `service_due_soon_minutes` (0–1440); independent of stored lifecycle status. |
| Completed | `service_include_completed`; `service_completed_retention` = Current Day, Current Shift or Hours. Uses actual `completed_on`, even when the Task was requested earlier. Current Shift uses the readable `default_shift` Shift Type start/end times, including overnight shifts. Outside that shift no completed Tasks are retained. Hours uses `service_completed_hours` (1–720). |
| Cancelled / bypassed | `service_include_cancelled`; retained by `modified` within `service_completed_hours`. Counted separately, never as successful completion. |
| Sorting | `service_sort_by`: Urgency then Due Date, Due Date, Priority or Task Reference. Undated Tasks sort last within the relevant urgency/priority bucket; Task ID breaks ties. Board grouping does not alter execution sequence. |
| Pagination / bounds | `service_page_rows` (1–15), `service_max_rows` (10–500). TVs reduce rows for portrait/text size and rotate pages. A warning identifies truncation; statistics/group counts still cover all matches. Source reads are bounded; narrow an oversized scope rather than silently hiding additional Tasks. |

### What each row means

The row is one **CFG Kanban Task** occurrence (`name`), not a permanent Card or
Task Schedule. Multiple occurrences from one reusable Card remain independent.
The provider does not run recurrence generation or repair readiness on read.

| Approved display fact | Authoritative source / limit |
| --- | --- |
| Assigned Operator | `assigned_employee`; Employee `employee_name` when readable, otherwise the already-readable Employee ID. No Desk User account is required for the assigned employee. |
| Actual Performing Operator | `started_by`; the employee who actually started, not a claim that this is the only/current worker. Separate Last Reporting Operator (`last_progress_by`) and Completed By (`completed_by`) columns are available. |
| Assigned Supervisor | Occurrence `assigned_supervisor`, the named follow-up owner. Empty historical assignments show Unassigned. Completion/review does not replace this assignment. `adhoc_published_by` and `verified_by` remain separate facts. |
| Verified By | `verified_by`, the actual recorded reviewer, independently of assignment. |
| Original Assigned Operator | `original_assigned_employee` captured with `personnel_snapshot_on`; originally floating work shows Unassigned. Legacy Ad Hoc tasks may use their readable publication Event. Otherwise Not Recorded. |
| Original Follow-up Supervisor | `original_assigned_supervisor` captured with `personnel_snapshot_on`. Never inferred from the current supervisor, publisher or verifier. |
| Named Helpers | `adhoc_helpers` / **CFG Kanban Task Helper.employee**, read in one batch when selected. |
| Card Number | **CFG Kanban Card.card_number** via the exact occurrence `adhoc_card`. Scheduled tasks currently do not retain which permanent Card was scanned, so this shows **Not Recorded** rather than guessing a Card from the Schedule. |
| Task Schedule / recurrence | Actual `task_schedule` ID and occurrence `trigger_type`. Does not apply a Schedule's subsequently edited trigger to history. |
| Scheduled Date and Time | **Not Recorded** in current metadata; Requested Date and Time (`requested_on`) is separately selectable. The hashed `generation_key` cannot recover an original scheduled slot. |
| Task/category/location/asset/workstation/priority/status | Actual Task `task_name`, `task_category`, `location`, `asset`, `workstation`, `priority`, `status`. |
| Due/start/completion | Actual `due_on`, `started_on`, `completed_on`; displayed in site time, without a travel/completion prediction. |
| Checklist Progress | Persisted **CFG Kanban Checklist Result** items under `checklist_evidence`, compared with the occurrence's `checklist`. Counts recorded Pass/Fail/Not Applicable items, not success from elapsed time. Current workflow normally saves these at completion; before that, shows no intermediate checklist saved. A full checklist never converts Awaiting Verification to Completed. |
| Progress / elapsed | `progress_count`, `last_progress_on`, and elapsed minutes from `started_on` to `completed_on` or snapshot time. No time-derived percentage is invented. |
| Verification | `verification_required` and actual `verification_status`. |
| Evidence Count | Readable available original **CFG Kanban Media** registry rows for this Task. Voice playback derivatives, pending, archived and quarantined files are excluded. A denied/invalid read is **Unknown** with a warning, not a fabricated zero. No IDs, file keys, signed URLs, pictures, audio or private progress values are returned. |
| Task Instructions | Optional approved `instructions`, reduced to plain text (up to 1,200 characters). No embedded images, links, scripts or evidence playback. Use the Service Task Panel for complete instructions/evidence. |

Lifecycle totals and deadline totals are separate: an Awaiting Verification Task
can also be Overdue. Do not add overlapping totals. Waiting aggregates stored
Planned, Due, Blocked, Escalated, Pending Document Posting and Overdue states;
Assigned, In Progress, Awaiting Verification, Correction Required and terminal
outcomes remain separate. Supervisor board Follow-up counts nonterminal verification,
correction, deadline, unassigned and urgent-unstarted work. A Task is not successfully
performed merely because it is Cancelled, Bypassed or fully checked but unverified.

### Paired television and permissions

Use the existing `/kanban-display` URL and **CFG Kanban Display Manager**. Pair the
browser, then authorize its exact Company and Service Task Dashboard Profile. Existing
Device registration, revocation, heartbeat, render receipts, scale, theme, page timing
and stale-data clearing continue unchanged. There is no new TV authentication scheme.
Select the Company's **Active** saved Profile by its **Profile Name** in the
Dashboard Profile picker; **Service Task Floor** is its View Type. The picker keeps
same-Company filtering. For an existing paired TV, choose the existing Display,
change Dashboard Profile and click **Configure**; re-pairing is not required.
MAC verification, certificates and USB authentication remain deferred.

The approving office user's current native Read/field/Company permissions on Profile
and Task determine the display scope. Employee names, optional checklist, Event and
media counts also use native readable rows; unavailable optional data stays unknown.
Do not add HR manager roles or broad confidential-field rights merely for a monitor.
No Employee contact, User login, credentials, pay or personal master fields are read.
Only configured columns, required row indicators and chosen group identity are sent.
TV credentials grant no Task writes and cannot replace a valid terminal/operator
session required by operational endpoints. Private Ad Hoc drafts never appear.

The same Company/profile/reader scope shares one cached build for up to 30 seconds
(shorter for a faster configured refresh); each request rechecks native source access.
The key includes site, Company, full Profile/columns/revision, reader and site date.
Different authorities or profiles never share content accidentally. Related records
are batched; the existing Ad Hoc native list policy now batches identical access
checks instead of loading each Task. The display itself grants no lifecycle or
assignment permission; the operational responsibility controls enforce their own scopes.

Deploy with the normal owner-run migration, asset build, cache clear and restart.
Migration adds Profile settings, shared column formatting fields and native Task
indexes on Company/status plus due, completion and requested timestamps. No Task,
assignment, Schedule, stock or S3 data is backfilled or changed. Reload Floor/TV assets;
existing browser pairing remains valid. Record actual native SQL/permissions,
phone/tablet and Smart TV outcomes in [Service Task Floor acceptance](TEST_SERVICE_TASK_FLOOR.md).
Follow-up supervisor assignment is implemented below. Historical scheduled-slot
capture remains separate: Requested On is not an invented original scheduled slot.
Native site/TV acceptance remains required after deployment.

## Replenishment approval: ERP permissions and visible purchase outcomes

A Kanban manager or Operator QR does not grant ERPNext document permissions. The
logged-in ERPNext/terminal user must have the native Create, Read, Write and Submit
rights required by the effective automation policy. A **Material Request Only**
policy does not require PO permissions; **Draft Purchase Order** does not require
PO Submit. Automatic submission additionally requires Write/Submit. Owning Company,
Supplier/Customer, Warehouse, Item/Batch and controller restrictions remain active.

A predictable permission denial now stops release with a clear error. If a valid MR
already exists and a later PO step fails, **Purchase Attention Required** is shown in
orange with the reason and the existing documents. The Card's purchase status also
remains visible after refresh. Signal approval/MR completion does not imply that a
submitted PO exists. A value-limit-held PO stays explicitly under review.

To recover, an authorised buyer opens the **existing CFG Kanban Cycle**, resolves
its MR/ERP validation or permissions, then uses **Purchase Replenishment → Retry
Purchase Automation**. Review the reported Draft/Ordered state against the linked
PO's real docstatus. Continue that Cycle instead of triggering another replenishment.
The retry preserves command history and reuses the existing MR/PO. Native ERP
permissions also apply to related production/stock/receipt and reversal actions.

See [the permission regression and recovery guide](TEST_REPLENISHMENT_ERP_PERMISSIONS.md)
for exact steps, reviewed paths, deployment requirements and live acceptance cases.

## Office Delivery Trip — Item packed-weight preset

On the **Item** master, set the optional **Default Packed Grams per Stock UOM**
beside Weight per Unit. Enter a positive number of grams for one Item Stock UOM,
including packaging. A 6 kg packed carton containing 12 Nos means **500 g/Nos**
when Stock UOM is Nos. This field does not use ERPNext's standard Item Weight.

New stock-item assignments in a Draft Office Trip copy the preset once into
**Packed Grams per Stock UOM**. For 24 Nos at 500 g/Nos, the planner uses **12 kg**.
Expand the Trip order-assignment row to check or override it for different
packaging, then save. Refreshing, updating quantity, recalculating and reopening
preserve the saved weight. Later Item changes affect new assignments only.
Blank Item presets leave manual entry available; existing blank Trip rows are
not backfilled. Existing restrictions after planning or dispatch still apply.

Native Item Write permission is needed to maintain the preset; normal Item Read
and Office Trip permissions apply to assignments. Deploy through the normal
migration/build/reload workflow. See [setup and acceptance tests](TEST_ITEM_PACKED_WEIGHT_PRESET.md)
for the exact checks and pending live-site verification.

## Kanban-only ERP Role Bridge — DocType Action adapter

A System Manager can reference existing ERPNext Roles in an Operator Profile's
**Mirrored ERP Roles** table, scoped to a Company and optionally operation,
workstation, responsibility and dates. Role Permission Manager supplies the
permission definitions; no manager roles or Employee User Permissions are added
to the terminal ERP User.

The new **CFG Kanban Permission Bridge** uses a dedicated private execution User.
It defaults off. An explicitly configured **DocType Action Profile** can choose
**Mirrored ERP Roles**, retaining its approved target, field mappings and source
checks. Save/Submit queues one audited private job, and the Service Task screen
shows its recorded result. Native ERP forms, reports and APIs keep native rights.

The generic adapter serves DocType Action Cards and Service Task document actions.
Driver Route now has a separate Company opt-in adapter described below. Dedicated
Production/Stock/replenishment and other unconverted panels still need their current
permissions. Retain ERP roles those workflows require until their adapters are accepted.
Item packed-weight defaults and the earlier Driver-access rollback are preserved.

See [setup and operator steps](USER_GUIDE_PERMISSION_BRIDGE.md) and
[the native-site acceptance checklist](TEST_PERMISSION_BRIDGE.md). Migration,
asset build and worker restart are required. Live ERPNext acceptance is pending.


## Driver Route — Company permission bridge

In **CFG Kanban Permission Bridge**, enable **Enable Driver Route Bridge** for each
reviewed Company. Assign existing native ERP Roles to the Employee's **Mirrored
ERP Roles** table; define their DocType rights in ERPNext Role Permission Manager.
A custom Trip Role works without changing code. Company rows alone, or HR Manager
without Trip permissions, do not grant route access.

The Driver page checks the current lead/assistant assignment, Company, responsibility
and action gates on every request and after reassignment. It returns the existing
route projection through private scoped reads/actions. Optional audit Employees
are not treated as the Trip driver. Direct Office/ERP forms and native printview
keep native permissions; no User roles or individual Employee grants are created.

Reads use short-lived Redis receipts; mutations retain encrypted Driver Bridge
Jobs and original native action receipts. Keep the original request on timeout
and use Retry/Reconcile. Printer pairing stays on the actual ERP browser session,
with a short-lived source-specific approval ticket.

See [Driver bridge setup and required rights](USER_GUIDE_DRIVER_PERMISSION_BRIDGE.md)
and [live acceptance](TEST_DRIVER_PERMISSION_BRIDGE.md). Migration, asset build,
worker restart and development-site verification are required. Default is off.


## Ad Hoc Task Cards — one-off named assignments

Enable **Ad Hoc Assignments** on a Task Card to launch separate one-off jobs from
its permanent QR or the Service Task Panel's **New Ad Hoc Task** button. Every job
has a required name, named operator in charge and responsibility, plus optional
helpers, due date/time, reporting preset and instruction pictures. Publish requires
written Task & Briefing (why, what and expected result), Visible Safety Instructions,
Prerequisites and Handover / Post-work Instructions. Private drafts may omit this text.
Private drafts use no slot; publication creates Assigned work under the Card's
server-enforced active-assignment limit. Several jobs for the same team are allowed.

Names and owner/helper roles appear before Start. Direct assignments appear on
login and safe refresh ahead of the read-only team queue, ordered by due time.
A helper with the Task responsibility and Start permission can start. Named helpers
outside that team may view and report progress after an authorized start; they cannot
start or close. The owner remains unchanged. Only the owner
or an authorized supervisor can close/resubmit. Supervisor completion on behalf
requires a reason. Existing independent verification and correction remain in use.
Instruction pictures and per-update progress evidence use the existing private S3
Task registry. Scheduled Task Cards with Ad Hoc mode off retain their workflow.

See [Ad Hoc setup and operator guide](USER_GUIDE_AD_HOC_TASK_CARDS.md),
[shareable acceptance checklist](TEST_AD_HOC_TASK_CARDS.md), and
[delivery increments including voice](AD_HOC_TASK_CARD_PLAN.md).
Text, dynamic forms and pictures are available; optional voice requires the separate
stored-audio validation/runtime setup and device acceptance described below.

### Optional Ad Hoc voice instructions and progress

Ad Hoc Task Cards can enable optional voice alongside text and photos. Default
maximum is 45 seconds (application ceiling 60), with one clip per instruction field
and per Progress report. The separate decoder validates exact stored files before
playback and uses the existing private S3 registry. Old published Tasks keep their
saved policy. Text/photos remain usable after microphone denial.

Administrator setup and sample acceptance:
[SETUP_AD_HOC_TASK_VOICE.md](SETUP_AD_HOC_TASK_VOICE.md). No Bench/ERPNext dependency
upgrade or Google configuration is needed. Initial microphone consent and phone/
tablet/scanner acceptance are recorded separately from local tests.


## Personal Mobile — Phase 1

**Entry:** `/kanban-mobile` over the site's configured HTTPS origin. This is one
online, installable app with **My Tasks**, **Logistics** and **Driver Route**.
An Employee needs an active **CFG Kanban Operator Profile**, not a personal
ERPNext Desk login. TV Browser Pairing and shared scanner-terminal logins remain
separate. Production remains excluded. Task assignment alerts are an opt-in
Phase 2 extension documented below. Receipt access is an opt-in
extension documented in **Mobile Receive Stock** below; existing Phase 1 grants
do not enable it.

### Administrator setup and channel matrix

1. Owner deploys the source, runs normal migration/build/cache/restart and installs
   `cfg_kanban/integrations/mobile_auth_requirements.txt` in a **separate Python
   environment**. Set site key `cfg_mobile_auth_python` to that environment's
   `bin/python`. Do not install these dependencies into Bench. Existing voice uses
   `cfg_task_voice_python`; photos/audio continue using the configured private S3
   media registry. No new Google credential or bucket is required for pairing.
2. Create a dedicated non-interactive System User with **Kanban Terminal** only
   (automatic roles allowed). Do not reuse an employee or shared-tablet login.
   In **CFG Kanban Mobile Settings**, select `terminal_user`, enable `enabled`,
   and select pilot panels (`allow_tasks`, `allow_logistics`, `allow_driver`). This
   configured private identity cannot log into Desk or use HTTP/API directly.
   Default site Mobile is Off; Logistics and Driver Route are also Off.
3. On each **CFG Kanban Operator Profile → Personal Mobile Access**, enable
   `mobile_enabled` only for approved employees. Configure `mobile_default_panel`
   and `mobile_access` (**CFG Kanban Mobile Access**) per Company:

| Panel | View (`view_enabled`) | Operate (`operate_enabled`) | Post Outbound Dispatch (`post_dispatch`) |
| --- | --- | --- | --- |
| My Tasks | Own/helper details and authorised team summaries | Existing start/progress/completion/verification rights | Not applicable |
| Logistics | Approved outbound manifests/tags | Scan, confirm reserved picks and prepare | Additional flag for native outbound ERP dispatch |
| Driver Route | Currently assigned lead/assistant trips | Existing permitted delivery, proof and stop actions | Not applicable |

Rows require exact `company` and `panel`; duplicates are rejected. Operate requires
View. Posting requires Logistics View and Operate. Only System Manager changes
this matrix. Switching mobile Off blocks paired devices without closing shared
terminal sessions. Factory staff who cannot use a phone keep it Off; there is no
Production row/API. Mobile settings do not change separate ERPNext login rights or
police physical phone use. This matrix limits the channel; it grants no business
role, Company, warehouse or unassigned Trip authority.

4. Existing Kanban action flags/responsibilities/resource scope still apply. Driver
   Route uses the existing Company Driver Permission Bridge/mirrored roles and
   current lead/assistant assignments. Mobile Logistics additionally requires
   **CFG Kanban Permission Bridge → `allow_mobile_logistics`** and the exact
   route-responsibility mirrored rights plus native executor permissions. Native
   Company User Permissions remain an additional limit. No automatic User
   Permissions or manager-role grants are created.

### Pair and use the personal device

Open **Pair Mobile Device** (`/app/kanban-mobile-admin`) as System Manager. Select
the active Operator Profile, approved Companies, nickname and default panel. Issue
the short-lived invitation and hand its QR/code privately to the intended person.
A normal Employee badge cannot enrol a phone. On iPhone/Android install/Add to Home
Screen first if that will be the daily entry, then open that installed app and
pair there. Browser and Home Screen storage can differ. Review the displayed
Employee/Companies, confirm and create a passkey. The QR contains a one-use invitation,
not a reusable session or a credential-bearing URL.

The protected device/session cookies are Secure, HttpOnly and SameSite Strict.
Defaults: invitation 10 minutes (1–15), idle operating session 30 minutes (5–60),
absolute session 12 hours (1–24), device pairing 90 days (1–180). Passive refresh
does not keep a phone unlocked indefinitely. Renew using the passkey. Exceptional
`allow_pair_without_passkey` defaults Off and requires authorised re-pairing after
session expiry. Sign Out closes only this phone's operating session; device-specific
revoke/replacement leaves other phones and shared terminals alone. Deactivation or
scope/assignment changes are rechecked on requests. No mobile credentials, private
work or pending postings enter localStorage/service-worker caches.

My Tasks opens assigned owner/helper work without scanning or Show All. Active
work remains first, direct work precedes team summaries, due times sort earliest
first with undated last. Read names/roles before Start. Existing lifecycle,
report-only helper limits, owner/supervisor closure, reasons, correction and
independent verification remain enforced. Use saved instructions, private photos,
voice and dynamic fields. Evidence stays with the individual Task and reporting
actor. Microphone/camera denial leaves other reporting options available. Scheduled
legacy photos remain Task-level; no per-update link is invented.

Logistics supports existing outbound manifests, tag lookup/confirmation, reserved
untagged pick confirmation, preparation and controlled outbound dispatch. Direct
Transfer is limited to same-Company loading into an active vehicle warehouse.
Supplier/inward/recovery/production receiving is refused server-side. Driver Route
supports assigned Trips, current/next customer, approved stored Google road maps,
route start, customer/product scans, accepted/refused quantities, Open Route source
selection, native Delivery Notes/ERP feedback, required proof, stop completion,
old-return **custody only**, cancellation requests and lead-driver assistant addition.
Driver-to-Logistics keeps the exact Trip, stop, customer, Company and Delivery Session;
Return restores that customer. It appears only if both panels are allowed; a
Driver-only employee can finish delivery in Driver Route.

### Interrupted work and release limits

Finish/discard an unsaved form before switching; recordings/uploads and in-flight
postings must finish first. Use **Check original request** after interruption.
Do not blindly resubmit. **CFG Kanban Mobile Operation** stores the device-bound
receipt; reply payloads expire after five minutes. Interrupted workers require
System Manager → Pair Mobile Device → **Review Uncertain Mobile Work**. Inspect
native records/receipts and pending ERP documents, give a reason and record the
outcome. This reviews the receipt only and never repeats a stock movement.

Mobile Phase 1 excludes office planning, financial printing/
invoice preparation, QC disposition and generic ERP forms. Tasks with linked
DocType Action profiles continue at shared terminals so arbitrary ERP actions
cannot bypass the receiving boundary. Existing authorised interfaces remain available.

Full setup, sample people/tasks, mobile matrix, action list and acceptance record:
[TEST_PERSONAL_MOBILE_PHASE1.md](TEST_PERSONAL_MOBILE_PHASE1.md). iPhone/Android,
Home Screen and native ERP posting acceptance remain pending until recorded on the
deployed revision. This is a pilot implementation, not a production acceptance.
Receive Stock is now an optional extension; see **Mobile Receive Stock** below.
Opt-in task assignment notifications are documented in **Mobile Phase 2 — Task Notifications** below.


### Mobile supervisors: create and publish Ad Hoc assignments

In `/kanban-mobile` → **My Tasks**, **New Ad Hoc Task** is available to an active
Kanban **Supervisor** with **Can Start** (`can_start`) and **My Tasks View + Operate**
for the selected paired Company. This uses the same Card launch responsibility,
authority, Company and workstation scope as the Service Task Panel. No personal
Desk login or ERPNext manager role is needed. A view-only mobile profile cannot
launch, save, publish or upload instructions, including by direct mobile requests.

Choose an authorised reusable Ad Hoc Task Card. The phone shows active assignments
and remaining slots. Enter Task / Operation Name, exactly one Operator in Charge,
Follow-up Supervisor, Team / Kanban Responsibility, optional Helpers, Due By and Priority. An optional
reporting preset uses the existing saved dynamic-form and verification policy.
The team/owner/helper validations and same-operator parallel jobs remain native.
Reporting Preset choices show **Schedule Name · Schedule ID** in the Service Task
Panel and Mobile (for example, Loading Bay Checklist · KTS-00042). The saved
reference remains the Schedule ID, including after reopening a private draft.

**Save Private Draft** permits unfinished written briefings. The draft stays private
to authorised supervisors; return via **New Ad Hoc Task → Private drafts → Continue
private draft**, or its Supervisor follow-up card. Saving and reopening preserves
the assignment, helpers, deadline and reporting choice. Each new launch is a
separate occurrence; recovering a lost response reuses its existing Task identity.

Before **Publish Assigned**, complete all four written sections:

- **Task & Briefing**: why, what work will be done and the expected result.
- **Visible Safety Instructions**: hazards, PPE and safe working instructions.
- **Prerequisites**: tools/materials/checks, or state explicitly if none are needed.
- **Handover / Post-work Instructions**: where to leave the work, who to notify and cleanup.

An incomplete **Publish Assigned** opens **Complete required task fields**, listing
every missing written section. In both the Service Task Panel and Mobile, the draft
stays open and retains its text and attachments. **Return to Task** opens the missing
sections and focuses the first highlighted field. The terminal warning also accepts
the existing scanner **CONFIRM** or **CANCEL** command to return without publishing.
**Save Private Draft** still permits incomplete briefings; required title, operator
in charge and team must be selected. Whitespace alone does not satisfy a briefing.

Optional instruction pictures support local preview/removal before saving. Where
the Card has **Enable Voice Notes** (`adhoc_voice_enabled`), each instruction section
has one optional recording with its saved duration/size limit. Voice supplements
visible text. Save creates/updates the private Task, uploads its own instruction
media through the shared private S3 registry, and validates voice before publication.
A saved private draft remains recoverable if an upload fails. Pending voice must
finish validation or be removed; publication never skips the media checks.

Publishing uses the existing Card/Task locks and active-slot calculation. Awaiting
Verification and Correction Required still occupy slots. Duplicate requests do not
create another Task/publication. Phones share the same capacity with Desk and
scanner-terminal launches. Owner/helper progress and supervisor verification are
unchanged; an assignment must be started before reporting or completion.

### Mobile voice controls

Open a started voice-enabled Ad Hoc Task → **Report Progress** → **Record voice**.
The button is visibly mounted in the form; recording shows a countdown, stops at
the Card limit and offers playback and Remove / replace. Saving submits audio with
the exact Task, instruction field or progress-report identity. Server checks still
validate type, size, stored duration, actor and Task access before playback.

**Enable Voice Notes** is configured on the reusable Card; new assignments capture
that policy. Later Card edits do not silently enable audio on existing published
Tasks. A voice-disabled Task shows an explanation and still permits text/photos.
Mobile uses the existing `cfg_task_voice_python` decoder and configured private
media storage; it does not need another Python environment for this update.
Microphone denial shows actionable browser/device guidance and keeps text/photos
usable. Recording, upload and unsaved-form guards protect panel switches.


## Service Task operator responsibility and follow-up supervisors

Every new scheduled or published Ad Hoc occurrence can identify both the responsible
operator and a named follow-up supervisor. These are **Employee** identities from
active **CFG Kanban Operator Profile** records; personal ERPNext Desk accounts and
manager User roles are not required. Company, responsibility, workstation, mobile
panel permissions and the existing independent-verification rules still apply.

### Configure a Task Schedule

Open **CFG Kanban Task Schedule** and set:

- **Responsible Kanban Role** (`responsible_role`) for its team queue.
- **Default Assigned Operator** (`assigned_employee`), optional. Blank produces
  floating work visible to eligible team members. The first authorised Start
  claims that occurrence and records the actual starter in `started_by`.
- **Follow-up Supervisor** (`assigned_supervisor`), an active Kanban Supervisor
  within the Company/responsibility/workstation scope. Required when saving an
  active Time Interval/Calendar Schedule and before generating any new occurrence.

New occurrences copy these defaults; changing a Schedule does not rewrite open or
historical Tasks. Recurrence, overlap/skip policies, deadlines, checklist/dynamic
forms, verification and ERP action binding keep their existing behavior. Reporting
presets using Manual Request can remain without personnel if they never generate
an occurrence; an actual generated Task still needs a follow-up supervisor.

**Existing schedules require configuration after migration.** No supervisor is
invented from the schedule owner, last reviewer or ERPNext login. A due schedule
with missing/invalid personnel stays due and records **Standalone Task Assignment
Blocked** on its Schedule; it creates no Task and does not prevent correctly
configured schedules from generating. Set valid personnel, then use the normal
scheduler or Service Point workflow. Old open Tasks remain usable and show
Unassigned until a supervisor explicitly updates their responsibility.

### Assign an Ad Hoc task

The reusable Card has optional **Default Follow-up Supervisor**
(`adhoc_default_supervisor`). When blank, the launch form preselects the launching
Kanban supervisor. In both **Kanban Service Tasks** and paired **Mobile → My Tasks**,
review **Operator in Charge**, **Follow-up Supervisor** and any helpers. The named
supervisor is required before **Publish Assigned**; incomplete private drafts are
still allowed. The saved occurrence owns its selection; later Card changes do not
replace it. The supervisor is responsible for follow-up, rather than an exclusive
review right or an automatic right to perform the operator's work.

### Visibility and authorised changes

The Service Task Panel and Mobile show the operator and follow-up supervisor before
Start. Floating scheduled work stays visible in the pending team queue. Direct
assignments retain their existing priority over team-only Ad Hoc summaries. Floor
and paired-TV **Service Task Floor** profiles use the same occurrence provider:
keep **Assigned Operator** and **Assigned Supervisor** columns enabled, or choose
**Operator Responsibility Board** / **Supervisor Responsibility Board**. Supervisor
filtering uses the real saved assignment. Existing pairing stays valid; TV remains
read-only and never receives a personnel editor or private evidence contents.

A scoped Kanban Supervisor with **Can Verify Tasks** can choose **Change
Responsibility** on an open Task, from the Service Task Panel or Mobile My Tasks
(with View + Operate). Select replacements and enter a reason. A scheduled Task
may remain floating before Start; started work must retain a named operator.
Ad Hoc ownership and helper rules remain unchanged. Changes require the current
Task revision and are audited. Removing an operator/helper revokes their execution
access on the next server request; Company/responsibility scope still applies.

Scanner path: scan the exact KTASK ID, then `CFG:CMD:SERVICE_TASK_ASSIGN`.
Use `CFG:SELECT:1`–`CFG:SELECT:10` to choose operator/supervisor/helper/reason fields
and values, existing next/previous commands for pages, **CONFIRM** to submit and
**CANCEL** to return. The command is in the printable command-label catalogue and
Service Task Scanner Help. Touch users use the same controlled dialog.

### Assignment, actual actions and future points

The assigned follow-up supervisor **does not automatically change** when another
supervisor completes, verifies, rejects, cancels or bypasses work. Any other
properly scoped supervisor with the required existing permission may review;
independent verification still prevents self-review of one's own completion.
Actual employees remain distinct in `started_by`, progress actors and timestamps,
`completed_by`, `verified_by`, and `disposition_by`. No assigned person receives
credit merely because their name is on a Task.

`original_assigned_employee`, `original_assigned_supervisor` and
`personnel_snapshot_on` retain the initial recorded assignment. New scheduled Tasks
capture it at generation; Ad Hoc Tasks at publication. Originally floating work has
an empty original operator even after Start. A legacy Task's first controlled
reassignment records its current baseline with that timestamp, without claiming to
recover missing historical data. Existing Kanban Events retain actor/time, previous
and current assignment, action outcome, reason, and `actor_kanban_role`. These facts
support later reporting/scoring. This release calculates **no points, wages, bonuses
or payroll entries**. Cancelled/bypassed work remains distinct from successful work.

Use [Service Task responsibility acceptance](TEST_SERVICE_TASK_ASSIGNMENTS.md)
with test people and disposable Tasks. Deploy through the owner's normal migrate,
asset build, cache clear and restart. No new Python environment or media service is
needed; no existing Company, Employee or User Permission record is created or changed.


## Mobile Receive Stock — incoming transfers and supplier POs

The existing `/kanban-mobile` application now has a separate **Receive Stock**
(`panel = "Receive Stock"`) entrance. It reuses the Movement Manifest receipt,
Purchase Replenishment/PO receipt, ERP Command, ERP feedback and mobile operation
receipt workflows. The Logistics panel remains outbound-only. This extension
creates no additional ERP transaction type and requires no new Python environment.

All receiving switches default **Off**. Administrator setup:

1. **CFG Kanban Mobile Settings:** enable `allow_receiving` (**Allow Receive
   Stock**). Retain the existing private Kanban Terminal user and pairing.
2. Receiving Company's **CFG Kanban Permission Bridge:** enable
   `allow_mobile_receiving` (**Allow Mobile Receive Stock**). Native execution
   remains under its separate private ERP execution user.
3. **CFG Kanban Operator Profile → Personal Mobile Access → mobile_access**
   (**CFG Kanban Mobile Access**): choose the exact Company and **Receive Stock**.
   Open the row and enable `view_enabled`, optional `operate_enabled`, receipt
   types `receive_transfers` and/or `receive_supplier`, and separately
   `post_receipts` for final creation/submission. Operate requires View; posting
   requires Operate. Existing `post_dispatch` belongs only to outbound Logistics.
4. Keep active Company-scoped mirrored ERP roles in `erp_bridge_roles`, the
   incoming route's `receipt_responsibility` / **Supplier Receiving**, and current
   **Can Start** / **Can Complete** flags. Both mirrored rights and private
   executor native rights are checked. No ERP manager role is added to the
   employee; generic Desk forms/reports retain native permissions.
5. Reopen/unlock the paired app. Existing phones do not need a new invitation.
   `mobile_default_panel` and invitation/device Default Panel can select Receive
   Stock. Production remains unavailable through the personal mobile channel.

**Transfers:** choose an incoming **CFG Kanban Movement Manifest**. Same-Company
Goods in Transit and existing tagged intercompany handovers use their exact
native inward Stock Entry / Purchase Receipt. Direct Transfer already finishes
on dispatch. Scan allocated tags/containers with camera or an Enter-suffix wedge
scanner; registered tags turn green. Enter exact physical Stock UOM counts for
untagged internal-transfer lines; additional scans preserve these counts. A
mismatch stops confirmation and directs the operator to controlled reconciliation.
Recovery/reconciliation and stock corrections stay in their existing interfaces.

**Supplier POs:** choose a submitted open PO Item linked to a **Purchase
Replenishment** Kanban Cycle. Scan a Purchase Kanban Card, incoming Manifest,
receiving location Card, exact Cycle or PO number. Multiple eligible Cycles under
one PO remain separate choices. Enter Delivered/Accepted/Rejected in the displayed
Purchase UOM; the form shows its Stock UOM conversion and outstanding quantity.
Existing partial/full receipt, tolerance, rejection and QC rules apply. Ordinary
POs without a Kanban receiving Cycle remain in ERPNext; this is not a generic
Purchase Receipt editor. No supplier prices or arbitrary ERP fields are returned.

**Review and confirm receipt** uses the saved receipt basis and current Company,
rights, PO quantity and warehouse state. The server locks the exact Manifest or
Cycle/PO before posting. Changed inputs require refresh. Only the fixed native
receipt is permitted inside that worker operation; unrelated Purchase Receipts,
Material Receipts, Manufacture, returns and other stock posting remain blocked.
The screen shows the exact ERP receipt ID and submitted/draft status. A draft
never claims stock was received; office completes that existing ERP document.

A missing response retains **Check original request**. Use it before a new
submission; repeated request IDs share one original device-bound operation.
Interrupted workers require System Manager **Review Uncertain Mobile Work**,
which reads the exact native receipt/command and never replays stock movement.
Refresh after office submission to read native feedback. Pending private receiving
data is held in memory only, with no offline stock replay.

Setup matrix, permission checklist, test fixtures and native/device acceptance:
[TEST_MOBILE_RECEIVING.md](TEST_MOBILE_RECEIVING.md). This development increment
is not production acceptance; Package L1 same-Company Transfer Kanban remains
partially tested against its existing acceptance guide. Task assignment alerts are a separate
opt-in feature documented below.


## Mobile Phase 2 — Task Notifications

Personal paired devices can opt in to **new named assignments and reassignments**
for Service Tasks. This reuses `/kanban-mobile`, Employee identity, the existing
Task access rules, controlled Ad Hoc publication and scheduled Task creation.
No Employee ERPNext User, manager role or new User Permission is created.

### Setup controls

1. Owner installs `cfg_kanban/integrations/mobile_push_requirements.txt` in a
   separate Python 3.12 venv. Set site keys `cfg_mobile_push_python`,
   `cfg_mobile_push_private_key` (private PEM file), `cfg_mobile_push_public_key`
   (public VAPID key), and `cfg_mobile_push_contact` (`mailto:` contact). Keep
   Bench, Google, passkey and voice dependencies unchanged. Generate the signing
   key once with `mobile_push_helper.py --generate-key`; never put the private key
   in Git, a browser, an API request or a chat. The guide below has exact commands.
2. **CFG Kanban Mobile Settings → Check Task Notification Runtime** validates
   local isolation, key matching and sender SDK without contacting a push service.
   Keep Mobile/My Tasks enabled; then enable **Allow Task Assignment Notifications**
   (`allow_task_notifications`, default Off).
3. For approved Employees only, enable **CFG Kanban Operator Profile → Allow
   Personal Mobile Task Notifications** (`mobile_task_notifications`, default
   Off). System Manager controls changes. My Tasks View remains required in the
   existing Company mobile matrix; notification permission does not grant Operate.
4. **Pair Mobile Device** lists the administrative per-phone allowance,
   employee opt-in and subscription state. **Pause task alerts** clears that
   phone's subscription. **Allow task alerts** only restores eligibility; it
   cannot opt in for the employee. Device `task_notifications_allowed` defaults
   On, while `task_notifications_enabled` defaults Off.
5. On the employee's paired phone, open **Home → Task notifications → Enable task
   alerts**, then accept the browser/OS prompt. **Disable task alerts on this
   device** stops future sends without signing out. On iPhone/iPad, use the
   installed Home Screen app on iOS/iPadOS 16.4+ and pair within that app. A normal
   Safari tab and an installed app may not share pairing storage.

### Recipients, scope and safe opening

A published Task notifies its named `assigned_employee`, `adhoc_helpers.employee`
and `assigned_supervisor`, deduplicating an Employee with several roles. Each
eligible opted-in paired phone receives its own notice. A floating scheduled Task
can notify its named supervisor without inventing an operator. Existing tasks are
not broadcast merely because notifications are enabled. Draft saves, progress,
completion, no-op reassignment and taking an unassigned scheduled task do not
create assignment alerts. This increment has no overdue reminder/escalation rule.

The lock screen shows only a fixed **CFG Kanban task update** message. Task names,
instructions, Company, personnel, evidence and media URLs are excluded from the
push payload. Opening passes an opaque notice pointer through the existing fixed
mobile operation worker; current pairing, Employee, Company, channel and exact
Task access are checked again before returning a Task reference. A locked phone
must unlock first. Removing/replacing an assignment invalidates its old notice.
Alerts never start, acknowledge, progress, complete or post stock for the user.

Clicking an alert focuses the open mobile app rather than replacing it. Unsaved
forms, active recordings, uploads and pending requests keep the task update in a
separate banner. The employee chooses **Open task notification** when safe; the
existing discard confirmation and busy guards remain. Normal My Tasks refresh and
shared scanner-terminal identities remain independent of notifications.

Explicit Sign out pauses future sends until the pairing is unlocked again; an
expired short operating session alone does not end the phone's opted-in pairing.
Revocation, replacement, Employee/profile deactivation, Company removal and
administrative device pause prevent future sending. A generic alert already
accepted by a browser provider or displayed by the OS cannot be reliably recalled;
opening it still checks current access.

### Delivery and retention

`CFG Kanban Mobile Task Event` captures assignment metadata in the Task transaction.
After commit, long-queue workers create device-bound `CFG Kanban Mobile Task Notice`
records and invoke the isolated sender. A minute scheduler recovers pending events
and eligible queued work. Unique event/device keys and locked state transitions
prevent ordinary duplicate submissions; provider-busy retries reuse one notice ID
and notification tag. Only explicit 429/503 rejections have bounded retries (three
attempts); uncertain network/worker outcomes are **Unknown**, never blindly replayed.
**Accepted** means the push provider accepted the request, not that the phone
received it or the employee read/acknowledged/completed the Task. `opened_on` is a
separate application-open audit fact, not confirmation of work.

**Task Alert Expiry (Minutes)** (`task_notification_expiry_minutes`) defaults to
60, supported 5–1440. Provider TTL is five minutes; a phone offline beyond that may
never display its alert. Notification Event/Notice metadata remains under the site's existing audit and
backup policy; this increment does not automatically delete those records.
Encrypted subscriptions are stored only on their controlled Mobile Device; no
business payload is cached offline. Notification delivery depends on device/OS,
network and browser settings, so My Tasks remains the authoritative current queue.

Exact setup, sample tasks and separate live/device acceptance record:
[TEST_MOBILE_TASK_NOTIFICATIONS.md](TEST_MOBILE_TASK_NOTIFICATIONS.md).


## Process Synchronization Board — permanent production resources

This is another view in the same **CFG Kanban Dashboard Profile** architecture as
**Sales Order Delivery Queue** and **Service Task Floor**. It monitors reusable physical
resources and their independent material occupancies. It does not create a second Work Order,
start an operation, approve QC or post ERP stock.

### Set up the filling/consuming pilot

1. On one Production Master, configure the existing matched **Fill Hopper / Consume Hopper**
   Operation Profiles: `production_material_mode = Skip WIP Transfer`, incremental output,
   `material_run_control = Required Before Progress`, the same production WIP warehouse,
   filling **Digital Quantity Handoff** to its consuming operation, and consuming
   **Minimum Qty Available** from that filling operation. Use one real submitted Work Order
   with sufficient Job Card demand. Release new runtime allocations to capture changed settings.
2. In **CFG Kanban Process Task Profile**, explicitly set `task_scope = Resource Cycle`
   for a controlled QC test with a unique `task_key`, named responsibility, linked operation,
   approved test/specification and optional independent verification. Disable validity reuse.
   Existing `Production Cycle` scoped QC remains unchanged and may still block the whole Cycle.
3. As System Manager, create **CFG Kanban Production Resource Type** (`type_name`, `active`,
   `shape`), then four **CFG Kanban Production Resource** records. Each links a distinct empty
   **CFG Kanban Handling Unit**: Reusable Container, Production Output Container role, correct
   Company/warehouse, Active identity and Released quality. Logistics/WIP-bin roles keep
   their original workflows. Do not register loaded stock or open-manifest containers.
4. Configure `resource_name`, `resource_type`, `company`, `kanban_master`, unique `handling_unit`,
   `capacity`, `capacity_uom`, `filling_operation`, `consuming_operation`, `require_qc_release`,
   `qc_task_key`, `allow_partial_withdrawal`, `require_empty_confirmation`,
   `require_cleaning_before_refill`, `resource_sequence`. Optional placement: `asset`,
   `physical_location`, `production_line`, `workstation`, `responsible_department`.
   Capacity conversion needs an explicit positive Item UOM factor. Balance uses Item Stock UOM.
5. **Print Permanent Resource QR → Print Permanent QR** prints its `CFG:RESOURCE:<PRSC name>`
   label. Initial readiness requires physical Empty Confirmation and any configured cleaning;
   registration does not imply the physical resource is ready. Current state/occupancy/balance
   fields are controlled, including from generic DocType forms.

### Operator, QC and supervisor workflow

On the **Production Operator Panel**, use **Operator Tools → Production Resources**, or scan
`CFG:CMD:RESOURCE_CONTROL` then the permanent Resource QR. The dialog resolves current contents
and permits only actions authorized for the active Employee's Company, operation/workstation
and action permissions. Individuals need Employee-based operator profiles and valid sessions;
the underlying terminal's established ERP production permissions remain in force.

Manually scan the filling Process Card. Eligible resources appear without starting work.
Choose one in **Start Material Run**, scan the actual material sources/quantities and Confirm
its reservation. **Start Operation** is separate and manual. Report actual production output;
positive fill creates an independent **CFG Kanban Resource Cycle** and controlled Process Task.

QC scans the same physical Resource QR and opens its **Current Occupancy QC**. Existing Start,
result, evidence, Verify and authorized Retest actions apply to that exact material instance.
The QR opens that original Task even if the filling Card has moved to a newer Cycle. Resource
QC forms accept numbered visible fields, scanned values, Confirm/Cancel and Next/Previous Material
Choices for longer forms. QC Result uses Pass/Fail (or permitted Conditional Release), checklist
fields use 1/0, numeric fields use their value. Private media requests repeat the same scope check.
No previous fill approval is inherited. Packaging chooses only current released contents,
from the owning Work Order, and reports actual withdrawals. Partial use leaves material occupied.
Job Card completion is not empty confirmation. At zero balance, Confirm Empty and then cleaning
as required; the next fill creates another occupancy and fresh QC.

The printable Operator command-label catalogue and Scanner Help include:

- `CFG:CMD:RESOURCE_CONTROL` and `CFG:CMD:RESOURCE_QC`.
- `CFG:CMD:RESOURCE_EMPTY`, `CFG:CMD:RESOURCE_CLEAN`, `CFG:CMD:RESOURCE_DISCREPANCY`.
- Supervisor `CFG:CMD:RESOURCE_HOLD`, `CFG:CMD:RESOURCE_RECONCILE`,
  `CFG:CMD:RESOURCE_OUTFLOW`, `CFG:CMD:RESOURCE_DISPOSE_QC`.

Inside the dialog use numbered `CFG:SELECT:1`–`10` or the explicit action command,
`CFG:QTY:MATERIAL:<quantity>` (explicit `CFG:QTY:MATERIAL:0` for empty), scan a reason and
`CFG:CMD:CONFIRM`. Outflow choices are 1 Sample / 2 Loss / 3 Reject / 4 Residual. Counts use
the displayed balance UOM. `CFG:CMD:CANCEL` safely returns scanner focus. A selection or scan
alone does not reserve, withdraw or approve material. Touch uses the same server endpoints.

Wrong unstarted reservations use existing Material Run recovery. A discrepancy blocks use;
Supervisor hold clearance requires verified count and authoritative evidence to agree.
There is no manual quantity add-back. Samples/losses/rejects/residuals append existing WIP
Rejected evidence once and reduce the original fill balance, without another ERP Stock Entry.
Fully disposed unconsumed failed material can have QC closed as **Disposed**, with independent
approval and retained actual result; it is never represented as a Pass. Resolve native ERP loss
and correction requirements through the owning production workflow. Breakdown uses Maintenance
Hold. Replacement equipment gets a new permanent identity; history is retained.

Existing Production Cycle holds remain authoritative, including a failed hopper's hold on
other occupancies sharing that source Cycle. Normal completed source Card Cycles may leave valid
released WIP for their still-open Work Order; cancellation/closed Work Orders require recovery.
Top-up, mixing, moving dedicated contents to another resource/Work Order and arbitrary UOM/yield
conversion are not implemented. Incompatible or unprovable recovery remains blocked for office review.

### Dashboard Profile and paired TV settings

Create a Dashboard Profile with `view_type = Process Synchronization Board`, required `company`
and `access_mode = Read Only`. Use `sync_master`, `sync_production_line`, `sync_resource_type`
and optional enabled **CFG Kanban Dashboard Resource** rows in `sync_resources` to select/order
resources. Profiles are capped at 50 resources. The pilot uses `sync_layout = Resource Tiles`,
`sync_tiles_per_page = 4`, `sync_tile_columns = 2`, `sync_text_scale = 100`, and
`refresh_interval_seconds = 5`. Other layouts are Horizontal Rows, List and Process Stages;
`sync_sort` supports Resource Sequence, Next Action Priority and State Age.

`sync_columns` reuses **CFG Kanban Dashboard Column** visibility/order/weight/alignment/format.
Core Resource Name, Current Status and Next Action remain visible. Other approved columns show
resource type, reported quantity/capacity/percentage, Batch, current actor/operation/department,
QC status, state/wait age, blocking reason, occupancy, Work Order and location. Percentages are
reported material balances, not sensor readings. No personnel contacts/private QC evidence is exposed.

**Reset Default Columns** initializes columns. **Load Pilot Status Rules** populates editable
**CFG Kanban Resource Display Rule** rows in `sync_rules`: `resource_status`, `display_label`,
`display_colour`, `next_action`, `responsible_operation`, `display_priority`, `warning_minutes`,
`critical_minutes`. Lower priority numbers sort first. Rules only change appearance; actual state
always remains visible. Built-ins: blue Available, yellow Filling, purple QC/verification, green
Released, teal Consumption, orange Empty/Cleaning, red Holds/Reconciliation, grey Unavailable.
Warnings are text/outlines rather than colour alone or flashing.

Use **Open Saved Screen** for Kanban Floor. In **Kanban Display Manager**, assign this profile
to a browser-paired display at `/kanban-display`. Company/approver permissions, device revocation,
heartbeat, auto-reconnect and readonly TV credentials remain unchanged. Different area profiles
can prioritize Filling, QC or Packaging using rules, while sharing the same real source data.

One bulk provider shares cached facts by effective user/profile/filter scope, with two-second TTL,
after-commit invalidation and native permission checks on every hit. Five-second pilot polling is
jittered. Default stale readiness clears after 12 seconds, counting cache age and request time;
failed refresh clears immediately. Refresh may be configured 5–300 seconds, but freshness is capped
at 30 seconds, so very slow polling intentionally has blank stale periods. Validate actual server
load before enabling five-second refresh on many displays.

Follow the technical specification and shareable four-hopper acceptance checklist in
[PROCESS_SYNCHRONIZATION_BOARD.md](PROCESS_SYNCHRONIZATION_BOARD.md). Offline tests are development
evidence; real SQL concurrency, native production/ERP reconciliation, scanner-only fullscreen and
actual paired-TV acceptance must be recorded on the deployed revision.

## Take & Return — shared Service Task Panel office pilot

Package 1 tracks an individually identified reusable object such as an office key.
It creates **CFG Kanban Custody Loan**, not a Service Task, Handling Unit, customer
return record or stock transaction. The entry point is **Service Task Panel**
(`/app/kanban-tasks`) → **Take & Return**, or its dedicated permanent item QR.
Scanning only reads the item. Every custody mutation needs a reviewed confirmation.

As Administrator, or an account with native CFG Kanban System Maintenance access,
enable **CFG Kanban Settings → Take & Return Pilot → Enable
Take & Return** (`enable_take_return`, default off), keeping the application's
`enabled` flag on. Open **CFG Kanban → CFG Kanban Setup and Permissions → Cards and
Service Task Setup → Take & Return Items** to maintain **CFG Kanban Custody Item**.
No extra Python environment or media service is needed for this package.

| Item configuration | Internal fields / behavior |
| --- | --- |
| Permanent identity and scope | `item_reference`, `display_name`, `card_type` = Shared Item Loan, `company`, `active` (default off), optional same-Company `asset`, `home_point`. Company/reference are immutable after registration. |
| Eligible borrowers | `borrower_responsibility` OR `borrowers.employee` in **CFG Kanban Custody Borrower**. |
| Custodians | `custodian_employee` OR `custodian_responsibility`. A custodian may issue to another eligible Employee and receive physical returns. |
| Scoped supervisors | `supervisor_responsibility`, Kanban Supervisor role and profile `can_override` for exceptions. `supervisor_can_receive` is a separate explicit opt-in. |
| Return policy | `return_policy` = Custodian Confirmation or Self-service Return; `allow_return_report` controls the borrower's optional office hand-in report. |
| Self-service home check | `require_home_scan` and `home_location_card`: an existing active, unblocked, same-Company **CFG Kanban Card** of type **Location Card**. |
| Due rule | `due_policy` = Fixed Minutes or No Deadline; `due_minutes` is a positive whole number up to 525600. No automatic shift-end deadline is inferred. |

Use active Employees/profiles and active Responsibilities. The current Employee's
Company (or explicit current Company-scoped Kanban Authority) and the terminal's
native Company restrictions apply on every request. Checkout requires profile
`can_start`; return/report require `can_complete`. Native ERP manager roles, QR
possession and Administrator development proxy do not grant floor custody authority.
No Employee User Permission records or roles are created for borrowers.

Save, then use **Custody → Print Item Label** with **CFG Take and Return Label**.
This native A6 format shows the reference, neutral display label, type and QR without
holder details. Reprints retain the identity. **Replace Compromised QR** requires a
reason, revokes the old QR, and preserves any open loan/history. These setup/print
controls use System Manager and native Company permissions. Prefer neutral key
labels over confidential room or security descriptions.

**Take** creates one `KCLN-…` loan recording borrower/holder, issuing Employee,
timestamps, `due_on`, `initial_due_on`, and immutable `policy_json`. An authorized
custodian can choose the borrower; ordinary borrowers issue only to themselves.
The `return_policy`, home point/Location Card, return-report option and custodian
scope are copied onto that loan, so later setup changes affect future checkouts.

For office receipt, **Report Returned** changes the loan to **Awaiting Return
Confirmation** without releasing it. The custodian physically receives it and
uses **Confirm Return**; a prior borrower report is optional. Record a known
hand-in Employee or honestly leave it unknown. `accepted_by` identifies the
receiver separately from holder, issuer and optional `handed_in_by`. A self-service
return belongs to the current borrower and enforces the Location Card saved on
that loan when required.

The initial **My Open Loans** view is Employee-specific. **Available Items** serves
eligible borrowers/custodians. Custodians/supervisors have **Open Loans**, **Overdue**,
**Awaiting Return Confirmation** and **Unavailable**, with exact Company/home-point
filters. Permitted holder, checkout, deadline and latest-action facts are displayed.
Other eligible borrowers see availability without another person's loan/history.
Overdue is calculated alongside open status, including reported/held loans; no
deadline means no overdue flag. Lists refresh every ten seconds when safe, with
confirmation, typing, camera, scroll and operator-switch safeguards.

**Mark Lost / Missing** and **Mark Damaged** require scoped supervisor Override and
a reason, hold the item Unavailable, and retain its open holder. **Found / Return
to Service** requires physical verification and an explicit choice to keep the loan
or confirm physical return; closing also requires receiving authority. A return
can close the loan while leaving a hold in place for later recovery. **Correct Due
Time** preserves the initial deadline; **Reassign Loan Custodian** records the
effective named custodian and reason while retaining the original policy. A saved
custodian responsibility still grants its members access. Items/history cannot be
deleted, and an open loan blocks deactivation.

**CFG Kanban Custody Event** is the immutable action/configuration audit, also linked
to **CFG Kanban Event**. Raw QR and session credentials are excluded. Item state
and QR changes cannot be made by direct form/API edits. Loan/Event writes use only
the controlled service. Floor APIs are fixed authenticated POST methods under
`cfg_kanban.api.custody`; native DocType/report visibility remains System Manager.
One per-item lock and a unique `open_item_key` fence active custody. Confirmations
bind item, expected loan/version, actor and stable request ID. A replay recovers
the old receipt and separately projects current custody, never returning a later
loan accidentally. After a lost response use **Check Last Request** before a new
confirmation; the browser retains a scoped receipt reference, not the action's
payload or credentials. Shared reads are batched and authorization caching is
limited to the current request, so revocation is rechecked on the next request.

Print **Take and Return Custody** commands in **Scanner Help → Print Command
Labels**. `CUSTODY_OPEN`, `CUSTODY_MY_LOANS`, `CUSTODY_TAKE`, `CUSTODY_REPORT_RETURN`,
`CUSTODY_RETURN`, `CUSTODY_HISTORY`, `CUSTODY_LOST`, `CUSTODY_DAMAGED`,
`CUSTODY_RECOVER`, `CUSTODY_CORRECT_DUE`, `CUSTODY_REASSIGN_CUSTODIAN`,
`CUSTODY_FIELDS`, `CUSTODY_CLEAR_FIELD`, `CUSTODY_RETRY` and `CUSTODY_READBACK` use
the `CFG:CMD:` prefix. `CFG:SELECT:1`–`CFG:SELECT:10` choose numbered items, actions,
inputs and values. General `CONFIRM`, `CANCEL`, `NEXT_MATERIALS` and
`PREVIOUS_MATERIALS` finish/dismiss or page choices. For non-Select inputs, select
the field then scan its value and Enter. Touch and camera use the same workflow.

See [exact sample setup and scanner steps](USER_GUIDE_TAKE_AND_RETURN.md) and
[T01–T12 / E01–E07 acceptance](TEST_TAKE_AND_RETURN_CARD.md). Real SQL concurrency,
native permissions, physical hand-in, label printing and scanner-only fullscreen
acceptance are pending on a deployed revision. Recipient-confirmed handover is
described below. Employee Assignment is added in Package 3A. Kits,
repair/calibration, reservations, customer returnables
and media are later packages, not selectable features of this pilot. No ERP stock,
asset accounting, Google or existing customer-return flow is changed.

### Paired My Tasks custody — mobile extension

The paired app at `/kanban-mobile` offers **My Tasks → Take & Return** using those
same Items, Loans, Events and printed QR identities. Keep **CFG Kanban Mobile
Settings → Enabled / Allow Tasks** (`allow_tasks`) on; the active Operator Profile
must have **Personal Mobile Enabled** (`mobile_enabled`) and a paired Company
**My Tasks / View** row in `mobile_access`. **Operate** is additionally required
for custody mutations and people-selection forms. Start/Complete/Override, actual
borrower/custodian/supervisor assignment and current Company restrictions remain
authoritative. No new panel, ERP manager role, executor or Python environment is added.

The phone identifies the paired Employee, not a shared-terminal badge. It uses
camera/manual QR lookup, a separate action confirmation, scoped lists/history and
**Recent custody requests**. A mobile loan blocks shared-terminal checkout and a
return on either channel closes that exact loan. Read-only mobile access masks
actions and is enforced server-side.

Fixed operations are `custody_list`, `custody_context`, `custody_history`,
`custody_people`, `custody_perform`, `custody_receipt` and `custody_requests` in the
existing mobile queue. Only `custody_perform` is a write. It delegates to the
existing custody transition with a device-bound server request key. Item/home QR
inputs are normalized before encrypted queue storage; caller identity/ERP methods
are never delegated. Fresh result projection uses the private terminal's Company
restrictions without changing the HTTP user or generic DocType permissions.

Completed receipts are rebuilt from native custody under current pairing/profile/
Company/item access, even after cache expiry. **Check original request** and
recent request reopening never repeat the business write; original outcome and
current custody are shown separately. No private payload or response is cached
offline. Existing mobile review still handles interrupted Needs Review requests.

Follow [mobile setup and operation](USER_GUIDE_MOBILE_TAKE_AND_RETURN.md) and record
M01–M12 in the custody acceptance guide. Package 2B adds the handover described
below. Actual phone/passkey/camera, SQL concurrency and deployment acceptance
remain pending.


### Package 2B — recipient-confirmed Shift Handover

Use the existing **CFG Kanban Custody Item**, QR, Company, borrower/custodian scope
and **Take & Return** entry in both shared Service Task Panel and paired My Tasks.
No extra Python environment, media setup, ERP role, User Permission or separate
Loan is created for a handover. This is development implementation; deployed
acceptance is recorded separately.

On an Available Item, select primary **Card Type = Shift Handover**, or keep
**Shared Item Loan** and check **Allow Shift Handover** (`allow_shift_handover`).
The primary Shift Handover type forces that checkbox on. Set **Handover Acceptance
Window (Minutes)** (`handover_expiry_minutes`, default 30, whole range 1–1440).
The Item form's **Recipient-confirmed Shift Handover** section supplies these
fields. Existing open Loans remain on their saved rules: enable before a fresh
checkout, or physically return/reissue an old loan. New Loans save
`handover_enabled` and `handover_expiry_minutes` along with their original policy.
Open custody blocks primary-type changes, retirement and removal of an enabled
handover workflow. The permanent QR stays valid when an Available Item's type is
changed; reprint its human-readable label.

The current eligible holder with Complete authority selects **Propose Shift
Handover**, one eligible active incoming Employee with Start authority, optional
`condition_note` and neutral `handover_reference`. No shift or vehicle action is
triggered by that text. The service creates **CFG Kanban Custody Handover**
(`KCHV-…`), linking the exact Item, Loan and Company; the Loan's `pending_handover`
identifies it. Stored statuses are Pending, Accepted, Rejected, Cancelled and
Expired. The proposal saves `from_employee`, `to_employee`, `proposed_by`,
`proposed_on`, `expires_on` and `due_on_snapshot`. One unique nullable
`open_item_key` permits only one pending request per Item.

**Incoming Handovers** lists requests addressed to the signed-in/paired Employee;
its count also appears on lists. **Pending Handovers** is limited to current
custodians/supervisors. The request shows named parties, condition/reference and
acceptance expiry without changing the Item's **On Loan** status. Other eligible
borrowers receive a generic pending indicator, not these private details.

Only the named incoming Employee can **Accept Shift Handover**. They must scan
**This Item's Permanent QR** and check physical receipt in the confirmation form;
lookup alone never accepts. Acceptance checks the server clock, active profile,
Company/item eligibility, Start authority, exact Loan/request/version, QR and
physical confirmation under the same Item/Loan/Request locks. Paired mobile also
requires My Tasks Operate. The private mobile worker receives a server-normalized
scan marker bound to the exact Item revision and request, never the raw QR in its
encrypted Job. Public requests cannot supply that marker.

Acceptance changes only `holder` on the same open Loan and records
`accepted_by`, `accepted_on`, `physical_verified` and resolution facts on the
Handover. Original borrower, issuer, issue time, current/initial deadline and
return-policy snapshot are retained. The new holder sees it in My Open Loans;
the outgoing holder's old receipt stays historical and cannot move it back.

The recipient can reject with a reason. The outgoing holder, completing custodian
or scoped Override supervisor can cancel with a reason; neither operation moves
custody. Ordinary Return/Report Returned is blocked while a proposal is pending:
resolve it, then use the existing physical-return policy. Lost/damaged supervision
atomically cancels the proposal with audit and retains the accountable holder.
Expired acceptance is refused immediately at the server deadline. Named parties,
custodians/supervisors can **Record Handover Expiry**; the background five-minute
`custody_handover.expire_due` job resolves at most 100 due requests per run,
committing/auditing each Item independently. It never accepts, returns or changes
a holder. While awaiting that cleanup, the display marks the pending request
expired and offers no acceptance.

The existing command catalogue and Scanner Help include
`CFG:CMD:CUSTODY_HANDOVER_INCOMING`, `CUSTODY_HANDOVER_PROPOSE`,
`CUSTODY_HANDOVER_ACCEPT`, `CUSTODY_HANDOVER_REJECT`, `CUSTODY_HANDOVER_CANCEL` and
`CUSTODY_HANDOVER_EXPIRE` (all commands use the `CFG:CMD:` prefix). Confirmations
retain numbered field/value choices, retry/readback, focus restoration and
operator-switch safeguards. Lists refresh only when safe; an open form/camera is
not replaced. Original handover outcomes appear separately from current custody
in both receipt viewers. Former holders retain their own relevant history, not
later unrelated transactions. No photo/audio, offline posting, automatic shift
handoff or stock/asset accounting is added.

Follow [the exact Package 2B setup and cross-channel test](USER_GUIDE_CUSTODY_HANDOVER.md).
H01–H16 include real two-device MariaDB races, recipient/scanner checks, expiry,
Company/device revocation, old-loan policy, mobile/terminal parity and regression.
Before broader CFG Kanban production go-live, separately complete the partially
tested [Package L1 Transfer acceptance gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).


### Package 3A — Employee Assignment

**CFG Kanban Custody Item → Card Type = Employee Assignment** adds named issue,
recipient acceptance, review/return follow-up and physical recovery to the same
permanent QR, **CFG Kanban Custody Loan** and immutable Event engine. It is
available in **Service Task Panel → Take & Return** and paired **My Tasks → Take
& Return**. No additional ERP role, Employee User Permission, Python environment
or media storage is required. Native forms/reports retain existing permissions.
The Loan's native Card Type Select now includes Shared Item Loan, Shift Handover
and Employee Assignment; Item/Loan state Select options cover the released
lifecycle so primary Shift Handover also passes native validation.

The Item's **Employee Assignment Policy** section supplies
`assignment_review_days` (**Default Review Interval (Days)**, default 90, 1–3650)
and `assignment_acceptance_minutes` (**Assignment Acceptance Window (Minutes)**,
default 1440, 1–10080), all whole positive values. The shared due/return policy
section is hidden for this type. Assignment Loans always use Custodian
Confirmation with no shared `due_on`. Optionally enable `allow_shift_handover`
before issue; the saved flag controls handover of an accepted assignment.

A currently scoped custodian with Start chooses **Issue Employee Assignment**,
one eligible active named recipient with Start, a required future **Review Due**,
optional future **Planned Return By**, and required **Issue Condition / Included
Accessories**. The server opens one fenced Loan in **Awaiting Assignment
Acceptance**, with the issuer as accountable `holder` and the intended recipient
as original `borrower`. It saves the issuer/time, condition, policy snapshot,
`assignment_acceptance_due_on`, `assignment_review_on`,
`assignment_initial_review_on`, `assignment_planned_return_on` and
`assignment_initial_return_on`. The Item is reserved immediately. Repeat scans,
request replay and competing channels cannot open another issue/loan.

Only the named recipient may **Accept Employee Assignment**, using a fresh scan
of that Item's current permanent QR and explicit physical receipt. The same Loan
becomes **Assigned** with the Employee as `holder`. Actual acceptance is recorded
in `assignment_accepted_by` / `assignment_accepted_on` separately from original
issuer/time. Shared and mobile identity, Company, borrower eligibility, Start,
exact Loan/revision, QR and expiry are checked on the server. Paired My Tasks
Operate is additionally required. The private worker uses the existing trusted
scan marker rather than storing raw QR input in the queued acceptance payload.

New views are **My Assigned Items**, **Assignments Awaiting Me**, **Active
Assignments**, **Review Due** and **Return Overdue**. Personal rows use effective
holder/recipient identity; broad follow-up views require custodian/supervisor
scope. The pending-acceptance count appears on lists. Inactive Employee/profile
holders remain visible for authorised custody follow-up. Employee names and
minimal status facts are batched; no HR contact/pay data is exposed. Assignment
rows remain outside Shared My Open Loans/Overdue. Review Due is a separate
indicator at/after the review timestamp. Return Overdue requires an explicit
planned-return date in the past; undated assignments have no return deadline.
Neither indicator changes lifecycle state or custody automatically.

**Record Assignment Review** requires a completing custodian or scoped Override
supervisor, a review note/reason and a future next date. It saves
`assignment_last_review_by`, `assignment_last_review_on`,
`assignment_last_review_note` and the next review date. Its suggested next date
uses the interval saved on that Loan's policy. **Correct Assignment Dates** is a
scoped Override action requiring a reason; blank planned return explicitly removes
it, while Review Due remains required. Events retain old/new dates, actor/reason
and immutable initial dates. Routine review is blocked while the Item is held.

**Request Assignment Return** records reason and actual requester/time, changes
status to **Return Requested**, and retains the current holder. It is allowed for
the holder with Complete, a completing custodian or scoped Override supervisor.
A receiver with Complete then uses **Receive Assigned Item**, enters required
received-back condition, confirms physical receipt and optionally identifies the
known hand-in Employee. A prior request is optional. This closes only that Loan;
existing holds remain until controlled recovery. A departed holder can be named
as hand-in actor on their exact saved assignment without granting them access.

Rejection by the recipient, cancellation by a completing custodian/scoped
Override supervisor and expiry record `assignment_decision`,
`assignment_decided_by`, `assignment_decided_on` and reason. They leave **Awaiting
Assignment Recovery**, with the issuer still accountable. Acceptance is refused
at the server deadline independently of scheduler timing. The five-minute bounded
`custody_assignment.expire_due` job records system expiry and recovery status;
it never releases custody. The explicit expiry action gives the same physical
result. **Recover Unaccepted Assignment** requires receiving authority/Complete,
physical verification, condition, reason and a truthful **Never Handed Out** or
**Physically Received Back** disposition before closing the Loan. No reject,
cancel or timeout is treated as proof that the office has the object.

Existing lost/damaged supervision retains accountability and blocks acceptance.
Found/Return to Service keeps an Assignment Loan; the dedicated assignment
recovery/receipt records condition when closing it. An open assignment blocks
retirement and primary-type changes. Enabled recipient-confirmed Shift Handover
works from **Assigned** on the same Loan, retaining original assignee, issue,
acceptance, review and planned return. Resolve pending handover before review,
recall or receipt. Return Requested cannot begin a handover.

Scanner commands and the printable **Take and Return Custody** catalogue use
`CFG:CMD:CUSTODY_ASSIGN_` plus `ISSUE`, `ACCEPT`, `REJECT`, `CANCEL`, `EXPIRE`,
`RECOVER`, `REVIEW`, `DATES`, `REQUEST_RETURN`, `RECEIVE`, `MY`, `INBOX`, `ACTIVE`,
`REVIEWS` or `OVERDUE`. Use numbered input/value choices and existing
Confirm/Cancel/field/page/readback commands; date text is site-local without a
timezone suffix. Forms preserve frozen retries, identity switching, safe refresh,
scroll and focus rules. Phone camera fills the required acceptance Item scan.

See [exact setup/operation](USER_GUIDE_EMPLOYEE_ASSIGNMENT.md) and
[A01–A16 acceptance](TEST_TAKE_AND_RETURN_CARD.md#package-3a--employee-assignment-acceptance).
Kit Loan, Repair or Calibration, Reservation, Customer Returnables, custody media,
push notifications and offline posting remain separate work. This slice posts no
ERP stock or asset accounting. Live MariaDB races, real device pairing/cameras,
scanner/printer, native permissions and deployed acceptance remain pending. The
independent partially tested [Package L1 Transfer gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md)
still applies before broader production go-live.


### Take & Return — direct Item and home Location scans

In shared **Service Task Panel → Take & Return**, scan the permanent Item QR to
open its current custody from the list; `CFG:SELECT:n` remains an alternative.
In **Confirm Return** for a home-scan-required Self-service Loan, scan the saved
Location Card's printed UUID or QR directly into the Confirmation Scanner. There
is no need to select the Home field by number first. Scanning into the Home data
field and pressing Enter also verifies that identity without submitting a return.
The field resolves to the saved Location Card's native ID; this is expected even
when its printed UUID was scanned.

Scan **CFG:CMD:CONFIRM** or click the confirmation button after checking the item
is physically returned. A scan alone never closes a Loan. Scanning the same Item
QR while the sheet is open acknowledges that exact Item and preserves the sheet.
A different Item/Location warns immediately, clears invalid scan inputs and
requires a correct rescan or Cancel; it cannot silently replace the target.
Explicit cancellation discards late verification replies. Frozen write retries
retain their original inputs. Item QR scans arriving during a safe list refresh
are retained until the read finishes; actions wait for that Item lookup.

Item/home identity parsing accepts an optional standard AIM scanner prefix such
as `]Q3`, UUID hexadecimal case variants, and existing Location Card ID/number/QR/
UUID aliases. Known Location Card URL forms also resolve. Opaque non-UUID custom
codes keep exact matching. All location checks still bind the active, unblocked,
same-Company **Location Card** saved on that exact Loan; they do not infer the
home from another location or weaken owner/Company/Complete permissions.

`cfg_kanban.api.custody.scan_confirmation` is a fixed authenticated POST read
endpoint scoped to the current Employee, action, Item, expected Loan and Item
revision. It returns only the verified input/canonical saved Location reference
for the open form and creates no custody/audit transaction. A record ID cannot be
exchanged for an acceptance Item QR. The final `perform` action independently
rechecks all state and permission rules. Paired mobile uses the same saved-home
validator before queue normalization; raw UUIDs are not retained in its Job.
The service panel routes scans to the active custody dialog before its ordinary
Service Card/credential fallback, retaining explicit operator-URL identification.
When custody closes, normal Service Location scanning resumes.

After deploying this fix, reload the Service Task Panel to load the updated
page/script. Test R01–R08 in
[the custody acceptance guide](TEST_TAKE_AND_RETURN_CARD.md#direct-return-scanning-regression).
Real USB/Bluetooth scanner and site/browser acceptance remain required. No Item,
Location or Loan records need to be recreated, and no permission or Python setup
change is needed.


### Take & Return — Home Point Contents in Logistics

Create a **CFG Kanban Card** with `card_type = Location Card`,
`location_purpose = Take & Return Home Point`, a unique `card_number`,
`location_reference` such as **Office Key Drawer**, and `location_company`.
The server copies the selected Company into `company`; it cannot change once
established. A box, drawer or hanger board requires neither a Kanban Master nor
an ERPNext Warehouse. Leave `current_warehouse` blank for these points.
**Print Kanban → Print Home Point QR** reuses **CFG General Service Location Card**
with a home-point heading and Logistics instruction. Its permanent QR/UUID is the
normal Location identity; do not print a custody Item QR on the home point.

On each **CFG Kanban Custody Item**, choose that exact `home_location_card` and
retain a useful `home_point` label. The Link is visible for both shared-loan return
policies. `require_home_scan` still applies only to **Self-service Return** and is
not required merely to display contents. Setup validates an active, unblocked,
same-Company Location Card even when mandatory return scanning is off.
Existing linked General Service/warehouse/dispatch/receiving Location identities
also work; their existing operational view remains available alongside contents.

Open **Kanban Logistics**, identify the operator, and scan the point's printed
QR, UUID or Card Number in lookup mode. Standard AIM prefixes, uppercase/compact
UUID forms and existing Location Card URL aliases resolve. An identity matching
multiple different Cards is refused. **Home Point Contents** shows the Item
reference, label, workflow, stored lifecycle status, overdue indicator, due time,
home label and permitted holder name. Rows and totals include only this Employee's
authorized items. Other borrowers cannot see a different holder's identity.
Company restrictions and the validated Employee session apply on every request.
No Item QR secrets, action controls, native ERP form links, private media or
accounting data appear in this projection.

This is recorded home allocation and custody status, not a physical count or a
stock balance. **Awaiting Return Confirmation** remains outstanding. Scanning the
point, paging or refreshing does not take/return an item, close a Loan, post ERP
stock, create audit transactions or verify physical presence.

The existing 15-second Logistics safe-refresh loop rechecks contents independently
of stock changes. It preserves dialogs, transaction scan mode, scroll and focus;
late replies cannot restore data after another point/Employee is selected.
A failed contents/access check clears stale contents without clearing the operator
login. The authenticated POST read endpoint
`cfg_kanban.api.custody.home_point_contents` uses `location_card` and
`operator_session_token`; background reads do not renew idle session activity.
The list is limited to 1,000 candidate items per point and batched through the
existing custody projection. Divide larger points instead of silently truncating.

Touch **Refresh Contents**, **Previous**, **Next** or **Clear View**, or print/scan:
`CFG:CMD:CUSTODY_HOME_REFRESH`, `CFG:CMD:CUSTODY_HOME_PREVIOUS`,
`CFG:CMD:CUSTODY_HOME_NEXT`, `CFG:CMD:CUSTODY_HOME_CLEAR` from the existing
**Take and Return Custody** command catalogue. Pages contain at most 20 rows.
These commands operate only on an open home-point view in lookup mode. Rescanning
the physical point is also a read-only refresh. Real scanner-only kiosk acceptance
remains required after deployment.

An open Loan retains its saved `home_location_card` and `home_point`. Later Item
setup changes affect its next Loan and do not relocate the current one. Existing
open Loans created without a Location Link are not retroactively assigned by
matching free-text names: finish their ordinary return through the Service Task
Panel, then issue again with the correct saved home. Available items use their
current registered Link. No automatic migration edits custody history.

### Take & Return — a different Employee confirms a custodian return

For **Custodian Confirmation**, the current holder cannot be their own receiving
custodian or supervisor. This remains true for a named custodian, Supervisor,
Override authority, direct API request or paired mobile worker. The holder can
use **Report Returned** when configured; the Loan stays open until a different
authorized receiver confirms physical receipt. The item view explains this rule.
A supervisor's Found/Return to Service action may retain their current Loan but
cannot close it as their own receipt. An accepted Employee Assignment follows
the same independent receiver rule. Cancelling/recovering an unaccepted assignment
that its issuer never handed out retains its existing physical recovery workflow.

**Self-service Return** remains an explicit policy. An eligible holder may confirm
their own return under that policy, including any required saved-home scan.
Supervisor/custodian authority cannot skip that scan by treating the holder as a
separate receiver. Another authorized receiver can still receive other holders'
returns under existing permissions. These rules do not change ERPNext roles or
Service Task verification behavior.

See [home-point and independent-receipt acceptance](TEST_TAKE_AND_RETURN_CARD.md#home-point-contents-and-independent-return-receipt).


### Mirrored roles — identity hint and optional Warehouse refresh

**Mirror configured** appears beside the operator identity in **Kanban Logistics**
(including its compact header), **Driver Route**, **Production Panel** and
**Service Task Panel** when the validated profile has Company-scoped mirrored ERP
Role assignments. The canonical operator response and Driver list projections
carry a safe `permission_bridge` hint: `state = configured`, label, distinct
role/Company counts and a fixed explanatory message. No role/Company names,
private execution-user details, credentials or business values are included.
A profile without configured mirrored rows has no badge.

The hint describes configuration, not effective authority. Each bridge-supported
operation still checks its enabled Company adapter, effective assignment dates,
active roles, field levels, Employee/session scope and action rules. Expired or
disabled assignments may still be configured; the badge never says **Mirror
active** or grants a permission. Removing mirrored rows removes the hint on the
next normal identity refresh. User switching retains the existing identity/data
clearing safeguards. No new setup, native ERP role or Python environment is
required for this hint.

Scanning a Warehouse/lorry Location Card can select a Warehouse for the 15-second
Logistics revision probe. That optional read previously called
`Warehouse.check_permission('read')`, causing a native permission popup for a
mirror-only terminal even when other controlled Kanban work remained usable.
`get_logistics_live_revision` now uses a quiet native record Read check before
fetching any Warehouse stock markers. If denied, it returns
`stock_revision_available = false`, omits Stock Ledger Entry/Handling Unit stock
markers and continues the other authorized revision checks. The opaque revision
also changes when this availability changes. No selected Warehouse is represented
by `null`. Background validation does not renew operator activity.

The quiet check uses Frappe's explicit non-throwing permission API; see the
[Frappe v15.69.2 implementation](https://github.com/frappe/frappe/blob/v15.69.2/frappe/__init__.py#L956).
This is a scoped optional-probe change, not a global message filter or permission
hook override. Actual operation denials and expired sessions remain enforced.
Unavailable stock stays unavailable, not an invented zero or a newly readable
Warehouse. Native Warehouse forms, reports, role matrices and Company/User
Permissions are unchanged.

Bridge integration is operation-specific. Driver Route, configured DocType
Action Cards and enabled paired-mobile adapters use their existing reviewed
bridges. Legacy shared Logistics stock/actions retain their existing native
requirements until separately adapted. A configured mirror role alone does not
convert every Logistics API into a bridge operation. The inline stock-access
notice remains accurate; do not grant ERP manager roles merely to remove a
background-popup symptom.

After the owner builds/restarts this update, reload the terminal pages so the
shared field UI bundle and cached page scripts contain the new hint/probe code.
See [Warehouse-probe and mirror-hint acceptance](TEST_DRIVER_PERMISSION_BRIDGE.md#optional-warehouse-probe-and-mirror-identity-hint).


## V2.82 — PPHU typed certificate data and manufacture inheritance

`CFG Process Certificate Type.capture_fields` uses the new `CFG Certificate Data Field` child table for approved Date, Data, Integer and Float definitions. Configure Field Key, Label, Required, Scan Identifier, Output Report capture stage, Date Input Format, maximum length, numeric limits/precision and optional literal default. Serial boundaries remain Data so leading zeroes survive. Value Scope defaults to Shared Value; Per Report values stay separate and cannot target Batch fields. Printed expiry is always shared; first/last serials are always per report. Approved revisions remain immutable.

`CFG Process Certificate Run.certificate_data_schema_json` pins released fields, identifiers, validation and output rules. Each `CFG Certificate Process Progress.certificate_data_json` retains typed values with the existing actor/session/time, quantity, source allocation and `output_group`. `CFG Certificate Output.certificate_data_json` pins that exact group's shared values. The legacy printed-expiry/serial columns are validated projections. Different shared values require a separate output tag; per-report serial boundaries remain separate episodes.

In editable Certificate Progress or Completion, scan `CMD:DATE:2027-06-30CMD:BOUNDARY:001234` (or place `&&` between segments), camera scan, or type the same values. Entire scans are validated before any field changes; invalid scans preserve staged values. A scan is not a production event. Use existing Confirm to record and Cancel to close. Outside an editable certificate context, CMD data is refused.

Print stable action labels from Kanban Operator → Scanner Command Labels. `CFG:CMD:CERTIFICATE_DATA` opens numbered configured fields (`CFG:SELECT:1`–`10`; Next/Previous Material Choices pages additional fields). Existing expiry/serial arm commands work. Approved Type forms provide **Certificate Data QR Labels → Validate / Preview → Print This Label** for configurable data labels. User/session/Card switches and pending retries retain existing safeguards and scanner focus.

On a saved Production Master, configure `certificate_data_bindings` (`CFG Certificate Data Binding`) under **Certified Input Data Inheritance**. Select an actual BOM/material-flow Input Item, optional actual Operation, approved Certificate Type revision, Certificate Field, Target Context/Field, Automatic or Operator Verification mode, separate Required Binding and Require Matching Values policy. New Cycles pin the settings in `CFG Kanban Cycle.certificate_bindings_json`; existing Cycles are unchanged.

Supported targets: native `Batch.expiry_date`; compatible administrator-created `custom_cfg_certificate_*` Batch Date/Data/Int/Float fields at permlevel 0, visible and without fetch_from; or `Source Trace.source_evidence`. Structural, stock, valuation, identity, permission and audit fields are not eligible. Arbitrary DocType writes are not supported. A Finished Batch target requires a Batch-controlled finished Item. Trace-only bindings can be used without Batch tracking.

Required Automatic mappings apply even if optional **Use Printed Expiry** is unchecked. Only positive actual Material Run usage and submitted native input trace evidence count; reservations, unused scans and BOM estimates do not. Multiple values for one Batch field, missing required evidence and revoked/expired/mismatched sources block completion. The exact output-group reader also supports second/later tags in a consolidated certificate Run and inherited split ancestry; another group's data is not proof.

In Manufacture Receipt, use **Review Certified Inputs**, or scan `CFG:CMD:RECEIPT_VERIFY_BINDINGS` to review and confirm an Operator Verification mapping. Enter/scan an **explicit Finished Batch**: normal ERPNext permissions create a new Batch with proven metadata or reuse an existing Batch only if its values already agree. Existing Batch values are never silently overwritten. Automatic Batch naming with mapped data awaits live validation; a blank Batch cannot bypass required inheritance. Both native Desk and Kanban submission revalidate prepared command evidence and Batch/bundle identity.

`CFG ERP Command.request_payload.certificate_binding_result` retains mapping revision/hash and resolved source HUT, Batch, certificate set, Run/group/report, quantity/UOM, Repack and source printing boundaries. Material Run references and their finished `output_serial_boundary` stay distinct. The existing Process Card expiry-cohort guard and final Work Order checks refuse ambiguous mixed dates; no per-output allocation is invented. Pending digital certification still waits for exact original Manufacture stock and submitted Repack before release.

Limits: at most 24 fields, 4,096-character scan, 140-character field, Float precision 0–6; supported date formats ISO, YYYYMMDD and DDMMYYYY. CMD: and && are reserved inside values. Only Output Report capture and literal defaults are implemented; Link/Check/Select capture, external machine input, arbitrary custom manufacture-row adapters and ambiguous mixed-output cohorts remain deferred. Historical records are not rewritten; legacy fallback evidence is explicitly marked.

See [configuration, ownership and limitations](PPHU_CERTIFICATE_DATA_BINDING.md) and the shareable [setup/acceptance record](TEST_PPHU_CERTIFICATE_DATA_BINDING.md). Offline automated checks do not establish live stock, DB concurrency, camera, printer or wedge-scanner acceptance. Package L1 pre-production acceptance remains open until recorded in its existing test guide.

Certificate-bound Manufacture receipts deliberately stay Draft after preparation, including on a Submit on Operator Confirmation Master. The existing Submit Materials action then submits the exact saved command/trace/Batch after binding revalidation. This also permits native Desk submission after the same checks.


### Certificate Repack submission uses its recorded source tags

A no-BOM Certificate Process records and reserves source tags at Start, then records output tags and quantities at completion or partial progress. **Submit ERPNext Repack** (or its existing `CFG:CMD:SUBMIT_CERTIFICATE_PROCESS` scanner command) uses these recorded allocations; it does not require the ordinary production-input/output tag dialog a second time. The native Stock Entry before-submit path recognizes only the exact `CFG Process Certificate Run.repack_stock_entry` document, validates its Company/Cycle, recorded quantities/UOM/warehouses/Batch and certificate dimensions, and rechecks the source reservation and output claim. Shared-input Runs retain their exact input/output manifest and original Manufacture settlement gates. Native Desk submission uses the same rules.

The ordinary production trace checker remains in force for unowned Repack and manufacturing entries. A substitute Repack, missing/released source reservation, mismatched native rows or changed Batch/bundle cannot use the certificate path. Separate ordinary Material Trace allocations on a certificate Repack must be abandoned using the existing controlled Draft Material Trace action to avoid reserving the same stock twice. ERP submission remains the stock-posting action; the existing Certificate Process feedback settles each quantity once. Existing correct Draft Repacks can be retried after the code update; do not start another certificate run to work around this message.


### Binding operation means the consuming production step

The binding row's optional **Consuming Production Operation** (`operation`) refers to the step on the downstream Production Master that actually consumes the certified input, such as Packing or Sealing. Select it from this Master's saved BOM operations or current Operation Profiles. Save BOM/route changes before configuring the binding. The upstream printing/certification operation does not belong in this field unless it is also a configured consuming step on this Production Master.

The dropdown is scoped to those operations, and the server rejects out-of-route values with the selected value, Master name and allowed consuming operations. A blank Operation applies the mapping across actual consuming operations; use that only when it matches the intended scope. Input Item, approved Certificate Type/field, actual consumption and Required Binding checks still apply. Existing Cycle snapshots retain their recorded operation restriction.


### General certificate-field inheritance for finished Stock Tags and container fills

Production `certificate_data_bindings` now supports `target_context = Finished Stock Tag`. Its `target_field` is `expiry_date` for a shared Date or `certificate_data` for general configured fields. This path uses `CFG Kanban Operation Progress.material_consumption_json`, audited `material_consumption_corrections_json`, `CFG Kanban Output Declaration.output_certificate_data_json` and the existing exact `CFG Kanban Material Trace Line.output_declaration` relationship. Only submitted Manufacture activates the tag/fill and its `inherited_certificate_data_json`; the tag expiry is stored in existing HUT `expiry_date`. Shared fields must match for top-ups/merges. Per-report values remain labelled source-report provenance. Historical Cycles keep their frozen policy.

**Approved Target Field** (`CFG Certificate Data Binding.target_field`) uses choices for the selected context and certificate field, without a fixed expiry-only Select list. For example, an `output_serial` Data/Per Report field maps to Finished Stock Tag → `certificate_data`; no expiry mapping is required. Master save still validates approved targets, source types and operation scope. `source_evidence` remains Source Trace-only, and Batch targets remain restricted to approved compatible fields. After deploying this metadata correction, migrate the site, clear its cache and reload the form before retrying Save; existing mappings and frozen Cycle evidence are retained.

Use [the complete setup, scanner workflow, visibility and recovery guide](FINISHED_CERTIFICATE_DATA.md). The original WO/Job Card completion gates and Batch-specific receipt command remain unchanged. No Batch tracking is enabled and no extra native stock transaction is created. Complete [the recorded live-site acceptance](TEST_FINISHED_CERTIFICATE_DATA.md) before treating the feature as production-accepted.


## Card-configured Material Run compound bag scanning (2.85)

This extends the existing Start Operation Material Run dialog; it does not introduce another Card type or stock posting path. Set `CFG Kanban Card.material_run_data_input` to `Normal and CMD` (default `Normal Flow`). Configure `material_run_data_certificate_type`, `material_run_data_boundary_field` and `material_run_data_expiry_field` on the Card itself. The approved source Certificate Type supplies identifiers and date formats; fields do not have to use literal DATE/BOUNDARY identifiers.

The boundary and expiry selectors use fields from the approved **Bag QR Certificate Type**, without fixed `first_output_serial`/`printed_expiry`-only Select options. Select the Field Key (for example `output_serial`) on the Card; configure its short Scan Identifier (for example `B`) on the Type. A shared Date field using `D` and `YYYYMMDD` permits `CMD:D:20270630CMD:B:001234` in both new Certification Runs and enabled Material Run dialogs configured for that revision. Save still validates approved Type membership, boundary Data/Integer type, expiry Shared Value Date type and production scope. After deploying the mapping-save metadata correction, migrate, clear cache and reload the Card before saving. Existing Field Keys, Material Run snapshots and ERP stock remain intact.

CMD-enabled Card refresh uses the execution query's actual `kanban_cycle` field to resolve the saved production scope. The context-query correction prevents `CFG Kanban Cycle None not found` after successful activation. Continue an already released Card after deploying/reloading; its existing Cycle, Signal and Work Order are retained rather than recreated.

The chosen Card must belong to this operation/workstation or the same active Work Order and Company. Existing Material Run Control and Output Boundary Requirement remain on the Operation Profile. A boundary mapping does not enable boundary capture on an operation whose requirement is None. Scan data is frozen on each new `CFG Kanban Operation Material Run.material_run_data_json`; `printed_expiry` is the reviewed label date. It never changes the source HUT, its certificate, Batch configuration or native ERP stock. A conflicting known certified source date is rejected. Finished Stock Tag inheritance still uses exact actual certified consumption and submitted Manufacture.

Scanner actions: `CFG:CMD:MATERIAL_RUN_DATA` displays guidance, `CFG:CMD:MATERIAL_RUN_DATA_CAMERA` opens the camera, and `CFG:CMD:MATERIAL_RUN_DATA_CLEAR` clears mistaken label data/boundary while retaining selected material sources. Each is available in Scanner Command Labels and Help. The compound label itself can be read directly without an arming command. Confirm retains the existing idempotent Material Run start; Cancel leaves without recording. [Full setup and live checks](MATERIAL_RUN_COMPOUND_SCAN.md).

The Start Material Run dialog keeps its ordered red/green **Ready to confirm** checklist and initial **Scanner Input** focus in both Normal Flow and Normal and CMD. Its optional expiry field may initially be hidden. The startup correction permits that deferred input to appear without interrupting checklist rendering or scan registration; the original operation, boundary, hopper, source/quantity, numeric/CMD, Confirm, Cancel and retry behavior is retained. After deploying the correction for the Console `.on` TypeError, close the incomplete dialog, reload the Operator page and reopen Start Material Run on the existing Card/Cycle. No setup or permission change is needed for this UI correction.
