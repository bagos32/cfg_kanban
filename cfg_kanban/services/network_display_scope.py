"""Explicit, delegated, read-only scope for multi-company browser displays.

The request stays Guest. A bounded metadata plan checks every selected source;
only the current source (and a receipt's previous source) builds business data.
No saved Company scope can be silently reduced to the approving user's subset.
"""
import hashlib
import json

import frappe
from frappe.model import get_permitted_fields
from cfg_kanban.services.display_read_access import readable_rows

PROFILE = 'CFG Kanban Dashboard Profile'
COMPANY_ROW = 'CFG Kanban Display Company'
STOCK_COMPANY = 'CFG Kanban Stock Company'
SEQUENCE = 'Profile Sequence'
STOCK = 'Stock Balance'
MAX_COMPANIES = 8
VIEWS = ('Station Display', 'Plant Queue', 'Supervisor Sequence Control',
         'Sales Order Delivery Queue', 'Service Task Floor', 'Process Synchronization Board', STOCK, SEQUENCE)
PROFILE_FIELDS = ['name', 'profile_name', 'active', 'view_type', 'modified', 'company']


def _deny():
    frappe.throw('This Display cannot read its complete approved scope. Review Approved Companies, '
                 'source Profiles and the approving user Read permissions.', frappe.PermissionError)


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def companies(value, primary):
    if value is None:
        value = [primary]
    if not isinstance(value, (list, tuple)) or not 1 <= len(value) <= MAX_COMPANIES:
        frappe.throw('Select between 1 and 8 Approved Companies, including the Primary Company')
    names = [r.get('company') if isinstance(r, dict) or hasattr(r, 'get') else r for r in value]
    if any(not isinstance(name, str) or not name.strip() for name in names) or len(set(names)) != len(names) or primary not in names:
        frappe.throw('Select distinct Approved Companies and include the Primary Company')
    return sorted(names)


def settings(value, primary):
    names = companies(value, primary)
    return dict(approved_companies=[dict(company=name) for name in names], company_scope_hash=_hash(names))


def approved(device, user):
    # Legacy devices remain limited to their original single Company. Blank never
    # means all Companies. The scalar hash also binds cookies' render receipts.
    names = companies(device.get('approved_companies') or None, device.company)
    if device.get('company_scope_hash') and device.company_scope_hash != _hash(names):
        _deny()
    _fields('Company', ['name'], user)
    rows = readable_rows('Company', user=user, fields=['name'],
        filters={'name': ['in', names]}, limit_page_length=MAX_COMPANIES+1)
    if set(names) != {r.name for r in rows}:
        _deny()
    return names


def _fields(doctype, fields, user, parent=None):
    if not set(fields).issubset(set(get_permitted_fields(doctype, user=user,
            parenttype=parent, permission_type='read', ignore_virtual=True))):
        _deny()


def table(doctype, fieldname, child, kind, user):
    meta = frappe.get_meta(doctype)
    field = meta.get_field(fieldname)
    if not field or field.fieldtype != kind or field.options != child:
        _deny()
    if int(field.permlevel or 0) and int(field.permlevel) not in meta.get_permlevel_access(permission_type='read', user=user):
        _deny()


def plan(device):
    from cfg_kanban.services import dashboard_sequence as sequence
    user = device.authorized_by
    names = approved(device, user)
    _fields(PROFILE, PROFILE_FIELDS, user)
    roots = readable_rows(PROFILE, user=user, fields=PROFILE_FIELDS,
        filters={'name': device.dashboard_profile}, limit_page_length=1)
    if not roots:
        _deny()
    root = frappe.get_doc(PROFILE, device.dashboard_profile)
    if root.view_type == SEQUENCE:
        selection = sequence._display_selection(root, user)
        source_names = sorted({r['profile'] for r in selection['entries']})
        sources = readable_rows(PROFILE, user=user, fields=PROFILE_FIELDS,
            filters={'name': ['in', source_names]}, limit_page_length=21)
        if set(source_names) != {r.name for r in sources}:
            _deny()
    else:
        selection, sources = None, roots
    def company_allowed(row):
        return row.company in names or (not row.company and row.view_type in (STOCK, SEQUENCE))
    if not root.active or root.view_type not in VIEWS or not company_allowed(root):
        _deny()
    if any(not r.active or r.view_type not in VIEWS or r.view_type == SEQUENCE or not company_allowed(r) for r in sources):
        _deny()
    stock = sorted(r.name for r in sources if r.view_type == STOCK)
    stock_scopes = []
    if stock:
        table(PROFILE, 'stock_companies', STOCK_COMPANY, 'Table', user)
        fields = ['name', 'parent', 'company']
        _fields(STOCK_COMPANY, fields, user, PROFILE)
        filters = dict(parent=['in', stock], parenttype=PROFILE, parentfield='stock_companies')
        # Bounded metadata-only completeness check, never quantity data.
        raw = frappe.get_all(STOCK_COMPANY, fields=fields, filters=filters, limit_page_length=161)
        visible = readable_rows(STOCK_COMPANY, user=user, parent_doctype=PROFILE,
            fields=fields, filters=filters, limit_page_length=161)
        if len(raw) > 160 or {r.name for r in raw} != {r.name for r in visible}:
            _deny()
        if any(not r.company or r.company not in names for r in visible):
            _deny()
        if any(not 1 <= sum(r.parent == name for r in visible) <= MAX_COMPANIES for name in stock):
            _deny()
        stock_scopes = [dict(r) for r in visible]
    revision = _hash([root.name, root.modified, names, [dict(r) for r in sorted(sources, key=lambda r:r.name)], sorted(stock_scopes, key=lambda r:r['name']),
                      selection['version'] if selection else None])
    result = dict(device=device, user=user, root=root, sources={r.name:r for r in sources},
                  selection=selection, revision=revision, cache={})
    # Transient Python attribute, not a persisted DocType field or as_dict value.
    object.__setattr__(root, '_cfg_display_plan', result)
    return root


def attached(profile):
    return vars(profile).get('_cfg_display_plan')


def source(profile, name):
    from cfg_kanban.services import network_display as network
    p = attached(profile)
    if not p or name not in p['sources']:
        _deny()
    if name in p['cache']:
        return p['cache'][name]
    row = p['sources'][name]
    if row.view_type == STOCK:
        from cfg_kanban.services.stock_balance_floor import _display_snapshot
        doc = frappe.get_doc(PROFILE, name)
        data = _display_snapshot(doc, p['user'])
        # Recheck the actual saved list, not just the plan's metadata adapter.
        names = companies(p['device'].get('approved_companies') or None, p['device'].company)
        if any(r.get('company') not in names for r in doc.stock_companies):
            _deny()
    else:
        doc = network.profile_scope(name, row.company, p['user'])
        if row.view_type == 'Sales Order Delivery Queue':
            from cfg_kanban.services.sales_delivery_queue import snapshot
            data = snapshot(doc, p['user'])
        elif row.view_type == 'Service Task Floor':
            from cfg_kanban.services.service_task_floor import snapshot
            data = snapshot(doc, p['user'])
        elif row.view_type == 'Process Synchronization Board':
            from cfg_kanban.services.process_sync_board import snapshot
            data = snapshot(doc, p['user'])
        else:
            from cfg_kanban.services.display_production import snapshot
            # Company is the selected source's Company, never the primary device
            # Company's implicit filter. Only these values reach the provider.
            context = frappe._dict(company=row.company, authorized_by=p['user'])
            data = snapshot(context, doc)
    if any(str(doc.get(key)) != str(row.get(key)) for key in ('name', 'modified', 'company', 'view_type', 'active')):
        _deny()
    data = dict(data)
    data.pop('snapshot_token', None)  # Desk-only warehouse drill token has no TV use.
    read_scope = data.pop('_display_scope', None)
    if read_scope is None:
        # Providers already recheck native source/field rights on each call.
        # Bind visible membership, not quantities or elapsed-time counters: normal
        # progress must not make a just-rendered receipt impossible to acknowledge.
        membership = dict(mode=data.get('mode'),
            rows=sorted(str(r.get('name') or r.get('resource') or r.get('item_code')) for r in data.get('rows') or []),
            stations=[(s.get('workstation'), sorted(str(r.get('name')) for r in s.get('rows') or [])) for s in data.get('stations') or []],
            columns=data.get('columns'))
        read_scope = _hash(membership)
    data['profile'] = dict(data['profile'], access_mode='Read Only', can_control_dispatch=False)
    data['profile']['refresh_seconds'] = data['profile'].get('refresh_seconds') or data['profile'].get('refresh_interval_seconds') or 30
    p['cache'][name] = (data, read_scope)
    return p['cache'][name]


def snapshot(profile, position=0, version=None):
    from cfg_kanban.services import dashboard_sequence as sequence
    p = attached(profile)
    if p['selection']:
        # Positions are indices into this device's saved sequence, not profile IDs.
        selection = dict(p['selection'])
        index = sequence.lists.integer(position, 0, 0, 19, 'Sequence position')
        if index >= len(selection['entries']) or (version and version != selection['version']):
            index = 0
        entry = selection['entries'][index]
        selection.update(index=index, current_profile=entry['profile'], page_seconds=entry['page_seconds'])
        name = entry['profile']
    else:
        selection, name = None, profile.name
    data, read_scope = source(profile, name)
    data = dict(data, _receipt_scope=dict(plan_revision=p['revision'], source_profile=name, read_scope=read_scope))
    if selection:
        data['sequence'] = selection
    return data


def receipt_matches(profile, proof):
    p = attached(profile)
    if not p or proof.get('plan_revision') != p['revision'] or proof.get('source_profile') not in p['sources']:
        return False
    _data, read_scope = source(profile, proof['source_profile'])
    return proof.get('read_scope') == read_scope


def validate(device):
    profile = plan(device)
    for name in attached(profile)['sources']:
        source(profile, name)
    return profile
