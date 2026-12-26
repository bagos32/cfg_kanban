/* Offline execution of the actual receipt dialog and scanner handlers. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
async function runTests(root=path.resolve(__dirname,'../..')) {
 const panel=fs.readFileSync(path.join(root,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 const dialogCode=panel.slice(panel.indexOf('\tfunction manufacture_receipt_dialog('),panel.indexOf('\tfunction bind_confirmation_scanner('));
 const scannerCode=panel.slice(panel.indexOf('\tasync function handle_confirmation_scanner_value('),panel.indexOf('\tfunction scanner_selection_dialog('));
 const fieldsCode=panel.slice(panel.indexOf('\tfunction material_confirmation_fields('),panel.indexOf('\tfunction production_material_dialog('));
 const configureCode=panel.slice(panel.indexOf('\tfunction configure_material_confirmation_scanner('),panel.indexOf('\tfunction material_table_column_command('));
 function harness() {
  const h={calls:[],focus:0,messages:[],alerts:[]};
  h.flow={cycle:'CYCLE',mode:'Skip WIP Transfer',remaining_output_qty:5,output_warehouse:'Finished',
   manufacture_posting_mode:'Create Draft for Tag / Batch Review',materials:[
    {item_code:'RAW',source_warehouse:'Store',manufacture_pending_qty:2},
    {item_code:'BAG',source_warehouse:'Store',manufacture_pending_qty:5}],
   material_run_receipt_actuals:[{item_code:'RAW',source_warehouse:'Store',stock_uom:'Kg',used_qty:3,settled_qty:3,pending_qty:0}]};
  h.respond=async()=>({message:{stock_entry:'RECEIPT'}});
  const frappe={utils:{escape_html:value=>String(value),get_random:()=>'TOKEN'},
   call:async request=>{h.calls.push(request);return h.respond(request);},show_alert:value=>h.alerts.push(value),msgprint:value=>h.messages.push(value),ui:{Dialog:class {
    constructor(options){h.dialog=this;this.options=options;this.values={};this.fields={};this.visible=true;
     for(const field of options.fields)if(field.fieldname){
      this.values[field.fieldname]=field.fieldtype==='Table'?field.data:field.default;
      this.fields[field.fieldname]={set_focus:()=>h.focus++,$wrapper:{html:value=>{this.guide=value;}},grid:{df:field,refresh:()=>{}}};
     }
     this.$wrapper={is:()=>this.visible};}
    get_value(key){return this.values[key];}
    set_value(key,value){this.values[key]=value;return Promise.resolve();}
    get_field(key){return this.fields[key];}
    get_primary_btn(){return {trigger:()=>this.options.primary_action({...this.values})};}
    show(){}
    hide(){this.visible=false;if(this.onhide)this.onhide();}
   }}};
  const state={session_token:'SESSION',context:{card:{qr_code:'CARD'}}};
  const bind=dialog=>{h.dialog=dialog;state.active_command_dialog=dialog;};
  h.fields=new Function('__',fieldsCode+'\nreturn material_confirmation_fields;')(value=>value);
  const configure=new Function('frappe','__','state','bind_confirmation_scanner',configureCode+'\nreturn configure_material_confirmation_scanner;')(frappe,value=>value,state,bind);
  h.open=new Function('frappe','__','material_confirmation_fields','restore_scanner_focus','bind_confirmation_scanner','configure_material_confirmation_scanner','state','load_card','window',dialogCode+'\nreturn manufacture_receipt_dialog;')(
   frappe,value=>value,h.fields,()=>h.focus++,bind,configure,state,async()=>{}, {setTimeout:fn=>fn()});
  const scan=new Function('frappe','__','window',scannerCode+'\nreturn handle_confirmation_scanner_value;')(frappe,value=>value,{setTimeout:fn=>fn()});
  h.scan=value=>scan(h.dialog,value);return h;
 }
 const cases=[];const test=(name,fn)=>cases.push([name,fn]);
 test('unused tracked BOM residual is absent from editable confirmation',async()=>{
  const h=harness();h.open(h.flow,true);
  assert.deepEqual(h.dialog.values.materials.map(row=>row.item_code),['BAG']);
  assert(h.dialog.options.fields.some(field=>String(field.options).includes('Unused BOM balances remain in stock')));
  await h.scan('CFG:CMD:CONFIRM');assert.deepEqual(h.calls[0].args.lines,[{item_code:'BAG',source_warehouse:'Store',qty:5}]);
  assert.equal(h.calls[0].args.output_qty,5);assert.equal(h.calls[0].args.defer_submit_for_scanning,1);
 });
 test('all-tracked receipt needs no extra raw-material allocation',async()=>{
  const h=harness();h.flow.materials=h.flow.materials.slice(0,1);h.open(h.flow,true);
  assert.equal(h.dialog.values.materials.length,0);await h.scan('CFG:CMD:CONFIRM');assert.deepEqual(h.calls[0].args.lines,[]);
 });
 test('untracked material remains in the ordinary consumption table',async()=>{
  const h=harness();h.flow.material_run_receipt_actuals=[];h.open(h.flow,true);
  assert.deepEqual(h.dialog.values.materials.map(row=>row.qty),[2,5]);
 });
 test('receipt rejection retains the dialog and restores scanner focus',async()=>{
  const h=harness();h.open(h.flow,true);h.respond=async()=>{throw Error('reconcile consumption');};
  await assert.rejects(h.scan('CFG:CMD:CONFIRM'));assert.equal(h.dialog.visible,true);assert(h.focus>0);
 });
 test('Cancel leaves without preparing stock and restores focus',async()=>{
  const h=harness();h.open(h.flow,true);await h.scan('CFG:CMD:CANCEL');
  assert.equal(h.calls.length,0);assert.equal(h.dialog.visible,false);assert(h.focus>0);
 });
 test('pending confirmation cannot create a second receipt request',async()=>{
  const h=harness();h.open(h.flow,true);let finish;h.respond=()=>new Promise(resolve=>{finish=resolve;});
  const first=h.scan('CFG:CMD:CONFIRM');await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls.length,1);
  finish({message:{stock_entry:'RECEIPT'}});await first;
 });
 test('scanner selects printed expiry and captures a new Finished Batch ID',async()=>{
  const h=harness();h.flow.finished_batch_controlled=true;h.flow.manufacture_printed_expiry_dates=['2027-06-01'];h.open(h.flow,true);
  await h.scan('CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY');await h.scan('CFG:CMD:RECEIPT_BATCH');await h.scan('FG-2027-06');
  await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls[0].args.use_printed_expiry,1);assert.equal(h.calls[0].args.batch_no,'FG-2027-06');
 });
 test('scanner can retain standard expiry and cannot change a planned Batch',async()=>{
  const h=harness();h.flow.finished_batch_controlled=true;h.flow.planned_batch='PLANNED';h.open(h.flow,true);
  await h.scan('CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY');await h.scan('CFG:CMD:RECEIPT_STANDARD_EXPIRY');
  assert.equal(h.dialog.values.use_printed_expiry,0);await h.scan('CFG:CMD:RECEIPT_BATCH');await h.scan('OTHER');
  assert.equal(h.dialog.values.batch_no,'PLANNED');assert(h.messages.length>0);
 });
 test('unbatched finished Items cannot opt in through scanner controls',async()=>{
  const h=harness();h.flow.finished_batch_controlled=false;h.open(h.flow,true);await h.scan('CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY');
  assert.equal(h.dialog.values.use_printed_expiry,0);assert(h.messages.length>0);
 });
 test('Actual Qty is visible within the native grid budget, including read-only confirmations',()=>{
  const h=harness(),fields=h.fields();
  assert.equal(fields.filter(f=>f.in_list_view&&!f.hidden).reduce((n,f)=>n+f.columns,0),10);
  assert.deepEqual(fields.slice(0,3).map(f=>f.fieldname),['item_code','qty','stock_uom']);
  assert.equal(fields.find(f=>f.fieldname==='qty').read_only,0);
  assert.equal(h.fields(true).find(f=>f.fieldname==='qty').read_only,1);
  assert.equal(h.fields(true).find(f=>f.fieldname==='source_warehouse').read_only,1);
 });
 function actualUsage(){
  const h=harness();h.flow.remaining_output_qty=100;
  h.flow.material_run_receipt_actuals=[{item_code:'PLS_WR1,5',source_warehouse:'F02',used_qty:100,settled_qty:100,pending_qty:0,stock_uom:'Nos'}];
  h.flow.materials=[{item_code:'PLS_WR1,5',source_warehouse:'F02',manufacture_pending_qty:100,stock_uom:'Nos'},
   {item_code:'KANBAN_CENDOL_RW1',source_warehouse:'F02',manufacture_pending_qty:100,stock_uom:'Kg'},
   {item_code:'FLV_WATER',source_warehouse:'Raw Store',manufacture_pending_qty:8,stock_uom:'Litre'}];
  h.open(h.flow,true);return h;
 }
 test('touch actual usage 80 preserves the separate settled PLS 100 and finished output 100',async()=>{
  const h=actualUsage();assert.equal(h.dialog.values.materials[0].stock_uom,'Kg');
  h.dialog.values.materials[0].qty=80;await h.scan('CFG:CMD:CONFIRM');
  assert.deepEqual(h.calls[0].args.lines,[{item_code:'KANBAN_CENDOL_RW1',source_warehouse:'F02',qty:80},{item_code:'FLV_WATER',source_warehouse:'Raw Store',qty:8}]);
  assert.equal(h.calls[0].args.output_qty,100);
 });
 test('scanner requires an exact material choice and preserves other quantities',async()=>{
  const h=actualUsage();await h.scan('CFG:QTY:MATERIAL:80');
  assert.equal(h.dialog.values.materials[0].qty,100);assert(h.alerts.length);
  await h.scan('CFG:SELECT:1');await h.scan('CFG:QTY:MATERIAL:80');
  await h.scan('CFG:QTY:MATERIAL:+1');await h.scan('CFG:QTY:MATERIAL:+1');
  assert.deepEqual(h.dialog.values.materials.map(r=>r.qty),[82,8]);
  await h.scan('CFG:QTY:MATERIAL:0');assert.equal(h.dialog.values.materials[0].qty,82);
  await h.scan('CFG:QTY:MATERIAL:80');await h.scan('CFG:CMD:CONFIRM');
  assert.equal(h.calls[0].args.lines[0].qty,80);
 });
 test('receipt pages exact choices beyond ten and refuses an unavailable choice',async()=>{
  const h=harness();h.flow.material_run_receipt_actuals=[];
  h.flow.materials=Array.from({length:12},(_,index)=>({item_code:'MAT-'+index,source_warehouse:'Store',manufacture_pending_qty:10}));
  h.open(h.flow,true);await h.scan('CFG:SELECT:2');await h.scan('CFG:CMD:NEXT_MATERIALS');
  await h.scan('CFG:QTY:MATERIAL:99');assert.equal(h.dialog.values.materials[1].qty,10);
  assert.equal(h.dialog.cfg_material_page,1);await h.scan('CFG:SELECT:2');await h.scan('CFG:QTY:MATERIAL:4');
  assert.equal(h.dialog.values.materials[11].qty,4);assert.equal(h.dialog.values.materials[1].qty,10);
  await h.scan('CFG:SELECT:3');assert.equal(h.dialog.cfg_material_row_index,11);
  await h.scan('CFG:CMD:PREVIOUS_MATERIALS');assert.equal(h.dialog.cfg_material_page,0);
 });
 test('numeric Finished Batch IDs are not interpreted as material selection',async()=>{
  const h=actualUsage();h.flow.finished_batch_controlled=true;
  await h.scan('CFG:CMD:RECEIPT_BATCH');await h.scan('123456');
  assert.equal(h.dialog.values.batch_no,'123456');assert.equal(h.dialog.cfg_material_row_index,null);
  assert.deepEqual(h.dialog.values.materials.map(r=>r.qty),[100,8]);
 });
 const passed=[];for(const[name,fn]of cases){await fn();passed.push(name);}return passed;
}
module.exports=runTests;
if(require.main===module)runTests().then(results=>console.log(`${results.length} receipt scanner checks passed`)).catch(error=>{console.error(error);process.exitCode=1;});
