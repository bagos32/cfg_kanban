"""Fixed escaped genealogy report. No arbitrary templates, media or ERP documents."""
from html import escape


def text(value):
    if value is None:
        return 'Unavailable'
    return escape(str(value), quote=True)


def cell(value):
    if isinstance(value, dict):
        if value.get('restricted'):
            return text(value.get('label') or value.get('visible_code') or 'Restricted Company segment')
        if value.get('doctype'):
            return text(value.get('doctype')) + ': ' + text(value.get('name')) + (' (reference only)' if value.get('reference_only') else '')
        if value.get('visible_code'):
            return text(value['visible_code'])
        return '<br>'.join(text(key) + ': ' + cell(item) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return '<br>'.join(cell(item) for item in value) or '—'
    return text(value)


TABLES = (
    ('upstream', 'Upstream Materials', (('visible_code', 'Tag'), ('item_code', 'Item'), ('batch_no', 'Batch'), ('level', 'Generation'))),
    ('downstream', 'Downstream Products', (('visible_code', 'Tag'), ('item_code', 'Item'), ('batch_no', 'Batch'), ('level', 'Generation'))),
    ('related', 'Related Recorded Materials', (('visible_code', 'Tag'), ('item_code', 'Item'), ('batch_no', 'Batch'))),
    ('relationships', 'Lineage Relationships', (('source_code', 'From'), ('relation_type', 'Relationship'), ('target_code', 'To'),
        ('status', 'Status'), ('input_qty', 'Input Qty'), ('input_uom', 'Input UOM'), ('output_qty', 'Output Qty'),
        ('output_uom', 'Output UOM'), ('allocation_scope', 'Quantity scope'), ('reference', 'Reference'))),
    ('production_records', 'Manufacture, Repack and Material Trace', (('name', 'Trace'), ('status', 'Trace Status'), ('purpose', 'Purpose'),
        ('stock_entry', 'ERP Reference'), ('erp', 'Current permitted ERP facts'), ('work_order', 'Work Order'), ('job_card', 'Job Card'))),
    ('executions', 'Exact Operation / Job Card Links', (('name', 'Execution'), ('operation', 'Operation'), ('status', 'Status'),
        ('job_card', 'Job Card'), ('processed_qty', 'Processed'), ('good_qty', 'Good'))),
    ('material_runs', 'Reported Material Run Evidence', (('name', 'Draw'), ('tag', 'Source Tag'), ('status', 'Status'), ('used_qty', 'Used'),
        ('remaining_qty', 'Unused'), ('stock_uom', 'UOM'), ('work_order', 'WO'), ('job_card', 'Job Card'),
        ('material_run', 'Material Run'), ('material_trace', 'Settlement Trace'))),
    ('untagged_materials', 'ERP Rows Without Exact Stock Tags', (('item_code', 'Item'), ('batch_no', 'Batch'), ('direction', 'Direction'),
        ('qty', 'Qty'), ('stock_uom', 'UOM'), ('status', 'Trace Status'), ('evidence_level', 'Evidence'))),
    ('certificate_sets', 'Certificate Set History', (('name', 'Set'), ('set_name', 'Name'), ('member_codes', 'Members'), ('active', 'Active'), ('created_on', 'Created'))),
    ('certificates', 'Issued Certificate History', (('name', 'Certificate'), ('tag', 'Tag'), ('certificate_name_snapshot', 'Name'),
        ('certificate_code_snapshot', 'Code'), ('revision_snapshot', 'Revision'), ('status', 'Status'), ('issued_on', 'Issued'),
        ('valid_from', 'Valid From'), ('valid_until', 'Valid Until'), ('certified_qty', 'Qty'), ('stock_uom', 'UOM'),
        ('certificate_set', 'Set'), ('source', 'Provenance'), ('superseded_by', 'Superseded By'))),
    ('certificate_runs', 'Certification Runs / ERP Settlement', (('name', 'Run'), ('status', 'Status'), ('selected_qty', 'Selected'),
        ('good_qty', 'Good'), ('stock_uom', 'UOM'), ('physical_finished_on', 'Physical Finish'), ('settlement_state', 'Settlement'), ('repack_stock_entry', 'Exact Repack'))),
    ('certificate_inputs', 'Exact Certification Input Claims', (('name', 'Input'), ('run', 'Run'), ('source', 'Source'), ('status', 'Status'),
        ('qty', 'Claimed'), ('released_qty', 'Released'), ('stock_uom', 'UOM'), ('source_declaration', 'Declaration'), ('bound_stock_entry', 'Source ERP Receipt'))),
    ('certificate_outputs', 'Certification Output Increments', (('name', 'Output'), ('tag', 'Tag'), ('run', 'Run'), ('status', 'Status'),
        ('good_qty', 'Good'), ('printed_expiry', 'Printed Expiry'), ('certificate_set', 'Result Set'), ('evidence_level', 'Stock State'))),
    ('certificate_reports', 'Printing / Expiry Report Provenance', (('name', 'Report'), ('run', 'Run'), ('sequence', 'Sequence'), ('status', 'Status'),
        ('good_qty', 'Good'), ('stock_uom', 'UOM'), ('printed_expiry', 'Printed Expiry'), ('first_output_serial', 'First Printed Boundary'),
        ('last_output_serial', 'Last Printed Boundary'), ('captured_fields', 'Approved Captured Values'), ('recorded_on', 'Recorded'))),
    ('container_history', 'Reusable Container Episodes', (('container', 'Container'), ('content', 'Content'), ('state', 'State'), ('qty', 'Qty'),
        ('stock_uom', 'UOM'), ('loaded_on', 'Loaded'), ('unloaded_on', 'Unloaded'))),
    ('serial_history', 'Exact ERP Serial Membership', (('tag', 'Tag'), ('serial_no', 'Serial'), ('state', 'State'), ('assigned_on', 'Assigned'),
        ('released_on', 'Released'), ('assignment', 'Assignment Reference'), ('release', 'Release Reference'))),
    ('manifests', 'Movement Manifest History', (('name', 'Manifest'), ('state', 'State'), ('source_company', 'Source Company'),
        ('source_warehouse', 'Source Warehouse'), ('destination_company', 'Destination Company'), ('destination_warehouse', 'Destination Warehouse'),
        ('dispatch_delivery_note', 'Dispatch Document'), ('receipt_purchase_receipt', 'Receipt Document'))),
    ('delivery_allocations', 'Customer Delivery Allocation History', (('name', 'Allocation'), ('tag', 'Tag'), ('session', 'Session'),
        ('state', 'State'), ('allocated_qty', 'Allocated'), ('delivered_qty', 'Delivered'), ('stock_uom', 'UOM'), ('delivery_note', 'Delivery Note'))),
    ('timeline', 'Quantity and Movement History', (('posting_datetime', 'When'), ('event_type', 'Event'), ('source_tag', 'From Tag'),
        ('destination_tag', 'To Tag'), ('stock_qty', 'Movement Qty'), ('stock_uom', 'UOM'), ('source_warehouse', 'From'),
        ('destination_warehouse', 'To'), ('reference', 'Reference'))),
)


def table(key, title, columns, rows):
    headings = ''.join('<th>' + text(label) + '</th>' for _, label in columns)
    body = []
    for row in rows:
        if row.get('restricted'):
            body.append('<tr><td colspan="' + str(len(columns)) + '">Restricted Company or source evidence</td></tr>')
        else:
            body.append('<tr>' + ''.join('<td>' + cell(row.get(field)) + '</td>' for field, _ in columns) + '</tr>')
    return '<section data-genealogy-section="' + key + '"><h2>' + text(title) + '</h2><table><thead><tr>' + headings + \
        '</tr></thead><tbody>' + (''.join(body) or '<tr><td colspan="' + str(len(columns)) + '">No authorized evidence on this page</td></tr>') + '</tbody></table></section>'


def render(data):
    unit = data.get('focus') or {}
    facts = (('Tag', unit.get('visible_code')), ('Item', unit.get('item_code')), ('Batch', unit.get('batch_no') or 'No Batch'),
        ('Company', unit.get('inventory_company')), ('Warehouse', unit.get('current_warehouse')),
        ('Current Qty', unit.get('current_qty')), ('Available Qty', unit.get('available_qty')), ('UOM', unit.get('stock_uom')),
        ('Packed On', unit.get('packed_on')), ('Tag Expiry', unit.get('expiry_date')), ('ERP Origin', unit.get('origin')), ('Generated', data.get('generated_on')),
        ('Access', data.get('permission_mode')), ('Scope', data.get('print_scope')))
    summary = '<table>' + ''.join('<tr><th>' + text(label) + '</th><td>' + cell(value) + '</td></tr>' for label, value in facts) + '</table>'
    notices = ''.join('<p class="notice">' + text(message) + '</p>' for message in data.get('notices') or [])
    inherited = table('inherited_fields', 'Inherited Product Attributes / Expiry',
        (('label', 'Field'), ('value', 'Shared Value'), ('reports', 'Per-report Values'), ('provenance', 'Scope')), unit.get('inherited_fields') or [])
    tables = ''.join(table(key, title, columns, data.get(key) or []) for key, title, columns in TABLES)
    return ('''<!doctype html><html><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">
        <meta http-equiv="Cache-Control" content="no-store"><title>Material Genealogy Trace Report</title>
        <style>@page{size:A4 landscape;margin:12mm}body{font:11px Arial,sans-serif;color:#172b4d}h1{font-size:22px}h2{font-size:15px}
        table{border-collapse:collapse;width:100%;margin:8px 0 16px}th,td{border:1px solid #ccd4dd;padding:5px;text-align:left;vertical-align:top;overflow-wrap:anywhere}
        th{background:#eef3f8}thead{display:table-header-group}tr{break-inside:avoid}.notice{padding:8px;background:#fff3cd}</style></head><body>
        <h1>MATERIAL GENEALOGY TRACE REPORT</h1><p>Exact Handling Unit and separately labelled recorded evidence. Read-only.</p>''' + \
        notices + summary + inherited + tables + '<p>ERPNext remains the stock system of record. Restricted segments are not fully disclosed. '
        'Reported use, pending claims, printed boundaries and submitted ERP stock are distinct evidence.</p></body></html>')


def render_overview(data):
    """Current page only; printing an overview never requests a lifetime graph."""
    unit = data.get('focus') or {}
    contents = data.get('current_contents') or {}
    recent = data.get('recent_activity') or {}
    pending = data.get('pending_output') or {}
    facts = [('Physical identity', unit.get('visible_code')), ('Company', unit.get('inventory_company')),
        ('Warehouse', unit.get('current_warehouse')), ('Role', unit.get('reusable_container_role') or unit.get('tag_kind')),
        ('Generated', data.get('generated_on')), ('Scope', data.get('print_scope'))]
    summary = '<table>' + ''.join('<tr><th>' + text(label) + '</th><td>' + cell(value) + '</td></tr>' for label, value in facts) + '</table>'
    columns = (('visible_code', 'Stock identity'), ('item_code', 'Item'), ('batch_no', 'Batch'),
        ('current_qty', 'Live qty'), ('reserved_qty', 'Tag reserved'), ('available_qty', 'Tag available'),
        ('stock_uom', 'UOM'), ('expiry_date', 'Expiry'), ('certificate_set', 'Certificate Set'),
        ('origin', 'ERP origin'), ('pending_certification', 'Pending certification hold'))
    rows = table('current_contents', 'Live current contents (visible page)', columns, contents.get('items') or [])
    rows += table('pending_output', 'Pending ERP output (excluded from posted quantities)',
        (('name', 'Declaration'), ('item_code', 'Item'), ('qty', 'Declared qty'), ('stock_uom', 'UOM'),
         ('status', 'Status'), ('work_order', 'Work Order')), pending.get('items') or [])
    definition = next(value for value in TABLES if value[0] == 'timeline')
    rows += table('recent_activity', 'Five latest authorized quantity / movement activities',
                  definition[2], recent.get('items') or [])
    partial = any(section.get('incomplete') or section.get('has_more') for section in (contents, recent, pending))
    notices = list(data.get('notices') or [])
    if partial:
        notices.append('This is a bounded selection. More or restricted evidence may exist; no complete-history claim is made.')
    return ('<!doctype html><html><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
        '<title>Genealogy Current Overview</title><style>@page{size:A4 landscape;margin:12mm}'
        'body{font:11px Arial;color:#172b4d}table{width:100%;border-collapse:collapse;margin:10px 0}'
        'td,th{border:1px solid #ccd4dd;padding:5px;vertical-align:top;overflow-wrap:anywhere}'
        'thead{display:table-header-group}tr{break-inside:avoid}</style></head><body>'
        '<h1>Material Genealogy — Current Overview</h1><p>Read-only current facts, not a lifetime report.</p>' +
        ''.join('<p>' + text(value) + '</p>' for value in notices) + summary + rows +
        '<p>ERPNext remains the stock authority. Pending declarations and certification holds do not release stock.</p></body></html>')


def render_history(data):
    facts = [('Root', data.get('root')), ('Selected fill', data.get('episode') or 'Current identity'),
        ('Section', data.get('title')), ('Page', (data.get('pagination') or {}).get('page')),
        ('Filters', data.get('filters')), ('Generated', data.get('generated_on')), ('Scope', data.get('print_scope'))]
    summary = '<table>' + ''.join('<tr><th>' + text(label) + '</th><td>' + cell(value) + '</td></tr>' for label, value in facts) + '</table>'
    body = table('history', data.get('title'), data.get('columns') or [], data.get('rows') or [])
    return ('<!doctype html><html><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
        '<title>Genealogy History Page</title><style>@page{size:A4 landscape;margin:12mm}body{font:11px Arial}'
        'table{width:100%;border-collapse:collapse;margin:10px 0}td,th{border:1px solid #bbb;padding:5px;vertical-align:top}'
        'thead{display:table-header-group}</style></head><body><h1>Genealogy History Page</h1>' + summary + body +
        '<p>Bounded authorized selection, not a complete lifetime report. Further pages or restricted evidence may exist.</p></body></html>')
