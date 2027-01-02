"""Bounded, root-authorized current facts; never traverses the genealogy graph.

Container Content.qty is an original load, not its content tag's current balance.
All public rows still pass the existing native/Employee Reader and field checks.
"""
import json
import re
import secrets

import frappe
from frappe.utils import now_datetime

from cfg_kanban.services import permission_bridge_model as permissions
from cfg_kanban.services.genealogy_access import HU, deny
from cfg_kanban.services.genealogy_evidence import Evidence, LEDGER, UNIT_FIELDS

CONTENT = 'CFG Kanban Container Content'
DECLARATION = 'CFG Kanban Output Declaration'
OUTPUT = 'CFG Certificate Output'
CONTENT_PAGE = 10
RECENT_LIMIT = 5
RECENT_CANDIDATES = 30
CURSOR_PREFIX = 'cfg-genealogy-current:'
MAX_CAPTURE_BYTES = 32768


def _revision(root):
    # Some controlled location/context updates do not change modified. Bind
    # current-content paging to its actual Company/location/context as well.
    return permissions.fingerprint({key: str(root.get(key) or '') for key in (
        'modified', 'inventory_company', 'current_warehouse', 'identity_state',
        'tag_kind', 'reusable_container_role', 'current_operation', 'kanban_cycle')})


def _scoped(reader, doctype, alias, fields):
    """Native User Permission ceilings are applied before LIMIT, then Read again.

    All table/field names come from this module, never the caller. Owner, source
    and permission hooks are still checked on the bounded candidate documents.
    """
    conditions, args = [], []
    for link, field in fields:
        for target in dict.fromkeys((HU, doctype)):
            allowed = reader.allowed_values(link, target)
            if allowed:
                values = sorted(allowed)
                clause = alias + '.`' + field + '` in (' + ','.join(['%s'] * len(values)) + ')'
                if link == 'Batch':
                    clause = '(' + clause + " or coalesce(" + alias + '.`' + field + "`,'')='')"
                conditions.append(clause)
                args.extend(values)
    return conditions, args


def _location(reader, doctype, alias, company, company_field, warehouse_field):
    if not reader.company(company, doctype):
        return ['1=0'], []
    clauses, args = [alias + '.`' + company_field + '`=%s'], [company]
    extra, values = _scoped(reader, doctype, alias, [('Warehouse', warehouse_field)])
    return clauses + extra, args + values


def _unit(reader, unit):
    """Small summary of this exact tag, not a graph node/evidence expansion."""
    context = reader.context(unit)
    fields = (*UNIT_FIELDS, 'reusable_container_role', 'virtual_content', 'physical_container')
    row = reader.project(HU, unit, unit.inventory_company, fields, context) or {}
    row['visible_code'] = row.pop('handling_unit_id', None)
    row['origin'] = None
    if all(reader.field(HU, unit, unit.inventory_company, field, context)
           for field in ('origin_reference_doctype', 'origin_reference_name')):
        row['origin'] = reader.reference(unit.origin_reference_doctype, unit.origin_reference_name,
                                         unit.inventory_company, context)
    if unit.get('work_order') and reader.field(HU, unit, unit.inventory_company, 'work_order', context):
        row['work_order'] = reader.reference('Work Order', unit.work_order, unit.inventory_company, context)
    row['certificate_set'] = None
    if unit.get('process_certificate_set') and reader.field(HU, unit, unit.inventory_company,
                                                          'process_certificate_set', context):
        row['certificate_set'] = reader.reference('CFG Process Certificate Set', unit.process_certificate_set,
                                                  unit.inventory_company, context)
    row['inherited_fields'] = []
    capture = unit.get('inherited_certificate_data_json')
    if capture and len(capture.encode('utf-8') if isinstance(capture, str) else
                       json.dumps(capture).encode('utf-8')) <= MAX_CAPTURE_BYTES:
        evidence = Evidence(reader, {unit.name: unit})
        row['inherited_fields'] = [{key: value for key, value in field.items() if key != 'reports'}
            for field in evidence.inherited(unit)[:10] if field.get('value_scope') == 'Shared Value']
    # No per-report value arrays on a current-state scan. Exact reports remain in
    # the explicit existing investigation; no snapshot or audit record is edited.
    row['pending_certification'] = False
    held = frappe.get_all(OUTPUT, filters={'company': unit.inventory_company, 'status': 'Pending'},
        or_filters=[['handling_unit', '=', unit.name], ['tag_code', '=', unit.handling_unit_id]],
        fields=['name'], order_by='name asc', limit_page_length=1)
    if held:
        claim = reader.doc(OUTPUT, held[0].name)
        data = reader.project(OUTPUT, claim, unit.inventory_company,
                              ['status', 'handling_unit', 'tag_code'], context)
        if data and data.get('status') == 'Pending' and (data.get('handling_unit') == unit.name
                or data.get('tag_code') == unit.handling_unit_id):
            row['pending_certification'] = True
            if 'available_qty' in row:
                row['available_qty'] = 0
        else:
            row['available_qty'] = None
            row['pending_certification'] = None
            reader.notices.add('Some current availability is unavailable under source Read permissions.')
    return row


def _cursor(reader, root, token, scope):
    if not token:
        return None
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,96}', token):
        deny('Invalid current-contents continuation. Refresh the scanned identity.')
    value = frappe.cache.get_value(CURSOR_PREFIX + token)
    if (not value or value.get('root') != root.name or value.get('binding') != reader.binding()
            or value.get('scope') != scope or value.get('revision') != _revision(root)):
        deny('Current contents or permissions changed. Refresh the scanned identity.')
    return value


def _next(reader, root, row, scope, page):
    token = secrets.token_urlsafe(32)
    frappe.cache.set_value(CURSOR_PREFIX + token, dict(root=root.name, binding=reader.binding(),
        scope=scope, revision=_revision(root), after=[str(row.loaded_on) if row.loaded_on else None, row.name],
        page=page), expires_in_sec=600)
    return token


def _contents(reader, root, scope, cursor=None):
    """One bounded current membership page. Never returns an original load as live."""
    current = _cursor(reader, root, cursor, scope)
    clauses = ['c.container_handling_unit=%s', "c.state='Loaded'"]
    args = [root.name]
    location, values = _location(reader, CONTENT, 'c', root.inventory_company, 'company', 'warehouse')
    clauses += location
    args += values
    extra, values = _scoped(reader, CONTENT, 'c', [('Item', 'item_code'), ('Batch', 'batch_no'), ('UOM', 'stock_uom')])
    clauses += extra
    args += values
    if current:
        when, name = current['after']
        if when is None:
            clauses.append('(c.loaded_on is not null or (c.loaded_on is null and c.name>%s))')
            args += [name]
        else:
            clauses.append('(c.loaded_on>%s or (c.loaded_on=%s and c.name>%s))')
            args += [when, when, name]
    rows = frappe.db.sql('select c.name,c.loaded_on from `tab' + CONTENT + '` c where ' +
        ' and '.join(clauses) + ' order by c.loaded_on asc,c.name asc limit 11', tuple(args), as_dict=True)
    units, items, incomplete = {}, [], False
    for candidate in rows[:CONTENT_PAGE]:
        membership = reader.doc(CONTENT, candidate.name)
        context = reader.context(root)
        data = reader.project(CONTENT, membership, root.inventory_company,
                              ['name', 'state', 'container_handling_unit', 'content_handling_unit', 'loaded_on'], context)
        if not data or not data.get('content_handling_unit') or data.get('state') != 'Loaded':
            incomplete = True
            continue
        if data.get('container_handling_unit') != root.name:
            incomplete = True
            continue
        content = reader.node(data['content_handling_unit'])
        if (not content or content.inventory_company != root.inventory_company
                or content.current_warehouse != root.current_warehouse):
            incomplete = True
            continue
        if content.name in units:
            incomplete = True
            continue
        units[content.name] = content
        items.append(dict(_unit(reader, content), episode=data.get('name'), loaded_on=data.get('loaded_on')))
    # This bounded existence read prevents a filtered/unreadable loaded member
    # being reported as an empty physical container. It emits no private ID/count.
    any_loaded = bool(frappe.get_all(CONTENT, filters={'container_handling_unit': root.name, 'state': 'Loaded'},
                                   fields=['name'], limit_page_length=1))
    incomplete = incomplete or (any_loaded and not items)
    more = len(rows) > CONTENT_PAGE
    page = (current or {}).get('page', 1)
    refresh_cursor = None
    if current:
        refresh_cursor = secrets.token_urlsafe(32)
        frappe.cache.set_value(CURSOR_PREFIX + refresh_cursor, dict(current, scope=scope,
            binding=reader.binding(), revision=_revision(root)), expires_in_sec=600)
    return dict(items=items, incomplete=incomplete, has_more=more, refresh_cursor=refresh_cursor,
        next_cursor=_next(reader, root, rows[CONTENT_PAGE - 1], scope, page + 1) if more else None,
        page=page, empty=not any_loaded), units


def _masters(reader, row, company, context):
    for field, doctype in (('item_code', 'Item'), ('planned_batch', 'Batch'), ('stock_uom', 'UOM')):
        name = row.get(field)
        if name:
            master = reader.doc(doctype, name)
            if not master or not reader.readable(doctype, master, company, context):
                return False
    return True


def _pending(reader, root):
    """Pending physical output is separate from the posted live fill."""
    clauses = ['d.company=%s', "d.status in ('Declared','Bound to Draft')",
        '(d.physical_container=%s or d.handling_unit=%s or d.tag_code=%s)']
    args = [root.inventory_company, root.name, root.name, root.handling_unit_id]
    extra, values = _scoped(reader, DECLARATION, 'd', [('Company', 'company'), ('Warehouse', 'warehouse'), ('Item', 'item_code'),
                                                    ('Batch', 'planned_batch'), ('UOM', 'stock_uom')])
    clauses += extra
    args += values
    rows = frappe.db.sql('select d.name from `tab' + DECLARATION + '` d where ' +
        ' and '.join(clauses) + ' order by d.creation desc,d.name desc limit 6', tuple(args), as_dict=True)
    items = []
    for row in rows[:5]:
        document = reader.doc(DECLARATION, row.name)
        context = reader.context(root)
        links = ('physical_container', 'handling_unit', 'tag_code')
        associated = any(reader.field(DECLARATION, document, root.inventory_company, field, context)
            and document.get(field) == (root.handling_unit_id if field == 'tag_code' else root.name) for field in links)
        data = reader.project(DECLARATION, document, root.inventory_company,
            ['name', 'status', 'qty', 'stock_uom', 'item_code', 'planned_batch', 'work_order'], context) if associated else None
        if data and not _masters(reader, document, root.inventory_company, context):
            data = None
        if data:
            if data.get('work_order'):
                data['work_order'] = reader.reference('Work Order', data['work_order'], root.inventory_company, reader.context(root))
            data['stock_state'] = 'Pending ERP; excluded from posted contents'
            items.append(data)
    return dict(items=items, has_more=len(rows) > 5, incomplete=bool(rows and not items))


def _registered_pending(reader, identity):
    """An unused printed stock label may already hold pending physical output."""
    code = identity.get('visible_code')
    conditions = ["d.status in ('Declared','Bound to Draft')", '(d.tag_code=%s or d.container_code=%s)']
    args = [code, code]
    extra, values = _scoped(reader, DECLARATION, 'd', [('Company', 'company'), ('Warehouse', 'warehouse'),
        ('Item', 'item_code'), ('Batch', 'planned_batch'), ('UOM', 'stock_uom')])
    conditions += extra
    args += values
    rows = frappe.db.sql('select d.name from `tab' + DECLARATION + '` d where ' +
                         ' and '.join(conditions) + ' order by d.creation desc,d.name desc limit 6', tuple(args), as_dict=True)
    items = []
    for candidate in rows[:5]:
        row = reader.doc(DECLARATION, candidate.name)
        context = {'company': row.company}
        if not reader.location(row.company, row.warehouse, DECLARATION):
            continue
        matches = any(row.get(field) == code and reader.field(DECLARATION, row, row.company, field, context)
                      for field in ('tag_code', 'container_code'))
        data = reader.project(DECLARATION, row, row.company,
            ['name', 'status', 'qty', 'stock_uom', 'item_code', 'planned_batch', 'work_order'], context) if matches else None
        if not data or not _masters(reader, row, row.company, context):
            continue
        if data.get('work_order'):
            data['work_order'] = reader.reference('Work Order', data['work_order'], row.company, context)
        data['stock_state'] = 'Pending ERP; no activated stock identity'
        items.append(data)
    # No private candidate count/has-more indication for unactivated labels.
    return dict(items=items, has_more=False, incomplete=False)


def _recent(reader, root, units):
    """Latest five eligible movements for root/current members, no graph walk.

    Current member association is checked in SQL, including members off the
    visible content page. All fields and linked endpoints are checked again.
    A fixed candidate budget bounds custom Read hooks that reject many rows.
    """
    member = ('select c.content_handling_unit from `tab' + CONTENT + "` c where c.container_handling_unit=%s and c.state='Loaded'")
    related = '(l.source_handling_unit=%s or l.destination_handling_unit=%s'
    args = [root.name, root.name]
    if root.tag_kind == 'Reusable Container':
        related += ' or l.source_handling_unit in (' + member + ') or l.destination_handling_unit in (' + member + ')'
        args += [root.name, root.name]
    related += ')'
    sides, side_args = [], []
    for side in ('source', 'destination'):
        clauses, values = _location(reader, LEDGER, 'l', root.inventory_company,
                                     side + '_company', side + '_warehouse')
        sides.append('(' + ' and '.join(clauses) + ')')
        side_args += values
    conditions = [related, '(' + ' or '.join(sides) + ')']
    args += side_args
    extra, values = _scoped(reader, LEDGER, 'l', [('Item', 'item_code'), ('Batch', 'batch_no'), ('UOM', 'stock_uom')])
    conditions += extra
    args += values
    results, after, inspected = [], None, 0
    scope_units = dict(units, **{root.name: root})
    members = {name: True for name in units}
    while len(results) <= RECENT_LIMIT and inspected < RECENT_CANDIDATES:
        clauses, values = list(conditions), list(args)
        if after:
            if after[0] is None:
                clauses.append('(l.posting_datetime is null and l.name<%s)')
                values += [after[1]]
            else:
                clauses.append('(l.posting_datetime<%s or (l.posting_datetime=%s and l.name<%s) or l.posting_datetime is null)')
                values += [after[0], after[0], after[1]]
        rows = frappe.db.sql('select l.name,l.posting_datetime,l.source_handling_unit,l.destination_handling_unit from `tab' +
            LEDGER + '` l where ' + ' and '.join(clauses) +
            ' order by l.posting_datetime desc,l.name desc limit 6', tuple(values), as_dict=True)
        if not rows:
            break
        for candidate in rows:
            inspected += 1
            row = reader.doc(LEDGER, candidate.name)
            context = reader.context(root)
            associated = False
            for field in ('source_handling_unit', 'destination_handling_unit'):
                name = candidate.get(field)
                if not name or not reader.field(LEDGER, row, root.inventory_company, field, context):
                    continue
                if name == root.name:
                    associated = True
                elif root.tag_kind == 'Reusable Container':
                    if name not in members:
                        matches = frappe.get_all(CONTENT, filters={'container_handling_unit': root.name,
                            'content_handling_unit': name, 'state': 'Loaded', 'company': root.inventory_company},
                            fields=['name'], limit_page_length=1)
                        membership = reader.doc(CONTENT, matches[0].name) if matches else None
                        proof = reader.project(CONTENT, membership, root.inventory_company,
                            ['container_handling_unit', 'content_handling_unit', 'state'], context) if membership else None
                        unit = reader.node(name) if proof else None
                        members[name] = bool(proof and proof.get('container_handling_unit') == root.name
                            and proof.get('content_handling_unit') == name and proof.get('state') == 'Loaded')
                        members[name] = bool(members[name] and unit and unit.inventory_company == root.inventory_company
                                             and unit.current_warehouse == root.current_warehouse)
                        if members[name]:
                            scope_units[name] = unit
                    associated = associated or members[name]
            if not associated:
                continue
            # A current member outside the content page is authorized separately.
            # Foreign or unavailable endpoints become opaque existing placeholders.
            for field in ('source_handling_unit', 'destination_handling_unit'):
                name = candidate.get(field)
                if name and name not in scope_units:
                    unit = reader.node(name)
                    if unit:
                        scope_units[name] = unit
            value = Evidence(reader, scope_units).movement(row) if row else None
            if value:
                results.append(value)
                if len(results) > RECENT_LIMIT:
                    break
        after = (str(rows[-1].posting_datetime) if rows[-1].posting_datetime else None, rows[-1].name)
        if len(rows) < 6:
            break
    return dict(items=results[:RECENT_LIMIT], has_more=len(results) > RECENT_LIMIT,
                incomplete=inspected >= RECENT_CANDIDATES and len(results) <= RECENT_LIMIT)


def build(reader, identity, root, content_cursor=None):
    scope = reader.scope_stamp()
    if not root:
        if content_cursor:
            deny('Refresh the original physical identity before paging contents.')
        return dict(reader.public(), authenticated=True, view='overview', identity=identity,
            activated=False, focus=None, current_contents=None, recent_activity=dict(items=[], has_more=False),
            pending_output=_registered_pending(reader, identity), generated_on=now_datetime(), scope_stamp=scope, notices=[])
    focus = _unit(reader, root)
    units = {}
    if root.tag_kind == 'Reusable Container':
        role = root.get('reusable_container_role')
        if role in ('Standard Quantity WIP Bin', 'Loose Multi-Item WIP Bin') or root.get('operation_hopper_fill') or root.get('production_resource'):
            # WIP loads/usage are not ordinary Container Content and not ERP
            # balance on the physical bin. Never call it empty from own zero.
            contents = dict(items=[], incomplete=True, has_more=False, page=1, empty=False,
                note='This WIP identity uses controlled load/usage records. Use its WIP view for the remaining balance.')
        else:
            contents, units = _contents(reader, root, scope, content_cursor)
    else:
        if content_cursor:
            deny('Current-contents continuation is only valid for its original container.')
        contents = dict(items=[focus], incomplete=False, has_more=False, page=1, empty=False)
    pending = _pending(reader, root)
    if pending['items'] or pending['incomplete']:
        contents['empty'] = False
    if pending['items'] and root.tag_kind != 'Reusable Container':
        focus['available_qty'] = 0
        focus['pending_production'] = True
    recent = _recent(reader, root, units)
    return dict(reader.public(), authenticated=True, view='overview', identity=identity, activated=True,
        focus=focus, current_contents=contents, pending_output=pending, recent_activity=recent,
        generated_on=now_datetime(), scope_stamp=scope, notices=sorted(reader.notices),
        print_scope='Current identity, visible current-content page and five latest authorized activities')
