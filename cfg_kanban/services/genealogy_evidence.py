"""Approved evidence DTOs. Raw genealogy rows, JSON proofs and credentials stay private."""
import json

import frappe

from cfg_kanban.services.genealogy_access import HU
from cfg_kanban.services.genealogy_graph import selected

LEDGER = 'CFG Kanban Handling Unit Quantity Ledger'
TRACE = 'CFG Kanban Material Trace'
LINE = 'CFG Kanban Material Trace Line'
CERT = 'CFG Process Certificate'
RUN = 'CFG Process Certificate Run'
OUTPUT = 'CFG Certificate Output'
INPUT = 'CFG Certificate Input'
PROGRESS = 'CFG Certificate Process Progress'
DRAW = 'CFG Kanban Operation Material Draw'
LIMIT = 500
UNIT_FIELDS = ('name', 'handling_unit_id', 'tag_kind', 'handling_unit_type', 'item_code',
    'short_description', 'batch_no', 'stock_uom', 'original_qty', 'current_qty', 'reserved_qty',
    'available_qty', 'serial_count', 'inventory_company', 'current_warehouse', 'physical_custodian',
    'identity_state', 'movement_state', 'quality_state', 'packed_on', 'expiry_date')
CAPTURE_KEYS = frozenset(('printed_expiry', 'output_serial', 'first_output_serial', 'last_output_serial'))


def unpack(value):
    try:
        result = json.loads(value) if isinstance(value, str) else value
        return result if isinstance(result, dict) else {}
    except (ValueError, TypeError):
        return {}


def scalar(value):
    return value if isinstance(value, (str, int, float, bool)) or value is None else None


class Evidence:
    def __init__(self, reader, units, *, offsets=None, page_size=50):
        self.reader, self.units = reader, units
        self.contexts = {name: reader.context(unit) for name, unit in units.items()}
        self.limited = set()
        self.sections = {}
        self.counts = {}
        self.offsets, self.page_size, self.more = dict(offsets or {}), page_size, {}

    def page_rows(self, section, doctype, fields, filters=None, *, or_filters=None):
        ordering = {'timeline': 'posting_datetime desc, creation desc, name desc',
            'container_history': 'loaded_on asc, name asc', 'serial_history': 'assigned_on asc, name asc',
            'delivery_allocations': 'reserved_on asc, name asc', 'material_runs': 'drawn_on asc, name asc'}
        rows = selected(doctype, ['name', 'owner', *fields], filters, or_filters=or_filters,
            limit=self.page_size + 1, start=self.offsets.get(section, 0), order_by=ordering.get(section, 'name asc'))
        self.more[section] = len(rows) > self.page_size
        return rows[:self.page_size]

    def rows(self, doctype, fields, filters=None, *, or_filters=None):
        remaining = LIMIT - self.counts.get(doctype, 0)
        if remaining <= 0:
            self.limited.add(doctype)
            return []
        rows = selected(doctype, ['name', 'owner', *fields], filters,
                        or_filters=or_filters, limit=remaining + 1)
        if len(rows) > remaining:
            self.limited.add(doctype)
        self.counts[doctype] = self.counts.get(doctype, 0) + min(len(rows), remaining)
        return rows[:remaining]

    def context(self, company, unit_name=None):
        if unit_name in self.contexts and self.units[unit_name].inventory_company == company:
            return self.contexts[unit_name]
        return next((self.contexts[n] for n, u in self.units.items() if u.inventory_company == company), {'company': company})

    def company(self, row):
        value = row.get('company') or row.get('inventory_company') or row.get('selling_company')
        if value:
            return value
        wo = row.get('work_order')
        cycle = row.get('kanban_cycle')
        return (frappe.db.get_value('Work Order', wo, 'company') if wo else None) or (
            frappe.db.get_value('CFG Kanban Cycle', cycle, 'company') if cycle else None)

    def project(self, row, fields, company=None, *, parent=None):
        company = company or self.company(row)
        return self.reader.project(row.doctype, row, company, fields, self.context(company), parent=parent)

    def reference(self, doctype, name, company):
        return self.reader.reference(doctype, name, company, self.context(company))

    def tag(self, name):
        unit = self.units.get(name)
        return {'name': unit.name, 'visible_code': unit.handling_unit_id, 'restricted': False} if unit else {
            'visible_code': 'Restricted Company segment', 'restricted': True}

    def unit(self, unit):
        result = self.reader.project(HU, unit, unit.inventory_company, UNIT_FIELDS,
                                     self.contexts[unit.name]) or {}
        result['visible_code'] = result.pop('handling_unit_id', None)
        result['references'] = []
        for field, dt in (('work_order', 'Work Order'), ('kanban_cycle', 'CFG Kanban Cycle'),
                          ('parent_handling_unit', HU), ('root_handling_unit', HU),
                          ('replacement_of', HU), ('replaced_by', HU)):
            if unit.get(field) and self.reader.field(HU, unit, unit.inventory_company, field, self.contexts[unit.name]):
                reference = self.reference(dt, unit.get(field), unit.inventory_company)
                if reference:
                    result['references'].append(reference)
        if all(self.reader.field(HU, unit, unit.inventory_company, field, self.contexts[unit.name])
               for field in ('origin_reference_doctype', 'origin_reference_name')):
            result['origin'] = self.reference(unit.origin_reference_doctype, unit.origin_reference_name, unit.inventory_company)
        result['inherited_fields'] = self.inherited(unit)
        return result

    def inherited(self, unit):
        if not self.reader.field(HU, unit, unit.inventory_company, 'inherited_certificate_data_json', self.contexts[unit.name]):
            return []
        payload = unit.get('inherited_certificate_data_json')
        if not payload:
            return []
        from cfg_kanban.services.finished_certificate_model import checked
        try:
            data = checked(unpack(payload))
        except (ValueError, TypeError):
            self.reader.notices.add('Saved inherited certificate data needs controlled review; no unverified payload is displayed.')
            return []
        result = []
        for field in data.get('fields', []):
            # These are already-approved product attributes on this exact tag.
            # Proof dictionaries and nested report identities are not public DTOs.
            item = {key: scalar(field.get(key)) for key in ('key', 'field_key', 'label', 'data_type', 'value_scope', 'target_field')}
            if field.get('value_scope') == 'Shared Value':
                item['value'] = scalar(field.get('value'))
            else:
                item['reports'] = [{'value': scalar(report.get('value'))} for report in field.get('reports', [])]
            item['provenance'] = 'Recorded inherited product attribute; source permissions apply separately'
            result.append(item)
        return result

    def edge(self, edge):
        kind, name = edge['kind'], edge['evidence']
        if kind == 'trace':
            parent = self.reader.doc(TRACE, name)
            company = self.company(parent) if parent else None
            data = self.project(parent, ['status', 'purpose', 'stock_entry_reference', 'work_order'], company) if parent else None
            if not data:
                return {'relation_type': 'Restricted lineage evidence', 'restricted': True}
            row = dict(relation_type='Production Transformation', status=data.get('status'), purpose=data.get('purpose'),
                       allocation_scope='Separate trace input/output quantities; no inferred pairwise allocation')
            for direction in ('source', 'target'):
                line = self.reader.doc(LINE, edge[direction + '_line'])
                values = self.project(line, ['qty', 'stock_uom'], company, parent=parent) if line else None
                if values:
                    prefix = 'input' if direction == 'source' else 'output'
                    row[prefix + '_qty'], row[prefix + '_uom'] = values.get('qty'), values.get('stock_uom')
            row['reference'] = self.reference('Stock Entry', data.get('stock_entry_reference'), company)
            return row
        if kind == 'ledger':
            document = self.reader.doc(LEDGER, name)
            row = self.movement(document) if document else None
            return dict(relation_type=row.pop('event_type', 'Recorded movement'), **row) if row else {
                'relation_type': 'Restricted movement evidence', 'restricted': True}
        if kind == 'family':
            unit = self.units.get(name)
            data = self.project(unit, ['parent_handling_unit'], unit.inventory_company) if unit else None
            return {'relation_type': 'Detachable Child Tag', 'status': 'Recorded'} if data and data.get('parent_handling_unit') else {
                'relation_type': 'Restricted lineage evidence', 'restricted': True}
        if kind == 'container':
            row = self.reader.doc('CFG Kanban Container Content', name)
            data = self.project(row, ['state', 'container_handling_unit', 'content_handling_unit']) if row else None
            return {'relation_type': 'Current container membership', 'status': data.get('state'),
                    'allocation_scope': 'Physical grouping, not material consumption'} if data and all(
                        data.get(key) for key in ('container_handling_unit', 'content_handling_unit')) else {
                        'relation_type': 'Restricted membership evidence', 'restricted': True}
        if kind == 'work_order':
            draw = self.reader.doc(DRAW, name)
            data = self.project(draw, ['status', 'used_qty', 'stock_uom', 'work_order', 'material_trace']) if draw else None
            if not data:
                return {'relation_type': 'Restricted Work Order evidence', 'restricted': True}
            trace = self.reader.doc(TRACE, data.get('material_trace'))
            proof = self.project(trace, ['status'], self.company(draw)) if trace else None
            status = 'ERP confirmed' if proof and proof.get('status') == 'Confirmed' else ('ERP reversed' if proof and proof.get('status') == 'Reversed' else 'Reported; ERP proof unavailable')
            return dict(relation_type='Work Order material use', status=status,
                input_qty=data.get('used_qty'), input_uom=data.get('stock_uom'),
                allocation_scope='Work Order scope; not an allocation to each finished tag',
                reference=self.reference('Work Order', data.get('work_order'), self.company(draw)))
        if kind == 'work_order_trace':
            parent = self.reader.doc(TRACE, name)
            data = self.project(parent, ['status', 'purpose', 'work_order']) if parent else None
            if not data:
                return {'relation_type': 'Restricted Work Order evidence', 'restricted': True}
            line = self.reader.doc(LINE, edge['source_line'])
            values = self.project(line, ['qty', 'stock_uom'], parent.company, parent=parent) if line else {}
            return dict(relation_type='Settled Work Order material evidence', status=data.get('status'),
                input_qty=(values or {}).get('qty'), input_uom=(values or {}).get('stock_uom'),
                allocation_scope='Work Order scope; not an allocation to each finished tag',
                reference=self.reference('Work Order', data.get('work_order'), parent.company))
        if kind == 'certificate':
            run = self.reader.doc(RUN, name)
            data = self.project(run, ['status', 'repack_stock_entry']) if run else None
            return dict(relation_type='Certification claim', status=data.get('status'),
                allocation_scope='Run claim evidence; ERP posting is shown separately',
                reference=self.reference('Stock Entry', data.get('repack_stock_entry'), run.company)) if data else {
                    'relation_type': 'Restricted certificate evidence', 'restricted': True}
        return {'relation_type': 'Recorded relationship'}

    def movement(self, row):
        if not row:
            return None
        for side in ('source', 'destination'):
            company, warehouse = row.get(side + '_company'), row.get(side + '_warehouse')
            if not self.reader.location(company, warehouse, LEDGER):
                continue
            data = self.project(row, ['name', 'event_type', 'posting_datetime', 'stock_qty', 'stock_uom',
                'source_qty_delta', 'destination_qty_delta', 'reference_doctype', 'reference_name'], company)
            if not data:
                continue
            for endpoint in ('source', 'destination'):
                comp, wh = row.get(endpoint + '_company'), row.get(endpoint + '_warehouse')
                permitted = self.reader.location(comp, wh, LEDGER) and bool(self.reader.authority(comp, self.context(comp))[0])
                for suffix in ('company', 'warehouse'):
                    field = endpoint + '_' + suffix
                    if permitted and self.reader.field(LEDGER, row, company, field, self.context(company)):
                        data[field] = row.get(field)
                if not permitted:
                    data.pop(endpoint + '_qty_delta', None)
                link = endpoint + '_handling_unit'
                data[endpoint + '_tag'] = self.tag(row.get(link)) if permitted and self.reader.field(
                    LEDGER, row, company, link, self.context(company)) else {
                    'restricted': True, 'visible_code': 'Restricted Company segment'}
            data['reference'] = self.reference(data.pop('reference_doctype', None), data.pop('reference_name', None), company)
            return data
        return None

    def timeline(self):
        rows = self.page_rows('timeline', LEDGER, ['event_type', 'posting_datetime', 'source_handling_unit', 'destination_handling_unit',
            'stock_qty', 'stock_uom', 'source_qty_delta', 'destination_qty_delta', 'source_company',
            'destination_company', 'source_warehouse', 'destination_warehouse', 'reference_doctype', 'reference_name'],
            or_filters=[['source_handling_unit', 'in', list(self.units)], ['destination_handling_unit', 'in', list(self.units)]])
        result, restricted = [], False
        for row in rows:
            value = self.movement(row)
            if value:
                result.append(value)
            else:
                restricted = True
        if restricted:
            result.append({'restricted': True, 'event_type': 'Restricted movement evidence'})
        return result

    def manifests(self):
        dt = 'CFG Kanban Movement Manifest'
        lines = frappe.get_all('CFG Kanban Manifest Line', filters={'handling_unit': ['in', list(self.units)]},
            fields=['parent'], group_by='parent', order_by='parent asc', limit_page_length=self.page_size + 1,
            limit_start=self.offsets.get('manifests', 0))
        self.more['manifests'] = len(lines) > self.page_size
        lines = lines[:self.page_size]
        rows = self.rows(dt, ['state', 'source_company', 'destination_company', 'source_warehouse',
            'destination_warehouse', 'dispatch_delivery_note', 'receipt_purchase_receipt'],
            {'name': ['in', sorted({row.parent for row in lines})]}) if lines else []
        result, restricted = [], False
        for row in rows:
            company = next((row.get(side + '_company') for side in ('source', 'destination')
                if self.reader.location(row.get(side + '_company'), row.get(side + '_warehouse'), dt)), None)
            data = self.project(row, ['name', 'state'], company)
            if not data:
                restricted = True
                continue
            for side, field, target in (('source', 'dispatch_delivery_note', 'Delivery Note'),
                                        ('destination', 'receipt_purchase_receipt', 'Purchase Receipt')):
                comp, wh = row.get(side + '_company'), row.get(side + '_warehouse')
                permitted = self.reader.location(comp, wh, dt) and bool(self.reader.authority(comp, self.context(comp))[0])
                data[side + '_restricted'] = not permitted
                for suffix in ('company', 'warehouse'):
                    key = side + '_' + suffix
                    if permitted and self.reader.field(dt, row, company, key, self.context(company)):
                        data[key] = row.get(key)
                if permitted and self.reader.field(dt, row, company, field, self.context(company)):
                    data[field] = self.reference(target, row.get(field), comp)
            result.append(data)
        if restricted:
            result.append({'restricted': True})
        return result

    def containers(self):
        dt = 'CFG Kanban Container Content'
        rows = self.page_rows('container_history', dt, ['company', 'warehouse', 'state', 'container_handling_unit', 'content_handling_unit',
            'qty', 'stock_uom', 'loaded_on', 'unloaded_on'],
            or_filters=[['container_handling_unit', 'in', list(self.units)], ['content_handling_unit', 'in', list(self.units)]])
        result = []
        for row in rows:
            if not self.reader.location(row.company, row.warehouse, dt):
                continue
            data = self.project(row, ['name', 'state', 'qty', 'stock_uom', 'loaded_on', 'unloaded_on'])
            if data:
                for key, field in (('container', 'container_handling_unit'), ('content', 'content_handling_unit')):
                    data[key] = self.tag(row.get(field)) if self.reader.field(dt, row, row.company, field, self.context(row.company)) else self.tag(None)
                result.append(data)
        return result

    def serials(self):
        dt = 'CFG Kanban Handling Unit Serial'
        rows = self.page_rows('serial_history', dt, ['handling_unit', 'serial_no', 'item_code', 'batch_no', 'state', 'assigned_on', 'released_on',
            'assignment_reference_doctype', 'assignment_reference_name', 'release_reference_doctype', 'release_reference_name'],
            {'handling_unit': ['in', list(self.units)]})
        result = []
        for row in rows:
            unit = self.units[row.handling_unit]
            data = self.project(row, ['name', 'serial_no', 'item_code', 'batch_no', 'state', 'assigned_on', 'released_on'], unit.inventory_company)
            if data:
                data['tag'] = self.tag(row.handling_unit) if self.reader.field(dt, row, unit.inventory_company, 'handling_unit', self.contexts[unit.name]) else self.tag(None)
                for prefix in ('assignment', 'release'):
                    keys = (prefix + '_reference_doctype', prefix + '_reference_name')
                    if all(self.reader.field(dt, row, unit.inventory_company, key, self.contexts[unit.name]) for key in keys):
                        data[prefix] = self.reference(row.get(keys[0]), row.get(keys[1]), unit.inventory_company)
                result.append(data)
        return result

    def deliveries(self):
        dt, session_dt = 'CFG Kanban Delivery Allocation', 'CFG Kanban Delivery Session'
        rows = self.page_rows('delivery_allocations', dt, ['handling_unit', 'delivery_session', 'state', 'allocated_qty', 'delivered_qty', 'stock_uom',
            'delivery_note', 'reserved_on', 'released_on'], {'handling_unit': ['in', list(self.units)]})
        result = []
        for row in rows:
            session = self.reader.doc(session_dt, row.delivery_session)
            company = self.company(session) if session else None
            parent = self.project(session, ['name', 'site_code', 'site_name', 'selling_company', 'state'], company) if session else None
            data = self.project(row, ['name', 'state', 'allocated_qty', 'delivered_qty', 'stock_uom', 'reserved_on', 'released_on'], company)
            if not parent or not data:
                continue
            data['session'] = parent
            data['tag'] = self.tag(row.handling_unit) if self.reader.field(dt, row, company, 'handling_unit', self.context(company)) else self.tag(None)
            if self.reader.field(dt, row, company, 'delivery_note', self.context(company)):
                data['delivery_note'] = self.reference('Delivery Note', row.delivery_note, company)
            result.append(data)
        return result

    def production(self):
        marks = ','.join(['%s'] * len(self.units))
        history_rows = getattr(self, 'history_rows', None)
        if history_rows is not None:
            names = []  # Already root-bound, filtered and limited by the history query.
        else:
            names = frappe.db.sql('select distinct parent from `tabCFG Kanban Material Trace Line` '
                'where handling_unit in (' + marks + ") and status in ('Confirmed','Reversed') "
                'order by parent limit %s offset %s', (*self.units, self.page_size + 1,
                    self.offsets.get('production_records', 0)), as_dict=True)
        self.more['production_records'] = len(names) > self.page_size
        traces = self.rows(TRACE, ['company', 'status', 'purpose', 'stock_entry_reference', 'work_order', 'kanban_cycle'],
            {'name': ['in', [row.parent for row in names[:self.page_size]]]}) if names else []
        if history_rows is not None and self.requested_section == 'production_records':
            traces = history_rows
        result, cycles, trace_names = [], set(), set()
        for row in traces:
            data = self.project(row, ['name', 'company', 'status', 'purpose', 'stock_entry_reference', 'work_order', 'kanban_cycle'])
            if not data:
                continue
            data['stock_entry'] = self.reference('Stock Entry', data.pop('stock_entry_reference', None), row.company)
            data['work_order'] = self.reference('Work Order', data.pop('work_order', None), row.company)
            if data.get('kanban_cycle'):
                cycles.add(data.pop('kanban_cycle'))
            trace_names.add(row.name)
            result.append(data)
            entry = self.reader.doc('Stock Entry', row.stock_entry_reference)
            if entry:
                native = self.project(entry, ['name', 'docstatus', 'purpose', 'posting_date', 'posting_time', 'fg_completed_qty',
                    'work_order', 'job_card', 'cfg_kanban_job_card'], row.company)
                if native:
                    data['erp'] = {key: value for key, value in native.items() if key not in ('job_card', 'cfg_kanban_job_card', 'work_order')}
                    data['job_card'] = self.reference('Job Card', native.get('cfg_kanban_job_card') or native.get('job_card'), row.company)
        draws = self.page_rows('material_runs', DRAW, ['work_order', 'job_card', 'kanban_cycle', 'source_handling_unit', 'material_run', 'material_trace',
            'status', 'item_code', 'batch_no', 'source_warehouse', 'used_qty', 'remaining_qty', 'stock_uom'],
            {'source_handling_unit': ['in', list(self.units)]})
        material = []
        for row in draws:
            company = self.company(row)
            data = self.project(row, ['name', 'status', 'item_code', 'batch_no', 'used_qty', 'remaining_qty', 'stock_uom',
                'work_order', 'job_card', 'material_run', 'kanban_cycle', 'material_trace'], company)
            if not data or not self.reader.location(company, row.source_warehouse, DRAW):
                continue
            for field, target in (('work_order', 'Work Order'), ('job_card', 'Job Card'),
                                   ('material_run', 'CFG Kanban Operation Material Run'), ('material_trace', TRACE)):
                data[field] = self.reference(target, data.get(field), company)
            if data.get('kanban_cycle'):
                cycles.add(data.pop('kanban_cycle'))
            data['tag'] = self.tag(row.source_handling_unit) if self.reader.field(DRAW, row, company, 'source_handling_unit', self.context(company)) else self.tag(None)
            data['evidence_level'] = 'Reported material use; ERP submission is separate'
            material.append(data)
        execution_dt = 'CFG Kanban Process Execution'
        for unit in self.units.values():
            if unit.get('kanban_cycle') and self.reader.field(HU, unit, unit.inventory_company, 'kanban_cycle', self.contexts[unit.name]):
                cycles.add(unit.kanban_cycle)
        jobs = self.page_rows('executions', execution_dt, ['kanban_cycle', 'operation', 'workstation', 'job_card', 'status', 'processed_qty', 'good_qty'],
            {'kanban_cycle': ['in', sorted(cycles)]}) if cycles or getattr(self, 'requested_section', None) == 'executions' else []
        executions = []
        for row in jobs:
            company = self.company(row)
            data = self.project(row, ['name', 'operation', 'workstation', 'status', 'processed_qty', 'good_qty', 'job_card'], company)
            if data:
                data['job_card'] = self.reference('Job Card', data.get('job_card'), company)
                executions.append(data)
        # Untagged rows are ERP-row evidence, never fabricated Handling Units.
        untagged = []
        if history_rows is not None and self.requested_section == 'untagged_materials':
            trace_names.update(row.parent for row in history_rows)
        for row in self.page_rows('untagged_materials', LINE, ['parent', 'direction', 'handling_unit', 'item_code', 'batch_no', 'warehouse', 'qty', 'stock_uom', 'status'],
                {'parent': ['in', sorted(trace_names)], 'handling_unit': ['is', 'not set']}) if trace_names else []:
            if row.handling_unit:
                continue
            parent = self.reader.doc(TRACE, row.parent)
            data = self.project(row, ['direction', 'item_code', 'batch_no', 'qty', 'stock_uom', 'status'], parent.company, parent=parent)
            if data and self.reader.location(parent.company, row.warehouse, LINE) and self.reader.values_allowed('Item', [row.item_code]):
                data['evidence_level'] = 'ERP document row; no exact Stock Tag recorded'
                untagged.append(data)
        return result, material, executions, untagged

    def certificates(self):
        from cfg_kanban.services.genealogy_certificate_evidence import pages
        return pages(self)

    def collect(self):
        production, material, executions, untagged = self.production()
        certs, sets, runs, outputs, inputs, reports = self.certificates()
        return dict(timeline=self.timeline(), manifests=self.manifests(), container_history=self.containers(),
            serial_history=self.serials(), delivery_allocations=self.deliveries(), production_records=production,
            material_runs=material, executions=executions, untagged_materials=untagged, certificates=certs,
            certificate_sets=sets, certificate_runs=runs, certificate_outputs=outputs,
            certificate_inputs=inputs, certificate_reports=reports)
