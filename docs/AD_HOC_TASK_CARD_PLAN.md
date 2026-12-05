# Ad Hoc Task Card delivery plan

Base revision: `b586f9a` on `codex/build-initial-cfgkanban-appmain`.
Implementation changes are uncommitted until the owner runs the repository Git workflow.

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

## Increment 2 — voice notes (planned; not enabled)

The current shared media service has no trusted stored-audio duration validator.
Increment 1 refuses audio for Ad Hoc Tasks. It does not expose a recorder, add an
unvalidated audio MIME allowance, or treat browser-reported duration as proof.

Implement voice as a separate shared-media change:

1. Add per-card optional voice policy: proposed default 45 seconds, application
   ceiling 60 seconds, one clip per instruction field and one per progress update.
   Freeze effective limits and policy on each assignment; do not change old jobs.
2. Provide explicit microphone consent, countdown, auto-stop, preview, replacement
   and discard. Keep text and visible safety instructions available, including after
   microphone denial. Freeze safe refresh while capture, preview/edit or upload is open.
3. Upload through the existing private S3 registry, bound to the exact Task,
   instruction field or immutable progress identity. Store registry IDs only.
4. Validate bounded file size, actual decoded type and duration from the exact stored
   S3 version in an isolated media worker. Quarantine failures and expose no playback
   URL before validation. Do not add audio processing to the ERP web request or
   upgrade Bench/Frappe dependencies as part of this increment.
5. Enforce current Task Company, named team and supervisor access at every upload,
   confirmation, preview and playback. Team-only readers receive no detailed audio.
6. Test >limit recordings, false MIME/duration metadata, malformed/truncated files,
   revoked access, replaced clips, duplicate confirmations, microphone denial,
   user switching and Android/iOS/browser codec combinations. Complete the voice
   rows in the acceptance guide before calling the full requested feature accepted.

No Google routing or driver-print changes are part of either increment.
