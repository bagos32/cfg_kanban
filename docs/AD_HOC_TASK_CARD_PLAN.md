# Ad Hoc Task Card delivery plan

Initial design base: `b586f9a` on `codex/build-initial-cfgkanban-appmain`.
Increment 1 was committed as `4509f30`. Voice changes are based on that revision and
remain uncommitted until the owner runs the repository Git workflow.

## Increment 1 — assignments, execution and supervisor pictures

Opt-in mode on CFG Kanban Card (Task Card), separate private draft and published
CFG Kanban Tasks, named owner/helpers, responsibility and Company scope, reporting
snapshots, due ordering, progress/report media identities, distinct closure rights,
independent verification/correction, audited reassignment and private instruction
pictures. Reuse the existing Service Task Panel, Task lifecycle, dynamic forms,
events, maintenance-evidence S3 registry and scanner label catalogue. Existing
scheduled tasks remain on their existing paths.

Card row locks serialize publication; a current locking read counts every published
nonterminal assignment. Awaiting Verification and Correction Required occupy a slot.
A launch identity and unique generation key preserve a draft/publication across
retries. Task locks and immutable progress identities serialize report updates.
The private draft has no active-slot cost. Task instructions/reporting/media limits
are captured before publication and require review if configuration changes.

Acceptance: [TEST_AD_HOC_TASK_CARDS.md](TEST_AD_HOC_TASK_CARDS.md).
Operator setup: [USER_GUIDE_AD_HOC_TASK_CARDS.md](USER_GUIDE_AD_HOC_TASK_CARDS.md).
Local implementation is not production or physical-device acceptance.

## Increment 2 — optional voice notes (implemented; live/device acceptance pending)

Voice implementation base: `4509f30`. Card voice defaults off; the saved assignment
policy fixes the duration (default 45 seconds, ceiling 60) and file-size limits. Brief,
Prerequisites, Safety and Handover each have one optional clip, and each progress
update has one clip. Text remains available and the written brief is still mandatory.

Capture supplies countdown, auto-stop, preview, remove/replace, permission-denial
fallback and scanner controls. Dialog closure/operator switching stops tracks and
clears players. Submissions cannot race a recording begun during another field's
upload. Existing safe refresh guards remain in use.

The existing private S3 registry owns sources and deterministic playback derivatives.
Stored VersionId, type, size and actual decoded duration are checked by a queued
worker through a separate, pinned PyAV process. Pending/rejected audio has no playback.
Canonical mono PCM WAV supports cross-browser listening. Retryable infrastructure
failures retain their original record; immutable published/reported evidence and
Company/team/author checks are enforced at every access. Native Ad Hoc registry
writes cannot bypass validation; unrelated native media keeps its previous path.

No Bench dependency or Google integration is changed. Configure the separate
runtime and allowed MIME types before enabling voice on a Card. Existing published
Tasks retain their original snapshots and do not gain voice automatically.

Setup and acceptance: [SETUP_AD_HOC_TASK_VOICE.md](SETUP_AD_HOC_TASK_VOICE.md).
Real S3/Linux, microphone, mobile/background and scanner acceptance remain pending.
No Google routing or driver-print changes are part of either increment.
