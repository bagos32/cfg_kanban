/* Actual dialog/scanner/controller; read-only server adapter and no mouse input. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const {attach} = require('../public/js/certificate_output_destination.js');
require('../public/js/certificate_item_barcode.js');
const panel = fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
const picker = panel.slice(panel.indexOf('\tfunction open_certificate_process_start()'), panel.indexOf('\tfunction open_certificate_process_completion()'));
const progress = panel.slice(panel.indexOf('\t// Durable intent, shared by tabs'), panel.indexOf('\n\tfunction certificate_source_erp_message('));
const scanner = panel.slice(panel.indexOf('\tasync function handle_certificate_dialog_scan('), panel.indexOf('\n\tasync function submit_certificate_process()'));
const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

function fixture({barcode = false, mode = 'start'} = {}) {
    const h = {calls:[], dialogs:[], pending:[], messages:[], focus:0, started:0, recorded:0,
        version:1, hold:null, reloads:0, data:new Map(), failStart:false, failRecord:false};
    const state = h.state = {session_token:'SESSION', operator:{employee:'EMP'}, context:{card:{qr_code:'CARD'},
        certificate_process:{output_destination_check:true, output_destination:mode === 'progress' ? {tag_code:'103-26'} : {},
            item_barcode_gate:{required:barcode, expected_item:'ITEM', item_name:'Bags'},
            run:{name:'RUN', kanban_cycle:'CYCLE', status:mode === 'start' ? 'Ready' : 'In Progress',
                unified_inputs:1, planned_qty:100, selected_qty:100, good_qty:0, reject_qty:0, stock_uom:'Nos', progress_mode:'Consolidated Partial Progress'}}}};
    class Dialog {
        constructor(config) {
            this.config = config; this.values = {}; this.fields_dict = {}; this.visible = true;
            this.$wrapper = {is:() => this.visible};
            for (const field of config.fields) {
                this.values[field.fieldname] = field.default;
                const node = {$wrapper:{html(value) {node.html = value; return this;}, find() {return {on() {}};}},
                    $input:{val() {}}, get_value:() => this.values[field.fieldname]};
                this.fields_dict[field.fieldname] = node;
            }
            h.dialogs.push(this);
        }
        async set_value(name, value) {this.values[name] = value;}
        async set_values(values) {Object.assign(this.values, values);}
        set_df_property() {}
        get_value(name) {return this.values[name];}
        get_field(name) {return this.fields_dict[name];}
        hide() {this.visible = false; state.active_certificate_dialog = null; h.focus++;}
        get_primary_btn() {return {trigger:() => {const p = this.config.primary_action({...this.values}); h.pending.push(p); return p;}};}
    }
    const frappe = h.frappe = {ui:{Dialog}, utils:{get_random:() => 'EVENT-'+h.calls.length, escape_html:escape},
        msgprint:value => h.messages.push(value), show_alert:value => h.messages.push(value.message),
        call:async request => {
            h.calls.push(structuredClone(request)); const args = request.args;
            if (request.method.endsWith('.scan_item_barcode')) return {message:{scan_event:'SCAN', barcode:'000111', matched_item:'ITEM'}};
            if (request.method.endsWith('.preview_certificate_input')) return {message:{scan_value:args.scan_value,
                source_identity:'DECL:'+args.scan_value, source_code:args.scan_value, source_kind:'Declared Output', qty:Number(args.qty),
                ...(barcode ? {barcode_verification:'PROOF', item_barcode:'000111'} : {})}};
            if (request.method.endsWith('.preview_certificate_destination')) {
                if (h.hold) await h.hold;
                const tag = args.scan_value, status = tag === 'UNKNOWN' ? 'unverified' : tag === '103-26' ? 'work_order_mismatch' : 'normal';
                return {message:{version:1, tag_code:tag, status, fingerprint:JSON.stringify([tag, args.sources, h.version]),
                    warning:status === 'work_order_mismatch' ? 'Tag 103-26 already holds 60 Nos from Work Order MFG-WO-07217. This run uses stock from MFG-WO-07218.' :
                        status === 'unverified' ? 'Shared use cannot be verified; use a separate tag.' : '',
                    can_standalone:status === 'work_order_mismatch' && !h.foreign,
                    acknowledged_choice:h.savedReviewVersion === h.version ? 'standalone' : null,
                    incoming_work_orders:['MFG-WO-07218'], existing_work_orders:['MFG-WO-07217'], existing_qty:60}};
            }
            if (request.method.endsWith('.start_certificate_process')) {
                if (h.failStart) {h.failStart = false; throw new Error('Lost acknowledgement');}
                if (h.rejectStart) {
                    h.rejectStart = false; h.version++;
                    throw Object.assign(new Error('Receiving tag genealogy changed'), {responseJSON:{exc_type:'ValidationError'}});
                }
                h.started++; return {message:{run:{status:'In Progress'}}};
            }
            if (request.method.endsWith('.record_certificate_process_progress')) {
                if (h.failRecord) {h.failRecord = false; throw new Error('Lost acknowledgement');}
                h.recorded++; return {message:{outcome:'recorded', event_token:args.event_token}};
            }
            throw new Error('Unexpected method '+request.method);
        }};
    const activate = (dialog, action) => {state.active_certificate_dialog = {dialog, mode:action, target:action === 'start' ? 'source_tag' : 'output_tag'};};
    const api = new Function('state','frappe','__','activate_certificate_dialog','rearm_certificate_scanner',
        'open_camera_scanner','load_card','scanner_command_message','certificate_capture_fields','certificate_capture_values','navigator','localStorage',
        picker+'\n'+progress+'\n'+scanner+'\nreturn {open:open_certificate_process_start,progress:open_certificate_process_progress,scan:handle_certificate_dialog_scan};')(
        state, frappe, (value,args=[]) => value.replace(/\{(\d+)\}/g, (_,i) => args[i]), activate, () => h.focus++,
        fn => {h.camera = fn;}, async () => h.reloads++, value => h.messages.push(value), () => [], () => ({}),
        {locks:{request:async (_,__,fn) => fn({})}}, {getItem:k => h.data.get(k) || null, setItem:(k,v) => h.data.set(k,v)});
    global.cfg_certificate_output_destination = {attach};
    if (mode === 'start') api.open(); else h.pending.push(api.progress());
    h.dialog = h.dialogs[0];
    h.scan = async value => {await api.scan(h.dialog,value); await Promise.all(h.pending.splice(0));};
    h.source = async () => {if (barcode) await h.scan('000111'); await h.scan('CFG:QTY:MATERIAL:5'); await h.scan('MESH_CONTAINER_3');};
    h.output = async code => {await h.scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG'); await h.scan(code);};
    h.warning = () => h.dialog.fields_dict.receiving_tag_review.html;
    return h;
}

test('first pending top-up warns before Start, with preserved sources and scanner focus', async () => {
    const h = fixture(); await h.source(); await h.output('103-26');
    assert.match(h.warning(), /103-26.*60 Nos.*MFG-WO-07217.*MFG-WO-07218/s);
    assert.match(h.warning(), /1\. Use Separate Tag/); assert.match(h.warning(), /2\. Continue With Standalone Top-Up/);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,0);
    assert.equal(h.dialog.cfg_certificate_sources.length,1); assert.ok(h.focus>0);
    assert.ok(h.calls.every(call => /preview_|scan_item_barcode/.test(call.method)));
});

test('scanner-only separate choice retains sources and quantity, replacement then Confirm starts', async () => {
    const h = fixture(); await h.source(); const sources = structuredClone(h.dialog.cfg_certificate_sources);
    await h.output('103-26'); await h.scan('CFG:SELECT:1'); await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.dialog.get_value('output_tag'),''); assert.deepEqual(h.dialog.cfg_certificate_sources,sources);
    await h.scan('UNUSED-NEW'); await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started,1); assert.equal(h.reloads,1);
    const args = h.calls.find(call => call.method.endsWith('.start_certificate_process')).args;
    assert.equal(JSON.parse(args.output_destination).tag_code,'UNUSED-NEW');
    assert.equal(args.qty,5); assert.equal(JSON.parse(args.sources)[0].scan_value,'MESH_CONTAINER_3');
});

test('standalone needs explicit Select 2 then Confirm before Start; later foreign claims remove it', async () => {
    const h = fixture(); await h.source(); await h.output('103-26');
    await h.scan('CFG:SELECT:2'); assert.equal(h.started,0);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,0);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,1);
    const args = h.calls.find(call => call.method.endsWith('.start_certificate_process')).args;
    assert.equal(JSON.parse(args.output_destination).choice,'standalone');
    const later = fixture(); later.foreign = true; await later.source(); await later.output('103-26');
    assert.doesNotMatch(later.warning(), /2\. Continue/);
    await later.scan('CFG:SELECT:2'); await later.scan('CFG:CMD:CONFIRM'); assert.equal(later.started,0);
});

test('same WO takes normal path, unknown genealogy only offers a separate tag', async () => {
    const normal = fixture(); await normal.source(); await normal.output('SAME-WO'); await normal.scan('CFG:CMD:CONFIRM');
    assert.equal(normal.started,1); assert.doesNotMatch(normal.warning(), /Use Separate Tag/);
    const h = fixture(); await h.source(); await h.output('UNKNOWN');
    assert.match(h.warning(), /cannot be verified/); assert.doesNotMatch(h.warning(), /2\. Continue/);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,0);
});

test('changed destination or genealogy discards the old standalone choice', async () => {
    const h = fixture(); await h.source(); await h.output('103-26'); await h.scan('CFG:SELECT:2'); await h.scan('CFG:CMD:CONFIRM');
    h.version++; await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,0);
    assert.match(h.warning(), /Use Separate Tag/);
    await h.output('UNKNOWN'); await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,0);
    await h.output('NEW'); await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,1);
});

test('Cancel during warning, replacement or in-flight preview never starts or carries a late result', async () => {
    for (const stage of ['warning','replacement','preview']) {
        const h = fixture(); await h.source();
        let finish, work;
        if (stage === 'preview') {
            h.hold = new Promise(resolve => {finish=resolve;});
            work = h.output('103-26'); for (let i=0;i<20&&!h.dialog.cfg_destination.busy;i++) await Promise.resolve();
        } else await h.output('103-26');
        if (stage === 'replacement') {await h.scan('CFG:SELECT:1'); await h.scan('CFG:CMD:CONFIRM');}
        await h.scan('CFG:CMD:CANCEL');
        if (finish) {finish(); await work;}
        assert.equal(h.dialog.visible,false); assert.equal(h.started,0); assert.ok(h.focus>0);
    }
});

test('printed Item Barcode gate, quantity edits and receiving-tag commands coexist', async () => {
    const h = fixture({barcode:true}); await h.source(); await h.output('103-26');
    assert.equal(h.dialog.cfg_certificate_sources[0].barcode_verification,'PROOF');
    await h.scan('CFG:SELECT:1'); await h.scan('CFG:CMD:CONFIRM'); await h.scan('NEW'); await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started,1); assert.equal(h.dialog.cfg_certificate_sources[0].qty,5);
});

test('lost Start acknowledgement retries identical sources, destination and event token', async () => {
    const h = fixture(); await h.source(); await h.output('NEW'); h.failStart=true;
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,0);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,1);
    const sends=h.calls.filter(call=>call.method.endsWith('.start_certificate_process'));
    assert.deepEqual(sends[0].args,sends[1].args);
});

test('unacknowledged Start freezes scanner edits and changed operators cannot retry the old action', async () => {
    const h=fixture(); await h.source(); await h.output('NEW'); h.failStart=true;
    await h.scan('CFG:CMD:CONFIRM');
    await h.scan('CFG:QTY:MATERIAL:+5'); await h.scan('ANOTHER-SOURCE'); await h.output('ANOTHER-TAG');
    assert.equal(h.dialog.cfg_certificate_sources[0].qty,5); assert.equal(h.dialog.get_value('output_tag'),'NEW');
    h.state.operator.employee='OTHER'; await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.calls.filter(call=>call.method.endsWith('.start_certificate_process')).length,1);
    assert.equal(h.started,0);
});

test('a persisted unchanged standalone review is reused for progress; changed genealogy requires another choice', async () => {
    const h=fixture({mode:'progress'}); h.savedReviewVersion=1;
    await h.scan('CFG:QTY:GOOD:5'); await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.recorded,1);
    const changed=fixture({mode:'progress'}); changed.savedReviewVersion=1; changed.version=2;
    await changed.scan('CFG:QTY:GOOD:5'); await changed.scan('CFG:CMD:CONFIRM');
    assert.equal(changed.recorded,0); assert.match(changed.warning(),/Use Separate Tag/);
});

test('a locked Start rejection displays a new review and keeps the original source selection', async () => {
    const h = fixture(); await h.source(); await h.output('103-26');
    await h.scan('CFG:SELECT:2'); await h.scan('CFG:CMD:CONFIRM'); h.rejectStart=true;
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.started,0);
    assert.match(h.warning(),/Use Separate Tag/); assert.equal(h.dialog.cfg_certificate_sources.length,1);
    await h.scan('CFG:SELECT:1'); await h.scan('CFG:CMD:CONFIRM'); await h.scan('NEW'); await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.started,1);
});

test('progress rechecks destination before saving/submitting its immutable request and retries it unchanged', async () => {
    const h = fixture({mode:'progress'}); await h.scan('CFG:QTY:GOOD:5'); await h.output('103-26');
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.recorded,0); assert.equal(h.data.size,0);
    await h.scan('CFG:SELECT:2'); await h.scan('CFG:CMD:CONFIRM'); h.failRecord=true;
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.recorded,0); assert.equal(h.data.size,1);
    await h.scan('CFG:CMD:CONFIRM'); assert.equal(h.recorded,1);
    const sends=h.calls.filter(call=>call.method.endsWith('.record_certificate_process_progress'));
    assert.deepEqual(sends[0].args,sends[1].args); assert.equal(JSON.parse(sends[1].args.destination_acknowledgement).choice,'standalone');
});

test('the existing printable output-tag, numbered choice, Confirm and Cancel catalogue remains the scanner contract', () => {
    const catalogue=fs.readFileSync(path.join(__dirname,'../api/operator.py'),'utf8');
    for (const command of ['CERTIFICATE_OUTPUT_TAG','CONFIRM','CANCEL']) {
        assert.ok(catalogue.includes('CFG:CMD:'+command)); assert.ok(panel.includes('CFG:CMD:'+command));
    }
    assert.match(panel,/Before starting shared Certification/); assert.match(catalogue,/Select 1 uses a separate tag/);
    assert.ok(panel.indexOf('dialog.cfg_destination.scan(value)') < panel.indexOf('dialog.cfg_item_barcode.scan(value)'));
});
