"""Root/episode-bound history pages. No graph build, COUNT or lifetime DTO.

Query bounds precede materialization. Existing Reader/Evidence projections still
decide whether each candidate and each relationship may be shown.
"""
from datetime import timedelta
import json
import re
import secrets

import frappe
from frappe.utils import get_datetime, now_datetime

from cfg_kanban.services.genealogy_access import HU, deny
from cfg_kanban.services.genealogy_evidence import Evidence, LEDGER, TRACE, LINE, DRAW, RUN, INPUT, OUTPUT, PROGRESS, CERT
from cfg_kanban.services.genealogy_overview import CONTENT, _scoped, _revision
from cfg_kanban.services.genealogy_printing import TABLES

PREFIX = 'cfg-genealogy-history:'
PAGE_SIZE = 20
MAX_SIZE = 50
MAX_CANDIDATES = 150
DEFINITIONS = {
    'timeline': (LEDGER, 'posting_datetime'),
    'container_history': (CONTENT, 'loaded_on'),
    'production_records': (TRACE, 'confirmed_on'),
    'trace_lines': (LINE, None),
    'material_runs': (DRAW, 'drawn_on'),
    'executions': ('CFG Kanban Process Execution', 'started_on'),
    'untagged_materials': (LINE, None),
    'certificates': (CERT, 'issued_on'),
    'certificate_sets': ('CFG Process Certificate Set', 'created_on'),
    'certificate_runs': (RUN, 'started_on'),
    'certificate_inputs': (INPUT, 'picked_on'),
    'certificate_outputs': (OUTPUT, 'claimed_on'),
    'certificate_reports': (PROGRESS, 'recorded_on'),
    'serial_history': ('CFG Kanban Handling Unit Serial', 'assigned_on'),
    'manifests': ('CFG Kanban Movement Manifest', 'prepared_on'),
    'delivery_allocations': ('CFG Kanban Delivery Allocation', 'reserved_on'),
}
TITLES = {key: (title, columns) for key, title, columns in TABLES if key in DEFINITIONS}
TITLES['trace_lines'] = ('Exact Trace Materials / Outputs', (
    ('direction', 'Direction'), ('tag', 'Stock Tag'), ('item_code', 'Item'), ('batch_no', 'Batch'),
    ('warehouse', 'Warehouse'), ('qty', 'Quantity'), ('stock_uom', 'UOM'), ('status', 'Trace status')))
TITLES['container_history'] = ('Current / Previous Fill Episodes', (
    ('container', 'Container'), ('content', 'Content identity'), ('item_code', 'Item'), ('batch_no', 'Batch'),
    ('state', 'State'), ('qty', 'Original loaded qty'), ('stock_uom', 'UOM'),
    ('loaded_on', 'Loaded'), ('unloaded_on', 'Unloaded')))
TITLES = {key: (title, columns if any(field == 'name' for field, _ in columns)
    else (('name', 'Evidence record'), *columns)) for key, (title, columns) in TITLES.items()}


def sections():
    return [{'key': key, 'title': TITLES[key][0], 'columns': TITLES[key][1],
             'filters': _supported(key)} for key in DEFINITIONS]


def _supported(section):
    meta = frappe.get_meta(DEFINITIONS[section][0])
    keys = ['date_from', 'date_to', 'exact_reference']
    keys += [key for key in ('item_code', 'work_order', 'job_card', 'event_type') if meta.has_field(key)]
    if section in ('trace_lines', 'untagged_materials'):
        keys += ['work_order', 'trace']
    if section.startswith('certificate_') and section != 'certificate_sets':
        keys += ['run']
    return list(dict.fromkeys(keys))


def _text(value, label, maximum=200):
    if value is None or value == '':
        return ''
    if not isinstance(value, str) or len(value) > maximum:
        frappe.throw(label + ' must be one exact value.')
    return value.strip()


def filters(value=None):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            frappe.throw('Invalid genealogy history filters.')
    if value is None:
        value = {}
    allowed = {'date_from', 'date_to', 'all_dates', 'exact_reference', 'item_code', 'work_order', 'job_card', 'event_type', 'trace', 'run'}
    if not isinstance(value, dict) or set(value) - allowed:
        frappe.throw('Unsupported genealogy history filter.')
    result = {key: _text(value.get(key), key) for key in allowed - {'all_dates'}}
    raw = value.get('all_dates', False)
    if raw not in (False, True, 0, 1):
        frappe.throw('All dates must be enabled or disabled.')
    result['all_dates'] = bool(raw)
    for key in ('date_from', 'date_to'):
        if result[key]:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', result[key]):
                frappe.throw('History dates must use YYYY-MM-DD.')
            try:
                get_datetime(result[key])
            except (ValueError, TypeError):
                frappe.throw('Invalid history date.')
    if not result['all_dates'] and not result['date_from'] and not result['date_to'] and not result['exact_reference']:
        today = now_datetime().date()
        result['date_from'], result['date_to'] = str(today - timedelta(days=6)), str(today)
    if result['all_dates']:
        result['date_from'] = result['date_to'] = ''
    if result['date_from'] and result['date_to'] and result['date_from'] > result['date_to']:
        frappe.throw('History From Date must not be after To Date.')
    return result


def _company_clause(reader, dt, expression, context):
    ceiling = None
    for target in dict.fromkeys((HU, dt)):
        allowed = reader.allowed_values('Company', target)
        if allowed:
            ceiling = set(allowed) if ceiling is None else ceiling & set(allowed)
    if reader.profile:
        mirrored = {row.company for row in reader.assignments if row.company and
            reader.authority(row.company, dict(context, company=row.company))[0]}
        ceiling = mirrored if ceiling is None else ceiling & mirrored
    if ceiling is None:
        return '1=1', []  # An independently verified unrestricted native manager.
    if not ceiling:
        return '1=0', []
    names = sorted(ceiling)
    return expression + ' in (' + ','.join(['%s'] * len(names)) + ')', names


class Scope:
    def __init__(self, reader, root, episode=None):
        self.reader, self.root = reader, root
        self.units, self.members, self.proofs = {root.name: root}, {}, {}
        self.episode = _text(episode, 'Fill episode')
        self.target = root
        if self.episode:
            row = reader.doc(CONTENT, self.episode)
            proof = reader.project(CONTENT, row, row.company, ['container_handling_unit', 'content_handling_unit'],
                                    reader.context(root)) if row and row.container_handling_unit == root.name else None
            if not proof or proof.get('container_handling_unit') != root.name or not proof.get('content_handling_unit'):
                deny('This fill episode is unavailable in the selected container scope.')
            unit = reader.node(proof['content_handling_unit'])
            if not unit:
                deny('This fill identity is outside the current history permissions.')
            self.target = unit
            self.units[unit.name] = unit
        self.context = reader.context(self.target)

    def predicate(self, field):
        if self.episode or self.root.tag_kind != 'Reusable Container':
            return field + '=%s', [self.target.name]
        return ('(' + field + '=%s or ' + field + ' in (select hc.content_handling_unit from `tab' + CONTENT +
                "` hc where hc.container_handling_unit=%s and hc.state='Loaded'))"), [self.root.name, self.root.name]

    def any(self, fields):
        clauses, args = [], []
        for field in fields:
            clause, values = self.predicate(field)
            clauses.append(clause)
            args += values
        return '(' + ' or '.join(clauses) + ')', args

    def unit(self, name):
        if name and name not in self.units:
            value = self.reader.node(name)
            if value:
                self.units[name] = value
        return self.units.get(name)

    def member(self, name):
        if not name:
            return False
        if self.episode or self.root.tag_kind != 'Reusable Container':
            return name == self.target.name
        if name == self.root.name:
            return True
        if name not in self.members:
            rows = frappe.get_all(CONTENT, filters={'container_handling_unit': self.root.name,
                'content_handling_unit': name, 'state': 'Loaded'}, fields=['name'], limit_page_length=1)
            row = self.reader.doc(CONTENT, rows[0].name) if rows else None
            data = self.reader.project(CONTENT, row, row.company,
                ['container_handling_unit', 'content_handling_unit', 'state'], self.context) if row else None
            self.members[name] = bool(data and data.get('container_handling_unit') == self.root.name and
                data.get('content_handling_unit') == name and data.get('state') == 'Loaded' and self.unit(name))
        return self.members[name]

    def linked(self, row, fields, company=None, parent=None):
        company = company or row.get('company') or row.get('inventory_company') or self.target.inventory_company
        for field in fields:
            if (self.reader.field(row.doctype, row, company, field, self.context, parent=parent)
                    and self.member(row.get(field))):
                return True
        return False

    def trace_relation(self, alias='t'):
        condition, args = self.any(['hl.handling_unit', 'hl.physical_container'])
        return ('exists(select 1 from `tab' + LINE + '` hl where hl.parent=' + alias + '.name and ' + condition + ')'), args

    def prove_trace(self, name):
        key = ('trace', name)
        if key not in self.proofs:
            trace = self.reader.doc(TRACE, name)
            condition, args = self.any(['hl.handling_unit', 'hl.physical_container'])
            candidates = frappe.db.sql('select hl.name from `tab' + LINE + '` hl where hl.parent=%s and ' +
                condition + ' order by hl.name limit 6', (name, *args), as_dict=True) if trace else []
            good = False
            for candidate in candidates:
                line = self.reader.doc(LINE, candidate.name)
                if (self.reader.location(trace.company, line.warehouse, LINE) and
                        self.reader.readable(LINE, line, trace.company, self.context, parent=trace) and
                        self.linked(line, ('handling_unit', 'physical_container'), trace.company, parent=trace)):
                    good = True
                    break
            self.proofs[key] = good
        return self.proofs[key]

    def run_relation(self, alias='t'):
        direct, args = self.any([alias + '.source_handling_unit', alias + '.output_handling_unit'])
        inputs, values = self.any(['ci.source_handling_unit', 'ci.bound_handling_unit', 'ci.physical_container'])
        args += values
        outputs, values = self.predicate('co.handling_unit')
        args += values
        # Pending output may still have its printed code and no activated HU.
        code = self.target.handling_unit_id
        return ('(' + direct + ' or exists(select 1 from `tab' + INPUT + '` ci where ci.certificate_process_run=' + alias +
            '.name and ' + inputs + ') or exists(select 1 from `tab' + OUTPUT + '` co where co.certificate_process_run=' +
            alias + '.name and (' + outputs + ' or co.tag_code=%s)))'), args + [code]

    def prove_run(self, name):
        key = ('run', name)
        if key not in self.proofs:
            run = self.reader.doc(RUN, name)
            good = bool(run and self.reader.readable(RUN, run, run.company, self.context) and
                        self.linked(run, ('source_handling_unit', 'output_handling_unit'), run.company))
            if run and not good:
                for dt, alias, fields in ((INPUT, 'ci', ('source_handling_unit', 'bound_handling_unit', 'physical_container')),
                                           (OUTPUT, 'co', ('handling_unit',))):
                    condition, args = self.any([alias + '.' + field for field in fields])
                    if dt == OUTPUT:
                        condition = '(' + condition + ' or co.tag_code=%s)'
                        args += [self.target.handling_unit_id]
                    rows = frappe.db.sql('select ' + alias + '.name from `tab' + dt + '` ' + alias + ' where ' +
                        alias + '.certificate_process_run=%s and ' + condition + ' order by ' + alias + '.name limit 6',
                        (name, *args), as_dict=True)
                    for candidate in rows:
                        row = self.reader.doc(dt, candidate.name)
                        if not self.reader.readable(dt, row, run.company, self.context) or not self.reader.field(
                                dt, row, run.company, 'certificate_process_run', self.context):
                            continue
                        good = self.linked(row, fields, run.company)
                        if dt == OUTPUT and row.tag_code == self.target.handling_unit_id:
                            good = good or self.reader.field(dt, row, run.company, 'tag_code', self.context)
                        if good:
                            break
                    if good:
                        break
            self.proofs[key] = bool(good and run and self.reader.readable(RUN, run, run.company, self.context))
        return self.proofs[key]


def _plan(section, scope, selected):
    dt, timefield = DEFINITIONS[section]
    clauses, args, joins = [], [], ''
    company, warehouse = 't.company', 'warehouse'
    if section == 'timeline':
        relation, values = scope.any(['t.source_handling_unit', 't.destination_handling_unit'])
        clauses.append(relation); args += values
        sides, values = [], []
        for side in ('source', 'destination'):
            co, vals = _company_clause(scope.reader, dt, 't.' + side + '_company', scope.context)
            wh, whargs = _scoped(scope.reader, dt, 't', [('Warehouse', side + '_warehouse')])
            wh = ['(' + clause + " or coalesce(t." + side + "_warehouse,'')='')" for clause in wh]
            sides.append('(' + ' and '.join([co, *wh]) + ')'); values += vals + whargs
        clauses.append('(' + ' or '.join(sides) + ')'); args += values
        company = warehouse = None
    elif section == 'container_history':
        if scope.episode:
            clauses.append('t.name=%s'); args.append(scope.episode)
        if scope.root.tag_kind == 'Reusable Container':
            clauses.append('t.container_handling_unit=%s'); args.append(scope.root.name)
        else:
            clauses.append('t.content_handling_unit=%s'); args.append(scope.target.name)
    elif section in ('production_records', 'untagged_materials', 'trace_lines'):
        if section == 'production_records':
            relation, values = scope.trace_relation(); clauses.append(relation); args += values
            warehouse = None
        else:
            joins = ' join `tab' + TRACE + '` tr on tr.name=t.parent'
            company = 'tr.company'
            if selected['trace']:
                if not scope.prove_trace(selected['trace']):
                    deny('This Material Trace is outside the selected stock history.')
                clauses.append('t.parent=%s'); args.append(selected['trace'])
            else:
                relation, values = scope.trace_relation('tr'); clauses.append(relation); args += values
            if section == 'untagged_materials':
                clauses.append("coalesce(t.handling_unit,'')=''")
    elif section == 'material_runs':
        relation, values = scope.any(['t.source_handling_unit', 't.physical_container']); clauses.append(relation); args += values
        joins = ' left join `tabWork Order` wo on wo.name=t.work_order left join `tabCFG Kanban Cycle` cy on cy.name=t.kanban_cycle'
        company, warehouse = 'coalesce(wo.company,cy.company)', 'source_warehouse'
    elif section == 'executions':
        hu, values = scope.predicate('hx.name')
        draw, dargs = scope.any(['dr.source_handling_unit', 'dr.physical_container'])
        clauses.append('(t.kanban_cycle in (select hx.kanban_cycle from `tab' + HU + '` hx where ' + hu +
            ') or t.kanban_cycle in (select dr.kanban_cycle from `tab' + DRAW + '` dr where ' + draw + '))')
        args += values + dargs
        joins = ' join `tabCFG Kanban Cycle` cy on cy.name=t.kanban_cycle'
        company, warehouse = 'cy.company', None
    elif section == 'certificates':
        relation, values = scope.predicate('t.handling_unit'); clauses.append(relation); args += values
        company = 't.inventory_company'
    elif section in ('certificate_runs', 'certificate_inputs', 'certificate_outputs', 'certificate_reports'):
        alias = 't' if dt == RUN else 'cr'
        if dt != RUN:
            joins = ' join `tab' + RUN + '` cr on cr.name=t.certificate_process_run'
        relation, values = scope.run_relation(alias); clauses.append(relation); args += values
        if selected['run']:
            if not scope.prove_run(selected['run']):
                deny('This Certification Run is outside the selected stock history.')
            clauses.append(alias + '.name=%s'); args.append(selected['run'])
        warehouse = 'source_warehouse' if dt in (RUN, INPUT) else None
    elif section == 'certificate_sets':
        hu, hargs = scope.predicate('hx.name')
        cert, cargs = scope.predicate('pc.handling_unit')
        output, oargs = scope.predicate('co.handling_unit')
        clauses.append('(t.name in (select hx.process_certificate_set from `tab' + HU + '` hx where ' + hu +
            ') or t.name in (select pc.certificate_set from `tab' + CERT + '` pc where ' + cert +
            ') or t.name in (select co.result_certificate_set from `tab' + OUTPUT + '` co where ' + output + ' or co.tag_code=%s))')
        args += hargs + cargs + oargs + [scope.target.handling_unit_id]
        company = warehouse = None
    elif section == 'serial_history':
        relation, values = scope.predicate('t.handling_unit'); clauses.append(relation); args += values
        warehouse = 'warehouse_at_assignment'
    elif section == 'delivery_allocations':
        relation, values = scope.predicate('t.handling_unit'); clauses.append(relation); args += values
        joins = ' join `tabCFG Kanban Delivery Session` ds on ds.name=t.delivery_session'
        company, warehouse = 'ds.selling_company', 'source_warehouse'
    elif section == 'manifests':
        relation, values = scope.predicate('ml.handling_unit')
        clauses.append('exists(select 1 from `tabCFG Kanban Manifest Line` ml where ml.parent=t.name and ' + relation + ')')
        args += values
        sides, values = [], []
        for side in ('source', 'destination'):
            co, vals = _company_clause(scope.reader, dt, 't.' + side + '_company', scope.context)
            wh, whargs = _scoped(scope.reader, dt, 't', [('Warehouse', side + '_warehouse')])
            wh = ['(' + clause + " or coalesce(t." + side + "_warehouse,'')='')" for clause in wh]
            sides.append('(' + ' and '.join([co, *wh]) + ')'); values += vals + whargs
        clauses.append('(' + ' or '.join(sides) + ')'); args += values
        company = warehouse = None
    if company:
        co, vals = _company_clause(scope.reader, dt, company, scope.context)
        clauses.append(co); args += vals
    masters = [('Item', 'item_code'), ('Batch', 'batch_no'), ('UOM', 'stock_uom')]
    if warehouse:
        masters.append(('Warehouse', warehouse))
    meta = scope.reader.meta(dt)
    for kind, field in masters:
        if not meta.has_field(field):
            continue
        extra, values = _scoped(scope.reader, dt, 't', [(kind, field)])
        if kind != 'Batch' and (kind == 'Warehouse' or not meta.get_field(field).get('reqd')):
            extra = ['(' + clause + " or coalesce(t.`" + field + "`,'')='')" for clause in extra]
        clauses += extra; args += values
    timestamp = 'coalesce(t.' + timefield + ",t.creation,'')" if timefield else "coalesce(t.creation,'')"
    for field, sign in (('date_from', '>='), ('date_to', '<')):
        if selected[field]:
            stamp = get_datetime(selected[field]) + (timedelta(days=1) if field == 'date_to' else timedelta())
            clauses.append(timestamp + sign + '%s'); args.append(str(stamp))
    for field in ('item_code', 'event_type'):
        if selected[field]:
            if not meta.has_field(field):
                clauses.append('1=0')
            else:
                clauses.append('t.' + field + '=%s'); args.append(selected[field])
    for field in ('work_order', 'job_card'):
        if not selected[field]:
            continue
        if meta.has_field(field):
            clauses.append('t.' + field + '=%s'); args.append(selected[field])
        elif section in ('trace_lines', 'untagged_materials') and field == 'work_order':
            clauses.append('tr.work_order=%s'); args.append(selected[field])
        else:
            clauses.append('1=0')
    if selected['exact_reference']:
        fields = [key for key in ('name', 'reference_name', 'work_order', 'job_card', 'stock_entry_reference',
            'certificate_process_run', 'source_declaration', 'repack_stock_entry', 'bound_stock_entry', 'delivery_note',
            'dispatch_delivery_note', 'receipt_purchase_receipt', 'source_reference_name') if key == 'name' or meta.has_field(key)]
        clauses.append('(' + ' or '.join('t.' + field + '=%s' for field in fields) + ')')
        args += [selected['exact_reference']] * len(fields)
    return dt, joins, clauses, args, timestamp


def _prove(section, row, scope):
    r = scope.reader
    company = row.get('company') or row.get('inventory_company') or scope.target.inventory_company
    if section == 'timeline':
        good = scope.linked(row, ('source_handling_unit', 'destination_handling_unit'), company)
        for field in ('source_handling_unit', 'destination_handling_unit'):
            scope.unit(row.get(field))
        return good
    if section == 'container_history':
        good = scope.linked(row, ('container_handling_unit', 'content_handling_unit'), company)
        scope.unit(row.content_handling_unit)
        return good
    if section == 'production_records':
        return scope.prove_trace(row.name)
    if section in ('trace_lines', 'untagged_materials'):
        return scope.prove_trace(row.parent)
    if section == 'material_runs':
        return scope.linked(row, ('source_handling_unit', 'physical_container'), company)
    if section in ('certificates', 'serial_history', 'delivery_allocations'):
        return scope.linked(row, ('handling_unit',), company)
    if section in ('certificate_runs', 'certificate_inputs', 'certificate_outputs', 'certificate_reports'):
        if section != 'certificate_runs' and not r.field(row.doctype, row, company, 'certificate_process_run', scope.context):
            return False
        return scope.prove_run(row.name if section == 'certificate_runs' else row.certificate_process_run)
    if section == 'executions':
        for unit in list(scope.units.values()):
            if unit.get('kanban_cycle') == row.kanban_cycle and r.field(HU, unit, unit.inventory_company, 'kanban_cycle', r.context(unit)):
                return True
        relation, args = scope.any(['dr.source_handling_unit', 'dr.physical_container'])
        found = frappe.db.sql('select dr.name from `tab' + DRAW + '` dr where dr.kanban_cycle=%s and ' + relation + ' order by dr.name limit 6',
                             (row.kanban_cycle, *args), as_dict=True)
        return any(scope.linked(r.doc(DRAW, item.name), ('source_handling_unit', 'physical_container')) and
                   r.readable(DRAW, r.doc(DRAW, item.name), company, scope.context) and
                   r.field(DRAW, r.doc(DRAW, item.name), company, 'kanban_cycle', scope.context) for item in found)
    if section == 'manifests':
        relation, args = scope.predicate('ml.handling_unit')
        lines = frappe.db.sql('select ml.name from `tabCFG Kanban Manifest Line` ml where ml.parent=%s and ' +
                             relation + ' order by ml.name limit 6', (row.name, *args), as_dict=True)
        for item in lines:
            line = r.doc('CFG Kanban Manifest Line', item.name)
            for co in (row.source_company, row.destination_company):
                if r.readable(line.doctype, line, co, dict(scope.context, company=co), parent=row) and scope.linked(line, ('handling_unit',), co, parent=row):
                    return True
        return False
    if section == 'certificate_sets':
        condition, args = scope.predicate('hx.name')
        found_units = frappe.db.sql('select hx.name from `tab' + HU + '` hx where hx.process_certificate_set=%s and ' +
            condition + ' order by hx.name limit 6', (row.name, *args), as_dict=True)
        for item in found_units:
            if scope.member(item.name):
                scope.unit(item.name)
        for unit in list(scope.units.values()):
            if unit.get('process_certificate_set') == row.name and r.field(HU, unit, unit.inventory_company, 'process_certificate_set', r.context(unit)):
                scope.proofs[('set-company', row.name)] = unit.inventory_company
                return True
        condition, args = scope.predicate('pc.handling_unit')
        found = frappe.db.sql('select pc.name from `tab' + CERT + '` pc where pc.certificate_set=%s and ' + condition + ' order by pc.name limit 6',
                             (row.name, *args), as_dict=True)
        for item in found:
            certificate = r.doc(CERT, item.name)
            if (r.readable(CERT, certificate, certificate.inventory_company, scope.context) and
                    scope.linked(certificate, ('handling_unit',), certificate.inventory_company) and
                    r.field(CERT, certificate, certificate.inventory_company, 'certificate_set', scope.context)):
                scope.proofs[('set-company', row.name)] = certificate.inventory_company
                return True
        condition, args = scope.predicate('co.handling_unit')
        found = frappe.db.sql('select co.name from `tab' + OUTPUT + '` co where co.result_certificate_set=%s and (' +
            condition + ' or co.tag_code=%s) order by co.name limit 6',
            (row.name, *args, scope.target.handling_unit_id), as_dict=True)
        for item in found:
            output = r.doc(OUTPUT, item.name)
            if (r.readable(OUTPUT, output, output.company, scope.context) and
                    r.field(OUTPUT, output, output.company, 'result_certificate_set', scope.context) and
                    r.field(OUTPUT, output, output.company, 'certificate_process_run', scope.context) and
                    scope.prove_run(output.certificate_process_run) and
                    (scope.linked(output, ('handling_unit',), output.company) or
                     (output.tag_code == scope.target.handling_unit_id and r.field(OUTPUT, output, output.company, 'tag_code', scope.context)))):
                scope.proofs[('set-company', row.name)] = output.company
                return True
        return False
    return False


class PageEvidence(Evidence):
    def __init__(self, scope, section, rows):
        super().__init__(scope.reader, scope.units, page_size=MAX_SIZE)
        self.requested_section, self.history_rows = section, rows

    def page_rows(self, section, *args, **kwargs):
        return self.history_rows if section == self.requested_section else []

    def rows(self, doctype, *args, **kwargs):
        return self.history_rows if doctype == TRACE and self.requested_section == 'production_records' else []


def _project(section, row, scope):
    r = scope.reader
    # Preload only the endpoints of this bounded row, not a closure of the graph.
    for field in ('handling_unit', 'source_handling_unit', 'bound_handling_unit', 'destination_handling_unit'):
        scope.unit(row.get(field))
    e = PageEvidence(scope, section, [row])
    if section == 'timeline':
        return e.movement(row)
    if section == 'container_history':
        values = e.containers()
        if values:
            data = values[0]
            for field in ('item_code', 'batch_no'):
                if r.field(CONTENT, row, row.company, field, scope.context):
                    data[field] = row.get(field)
            data['episode'] = row.name
            data['can_select_episode'] = bool(scope.root.tag_kind == 'Reusable Container' and
                row.container_handling_unit == scope.root.name and r.field(CONTENT, row, row.company, 'content_handling_unit', scope.context) and scope.unit(row.content_handling_unit))
            return data
    if section in ('production_records', 'material_runs', 'executions', 'untagged_materials'):
        values = e.production()[('production_records', 'material_runs', 'executions', 'untagged_materials').index(section)]
        if values:
            data = values[0]
            if section == 'production_records':
                data['trace_detail'] = row.name
            return data
    if section == 'trace_lines':
        parent = r.doc(TRACE, row.parent)
        data = r.project(LINE, row, parent.company, ['direction', 'item_code', 'batch_no', 'warehouse', 'qty', 'stock_uom', 'status'],
                         scope.context, parent=parent)
        if data and r.location(parent.company, row.warehouse, LINE):
            data['tag'] = e.tag(row.handling_unit) if r.field(LINE, row, parent.company, 'handling_unit', scope.context, parent=parent) else e.tag(None)
            return data
    if section in ('certificates', 'certificate_runs', 'certificate_inputs', 'certificate_outputs', 'certificate_reports'):
        index = {'certificates': 0, 'certificate_runs': 2, 'certificate_outputs': 3, 'certificate_inputs': 4, 'certificate_reports': 5}[section]
        values = e.certificates()[index]
        if values:
            data = values[0]
            if section == 'certificate_runs':
                data['run_detail'] = row.name
            return data
    if section == 'certificate_sets':
        company = scope.proofs.get(('set-company', row.name))
        return r.project(row.doctype, row, company, ['name', 'set_code', 'set_name', 'member_codes', 'active', 'created_on'], scope.context)
    if section == 'serial_history':
        data = r.project(row.doctype, row, row.company, ['name', 'serial_no', 'item_code', 'batch_no', 'state', 'assigned_on', 'released_on'], scope.context)
        if data:
            data['tag'] = e.tag(row.handling_unit) if r.field(row.doctype, row, row.company, 'handling_unit', scope.context) else e.tag(None)
            for prefix in ('assignment', 'release'):
                keys = (prefix + '_reference_doctype', prefix + '_reference_name')
                if all(r.field(row.doctype, row, row.company, key, scope.context) for key in keys):
                    data[prefix] = r.reference(row.get(keys[0]), row.get(keys[1]), row.company, scope.context)
        return data
    if section == 'delivery_allocations':
        values = e.deliveries()
        return values[0] if values else None
    if section == 'manifests':
        company = next((row.get(side + '_company') for side in ('source', 'destination') if r.location(row.get(side + '_company'), row.get(side + '_warehouse'), row.doctype)), None)
        data = r.project(row.doctype, row, company, ['name', 'state'], scope.context)
        if not data:
            return None
        for side, field, dt in (('source', 'dispatch_delivery_note', 'Delivery Note'), ('destination', 'receipt_purchase_receipt', 'Purchase Receipt')):
            co, wh = row.get(side + '_company'), row.get(side + '_warehouse')
            if r.location(co, wh, row.doctype) and r.authority(co, dict(scope.context, company=co))[0]:
                for suffix in ('company', 'warehouse'):
                    key = side + '_' + suffix
                    if r.field(row.doctype, row, company, key, scope.context):
                        data[key] = row.get(key)
                if r.field(row.doctype, row, company, field, scope.context):
                    data[field] = r.reference(dt, row.get(field), co, dict(scope.context, company=co))
        return data
    return None


def _token(reader, root, state, **changes):
    value = dict(state, **changes, binding=reader.binding(), scope=reader.scope_stamp(), root=root.name)
    token = secrets.token_urlsafe(32)
    frappe.cache.set_value(PREFIX + token, value, expires_in_sec=600)
    return token


def _filter_visible(section, row, scope, selected):
    """Filtering on a hidden relationship must not become a field-value oracle."""
    r = scope.reader
    parent = r.doc(TRACE, row.parent) if section in ('trace_lines', 'untagged_materials') else None
    company = parent.company if parent else row.get('company') or row.get('inventory_company') or scope.target.inventory_company
    def visible(key):
        return r.field(row.doctype, row, company, key, scope.context, parent=parent)
    timefield = DEFINITIONS[section][1]
    if (selected['date_from'] or selected['date_to']) and row.get(timefield) and not visible(timefield):
        return False
    for key in ('item_code', 'event_type', 'work_order', 'job_card'):
        if selected[key]:
            if parent and key == 'work_order':
                if not r.field(TRACE, parent, company, key, scope.context):
                    return False
            elif not visible(key):
                return False
    exact = selected['exact_reference']
    if exact:
        fields = ('name', 'reference_name', 'work_order', 'job_card', 'stock_entry_reference',
            'certificate_process_run', 'source_declaration', 'repack_stock_entry', 'bound_stock_entry', 'delivery_note',
            'dispatch_delivery_note', 'receipt_purchase_receipt', 'source_reference_name')
        if not any(row.get(key) == exact and visible(key) for key in fields):
            return False
    return True


def build(reader, root, section='timeline', selected=None, episode=None, cursor=None, page_size=None):
    if not isinstance(section, str) or section not in DEFINITIONS:
        frappe.throw('Choose one supported history section.')
    if page_size is None:
        page_size = 10 if section == 'container_history' else PAGE_SIZE
    if isinstance(page_size, bool) or not str(page_size).isdigit() or not 1 <= int(page_size) <= MAX_SIZE:
        frappe.throw('History page size must be between 1 and 50.')
    selected = filters(selected)
    unsupported = [key for key, value in selected.items() if value and key not in _supported(section) + ['all_dates']]
    if unsupported:
        frappe.throw('The selected history section does not record these filters: ' + ', '.join(sorted(unsupported)) + '. Choose another section or reset these filters.')
    state = dict(section=section, filters=selected, episode=_text(episode, 'Fill episode'),
        page_size=int(page_size), watermark=str(now_datetime()), after=None, reverse=False, page=1, root_revision=_revision(root))
    if cursor:
        if not isinstance(cursor, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,96}', cursor):
            deny('Invalid history continuation. Search this identity again.')
        saved = frappe.cache.get_value(PREFIX + cursor)
        if (not saved or saved.get('root') != root.name or saved.get('binding') != reader.binding() or saved.get('scope') != reader.scope_stamp()
                or saved.get('section') != section or saved.get('filters') != selected or saved.get('episode') != state['episode'] or saved.get('page_size') != int(page_size)
                or saved.get('root_revision') != state['root_revision']):
            deny('History page expired or its identity, filters or access changed. Search again.')
        state = saved
    scope = Scope(reader, root, state['episode'])
    target = (scope.target.name, _revision(scope.target))
    if cursor and state.get('target') != target:
        deny('The selected fill identity or its scope changed. Search this history again.')
    state = dict(state, target=target)
    dt, joins, conditions, args, timestamp = _plan(section, scope, selected)
    conditions.append('(t.creation is null or t.creation<=%s)'); args.append(state['watermark'])
    after, reverse = state['after'], state['reverse']
    output, keys, inspected, scan_key = [], [], 0, after
    budget = min(MAX_CANDIDATES, int(page_size) * 3 + 3)
    while len(output) <= int(page_size) and inspected < budget:
        clauses, values = list(conditions), list(args)
        if scan_key:
            sign = '>' if reverse else '<'
            clauses.append('(' + timestamp + sign + '%s or (' + timestamp + '=%s and t.name' + sign + '%s))')
            values += [scan_key[0], scan_key[0], scan_key[1]]
        direction = 'asc' if reverse else 'desc'
        count = min(int(page_size) + 1, budget - inspected)
        rows = frappe.db.sql('select t.name,' + timestamp + ' as sort_time from `tab' + dt + '` t' + joins + ' where ' +
            ' and '.join(clauses) + ' order by ' + timestamp + ' ' + direction + ',t.name ' + direction + ' limit %s', (*values, count), as_dict=True)
        if not rows:
            break
        for item in rows:
            inspected += 1
            row = reader.doc(dt, item.name)
            if row and _prove(section, row, scope) and _filter_visible(section, row, scope, selected):
                value = _project(section, row, scope)
                if value:
                    value['name'] = row.name
                    output.append(value); keys.append((str(item.sort_time or ''), item.name))
                    if len(output) > int(page_size):
                        break
        scan_key = (str(rows[-1].sort_time or ''), rows[-1].name)
        if len(rows) < count:
            break
    more = len(output) > int(page_size)
    output, keys = output[:int(page_size)], keys[:int(page_size)]
    if reverse:
        output.reverse(); keys.reverse()
    pagination = dict(page=state['page'], has_more=more if not reverse else state['page'] > 1)
    if keys:
        if (not reverse and (more or inspected >= budget)) or (reverse and state['page'] >= 1):
            pagination['next'] = _token(reader, root, state, after=keys[-1], reverse=False, page=state['page'] + 1)
        if state['page'] > 1:
            pagination['previous'] = _token(reader, root, state, after=keys[0], reverse=True, page=state['page'] - 1)
    # A short result after a rejection budget is explicitly incomplete, never
    # described as an exhaustive count of private or authorized records.
    incomplete = inspected >= budget and not more
    if incomplete and not keys and scan_key:
        direction = 'previous' if reverse else 'next'
        pagination[direction] = _token(reader, root, state, after=scan_key, reverse=reverse,
            page=max(1, state['page'] + (-1 if reverse else 1)))
    page_token = _token(reader, root, state)
    title, columns = TITLES[section]
    return dict(reader.public(), authenticated=True, view='history', root=root.name,
        section=section, title=title, columns=columns, rows=output, filters=selected, page_size=int(page_size),
        episode=state['episode'], focus_code=scope.target.handling_unit_id,
        pagination=pagination, page_token=page_token, incomplete=incomplete,
        notices=sorted(reader.notices), scope_stamp=reader.scope_stamp(), generated_on=now_datetime(),
        print_scope='Current history page only; selected section, dates, reference and exact fill scope')
