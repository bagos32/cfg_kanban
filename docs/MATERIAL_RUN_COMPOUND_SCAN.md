# Material Run: reuse the Certification bag QR

Base revision: `3c2ec8e`. This implementation extends the existing Operator Panel / PPHU Work Order Card workflow. Live-site and device acceptance are pending.

## What was missing

The configurable `CMD:` parser existed in Certificate Progress and Completion. Start Operation Material Run treated scans as physical identities or plain boundaries, and the main scanner refused compound data outside Certification. There was no Material Run switch on the Card.

The new switch is on **CFG Kanban Card**, not the Operation Profile. It controls data entry, not production approval or stock permissions.

## Configure the existing Card

1. Open the Production Work Order's physical Card, or the relevant Process Kanban / Station Kanban Card. A new Card can first be saved with Normal Flow, then configured.
2. Expand **Material Run Scan Commands**.
3. Set **Material Run Scan Commands** (`material_run_data_input`):
   - **Normal Flow**: default; existing scans work as before. A `CMD:` label produces an explanatory message rather than becoming a fake physical tag or plain boundary.
   - **Normal and CMD**: recognize the `CMD:` prefix. When a scan has no such prefix, continue through the standard source/hopper/boundary flow.
4. Set **Bag QR Certificate Type** (`material_run_data_certificate_type`) to the **same approved active Certificate Type/revision** used by the bag's Certificate Process. Its `capture_fields` define the identifiers, types and date formats. This is a source schema, not a new certification action.
5. Set **CMD Field for New Output Boundary** (`material_run_data_boundary_field`) to the configured Field Key, for example `output_serial` or legacy `first_output_serial`. The field must be Data or Integer. Data preserves serial leading zeros.
6. Set **CMD Field for Printed Expiry** (`material_run_data_expiry_field`) to the configured shared Date Field Key, usually `printed_expiry`. At least one boundary/expiry mapping is needed. Other configured fields remain reviewed label metadata.
7. Save the Card, then close/reopen the Material Run form or reload its Card context. This applies to **new Material Runs** on an existing valid execution; no new WO is required. Existing runs retain their original saved schema and values.

Material Run Control and Output Boundary Requirement remain on the Master's Operation Profile. This switch does not enable disabled Material Run Control or require a boundary where the operation uses None. In a None operation, an encoded boundary remains label metadata and does not set an operational boundary.

The two mapping selectors use the selected approved Type's fields; they have no fixed default-only Select list. **Field Key** and **Scan Identifier** have separate purposes: the Card can map Field Key `output_serial` to its boundary while that field's Scan Identifier is `B`. A shared Date field can use `D` and Date Input Format `YYYYMMDD`. With both fields defined in that same approved revision, `CMD:D:20270630CMD:B:001234` fills the date as `2027-06-30` and the boundary as `001234`. Keep existing Field Keys when abbreviating identifiers. Certification obtains that revision through the Master Issue rule; the Production Card selects it in Bag QR Certificate Type. Already released Certificate Runs retain their saved identifiers.

If saving reports `CMD Field for New Output Boundary cannot be "output_serial"` with only `first_output_serial` allowed, the site still has the old fixed Select options. The same issue can affect a custom expiry key with only `printed_expiry` allowed. Deploy the mapping-save correction, run the normal site migration and cache clear, reload the Card, reselect the approved Type/fields and save. Keep the configured Field Keys; do not rename them to bypass the error. Server validation still rejects fields outside that Type, incompatible boundary/expiry types, Per Report expiry, unapproved/inactive Types and invalid production operation scope. Existing Material Runs and stock records are not rewritten.

If a CMD-enabled Card triggers successfully but refresh reports `CFG Kanban Cycle None not found`, the released-execution context query may be missing the `kanban_cycle` column. The refresh correction returns each execution's actual Cycle before resolving its CMD schema; it does not infer or replace that link from the Card. For the owner-reported `KCRD-2026-00130`, the read-only check showed active Cycle `KCY-2026-00247`, Production Released, with completed Signal `KSG-00156`. After deploying the context correction and reloading the page, scan/open that same Card and continue its existing work. Do not trigger another Signal or clear the active Cycle to work around a context-loading error. No live Card, Cycle, Work Order or stock was repaired by Codex.

If Start Material Run opens without its normal red checklist, scan focus or CMD handling and the Console reports `Cannot read properties of undefined (reading 'on')`, the optional `printed_expiry` control may still be hidden when the dialog tries to bind its input event. Frappe v15 creates that input when the control becomes visible. The startup correction delegates the same change handler through the existing field wrapper so initialization can finish. It preserves the original dialog fields, ordered red/green checklist, scanner registration/focus, source/quantity checks, plain and additive numbers, CMD data, Confirm/Cancel and retry behavior. It does not change a Card, Cycle, Work Order, permission or material rule. Close the incomplete dialog, deploy/build/restart through the owner workflow, reload the Operator page and reopen the same Card's Start Material Run. A material scan reaching the main Card lookup from an uninitialized dialog can also produce `Kanban card was not found`; the fix restores dialog routing rather than weakening Card identity validation.

## Use the same physical label

Example using the normal approved identifiers:

```text
CMD:DATE:2027-06-30CMD:BOUNDARY:001234
```

The existing optional delimiter works too:

```text
CMD:DATE:2027-06-30&&CMD:BOUNDARY:001234
```

If Certification uses identifiers such as EXP/START or a configured DDMMYYYY date, select that same Type here. No new hardcoded command branch is needed. The spelling is `CMD:`, matching Certification. Do not prefix this data label with `CFG:CMD:`.

1. Scan/open the eligible production Card, then **Start Material Run**.
2. Scan the bag data label into **Scanner Input**, use **Read Scan**, or **Camera Scan Bag Data**. No extra arming command is necessary.
3. The example fills New Output Boundary with `001234`, Printed Expiry with `2027-06-30`, and displays the reviewed label fields. Scanning does not open a run or move stock.
4. Scan/select the actual physical material Stock Tag or current container fill and its Material Quantity; scan the Hopper if required. A data QR alone does not establish physical stock identity.
5. Review the checklist and Confirm. The server repeats typed validation, Card/Company/WO/operation scope, normal material/certificate/rotation checks and known certified-source expiry comparison. Start Operation is still required before physical work.

Plain numbers and additive values continue working: `100` sets the boundary, `+5` adds five. An explicitly reviewed numeric change after a compound scan updates the saved boundary while retaining expiry. Existing number-input behavior preserves leading zeros where applicable. Quantity commands remain `CFG:QTY:MATERIAL:n`; numeric tag identities retain their lookup priority.

Use **Clear Bag Data** for a mistaken label. It clears label values, expiry and boundary, retaining the selected physical material quantities/sources. It does not release stock or cancel an existing run.

## Commands and safeguards

| Scanner payload | Touch equivalent / result |
| --- | --- |
| `CFG:CMD:START_MATERIAL_RUN` | Existing Start Material Run |
| `CFG:CMD:MATERIAL_RUN_DATA` | Scan Compound Bag Data; show guidance/focus |
| `CFG:CMD:MATERIAL_RUN_DATA_CAMERA` | Camera Scan Bag Data |
| `CFG:CMD:MATERIAL_RUN_DATA_CLEAR` | Clear Bag Data |
| `CFG:CMD:MATERIAL_RUN_BOUNDARY` | Existing Scan Output Boundary Next |
| `CFG:CMD:CONFIRM` / `CFG:CMD:CANCEL` | Existing confirm / safe exit |

The three new actions are in Scanner Command Labels and Scanner Help. Unknown/duplicate identifiers, malformed payloads and invalid types reject the whole scan and keep prior values. Confirmation is blocked by a visible scan error until corrected or cleared. Late responses cannot populate a closed form or a different signed-in operator/Card. The original token and reviewed data are retained on uncertain confirmation; a changed retry is refused.

The saved `CFG Kanban Operation Material Run.material_run_data_json` includes the Card, operation, Company, source Certificate Type revision, typed definitions/hash and final values. Its `printed_expiry` field is an operator-confirmed label date. Both are immutable through ordinary form/API writes. Existing start events retain the confirmed data in `payload_json` with the operator/session/WO/operation audit.

These observations do not issue certificates, overwrite a source tag, create stock, create a Batch, or supply missing certificate evidence. An expiry contradicting a known selected source's certified field is rejected. Finished Stock Tag inheritance continues using actual consumed certified sources and native Manufacture settlement. Early partial Manufacture remains a separate package.

## Acceptance checklist

Record deployed revision, site/app versions, tester/date, Card/WO/execution/run/source HUT IDs and device for each result.

| Test | Expected | Live result |
| --- | --- | --- |
| Existing Card left Normal Flow | Normal boundary, quantity, physical source and hopper scans unchanged | Pending |
| Same bag QR in Certification and enabled Material Run | Both use the same identifiers/date format; Material Run fills the configured fields | Pending |
| Card enabled, scan plain number / +number / physical tag instead | Standard flow remains available without a CMD label | Pending |
| Custom identifiers and DDMMYYYY | Same typed interpretation as approved Certification schema | Pending |
| Save/reopen Card with custom boundary `output_serial` and a custom shared Date key; use short `D`/`B` identifiers and YYYYMMDD | Both mappings survive native Save/reopen after migration; the same compact QR fills the correct boundary/date in a new Material Run | Pending |
| Direct Card save with unknown/wrong-revision fields, Date boundary, non-Date or Per Report expiry, or an unapproved/inactive Type | Server validation refuses the mapping; no run or stock changes | Pending |
| Activate a CMD-enabled physical production Card, then load/refresh it with Ready and In Progress executions; repeat for Process/Station Cards and Normal Flow | Context retains each execution's real Cycle; CMD settings load without a None-Cycle lookup. Existing Card/Cycle/Signal/WO identities remain unchanged; Normal Flow does not load CMD settings | Pending |
| Open Start Material Run with expiry initially hidden, in Normal Flow and Normal and CMD; scan by Enter/Tab, touch/camera, then Cancel or Confirm | Original red checklist and initial scanner focus appear. CMD D/B, custom keys, source scans and repeated +1 stay in the dialog; completed rows turn green. Expiry edits work after the Date input appears. Validation errors/Cancel restore focus without unintended Card lookup | Pending |
| Leading-zero boundary and +1 | Correct boundary and saved date; no Serial No invented | Pending |
| Invalid/unknown/duplicate CMD segment | Visible error; no partial field update, run or stock movement | Pending |
| Data label without physical source quantity | Cannot satisfy normal material requirements | Pending |
| Conflicting certified source expiry | Refused; source tag and certificate unchanged | Pending |
| Wrong Company/WO/operation/workstation, inactive/blocked Card | Denied, including direct API requests | Pending |
| Double scan/Confirm and lost acknowledgement/retry | One run; altered retry data rejected | Pending |
| Card setting changed while form open | Reopen/rescan required; existing recorded run unchanged | Pending |
| User switch or close while preview/camera is pending | No late data applied; safe scanner focus | Pending |
| Scanner-only kiosk and touch/camera on actual device | All routine inputs, correction and Cancel usable | Pending |
| Manufacture and certification regression | Existing release, Stock Tag inheritance and ERP authority unchanged | Pending |

Offline tests use actual service/scanner code with controlled doubles. They do not establish native ERP/MariaDB rollback, physical scanner or camera acceptance. Deployment/migration/build/cache/restart remain owner-managed. Complete the separately outstanding [Package L1 acceptance gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) before production acceptance.

Offline results, 24 December 2026: 954 related Python tests ran with no failures (16 skipped), including 19 focused Card/Material Run data cases. All 12 selected JavaScript suites passed, including 56 pre-use scanner checks and the Card setup/command checks. Changed Python/JavaScript syntax and DocType field/order metadata were validated.

The broad run excludes the already recorded, unrelated base-revision failure `test_doctype_schema.TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue`. Its Supervisor page/assertion is unchanged by this feature; see [the existing inheritance acceptance record](TEST_FINISHED_CERTIFICATE_DATA.md). Live checks above remain pending.

Mapping-save correction prepared on `5b3d4ba`: **102 related Python tests passed**, including three new regressions for dynamic Select metadata, custom boundary/expiry mappings and invalid targets. **70 UI/scanner checks passed**: five Card setup/command checks (including custom mapping retention and stale-choice clearing), 56 pre-use scanner checks and nine Certificate Data UI checks. Before the correction, the new metadata test reproduced both fixed-default restrictions. Native Frappe Save/reopen after migration and physical device/scanner checks remain pending; no live configuration, Runs or stock were changed by Codex.

Released-Card context correction prepared on `14a85ba`: **136 related Python tests and 76 UI/scanner checks passed**. Three added context regressions execute the actual batched query and CMD context branch with strict selected-column projection; before the fix, the physical and runtime CMD cases reproduced the missing-Cycle lookup, while Normal Flow skipped CMD configuration correctly. The fix adds `kanban_cycle` to the existing execution query without extra per-row queries or changes to approval, scope, Card activation or stock. UI coverage includes the existing six Card activation-policy/scanner checks. Native site reload of the affected Card and physical device acceptance remain pending; the owner-provided live diagnostics were read-only.

Dialog-startup correction prepared on `ce4e2bf`: the updated Node and Chrome fixtures reproduced the owner's exact `.on` TypeError before the product-code correction. The fixtures now leave hidden controls without an input until shown instead of supplying every field an input. After the one-line delegated expiry-event binding change, **59 pre-use scanner checks**, **5 Card setup/command checks**, **61 related Python tests** and **11 isolated Chrome scenarios passed**. Browser checks cover initial red checklist/focus, normal/repeated additive numbers, source priority, explicit operation selection, uncertain retries, deferred expiry edits, compact D/B with `output_serial`, red-to-green readiness, confirmation, errors and cancellation. The existing dialog layout, checklist and execution/stock rules were not changed. Browser tests use actual DOM/keyboard events with an offline Frappe adapter, not a native ERP site or physical device; QR-image decoding was not exercised in this run. Native site/scanner acceptance remains pending. No live records were changed.
