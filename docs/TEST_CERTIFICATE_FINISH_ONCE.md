# Certificate Finish Once — acceptance record

Working base: **3a02835** plus this uncommitted increment. Deployed revision/site:
**not recorded**. No live records, stock or deployment were changed by Codex.

Procedure and exact configuration: [Certificate Finish Once](CERTIFICATE_FINISH_ONCE.md).

## Offline evidence

The new suite executes real physical-finish, input-binding, Repack creation,
worker and feedback functions against synthetic Frappe/ERP boundaries. Native SQL
locking, ERP controllers, other installed apps and physical scanner acceptance
still require a Bench/site pilot. A threaded fixture exercises Run-lock interleaving;
it does not establish MariaDB isolation acceptance.

Local validation: **870 Python tests passed**, including **44 new deferred-settlement
tests**. One pre-existing static assertion was explicitly excluded from that broad
runner: `test_doctype_schema.TestDocTypeSchema.test_supervisor_action_centre_exposes_visual_approval_queue`.
It still expects the old Supervisor RPC string and was reproduced failing on the
unchanged `3a02835` checkout.

**162 JavaScript/UI checks passed**: Certificate Close/Finish/history (22), durable
progress retry (17), shared inputs (7), certificate fields (9), scanner confirmation
(6), output declarations (27), material-source recovery (12), pre-use scanning (56),
and short close (6). Changed Python/JavaScript syntax, DocType JSON, unique field
names/order and added-line whitespace were checked.

The separate pre-existing `test_finished_certificate_ui.cjs:28` failure was also
reproduced unchanged on baseline and working copies: its older `exact Production
Progress` assertion does not match the current `No exact tranche plan was returned`
bundling message. It is not included among the 162 passing checks; neither that
test nor the unrelated bundling implementation was changed in this increment.

## Four-stage pilot

Use a controlled test Company, actual Kanban Employee profiles and one reusable
Certification Card. Keep production records intact. Configure the producer's exact
output declarations / certificate handoff normally. Choose the posting mode before
releasing each test Run.

1. **Partial source:** WO target 100; Manufacture 25 through native stock. Certify
   5 into a new eligible tag and submit its Repack. Declare the remaining physical
   75 and prepare its normal Draft Manufacture. Claim 5 from that exact declaration
   and report into the prior compatible active tag.
2. **Physical finish:** Confirm once. The Card becomes Available and the old Cycle
   remains Awaiting ERP Settlement. The tag still has only its prior posted 5 and
   is held against movement. Start another Cycle on the same Card with another
   source slice and another output tag; leave the first Run untouched.
3. **Source feedback:** Submit the correct 75-Nos Manufacture with its normal
   trace and material validation. Verify existing claims bind/reserve their exact
   source HUT, Batch/certificate and quantities. Jobs queue only after commit.
4. **Settlement:** Under automatic policy, each Run submits one exact Repack and
   completes without another operator visit. Under Draft Review, each prepares
   one Draft for the authorized office reviewer; stock stays held until submission.
   Repeat callbacks/requests and verify exact source/outgoing ledger quantities,
   one certificate issue per output and no effect on the Card's newer Cycle.

## Checks and live result

| Check | Expected | Offline | Live evidence |
| --- | --- | --- | --- |
| Default Master switch off | Existing shared and stock-only flows unchanged | Regression suite | Pending |
| Finish with pending source | Saved evidence; Card Available; Run/Cycle pending ERP | Passed | Pending |
| Original ownership and actual finisher | Historical assignments retained; active physical intervals end | Implemented; native ownership pilot required | Pending |
| Source Manufacture still Draft | No Repack, issued certificate, new on-hand or false Completed | Passed | Pending |
| Operator logs out / uses another tablet | Durable finish survives session expiry; current identity/rights still required | Passed | Pending |
| Another Cycle on the same Card | Old completion/cancellation does not clear or block the newer Cycle | Passed | Pending |
| Two finished Runs, same Card and source declaration | One receipt resumes both exact allocations independently | Passed | Pending |
| Prior 5 + pending 5 from a 75-Nos Draft | Receipt remains 75; submitted Repack adds 5 only; tag 10 and source 70 | Passed | Pending |
| Create Draft for Review | Automatically prepared Draft; no release until authorized office Submit | Passed | Pending |
| Submit on Operator Confirmation | Recorded finish authorizes exact automatic native submission | Passed | Pending |
| Duplicate workers, callbacks and retry | One native effect; no duplicate certificates, ledger use or tag increments | Passed; threaded double | Pending concurrent MariaDB test |
| Mixed pending/posted inputs | Wait for every used exact claim; unused allocations returned once | Existing model/feedback coverage | Pending |
| Wrong Company, revoked profile/role, disabled executor | Visible failure; stock stays blocked; no native-role grants | Passed | Pending live matrix |
| Changed posting policy / frozen evidence | Hold for supervised review; no silent upgrade or source swap | Passed | Pending |
| Mirrored protected fields | Native executor's wider rights cannot override the employee matrix | Passed | Pending real metadata/custom fields |
| Cancelled/changed original Manufacture or Batch | Source validation refuses unrelated eligible stock | Passed | Pending |
| Edited Draft rows / missing source / native submit failure | No release or quantity increase; source receipt remains posted | Passed | Pending native negative tests |
| Existing unbound Repack | Refuse another creation; expose required ERP review | Passed | Pending recovery pilot |
| Queue unavailable after source commit | Receipt and physical finish survive; sweep can enqueue later | Passed | Pending Redis/worker interruption |
| Supervisor retry | Exact Run; reason; fresh authority; preserved original finisher | Passed | Pending native/mirrored Supervisor |
| Pending cancellation | Reconcile physical labels first; cancel exact old Run only | Passed | Pending physical reconciliation |
| History visibility | Operator own finished Runs only; Supervisor scoped follow-up; no private snapshot | Passed | Pending user switching |
| Scanner-only success/error/cancel/paging | Printed commands, numbered choices and focus restoration work | UI contract suite | Pending kiosk/device |
| Direct ERP / TV / guest | Existing permissions unchanged; private worker is not an HTTP endpoint | Private-worker rejection passed | Pending site credential checks |
| Migration | Add metadata/indexes only; no opt-in, finish, stock posting or history conversion | Code review | Pending development-site migrate |

## Evidence to retain

- Deployed revision, site, app/framework versions and tester/date.
- Master posting mode and Finish Once setting; Company bridge flag and tested role
  matrices, without secrets.
- Each original source progress/Material Run, declaration, Manufacture, trace line,
  HUT, Batch and certificate identity.
- Physical finisher/session reference, old/new Cycle IDs and Card state before/after.
- Saved claim quantities, unused returns, Repack IDs/docstatus, quantity ledgers,
  issued certificates and resulting source/destination balances.
- Queue interruption, duplicate/concurrent requests, authorization rejections,
  failed-attempt exception and audited Supervisor retry/cancellation.

Package L1 same-Company Transfer remains partially tested. Complete and record its
independent [acceptance gate](TEST_PACKAGE_L1_TRANSFER_KANBAN.md) before recommending
production mode. These implementation checks do not close that gate.


## Shared pending output follow-up

The earlier exclusive-output limitation is superseded for compatible same-WO
physically finished cycles. Execute and record the [shared pending tag acceptance
checks](CERTIFICATE_PENDING_TAG_SHARING.md#acceptance-and-validation), including
ordered review/automatic Repacks, complete-tag holds, retries, concurrent joining,
real certificate provenance and dependent cancellation/reversal. Native site and
kiosk acceptance remain open.
