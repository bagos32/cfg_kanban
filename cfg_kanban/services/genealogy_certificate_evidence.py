"""Paged, exact certificate evidence for authorized graph identities."""
import frappe

from cfg_kanban.services.genealogy_evidence import CERT, RUN, INPUT, OUTPUT, PROGRESS, CAPTURE_KEYS, unpack, scalar


def _run_condition(names, codes):
    units, tags = ','.join(['%s'] * len(names)), ','.join(['%s'] * len(codes))
    text = '''(run.output_handling_unit in (''' + units + ''') or run.source_handling_unit in (''' + units + ''')
        or run.name in (select certificate_process_run from `tabCFG Certificate Output`
            where handling_unit in (''' + units + ''') or tag_code in (''' + tags + '''))
        or run.name in (select certificate_process_run from `tabCFG Certificate Input`
            where source_handling_unit in (''' + units + ''') or bound_handling_unit in (''' + units + ''')))'''
    return text, (*names, *names, *names, *codes, *names, *names)


def _page(evidence, section, doctype, fields):
    requested = getattr(evidence, 'requested_section', None)
    if requested is not None:
        return evidence.history_rows if requested == section else []
    names, codes = sorted(evidence.units), sorted(unit.handling_unit_id for unit in evidence.units.values())
    condition, params = _run_condition(names, codes)
    columns = [key for key in ['name', 'owner', *fields] if key in ('name', 'owner') or frappe.get_meta(doctype).has_field(key)]
    select = ','.join('t.`' + key + '`' for key in dict.fromkeys(columns))
    predicate = condition.replace('run.', 't.') if doctype == RUN else (
        't.certificate_process_run in (select run.name from `tabCFG Process Certificate Run` run where ' + condition + ')')
    # Source tables and columns are server constants. Only authenticated root
    # closure values, a bounded page size and server cursor offsets are bound.
    rows = frappe.db.sql('select ' + select + ' from `tab' + doctype + '` t where ' + predicate +
        ' order by t.name asc limit %s offset %s',
        (*params, evidence.page_size + 1, evidence.offsets.get(section, 0)), as_dict=True)
    evidence.more[section] = len(rows) > evidence.page_size
    for row in rows:
        row['doctype'] = doctype
    return rows[:evidence.page_size]


def pages(evidence):
    e, reader = evidence, evidence.reader
    requested = getattr(e, 'requested_section', None)
    fields = ['handling_unit', 'inventory_company', 'certificate_type', 'certificate_set', 'certificate_code_snapshot',
        'certificate_name_snapshot', 'revision_snapshot', 'status', 'certified_qty', 'stock_uom', 'valid_from',
        'valid_until', 'issued_on', 'source_reference_doctype', 'source_reference_name', 'superseded_by', 'work_order', 'job_card', 'posting_stock_entry']
    certificates, sets = [], set()
    for row in e.page_rows('certificates', CERT, fields, {'handling_unit': ['in', list(e.units)]}):
        data = e.project(row, ['name', *fields])
        if not data:
            continue
        company = row.inventory_company
        data['tag'] = e.tag(data.pop('handling_unit', None))
        for field, target in (('certificate_set', 'CFG Process Certificate Set'), ('certificate_type', 'CFG Process Certificate Type'),
            ('work_order', 'Work Order'), ('job_card', 'Job Card'), ('posting_stock_entry', 'Stock Entry'), ('superseded_by', CERT)):
            value = data.pop(field, None)
            if field == 'certificate_set' and value:
                sets.add((value, company))
            data[field] = e.reference(target, value, company)
        source_type, source = data.pop('source_reference_doctype', None), data.pop('source_reference_name', None)
        data['source'] = e.reference(source_type, source, company)
        # A source certificate is an authorized reference, never raw inherited
        # source JSON. Its own Company/document scope is checked on every read.
        certificates.append(data)
    for unit in e.units.values() if requested is None else []:
        if unit.get('process_certificate_set') and reader.field(unit.doctype, unit, unit.inventory_company,
                'process_certificate_set', e.contexts[unit.name]):
            sets.add((unit.process_certificate_set, unit.inventory_company))
    set_rows = []
    for name, company in sorted(sets) if requested is None else []:
        row = reader.doc('CFG Process Certificate Set', name)
        data = e.project(row, ['name', 'set_code', 'set_name', 'active', 'member_codes', 'created_on'], company) if row else None
        if data:
            data['company'] = company
            set_rows.append(data)
    outputs, runs, inputs, reports = [], [], [], []
    for section, dt, columns in (
        ('certificate_outputs', OUTPUT, ['company', 'certificate_process_run', 'handling_unit', 'status', 'good_qty',
            'result_certificate_set', 'printed_expiry', 'posted_on']),
        ('certificate_runs', RUN, ['company', 'status', 'item_code', 'stock_uom', 'selected_qty', 'good_qty', 'reject_qty',
            'started_on', 'completed_on', 'physical_finished_on', 'settlement_state', 'repack_stock_entry', 'printed_expiry']),
        ('certificate_inputs', INPUT, ['company', 'certificate_process_run', 'status', 'source_handling_unit', 'bound_handling_unit',
            'source_declaration', 'source_batch', 'qty', 'released_qty', 'stock_uom', 'bound_stock_entry']),
        ('certificate_reports', PROGRESS, ['company', 'certificate_process_run', 'status', 'sequence', 'good_qty', 'reject_qty',
            'stock_uom', 'recorded_on', 'printed_expiry', 'first_output_serial', 'last_output_serial', 'certificate_data_json'])):
        for row in _page(e, section, dt, columns):
            company = row.company
            run = row if dt == RUN else reader.doc(RUN, row.certificate_process_run)
            if not run or run.company != company or not reader.readable(RUN, run, company, e.context(company)):
                reader.notices.add('Some certificate Run evidence is restricted.')
                continue
            safe = [key for key in columns if key not in ('company', 'certificate_data_json', 'source_handling_unit', 'bound_handling_unit', 'handling_unit')]
            data = e.project(row, ['name', *safe], company)
            if not data:
                continue
            if dt != RUN:
                data['run'] = e.reference(RUN, data.pop('certificate_process_run', None), company)
            if dt == OUTPUT:
                data['tag'] = e.tag(row.handling_unit) if reader.field(dt, row, company, 'handling_unit', e.context(company)) else e.tag(None)
                data['certificate_set'] = e.reference('CFG Process Certificate Set', data.pop('result_certificate_set', None), company)
                data['evidence_level'] = 'Recorded ERP posted output' if data.get('status') == 'ERP Posted' else 'Pending certification; not released stock'
                outputs.append(data)
            elif dt == RUN:
                data['repack_stock_entry'] = e.reference('Stock Entry', data.get('repack_stock_entry'), company)
                runs.append(data)
            elif dt == INPUT:
                field = 'bound_handling_unit' if row.bound_handling_unit else 'source_handling_unit'
                data['source'] = e.tag(row.get(field)) if reader.field(dt, row, company, field, e.context(company)) else e.tag(None)
                for key, target in (('source_declaration', 'CFG Kanban Output Declaration'), ('bound_stock_entry', 'Stock Entry')):
                    data[key] = e.reference(target, data.get(key), company)
                inputs.append(data)
            else:
                if reader.field(dt, row, company, 'certificate_data_json', e.context(company)):
                    from cfg_kanban.services import certificate_data_model as capture
                    schema, saved = unpack(run.get('certificate_data_schema_json')), unpack(row.get('certificate_data_json'))
                    digest = schema.pop('schema_hash', None)
                    try:
                        if (not reader.field(RUN, run, company, 'certificate_data_schema_json', e.context(company))
                                or schema.get('version') != 1 or not digest or capture.signature(schema) != digest
                                or saved.get('schema_hash') != digest):
                            raise ValueError('Unverified capture schema')
                        values = capture.validate(dict(schema, schema_hash=digest), saved.get('values') or {}, partial=True)
                        data['captured_fields'] = {key: scalar(value) for key, value in values.items() if key in CAPTURE_KEYS}
                    except (ValueError, TypeError, KeyError):
                        if saved:
                            reader.notices.add('Some captured certificate fields need controlled evidence review.')
                reports.append(data)
    return certificates, set_rows, runs, outputs, inputs, reports
