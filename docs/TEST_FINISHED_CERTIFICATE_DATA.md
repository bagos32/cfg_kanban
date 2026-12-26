# Acceptance: general certificate fields on non-Batch finished stock

Status: implementation/offline checks are not live-site acceptance. Base revision: `6b129c7`. Record the deployed feature commit, migration, app versions, tester, date and native document IDs below.

Setup and exact settings: [FINISHED_CERTIFICATE_DATA.md](FINISHED_CERTIFICATE_DATA.md).

## Repack regression: inherited fields without expiry

Code repair for the `MAT-STE-12363` report is based on `c7fc6fd`; record the new deployed commit and live result separately. `cfg_kanban/tests/test_certificate_output_expiry.py` reproduces the exact submit-feedback failure on the original code and exercises the corrected path with the existing stock adapters.

| Check | Required result | Site result |
| --- | --- | --- |
| General inherited fields, no inherited or printed expiry | Same approved Draft Repack submits; output retains exact field/report evidence and has no invented expiry | Pending |
| Earlier source date or earlier printed date | Output keeps the earlier applicable date; all other inherited fields remain intact | Pending |
| Draft Repack / failed source validation | Output is not activated or issued as certified stock | Pending |
| Repeated submission feedback / completed Run reconciliation | No second source consumption, output increment or certificate issuance | Pending |
| Shared pending tag | Other increments retain their exact claims and holds until independently settled | Pending |

Retry only the existing Draft after checking its saved status; see the [case-specific steps](FINISHED_CERTIFICATE_DATA.md#certificate-repack-with-general-fields-and-no-expiry). Offline fixture results do not establish native transaction rollback or live acceptance.

## Pilot data

- Finished Item: one test stock Item with Stock UOM Nos, **Has Batch No off**, no native serial control. Do not change a live Item's tracking flags for this test.
- Packaging Item: certified source tags with a posted printing Certificate Process/Repack.
- Configure sample capture fields: `printed_expiry` (Date), `label_code` (Data, test `001234`), `bundle_count` (Integer, test `5`), `measurement` (Float, 2 decimal places, test `1.25`). These are sample fields to configure, not new Item properties.
- Source A: expiry `2027-06-30`; source B: `2027-07-31`; source C: same values as A. Choose future test dates if these dates have passed.
- Production Master: one original 1,000-Nos WO, final tracked manual operation Sealing, station declarations enabled, new Finished Stock Tag mappings required. No washing Job Card is added for physical automatic washing.
- Station/operator: active Company-scoped profile allowed to report Sealing at that workstation. Supervisor: existing unrestricted station-output supervisor with required ERP stock permissions. Another Company/operator must be denied.
- One empty permanent Production Output Container and registered unused main tags; one previously posted compatible active tag for top-up tests.

## Live scenarios

| # | Action | Required result | Native / Kanban IDs and result |
| --- | --- | --- | --- |
| 1 | Release a new WO/Cycle after saving mappings; inspect the Cycle snapshot | Correct mapping/revision frozen; finished `has_batch_no` remains 0 | Pending |
| 2 | Scan A, report 100 accepted pieces, declare into a new tag | Proposed fields/date visible; no HUT activation, ERP receipt or released stock | Pending |
| 3 | Leave the original Job Card incomplete and try receipt/posting | Existing completion gates refuse early Manufacture; no stock changes | Pending |
| 4 | Finish remaining production/Job Cards and prepare the declared receipt | Draft remains unposted; each declaration's field review is visible | Pending |
| 5 | Submit the exact Manufacture | Exact native output quantities, no Batch created, tag expiry and all 4 typed fields match A | Pending |
| 6 | Scan tag on Logistics and paired mobile; open HUT, genealogy, inventory Tag Detail and native Finished Output Data | Expiry and approved fields visible under existing access; `001234` retains zeros | Pending |
| 7 | Use B in a later Process Card cycle of the same WO and declare to a separate tag | Separate date group; no WO-wide date falsely copied across both outputs | Pending |
| 8 | Mix conflicting dates/shared values in one report | Refused before Progress is saved; no partial record, WIP release or stock posting | Pending |
| 9 | Use matching A/C sources or split one Progress into several declarations | Correct values; exact draw/output totals; no repeated source consumption | Pending |
| 10 | Scan unused source with a different date but do not consume it | It cannot affect inherited finished values | Pending |
| 11 | Missing required data, revoked/expired proof or expired physical date | Required inheritance/posting refused, including native Desk submission | Pending |
| 12 | Operator Verification mapping: omit confirmation, then review/verify by scanner and touch | Omitted verification denied server-side; verified exact Draft allowed | Pending |
| 13 | Declare matching top-up into active tag; submit | Existing tag identity/origin preserved; only added quantity/data reference appended | Pending |
| 14 | Top up using a different date/other shared value or unknown old shared fields | Refused without changing old quantity/date/evidence | Pending |
| 15 | Declare into permanent mesh, submit, legally empty/release it, then reuse with B | Separate hidden fill IDs; same permanent QR shows current fill/date; old history unchanged | Pending |
| 16 | Pending shared-input Certification work, then final certification | Physical work may wait pending under its existing setup; Repack/release require exact original Manufacture | Pending |
| 17 | Re-tag/split, logistics quantity bin, compatible merge and same-Item certified Repack | Inherited values/expiry survive; incompatible values/missing evidence cannot merge | Pending |
| 18 | Two eligible non-Batch tags with different future dates; set physical picking FEFO | Earlier tag suggested; expired/isolated/held stock follows existing selection/rejection controls | Pending |
| 19 | Double Confirm, lost acknowledgement/retry and repeated feedback callback | One declaration/receipt increment/binding; no duplicate Manufacture, Repack or HUT activation | Pending |
| 20 | Cancel pending declaration and native Draft; reverse submitted new-tag receipt and latest top-up separately | Controlled audit retained; correct void/removal; unrelated existing quantity/evidence unchanged | Pending |
| 21 | Correct one report's Material Draw use | Cancel dependent declarations first; authorized reason/audit appended; original snapshot unchanged; re-declaration uses corrected actual use | Pending |
| 22 | Correct a carried draw supplying several reports | Refused before mutation; explicit per-report recovery required | Pending |
| 23 | Wrong Company, wrong warehouse/UOM, serial-controlled output, changed source, native row/trace tampering or direct metadata writes | Server rejects; native ERP visibility/permissions unchanged | Pending |
| 24 | Historical Cycle/tag and normal Batch-controlled legacy receipt | No retroactive required fields, invented metadata, or change to the old Batch option | Pending |
| 25 | Scanner-only kiosk, camera/touch, cancelled dialogs, user switch and late response | Numbered Progress selection works; no stale data applied to another identity; scanner focus restored | Pending |
| 26 | After migration/cache clear/reload, save and reopen an `output_serial` Data/Per Report → Finished Stock Tag / `certificate_data` mapping without any expiry row; also save Source Trace / `source_evidence` and an approved compatible custom Batch mapping | Native Select validation accepts each intended target; serial data stays Per Report. Direct requests for arbitrary or context/type-incompatible targets remain refused by the Master validator | Pending |

Do not infer native Stock Ledger expiry enforcement from a non-Batch HUT. Reconcile ERP Stock Ledger/WO `produced_qty`, native input/output rows, Material Draw actuals and quantity ledgers. Keep failed validation evidence and retry/cancellation references.

## Offline coverage

- `test_finished_certificate_data.py`: actual service, declaration, trace activation and feedback functions against controlled ERP doubles; typed values, per-quantity source ownership, mixed dates, top-ups, reuse, retries, Company/proof rejection, native Read, correction history and reversal.
- `test_finished_certificate_ui.cjs`: field selection, expiry visibility, escaped rendering, numbered Progress selection without enabling certification and one Confirm request.
- Existing certificate, material/receipt, scanner, inventory SQL, isolation, container and schema regression suites remain part of validation. Record actual counts and any pre-existing baseline failures in the delivery result.

Save-validation regression: `test_certificate_data_binding.py` checks that the target Select has no fixed expiry-only list, accepts an approved non-expiry Per Report serial mapping and the existing trace/custom Batch targets, and refuses incompatible or arbitrary targets. This guards the metadata/validator contract; actual Frappe Save/reopen after migration remains live scenario 26.

Save-validation correction prepared on `56b7930`: **86 related Python tests and 5 binding setup UI checks passed**, including the three new regressions. The metadata regression reproduced the expiry-only restriction before the correction. No live-site Save, migration or stock posting was performed by Codex.

Offline results, 24 December 2026: 875 related Python tests ran with no failures (16 skipped). The 64 focused finished-data/binding tests were also rerun successfully. All 12 selected JavaScript suites passed, including the late-response/user-switch safeguard. Python syntax, changed DocType metadata and changed JavaScript syntax were checked separately.

The broad run excludes one confirmed existing failure: `test_doctype_schema.TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue`. Its stale Supervisor UI assertion also fails in the unchanged base revision `6b129c7`; the affected Supervisor page is outside this change. This exclusion is not a feature acceptance waiver.

Offline SQLite/doubles do not establish MariaDB lock ordering, transactional rollback, native ERP manufacturing validation, physical scanner acceptance or production deployment status.

## Acceptance record

- Deployed commit / site / app versions: Pending.
- Migration/build/cache/restart: Pending owner execution.
- Native WO / Job Cards / Manufacture / Repack IDs: Pending.
- Source / finished tags, declarations and mesh fill IDs: Pending.
- Quantities and no-Batch verification: Pending.
- Supervisor / operator / rejected access identities: Pending.
- Browser/tablet/scanner and user-switch results: Pending.
- Accepted exceptions / deferred risk: Pending.
- Package L1 gate: still requires [its own recorded acceptance](TEST_PACKAGE_L1_TRANSFER_KANBAN.md).
