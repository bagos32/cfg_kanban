"""Fresh read-only genealogy for a native user or a Company-scoped Employee.

The root is authorized before any graph query. Every public row is projected;
private foreign topology is collapsed, not returned as an alternate identifier.
"""
import re
import secrets

import frappe
from frappe.utils import cint, get_datetime, now_datetime

from cfg_kanban.services.genealogy_access import Reader, HU, deny, identity_text
from cfg_kanban.services import permission_bridge_model as permissions
from cfg_kanban.services import genealogy_graph as graph
from cfg_kanban.services.genealogy_evidence import Evidence

PAGE_SIZE = 100
HISTORY_PAGE_SIZE = 50


def _date_sort_key(value):
    return get_datetime(value).isoformat(sep=' ') if value else ''


def _sort_units(rows):
    return sorted(rows, key=lambda row: (abs(row.get('level') or 0),
        _date_sort_key(row.get('packed_on')), row.get('visible_code') or ''))


def _resolve_root(reader, scan_value=None, handling_unit=None):
    if scan_value and handling_unit:
        frappe.throw('Provide one Stock Tag scan or one Handling Unit, not both.')
    raw = identity_text(handling_unit or scan_value)
    if frappe.db.exists(HU, raw):
        name, identity = raw, None
    elif handling_unit:
        deny()
    else:
        from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
        invalid = False
        try:
            identity = resolve_logistics_scan(raw)
        except frappe.ValidationError:
            frappe.clear_messages()
            invalid = True
        if invalid:
            deny()
        if not identity:
            deny()
        name = identity.get('name') if identity.get('identity_type') == 'Handling Unit' else None
    if name:
        unit = reader.doc(HU, name)
        if not unit:
            deny()
        reader.unit(unit, required=True)
        return {'identity_type': 'Handling Unit', 'name': unit.name, 'visible_code': unit.handling_unit_id}, unit
    if not identity or identity.get('identity_type') not in ('Registered Tag Identity', 'Tag Range Candidate'):
        deny()
    company = identity.get('issued_company')
    user, roles = reader.authority(company)
    if (not reader.company(company) or not user or not frappe.has_permission(HU, ptype='read', user=user)
            or (roles is not None and not permissions.allowed(reader.meta(HU).permissions, roles, 'read'))):
        deny()
    return {'identity_type': 'Registered identity', 'visible_code': identity.get('visible_code')}, None


def _cursor_value(reader, token, root=None):
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,96}', token):
        deny('Invalid genealogy continuation. Rescan the original Stock Tag.')
    value = frappe.cache.get_value('cfg-genealogy-page:' + token)
    if (not value or value.get('binding') != reader.binding() or value.get('scope') != reader.scope_stamp()
            or (root and root != value.get('root'))):
        deny('Genealogy continuation expired or permissions changed. Rescan the original Stock Tag.')
    return value


def _make_cursor(reader, root, depth, offsets, digest, scope):
    token = secrets.token_urlsafe(32)
    frappe.cache.set_value('cfg-genealogy-page:' + token, dict(binding=reader.binding(), scope=scope,
        root=root, depth=depth, offsets=offsets, digest=digest), expires_in_sec=600)
    return token


@frappe.whitelist()
def get_genealogy_access_context(operator_session_token=None, handling_unit=None):
    if 'Kanban Terminal' in frappe.get_roles() and not operator_session_token:
        return dict(operator_required=True, authenticated=False, erp_user=frappe.session.user)
    reader = Reader(operator_session_token)
    if handling_unit:
        _resolve_root(reader, handling_unit=handling_unit)
    from cfg_kanban.services.genealogy_printing import TABLES
    from cfg_kanban.services.genealogy_history import sections
    return dict(reader.public(), authenticated=True, scope_stamp=reader.scope_stamp(),
                sections=[{'key': key, 'title': title, 'columns': columns} for key, title, columns in TABLES], history_sections=sections())


@frappe.whitelist(methods=['POST'])
def get_handling_unit_overview(scan_value=None, handling_unit=None, operator_session_token=None,
                               content_cursor=None, passive=0):
    from cfg_kanban.services.genealogy_overview import build
    reader = Reader(operator_session_token, touch_activity=not cint(passive))
    identity, root = _resolve_root(reader, scan_value, handling_unit)
    return build(reader, identity, root, content_cursor)


@frappe.whitelist(methods=['POST'])
def get_genealogy_history(handling_unit, section='timeline', filters=None, episode=None,
                          cursor=None, page_size=None, operator_session_token=None, passive=0):
    from cfg_kanban.services.genealogy_history import build
    reader = Reader(operator_session_token, touch_activity=not cint(passive))
    _identity, root = _resolve_root(reader, handling_unit=identity_text(handling_unit))
    if not root:
        deny('This registered identity has no activated stock history.')
    return build(reader, root, section, filters, episode, cursor, page_size)


@frappe.whitelist(methods=['POST'])
def get_genealogy_history_print(handling_unit, section='timeline', filters=None, episode=None,
                                cursor=None, page_size=None, operator_session_token=None):
    from cfg_kanban.services.genealogy_history import build
    from cfg_kanban.services.genealogy_printing import render_history
    reader = Reader(operator_session_token, touch_activity=True)
    _identity, root = _resolve_root(reader, handling_unit=identity_text(handling_unit))
    if not root:
        deny('This registered identity has no activated stock history.')
    data = build(reader, root, section, filters, episode, cursor, page_size)
    return dict(reader.public(), html=render_history(data), scope_stamp=data['scope_stamp'])


@frappe.whitelist(methods=['POST'])
def open_genealogy_history_reference(handling_unit, reference_doctype, reference_name, section='timeline',
                                      filters=None, episode=None, cursor=None, page_size=None, operator_session_token=None):
    from cfg_kanban.services.genealogy_history import build
    reader = Reader(operator_session_token, touch_activity=True)
    if reader.terminal:
        deny('Terminal genealogy references remain read-only in this Explorer; native ERP forms are not delegated.')
    _identity, root = _resolve_root(reader, handling_unit=identity_text(handling_unit))
    if not root:
        deny('This registered identity has no activated stock history.')
    data = build(reader, root, section, filters, episode, cursor, page_size)
    if not _has_reference(data, reference_doctype, reference_name):
        deny()
    return dict(doctype=reference_doctype, name=reference_name, scope_stamp=data['scope_stamp'], erp_user=reader.user)


@frappe.whitelist(methods=['POST'])
def get_handling_unit_overview_print(handling_unit, operator_session_token=None, content_cursor=None):
    from cfg_kanban.services.genealogy_overview import build
    from cfg_kanban.services.genealogy_printing import render_overview
    reader = Reader(operator_session_token, touch_activity=True)
    identity, root = _resolve_root(reader, handling_unit=identity_text(handling_unit))
    if not root:
        deny('Activate this physical stock identity through its normal workflow before printing genealogy.')
    data = build(reader, identity, root, content_cursor)
    return dict(reader.public(), html=render_overview(data), scope_stamp=data['scope_stamp'],
                generated_on=data['generated_on'])


@frappe.whitelist(methods=['POST'])
def open_genealogy_overview_reference(handling_unit, reference_doctype, reference_name,
                                      operator_session_token=None, content_cursor=None):
    from cfg_kanban.services.genealogy_overview import build
    reader = Reader(operator_session_token, touch_activity=True)
    if reader.terminal:
        deny('Terminal genealogy references remain read-only in this Explorer; native ERP forms are not delegated.')
    identity, root = _resolve_root(reader, handling_unit=identity_text(handling_unit))
    data = build(reader, identity, root, content_cursor)
    if not _has_reference(data, reference_doctype, reference_name):
        deny()
    return dict(doctype=reference_doctype, name=reference_name, scope_stamp=data['scope_stamp'], erp_user=reader.user)


def _has_reference(value, doctype, name):
    if isinstance(value, dict):
        return (value.get('can_open') is True and value.get('doctype') == doctype
                and value.get('name') == name) or any(_has_reference(item, doctype, name) for item in value.values())
    return isinstance(value, list) and any(_has_reference(item, doctype, name) for item in value)


@frappe.whitelist()
def get_handling_unit_genealogy(scan_value=None, handling_unit=None, max_depth=20,
                               operator_session_token=None, cursor=None):
    reader = Reader(operator_session_token, touch_activity=True)
    return _build(reader, scan_value, handling_unit, max_depth, cursor)


def _build(reader, scan_value=None, handling_unit=None, max_depth=20, cursor=None, *, printing=False):
    if not isinstance(max_depth, (str, int)) or isinstance(max_depth, bool):
        frappe.throw('Genealogy depth must be a number.')
    depth = min(20, max(1, cint(max_depth) or 20))
    continuation = None
    if cursor:
        continuation = _cursor_value(reader, cursor, handling_unit)
        if scan_value:
            deny('Rescan without a continuation before choosing another tag.')
        handling_unit, depth = continuation['root'], continuation['depth']
    identity, root = _resolve_root(reader, scan_value, handling_unit)
    if not root:
        return dict(reader.public(), identity=identity, activated=False, evidence_level='Registered identity only',
                    focus=None, upstream=[], downstream=[], related=[], relationships=[], pagination={},
                    generated_on=now_datetime(), truncated=False)
    # Root permission precedes all structural reads, including continuations/prints.
    nodes, private_edges, limited = graph.walk(root.name, depth)
    units = {}
    for name in sorted(nodes):
        unit = reader.node(name)
        if unit:
            units[name] = unit
    if root.name not in units:
        deny()
    scope = reader.scope_stamp()
    digest = permissions.fingerprint(dict(root=root.name, revision=str(root.get('modified') or ''),
        nodes=sorted(nodes), edges=private_edges, visible=sorted(units)))
    if continuation and continuation['digest'] != digest:
        deny('The linked stock evidence changed. Rescan the original Stock Tag for a fresh investigation.')
    offsets = dict(continuation['offsets']) if continuation else {}
    evidence = Evidence(reader, units, offsets=offsets, page_size=500 if printing else HISTORY_PAGE_SIZE)
    summaries = {name: evidence.unit(unit) for name, unit in units.items()}
    mapping, placeholders = graph.collapse(nodes, private_edges, summaries)
    public_edges, seen = [], set()
    for edge in private_edges:
        source, target = mapping[edge['source']], mapping[edge['target']]
        if source == target:
            continue
        hidden = source in placeholders or target in placeholders
        values = {'relation_type': 'Restricted lineage', 'restricted': True} if hidden else evidence.edge(edge)
        # Do not return original edge IDs, source lines, hidden counts or record names.
        value = dict(values, source=source, target=target,
            source_code=(summaries.get(source) or placeholders[source])['visible_code'],
            target_code=(summaries.get(target) or placeholders[target])['visible_code'])
        key = (source, target, value.get('relation_type'), str(value.get('reference') or ''))
        if key not in seen:
            seen.add(key)
            public_edges.append(value)
    up, down = graph.generations(root.name, public_edges)
    public_nodes = [*summaries.values(), *placeholders.values()]
    # Opaque placeholder randomness is not used to select/sort continuation pages.
    ordered = sorted((row for row in public_nodes if row['name'] != root.name and not row.get('restricted')),
        key=lambda row: (row.get('visible_code') or '', row['name']))
    offset = offsets.get('nodes', 0)
    page_nodes = ordered if printing else ordered[offset:offset + PAGE_SIZE]
    visible_page = {root.name, *(row['name'] for row in page_nodes)}
    boundaries = {edge['target'] for edge in public_edges if edge['source'] in visible_page and edge['target'] in placeholders}
    boundaries.update(edge['source'] for edge in public_edges if edge['target'] in visible_page and edge['source'] in placeholders)
    page_nodes = [*page_nodes, *(row for key, row in placeholders.items() if key in boundaries)]
    page_names = {root.name, *(row['name'] for row in page_nodes)}
    for row in page_nodes:
        row['level'] = -up[row['name']] if row['name'] in up else down.get(row['name'], 0)
    sections = evidence.collect()
    pagination = {}
    sizes = dict(nodes=len(ordered), **{key: len(rows) for key, rows in sections.items()})
    for section, size in sizes.items():
        start, count = offsets.get(section, 0), PAGE_SIZE if section == 'nodes' else HISTORY_PAGE_SIZE
        more = start + count < size if section == 'nodes' else evidence.more.get(section, False)
        if not printing and (more or start):
            navigation = {'page': start // count + 1}
            for direction, delta in (('previous', -count), ('next', count)):
                if (direction == 'previous' and start) or (direction == 'next' and more):
                    following = dict(offsets, **{section: max(0, start + delta)})
                    navigation[direction] = _make_cursor(reader, root.name, depth, following, digest, scope)
            pagination[section] = navigation
    if printing and any(evidence.more.values()):
        reader.notices.add('This print reached an evidence page limit. Further authorized history pages remain available in the Explorer.')
    if limited:
        reader.notices.add('The graph reached its depth, node, edge or time budget. Continue from an authorized related tag; this is not a complete graph.')
    if not printing and len(ordered) > PAGE_SIZE:
        reader.notices.add('Further authorized tag generation pages are available; this view is one page of the investigation.')
    if evidence.limited:
        reader.notices.add('Some supporting evidence reached its read budget. Follow the exact authorized reference for further investigation.')
    summaries[root.name]['level'] = 0
    return dict(reader.public(), identity=identity, activated=True, evidence_level='Exact Handling Unit',
        focus=summaries[root.name], upstream=_sort_units([row for row in page_nodes if row['name'] in up]),
        downstream=_sort_units([row for row in page_nodes if row['name'] not in up and row['name'] in down]),
        related=[row for row in page_nodes if row['name'] not in up and row['name'] not in down],
        relationships=[row for row in public_edges if row['source'] in page_names and row['target'] in page_names],
        **sections, pagination=pagination, truncated=bool(limited or evidence.limited or any(evidence.more.values())),
        notices=sorted(reader.notices), generated_on=now_datetime(), scope_stamp=scope,
        print_scope='All authorized nodes within the graph budget; bounded history pages' if printing else 'Current authorized pages')


@frappe.whitelist(methods=['POST'])
def get_handling_unit_genealogy_print(handling_unit, operator_session_token=None, cursor=None):
    from cfg_kanban.services.genealogy_printing import render
    reader = Reader(operator_session_token, touch_activity=True)
    data = _build(reader, handling_unit=identity_text(handling_unit), cursor=cursor, printing=True)
    if not data.get('activated'):
        deny('Activate this physical stock identity through its normal workflow before printing genealogy.')
    return dict(reader.public(), html=render(data), scope_stamp=data['scope_stamp'], generated_on=data['generated_on'])


def get_genealogy_print_context(handling_unit):
    """Legacy native Jinja entry: same guard; terminals must use the Page's POST print."""
    return _build(Reader(), handling_unit=identity_text(handling_unit), printing=True)


def get_genealogy_print_html(handling_unit):
    from cfg_kanban.services.genealogy_printing import render
    return render(get_genealogy_print_context(handling_unit))


@frappe.whitelist()
def open_genealogy_reference(handling_unit, reference_doctype, reference_name, operator_session_token=None, cursor=None):
    reader = Reader(operator_session_token, touch_activity=True)
    if reader.terminal:
        deny('Terminal genealogy references remain read-only in this Explorer; native ERP forms are not delegated.')
    data = _build(reader, handling_unit=identity_text(handling_unit), cursor=cursor)
    def found(value):
        if isinstance(value, dict):
            return (value.get('can_open') is True and value.get('doctype') == reference_doctype
                    and value.get('name') == reference_name) or any(found(item) for item in value.values())
        return isinstance(value, list) and any(found(item) for item in value)
    if not found(data):
        deny()
    return dict(doctype=reference_doctype, name=reference_name, scope_stamp=data['scope_stamp'], erp_user=reader.user)


def after_request(response):
    request = getattr(frappe.local, 'request', None)
    path = getattr(request, 'path', '') if request else ''
    form = getattr(frappe.local, 'form_dict', {}) or {}
    if ('cfg_kanban.services.genealogy.' in path or str(form.get('cmd') or '').startswith('cfg_kanban.services.genealogy.') or
            form.get('format') == 'CFG Kanban Genealogy Report'):
        response.headers['Cache-Control'] = 'no-store, private'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Referrer-Policy'] = 'no-referrer'
