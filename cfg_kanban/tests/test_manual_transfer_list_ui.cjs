/* Exercise the real read-only Logistics list/dialog renderers without a live site. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_logistics/kanban_logistics.js'), 'utf8');

function code(name) {
    const start = source.indexOf(`\tfunction ${name}(`);
    assert.ok(start >= 0, name);
    const rest = source.slice(start + 1), next = rest.search(/\n\t(?:async )?function /);
    return next < 0 ? rest : rest.slice(0, next);
}
function escape(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[char]));
}
function row(name, docstatus = 0, values = {}) {
    return {name, docstatus, erp_status: docstatus === 1 ? 'Submitted' : 'Draft', trace: null,
        trace_status: 'No Manual Trace', company: 'FZD', item_count: 1, total_quantity: 100,
        source_warehouses: ['RAW'], destination_warehouses: ['F02'], ...values};
}
function fixture(rows) {
    let html = '';
    const events = new Map(), opened = [];
    const list = {html(value) {html = value;}, find(selector) {return {
        off() {events.delete(selector); return this;},
        on(event, handler) {events.set(selector, handler); return this;}
    };}};
    const env = {state: {internal_transfers: rows, manifests: [], recent_manifests: [], delivery_sessions: [],
        return_cases: [], open_reconciliations: [], recent_reconciliations: [], can_reconcile: false},
        $list: list, $: item => ({data: key => item[key]}),
        __: (message, values = []) => message.replace(/\{(\d+)\}/g, (_, key) => values[key]),
        frappe: {utils: {escape_html: escape}}, format_number: value => String(value),
        internal_transfer_dialog: name => opened.push(name)};
    vm.createContext(env);
    for (const name of ['internal_transfer_rows', 'internal_transfer_summary', 'render_list']) {
        vm.runInContext(code(name), env);
    }
    return {env, events, opened, html: () => html};
}

test('Draft manual work is separate from collapsed submitted history', () => {
    const f = fixture([row('DRAFT-1'), row('SUBMITTED-1', 1)]);
    f.env.render_list();
    const html = f.html();
    const section = html.slice(html.indexOf('<section class="cfg-internal-transfer-list'), html.indexOf('<section class="cfg-logistics-open-list'));
    const history = section.indexOf('<details');
    assert.ok(section.slice(0, history).includes('DRAFT-1'));
    assert.ok(!section.slice(0, history).includes('SUBMITTED-1'));
    assert.ok(section.slice(history).includes('SUBMITTED-1'));
    assert.match(section.slice(history), /Recently Submitted Manual Transfers/);
    assert.doesNotMatch(section.slice(history), /<details[^>]*\bopen\b/);
    assert.doesNotMatch(section, /Not Started/);
    assert.match(section, /ERP posting and manual tag tracing are separate/);
});

test('no-trace status never implies that a submitted ERP transfer has not started', () => {
    const f = fixture([]);
    const html = f.env.internal_transfer_rows([row('ERP-DONE', 1)]);
    assert.match(html, /Submitted/);
    assert.match(html, /No manual tag trace/);
    assert.doesNotMatch(html, /Not Started/);
    assert.match(f.env.internal_transfer_rows([row('TRACED', 1, {trace:'MTR-1', trace_status:'Confirmed'})]), /Tag Trace: Confirmed/);
});

test('history and Draft rows retain their original transfer-dialog click routing', () => {
    const f = fixture([row('DRAFT'), row('DONE', 1)]);
    f.env.render_list();
    const handler = f.events.get('.internal-transfer-row');
    handler.call({name: 'DRAFT'});
    handler.call({name: 'DONE'});
    assert.deepEqual(f.opened, ['DRAFT', 'DONE']);
});

test('submitted transfer dialog is clearly read-only, including the old API no-trace value', () => {
    const f = fixture([]);
    const html = f.env.internal_transfer_summary({stock_entry:'POSTED', company:'FZD', purpose:'Material Transfer',
        docstatus:1, trace:null, trace_status:'Not Started', rows:[]});
    assert.match(html, /ERP Status: Submitted/);
    assert.match(html, /No manual tag trace/);
    assert.match(html, /already submitted; this view is read-only/);
    assert.doesNotMatch(html, /Not Started|Submit the ERPNext Stock Entry/);
    const draft = f.env.internal_transfer_summary({stock_entry:'DRAFT', company:'FZD', purpose:'Material Transfer',
        docstatus:0, trace:'MTR-1', trace_status:'Draft', rows:[]});
    assert.match(draft, /ERP Status: Draft/);
    assert.match(draft, /Submit the ERPNext Stock Entry/);
    const cancelled = f.env.internal_transfer_summary({stock_entry:'CANCELLED', company:'FZD', purpose:'Material Transfer',
        docstatus:2, trace:'MTR-1', trace_status:'Reversed', rows:[]});
    assert.match(cancelled, /ERP Status: Cancelled/);
    assert.doesNotMatch(cancelled, /Submit the ERPNext Stock Entry/);
});

test('entry, warehouse and trace values stay escaped in list and dialog output', () => {
    const f = fixture([]);
    const html = f.env.internal_transfer_rows([row('<img src=x>', 1, {trace:'MTR', trace_status:'<script>', source_warehouses:['<raw>']})]);
    assert.doesNotMatch(html, /<img|<script>|<raw>/);
    assert.match(html, /&lt;img/);
    assert.match(html, /&lt;raw&gt;/);
    assert.match(html, /&lt;script&gt;/);
});
