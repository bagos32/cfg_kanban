/* Actual readout/state/dispatch functions. Real DOM geometry is checked separately. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
const panel = fs.readFileSync(path.join(root, 'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
const code = panel.slice(panel.indexOf('\tfunction material_run_feedback('), panel.indexOf('\tfunction cancel_open_material_run('));
const ui = new Function('__', code + '\nreturn {view:material_run_coach_state,feedback:material_run_feedback};')(text=>text);
const handler = panel.slice(panel.indexOf('\tasync function handle_confirmation_scanner_value('), panel.indexOf('\tfunction scanner_selection_dialog('));
function fixture() {
    const context = {operation:'Pack',boundary_required:true,hopper_mode:'None',material_rules:[
        {rule_row:'A',item_code:'BAG-A',stock_uom:'Nos'}, {rule_row:'B',item_code:'BAG-B',stock_uom:'Nos'}]};
    const dialog = {values:{output_serial_boundary:''},cfg_material_sources:{},get_value(name){return this.values[name];}};
    return {context,dialog,view:()=>ui.view(dialog,context)};
}
test('ambiguous operation remains an explicit numbered choice',()=>{
    const {dialog}=fixture();assert.equal(ui.view(dialog,null).next.kind,'choice');
});
test('required boundary is shown without changing readiness or sources',()=>{
    const f=fixture();assert.equal(f.view().next.kind,'boundary');assert.equal(f.view().ready,false);
    assert.deepEqual(f.dialog.cfg_material_sources,{});
});
test('quantity then source and source then quantity keep the existing parser state',()=>{
    const f=fixture();f.dialog.values.output_serial_boundary='3850';
    assert.equal(f.view().next.kind,'quantity');
    f.dialog.cfg_active_material_rule='A';f.dialog.cfg_material_sources.A={qty:50};
    assert.equal(f.view().next.kind,'tag');
    f.dialog.cfg_material_sources.A={qty:0,scan_value:'TAG-A',preview:{source_visible_code:'TAG-A'}};
    assert.equal(f.view().next.kind,'quantity');
});
test('explicitly selected out-of-order Item stays the next scan target',()=>{
    const f=fixture();f.dialog.cfg_active_material_rule='B';
    assert.equal(f.view().next.detail,'BAG-B · Nos');
    f.dialog.cfg_capture_boundary=true;assert.equal(f.view().next.kind,'boundary');
});
test('unassigned captured quantity asks for a source rather than guessing a material',()=>{
    const f=fixture();f.dialog.cfg_pending_material_qty=25;
    assert.equal(f.view().next.kind,'tag');assert(!f.view().next.detail.includes('BAG-A'));
});
test('reselecting an already checked material cues its editable quantity',()=>{
    const f=fixture();f.dialog.cfg_active_material_rule='A';
    f.dialog.cfg_material_sources.A={qty:50,validated:true,scan_value:'TAG-A'};
    assert.equal(f.view().next.kind,'quantity');assert.equal(f.view().next.detail,'BAG-A · Nos');
});
test('Hopper destination and source modes retain distinct physical cues',()=>{
    const f=fixture();f.dialog.values.output_serial_boundary='100';f.context.hopper_mode='Fill Hopper';
    assert.equal(f.view().next.title,'Scan destination Hopper');
    f.context.hopper_mode='Consume Hopper';assert.equal(f.view().next.title,'Scan source Hopper');
});
test('checked inputs ask for Confirm without implying posted ERP or started operation',()=>{
    const f=fixture();f.dialog.values.output_serial_boundary='100';
    for(const key of ['A','B'])f.dialog.cfg_material_sources[key]={qty:5,validated:true};
    assert.equal(f.view().next.title,'Scan Confirm');assert.equal(f.view().ready,true);
    assert.match(f.view().next.detail,/Final stock, FEFO and certificate checks/);
});
test('checking is amber and does not overwrite the last accepted feedback',()=>{
    const f=fixture();ui.feedback(f.dialog,'success','Bag label captured','3850');
    const saved={...f.dialog.cfg_material_run_feedback};f.dialog.cfg_material_run_checking=true;
    assert.equal(f.view().feedback.tone,'checking');assert.equal(f.view().next.kind,'wait');
    assert.deepEqual(f.dialog.cfg_material_run_feedback,saved);
    f.dialog.cfg_material_run_checking=false;assert.equal(f.view().feedback.title,'Bag label captured');
});
test('server failure and uncertain confirmation remain visible and retain original retry data',()=>{
    const f=fixture();ui.feedback(f.dialog,'error','Confirmation not completed','Network result unknown');
    f.dialog.cfg_material_run_pending_request={event_token:'EXACT-RETRY',material_draws:'original'};
    assert.equal(f.view().feedback.tone,'error');assert.equal(f.view().next.title,'Retry original Confirm');
    assert.equal(f.dialog.cfg_material_run_pending_request.event_token,'EXACT-RETRY');
    f.context.open_run={name:'RUN-A'};assert.equal(f.view().next.kind,'cancel');
});
test('all four scroll scans retain evidence, armed input and feedback without physical scan calls',async()=>{
    const events=[];let dom='old';const f=fixture();
    Object.assign(f.dialog,{cfg_material_run_dialog:true,cfg_capture_boundary:true,cfg_pending_material_qty:50,
        cfg_material_run_feedback:{tone:'error',title:'Rejected',detail:'Exact warehouse mismatch'},
        $wrapper:{is:()=>true},get_field:()=>({$input:{val:value=>dom=value},set_focus:()=>events.push('legacy focus')}),
        set_value:async(key,value)=>f.dialog.values[key]=value,cfg_focus_scanner:()=>events.push('stable focus'),
        cfg_material_run_scroll:direction=>events.push(direction),cfg_raw_scanner_handler:()=>assert.fail('Scroll reached source classification')});
    const scan=new Function('frappe','__','window',handler+'\nreturn handle_confirmation_scanner_value;')(
        {show_alert:()=>assert.fail('Scroll created an alert')},text=>text,{setTimeout:fn=>fn()});
    const evidence=JSON.stringify({boundary:f.dialog.values.output_serial_boundary,armed:f.dialog.cfg_capture_boundary,
        quantity:f.dialog.cfg_pending_material_qty,feedback:f.dialog.cfg_material_run_feedback});
    for(const direction of ['UP','DOWN','TOP','BOTTOM'])await scan(f.dialog,'CFG:CMD:SCROLL_'+direction);
    assert.equal(dom,'');assert.deepEqual(events.filter(v=>v!=='stable focus'),['up','down','top','bottom']);
    assert.equal(JSON.stringify({boundary:f.dialog.values.output_serial_boundary,armed:f.dialog.cfg_capture_boundary,
        quantity:f.dialog.cfg_pending_material_qty,feedback:f.dialog.cfg_material_run_feedback}),evidence);
});
test('global scroll routing uses the open Material Run and refuses unrelated screens',async()=>{
    const state={active_command_dialog:{cfg_material_run_dialog:true,$wrapper:{is:()=>true}}},calls=[];
    const dispatch=panel.slice(panel.indexOf('\tasync function dispatch_scanner_command('),panel.indexOf('\tfunction run_context_execution_action('));
    const route=new Function('state','window','handle_confirmation_scanner_value','scanner_command_message','__',
        dispatch+'\nreturn dispatch_scanner_command;')(state,{},async(dialog,value)=>calls.push(value),message=>calls.push(message),text=>text);
    assert.equal(await route('CFG:CMD:SCROLL_DOWN'),true);assert.equal(calls[0],'CFG:CMD:SCROLL_DOWN');
    state.active_command_dialog=null;await route('CFG:CMD:SCROLL_TOP');assert.match(calls[1],/Open Start Material Run/);
});
test('print catalogue, Help and expanded native fields retain their command contracts',()=>{
    const api=fs.readFileSync(path.join(root,'cfg_kanban/api/operator.py'),'utf8');
    for(const direction of ['UP','DOWN','TOP','BOTTOM']){
        assert(api.includes('CFG:CMD:SCROLL_'+direction));assert(panel.includes('CFG:CMD:SCROLL_'+direction));
    }
    assert(panel.includes('input.focus({preventScroll:true})'));
    assert(panel.includes('content.insertBefore(coach, body)'));assert(panel.includes('footer.prepend(dock)'));
    assert(!code.includes('<details'));assert(!code.includes('<summary'));
    assert(panel.includes('pending.catch(() => { dialog.cfg_focus_scanner?.(); })'));
});
