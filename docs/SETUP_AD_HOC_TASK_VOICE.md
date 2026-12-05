# Ad Hoc Task voice — setup and acceptance

Voice increment base: `4509f30`. The owner performs commit, deployment and server
configuration. Voice is opt-in and off by default. Existing published assignments
keep their saved reporting policy; enabling a Card affects new assignments only.
Text and photos remain usable without a microphone or a voice runtime.

## 1. Install the separate decoder on the development server

Run as the Bench operating-system user after the voice code has been deployed.
Do not install these packages into `frappe-bench/env` or the Google route environment.
Python 3.12+ is required by the pinned decoder wheel. The existing development server
uses Python 3.12. No Frappe, ERPNext, Bench or Google SDK upgrade is part of this setup.

```bash
(
set -e
python3.12 -m venv "$HOME/cfg-task-voice-runtime"
"$HOME/cfg-task-voice-runtime/bin/python" -m pip install --only-binary=:all: --no-deps -r "$HOME/frappe-bench/apps/cfg_kanban/cfg_kanban/integrations/task_voice_requirements.txt"
chmod 755 "$HOME/cfg-task-voice-runtime" "$HOME/cfg-task-voice-runtime/bin"
chmod 644 "$HOME/cfg-task-voice-runtime/pyvenv.cfg"
cd ~/frappe-bench
bench --site site1.local set-config cfg_task_voice_python "$HOME/cfg-task-voice-runtime/bin/python"
bench --site site1.local clear-cache
bench restart
)
```

This installs `av==19.0.2` only in the separate environment. Binary wheels bundle
the decoding libraries; no system ffmpeg installation is required. The application
never imports PyAV in Bench Python. Do not enable system-site-packages or group/world
write access to the runtime paths. Use your normal dependency/security review when
changing the pinned decoder. [PyAV installation](https://pypi.org/project/av/).

## 2. Check private media configuration

As Administrator/System Maintenance, open **CFG Kanban Settings → Private Media
Storage**. Retain the existing bucket, prefix, encryption, size limits and MIME types.
Append these allowed MIME types, one per line, and save:

```text
audio/webm
audio/ogg
audio/mp4
audio/wav
```

A site/environment override of `media_allowed_mime_types` takes precedence over the
screen; append there if an override is present. Adding these MIME types does not
permit generic audio uploads: audio registration requires the controlled Ad Hoc
Task API and its saved voice policy. Scheduled Tasks retain their existing media path.

The existing private bucket must have versioning enabled. The workload role needs
GetObjectVersion and PutObject within the registered media environment prefix.
Canonical playback writes use the existing SSE-S3 or configured KMS encryption.
For KMS, retain the required encrypt/decrypt permissions. Do not make the bucket
public. Existing exact-origin CORS must allow the browser's GET/HEAD/POST requests;
audio players may issue range requests, so preserve required allowed headers.
The normal long-queue worker must be running. No Google key or new bucket is used.

## 3. Check the runtime, then enable a test Card

Open a saved Ad Hoc Task Card as Administrator and select **Check Voice Runtime**.
Expected: decoder `19.0.2`, isolated `true`. The check does not create a Task or S3 object.
If the check fails, leave voice disabled; notes/photos remain available.

On that Card set:

| Field | First-test value |
| --- | --- |
| Enable Voice Notes | On |
| Maximum Voice Clip Duration (Seconds) | 45 |
| Maximum Voice Clip Size (MB) | 5 |

Application ceilings are 60 seconds and 10 MB; the global private-media size limit
also applies. There is one clip per Task & Briefing, Prerequisites, Safety or Handover field,
and one clip per Progress update. Existing photo limits count pictures separately.
Save the Card, then create a **new** test assignment. Old published Tasks do not
inherit new voice settings. An unpublished draft affected by settings changes must
be reviewed and saved again before publishing.

## 4. Supervisor instruction test

1. Identify Sara's real Supervisor profile. Open New Ad Hoc Task and select the Card.
2. Enter a title, owner Ahmad and helper Mei. Before Publish, fill the written
   Task & Briefing, Visible Safety Instructions, Prerequisites and Handover / Post-work
   Instructions. Voice supplements this text; private drafts may omit the written fields.
3. Beside Task & Briefing, select **Record voice** and allow microphone access. Check the
   countdown. Stop, play the local preview, then Remove / replace once.
4. Record a short replacement. Add a separate safety or handover clip. Each field
   permits one clip. Add an instruction picture too.
5. Save Private Draft. Uploads go directly to S3; validation is queued. Pending clips
   are not playable by other employees and prevent publication until validated or removed.
6. Publish Assigned when validation passes. Switch to Ahmad and Mei. Open Instructions /
   Pictures or Start/Progress instructions; play the validated recordings. Confirm the
   correct field, Task and instruction picture are shown.
7. Switch to Ali as a team-only viewer. Instruction detail, audio listing/view/upload
   and execution requests must be denied. Employees outside scope receive no Task detail.

## 5. Progress and completion test

1. Mei starts the Task; Ahmad remains the owner.
2. Open Report Progress, enter notes, add a photo, and record one short voice clip
   beside Notes. Stop and preview it before saving.
3. Submit Progress. Wait for validation; do not clear browser storage or create a
   replacement request while recovering an interrupted save.
4. Sara/Ahmad opens View Progress. Verify Mei's name, timestamp, note, photo and audio
   are grouped under the same update. Repeating the original request must create no
   second report or playback record.
5. Mei cannot Complete. Ahmad can complete, or Sara can complete with an on-behalf reason.
   Existing independent verification/correction rules continue to apply.
6. Recorded progress clips and published instructions are immutable. New progress
   gets a separate update identity. Reassignment revokes fresh playback requests on
   the next request; issued URLs expire under existing media TTL. Downloaded audio
   cannot be recalled. The panel stops/clears players when switching operators.

## 6. Recovery and device checks

- Deny microphone permission: written instructions, progress and photos must still work.
- An unsupported recorder must show the fallback rather than blocking the Task.
- Auto-stop at the configured limit. Keep the recording form in the foreground;
  switching away stops capture. Test Android Chrome and iPhone/iPad Safari, including
  device lock/background handling and cross-device playback.
- A browser can overshoot during suspension; the server rejects over-limit decoded
  audio instead of exposing it. Record a shorter clip when rejected.
- For an incomplete upload, remove the unused clip and record again. For queued or
  temporary validation failure, use **Retry validation** and wait for its result.
  After **Voice ready**, Save/Publish once to submit the form. A failure names the
  validation stage instead of repeatedly asking for another Save.
  A running/queued job is not duplicated; stuck work can be requeued after two minutes.
- Rejected clips have no playback URL. Remove/replace them, or continue without voice.
- Close/switch operator while permission, recording, upload or validation is pending.
  Tracks must stop, protected players clear and no old-operator form is submitted.
- Confirm safe 15-second panel refresh preserves an open recording/form and scroll.
- Use printed VOICE_RECORD, VOICE_STOP, VOICE_PLAY and VOICE_REMOVE labels after selecting
  the instruction/Notes field through the existing numbered scanner choices. Initial
  browser microphone consent needs a user gesture. Verify kiosk/full-screen controls
  with a physical scanner after permission is granted.
- Test duration >45, false MIME, video-only, malformed/truncated/oversized files,
  missing S3 version permission, worker outage, retry, reassignment during validation,
  exact Task/report/actor binding and direct/native Task/media requests.

## Processing and storage contract

The source is registered as pending before upload. Confirmation checks S3 size,
content type, metadata and exact VersionId. A long-queue job downloads that version
into a bounded temporary directory. A separate `python -I` process receives local
paths and policy only; it inherits no Frappe/AWS credentials. It accepts one audio
stream in WebM/Opus, Ogg/Opus or Vorbis, MP4/AAC, or supported PCM WAV, decodes actual
samples, checks the timeline/duration and produces mono 16 kHz PCM WAV playback.
The source and playback have separate registry IDs, a source relationship and exact
S3 versions. Derivatives are registered before any bytes are written. Only successful
validation makes them available. Worker crashes/retries retain registry ownership
and reuse the deterministic playback identity. No audio bytes or presigned URLs
are stored in Task rows. The source, its validated duration and playback ID remain
metadata; Task progress history retains source registry IDs. Temporary files are removed.

CPU, output file size, decoder wall time, input size, stream count and sample format
are bounded. Generic confirmation/view cannot mark pending audio playable. Native
Ad Hoc registry writes are blocked and native reads inherit Task scope; unrelated
media/native ERP permissions keep their existing paths. The browser uses private,
non-cacheable playback URLs; it does not perform transcription or send speech to Google.

Implementation references: [PyAV audio API](https://pyav.basswood.io/docs/stable/api/audio.html),
[MediaRecorder](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder),
[final recording data event](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/dataavailable_event).

## Acceptance record

Deployed revision: Pending. Actual S3, Linux worker, phone/tablet microphone/codec,
backgrounding and physical-scanner acceptance: Pending. The local decoder tests use
real synthetic WAV/WebM/Ogg/MP4 clips; server tests use SQL/S3 doubles; browser tests
use a simulated microphone. Record device versions and live outcomes before acceptance.

## Recovery fix — private playback HEAD 403

A source clip may upload and decode successfully while the old playback creation
code fails on HeadObject. S3 can return 403 for a missing object when the role lacks
ListBucket, as documented by [AWS HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html).
A 403 alone does not distinguish absence from a real read denial.

Playback now uses an If-None-Match conditional PutObject, never an unconditional
overwrite. An existing object produces 412 and must match registry ID, app ID, SHA-256,
length and MIME before reuse. Newly created files are checked by exact returned
VersionId, which is retained while pending for crash recovery. No bucket listing
permission, bucket-policy broadening or SDK upgrade is required. Older SDKs receive
the conditional header through a scoped before-sign hook; the header is signed and
the hook is removed on success/failure. Content-MD5 protects the transfer bytes.

After the owner deploys the fix, reopen the existing Task and voice clip, select
Retry validation once and wait. Voice ready permits the final Save/Publish. The
existing source ID/version, Task and author are reused; no recording replacement
is needed for this storage-check failure. An archived clip remains archived.

If validation still fails, inspect only the source registry's voice_validation
state/code/stage/diagnostic. Sanitized diagnostics retain error class, AWS code and
operation, without credentials, object keys, signed URLs, audio or raw tracebacks.
Storage denials remain blocked and name the failing stage; fix only the registered
prefix's actual GetObject/GetObjectVersion/PutObject or KMS permissions as indicated.
A genuine storage denial never makes audio playable. Queueing a retry clears the
old failure display and lease/start timestamp while preserving the uploaded version.
