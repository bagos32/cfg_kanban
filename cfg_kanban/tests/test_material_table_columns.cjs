/* Execute the column picker with the Production panel's real scanner handlers. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const root = path.resolve(__dirname, '../..');
const helper = fs.readFileSync(path.join(root, 'cfg_kanban/public/js/material_table_columns.js'), 'utf8');
const panel = fs.readFileSync(path.join(root, 'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
const fieldsCode = panel.slice(panel.indexOf('\tfunction material_confirmation_fields('), panel.indexOf('\tfunction production_material_dialog('));
const binder = panel.slice(panel.indexOf('\tfunction bind_confirmation_scanner('), panel.indexOf('\tasync function handle_confirmation_scanner_value('));
const scanner = panel.slice(panel.indexOf('\tasync function handle_confirmation_scanner_value('), panel.indexOf('\tfunction scanner_selection_dialog('));
const command = panel.slice(panel.indexOf('\tfunction material_table_column_command('), panel.indexOf('\tfunction receipt_expiry_command('));
const storage = () => { const data = new Map(); return {data, getItem: k => data.get(k), setItem: (k,v) => data.set(k,v)}; };
const plain = value => JSON.parse(JSON.stringify(value));
function harness() {
    const h = {focus: 0, alerts: [], dialogs: [], received: [], storage: storage()};
    const window = {localStorage: h.storage, setTimeout: fn => fn()};
    vm.runInNewContext(helper, {window});
    h.api = window.cfg_material_columns;
    const state = h.state = {session_token: 'PRIVATE-TOKEN', operator: {employee: 'EMP-A'}};
    const frappe = h.frappe = {session: {user: 'terminal@example.test'}, utils: {escape_html: value => String(value)},
        show_alert: value => h.alerts.push(value), ui: {Dialog: class {
            constructor(options) {
                h.dialogs.push(this); this.options = options; this.values = {}; this.fields = {}; this.visible = false;
                this.$wrapper = {is: () => this.visible};
                for (const df of options.fields) {
                    const input = {value: '', attr() {return this;}, off() {return this;}, on(name,fn) {this.handler = fn; return this;},
                        val(value) {if (arguments.length) {this.value = value; return this;} return this.value;}};
                    const wrapper = {events: {}, html(value) {this.content = value;}, on(name,selector,fn) {this.events[selector] = fn;}};
                    this.fields[df.fieldname] = {$input: input, $wrapper: wrapper, set_focus: () => h.focus++};
                    this.values[df.fieldname] = df.fieldtype === 'Table' ? df.data : df.default;
                }
            }
            get_field(name) {return this.fields[name];}
            get_value(name) {return this.values[name];}
            set_value(name,value) {this.values[name] = value; return Promise.resolve();}
            show() {this.visible = true;}
            hide() {this.visible = false; this.onhide?.();}
            get_primary_btn() {return {trigger: () => this.options.primary_action(this.values)};}
        }}
    };
    const dispatch = new Function('frappe', '__', 'window', 'refresh_material_scanner_guide', scanner + '\nreturn handle_confirmation_scanner_value;')(
        frappe, value => value, window, () => {});
    h.bind = new Function('state', 'window', 'restore_scanner_focus', 'handle_confirmation_scanner_value', binder + '\nreturn bind_confirmation_scanner;')(
        state, window, () => h.focus++, dispatch);
    h.command = new Function('state', '__', 'scanner_command_message', command + '\nreturn material_table_column_command;')(
        state, value => value, message => h.alerts.push(message));
    h.scan = (dialog, value) => dispatch(dialog,value);
    h.base = new Function('__', fieldsCode + '\nreturn material_confirmation_fields;')(value => value)();
    h.rows = [{item_code: 'RAW', qty: 80, source_warehouse: 'Store', stock_uom: 'Kg', available_qty: 1982, __checked: 1}];
    const parent = h.parent = new frappe.ui.Dialog({fields: [{fieldname: 'materials', fieldtype: 'Table', data: h.rows}, {fieldname: 'scanner_command', fieldtype: 'Data'}]});
    h.grid = {df: {fields: h.base, data: h.rows}, resets: 0, reset_grid() {this.resets++;},
        add_custom_button(label,fn,position) {h.button = {label,fn,position};}};
    parent.get_field('materials').grid = h.grid;
    parent.cfg_raw_scanner_handler = value => h.received.push(value);
    parent.show(); h.bind(parent);
    h.mount = () => h.api.mount({dialog: parent, state, frappe, translate: value => value, bindScanner: h.bind, kind: 'manufacture'});
    h.mount(); return h;
}

test('every layout fits the native grid budget and mandatory columns cannot disappear', () => {
    const h = harness();
    const rows = h.api.normalize([{fieldname: 'qty', visible: false}, {fieldname: 'item_code', visible: false}, {fieldname: 'operation', visible: false}]);
    assert.equal(rows.length,6); assert(rows[0].visible && rows[1].visible);
    for (let mask = 0; mask < 64; mask++) {
        const layout = h.api.defaults().reverse().map((r,i) => ({...r, visible: Boolean(mask & 1 << i)}));
        const fields = h.api.fields(h.base,layout).filter(f => f.in_list_view && !f.hidden);
        assert(fields.reduce((n,f) => n+f.columns,0) <= 10);
        assert(fields.some(f => f.fieldname === 'qty')); assert(fields.some(f => f.fieldname === 'item_code'));
    }
});

test('stored layout accepts only known names and booleans, never permissions or data', () => {
    const h = harness();
    const rows = h.api.normalize([{fieldname: 'qty', visible: false, read_only: 0, qty: 999}, {fieldname: 'salary', visible: true}, {fieldname: 'qty', visible: true}]);
    assert.equal(rows.length,6); assert(!rows.some(r => r.fieldname === 'salary'));
    assert.deepEqual(Object.keys(rows[0]),['fieldname','visible']);
    const base = h.base.map(f => ({...f, read_only: 1}));
    const result = h.api.fields(base, rows);
    assert(result.every(f => f.read_only === 1)); assert.equal(result.find(f => f.fieldname === 'qty').reqd,1);
});

test('corrupt storage, unsupported versions and denied storage fall back safely', () => {
    const h = harness(), scope = 'fault';
    h.storage.setItem(scope,'bad JSON'); assert.equal(h.api.read(h.storage,scope).length,6);
    h.storage.setItem(scope,JSON.stringify({version:999,rows:[]})); assert.equal(h.api.read(h.storage,scope).length,6);
    const denied = {getItem() {throw Error('Denied');}, setItem() {throw Error('Denied');}};
    const rows = h.api.defaults(); rows[5].visible = false;
    assert.equal(h.api.save(denied,scope,rows),false); assert.equal(h.api.read(denied,scope)[5].visible,false);
});

test('preferences are separate per ERP login, employee and table type', () => {
    const h = harness(), api = h.api;
    const scopes = [api.key('A','E1','materials'),api.key('A','E2','materials'),api.key('B','E1','materials'),api.key('A','E1','manufacture')];
    assert.equal(new Set(scopes).size,4);
    const rows = api.defaults(); rows[5].visible = false; api.save(h.storage,scopes[0],rows);
    assert.equal(api.read(h.storage,scopes[0])[5].visible,false);
    assert.equal(api.read(h.storage,scopes[1])[5].visible,true);
});

test('touch Show and Move apply columns while retaining entered usage and source', () => {
    const h = harness(); assert.equal(h.button.label,'Table Columns'); assert.equal(h.button.position,'top');
    const editor = h.button.fn();
    const events = editor.get_field('column_choices').$wrapper.events;
    events['[data-column-visible]']({currentTarget: {dataset: {columnVisible: '5'}}});
    events['[data-column-move]']({currentTarget: {dataset: {columnIndex: '5', columnMove: 'up'}}});
    editor.options.primary_action();
    assert.equal(h.grid.docfields[4].fieldname,'operation'); assert.equal(h.grid.docfields[4].in_list_view,0);
    assert.equal(h.grid.df.data,h.rows); assert.equal(h.rows[0].qty,80); assert.equal(h.rows[0].source_warehouse,'Store');
    assert.equal(h.rows[0].__checked,1); assert.equal(h.state.active_command_dialog,h.parent); assert(h.focus>0);
    const saved = [...h.storage.data.values()].join(''); assert(!saved.includes('PRIVATE-TOKEN') && !saved.includes('1982'));
    assert(!saved.includes('Store') && !saved.includes('RAW'));
});

test('scanner opens, selects, hides, reorders and confirms with parent focus restored', async () => {
    const h = harness(); await h.scan(h.parent,'CFG:CMD:MATERIAL_TABLE_COLUMNS');
    const editor = h.state.active_command_dialog; assert.notEqual(editor,h.parent);
    await h.scan(editor,'CFG:SELECT:6'); await h.scan(editor,'CFG:CMD:COLUMN_SHOW_HIDE'); await h.scan(editor,'CFG:CMD:COLUMN_UP');
    await h.scan(editor,'CFG:CMD:CONFIRM');
    assert.equal(h.grid.docfields[4].fieldname,'operation'); assert.equal(h.grid.docfields[4].in_list_view,0);
    assert.equal(h.state.active_command_dialog,h.parent); assert.equal(h.rows[0].qty,80);
    await h.scan(h.parent,'CFG:CMD:RECEIPT_BATCH'); assert.deepEqual(h.received,['CFG:CMD:RECEIPT_BATCH']);
});

test('Cancel keeps layout and quantities, reset applies only after Confirm', async () => {
    const h = harness(), baseline = plain(h.grid.docfields);
    let editor = h.command('open'); await h.scan(editor,'CFG:SELECT:6'); h.command('toggle');
    await h.scan(editor,'CFG:CMD:CANCEL'); assert.deepEqual(plain(h.grid.docfields),baseline); assert.equal(h.storage.data.size,0);
    editor = h.command('open'); await h.scan(editor,'CFG:SELECT:6'); h.command('toggle'); h.command('up');
    await h.scan(editor,'CFG:CMD:CONFIRM'); assert.equal(h.grid.docfields[4].in_list_view,0);
    editor = h.command('open'); h.command('reset'); await h.scan(editor,'CFG:CMD:CANCEL');
    assert.equal(h.grid.docfields[4].fieldname,'operation');
    editor = h.command('open'); h.command('reset'); await h.scan(editor,'CFG:CMD:CONFIRM');
    assert.deepEqual(plain(h.grid.docfields.map(f => f.fieldname)),h.base.map(f => f.fieldname)); assert(h.grid.docfields.every(f => f.in_list_view));
});

test('Item and Actual Qty cannot be hidden through scanner or stored settings', async () => {
    const h = harness(), editor = h.command('open');
    await h.scan(editor,'CFG:SELECT:1'); h.command('toggle'); await h.scan(editor,'CFG:SELECT:2'); h.command('toggle');
    await h.scan(editor,'CFG:CMD:CONFIRM');
    assert(h.grid.docfields.slice(0,2).every(f => f.in_list_view)); assert.equal(h.alerts.length,2);
});

test('operator switching or session expiry prevents stale Apply and focus restoration', () => {
    for (const change of [h => {h.state.operator.employee = 'EMP-B';}, h => {h.state.session_token = 'OTHER';}, h => {h.frappe.session.user = 'OTHER';}]) {
        const h = harness(), baseline = plain(h.grid.docfields), editor = h.command('open');
        change(h); editor.cfg_material_column_action('toggle'); const focused = h.focus; editor.options.primary_action();
        assert.deepEqual(plain(h.grid.docfields),baseline); assert.equal(h.storage.data.size,0); assert.equal(h.focus,focused);
        assert.notEqual(h.state.active_command_dialog,h.parent);
    }
});

test('old or partial assets safely skip the picker when no material grid is present', () => {
    const h = harness(); delete h.parent.fields.materials;
    assert.equal(h.mount(),null);
});

test('column commands have global dispatch, printable labels, hook loading and help', () => {
    const catalog = fs.readFileSync(path.join(root,'cfg_kanban/api/operator.py'),'utf8');
    const help = panel.slice(panel.indexOf('function show_scanner_help('),panel.indexOf('function show_scanner_help(')+24000);
    for (const name of ['MATERIAL_TABLE_COLUMNS','COLUMN_SHOW_HIDE','COLUMN_UP','COLUMN_DOWN','COLUMN_RESET']) {
        assert(panel.includes(name+': () => material_table_column_command('));
        assert(catalog.includes('CFG:CMD:'+name)); assert(help.includes(name));
    }
    assert(fs.readFileSync(path.join(root,'cfg_kanban/hooks.py'),'utf8').includes('/assets/cfg_kanban/js/material_table_columns.js'));
});
