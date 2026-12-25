/* Executes actual dialog, renderer and scanner code; no site or stock writes. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const panel = fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
const closeCode = panel.slice(panel.indexOf('\tfunction certificate_source_erp_message('), panel.indexOf('    function certificate_data_summary('));
const renderCode = panel.slice(panel.indexOf('\tfunction render_certificate_process('), panel.indexOf('\tfunction open_certificate_process_start('));
const scanCode = panel.slice(panel.indexOf('\tasync function handle_certificate_dialog_scan('), panel.indexOf('\n\tasync function submit_certificate_process()'));
const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const translate = (message, args) => args ? message.replace(/\{(\d+)\}/g, (_, index) => String(args[index])) : message;

function harness() {
    const h = {calls:[], dialogs:[], messages:[], alerts:[], html:[], reloads:[], focus:0};
    const state = {session_token:'OPERATOR', operator:{permissions:{complete:true,start:true}}, context:{
        card:{qr_code:'CARD'}, certificate_process:{run:{name:'RUN',kanban_cycle:'CYCLE',unified_inputs:1,
            status:'In Progress',progress_mode:'Consolidated Partial Progress',selected_qty:5,good_qty:5,reject_qty:0,stock_uom:'Nos'}}}};
    const pending = {run:{...state.context.certificate_process.run,status:'Awaiting Source ERP Stock',repack_stock_entry:null},
        input_rows:[{status:'Pending ERP',source_code:'MESH_CONTAINER_3',source_declaration:'OUT-7',qty:5,released_qty:0}],
        output_rows:[{status:'Pending',tag_code:'103-21',output_tag_mode:'Merge Existing'}]};
    h.respond = async () => ({message:structuredClone(pending)});
    class Dialog {
        constructor(options) {this.options=options;this.values={};h.dialogs.push(this);}
        get_field() {return {$input:{val(){}}};}
        async set_value(key,value) {this.values[key]=value;}
        get_value(key) {return this.values[key];}
        get_primary_btn() {return {trigger:()=>{h.submission=this.options.primary_action();}};}
        hide() {this.hidden=true;state.active_certificate_dialog=null;h.focus++;}
    }
    let sequence=0;
    const frappe = {ui:{Dialog},utils:{escape_html:escape,get_random:()=>`TOKEN-${++sequence}`},
        msgprint:message=>h.messages.push(message),show_alert:message=>h.alerts.push(message),
        call:async request=>{h.calls.push(structuredClone(request));return h.respond(request);}};
    const factory = new Function('state','frappe','__','$root','document_link','indicator','certificate_data_summary',
        'add_action','open_certificate_process_start','open_certificate_process_progress','open_certificate_process_completion',
        'submit_certificate_process','cancel_certificate_process','activate_certificate_dialog','scanner_command_message',
        'rearm_certificate_scanner','load_card',closeCode+renderCode+scanCode+
        '\nreturn {open:close_consolidated_certificate_process,render:render_certificate_process,scan:handle_certificate_dialog_scan,message:certificate_source_erp_message};');
    h.api = factory(state,frappe,translate,{append:value=>h.html.push(value)},(_route,value)=>escape(value),()=>'orange',()=>'',
        ()=>{},()=>{},()=>{},()=>{},()=>{},()=>{},(dialog,mode)=>{state.active_certificate_dialog={dialog,mode};},
        message=>h.messages.push(message),()=>h.focus++,async card=>{if(h.reloadError)throw Error('refresh');h.reloads.push(card);});
    h.state=state;h.pending=pending;
    h.open=()=>{h.api.open();h.dialog=h.dialogs.at(-1);return h.dialog;};
    h.submit=()=>h.dialog.options.primary_action();
    return h;
}

const cases=[];
const test=(name,run)=>cases.push([name,run]);
test('pending source closes with an explicit 5-piece/declaration message and no Repack claim',async()=>{
    const h=harness();h.open();await h.submit();
    assert(h.dialog.hidden);assert.equal(h.reloads.length,1);assert.equal(h.alerts.length,0);
    assert.equal(h.messages[0].title,'Awaiting Source ERP Stock');
    assert.match(h.messages[0].message,/5 Nos/);assert.match(h.messages[0].message,/OUT-7/);
    assert.match(h.messages[0].message,/No Repack was prepared/);assert.match(h.messages[0].message,/Do not report/);
    assert.equal(h.calls[0].method,'cfg_kanban.services.certificate_process.close_consolidated_certificate_process');
});
test('persistent panel uses the same exact pending-source explanation',async()=>{
    const h=harness();h.api.render(h.pending,{},{});
    assert(h.html.some(html=>html.includes(h.api.message(h.pending))));
    assert(h.html.some(html=>html.includes('103-21')&&html.includes('Pending ERP Settlement')));
});
test('released and already-posted allocations do not inflate the waiting total',async()=>{
    const h=harness();h.pending.input_rows.push({status:'Pending ERP',source_code:'RETURNED',qty:70,released_qty:70},
        {status:'Reserved',source_code:'POSTED',qty:25,released_qty:0});
    const message=h.api.message(h.pending);assert.match(message,/5 Nos of claimed/);
    assert(!message.includes('RETURNED'));assert(!message.includes('POSTED'));
});
test('prepared Draft and completed Repack each receive their own acknowledgment',async()=>{
    for(const status of ['Awaiting ERP Submission','Completed']){
        const h=harness();h.open();h.respond=async()=>({message:{run:{...h.pending.run,status,repack_stock_entry:'REPACK-5'}}});
        await h.submit();assert(h.dialog.hidden);assert.equal(h.alerts.length,1);
        assert.match(h.alerts[0].message,/REPACK-5/);assert.match(h.alerts[0].message,status==='Completed'?/completed/:/submission is still required/);
    }
});
test('missing, wrong-run and inconsistent responses leave the dialog open with a visible warning',async()=>{
    for(const result of [{},{run:{...harness().pending.run,name:'OTHER'}},
        {run:{...harness().pending.run,repack_stock_entry:'UNEXPECTED'}},
        {run:{...harness().pending.run,status:'Awaiting ERP Submission',repack_stock_entry:null}}]){
        const h=harness();h.open();h.respond=async()=>({message:result});await h.submit();
        assert(!h.dialog.hidden);assert.equal(h.reloads.length,0);assert.equal(h.alerts.length,0);
        assert.equal(h.messages[0].title,'Repack preparation not confirmed');
    }
});
test('transport failure retains the dialog and retry uses the same request token',async()=>{
    const h=harness();h.open();h.respond=async()=>{throw Error('lost reply');};await h.submit();
    assert(!h.dialog.hidden);assert.match(h.messages[0].message,/Keep the recorded progress/);
    h.respond=async()=>({message:h.pending});await h.submit();assert.deepEqual(h.calls[0].args,h.calls[1].args);
});
test('rapid confirmations cannot start parallel Close requests',async()=>{
    const h=harness();h.open();let release;
    h.respond=()=>new Promise(resolve=>{release=()=>resolve({message:h.pending});});
    const first=h.submit();await h.submit();assert.equal(h.calls.length,1);release();await first;
});
test('scanner Confirm uses the same result feedback and Cancel performs no request',async()=>{
    const h=harness();h.open();await h.api.scan(h.dialog,'CFG:CMD:CONFIRM');await h.submission;
    assert.equal(h.messages[0].title,'Awaiting Source ERP Stock');assert(h.focus>0);
    const cancelled=harness();cancelled.open();await cancelled.api.scan(cancelled.dialog,'CFG:CMD:CANCEL');
    assert(cancelled.dialog.hidden);assert.equal(cancelled.calls.length,0);
});
test('operator switching blocks a request and hides the earlier operator result',async()=>{
    const h=harness();h.open();h.state.session_token='ANOTHER';await h.submit();assert.equal(h.calls.length,0);
    const pending=harness();pending.open();let release;
    pending.respond=()=>new Promise(resolve=>{release=()=>resolve({message:pending.pending});});
    const request=pending.submit();pending.state.session_token='ANOTHER';release();await request;
    assert.equal(pending.reloads.length,0);assert.equal(pending.alerts.length,0);
    assert(!JSON.stringify(pending.messages).includes('OUT-7'));
});
test('a failed refresh preserves the acknowledged outcome and requests a reload',async()=>{
    const h=harness();h.open();h.reloadError=true;await h.submit();
    assert.equal(h.messages[0].title,'Awaiting Source ERP Stock');assert.equal(h.messages[1].title,'Refresh required');
});
test('source labels are escaped in both popup and panel messages',async()=>{
    const h=harness();h.pending.input_rows[0].source_code='<img onerror=bad>';
    assert(!h.api.message(h.pending).includes('<img'));assert(h.api.message(h.pending).includes('&lt;img'));
});
test('stock-only consolidated Close keeps its normal Repack action',async()=>{
    const h=harness();h.state.context.certificate_process.run.unified_inputs=0;h.open();
    assert.equal(h.dialog.options.primary_action_label,'Close and Create Repack');
    h.respond=async()=>({message:{run:{...h.pending.run,unified_inputs:0,status:'Awaiting ERP Submission',repack_stock_entry:'LEGACY'}}});
    await h.submit();assert.match(h.alerts[0].message,/LEGACY/);
});
(async()=>{for(const [name,run] of cases){await run();console.log('PASS '+name);}console.log(`${cases.length} Certificate Close feedback checks passed`);})()
    .catch(error=>{console.error(error);process.exitCode=1;});
