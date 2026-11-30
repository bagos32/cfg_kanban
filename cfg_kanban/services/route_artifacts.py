"""Private, versioned route artifacts in the EXISTING media bucket. Metadata only in ERP.

Not a media evidence class: JSON is isolated under route-planning/, with an explicit
reviewed expiry and exact-key version cleanup. Evidence retention is never changed.
"""
import datetime as dt
import gzip
import hashlib
import json
import re
import uuid
import frappe
from frappe.utils import now_datetime, get_datetime
from cfg_kanban.services import media
from cfg_kanban.services import route_planner as planner
from cfg_kanban.integrations import google_road_details as details

DOC = 'CFG Kanban Route Artifact'
MAX_FILE = 524288


def _on(value):
    return value in (1, '1', True)


def policy(setup):
    if setup is None or not _on(setup.get('google_road_storage_enabled')):
        return None
    details.validate_settings(setup)
    config = dict(media._config(), route_artifact=True)  # Same enabled storage settings, deployment overrides and workload identity.
    days = int(setup.google_road_retention_days)
    return dict(config=config, days=days, key=planner.model.fingerprint(dict(
        company=setup.company, reference=setup.google_road_storage_review_reference, days=days,
        bucket=config['bucket'], region=config['region'], environment=config['environment'])))


def _save(doc, insert=False):
    doc.flags.cfg_route_artifact = True
    return doc.insert(ignore_permissions=True) if insert else doc.save(ignore_permissions=True)


def _sources(snapshot):
    refs = {('Company', snapshot['trip']['company']), (planner.office.TRIP, snapshot['trip']['name'])}
    refs.update(('Sales Order', row['sales_order']) for row in snapshot['lines'])
    refs.update(('CFG Kanban Customer Scan Point', row['customer_scan_point']) for row in snapshot['stops'])
    refs.update(('Warehouse', row['name']) for row in snapshot['warehouses'])
    return sorted(refs)


def store(request, snapshot, content, setup):
    """Worker only. Called after Google and source checks; releases locks before S3 upload.

    Pending metadata commits before PUT. A crash/orphan remains discoverable for cleanup.
    Exact versions are accessible only after the request publishes successfully.
    """
    approved = policy(setup)
    if not approved:
        return None
    config = approved['config']
    identity = uuid.uuid4().hex
    namespace = hashlib.sha256((frappe.local.site+'\0'+request.company).encode()).hexdigest()[:32]
    key = f"{config['environment']}/{media.APP_PREFIX}/route-planning/{namespace}/{identity}/proposal.json.gz"
    raw = planner.model.encode(dict(schema=1, request=request.name, trip=request.delivery_trip,
        company=request.company, original=[dict(stop_key=r['stop_key'],site_name=r['site_name'],customer=r['customer']) for r in snapshot['stops']],
        content={k:v for k,v in content.items() if k not in ('request_token','requested_by')})).encode()
    if len(raw) > MAX_FILE:
        raise ValueError('Route artifact exceeds the supported size')
    data = gzip.compress(raw, mtime=0)
    doc = frappe.get_doc(dict(doctype=DOC, delivery_trip=request.delivery_trip, company=request.company,
        preview_request=request.name, status='Pending', bucket=config['bucket'], region=config['region'],
        environment=config['environment'], object_key=key, artifact_id=identity,
        content_sha256=hashlib.sha256(raw).hexdigest(), size_bytes=len(data), uncompressed_size=len(raw),
        policy_key=approved['key'], retention_days=approved['days'], review_reference=setup.google_road_storage_review_reference, source_references_json=json.dumps(_sources(snapshot)),
        created_on=now_datetime(), expires_on=now_datetime()+dt.timedelta(days=approved['days']),
        created_by=frappe.session.user, cleanup_authorized=1))
    _save(doc, insert=True)
    frappe.db.commit()  # No document lock is held across S3 or token refresh.
    try:
        client = media._s3_client(config)
        if client.get_bucket_versioning(Bucket=config['bucket']).get('Status') != 'Enabled':
            raise ValueError('Route artifact storage requires versioning on the existing private bucket')
        encryption = dict(ServerSideEncryption='aws:kms',SSEKMSKeyId=config['kms_key_arn']) if config.get('kms_key_arn') else dict(ServerSideEncryption='AES256')
        response = client.put_object(Bucket=config['bucket'],Key=key,Body=data,ContentType='application/json',
            ContentEncoding='gzip',CacheControl='private, no-store',**encryption)
        version = response.get('VersionId')
        if not version or version == 'null':
            raise ValueError('S3 did not return an immutable route artifact version')
        doc = frappe.get_doc(DOC,doc.name,for_update=True)
        doc.version_id, doc.status = version, 'Available'
        _save(doc);frappe.db.commit()
        return doc.name
    except Exception:
        frappe.db.rollback()
        doc = frappe.get_doc(DOC,doc.name,for_update=True)
        doc.status = 'Storage Failed'
        _save(doc);frappe.db.commit()
        # Fixed error only; no S3 URL, customer content or credential details are logged.
        raise ValueError('Private route storage failed; no new Google request was attempted') from None


def _authorized(name):
    doc = frappe.get_doc(DOC,name)
    doc.check_permission('read')
    trip = planner._authorize(doc.delivery_trip)
    if trip.company != doc.company:
        frappe.throw('Route artifact belongs to another Company',frappe.PermissionError)
    for doctype,name in json.loads(doc.source_references_json or '[]'):
        planner.office._read(doctype,name)
    setups = planner._current_rows(planner.SETTINGS,{'company':doc.company},['name'])
    setup = planner.office._read(planner.SETTINGS,setups[0].name) if len(setups)==1 else None
    approved = policy(setup)
    if not approved or approved['key'] != doc.policy_key:
        frappe.throw('Route storage policy changed or was revoked; review access before reopening this artifact')
    request = planner.office._read('CFG Kanban Google Preview',doc.preview_request)
    if request.company != doc.company or request.delivery_trip != doc.delivery_trip or request.status != 'Preview Sent':
        frappe.throw('This route artifact has no successfully completed planning request')
    if doc.status != 'Available' or get_datetime(doc.expires_on) <= now_datetime():
        frappe.throw('This route artifact is unavailable or its approved retention has expired')
    if not _safe_key(doc):
        frappe.throw('Invalid route storage reference')
    return doc, approved['config']


def _safe_key(doc):
    expected = rf"{re.escape(doc.environment)}/{media.APP_PREFIX}/route-planning/[a-f0-9]{{32}}/{re.escape(doc.artifact_id)}/proposal\.json\.gz"
    return bool(re.fullmatch(expected,doc.object_key) and re.fullmatch('[a-f0-9]{32}',doc.artifact_id))


@frappe.whitelist(methods=['POST'])
def get_view(artifact_name):
    doc,config = _authorized(artifact_name)
    remaining = int((get_datetime(doc.expires_on)-now_datetime()).total_seconds())
    if remaining < 1:
        frappe.throw('This route artifact retention has expired')
    ttl = min(60,remaining)
    try:
        url = media._s3_client(config).generate_presigned_url('get_object',Params=dict(Bucket=doc.bucket,
            Key=doc.object_key,VersionId=doc.version_id,ResponseCacheControl='private, no-store'),ExpiresIn=ttl)
    except Exception:
        url = None
    if not url:
        frappe.throw('Could not authorize the private S3 route view; check storage service access')
    return dict(artifact=doc.name,trip=doc.delivery_trip,company=doc.company,request=doc.preview_request,
        url=url,expires_in=ttl,display_seconds=min(300,remaining),sha256=doc.content_sha256,uncompressed_size=doc.uncompressed_size)


def artifact_has_permission(doc,user=None,ptype=None,**kwargs):
    if ptype not in (None,'read','select'):
        return False
    try:
        for doctype,name in json.loads(doc.source_references_json or '[]'):
            source = frappe.get_doc(doctype,name)
            if not frappe.has_permission(doctype,'read',doc=source,user=user or frappe.session.user,throw=False):
                return False
    except Exception:
        return False
    return None


def artifact_query_conditions(user=None):
    from cfg_kanban.services.google_route_preview import preview_query_conditions
    return preview_query_conditions(user).replace('tabCFG Kanban Google Preview','tabCFG Kanban Route Artifact')


def cleanup_expired():
    """Scheduler only. Never list/delete an evidence prefix or use a bucket-wide lifecycle."""
    rows = frappe.get_all(DOC,filters={'expires_on':['<=',now_datetime()],
        'status':['in',['Pending','Available','Storage Failed','Deleting','Deletion Failed']]},pluck='name',limit_page_length=50)
    for name in rows:
        doc = frappe.get_doc(DOC,name,for_update=True)
        if doc.status not in ('Pending','Available','Storage Failed','Deleting','Deletion Failed') or not doc.cleanup_authorized or not _safe_key(doc) or get_datetime(doc.expires_on)>now_datetime():
            frappe.db.rollback();continue
        config = dict(region=doc.region, route_artifact=True)
        doc.status = 'Deleting';_save(doc);frappe.db.commit()
        try:
            client=media._s3_client(config)
            # Include every version of this unique artifact key, including an interrupted PUT.
            page={};versions=[]
            while True:
                result=client.list_object_versions(Bucket=doc.bucket,Prefix=doc.object_key,MaxKeys=100,**page)
                versions += [r['VersionId'] for r in result.get('Versions',[])+result.get('DeleteMarkers',[]) if r['Key']==doc.object_key]
                if len(versions)>1000:
                    raise ValueError('Too many route artifact versions; operations review required')
                if not result.get('IsTruncated'):break
                page=dict(KeyMarker=result['NextKeyMarker'],VersionIdMarker=result.get('NextVersionIdMarker',''))
            for version in versions:
                client.delete_object(Bucket=doc.bucket,Key=doc.object_key,VersionId=version)
            doc=frappe.get_doc(DOC,name,for_update=True);doc.status='Expired';doc.deleted_on=now_datetime();_save(doc);frappe.db.commit()
        except Exception:
            frappe.db.rollback();doc=frappe.get_doc(DOC,name,for_update=True);doc.status='Deletion Failed';_save(doc);frappe.db.commit()
            return  # Avoid repeating up to 50 failing network operations in one scheduler run.


@frappe.whitelist(methods=['POST'])
def inspect_storage(company):
    """Read-only readiness probe. No Google request, object write or bucket-policy change."""
    frappe.only_for(('System Manager','CFG Kanban System Maintenance'))
    planner.office._company(company)
    planner.office._read('Company',company)
    try:
        config = dict(media._config(), route_artifact=True)
        result = media._s3_client(config).get_bucket_versioning(Bucket=config['bucket'])
        ready = result.get('Status') == 'Enabled'
        return dict(ready=ready, existing_media_bucket=True, google_requests=0, object_writes=0,
            message='Existing private bucket versioning is enabled. Verify route-prefix IAM, KMS, CORS and retention separately.' if ready else 'Enable or resume versioning on the existing private bucket before route storage.')
    except Exception:
        pass
    frappe.throw('Could not inspect the existing private bucket; check configured storage and GetBucketVersioning permission')
