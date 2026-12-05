"""Task-owned audio staging and version-bound validation in a separate worker process."""
import base64
import hashlib
import re
import hmac
import json
from pathlib import Path
import tempfile
import uuid

import frappe
from frappe.utils import cint, get_datetime, now_datetime
from cfg_kanban.integrations import task_voice_runtime as runtime
from cfg_kanban.services import adhoc_tasks as tasks, adhoc_task_media as photos, media
from cfg_kanban.services.idempotency import canonical_key

AUDIO = {'audio/webm': '.webm', 'audio/ogg': '.ogg', 'audio/mp4': '.m4a', 'audio/wav': '.wav'}
FIELDS = ('brief', 'prerequisites', 'safety', 'handover')
METHOD = 'cfg_kanban.services.task_voice.validate_upload'
MESSAGES = {
    'DURATION_LIMIT':'The clip exceeds the saved duration limit. Record a shorter clip.',
    'AUDIO_TYPE':'The stored file is not the supported audio type. Record a new clip.',
    'AUDIO_CODEC':'The audio codec is not supported. Record a new clip.',
    'EMPTY_AUDIO':'No usable audio was captured. Record again.',
    'STORED_OBJECT_CHANGED':'The uploaded file identity changed. Remove it and record again.',
    'ASSIGNMENT_CHANGED':'The assignment changed before voice validation finished.',
    'PLAYBACK_IDENTITY':'The playback file failed validation. Ask the office to review it.',
}



def details(row):
    return json.loads(row.extensions_json or '{}').get('cfg_kanban', {})


def policy(task):
    snapshot = json.loads(task.adhoc_snapshot or '{}')
    seconds, size = cint(snapshot.get('adhoc_voice_seconds')), cint(snapshot.get('adhoc_voice_max_mb'))*1024*1024
    if not snapshot.get('adhoc_voice_enabled') or not 1 <= seconds <= 60 or not 1 <= size <= runtime.MAX_BYTES:
        frappe.throw('Voice notes are not enabled in this assignment’s saved policy')
    return dict(seconds=seconds, maximum_bytes=size)


def is_audio(row):
    return row.content_type in AUDIO


def _set(row, **values):
    proof = details(row)
    proof.update(values)
    row.db_set('extensions_json', frappe.as_json({'cfg_kanban': proof}), update_modified=True)


def _validation(row):
    return details(row).get('voice_validation') or {}


@frappe.whitelist()
def inspect_runtime():
    frappe.only_for(('System Manager', 'CFG Kanban System Maintenance'))
    try:
        return dict(ready=True, **runtime.inspect(frappe.conf))
    except runtime.VoiceError as error:
        frappe.throw(str(error))


@frappe.whitelist()
def create_upload_url(task_name, stage, voice_field, original_filename, content_type, size_bytes,
                      idempotency_key, operator_session_token, report_token=None):
    task, profile, session = photos._authorize(task_name, operator_session_token, stage)
    limits = policy(task)
    mime = str(content_type or '').lower().strip()
    if mime not in AUDIO or not 0 < cint(size_bytes) <= limits['maximum_bytes']:
        frappe.throw('Choose a supported voice clip within the saved size limit')
    if (stage == 'instruction' and voice_field not in FIELDS) or (stage == 'progress' and voice_field != 'report'):
        frappe.throw('Select the exact instruction field or progress report for this clip')
    if not isinstance(idempotency_key, str) or not 16 <= len(idempotency_key) <= 128:
        frappe.throw('Keep the original voice upload identity when retrying')
    try:runtime.interpreter(frappe.conf)
    except runtime.VoiceError as error:frappe.throw(str(error))
    report = None
    if stage == 'progress':
        if not isinstance(report_token, str) or not 16 <= len(report_token) <= 128:
            frappe.throw('A stable progress identity is required')
        report = canonical_key('adhoc-progress', task.name, profile.employee, report_token)
        if any(row.report_key == report for row in task.adhoc_updates):
            frappe.throw('Recorded progress evidence is immutable')
    key = canonical_key('adhoc-voice', task.name, profile.employee, stage, voice_field, idempotency_key)
    rows = photos._rows(task)
    same = next((row for row in rows if row.upload_idempotency_key == key), None)
    occupied = [row for row in rows if is_audio(row) and details(row).get('evidence_kind') == stage
        and details(row).get('voice_field') == voice_field and details(row).get('report_key') == report]
    if any(row.upload_idempotency_key != key for row in occupied):
        frappe.throw('One voice clip is allowed here; remove or replace the unused clip first')
    if same and (details(same).get('report_key') != report or same.operator_employee != profile.employee):
        tasks.deny('This voice identity belongs to another actor or update')
    if same and (_validation(same).get('source_version') or same.status == 'available'):
        return dict(media_id=same.media_id, already_uploaded=True, status=same.status,
            validation_state=_validation(same).get('state'))
    return media.create_upload_url(tasks.TASK, task.name, original_filename, mime, size_bytes,
        'maintenance-evidence', key, permission_checked=True, operator_employee=profile.employee,
        operator_session=session.name, audio_policy=limits,
        extensions={'cfg_kanban': {'evidence_kind':stage, 'report_key':report, 'voice_field':voice_field,
            'voice_policy':limits, 'voice_validation':{'state':'Pending Upload'}}})


def owned(task_name, media_id, token, writing=False):
    row = media._get(media_id)
    if row.reference_doctype != tasks.TASK or row.reference_name != task_name or not is_audio(row):
        tasks.deny('Voice does not belong to this Task')
    proof = details(row)
    task, profile, session = photos._authorize(task_name, token, proof.get('evidence_kind') if writing else None)
    if proof.get('voice_field') not in (*FIELDS, 'report') or proof.get('voice_policy') != policy(task):
        tasks.deny('Voice policy or field binding changed')
    if writing and proof.get('evidence_kind') == 'progress' and (row.operator_employee != profile.employee
            or any(update.report_key == proof.get('report_key') for update in task.adhoc_updates)):
        tasks.deny('Only the author can change an unreported progress clip')
    return row, task, profile, session


def _queue(row, attempt=1):
    proof = _validation(row)
    for key in ('message','code','stage','diagnostic','started_on','lease'):
        proof.pop(key, None)
    proof.update(state='Queued', attempt=attempt, queued_on=str(now_datetime()))
    _set(row, voice_validation=proof)
    frappe.enqueue(METHOD, media_id=row.media_id, queue='long', timeout=90,
        enqueue_after_commit=True, job_id='cfg-task-voice-'+row.media_id+'-'+str(attempt), deduplicate=True)


@frappe.whitelist()
def confirm_upload(task_name, media_id, confirmation_token, operator_session_token):
    row, _task, _profile, _session = owned(task_name, media_id, operator_session_token, writing=True)
    row = frappe.get_doc('CFG Kanban Media', row.name, for_update=True)
    if not hmac.compare_digest(row.confirmation_token_hash or '', media._token_hash(confirmation_token or '')):
        tasks.deny('Invalid voice confirmation token')
    if row.status == 'available' or _validation(row).get('source_version'):
        return status(task_name, media_id, operator_session_token)
    if row.status != 'pending':
        frappe.throw('Remove this rejected clip and record a replacement')
    config = media._config(row)
    head = media._s3_client(dict(config, route_artifact=True)).head_object(Bucket=row.bucket, Key=row.object_key)
    metadata = head.get('Metadata') or {}
    if (cint(head.get('ContentLength')) != row.size_bytes or head.get('ContentType') != row.content_type
            or metadata.get('media-id') != row.media_id or metadata.get('app-id') != media.APP_ID
            or not head.get('VersionId') or head['VersionId'] == 'null'):
        frappe.throw('Voice upload size, type, identity or S3 version did not match; remove it and retry')
    row.db_set({'version_id':head['VersionId'], 'etag':str(head.get('ETag') or '').strip('"')}, update_modified=True)
    _set(row, voice_validation=dict(state='Uploaded', source_version=head['VersionId']))
    _queue(row)
    return dict(media_id=row.media_id, status='pending', validation_state='Queued')


@frappe.whitelist()
def status(task_name, media_id, operator_session_token):
    row, _task, _profile, _session = owned(task_name, media_id, operator_session_token)
    validation = _validation(row)
    return dict(media_id=row.media_id, status=row.status, validation_state=validation.get('state'),
        duration_seconds=validation.get('duration_seconds'), message=validation.get('message'),
        code=validation.get('code'), stage=validation.get('stage'))


@frappe.whitelist()
def retry_validation(task_name, media_id, operator_session_token):
    row, _task, _profile, _session = owned(task_name, media_id, operator_session_token, writing=True)
    row = frappe.get_doc('CFG Kanban Media', row.name, for_update=True)
    validation = _validation(row)
    age = (now_datetime()-get_datetime(validation.get('started_on') or validation.get('queued_on') or now_datetime())).total_seconds()
    if row.status != 'pending' or not validation.get('source_version'):
        frappe.throw('Only an uploaded pending clip can be retried')
    if validation.get('state') in ('Queued', 'Validating') and age < 120:
        return dict(media_id=row.media_id, status='pending', validation_state=validation['state'])
    _queue(row, cint(validation.get('attempt'))+1)
    return dict(media_id=row.media_id, status='pending', validation_state='Queued')


@frappe.whitelist()
def archive(task_name, media_id, operator_session_token):
    row, _task, _profile, _session = owned(task_name, media_id, operator_session_token, writing=True)
    row = frappe.get_doc('CFG Kanban Media', row.name, for_update=True)
    result = media.delete_object(row.media_id, permission_checked=True)
    playback = _validation(row).get('playback_media_id') or (uuid.uuid5(uuid.NAMESPACE_URL, row.media_id+':'+row.version_id+':voice-v1').hex if row.version_id else None)
    if playback and frappe.db.exists('CFG Kanban Media', playback):
        media.delete_object(playback, permission_checked=True)
    return result


@frappe.whitelist()
def view(task_name, media_id, operator_session_token):
    row, _task, _profile, _session = owned(task_name, media_id, operator_session_token)
    validation = _validation(row)
    if row.status != 'available' or validation.get('state') != 'Passed' or row.version_id != validation.get('source_version'):
        frappe.throw('Voice playback is waiting for successful stored-file validation')
    playback = media._get(validation.get('playback_media_id'))
    if (playback.reference_name != task_name or playback.reference_doctype != tasks.TASK
            or details(playback).get('voice_source') != row.media_id):
        tasks.deny('Voice playback identity changed')
    return media.create_view_url(playback.media_id, permission_checked=True)


def _download(client, row, destination, limits):
    reply = client.get_object(Bucket=row.bucket, Key=row.object_key, VersionId=row.version_id)
    try:
        if reply.get('VersionId') != row.version_id or cint(reply.get('ContentLength')) != row.size_bytes:
            raise runtime.VoiceError('STORED_OBJECT_CHANGED')
        body = reply['Body']; total = 0
        with destination.open('wb') as target:
            while True:
                chunk = body.read(65536)
                if not chunk:break
                total += len(chunk)
                if total > min(row.size_bytes, limits['maximum_bytes']):raise runtime.VoiceError('FILE_POLICY')
                target.write(chunk)
        if total != row.size_bytes:raise runtime.VoiceError('STORED_OBJECT_CHANGED')
    finally:
        reply['Body'].close()


def _register_playback(row, identity, key, decoded):
    if frappe.db.exists('CFG Kanban Media', identity):
        existing = media._get(identity)
        if (existing.reference_doctype != tasks.TASK or existing.reference_name != row.reference_name
                or details(existing).get('voice_source') != row.media_id
                or existing.checksum_value != decoded['playback_sha256']):
            raise runtime.VoiceError('PLAYBACK_IDENTITY')
        return existing
    created = frappe.get_doc(dict(doctype='CFG Kanban Media', media_id=identity, status='pending',
        media_class=row.media_class, reference_doctype=row.reference_doctype, reference_name=row.reference_name,
        app_id=row.app_id, environment=row.environment, bucket=row.bucket, object_key=key,
        original_filename='voice-playback.wav', content_type='audio/wav', size_bytes=decoded['playback_bytes'],
        checksum_algorithm='SHA-256', checksum_value=decoded['playback_sha256'],
        retention_class=row.retention_class, access_classification=row.access_classification,
        upload_idempotency_key=canonical_key('voice-playback', row.media_id, row.version_id),
        confirmation_token_hash=media._token_hash(uuid.uuid4().hex), created_by=row.created_by,
        operator_employee=row.operator_employee, operator_session=row.operator_session,
        created_at=now_datetime(), extensions_json=frappe.as_json({'cfg_kanban':{
            'evidence_kind':'voice-playback','voice_source':row.media_id,'voice_validation':{'state':'Pending Storage'}}}))).insert(ignore_permissions=True)
    # Register before writing any derivative bytes, including worker crash/retry paths.
    frappe.db.commit()
    return created


def _conditional_put(client, options):
    # Inject before signing: works with the deployed older SDK without adding a
    # newer PutObject model parameter or weakening the conditional request.
    event, identity = 'before-sign.s3.PutObject', 'cfg-voice-'+uuid.uuid4().hex
    def conditional(request, **_kwargs):
        request.headers['If-None-Match'] = '*'
    client.meta.events.register(event, conditional, unique_id=identity)
    try:
        return client.put_object(**options)
    finally:
        client.meta.events.unregister(event, unique_id=identity)


def _playback(client, row, output, decoded, config):
    identity = uuid.uuid5(uuid.NAMESPACE_URL, row.media_id+':'+row.version_id+':voice-v1').hex
    key = row.object_key.rsplit('/', 2)[0]+'/'+identity+'/voice-playback.wav'
    rendered = _register_playback(row, identity, key, decoded)
    data = output.read_bytes()
    if rendered.version_id:
        head = client.head_object(Bucket=row.bucket, Key=key, VersionId=rendered.version_id)
    else:
        # HEAD of a missing private object may be 403 without ListBucket. Create
        # conditionally instead: 412 means an object exists and must be verified.
        options = dict(Bucket=row.bucket, Key=key, Body=data, ContentType='audio/wav',
            ContentMD5=base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode('ascii'),
            Metadata={'media-id':identity, 'app-id':media.APP_ID, 'sha256':decoded['playback_sha256']},
            CacheControl='private, no-store', ServerSideEncryption='AES256')
        if config.get('kms_key_arn'):
            options.update(ServerSideEncryption='aws:kms', SSEKMSKeyId=config['kms_key_arn'])
        try:
            reply = _conditional_put(client, options)
        except Exception as error:
            if str(getattr(error, 'response', {}).get('Error', {}).get('Code')) not in ('412','PreconditionFailed'):
                raise
            head = client.head_object(Bucket=row.bucket, Key=key)
        else:
            version = reply.get('VersionId')
            if not version or version == 'null':
                raise runtime.VoiceError('PLAYBACK_IDENTITY')
            head = client.head_object(Bucket=row.bucket, Key=key, VersionId=version)
    if (not head.get('VersionId') or head['VersionId']=='null' or cint(head.get('ContentLength')) != len(data)
            or head.get('ContentType') != 'audio/wav' or head.get('Metadata',{}).get('media-id') != identity
            or head.get('Metadata',{}).get('app-id') != media.APP_ID
            or head.get('Metadata',{}).get('sha256') != decoded['playback_sha256']):
        raise runtime.VoiceError('PLAYBACK_IDENTITY')
    # Persist the exact stored version while still pending. A later worker retry
    # can verify it without writing a duplicate object version.
    rendered.db_set({'version_id':head['VersionId'], 'etag':str(head.get('ETag') or '').strip('"')}, update_modified=True)
    frappe.db.commit()
    return dict(identity=identity, key=key, head=head)


def _diagnostic(error, stage):
    def safe(value):
        return str(value)[:80] if re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}', str(value)) else ''
    aws_code = safe(getattr(error, 'response', {}).get('Error', {}).get('Code', ''))
    return dict(stage=stage, error_type=safe(type(error).__name__), aws_code=aws_code,
        operation=safe(getattr(error, 'operation_name', '')))


def _failure_message(error, stage, invalid, diagnostic):
    if invalid:
        return MESSAGES.get(str(error), 'The recording could not be validated. Remove it and record again.')
    if diagnostic['aws_code'] in ('403','AccessDenied','AccessDeniedException','KMSAccessDeniedException'):
        return 'Private audio storage access was denied during '+stage+'. Ask the administrator to check the media-prefix permissions; keep the clip.'
    if diagnostic['aws_code'] in ('409','ConditionalRequestConflict'):
        return 'Another playback write was in progress. Retry validation for this same clip.'
    if stage == 'Decode Audio':
        return 'The voice decoder could not finish. Ask the administrator to check the separate runtime; keep the clip.'
    return 'Voice validation stopped during '+stage+'. Ask the administrator to inspect this clip status before retrying.'


def validate_upload(media_id):
    """RQ worker. SQL leases fence crashes/retries; decoders never receive AWS credentials."""
    row = media._get(media_id)
    if row.reference_doctype != tasks.TASK or row.media_class != 'maintenance-evidence' or not is_audio(row):return
    task = frappe.get_doc(tasks.TASK, row.reference_name, for_update=True)
    row = frappe.get_doc('CFG Kanban Media', row.name, for_update=True)
    validation = _validation(row)
    if (row.status != 'pending' or validation.get('state') != 'Queued'
            or not row.version_id or row.version_id != validation.get('source_version')
            or details(row).get('voice_policy') != policy(task)):return
    lease = uuid.uuid4().hex
    validation.update(state='Validating', lease=lease, started_on=str(now_datetime()))
    _set(row, voice_validation=validation)
    frappe.db.commit()
    previous_user = frappe.session.user
    stage = 'Storage Configuration'
    try:
        limits = policy(task); config = media._config(row)
        client = media._s3_client(dict(config, route_artifact=True))
        with tempfile.TemporaryDirectory(prefix='cfg-task-voice-') as directory:
            source, output = Path(directory)/'input', Path(directory)/'playback.wav'
            stage = 'Read Source'
            _download(client, row, source, limits)
            stage = 'Decode Audio'
            decoded = runtime.decode(frappe.conf, source, output, row.content_type, **limits)
            stage = 'Create Playback'
            playback = _playback(client, row, output, decoded, config)
        task = frappe.get_doc(tasks.TASK, row.reference_name, for_update=True)
        row = frappe.get_doc('CFG Kanban Media', row.name, for_update=True)
        if (row.status != 'pending' or _validation(row).get('lease') != lease
                or row.version_id != validation.get('source_version') or details(row).get('voice_policy') != policy(task)):return
        stage = 'Authorize Assignment'
        frappe.set_user(row.created_by)
        profile_name = frappe.db.get_value('CFG Kanban Operator Profile', {'employee':row.operator_employee, 'active':1}, 'name')
        profile = frappe.get_doc('CFG Kanban Operator Profile', profile_name) if profile_name else None
        if not profile:raise runtime.VoiceError('ASSIGNMENT_CHANGED')
        tasks.assert_action(task, profile, 'instructions' if details(row)['evidence_kind']=='instruction' else 'media')
        if details(row)['evidence_kind']=='progress' and task.status not in ('In Progress','Overdue','Correction Required'):
            raise runtime.VoiceError('ASSIGNMENT_CHANGED')
        stage = 'Save Playback'
        rendered = frappe.get_doc('CFG Kanban Media', playback['identity'], for_update=True)
        head = playback['head']
        if rendered.status not in ('pending', 'available'):
            raise runtime.VoiceError('PLAYBACK_IDENTITY')
        _set(rendered, voice_validation={'state':'Passed'})
        rendered.db_set({'status':'available','version_id':head['VersionId'],
            'etag':str(head.get('ETag') or '').strip('"'),'confirmed_at':now_datetime()},update_modified=True)
        validation.update(state='Passed', playback_media_id=playback['identity'], duration_seconds=decoded['duration_seconds'],
            source_sha256=decoded['source_sha256'], codec=decoded.get('codec'), container=decoded.get('container'), decoded_seconds=decoded.get('decoded_seconds'), decoder_version='19.0.2', validated_on=str(now_datetime()), message='Stored audio validated')
        _set(row, voice_validation=validation)
        row.db_set({'status':'available','confirmed_at':now_datetime(),'checksum_value':decoded['source_sha256']}, update_modified=True)
        frappe.db.commit()
    except Exception as error:
        frappe.db.rollback()
        row = frappe.get_doc('CFG Kanban Media', row.name, for_update=True)
        if row.status == 'pending' and _validation(row).get('lease') == lease:
            invalid = isinstance(error, frappe.PermissionError) or (isinstance(error, runtime.VoiceError) and str(error) in {
                'FILE_POLICY','AUDIO_TYPE','AUDIO_CODEC','AUDIO_FRAME','AUDIO_TIMELINE','DURATION_LIMIT',
                'EMPTY_AUDIO','INVALID_AUDIO','STORED_OBJECT_CHANGED','PLAYBACK_IDENTITY','ASSIGNMENT_CHANGED'})
            diagnostic = _diagnostic(error, stage)
            code = (str(error) if isinstance(error, runtime.VoiceError) and re.fullmatch(r'[A-Z_]{1,80}', str(error))
                else 'ASSIGNMENT_CHANGED' if isinstance(error, frappe.PermissionError)
                else 'STORAGE_ERROR' if diagnostic['aws_code'] else 'VALIDATION_ERROR')
            validation.update(state='Rejected' if invalid else 'Retryable', code=code,
                stage=stage, diagnostic=diagnostic, message=_failure_message(error, stage, invalid, diagnostic))
            _set(row, voice_validation=validation)
            if invalid:row.db_set({'status':'quarantined','quarantine_reason':validation['message']},update_modified=True)
            frappe.db.commit()
    finally:
        frappe.set_user(previous_user)
