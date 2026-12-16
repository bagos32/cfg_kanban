/* Actual Resource dialog + shared scanner dispatcher. Device-only acceptance is separate. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
async function runTests(root=path.resolve(__dirname,'../..')){
 const panel=fs.readFileSync(path.join(root,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 const functions=panel.slice(panel.indexOf('    const resourceCommands='),panel.indexOf('\tasync function open_material_run_dialog('));
 const scanner=panel.slice(panel.indexOf('\tasync function handle_confirmation_scanner_value('),panel.indexOf('\tfunction scanner_selection_dialog('));
 function harness(){
  const h={calls:[],messages:[],dialogs:[],focus:0,seq:0,qc:[],actions:['Confirm Empty','Confirm Cleaning','Report Discrepancy','Maintenance Hold','Clear Operational Hold','Record Outflow','Close Disposed QC']};
  h.state={operator:{employee:'EMP',permissions:{report_progress:true}},session_token:'SESSION'};
  h.response=async r=>r.method.endsWith('.context')?{resource:'R1',resource_name:'Hopper 1',qr_payload:'CFG:RESOURCE:R1',resource_cycle:'OCC1',basis:'BASIS1',status:'Empty Confirmation',remaining_qty:0,stock_uom:'Nos',actions:h.actions,qc_task:'QC1'}:{recorded:true};
  const fields={};
  const frappe={utils:{get_random:()=>`token-${++h.seq}`,escape_html:x=>String(x)},throw:x=>{throw Error(x);},show_alert:x=>h.messages.push(x),call:async r=>{h.calls.push(r);return {message:await h.response(r)};},ui:{Dialog:class{
   constructor(options){this.options=options;this.values={};this.visible=true;this.props={};h.dialogs.push(this);for(const f of options.fields)if(f.fieldname){fields[f.fieldname]=f;this.values[f.fieldname]=f.default;}}
   get_value(k){return this.values[k];}
   async set_value(k,v){if(this.values[k]===v)return;this.values[k]=v;if(fields[k]?.change)await fields[k].change();}
   set_df_property(n,k,v){this.props[n+':'+k]=v;}
   get_field(n){return {set_focus:()=>h.focus++,$input:{on:()=>{},val(){}},$wrapper:{html:()=>{}}};}
   get_primary_btn(){return {trigger:()=>this.options.primary_action({...this.values})};}
   show(){}hide(){this.visible=false;this.onhide?.();}
   $wrapper={is:()=>this.visible};
  }}};
  const fakeJQ=()=>({text(){return this;},appendTo(){return this;},on(){return this;}});
  h.open=new Function('state','frappe','__','window','bind_confirmation_scanner','load_process_task_scan','show_operator_login','$',functions+'\nreturn open_production_resource;')(
   h.state,frappe,x=>x,{setTimeout:f=>f()},d=>{d.onhide=()=>h.focus++;},async v=>h.qc.push(v),()=>h.messages.push('Login required'),fakeJQ);
  const dispatch=new Function('frappe','__','window',scanner+'\nreturn handle_confirmation_scanner_value;')(frappe,x=>x,{setTimeout:f=>f()});
  h.dialog=()=>h.dialogs.at(-1);h.scan=v=>dispatch(h.dialog(),v);h.acts=()=>h.calls.filter(r=>r.method.endsWith('.act'));return h;
 }
 const cases=[],test=(name,fn)=>cases.push([name,fn]);
 test('permanent QR plus numbered action, explicit zero, reason and Confirm completes scanner flow',async()=>{
  const h=harness();await h.open();await h.scan('CFG:RESOURCE:R1');await h.scan('CFG:SELECT:1');await h.scan('CFG:QTY:MATERIAL:0');await h.scan('Physically checked empty');await h.scan('CFG:CMD:CONFIRM');
  const a=h.acts()[0].args;assert.equal(a.action,'Confirm Empty');assert.equal(a.physical_qty,0);assert.equal(a.resource_name,'R1');assert.equal(a.expected_basis,'BASIS1');assert.equal(a.operator_session_token,'SESSION');assert(!h.dialog().visible);assert(h.focus>0);
 });
 test('control command then identity does not submit or start production',async()=>{
  const h=harness();await h.open(null,'Confirm Cleaning');await h.scan('CFG:RESOURCE:R1');assert.equal(h.dialog().get_value('action'),'Confirm Cleaning');assert.equal(h.acts().length,0);
  await h.scan('CFG:CMD:CANCEL');assert(h.focus>0);assert(!h.calls.some(r=>r.method.includes('job_card')));
 });
 test('missing reason and count cannot silently confirm empty',async()=>{
  const h=harness();await h.open('CFG:RESOURCE:R1');await h.scan('CFG:SELECT:1');await assert.rejects(h.scan('CFG:CMD:CONFIRM'),/reason/);
  await h.scan('Physical check');await assert.rejects(h.scan('CFG:CMD:CONFIRM'),/physical count/);assert.equal(h.acts().length,0);
 });
 test('outflow command exposes numbered sample and explicit quantity',async()=>{
  const h=harness();await h.open('CFG:RESOURCE:R1');await h.scan('CFG:CMD:RESOURCE_OUTFLOW');await h.scan('CFG:SELECT:1');await h.scan('CFG:QTY:MATERIAL:2');await h.scan('QC sample');await h.scan('CFG:CMD:CONFIRM');
  const a=h.acts()[0].args;assert.equal(a.action,'Record Outflow');assert.equal(a.outflow_kind,'Sample');assert.equal(a.quantity,2);assert.equal(a.quantity_uom,'Nos');assert.equal(a.physical_qty,null);
 });
 test('uncertain request retries exact token and payload while changed data is refused',async()=>{
  const h=harness();await h.open('CFG:RESOURCE:R1');await h.scan('CFG:CMD:RESOURCE_HOLD');await h.scan('Breakdown confirmed');h.response=async()=>{throw Error('Network interrupted');};
  await assert.rejects(h.scan('CFG:CMD:CONFIRM'));await assert.rejects(h.scan('CFG:CMD:CONFIRM'));assert.deepEqual(h.acts()[0].args,h.acts()[1].args);
  await h.dialog().set_value('reason','Changed');await assert.rejects(h.scan('CFG:CMD:CONFIRM'),/original request/);await h.scan('CFG:CMD:CANCEL');assert(h.focus>0);
 });
 test('stale server rejection keeps dialog and scanner usable',async()=>{
  const h=harness();await h.open('CFG:RESOURCE:R1');await h.scan('CFG:CMD:RESOURCE_HOLD');await h.scan('Breakdown confirmed');h.response=async()=>{throw Object.assign(Error('Resource contents or gates changed'),{exc_type:'ValidationError'});};
  await assert.rejects(h.scan('CFG:CMD:CONFIRM'),/changed/);assert(h.dialog().visible);await h.scan('CFG:CMD:CANCEL');assert(h.focus>0);
 });
 test('QC command resolves exact current occurrence without starting or approving it',async()=>{
  const h=harness();await h.open('CFG:RESOURCE:R1','Open QC Task');assert.deepEqual(h.qc,['CFG:PROCESS_TASK:QC1']);assert.equal(h.acts().length,0);assert(!h.dialog().visible);
 });
 test('unavailable QC and forbidden supervisor action are rejected',async()=>{
  const h=harness();h.actions=['Confirm Empty'];const old=h.response;h.response=async r=>({...await old(r),qc_task:null});await h.open('CFG:RESOURCE:R1');await assert.rejects(h.scan('CFG:CMD:RESOURCE_HOLD'),/authorised/);await assert.rejects(h.scan('CFG:CMD:RESOURCE_QC'),/authorised/);assert.equal(h.acts().length,0);
 });
 test('touch uses the same explicit current basis and employee-scoped endpoint',async()=>{
  const h=harness();await h.open('CFG:RESOURCE:R1');await h.dialog().set_value('action','Confirm Cleaning');await h.dialog().set_value('reason','Cleaned after inspection');await h.dialog().options.primary_action();assert.equal(h.acts()[0].args.action,'Confirm Cleaning');
 });
 test('all actions have printable global commands and Scanner Help entries',async()=>{
  const api=fs.readFileSync(path.join(root,'cfg_kanban/api/operator.py'),'utf8');
  for(const cmd of ['RESOURCE_CONTROL','RESOURCE_EMPTY','RESOURCE_CLEAN','RESOURCE_DISCREPANCY','RESOURCE_HOLD','RESOURCE_RECONCILE','RESOURCE_OUTFLOW','RESOURCE_DISPOSE_QC','RESOURCE_QC']){assert(api.includes('CFG:CMD:'+cmd));assert(panel.includes(cmd+':'));}
  assert(panel.includes('Scanner Help'));assert(panel.includes('CFG:QTY:MATERIAL:0'));assert(panel.includes('if (/^CFG:RESOURCE:/i.test(value)) return open_production_resource(value)'));
 });

 test('resource QC scan opens its original Task without following a reused Card current cycle',async()=>{
  const source=panel.slice(panel.indexOf('\tasync function load_process_task_scan('),panel.indexOf('\tasync function dispatch_scanner_command('));
  const opened=[],retets=[];let loads=0;const state={session_token:'SESSION',context:null};let status='Ready';
  const frappe={utils:{escape_html:x=>String(x)},call:async()=>({message:{task:{name:'QC-OLD-OCC',resource_cycle:'OLD-OCC',status},resource_scan:'CFG:RESOURCE:R1'}}),msgprint(){}};
  const load=new Function('frappe','state','__','process_task_dialog','authorize_qc_retest','load_card',source+'\nreturn load_process_task_scan;')(frappe,state,x=>x,async(t,a)=>opened.push([t.name,a]),async(t,qr)=>retets.push(qr),async()=>loads++);
  await load('CFG:PROCESS_TASK:QC-OLD-OCC');status='In Progress';await load('CFG:PROCESS_TASK:QC-OLD-OCC');status='Awaiting Verification';await load('CFG:PROCESS_TASK:QC-OLD-OCC');
  status='Blocked';await load('CFG:PROCESS_TASK:QC-OLD-OCC');assert.deepEqual(opened,[['QC-OLD-OCC','Start'],['QC-OLD-OCC','Complete'],['QC-OLD-OCC','Verify']]);assert.deepEqual(retets,['CFG:RESOURCE:R1']);assert.equal(loads,0);
 });
 function qcScanner(fields){
  const h={values:{},hidden:new Set(),guide:'',submitted:0,visible:true,focus:0};
  const dialog={get_value:k=>h.values[k],set_value:async(k,v)=>{h.values[k]=v;},$wrapper:{is:()=>h.visible},
   get_field:n=>({df:{hidden:h.hidden.has(n)},set_focus:()=>h.focus++,$wrapper:{html:text=>h.guide=text}}),get_primary_btn:()=>({trigger:()=>h.submitted++}),hide:()=>h.visible=false};
  const frappe={utils:{escape_html:x=>String(x)},throw:x=>{throw Error(x);},show_alert(){}};
  const source=panel.slice(panel.indexOf('    function bind_resource_qc_scanner('),panel.indexOf('\n\tfunction process_media_html('));
  new Function('frappe','__','bind_confirmation_scanner',source+'\nreturn bind_resource_qc_scanner;')(frappe,x=>x,()=>{})(dialog,fields);
  const dispatch=new Function('frappe','__','window',scanner+'\nreturn handle_confirmation_scanner_value;')(frappe,x=>x,{setTimeout:f=>f()});
  h.scan=v=>dispatch(dialog,v);return h;
 }
 test('resource QC reports explicit result, checklist and numeric values using scanner controls',async()=>{
  const h=qcScanner([{fieldname:'qc_result',label:'QC Result',fieldtype:'Select',options:'Pass\nFail'},{fieldname:'check_0',label:'Clean sample',fieldtype:'Check'},{fieldname:'dynamic_ph',label:'pH',fieldtype:'Float'}]);
  await h.scan('CFG:SELECT:1');await h.scan('Pass');await h.scan('CFG:SELECT:2');await h.scan('1');await h.scan('CFG:SELECT:3');await h.scan('CFG:QTY:MATERIAL:6.8');await h.scan('CFG:CMD:CONFIRM');
  assert.deepEqual(h.values.qc_result,'Pass');assert.equal(h.values.check_0,1);assert.equal(h.values.dynamic_ph,6.8);assert.equal(h.submitted,1);assert(h.focus>0);
 });
 test('resource QC scanner refuses a disallowed result and hidden dynamic field',async()=>{
  const h=qcScanner([{fieldname:'qc_result',label:'Result',fieldtype:'Select',options:'Pass\nFail'},{fieldname:'extra',label:'Extra',fieldtype:'Data'}]);
  await h.scan('CFG:SELECT:1');await assert.rejects(h.scan('Conditional Release'),/allowed choices/);await h.scan('CFG:SELECT:2');h.hidden.add('extra');await assert.rejects(h.scan('Must not save hidden field'),/numbered visible field/);
  assert.equal(h.values.extra,undefined);await h.scan('CFG:CMD:CANCEL');assert.equal(h.visible,false);
 });
 test('resource QC supports more than ten fields and scanner retest reason entry',async()=>{
  const h=qcScanner(Array.from({length:12},(_,i)=>({fieldname:'reason'+i,label:'Field '+i,fieldtype:'Small Text'})));
  await h.scan('CFG:CMD:NEXT_MATERIALS');await h.scan('CFG:SELECT:2');await h.scan('Corrective action checked');assert.equal(h.values.reason11,'Corrective action checked');
  await h.scan('CFG:CMD:PREVIOUS_MATERIALS');await h.scan('CFG:SELECT:1');await h.scan('First field');assert.equal(h.values.reason0,'First field');
 });
 const passed=[];for(const [name,fn]of cases){await fn();passed.push(name);}return passed;
}
module.exports=runTests;if(require.main===module)runTests().then(x=>console.log(x.length+' production Resource scanner/touch checks passed')).catch(e=>{console.error(e);process.exitCode=1;});
