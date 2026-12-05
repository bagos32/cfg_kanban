# CFG Kanban Shared Media Storage Conformance

The approved **Shared Media Storage Architecture — Cross-App Source of Truth**, architecture
version 1.0 effective 17 September 2026, governs this implementation. This note records the
Kanban-specific mapping and does not redefine that contract.

## Ownership and boundaries

- App ID: `cfg_kanban`; registered object prefix: `cfg-kanban`.
- AWS S3 is authoritative for binary content. `CFG Kanban Media` stores metadata and lifecycle
  state only; it never stores a durable presigned URL.
- Upload and download bytes move directly between the browser/mobile client and private S3.
- CFG Kanban authorizes access through the current owning business record and operator session.
- TrackQMS and other apps are not runtime dependencies. Cross-app exchange uses `media_id` and
  approved metadata, never another app's key or URL.

DN acknowledgement printing uses stable, versioned same-origin signature references. On access,
the endpoint rechecks native DN read/print, Company, submitted proof and owning Delivery Session,
then returns a non-cacheable redirect to an ephemeral S3 view. It never proxies/stores binary bytes.
Direct-print browsers fetch the image from S3 and rasterize a transient data image; native print/PDF
consumers resolve the same authorized reference. Media IDs/version hashes, not signed S3 URLs or
signature bytes, are persisted in the print control plane. Native/PDF/CORS acceptance remains required.

Driver Route direct printing resolves the stable signature reference through the fixed
`delivery_note_printing.driver_signature_view_url` bridge read. It binds the active print job to
the current operator, assigned Trip, Company and exact DN, rechecks source modification and
the submitted proof/session/media identity, image version and media Read rights, then returns a
temporary S3 view. Browser downloads omit ERP cookies and referrers; bytes are never proxied by
Frappe. The URL is transient in the existing expiring read-result cache, never a SQL print record.
The native `signature_image` GET endpoint retains its native permission checks. No operator
credential or print ticket is appended to persisted image URLs, and the preview CSP is unchanged.

## Registered V1 media classes

| Media class | Allowed owning records |
|---|---|
| `maintenance-evidence` | CFG Kanban Task |
| `process-task-evidence` | CFG Kanban Process Task |
| `incident-evidence` | CFG Kanban Exception |
| `production-evidence` | CFG Kanban Cycle, CFG Kanban Operation Progress |
| `delivery-proof-evidence` | CFG Kanban Delivery Proof |
| `customer-return-evidence` | CFG Kanban Return Case |
| `doctype-action-evidence` | CFG Kanban DocType Action Run |

The Service Task, production/QC, delivery, return, and direct DocType Action interfaces implement
their corresponding controlled upload/view lifecycle. Direct DocType Action evidence belongs to
the immutable **Action Run**, never to the reusable Card, so one occurrence cannot inherit another
occurrence's files. The service/API contract retains the same object identity and metadata rules
for every registered class.

## Restricted ERPNext configuration

Open **CFG Kanban Settings → Private Media Storage** as Administrator or a user assigned the
**CFG Kanban System Maintenance** role. The form manages the non-secret storage
configuration, validates registered values, and records changes in the document timeline. Ordinary
operators, service supervisors, and manufacturing users cannot access this configuration.

The form manages these contract values:

```text
MEDIA_S3_REGION
MEDIA_S3_BUCKET
MEDIA_ENVIRONMENT
MEDIA_APP_ID=cfg_kanban
MEDIA_APP_PREFIX=cfg-kanban
MEDIA_UPLOAD_URL_TTL_SECONDS
MEDIA_VIEW_URL_TTL_SECONDS
MEDIA_MAX_SIZE_BYTES
MEDIA_ALLOWED_MIME_TYPES
MEDIA_DEFAULT_RETENTION_CLASS
MEDIA_KMS_KEY_ARN (when required)
```

The app remains installable while Private Media Storage is disabled, but every upload/view operation
fails closed until it is enabled and configured. AWS credentials come from the server workload role
or a development-only named credential mechanism. They are never entered in the ERPNext screen,
returned to clients, or stored in Frappe records.

Environment variables or `site_config.json` values with the same names remain supported as
deployment-level emergency overrides. A defined override takes precedence over the ERPNext value;
maintenance users therefore do not need server file-system access for normal administration.

An optional deployment-override fragment (with no credential material) is:

```json
{
  "media_s3_region": "ap-southeast-1",
  "media_s3_bucket": "replace-with-approved-private-bucket",
  "media_environment": "development",
  "media_app_id": "cfg_kanban",
  "media_app_prefix": "cfg-kanban",
  "media_upload_url_ttl_seconds": 300,
  "media_view_url_ttl_seconds": 300,
  "media_max_size_bytes": 26214400,
  "media_allowed_mime_types": [
    "image/jpeg", "image/png", "image/webp", "video/mp4", "application/pdf"
  ],
  "media_default_retention_class": "operational-evidence"
}
```

The signer role must be limited to the registered environment prefix, for example
`development/cfg-kanban/*`. Keep S3 Block Public Access enabled, require TLS, enable bucket
versioning and encryption, and restrict CORS to the exact ERPNext origin with only the required
`POST`, `GET`, and `HEAD` methods and request headers. S3 lifecycle policy should remove abandoned
pending uploads and multipart parts without deleting objects still marked available in Frappe.

## V1 lifecycle

```text
pending -> available -> archived
    |            |
    v            v
  failed      quarantined
```

Physical deletion is intentionally blocked until retention classes, holds, version-aware deletion,
and operations approval are implemented. Pending-object cleanup, multipart video, malware scanning,
derivatives, reconciliation, and physical deletion remain controlled follow-on work.


## Ad Hoc Task instruction and progress pictures

Ad Hoc assignments reuse `maintenance-evidence` owned by their exact
`CFG Kanban Task`. The `cfg_kanban` extension identifies `evidence_kind` as
`instruction` or `progress`; progress pictures also carry an immutable report key.
The Task's progress child history stores media registry IDs and captured values,
never S3 URLs. Views and inline thumbnails receive short-lived authorized URLs.
Binary upload/download remains direct to the existing private bucket.

Draft instruction uploads require the scoped supervisor. Published instruction
pictures and recorded progress pictures are immutable. A named owner/helper may
upload progress pictures only after Start and while work is open. Per-card count
and size limits are snapshotted; current Task/Company/team access is checked on
upload, confirmation, listing, preview and archival. Team-only readers receive no
detailed evidence. Reassignment blocks fresh view requests; already-issued S3 URLs
remain subject to the existing TTL and cannot recall downloaded content.

Optional Ad Hoc voice uses the same maintenance-evidence ownership. In addition to
`evidence_kind`/`report_key`, source extensions retain `voice_field`, frozen
`voice_policy` and `voice_validation`. A pending source is pinned to its exact S3
VersionId. The long-queue worker fetches bounded input and invokes the separate
`python -I` PyAV runtime; no decoder library is imported into Bench. Actual container,
stream count, codec, decoded duration, timeline and size are validated. HTTP metadata
or browser-reported duration alone cannot authorize playback.

A deterministic PCM WAV derivative has its own registry ID and `voice_source` parent
ID. Its pending registry record is committed before any derivative byte is written.
Successful validation stores measured duration/source hash/playback registry ID and
makes both records available atomically. Decode rejection quarantines the source;
transient infrastructure errors remain pending and can be explicitly retried.
Source and derivative versions/IDs, never presigned URLs, remain metadata. Decoder
files live only in a bounded temporary directory. Normal client binary uploads and
playback are direct to S3; the worker alone reads source bytes/writes derivatives.

Published instructions and recorded progress audio are immutable. Current Task
scope/actor checks govern upload, confirm, status, preview, retry and removal.
Native Ad Hoc media reads inherit Task scope; native Ad Hoc registry writes are
denied, preventing an ordinary metadata edit from marking unvalidated audio playable.
Generic audio upload/confirmation cannot bypass the dedicated policy/validator.
Unrelated media and native ERP access keep their existing paths. Playback uses
non-cacheable signed URLs and clears players on operator switch; already downloaded
content cannot be recalled. See `SETUP_AD_HOC_TASK_VOICE.md` for optional runtime,
MIME/IAM setup and the source/derivative acceptance checks.

### Conditional voice playback creation and recovery

Voice derivatives are created with a signed If-None-Match:* request. This avoids
relying on an absent-object HEAD returning 404; private buckets can instead return 403
without ListBucket. The application does not treat arbitrary 403 as proof of absence.
412 requires verification of an existing registry-owned object's complete identity;
no overwrite is attempted. Known playback VersionIds are reused on retry. The older
SDK compatibility hook is scoped to one client's PutObject call and always removed.
Source actor/Task scope, decoded-duration validation and private playback gates remain
in force. Retry diagnostics expose only sanitized stage/class/AWS-code metadata.
