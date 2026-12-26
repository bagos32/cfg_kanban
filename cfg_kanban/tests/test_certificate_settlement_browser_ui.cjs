/* Real browser controller + existing wedge scanner handlers; no live stock writes. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const root = path.resolve(__dirname, '../..');
const panel = fs.readFileSync(path.join(root,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
const helper = fs.readFileSync(path.join(root,'cfg_kanban/public/js/certificate_settlements.js'),'utf8');
const binder = panel.slice(panel.indexOf('\tfunction bind_confirmation_scanner('),panel.indexOf('\tasync function handle_confirmation_scanner_value('));
const scanner = panel.slice(panel.indexOf('\tasync function handle_confirmation_scanner_value('),panel.indexOf('\tfunction scanner_selection_dialog('));
const entry = panel.slice(panel.indexOf('\tfunction open_certificate_settlements('),panel.indexOf('\tfunction open_certificate_settlement_review('));
const escape = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const tick = () => new Promise(resolve=>setImmediate(resolve));
function harness(count=0) {
    const h = {calls:[],dialogs:[],messages:[],reviews:[],focus:0,closes:0};
    const state = h.state = {session_token:'TOKEN',operator:{employee:'EMP'},context:{card:{name:'CARD'},master:{control_type:'Certificate Process'}}};
    const window = {setTimeout:fn=>fn()}; vm.runInNewContext(helper,{window}); h.api = window.cfg_certificate_settlements;
    h.respond = async request => {
        const start = Number(request.args.cursor || 0), length = Math.min(8, Math.max(0,count-start));
        return {message:{view:request.args.view,total:count,rows:Array.from({length},(_,i)=>({name:'RUN-'+(start+i+1),
            status:request.args.view==='History'?'Completed':'Awaiting ERP Settlement',settlement_state:request.args.view==='History'?'Completed':'Queued',
            good_qty:10,stock_uom:'Nos',can_retry:request.args.view!=='History'})),has_next:start+length<count,next_cursor:start+length<count?String(start+length):null}};
    };
    const frappe = h.frappe = {session:{user:'terminal'},utils:{escape_html:escape},show_alert:value=>h.messages.push(value),ui:{Dialog:class {
        constructor(options) {
            this.options=options;this.values={};this.fields={};this.hidden=true;this.$wrapper={is:()=>!this.hidden};h.dialogs.push(this);
            for(const df of options.fields)if(df.fieldname){
                this.values[df.fieldname]=df.default;
                const input={value:'',attr(){return this;},off(){return this;},on(name,fn){this.handler=fn;return this;},val(value){if(arguments.length){this.value=value;return this;}return this.value;}};
                this.fields[df.fieldname]={$input:input,$wrapper:{html:value=>{this.fields[df.fieldname].html=value;}},set_focus:()=>h.focus++};
            }
        }
        get_field(name){return this.fields[name];}
        get_value(name){return this.values[name];}
        async set_value(name,value){const changed=this.values[name]!==value;this.values[name]=value;if(changed)this.options.fields.find(f=>f.fieldname===name)?.onchange?.();}
        set_df_property(name,key,value){this.options.fields.find(f=>f.fieldname===name)[key]=value;}
        get_primary_btn(){return {trigger:()=>this.options.primary_action(this.values)};}
        show(){this.hidden=false;}
        hide(){this.hidden=true;this.onhide?.();}
    }},call:async request=>{h.calls.push(JSON.parse(JSON.stringify(request)));return h.respond(request);}};
    const dispatch = new Function('frappe','__','window','refresh_material_scanner_guide',scanner+'\nreturn handle_confirmation_scanner_value;')(
        frappe,value=>value,window,()=>{});
    const tracked = (...args) => {h.lastScan=dispatch(...args);return h.lastScan;};
    h.bind = new Function('state','window','restore_scanner_focus','handle_confirmation_scanner_value',binder+'\nreturn bind_confirmation_scanner;')(
        state,window,()=>h.closes++,tracked);
    const review = (row,resume) => {h.reviews.push(row);h.resume=resume;};
    h.open = (view='Pending') => {
        h.controller=h.api.open({state,frappe,view,bindScanner:h.bind,review,notify:msg=>h.messages.push(msg),onClose:()=>h.closes++});
        h.dialog=h.controller.dialog;return h.controller;
    };
    h.scan = async(value,terminator='Enter')=>{
        const input=h.dialog.get_field('scanner_command').$input;input.value+=value;
        input.handler({key:terminator,preventDefault(){}});assert.equal(input.value,'');return h.lastScan;
    };
    h.global = new Function('state','frappe','__','bind_confirmation_scanner','scanner_command_message','restore_scanner_focus','open_certificate_settlement_review','globalThis',
        entry+'\nreturn {open:open_certificate_settlements,command:certificate_settlement_command};')(
        state,frappe,v=>v,h.bind,msg=>h.messages.push(msg),()=>h.closes++,()=>undefined,{cfg_certificate_settlements:h.api});
    return h;
}

test('Pending opens by default, and an empty queue still offers History and filters',async()=>{
    const h=harness();await h.open().ready;
    assert.equal(h.calls[0].args.view,'Pending');assert.equal(h.calls[0].args.page_size,8);
    assert.equal(h.dialog.get_value('selected_value'),'');assert.match(h.dialog.get_field('results').html,/All certification settlements completed/);
    assert(h.dialog.options.fields.some(f=>f.fieldname==='view'));assert(h.dialog.options.fields.some(f=>f.fieldname==='search'));
    await h.scan('CFG:CMD:SETTLEMENT_HISTORY');assert.equal(h.calls.at(-1).args.view,'History');
    assert.match(h.dialog.get_field('results').html,/No completed or cancelled/);
});

test('numbered choices review only explicitly selected rows, retaining plain-number scanning',async()=>{
    const h=harness(18);await h.open().ready;
    await h.scan('CFG:CMD:CONFIRM');assert.equal(h.reviews.length,0);
    await h.scan('2','Tab');await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.reviews[0].name,'RUN-2');assert(h.dialog.hidden);
    h.resume();await tick();assert(!h.dialog.hidden);assert.equal(h.state.active_command_dialog,h.dialog);
    assert.equal(h.dialog.get_value('selected_value'),'');assert(h.focus>0);
});

test('Next and Previous fetch server cursors and expose at most ten numbered choices',async()=>{
    const h=harness(2000);await h.open().ready;
    await h.scan('CFG:SELECT:9');await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.calls.at(-1).args.cursor,'8');assert.equal(h.calls.at(-1).args.page_size,8);
    const options=h.dialog.options.fields.find(f=>f.fieldname==='selected_value').options.filter(o=>o.value);
    assert.equal(options.length,10);assert.equal(h.dialog.get_value('selected_value'),'');
    await h.scan('CFG:CMD:SETTLEMENT_NEXT');assert.equal(h.calls.at(-1).args.cursor,'16');
    await h.scan('CFG:CMD:SETTLEMENT_PREVIOUS');assert.equal(h.calls.at(-1).args.cursor,'8');
    await h.scan('CFG:CMD:SETTLEMENT_PREVIOUS');assert.equal(h.calls.at(-1).args.cursor,null);
});

test('History paging has no twenty-record client cutoff',async()=>{
    const h=harness(1000);await h.open('History').ready;
    for(let i=0;i<5;i++)await h.scan('CFG:CMD:SETTLEMENT_NEXT');
    assert.equal(h.calls.at(-1).args.cursor,'40');assert.equal(h.calls.at(-1).args.view,'History');
    assert.match(h.dialog.get_field('results').html,/RUN-41/);
});

test('scanner search, inclusive date filters and clearing use the same read endpoint',async()=>{
    const h=harness(1);await h.open().ready;
    await h.scan('CFG:CMD:SETTLEMENT_SEARCH');await h.scan('00028');
    assert.equal(h.dialog.get_value('search'),'00028');assert.equal(h.reviews.length,0);
    await h.scan('CFG:CMD:SETTLEMENT_FROM_DATE');await h.scan('2026-12-25');
    await h.scan('CFG:CMD:SETTLEMENT_TO_DATE');await h.scan('2026-12-26');
    await h.scan('CFG:CMD:SETTLEMENT_APPLY_FILTERS');
    assert.equal(h.calls.at(-1).args.from_date,'2026-12-25');assert.equal(h.calls.at(-1).args.to_date,'2026-12-26');
    assert.equal(h.calls.at(-1).args.search,'00028');
    await h.scan('CFG:CMD:SETTLEMENT_HISTORY');await h.scan('CFG:CMD:SETTLEMENT_CLEAR_FILTERS');
    assert.equal(h.calls.at(-1).args.view,'History');assert.equal(h.calls.at(-1).args.search,'');
    assert.equal(h.calls.at(-1).args.from_date,null);assert.equal(h.calls.at(-1).args.to_date,null);
    assert(h.calls.every(c=>c.method.endsWith('.get_settlement_page')));
});

test('invalid scanned dates and unsupported commands preserve the previous filters',async()=>{
    const h=harness();await h.open().ready;await h.dialog.set_value('from_date','2026-12-25');
    await h.scan('CFG:CMD:SETTLEMENT_FROM_DATE');await h.scan('2026-02-30');
    assert.equal(h.dialog.get_value('from_date'),'2026-12-25');assert.match(h.messages.at(-1),/valid YYYY-MM-DD/);
    await h.scan('CFG:CMD:CANCEL_CERTIFICATE_PROCESS');assert.equal(h.calls.length,1);
    await h.scan('2026-12-24');assert.equal(h.dialog.get_value('from_date'),'2026-12-24');
});

test('touch filters invalidate old choices until Apply, and refresh returns to page one',async()=>{
    const h=harness(25);await h.open().ready;
    assert.equal(h.dialog.options.fields.find(f=>f.fieldname==='previous_page').hidden,1);
    await h.dialog.options.fields.find(f=>f.fieldname==='next_page').click();
    assert.equal(h.calls.at(-1).args.cursor,'8');
    await h.dialog.set_value('search','103-25');await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:CONFIRM');
    assert.equal(h.reviews.length,0);assert.equal(h.dialog.get_value('selected_value'),'');
    await h.dialog.options.fields.find(f=>f.fieldname==='apply_filters').click();
    assert.equal(h.calls.at(-1).args.cursor,null);assert.equal(h.calls.at(-1).args.search,'103-25');
    await h.scan('CFG:CMD:SETTLEMENT_NEXT');await h.dialog.options.fields.find(f=>f.fieldname==='refresh').click();
    assert.equal(h.calls.at(-1).args.cursor,null);
});

test('an empty filtered Pending list never claims that all work has completed',async()=>{
    const h=harness();await h.open().ready;await h.dialog.set_value('search','MISSING');
    await h.scan('CFG:CMD:SETTLEMENT_APPLY_FILTERS');
    assert.match(h.dialog.get_field('results').html,/No pending settlements match/);
    assert(!h.dialog.get_field('results').html.includes('All certification settlements completed'));
});

test('load failure retains filters/dialog and scanner refresh can recover',async()=>{
    const h=harness(1);await h.open().ready;await h.dialog.set_value('search','KEEP');
    h.respond=async()=>{throw Error('Connection lost');};await h.scan('CFG:CMD:SETTLEMENT_APPLY_FILTERS');
    assert(!h.dialog.hidden);assert.equal(h.dialog.get_value('search'),'KEEP');assert(h.focus>0);
    assert.match(h.dialog.get_field('results').html,/Could not load/);
    h.respond=async request=>({message:{view:request.args.view,total:0,rows:[],has_next:false,next_cursor:null}});
    await h.scan('CFG:CMD:SETTLEMENT_REFRESH');assert.match(h.dialog.get_field('results').html,/No pending/);
});

test('late filter responses are discarded after a newer view request',async()=>{
    const h=harness(1);await h.open().ready;let release;
    const normal=h.respond;h.respond=request=>new Promise(resolve=>{release=()=>resolve({message:{view:request.args.view,total:1,
        rows:[{name:'STALE',good_qty:5,stock_uom:'Nos'}],has_next:false,next_cursor:null}});});
    const earlier=h.controller.command('CFG:CMD:SETTLEMENT_REFRESH');
    h.respond=normal;await h.controller.command('CFG:CMD:SETTLEMENT_HISTORY');release();await earlier;
    assert.equal(h.dialog.get_value('view'),'History');assert(!h.dialog.get_field('results').html.includes('STALE'));
});

test('operator, ERP user and Card changes discard results and close the old browser',async()=>{
    for(const change of [h=>{h.state.session_token='OTHER';},h=>{h.state.operator.employee='OTHER';},
        h=>{h.state.context.card.name='OTHER';},h=>{h.frappe.session.user='OTHER';}]){
        const h=harness(1);let release;h.respond=request=>new Promise(resolve=>{release=()=>resolve({message:{view:request.args.view,total:1,
            rows:[{name:'OLD-EMPLOYEE'}],has_next:false,next_cursor:null}});});
        const c=h.open();change(h);release();await c.ready;
        assert(h.dialog.hidden);assert(!h.dialog.get_field('results').html.includes('OLD-EMPLOYEE'));
        assert.equal(h.state.active_settlement_browser,null);
    }
});

test('review suspends paging, and returning restores the applied view/filters',async()=>{
    const h=harness(1), normal=h.respond;
    h.respond=async request=>{const response=await normal(request);response.message.rows[0].can_retry=true;return response;};
    await h.open('History').ready;await h.dialog.set_value('search','RUN');
    await h.scan('CFG:CMD:SETTLEMENT_APPLY_FILTERS');await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:CONFIRM');
    const count=h.calls.length;await h.controller.command('CFG:CMD:SETTLEMENT_REFRESH');assert.equal(h.calls.length,count);
    assert.equal(h.reviews[0].can_retry,false);h.resume();await tick();
    assert.equal(h.dialog.get_value('view'),'History');assert.equal(h.dialog.get_value('search'),'RUN');
    assert.equal(h.calls.at(-1).args.view,'History');assert.equal(h.calls.at(-1).args.search,'RUN');
});

test('returning from an old review cannot reopen a different operator’s records',async()=>{
    const h=harness(1);await h.open().ready;await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:CONFIRM');
    h.state.operator.employee='OTHER';h.resume();assert(h.dialog.hidden);assert.equal(h.state.active_settlement_browser,null);
});

test('Cancel clears the scanner and closes without an operational request',async()=>{
    const h=harness(1);await h.open().ready;await h.scan('CFG:CMD:CANCEL');
    assert(h.dialog.hidden);assert.equal(h.state.active_settlement_browser,null);assert.equal(h.state.active_command_dialog,null);
    assert.equal(h.reviews.length,0);assert.equal(h.calls.length,1);assert.equal(h.closes,1);
});

test('completed rows and counts are escaped; malformed page responses are not displayed',async()=>{
    const h=harness();h.respond=async request=>({message:{view:request.args.view,total:1,rows:[{name:'<img onerror=bad>',good_qty:5,stock_uom:'Nos',settlement_state:'Completed'}],has_next:false,next_cursor:null}});
    await h.open('History').ready;assert(!h.dialog.get_field('results').html.includes('<img'));
    h.respond=async()=>({message:[]});await h.scan('CFG:CMD:SETTLEMENT_REFRESH');
    assert.match(h.dialog.get_field('results').html,/Could not load/);
});

test('global entry defaults to Pending even for click events and History has an explicit shortcut',async()=>{
    const h=harness();const c=h.global.open({type:'click'});await c.ready;
    assert.equal(h.calls[0].args.view,'Pending');await h.global.command('CFG:CMD:SETTLEMENT_HISTORY');
    assert.equal(h.calls.at(-1).args.view,'History');
    c.dialog.hide();await h.global.command('CFG:CMD:SETTLEMENT_SEARCH');assert.equal(h.dialogs.length,1);
});

test('reopening after an employee switch retires the old loaded dialog and its results',async()=>{
    const h=harness(1);const old=h.global.open();await old.ready;
    assert(old.dialog.get_field('results').html.includes('RUN-1'));
    h.state.operator.employee='OTHER';const next=h.global.open();await next.ready;
    assert(old.dialog.hidden);assert.equal(old.dialog.get_field('results').html,'');
    assert.equal(h.state.active_settlement_browser,next);assert(!next.dialog.hidden);
});

test('all browser commands have global routing, catalogue entries, hook loading and help',()=>{
    const h=harness();const catalog=fs.readFileSync(path.join(root,'cfg_kanban/api/operator.py'),'utf8');
    const hook=fs.readFileSync(path.join(root,'cfg_kanban/hooks.py'),'utf8');
    const help=panel.slice(panel.indexOf('function show_scanner_help('),panel.indexOf('function show_scanner_help(')+30000);
    for(const name of h.api.COMMANDS){assert(panel.includes('"'+name+'"'));assert(catalog.includes('CFG:CMD:'+name));assert(help.includes(name));}
    assert(panel.includes('certificate_settlement_command("CFG:CMD:"+command)'));
    assert(hook.includes('/assets/cfg_kanban/js/certificate_settlements.js'));
});
