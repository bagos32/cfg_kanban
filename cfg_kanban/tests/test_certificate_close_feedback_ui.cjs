/* Executes actual dialog, renderer and scanner code; no site or stock writes. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const panel = fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
const closeCode = panel.slice(panel.indexOf('\tfunction certificate_source_erp_message('), panel.indexOf('    function certificate_data_summary('));
const renderCode = panel.slice(panel.indexOf('\tfunction render_certificate_process('), panel.indexOf('\tfunction open_certificate_process_start('));
const scanCode = panel.slice(panel.indexOf('\tasync function handle_certificate_dialog_scan('), panel.indexOf('\n\tasync function submit_certificate_process()'));
const selectionCode = panel.slice(panel.indexOf('\tfunction scanner_selection_dialog('), panel.indexOf('\tfunction open_scanner_standard_wip_usage('));
const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const translate = (message, args) => args ? message.replace(/\{(\d+)\}/g, (_, index) => String(args[index])) : message;
const settlementBrowser = require('../public/js/certificate_settlements.js');

function harness() {
    const h = {calls:[], dialogs:[], messages:[], alerts:[], html:[], reloads:[], focus:0};
    const state = {session_token:'OPERATOR', operator:{employee:'EMP',permissions:{complete:true,start:true}}, context:{
        card:{name:'CARD',qr_code:'CARD'}, master:{control_type:'Certificate Process'}, certificate_process:{run:{name:'RUN',kanban_cycle:'CYCLE',unified_inputs:1,
            status:'In Progress',progress_mode:'Consolidated Partial Progress',selected_qty:5,good_qty:5,reject_qty:0,stock_uom:'Nos'}}}};
    const pending = {run:{...state.context.certificate_process.run,status:'Awaiting Source ERP Stock',repack_stock_entry:null},
        input_rows:[{status:'Pending ERP',source_code:'MESH_CONTAINER_3',source_declaration:'OUT-7',qty:5,released_qty:0}],
        output_rows:[{status:'Pending',tag_code:'103-21',output_tag_mode:'Merge Existing'}]};
    h.respond = async () => ({message:structuredClone(pending)});
    class Dialog {
        constructor(options) {this.options=options;this.values={};this.fields={};this.$wrapper={is:()=>!this.hidden};for(const f of options.fields){this.values[f.fieldname]=f.default;this.fields[f.fieldname]={$input:{val(){}},$wrapper:{html:value=>{f.options=value;}},set_focus:()=>h.focus++};}h.dialogs.push(this);}
        get_field(name) {return this.fields[name];}
        set_df_property(name,key,value){this.options.fields.find(f=>f.fieldname===name)[key]=value;}
        async set_value(key,value) {const changed=this.values[key]!==value;this.values[key]=value;if(changed)this.options.fields.find(f=>f.fieldname===key)?.onchange?.();}
        get_value(key) {return this.values[key];}
        get_primary_btn() {return {trigger:()=>{h.submission=this.options.primary_action({...this.values});}};}
        show() {this.hidden=false;h.focus++;}
        hide() {this.hidden=true;if(state.active_certificate_dialog?.dialog===this)state.active_certificate_dialog=null;if(state.active_command_dialog===this)state.active_command_dialog=null;this.onhide?.();h.focus++;}
    }
    let sequence=0;
    const frappe = {ui:{Dialog},session:{user:'terminal'},utils:{escape_html:escape,get_random:()=>`TOKEN-${++sequence}`},
        msgprint:message=>h.messages.push(message),show_alert:message=>h.alerts.push(message),
        call:async request=>{h.calls.push(structuredClone(request));return h.respond(request);}};
    const factory = new Function('state','frappe','__','$root','document_link','indicator','certificate_data_summary',
        'add_action','open_certificate_process_start','open_certificate_process_progress','open_certificate_process_completion',
        'submit_certificate_process','cancel_certificate_process','activate_certificate_dialog','scanner_command_message',
        'rearm_certificate_scanner','load_card','bind_confirmation_scanner','restore_scanner_focus','globalThis',closeCode+renderCode+scanCode+selectionCode+
        '\nreturn {open:close_consolidated_certificate_process,render:render_certificate_process,scan:handle_certificate_dialog_scan,message:certificate_source_erp_message,history:open_certificate_settlements,review:open_certificate_settlement_review};');
    h.api = factory(state,frappe,translate,{append:value=>h.html.push(value)},(_route,value)=>escape(value),()=>'orange',()=>'',
        ()=>{},()=>{},()=>{},()=>{},()=>{},()=>{},(dialog,mode)=>{state.active_certificate_dialog={dialog,mode};},
        message=>h.messages.push(message),()=>h.focus++,async card=>{if(h.reloadError)throw Error('refresh');h.reloads.push(card);},d=>{state.active_command_dialog=d;},()=>h.focus++,{cfg_certificate_settlements:settlementBrowser});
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
test('a posted increment still shows the whole shared tag hold',async()=>{
    const h=harness();h.pending.output_rows=[{tag_code:'103-24',status:'ERP Posted',tag_held:true,output_pool:'POOL'}];
    h.api.render(h.pending,{},{});
    assert(h.html.some(html=>html.includes('103-24')&&html.includes('Shared tag held')));
    h.html=[];h.pending.output_rows[0].tag_held=false;h.api.render(h.pending,{},{});
    assert(h.html.some(html=>html.includes('103-24')&&html.includes('ERP Posted')));
    assert(!h.html.some(html=>html.includes('Shared tag held')));
});
test('pending output sharing retains existing scanner commands and safe cancel help',async()=>{
    assert(panel.includes('same pending output tag after the earlier cycle is physically finished'));
    assert(panel.includes('entire shared tag remains blocked'));
    assert(panel.includes('CLOSE_CERTIFICATE_PROCESS:'));
    assert(panel.includes('REPORT_CERTIFICATE_PROGRESS:'));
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
test('Finish Once acknowledges physical completion without requiring another floor visit',async()=>{
    const h=harness();h.state.context.certificate_process.finish_once=true;h.open();
    assert.equal(h.dialog.options.primary_action_label,'Finish Once and Queue Settlement');
    h.pending.run.physical_finished_on='2026-12-25 12:00:00';h.pending.run.posting_mode='Create Draft for Review';
    await h.submit();assert.equal(h.messages[0].title,'Physical Certification Finished');
    assert.match(h.messages[0].message,/Card is available/);assert.match(h.messages[0].message,/do not need to reopen/);
    assert.match(h.messages[0].message,/office review/);assert(!h.messages[0].message.includes('then select Check Stock'));
});
test('preposted Finish Once accepts queued settlement without inventing a Repack',async()=>{
    const h=harness();h.state.context.certificate_process.finish_once=true;h.open();
    Object.assign(h.pending.run,{status:'Awaiting ERP Settlement',physical_finished_on:'now',posting_mode:'Submit on Operator Confirmation'});
    await h.submit();assert.equal(h.messages[0].title,'Physical Certification Finished');
    assert.match(h.messages[0].message,/automatic Repack submission/);assert.equal(h.alerts.length,0);
});
test('finished work with a settlement failure asks for Supervisor review instead of promising automatic retry',async()=>{
    const h=harness();Object.assign(h.pending.run,{physical_finished_on:'now',settlement_state:'Failed',settlement_message:'Permission denied'});
    const message=h.api.message(h.pending);assert.match(message,/Automatic settlement stopped/);
    assert.match(message,/Supervisor/);assert.match(message,/Permission denied/);
    assert(!message.includes('will resume this saved certification automatically'));
});
test('server pages use numbered choices with no implicit selection',async()=>{
    const h=harness();h.respond=async request=>{const page=request.args.cursor?1:0;return {message:{view:request.args.view,total:18,has_next:true,next_cursor:'PAGE-'+(page+1),
        rows:Array.from({length:8},(_,i)=>({name:`OLD-${page*8+i+1}`,good_qty:5,stock_uom:'Nos',settlement_state:'Waiting for Source'}))}};};
    const browser=h.api.history();await browser.ready;let d=h.dialogs.at(-1);
    assert.equal(d.values.selected_value,'');assert.equal(d.options.fields.find(f=>f.fieldname==='selected_value').options.filter(o=>o.value).length,9);
    await d.set_value('selected_value','__next__');await d.options.primary_action(d.values);
    assert.equal(d.options.fields.find(f=>f.fieldname==='selected_value').options.filter(o=>o.value).length,10);
    await d.set_value('selected_value','OLD-9');await d.options.primary_action(d.values);
    assert.match(h.dialogs.at(-1).options.fields[0].options,/OLD-9/);
});
test('own history is read-only when the server did not allow Supervisor retry',async()=>{
    const h=harness();h.api.review({name:'OLD',can_retry:false,good_qty:5},'OPERATOR','CARD');
    const d=h.dialogs.at(-1);assert.equal(d.options.primary_action_label,'Close');
    assert(!d.options.fields.some(f=>f.fieldname==='reason'));await d.options.primary_action();assert.equal(h.calls.length,0);
});
test('Supervisor scanner retry retains the selected old Run and original retry token',async()=>{
    const h=harness();h.api.review({name:'OLD',can_retry:true,good_qty:5},'OPERATOR','CARD');
    const d=h.dialogs.at(-1);await h.api.scan(d,'CFG:CMD:CERTIFICATE_SETTLEMENT_REASON');
    await h.api.scan(d,'Exact source and rights reviewed');
    h.respond=async()=>{throw Error('lost reply');};await h.api.scan(d,'CFG:CMD:CONFIRM');await h.submission;
    assert(!d.hidden);h.respond=async()=>({message:{queued:true}});
    await h.api.scan(d,'CFG:CMD:CONFIRM');await h.submission;
    assert.equal(h.calls[0].args.run_name,'OLD');assert.deepEqual(h.calls[0].args,h.calls[1].args);
    assert.equal(h.state.context.certificate_process.run.name,'RUN');assert(d.hidden);
});
test('Supervisor cancellation targets the selected old Run and Cancel only closes its dialog',async()=>{
    const h=harness();h.api.review({name:'OLD',can_retry:true,good_qty:5},'OPERATOR','CARD');const d=h.dialogs.at(-1);
    await h.api.scan(d,'Physical labels and quantities reconciled');h.respond=async()=>({message:{cancelled:true}});
    await h.api.scan(d,'CFG:CMD:CANCEL_CERTIFICATE_PROCESS');assert.equal(h.calls[0].args.run_name,'OLD');
    assert(h.calls[0].method.endsWith('.cancel_certificate_process'));
    const close=harness();close.api.review({name:'OLD',can_retry:true},'OPERATOR','CARD');
    await close.api.scan(close.dialogs.at(-1),'CFG:CMD:CANCEL');assert.equal(close.calls.length,0);
});
test('history response and retry are discarded after operator or Card switching',async()=>{
    const h=harness();let release;h.respond=()=>new Promise(resolve=>{release=()=>resolve({message:[{name:'OLD'}]});});
    const pending=h.api.history();h.state.session_token='ANOTHER';release();await pending.ready;assert(h.dialogs.at(-1).hidden);
    const retry=harness();retry.api.review({name:'OLD',can_retry:true},'OPERATOR','CARD');const d=retry.dialogs.at(-1);
    retry.state.context.card.name='OTHER';await d.options.primary_action();assert.equal(retry.calls.length,0);
});
test('retry requires a detailed reason and history text is escaped',async()=>{
    const h=harness();h.api.review({name:'OLD',can_retry:true,settlement_message:'<img onerror=bad>'},'OPERATOR','CARD');
    const d=h.dialogs.at(-1);assert(!d.options.fields[0].options.includes('<img'));
    await d.options.primary_action();assert.equal(h.calls.length,0);assert.match(h.messages[0],/10 characters/);
});
test('new settlement commands have global routing, printable labels and Scanner Help',async()=>{
    const catalogue=fs.readFileSync(path.join(__dirname,'../api/operator.py'),'utf8');
    for(const command of ['CERTIFICATE_SETTLEMENTS','CERTIFICATE_SETTLEMENT_REASON']){
        assert(panel.includes(command+':'));assert(panel.includes('CFG:CMD:'+command));assert(catalogue.includes('CFG:CMD:'+command));
    }
});
(async()=>{for(const [name,run] of cases){await run();console.log('PASS '+name);}console.log(`${cases.length} Certificate Close feedback checks passed`);})()
    .catch(error=>{console.error(error);process.exitCode=1;});
