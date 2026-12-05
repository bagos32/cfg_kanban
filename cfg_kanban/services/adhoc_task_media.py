"""Instruction pictures and report-bound photos in the existing private registry.

No audio is admitted in increment one: a separate stored-duration validator is
required before voice playback can be enabled.
"""
import json

import frappe
from frappe.utils import cint
from cfg_kanban.services import adhoc_tasks as tasks, media
from cfg_kanban.services.idempotency import canonical_key
from cfg_kanban.services.operator_auth import require_operator

IMAGES = ('image/jpeg', 'image/png', 'image/webp')


def _rows(task):
    return frappe.get_all('CFG Kanban Media', filters={'reference_doctype': tasks.TASK,
        'reference_name': task.name, 'status': ['in', ['pending', 'available', 'failed', 'quarantined']]},
        fields=['media_id', 'status', 'content_type', 'extensions_json', 'operator_employee',
                'upload_idempotency_key', 'size_bytes', 'version_id'])


def _kind(row):
    return json.loads(row.extensions_json or '{}').get('cfg_kanban', {})


def _authorize(task_name, token, stage=None):
    task = frappe.get_doc(tasks.TASK, task_name, for_update=bool(stage))
    profile, session = require_operator(token, 'task_start' if stage == 'instruction' else None, workstation=task.workstation)
    if not task.adhoc_card:
        tasks.deny('Use this endpoint only for an Ad Hoc Task')
    if stage == 'instruction':
        tasks.assert_action(task, profile, 'instructions')
    elif stage == 'progress':
        tasks.assert_action(task, profile, 'media')
        if not task.started_on or task.status not in ('In Progress', 'Overdue', 'Correction Required'):
            frappe.throw('Start the Ad Hoc Task before adding progress evidence')
    elif stage:
        frappe.throw('Select instruction or progress evidence')
    else:
        tasks.assert_action(task, profile, 'view')
    return task, profile, session


@frappe.whitelist()
def create_upload_url(task_name, stage, original_filename, content_type, size_bytes,
                      idempotency_key, operator_session_token, report_token=None):
    task, profile, session = _authorize(task_name, operator_session_token, stage)
    snapshot = json.loads(task.adhoc_snapshot)
    if content_type not in IMAGES or not 0 < cint(size_bytes) <= min(tasks.MAX_PHOTO_BYTES, cint(snapshot['adhoc_photo_max_mb'])*1024*1024):
        frappe.throw('Select an allowed photo within this Card size limit; voice is not enabled yet')
    if not idempotency_key or len(str(idempotency_key)) > 128:
        frappe.throw('A photo upload identity is required')
    report = None
    if stage == 'progress':
        if not isinstance(report_token, str) or not 16 <= len(report_token) <= 128:
            frappe.throw('A progress update identity is required for its photos')
        report = canonical_key('adhoc-progress', task.name, profile.employee, report_token)
        if any(row.report_key == report for row in task.adhoc_updates):
            frappe.throw('This progress update has already been recorded')
    key = canonical_key('adhoc-photo', task.name, profile.employee, stage, idempotency_key)
    rows = [row for row in _rows(task) if row.content_type in IMAGES]
    same = next((row for row in rows if row.upload_idempotency_key == key), None)
    relevant = [row for row in rows if _kind(row).get('evidence_kind') == stage
        and (stage == 'instruction' or _kind(row).get('report_key') == report)]
    limit = cint(snapshot['adhoc_instruction_photos' if stage == 'instruction' else 'adhoc_progress_photos'])
    if not same and len(relevant) >= limit:
        frappe.throw('Photo limit reached; remove an unused picture before uploading another')
    if same and (_kind(same).get('report_key') != report or same.operator_employee != profile.employee):
        tasks.deny('This upload identity belongs to another update')
    return media.create_upload_url(tasks.TASK, task.name, original_filename, content_type, size_bytes,
        'maintenance-evidence', key, permission_checked=True, operator_employee=profile.employee,
        operator_session=session.name, extensions={'cfg_kanban': {'evidence_kind': stage, 'report_key': report}})


def _owned(task_name, media_id, token, writing=False):
    row = media._get(media_id)
    if row.reference_doctype != tasks.TASK or row.reference_name != task_name:
        tasks.deny('Media does not belong to this Task')
    details = _kind(row)
    task, profile, session = _authorize(task_name, token, details.get('evidence_kind') if writing else None)
    if row.content_type not in IMAGES or details.get('evidence_kind') not in ('instruction', 'progress'):
        tasks.deny('This media is not a supported Ad Hoc Task picture')
    if writing and details.get('evidence_kind') == 'progress':
        if row.operator_employee != profile.employee or any(x.report_key == details.get('report_key') for x in task.adhoc_updates):
            tasks.deny('Recorded progress evidence is immutable; only its author can change an unreported picture')
    return row, task, profile, session


@frappe.whitelist()
def confirm_upload(task_name, media_id, confirmation_token, operator_session_token):
    if media._get(media_id).content_type.startswith('audio/'):
        from cfg_kanban.services.task_voice import confirm_upload as operation
        return operation(task_name, media_id, confirmation_token, operator_session_token)
    _owned(task_name, media_id, operator_session_token, writing=True)
    return media.confirm_upload(media_id, confirmation_token, permission_checked=True)


@frappe.whitelist()
def archive(task_name, media_id, operator_session_token):
    if media._get(media_id).content_type.startswith('audio/'):
        from cfg_kanban.services.task_voice import archive as operation
        return operation(task_name, media_id, operator_session_token)
    _owned(task_name, media_id, operator_session_token, writing=True)
    return media.delete_object(media_id, permission_checked=True)


@frappe.whitelist()
def view(task_name, media_id, operator_session_token):
    if media._get(media_id).content_type.startswith('audio/'):
        from cfg_kanban.services.task_voice import view as operation
        return operation(task_name, media_id, operator_session_token)
    _owned(task_name, media_id, operator_session_token)
    return media.create_view_url(media_id, permission_checked=True)


def assert_instructions_ready(task):
    rows = [row for row in _rows(task) if _kind(row).get('evidence_kind') == 'instruction']
    if any(row.status != 'available' for row in rows):
        frappe.throw('Finish or remove every instruction picture before publishing')
    if any(row.content_type.startswith('audio/') and not _validated_voice(row, task) for row in rows):
        frappe.throw('Finish stored voice validation or remove the clip before publishing')
    if len([row for row in rows if row.content_type in IMAGES]) > cint(json.loads(task.adhoc_snapshot)['adhoc_instruction_photos']):
        frappe.throw('Instruction picture limit exceeded')


def validate_progress_media(task, profile, report_key, media_ids):
    if len(media_ids) != len(set(media_ids)):
        frappe.throw('Select each progress picture once')
    selected = [media._get(identity) for identity in media_ids]
    audio = [row for row in selected if row.content_type.startswith('audio/')]
    if len(audio) > 1:
        frappe.throw('One voice clip is allowed per progress update')
    if len([row for row in selected if row.content_type in IMAGES]) > cint(json.loads(task.adhoc_snapshot)['adhoc_progress_photos']):
        frappe.throw('Progress picture limit exceeded')
    for media_id in media_ids:
        row = media._get(media_id)
        if (row.reference_doctype != tasks.TASK or row.reference_name != task.name
                or row.operator_employee != profile.employee or row.status != 'available'
                or (row.content_type not in IMAGES and not _validated_voice(row, task)) or _kind(row).get('report_key') != report_key
                or _kind(row).get('evidence_kind') != 'progress'):
            tasks.deny('Progress picture is outside this Task, author or update')


@frappe.whitelist()
def gallery(task_name, operator_session_token):
    task, profile, _session = _authorize(task_name, operator_session_token)
    rows = media.list_reference_media(tasks.TASK, task.name, permission_checked=True,
        statuses=['pending', 'available', 'failed', 'quarantined'])
    rows = [row for row in rows if row.evidence_kind in ('instruction', 'progress')]
    recorded = {row.report_key for row in task.adhoc_updates}
    for row in rows:
        row['can_remove'] = bool((row.evidence_kind == 'instruction' and task.status == tasks.DRAFT and tasks.supervisor(task, profile))
            or (row.evidence_kind == 'progress' and row.operator_employee == profile.employee
                and row.report_key not in recorded and task.status in ('In Progress', 'Overdue', 'Correction Required')))
        if row.status == 'available' and row.content_type in IMAGES:
            row['preview_url'] = media.create_view_url(row.media_id, permission_checked=True)['url']
        if row.status == 'available' and row.content_type.startswith('audio/'):
            from cfg_kanban.services.task_voice import view
            row['audio_url'] = view(task.name, row.media_id, operator_session_token)['url']
    return rows


def _validated_voice(row, task):
    from cfg_kanban.services.task_voice import AUDIO, details, policy
    proof = details(row)
    return (row.content_type in AUDIO and proof.get('voice_policy') == policy(task)
        and proof.get('voice_validation', {}).get('state') == 'Passed'
        and proof['voice_validation'].get('source_version') == row.version_id)


@frappe.whitelist()
def progress_context(task_name, report_token, operator_session_token):
    task, profile, _session = _authorize(task_name, operator_session_token, 'progress')
    if not isinstance(report_token, str) or not 16 <= len(report_token) <= 128:
        frappe.throw('A stable progress identity is required')
    key = canonical_key('adhoc-progress', task.name, profile.employee, report_token)
    recorded = next((row for row in task.adhoc_updates if row.report_key == key), None)
    return dict(recorded=bool(recorded), report_key=key,
        media_ids=[row.media_id for row in _rows(task) if row.status == 'available'
            and row.operator_employee == profile.employee and _kind(row).get('report_key') == key])


def native_has_permission(doc, ptype=None, user=None, **kwargs):
    if (not doc or doc.get('reference_doctype') != tasks.TASK
            or not frappe.db.get_value(tasks.TASK, doc.get('reference_name'), 'adhoc_card')):
        return None
    if ptype not in (None, 'read', 'print', 'report', 'export'):
        return False
    return tasks.native_has_permission(frappe.get_doc(tasks.TASK, doc.reference_name), ptype, user)


def native_query_conditions(user=None):
    condition = tasks.native_query_conditions(user)
    if not condition:return None
    return "(`tabCFG Kanban Media`.reference_doctype!='CFG Kanban Task' OR `tabCFG Kanban Media`.reference_name IN (SELECT `tabCFG Kanban Task`.name FROM `tabCFG Kanban Task` WHERE "+condition+"))"
