"""Read-only operational certificate projection for a scanned stock identity.

Only current bin contents and exact certificate provenance are displayed. This
adapter grants no Desk permissions and never reads media or private finish auth.
"""
import json

import frappe
from frappe.utils import getdate

from cfg_kanban.services import permission_bridge_model as permissions
from cfg_kanban.services import certificate_data_model as capture

HU = 'CFG Kanban Handling Unit'
CERT = 'CFG Process Certificate'
RUN = 'CFG Process Certificate Run'
PROGRESS = 'CFG Certificate Process Progress'
OUTPUT = 'CFG Certificate Output'
MAX_TAGS = 20
MAX_CERTIFICATES = 1000
HISTORY_LIMIT = 20
UNIT_FIELDS = ['name', 'handling_unit_id', 'tag_kind', 'item_code', 'stock_uom',
    'batch_no', 'inventory_company', 'current_warehouse', 'current_qty', 'process_certificate_set']
CERT_FIELDS = ['name', 'owner', 'handling_unit', 'certificate_type',
    'certificate_code_snapshot', 'certificate_name_snapshot', 'revision_snapshot',
    'status', 'certified_qty', 'stock_uom', 'valid_from', 'valid_until', 'issued_on']
RUN_FIELDS = ['name', 'owner', 'company', 'status', 'item_code', 'stock_uom', 'certificate_data_schema_json']
PROGRESS_FIELDS = ['name', 'owner', 'output_group', 'certificate_process_run', 'sequence',
    'good_qty', 'recorded_on', 'printed_expiry', 'first_output_serial', 'last_output_serial', 'certificate_data_json']


class Reader:
    def __init__(self, profile, session, context=None):
        self.profile, self.session = profile, session
        self.context = dict(context or {})
        self.metadata, self.roles, self.companies = {}, {}, {}
        self.native = set(frappe.get_roles(session.terminal_user))
        self.assignments = profile.get('erp_bridge_roles') or []
        names = {row.erp_role for row in self.assignments if row.erp_role}
        self.active = {row.name for row in frappe.get_all('Role', filters={
            'name': ['in', sorted(names)], 'disabled': 0}, fields=['name'], limit_page_length=0)} if names else set()

    def selected(self, company):
        if company not in self.roles:
            enabled = frappe.db.exists('CFG Kanban Permission Bridge', {'company': company, 'enabled': 1})
            self.roles[company] = permissions.selected_roles(self.assignments,
                dict(self.context, company=company), self.active, getdate()) if enabled else []
        return self.roles[company]

    def allowed_company(self, company):
        if not company or not self.profile.active or self.session.get('active') in (0, '0'):
            return False
        if company not in self.companies:
            from cfg_kanban.services.adhoc_tasks import company_allowed
            allowed = frappe.permissions.get_allowed_docs_for_doctype(
                frappe.permissions.get_user_permissions(self.session.terminal_user).get('Company', []), HU)
            meta = self.meta(HU)
            mirrored = permissions.allowed(meta.permissions, self.selected(company), 'read')
            self.companies[company] = bool((not allowed or company in allowed) and
                (company_allowed(self.profile, company) or mirrored))
        return self.companies[company]

    def meta(self, doctype):
        if doctype not in self.metadata:
            self.metadata[doctype] = frappe.get_meta(doctype)
        return self.metadata[doctype]

    def read(self, doctype, row, company, field=None):
        if not self.allowed_company(company):
            return False
        if self.session.terminal_user == 'Administrator':
            return True
        meta = self.meta(doctype)
        roles = set(self.selected(company)) | self.native
        owner = row.get('owner') == self.session.terminal_user
        if not permissions.allowed(meta.permissions, roles, 'read', is_owner=owner):
            return False
        if field and field not in ('name', 'doctype'):
            definition = meta.get_field(field)
            return bool(definition and permissions.field_allowed(meta.permissions, roles, definition, 'read', is_owner=owner))
        return True


def _json(value):
    parsed = json.loads(value) if isinstance(value, str) else value
    return parsed if isinstance(parsed, dict) else {}


def _fields(reader, run, row, doctype, company):
    """Project approved frozen field definitions, never today's Master schema."""
    permission_row = run if doctype == RUN else row
    legacy = [('printed_expiry', 'Printed Expiry', 'Shared Value'),
              ('first_output_serial', 'First Printed Serial', 'Per Report'),
              ('last_output_serial', 'Last Printed Serial', 'Per Report')]
    fallback = [dict(key=key, label=label, value=row[key], value_scope=scope)
        for key, label, scope in legacy if row.get(key) not in (None, '') and reader.read(doctype, permission_row, company, key)]
    payload = row.get('certificate_data_json')
    if not payload:
        return fallback, None
    if not reader.read(doctype, permission_row, company, 'certificate_data_json') or not reader.read(RUN, run, company, 'certificate_data_schema_json'):
        return fallback, 'Additional captured fields require Certificate Read permission.'
    try:
        schema, saved = _json(run.get('certificate_data_schema_json')), _json(payload)
        digest = schema.pop('schema_hash', None)
        if schema.get('version') != 1 or not digest or capture.signature(schema) != digest or saved.get('schema_hash') != digest:
            raise ValueError('Invalid frozen capture schema')
        values = capture.validate(schema, saved.get('values') or {}, partial=True)
        return [dict(key=field['field_key'], label=field['label'],
            value=values[field['field_key']], value_scope=field['value_scope'])
            for field in schema['fields'] if field['field_key'] in values], None
    except (ValueError, TypeError, KeyError):
        return fallback, 'Captured certificate data needs Supervisor review.'


def _report(reader, run, evidence, company, pending=False, group=None):
    source = group or evidence
    doctype = OUTPUT if group else RUN
    values, warning = _fields(reader, run, source, doctype, company)
    lots = []
    for episode in evidence.get('progress') or []:
        if not reader.read(PROGRESS, episode, company):
            warning = warning or 'Some report details require Certificate Read permission.'
            continue
        fields, problem = _fields(reader, run, episode, PROGRESS, company)
        lots.append(dict(name=episode['name'],
            quantity=episode.get('good_qty') if reader.read(PROGRESS, episode, company, 'good_qty') else None,
            recorded_on=episode.get('recorded_on') if reader.read(PROGRESS, episode, company, 'recorded_on') else None,
            fields=fields, warning=problem))
    return dict(run=run.name, output_group=source.get('name') if group else evidence.get('output_group'),
        status='Pending ERP settlement' if pending else 'ERP Posted',
        run_status=run.status if reader.read(RUN, run, company, 'status') else None,
        pending=pending, stock_entry=evidence.get('repack_stock_entry') if not pending and reader.read(RUN, run, company, 'repack_stock_entry') else None,
        fields=values, warning=warning, lots=lots,
        reports_truncated=bool(evidence.get('reports_truncated')),
        history_limited=bool(evidence.get('history_limited')), source_tag=evidence.get('source_handling_unit'))


def details(identity, unit, container_status, profile, session):
    """Called from the existing authenticated lookup; no public secondary RPC."""
    reader = Reader(profile, session)
    result = dict(items=[], notices=[], truncated=False)
    code = identity.get('visible_code') or (unit.handling_unit_id if unit else identity.get('name'))
    if unit and not reader.allowed_company(unit.inventory_company):
        result['notices'].append('Certificate details are outside this operator or terminal Company scope.')
        return result
    if unit and unit.tag_kind == 'Reusable Container':
        # History/unloaded rows must never supply the current fill's certificates.
        current = (container_status or {}).get('current_contents') or []
        names = list(dict.fromkeys(row['content_handling_unit'] for row in current if row.get('state') == 'Loaded' and row.get('content_handling_unit')))
        result['truncated'] = len(names) > MAX_TAGS
        names = names[:MAX_TAGS]
        found = {row.name: row for row in frappe.get_all(HU, filters={'name': ['in', names]}, fields=UNIT_FIELDS, limit_page_length=MAX_TAGS)} if names else {}
        units = [found[name] for name in names if name in found]
        if len(units) != len(names):
            result['notices'].append('Some loaded identities need Supervisor review; rescan after reconciliation.')
        code = None  # A permanent bin identity is never an output stock-tag claim.
    else:
        units = [unit] if unit else []
    visible = []
    for item in units:
        if unit and unit.tag_kind == 'Reusable Container' and (item.inventory_company != unit.inventory_company or
                (item.get('current_warehouse') or '') != (unit.get('current_warehouse') or '')):
            result['notices'].append('Current bin contents have inconsistent Company or location; Supervisor review is required.')
            continue
        if reader.allowed_company(item.inventory_company):
            visible.append(item)
        else:
            result['notices'].append('Some contained certificate details are outside this operator Company scope.')
    entries = {}
    for item in visible:
        view = dict(handling_unit=item.name, tag=item.handling_unit_id, item_code=item.item_code,
            quantity=item.current_qty, stock_uom=item.stock_uom, batch_no=item.batch_no,
            certificate_set=item.get('process_certificate_set'), certificates=[], reports=[], tag_held=False)
        entries[item.name] = (item, view)
        result['items'].append(view)
    certificates = frappe.get_all(CERT, filters={'handling_unit': ['in', list(entries)]}, fields=CERT_FIELDS,
        order_by='issued_on desc, name desc', limit_page_length=MAX_CERTIFICATES+1) if entries and frappe.db.table_exists(CERT) else []
    result['truncated'] |= len(certificates) > MAX_CERTIFICATES
    for certificate in certificates[:MAX_CERTIFICATES]:
        item, view = entries[certificate.handling_unit]
        if reader.read(CERT, certificate, item.inventory_company):
            view['certificates'].append({key: certificate.get(key) for key in CERT_FIELDS
                if key not in ('owner', 'handling_unit') and reader.read(CERT, certificate, item.inventory_company, key)})
        else:
            view['restricted'] = True
    from cfg_kanban.services.certificate_output_evidence import certificate_output_evidence
    histories = {}
    for name, (item, view) in entries.items():
        if view['certificates'] or reader.read(CERT, {}, item.inventory_company):
            histories[name] = certificate_output_evidence(name, item.get('process_certificate_set'), item.item_code,
                item.stock_uom, history_limit=HISTORY_LIMIT)
    run_names = {episode['certificate_process_run'] for rows in histories.values() for episode in rows}
    codes = [item.handling_unit_id for item, _ in entries.values()] + ([code] if code else [])
    pending = frappe.get_all(OUTPUT, filters={'tag_code': ['in', codes], 'status': 'Pending',
        'active_tag_key': ['is', 'set']}, fields=['name', 'owner', 'company', 'tag_code', 'certificate_process_run',
        'handling_unit', 'result_certificate_set', 'printed_expiry', 'certificate_data_json'],
        order_by='creation asc, name asc', limit_page_length=101) if codes and frappe.db.table_exists(OUTPUT) else []
    result['truncated'] |= len(pending) > 100
    pending = pending[:100]
    run_names.update(row.certificate_process_run for row in pending if reader.allowed_company(row.company))
    runs = {row.name: row for row in frappe.get_all(RUN, filters={'name': ['in', sorted(run_names)]},
        fields=RUN_FIELDS, limit_page_length=len(run_names))} if run_names else {}
    group_names = {episode['output_group'] for rows in histories.values() for episode in rows if episode.get('output_group')}
    posted_groups = {row.name: row for row in frappe.get_all(OUTPUT,
        filters={'name': ['in', sorted(group_names)], 'status': 'ERP Posted'},
        fields=['name', 'owner', 'company', 'printed_expiry', 'certificate_data_json'],
        limit_page_length=len(group_names))} if group_names else {}
    for name, rows in histories.items():
        item, view = entries[name]
        for episode in reversed(rows):
            run = runs.get(episode['certificate_process_run'])
            if run and reader.read(RUN, run, item.inventory_company):
                # The exact certificate ancestry authorizes this stock's product
                # data even after a transfer; no other source-Company records.
                group = posted_groups.get(episode.get('output_group'))
                if group and not reader.read(OUTPUT, group, item.inventory_company):
                    view['restricted'] = True
                    continue
                if episode.get('output_group') and not group:
                    view['restricted'] = True
                    continue
                view['reports'].append(_report(reader, run, episode, item.inventory_company, group=group))
            else:
                view['restricted'] = True
    lot_names = [row.name for row in pending if reader.allowed_company(row.company) and reader.read(OUTPUT, row, row.company)]
    # Windowed read keeps the most recent reports for EACH output group. A global
    # LIMIT would let a busy tag hide another tag's reports in the same bin.
    columns = ','.join('`'+field+'`' for field in PROGRESS_FIELDS)
    lots = frappe.db.sql('select * from (select '+columns+
        ',row_number() over (partition by output_group order by sequence desc,name desc) as cfg_view_rank '
        'from `tabCFG Certificate Process Progress` where output_group in ('+
        ','.join(['%s']*len(lot_names))+") and status='Recorded') recent where cfg_view_rank<=%s "
        'order by output_group,sequence desc,name desc', (*lot_names, HISTORY_LIMIT+1), as_dict=True) if lot_names else []
    for group in pending:
        view = next((view for _, view in entries.values() if view['tag'] == group.tag_code), None)
        if view:
            view['tag_held'] = True
        if not reader.allowed_company(group.company) or not reader.read(OUTPUT, group, group.company):
            if view:
                view['restricted'] = True
            continue
        run = runs.get(group.certificate_process_run)
        if not run or not reader.read(RUN, run, group.company):
            continue
        if not view:
            view = dict(tag=group.tag_code, handling_unit=None, quantity=None, certificates=[], reports=[],
                item_code=run.item_code, stock_uom=run.stock_uom, batch_no=None, certificate_set=group.result_certificate_set, tag_held=True)
            result['items'].append(view)
        selected = [row for row in lots if row.output_group == group.name and reader.read(PROGRESS, row, group.company)]
        evidence = dict(progress=list(reversed(selected[:HISTORY_LIMIT])), reports_truncated=len(selected) > HISTORY_LIMIT)
        view['reports'].append(_report(reader, run, evidence, group.company, pending=True, group=group))
    return result
