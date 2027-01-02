"""Minimal production projection; never calls write-on-read queue maintenance.

The expensive projection is shared. Every delivery rechecks native row and field
access for its source records, even on cache hits. Auth sessions are not cached.
"""
import hashlib
import json
import time

import frappe
from frappe.model import get_permitted_fields
from cfg_kanban.services.display_read_access import readable_rows
from cfg_kanban.api import dashboard
from cfg_kanban.services.dispatch import overlay_entries
from cfg_kanban.services import workstation_followups

QUEUE = 'CFG Kanban Dispatch Queue'
QUEUE_FIELDS = ['name', 'process_execution', 'queue_position', 'sequence_source', 'expedite',
                'supervisor_priority', 'system_priority']
PUBLIC_FIELDS = ('name', 'operation', 'workstation', 'status', 'target_qty', 'processed_qty',
                 'good_qty', 'reject_qty', 'input_available_qty', 'progress_percent', 'readiness',
                 'work_order', 'job_card', 'item_code', 'item_name', 'effective_priority')


def _permission_fields(doctype, fields, user, parent_doctype=None):
    if not set(fields).issubset(set(get_permitted_fields(doctype, parenttype=parent_doctype, user=user, permission_type='read'))):
        frappe.throw('The display authorizing user cannot read all required production fields', frappe.PermissionError)


def _query(doctype, fields, filters, user, limit=1001, parent_doctype=None):
    _permission_fields(doctype, fields, user, parent_doctype)
    return readable_rows(doctype, fields=fields, filters=filters, user=user, limit_page_length=limit, parent_doctype=parent_doctype)


def _build(device, profile, stations):
    dependencies = {}
    documents = {}
    user = device.authorized_by

    def read(doctype, fields, filters, **kwargs):
        # Sales details never go to the TV. Only read them when a saved profile
        # explicitly needs their filters; native Sales permissions then apply.
        if doctype == 'Sales Order' and not (profile.customer or profile.production_line):
            return []
        fields = list(fields)
        if doctype in ('CFG Kanban Cycle', 'CFG Kanban Master', 'Job Card'):
            fields.append('company')
            filters = dict(filters, company=device.company)
        rows = _query(doctype, fields, filters, user, parent_doctype=kwargs.get("parent_doctype"))
        if len(rows) >= 1000:
            frappe.throw('Display scope is too large; narrow its Dashboard Profile')
        scope = dependencies.setdefault(doctype, {'fields': [], 'names': [], 'parent_doctype': kwargs.get('parent_doctype')})
        scope['fields'] = sorted(set(scope['fields']) | set(fields))
        scope['names'] = sorted(set(scope['names']) | {r.name for r in rows})
        documents.setdefault(doctype, {}).update({r.name:r for r in rows})
        return rows

    rows = dashboard._execution_rows(profile, stations, reader=read)
    cycles = documents.get('CFG Kanban Cycle', {})
    masters = documents.get('CFG Kanban Master', {})
    items = documents.get('Item', {})
    jobs = documents.get('Job Card', {})
    # Missing/denied parents must not fall back to an unrestricted projection.
    rows = [r for r in rows if r.kanban_cycle in cycles and r.kanban_master in masters
            and r.item_code in items and (not r.job_card or r.job_card in jobs)]
    work_orders = list({r.work_order for r in rows if r.work_order})
    orders = _query('Work Order', ['name', 'company'],
                    {'name': ['in', work_orders or ['__none__']], 'company': device.company}, user)
    allowed_orders = {r.name for r in orders}
    dependencies['Work Order'] = {'names': list(allowed_orders), 'fields': ['name', 'company']}
    rows = [r for r in rows if not r.work_order or r.work_order in allowed_orders]
    entries = _query(QUEUE, QUEUE_FIELDS,
                     {'process_execution': ['in', [r.name for r in rows] or ['__none__']]}, user)
    dependencies[QUEUE] = {'names': [r.name for r in entries], 'fields': QUEUE_FIELDS}
    # overlay_entries is pure. Fill only absent pause metadata for its existing
    # pure serializer; private/person fields are discarded by PUBLIC_FIELDS.
    result = overlay_entries(rows, {r.process_execution: r for r in entries})
    result, statistics = dashboard._station_projection(result)
    followups = workstation_followups.project(profile, stations, read)
    return {'rows': [{k: r.get(k) for k in PUBLIC_FIELDS} for r in result],
            'statistics': statistics, 'followups': followups, 'dependencies': dependencies,
            'created': time.time(), 'updated_at': str(frappe.utils.now_datetime())}


def _revalidate(cached, device):
    for doctype, scope in cached['dependencies'].items():
        _permission_fields(doctype, scope['fields'], device.authorized_by, scope.get('parent_doctype'))
        names = scope['names']
        if not names:
            continue
        filters = {'name': ['in', names]}
        if doctype in ('CFG Kanban Cycle', 'CFG Kanban Master', 'Job Card', 'Work Order'):
            filters['company'] = device.company
        allowed = _query(doctype, ['name'], filters, device.authorized_by, parent_doctype=scope.get('parent_doctype'))
        if set(names) != {r.name for r in allowed}:
            # Do not leak a warm cached row after native User Permission changes.
            frappe.throw('Display source permissions changed; office review required', frappe.PermissionError)


def snapshot(device, profile):
    selected = sorted((r for r in profile.workstations if r.enabled), key=lambda r: (r.display_order, r.idx))
    stations = [r.workstation for r in selected]
    # Entire profile (including child filters/revision) + explicit authority scope.
    basis = {'site': frappe.local.site, 'company': device.company, 'authority': device.authorized_by,
             'profile': profile.as_dict(), 'version': 4}
    encoded = json.dumps(basis, sort_keys=True, default=str)
    key = 'cfg-display-snapshot:' + hashlib.sha256(encoded.encode()).hexdigest()
    cached = frappe.cache.get_value(key, expires=True)
    if not cached:
        with frappe.cache.lock(key + ':build', timeout=15, blocking_timeout=2):
            cached = frappe.cache.get_value(key, expires=True)
            if not cached:
                cached = _build(device, profile, stations)
                frappe.cache.set_value(key, cached, expires_in_sec=min(30, max(10, int(profile.refresh_interval_seconds or 30))))
    _revalidate(cached, device)
    rows = [frappe._dict(r) for r in cached['rows']]
    depth = int(profile.queue_depth or 5)
    output = []
    pending = cached.get('followups', {})
    for name in stations:
        current = [r for r in rows if r.workstation == name]
        active = [r for r in current if r.status in ('In Progress', 'Paused')]
        queued = [r for r in current if r.status not in ('In Progress', 'Paused')]
        # Active work is paginated too; queue depth only limits the upcoming queue.
        output.append({'workstation': name, 'total_queued': len(queued),
                       'total_followups': len(pending.get(name, [])),
                       'rows': pending.get(name, []) + [{k: r.get(k) for k in PUBLIC_FIELDS} for r in active + queued[:depth]]})
    return {'updated_at': cached['updated_at'], 'data_age_seconds': max(0, time.time() - cached['created']),
            'profile': {'title': profile.profile_name, 'columns': int(profile.column_count or 3),
                'refresh_seconds': max(10, int(profile.refresh_interval_seconds or 30)),
                'show_alerts': bool(profile.show_alerts), 'show_statistics': bool(profile.show_statistics)},
            'statistics': cached['statistics'] if profile.show_statistics else {}, 'stations': output}
