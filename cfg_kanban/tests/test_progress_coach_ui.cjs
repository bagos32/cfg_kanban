/* Actual Progress form, scanner and conditions on isolated native-control adapters. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const repo=path.resolve(__dirname,'../..');
const panel=fs.readFileSync(process.env.CFG_PROGRESS_PANEL||path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
function fragment(name){const match=new RegExp('^([ \\t]+)(?:async )?function '+name+'\\(','m').exec(panel);assert(match,name);const rest=panel.slice(match.index),next=new RegExp('\\n'+match[1]+'(?:async )?function ').exec(rest.slice(match[0].length));return next?rest.slice(0,match[0].length+next.index):rest;}
const names=['progress_feedback','progress_visible_checks','progress_check_issues','progress_coach_state','refresh_progress_coach','mount_progress_coach',
 'progress_scan_value','handle_progress_check_scan','progress_check_command','progress_scan_is_local','progress_is_foreground','progress_scan_input','handle_progress_scan','progress_dialog',
 'dialog_field','configure_dynamic_visibility','visible_dynamic_definitions','parse_visible_condition','parse_condition_value','evaluate_visible_condition','condition_truthy',
 'refresh_progress_material_guide','handle_progress_material_quantity','apply_scanned_quantity','submit_active_progress','cancel_active_dialog','focus_progress_scanner',
 'mount_material_run_coach','material_run_error_message'];
function harness({type='Production',definitions=[],materials=[],reject=true}={}){
 const h={calls:[],alerts:[],focus:0,loaded:[],timers:[],forwarded:[],sequence:0};
 const state={operator:{employee:'EMP',permissions:{report_progress:true,report_reject:reject}},session_token:'TOKEN',context:{card:{name:'CARD',qr_code:'QR',card_type:type},cycle:{name:'CYCLE'}}};
 const tr=(text,args)=>String(text).replace(/\{(\d+)\}/g,(_,i)=>args?.[i]??'{'+i+'}');
 h.form={fields:definitions,material_choices:materials,execution:{name:'EXEC',operation:'Packing'}};
 h.respond=async request=>request.method.endsWith('get_execution_form')?{message:h.form}:{message:{name:'PROGRESS'}};
 class Dialog{
  constructor(options){this.options=options;this.values={};this.fields={};this.visible=false;this.$wrapper={is:()=>this.visible,on:()=>this.$wrapper,off:()=>this.$wrapper};
   for(const df of options.fields)if(df.fieldname){const field={df,html:'',$wrapper:{html:value=>field.html=value},$input:{val(value){if(arguments.length){field.dom=value;return this;}return field.dom;},attr(){return this;},on(){return this;}},grid:{refresh(){}}};
    field.set_focus=()=>h.focus++;this.fields[df.fieldname]=field;this.values[df.fieldname]=df.data?structuredClone(df.data):df.default??(df.fieldtype==='Check'?0:'');}
   this.primary={trigger:()=>options.primary_action(this.get_values()),prop:(name,value)=>{h.primary_disabled=value;return this.primary;}};h.dialog=this;
  }
  get_field(name){return this.fields[name];}get_value(name){return this.values[name];}get_values(){return {...this.values};}
  async set_value(name,value){if(h.setDelay)await h.setDelay(name,value);this.values[name]=value;}
  set_df_property(name,key,value){this.fields[name].df[key]=value;}
  get_primary_btn(){return this.primary;}show(){this.visible=true;}hide(){this.visible=false;this.onhide?.();}
 }
 const frappe={session:{user:'terminal'},get_route:()=>['kanban-operator'],utils:{get_random:()=>String(++h.sequence),escape_html:value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;')},ui:{Dialog},
  call:async request=>{h.calls.push(structuredClone(request));return h.respond(request);},show_alert:value=>h.alerts.push(value),msgprint:message=>h.alerts.push(message)};
 const api=new Function('state','frappe','__','window','load_card','focus_scanner','scanner_command_message','process_scan',names.map(fragment).join('\n')+'\nreturn {open:progress_dialog,view:progress_coach_state,scan:handle_progress_scan,input:progress_scan_input,parse:progress_scan_value,focus:focus_progress_scanner};')(
  state,frappe,tr,{setTimeout:fn=>h.timers.push(fn)},async token=>h.loaded.push(token),()=>h.focus++,message=>h.alerts.push(message),async value=>h.forwarded.push(value));
 h.api=api;h.state=state;h.active=()=>state.active_progress_dialog;h.open=()=>api.open({name:'EXEC',operation:'Packing'});h.scan=value=>api.scan(h.active(),value);
 h.flush=()=>{for(const fn of h.timers.splice(0))fn();};h.view=()=>api.view(h.active());return h;
}
const requiredCheck={field_key:'qc',label:'QC verified',field_type:'Check',mandatory:1};
test('Production and Process Cards share pinned Progress guidance and original reporting API',async()=>{
 for(const type of ['Physical Batch Card','Process Card']){
  const h=harness({type});await h.open();assert.equal(h.view().next.kind,'quantity');
  await h.scan('CFG:QTY:GOOD:50');assert.deepEqual(h.view().totals,{good:50,reject:0});assert.equal(h.view().next.kind,'confirm');
  await h.scan('CFG:CMD:CONFIRM');assert.equal(h.dialog.visible,false);assert.equal(h.calls[1].method,'cfg_kanban.api.operator.submit_progress');
  assert.equal(h.calls[1].args.good_qty,50);assert.equal(h.calls[1].args.operator_session_token,'TOKEN');assert.deepEqual(h.loaded,['QR']);
 }
});
test('rapid repeated Good/Reject additions serialize and permitted subtraction keeps zero floor',async()=>{
 const h=harness();await h.open();h.setDelay=async()=>new Promise(resolve=>setTimeout(resolve,2));
 await Promise.all([h.scan('CFG:QTY:GOOD:+1'),h.scan('CFG:QTY:GOOD:+1'),h.scan('CFG:QTY:GOOD:+1')]);
 assert.equal(h.dialog.get_value('good_qty'),3);await h.scan('CFG:QTY:REJECT:+2');await h.scan('CFG:QTY:GOOD:-10');
 assert.equal(h.dialog.get_value('good_qty'),0);assert.equal(h.dialog.get_value('reject_qty'),2);assert.equal(h.view().feedback.title,'Quantity captured');
});
test('read-only Reject cannot be changed and does not borrow other field permissions',async()=>{
 const h=harness({reject:false});await h.open();await h.scan('CFG:QTY:REJECT:+1');
 assert.equal(h.dialog.get_value('reject_qty'),0);assert.equal(h.view().feedback.tone,'error');assert.equal(h.calls.length,1);
});
test('operation-check scanner captures required checkbox without submitting or auto-approving',async()=>{
 const h=harness({definitions:[requiredCheck]});await h.open();await h.scan('CFG:QTY:GOOD:5');
 assert.equal(h.view().next.title,'Complete operation check');await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls.length,1);
 await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:1');assert.equal(h.view().next.title,'Scan Yes or No');
 await h.scan('CFG:CMD:PROGRESS_NO');assert.equal(h.dialog.get_value('dynamic_qc'),0);assert.equal(h.view().feedback.tone,'error');
 await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:PROGRESS_YES');
 assert.equal(h.view().next.kind,'confirm');assert.equal(h.calls.length,1);await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls[1].args.values[0].value,1);
});
test('conditional checks stay hidden/unrequired until their configured condition is true',async()=>{
 const h=harness({definitions:[{field_key:'needs',label:'Extra check',field_type:'Check'},
  {field_key:'extra',label:'Reference',field_type:'Data',mandatory:1,visible_condition:'needs == 1'}]});
 await h.open();assert.equal(h.dialog.get_field('dynamic_extra').df.hidden,true);
 await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:1');await h.scan('1');
 assert.equal(h.dialog.get_field('dynamic_extra').df.hidden,false);assert.equal(h.dialog.get_field('dynamic_extra').df.reqd,true);
 await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:2');await h.scan('REF-1');
 await h.scan('CFG:QTY:GOOD:3');await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls[1].args.values.length,2);
});
test('numbered operation-check pages and Select option pages do not edit material rows',async()=>{
 const definitions=Array.from({length:12},(_,i)=>({field_key:'check'+i,label:'Check '+i,field_type:i===10?'Select':'Data',options:i===10?Array.from({length:12},(_,n)=>'VALUE-'+n).join('\n'):''}));
 const h=harness({definitions,materials:[{rule_row:'M',item_code:'MATERIAL',stock_uom:'Kg',qty:0}]});await h.open();
 await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:CMD:NEXT_MATERIALS');await h.scan('CFG:SELECT:1');
 await h.scan('CFG:CMD:NEXT_MATERIALS');await h.scan('CFG:SELECT:2');assert.equal(h.dialog.get_value('dynamic_check10'),'VALUE-11');
 assert.equal(h.dialog.get_value('actual_materials')[0].qty,0);
});
test('existing material selection, BOM zero semantics and UOM remain separate from check fields',async()=>{
 const materials=Array.from({length:12},(_,i)=>({rule_row:'M'+i,item_code:'ITEM'+i,stock_uom:i===10?'Kg':'Nos',qty:0}));
 const h=harness({materials,definitions:[{field_key:'memo',label:'Memo',field_type:'Data'}]});await h.open();
 await h.scan('CFG:QTY:MATERIAL:5');assert(h.dialog.get_value('actual_materials').every(row=>row.qty===0));
 await h.scan('CFG:CMD:NEXT_MATERIALS');await h.scan('CFG:SELECT:1');await h.scan('CFG:QTY:MATERIAL:5');await h.scan('CFG:QTY:MATERIAL:+2');
 await h.scan('CFG:QTY:GOOD:10');await h.scan('CFG:CMD:CONFIRM');assert.deepEqual(h.calls[1].args.material_usage,{M10:7});
});
test('date/numeric parsing rejects malformed values and leaves captured values unchanged',async()=>{
 const h=harness({definitions:[{field_key:'day',label:'Date',field_type:'Date',mandatory:1}]});await h.open();
 await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:1');await h.scan('2027-02-30');assert.equal(h.dialog.get_value('dynamic_day'),'');
 assert.equal(h.view().feedback.tone,'error');await h.scan('2027-02-28');assert.equal(h.dialog.get_value('dynamic_day'),'2027-02-28');
 assert.throws(()=>h.api.parse({field_type:'Float'},'Infinity'));assert.throws(()=>h.api.parse({field_type:'Int'},'1.5'));
});
test('configured limits and read-only checks remain active and read-only rows are not scanner-selectable',async()=>{
 const h=harness({definitions:[{field_key:'locked',label:'Locked',field_type:'Data',read_only:1,default_value:'FIXED'},
  {field_key:'reading',label:'Reading',field_type:'Float',mandatory:1,min_value:10,max_value:20}]});await h.open();
 await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:1');await h.scan('5');
 assert.equal(h.dialog.get_value('dynamic_locked'),'FIXED');assert.equal(h.view().feedback.tone,'error');
 await h.scan('CFG:QTY:GOOD:2');await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls.length,1);
});
test('rejected progress stays open with full diagnostics and captured input for correction',async()=>{
 const h=harness();await h.open();await h.scan('CFG:QTY:GOOD:5');
 h.respond=async()=>{throw {responseJSON:{exc_type:'ValidationError',_server_messages:JSON.stringify([JSON.stringify({message:'Warehouse &lt;denial&gt; <b>review</b>'})])}};};
 await h.scan('CFG:CMD:CONFIRM');assert.equal(h.dialog.visible,true);assert.equal(h.active().uncertain,false);assert.equal(h.view().feedback.tone,'error');
 assert(h.dialog.get_field('progress_validation').html.includes('Warehouse'));assert.equal(h.dialog.get_value('good_qty'),5);
 assert.equal(h.dialog.get_field('scanner_command').df.read_only,undefined);assert.equal(h.primary_disabled,false);
 assert.equal(h.dialog.get_field('good_qty').df.read_only,0);
});
test('unknown submit outcome freezes resubmission but keeps Cancel/scroll usable',async()=>{
 const h=harness();await h.open();await h.scan('CFG:QTY:GOOD:5');h.respond=async()=>{throw Error('Connection lost');};
 await h.scan('CFG:CMD:CONFIRM');assert.equal(h.active().uncertain,true);assert.equal(h.primary_disabled,true);
 assert.equal(h.view().next.kind,'cancel');await h.scan('CFG:CMD:CONFIRM');await h.scan('CFG:QTY:GOOD:+1');assert.equal(h.calls.length,2);
 assert.equal(h.dialog.get_value('good_qty'),5);await h.scan('CFG:CMD:CANCEL');assert.equal(h.dialog.visible,false);
});
test('double Confirm while submitting sends once, and view-only scroll does not wait for posting',async()=>{
 const h=harness();await h.open();await h.scan('CFG:QTY:GOOD:4');let release;h.respond=()=>new Promise(resolve=>release=resolve);
 const first=h.scan('CFG:CMD:CONFIRM');await new Promise(resolve=>setTimeout(resolve,0));assert.equal(h.view().feedback.tone,'checking');
 const scroll=[];h.active().coach={scroll:direction=>scroll.push(direction),focus(){},render(){},destroy(){}};
 await h.scan('CFG:CMD:SCROLL_DOWN');assert.deepEqual(scroll,['down']);const second=h.scan('CFG:CMD:CONFIRM');
 release({message:{name:'P'}});await Promise.all([first,second]);assert.equal(h.calls.length,2);
});
test('scrolling retains selected check, material quantity and last feedback',async()=>{
 const h=harness({definitions:[requiredCheck]});await h.open();await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:1');
 const active=h.active(),before={field:active.capture_field,mode:active.scan_mode,feedback:{...active.feedback}},moves=[];
 active.coach={scroll:direction=>moves.push(direction),focus(){}};
 for(const direction of ['DOWN','UP','TOP','BOTTOM'])await h.scan('CFG:CMD:SCROLL_'+direction);
 assert.deepEqual({field:active.capture_field,mode:active.scan_mode,feedback:active.feedback},before);assert.deepEqual(moves,['down','up','top','bottom']);assert.equal(h.calls.length,1);
});
test('Help/global commands are forwarded instead of being recorded as a selected check value',async()=>{
 const h=harness({definitions:[{field_key:'note',label:'Note',field_type:'Data'}]});await h.open();await h.scan('CFG:CMD:PROGRESS_CHECKS');await h.scan('CFG:SELECT:1');
 await h.api.input(h.active(),'CFG:CMD:HELP');assert.deepEqual(h.forwarded,['CFG:CMD:HELP']);assert.equal(h.dialog.get_value('dynamic_note'),'');
});
test('old timers and reads cannot rearm or submit for another Card/Employee/browser context',async()=>{
 const h=harness();await h.open();const old=h.active();h.state.operator.employee='OTHER';h.flush();assert.equal(h.focus,0);
 await h.api.scan(old,'CFG:CMD:CONFIRM');assert.equal(h.dialog.visible,false);assert.equal(h.calls.length,1);
 const later=harness();let release;later.respond=()=>new Promise(resolve=>release=resolve);const opening=later.open();later.state.context.card.name='OTHER';release({message:later.form});await opening;assert.equal(later.dialog,undefined);
});
test('print catalogue and shared layout include scanner controls without collapsed details',()=>{
 const api=fs.readFileSync(path.join(repo,'cfg_kanban/api/operator.py'),'utf8');
 for(const name of ['PROGRESS_CHECKS','PROGRESS_MATERIALS','PROGRESS_YES','PROGRESS_NO'])assert(api.includes('CFG:CMD:'+name));
 assert(panel.includes('mount_material_run_coach(active.dialog, same_owner)'));assert(!fragment('progress_dialog').includes('<details'));
});
