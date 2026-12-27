/* Actual Start dialog, existing scanner handler and barcode controller; offline browser adapters. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {attach} = require('../public/js/certificate_item_barcode.js');
const source = fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
const picker = source.slice(source.indexOf('\tfunction open_certificate_process_start()'), source.indexOf('\tfunction open_certificate_process_completion()'));
const scanner = source.slice(source.indexOf('\tasync function handle_certificate_dialog_scan('), source.indexOf('\n\tasync function submit_certificate_process()'));
const BAR = '0001234567890';
const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

function fixture({shared = true, required = true} = {}) {
    const h = {calls:[], messages:[], focus:0, dialogs:[], pending:[], scans:new Map(), proofs:new Map(),
        lots:{TAG1:'LOT-1', TAG2:'LOT-2', BIN1:'FILL-1'}, available:{}, started:0, token:0, hold:null, failStart:false, popups:0, reloads:0};
    const state = h.state = {session_token:'SESSION', operator:{employee:'EMP'}, context:{card:{qr_code:'CARD'},
        certificate_process:{run:{name:'RUN', status:'Ready', unified_inputs:Number(shared), kanban_cycle:'CYCLE', planned_qty:100, stock_uom:'Nos'},
            item_barcode_gate:{required, expected_item:'ITEM', item_name:'Bags <safe>', brand:'Brand A', variant:'Pouch A'}}}};
    class Dialog {
        constructor(config) {
            this.config = config; this.values = {}; this.fields_dict = {}; this.visible = true;
            for (const field of config.fields) {
                this.values[field.fieldname] = field.default;
                const node = {$wrapper:{html(value) {node.html = value; return this;}, find() {return {on() {}};}},
                    $input:{val() {}}, get_value:() => this.values[field.fieldname]};
                this.fields_dict[field.fieldname] = node;
            }
            this.$wrapper = {is:() => this.visible}; h.dialogs.push(this);
        }
        async set_value(name, value) {this.values[name] = value;}
        get_value(name) {return this.values[name];}
        get_field(name) {return this.fields_dict[name];}
        hide() {this.visible = false; if (state.active_certificate_dialog?.dialog === this) state.active_certificate_dialog = null; h.focus++;}
        get_primary_btn() {return {trigger:() => {const task = this.config.primary_action({...this.values}); h.pending.push(task); return task;}};}
    }
    const frappe = {ui:{Dialog}, utils:{get_random:() => `KEY-${++h.token}`, escape_html:escape},
        msgprint:value => {h.popups++; h.messages.push(value);}, show_alert:opts => h.messages.push(opts.message),
        call:async call => {
            h.calls.push(structuredClone(call));
            const args = call.args;
            if (call.method.endsWith('.scan_item_barcode')) {
                if (h.hold) await h.hold;
                if (h.rawFailure) throw h.rawFailure;
                if (![BAR, '0001234567891'].includes(args.barcode)) throw new Error('Unknown or wrong-brand printed Item Barcode');
                const scan_event = 'SCAN-' + h.scans.size;
                h.scans.set(scan_event, {barcode:args.barcode});
                return {message:{scan_event, barcode:args.barcode, matched_item:'ITEM'}};
            }
            if (/\.preview_certificate_(input|source)$/.test(call.method)) {
                if (h.hold) await h.hold;
                if (state.context.certificate_process.run.status !== 'Ready') throw new Error('Run is no longer ready for source preview');
                const identity = h.lots[args.scan_value];
                if (!identity) throw new Error('Wrong physical source Item');
                if (!(args.qty > 0) || args.qty > (h.available[args.scan_value] ?? 100)) throw new Error('Quantity exceeds available stock');
                let proof = args.barcode_verification && h.proofs.get(args.barcode_verification);
                if (required) {
                    if (args.barcode_verification && proof?.identity !== identity) {
                        throw Object.assign(new Error('Source lot or container contents changed; scan again'), {responseJSON:{exc_type:'CertificateItemBarcodeError'}});
                    }
                    if (!proof) {
                        const scan = h.scans.get(args.barcode_scan_event);
                        if (!scan || (scan.identity && scan.identity !== identity)) throw new Error('Scan printed barcode for each source lot');
                        scan.identity = identity;
                        const name = 'PROOF-' + h.proofs.size;
                        proof = {identity, barcode:scan.barcode, name}; h.proofs.set(name, proof);
                    }
                }
                return {message:{scan_value:args.scan_value, source_identity:identity, source_code:args.scan_value,
                    source_kind:'ERP Stock', qty:args.qty, stock_uom:'Nos',
                    ...(proof ? {item_barcode:proof.barcode, barcode_verification:proof.name} : {})}};
            }
            if (call.method.endsWith('.start_certificate_process')) {
                if (h.startFailure) {const failure = h.startFailure; h.startFailure = null; throw failure;}
                if (h.failStart) {
                    h.failStart = false;
                    if (h.commitBeforeLostAck) {h.started++; state.context.certificate_process.run.status = 'In Progress'; h.committed = true;}
                    throw new Error('Acknowledgement lost');
                }
                if (h.switchDuringStart) state.session_token = 'OTHER';
                if (!h.committed) h.started++;
                return {message:{run:{status:'In Progress'}}};
            }
            throw new Error('Unexpected method ' + call.method);
        }};
    const activate = (dialog, mode) => {state.active_certificate_dialog = {dialog, mode, target:'source_tag'};};
    const api = new Function('state', 'frappe', '__', 'activate_certificate_dialog', 'rearm_certificate_scanner',
        'open_camera_scanner', 'load_card', 'scanner_command_message', picker + '\n' + scanner +
        '\nreturn {open:open_certificate_process_start,scan:handle_certificate_dialog_scan,remove:remove_certificate_input};')(
        state, frappe, (value, args = []) => value.replace(/\{(\d+)\}/g, (_, i) => args[i]), activate, () => h.focus++,
        fn => {h.camera = fn;}, async () => {h.reloads++;}, value => h.messages.push(value));
    api.open(); h.dialog = h.dialogs[0]; h.api = api; h.frappe = frappe;
    h.scan = async value => {await api.scan(h.dialog, value); await Promise.all(h.pending.splice(0));};
    h.confirm = () => h.dialog.config.primary_action({...h.dialog.values});
    h.rows = () => shared ? h.dialog.cfg_certificate_sources : [h.dialog.cfg_item_barcode.single].filter(Boolean);
    h.verify = async (tag = 'TAG1', qty = 10) => {await h.scan(BAR); await h.scan('CFG:QTY:MATERIAL:' + qty); await h.scan(tag);};
    h.barcodeCalls = () => h.calls.filter(call => call.method.endsWith('.scan_item_barcode'));
    return h;
}

test('enabled legacy and unified dialogs use existing Start/Confirm with printed barcode, source and quantity', async () => {
    for (const shared of [false, true]) {
        const h = fixture({shared});
        await h.verify('TAG1', 7); await h.scan('CFG:CMD:CONFIRM');
        assert.equal(h.started, 1); assert.ok(h.focus > 0);
        const start = h.calls.find(call => call.method.endsWith('.start_certificate_process'));
        assert.equal(start.args.qty, 7);
        const proof = shared ? JSON.parse(start.args.sources)[0].barcode_verification : start.args.barcode_verification;
        assert.ok(proof); assert.equal(h.proofs.get(proof).barcode, BAR);
        assert.equal(h.dialog.config.fields.find(field => field.fieldname === 'item_barcode_status').fieldtype, 'HTML');
        assert.ok(!h.dialog.config.fields.some(field => /barcode/i.test(field.fieldname) && field.fieldtype !== 'HTML'));
        assert.ok(!h.dialog.config.fields.some(field => /mark.*verified|item_picker/.test(field.fieldname)));
        assert.equal(h.dialog.config.fields.find(field => field.fieldname === 'source_tag').reqd, false);
    }
});

test('Stock Tag alone and missing evidence cannot start; mismatch recovers through the same scanner', async () => {
    const h = fixture();
    await h.scan('TAG1'); await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started, 0); assert.equal(h.rows().length, 0);
    assert.ok(h.messages.some(message => /wrong-brand/.test(message)));
    await h.verify(); await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started, 1);
    assert.equal(h.popups, 0);
});

test('non-command CFG-prefixed physical source identities stay in the barcode/source flow', async () => {
    for (const shared of [false, true]) {
        const h = fixture({shared}); h.lots['CFG:BIN:001'] = 'PREFIXED-LOT';
        await h.verify('CFG:BIN:001', 10); await h.scan('CFG:CMD:CONFIRM');
        assert.equal(h.started, 1); assert.equal(h.rows()[0].scan_value, 'CFG:BIN:001');
    }
});

test('each new lot needs another printed barcode; accepted rows stay visible after rejection', async () => {
    const h = fixture(); await h.verify();
    await h.scan('TAG2'); assert.equal(h.rows().length, 1);
    await h.scan(BAR); await h.scan('TAG2');
    assert.equal(h.rows().length, 2); assert.equal(h.barcodeCalls().length, 3);
    assert.match(h.dialog.fields_dict.selected_inputs.html, /Item Barcode Verified/);
    assert.match(h.dialog.fields_dict.item_barcode_status.html, /Expected Item.*ITEM/);
    assert.match(h.dialog.fields_dict.item_barcode_status.html, /Brand A/);
    assert.doesNotMatch(h.dialog.fields_dict.item_barcode_status.html, /<safe>/);
});

test('one selected but unverified lot prevents the whole Start', async () => {
    const h = fixture(); await h.verify();
    h.dialog.cfg_certificate_sources.push({scan_value:'TAG2', source_identity:'LOT-2', source_code:'TAG2', qty:10});
    await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started, 0); assert.match(h.messages.join(' '), /waiting for its printed Item Barcode/);
});

test('numbered quantity edits and legacy quantity edits reuse the same lot verification', async () => {
    for (const shared of [false, true]) {
        const h = fixture({shared}); await h.verify();
        if (shared) await h.scan('CFG:SELECT:1');
        await h.scan('CFG:QTY:MATERIAL:+5');
        assert.equal(h.rows()[0].qty, 15); assert.equal(h.barcodeCalls().length, 1);
        await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started, 1);
        assert.equal(h.calls.find(call => call.method.endsWith('.start_certificate_process')).args.qty, 15);
    }
});

test('invalid quantity does not erase a valid printed-barcode proof', async () => {
    const h = fixture(); await h.verify(); const proof = h.rows()[0].barcode_verification;
    await h.scan('CFG:SELECT:1'); await h.scan('CFG:QTY:MATERIAL:200');
    assert.equal(h.rows()[0].barcode_verification, proof);
    await h.scan('CFG:QTY:MATERIAL:20'); await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started, 1); assert.equal(h.barcodeCalls().length, 1);
});

test('barcode then source then quantity uses the latest checked lot, including scanner-only correction of a short source', async () => {
    for (const shared of [false, true]) {
        const h = fixture({shared});
        await h.scan(BAR); await h.scan('TAG1'); await h.scan('CFG:QTY:MATERIAL:5');
        assert.equal(h.rows()[0].qty, 5); assert.equal(h.barcodeCalls().length, 1);
        await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started, 1);
        const short = fixture({shared}); short.available.TAG1 = 10;
        await short.scan(BAR); await short.scan('TAG1'); assert.equal(short.rows().length, 0);
        await short.scan('CFG:QTY:MATERIAL:5'); assert.equal(short.rows()[0].qty, 5);
        await short.scan('CFG:CMD:CONFIRM'); assert.equal(short.started, 1); assert.equal(short.barcodeCalls().length, 1);
    }
});

test('Add Input exits quantity editing so the next scanned lot is appended without replacing the earlier source', async () => {
    const h = fixture(); await h.verify();
    await h.scan('CFG:SELECT:1'); await h.scan('CFG:QTY:MATERIAL:+1'); await h.scan('CFG:QTY:MATERIAL:+1');
    assert.equal(h.rows()[0].qty, 12);
    await h.scan('CFG:CMD:ADD_CERTIFICATE_INPUT');
    await h.scan(BAR); await h.scan('TAG2');
    assert.equal(h.rows().length, 2); assert.equal(h.rows()[0].source_code, 'TAG1');
    assert.equal(h.rows()[0].qty, 12); assert.equal(h.rows()[1].source_code, 'TAG2');
    assert.match(h.dialog.fields_dict.item_barcode_status.html, /Next: Confirm to start/);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started, 1);
});

test('changed bin contents invalidate the affected row, then re-arm and new scans repair the selection', async () => {
    const h = fixture(); await h.verify('BIN1');
    h.lots.BIN1 = 'FILL-2'; await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started, 0); assert.equal(h.rows()[0].barcode_verification, null);
    assert.match(h.dialog.fields_dict.selected_inputs.html, /Waiting for Item Barcode/);
    await h.scan('CFG:SELECT:1'); await h.scan('CFG:CMD:CERTIFICATE_ITEM_BARCODE');
    await h.scan(BAR); await h.scan('BIN1'); await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started, 1); assert.equal(h.rows()[0].source_identity, 'FILL-2');
});

test('Cancel during a source check closes safely and cannot submit or update another work context', async () => {
    const h = fixture(); await h.scan(BAR);
    let release; h.hold = new Promise(resolve => {release = resolve;});
    const pending = h.scan('TAG1');
    for (let count = 0; count < 10 && !h.dialog.cfg_input_busy; count++) await Promise.resolve();
    await h.scan('CFG:CMD:CANCEL'); release(); await pending;
    assert.equal(h.dialog.visible, false); assert.equal(h.started, 0); assert.equal(h.rows().length, 0);
});

test('operator/session switch during validation cannot carry barcode evidence into the new session', async () => {
    const h = fixture(); let release;
    h.hold = new Promise(resolve => {release = resolve;});
    const pending = h.scan(BAR); h.state.session_token = 'OTHER'; release(); await pending;
    assert.equal(h.rows().length, 0); assert.equal(h.started, 0);
});

test('the final Start send and response keep their original operator context', async () => {
    const before = fixture(); await before.verify();
    before.dialog.cfg_item_barcode.prepare = async () => {before.state.session_token = 'OTHER'; return true;};
    await before.confirm(); assert.equal(before.started, 0);
    const during = fixture(); await during.verify(); during.switchDuringStart = true;
    await during.confirm(); assert.equal(during.started, 1); assert.equal(during.reloads, 0);
    assert.equal(during.dialog.visible, false);
    assert.equal(during.calls.find(call => call.method.endsWith('.start_certificate_process')).args.operator_session_token, 'SESSION');
});

test('Confirm waits for validation and a lost Start acknowledgement retries the same evidence/token', async () => {
    for (const shared of [false, true]) for (const committed of [false, true]) {
        const h = fixture({shared}); await h.verify(); h.failStart = true; h.commitBeforeLostAck = committed;
        await h.confirm();
        const previews = h.calls.filter(call => /\.preview_certificate_(input|source)$/.test(call.method)).length;
        await h.scan('CFG:QTY:MATERIAL:+1'); await h.scan('CFG:CMD:REMOVE_CERTIFICATE_INPUT');
        await h.scan('CFG:CMD:CERTIFICATE_ITEM_BARCODE'); await h.scan(BAR);
        assert.equal(h.rows().length, 1); assert.equal(h.rows()[0].qty, 10);
        await h.confirm();
        const calls = h.calls.filter(call => call.method.endsWith('.start_certificate_process'));
        assert.equal(calls.length, 2); assert.deepEqual(calls[0].args, calls[1].args);
        assert.equal(h.calls.filter(call => /\.preview_certificate_(input|source)$/.test(call.method)).length, previews);
        assert.equal(h.started, 1); assert.equal(h.barcodeCalls().length, 1);
    }
});

test('a confirmed server rejection unlocks quantity correction and revalidates before another Start', async () => {
    const h = fixture(); await h.verify();
    h.startFailure = {responseJSON:{exc_type:'ValidationError', exception:'Stock changed; correct quantity'}};
    await h.confirm(); assert.equal(h.dialog.cfg_start_request, null);
    await h.scan('CFG:QTY:MATERIAL:5'); await h.confirm();
    assert.equal(h.started, 1); assert.equal(h.rows()[0].qty, 5);
    const calls = h.calls.filter(call => call.method.endsWith('.start_certificate_process'));
    assert.equal(calls[0].args.qty, 10); assert.equal(calls[1].args.qty, 5);
});

test('double Confirm cannot start while the first selection validation is in flight', async () => {
    const h = fixture(); await h.verify(); let release;
    h.hold = new Promise(resolve => {release = resolve;});
    const first = h.confirm();
    for (let index = 0; index < 10 && !h.dialog.cfg_input_busy; index++) await Promise.resolve();
    await h.confirm(); assert.equal(h.started, 0);
    release(); await first; assert.equal(h.started, 1);
});

test('existing numbered pagination and removal remain available with barcode verification', async () => {
    const h = fixture();
    for (let index = 0; index < 11; index++) {const tag = 'EXTRA-' + index; h.lots[tag] = tag; await h.verify(tag, 1);}
    assert.equal(h.rows().length, 11); assert.equal(h.dialog.cfg_certificate_source_page, 1);
    await h.scan('CFG:SELECT:1'); await h.scan('CFG:CMD:REMOVE_CERTIFICATE_INPUT');
    assert.equal(h.rows().length, 10); assert.equal(h.dialog.cfg_certificate_source_page, 0);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started, 1);
});

test('setting off retains the existing source-tag-only workflow without attaching the new controller', async () => {
    const h = fixture({required:false}); await h.scan('CFG:QTY:MATERIAL:10'); await h.scan('TAG1');
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started, 1); assert.equal(h.barcodeCalls().length, 0);
    assert.equal(h.dialog.cfg_item_barcode, undefined);
});

test('new re-arm command is globally dispatched, printable and documented in Scanner Help', () => {
    const catalog = fs.readFileSync(path.join(__dirname, '../api/operator.py'), 'utf8');
    assert.match(source, /CERTIFICATE_ITEM_BARCODE: \(\) =>/);
    assert.match(catalog, /CFG:CMD:CERTIFICATE_ITEM_BARCODE/);
    assert.match(source, /CFG:CMD:CERTIFICATE_ITEM_BARCODE re-arms/);
    assert.ok(attach);
});

test('Frappe validation messages remain inline and silent requests do not steal scanner focus', async () => {
    const h = fixture();
    h.rawFailure = {responseJSON:{exc_type:'ValidationError', _server_messages:JSON.stringify([
        JSON.stringify({message:'Wrong brand <unsafe>. Scan the approved pouch.'})])}};
    await h.scan('BAD');
    assert.equal(h.popups, 0);
    assert.match(h.dialog.fields_dict.item_barcode_status.html, /Wrong brand &lt;unsafe&gt;/);
    assert.doesNotMatch(h.dialog.fields_dict.item_barcode_status.html, /<unsafe>/);
    assert.ok(h.calls.every(call => call.silent));
    assert.ok(h.focus > 0);
    h.rawFailure = null; await h.verify(); await h.scan('CFG:CMD:CONFIRM');
    assert.ok(h.calls.every(call => call.silent)); assert.equal(h.started, 1);
});

test('the real scanner input binds Enter and Tab, Confirm and safe Cancel', async () => {
    const h = fixture(), events = new Map();
    const input = {off() {return this;}, on(event, handler) {events.set(event, handler); return this;},
        val() {}, trigger() {return events.get('change.cfg-certificate-scan')();}};
    h.dialog.fields_dict.scanner_command.$input = input;
    h.dialog.show = () => {h.dialog.visible = true;};
    h.dialog.$wrapper.off = () => h.dialog.$wrapper;
    h.dialog.$wrapper.on = () => h.dialog.$wrapper;
    const node = {off() {return this;}, on() {return this;}};
    const start = source.indexOf('\tfunction activate_certificate_dialog(');
    const rest = source.slice(start + 1), end = rest.search(/\n\t(?:async )?function /);
    const actual = new Function('state', 'frappe', '__', '$', 'document', 'focus_scanner',
        'rearm_certificate_scanner', 'handle_certificate_dialog_scan', 'scanner_command_message',
        rest.slice(0, end) + '\nreturn activate_certificate_dialog;')(
        h.state, h.frappe, value => value, () => node, {}, () => h.focus++, () => h.focus++,
        h.api.scan, value => h.messages.push(value));
    actual(h.dialog, 'start');
    async function wedge(value, key) {
        h.dialog.values.scanner_command = value;
        let stopped = false;
        events.get('keydown.cfg-certificate-scan')({key, preventDefault() {stopped = true;}, stopPropagation() {}});
        assert.ok(stopped); await h.dialog.cfg_scan_queue; await Promise.all(h.pending.splice(0));
    }
    await wedge(BAR, 'Enter'); await wedge('CFG:QTY:MATERIAL:10', 'Tab'); await wedge('TAG1', 'Enter');
    await wedge('CFG:CMD:CONFIRM', 'Tab'); assert.equal(h.started, 1); assert.ok(h.focus > 0);
    const other = fixture(); await other.scan('CFG:CMD:CANCEL'); assert.equal(other.started, 0); assert.equal(other.dialog.visible, false);
});

test('Card barcode setup appears for Certificate Masters and is read-only for ordinary editors', async () => {
    const script = fs.readFileSync(path.join(__dirname, '../public/js/cfg_kanban_card.js'), 'utf8');
    for (const [user, roles, readonly] of [['worker', ['Manufacturing User'], true], ['setup', ['Stock Manager'], false], ['Administrator', [], false]]) {
        const changes = [], toggles = [];
        const context = vm.createContext({frappe:{session:{user}, user_roles:roles, ui:{form:{on() {}}}}, __:value => value});
        vm.runInContext(script, context);
        const form = {doc:{card_type:'Physical Batch Card'}, set_df_property(...args) {changes.push(args);},
            toggle_display(fields, visible) {toggles.push([fields, visible]);}};
        await context.refresh_owner_policy_visibility(form, 'Certificate Process');
        assert.equal(toggles.find(([fields]) => fields.includes('certificate_item_barcode_section'))[1], true);
        assert.equal(changes.find(([name]) => name === 'certificate_item_barcode_allowlist')[2], readonly);
        await context.refresh_owner_policy_visibility(form, 'Production');
        assert.equal(toggles.filter(([fields]) => fields.includes('certificate_item_barcode_section')).at(-1)[1], false);
    }
});
