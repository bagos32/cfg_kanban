/* Executes production dialog/scanner functions with UI doubles; device acceptance remains live. */
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const root=path.resolve(__dirname,'..');
const panel=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
const helpers=panel.slice(panel.indexOf('    function certificate_capture_fields('),panel.indexOf('\n\tfunction activate_certificate_dialog('));
const scanner=panel.slice(panel.indexOf('\tasync function handle_certificate_dialog_scan('),panel.indexOf('\n\tasync function submit_certificate_process('));
let checks=0;
function fixture(){
 const h={calls:[],messages:[],focus:0,confirms:0,clears:0};
 const fields=[{field_key:'printed_expiry',label:'Printed expiry',data_type:'Date',scan_identifier:'DATE'},
 {field_key:'first_output_serial',label:'First serial',data_type:'Data',scan_identifier:'BOUNDARY'},
 {field_key:'printing_lot',label:'Lot',data_type:'Data',scan_identifier:'LOT'}];
 const state={session_token:'SESSION',operator:{employee:'EMP'},context:{certificate_process:{run:{kanban_cycle:'CYCLE'},capture_schema:{fields}}}};
 const dialog={values:{printed_expiry:'2027-01-01',first_output_serial:'0001',cert_data_printing_lot:'A'},cfg_capture_fields:fields,cfg_capture_cycle:'CYCLE',
  get_value:k=>dialog.values[k],set_value:async(k,v)=>{dialog.values[k]=v;},set_values:async v=>Object.assign(dialog.values,v),
  get_field:k=>({$input:{val:()=>h.clears++},$wrapper:{html:html=>h.menu=html}}),
  get_primary_btn:()=>({trigger:()=>h.confirms++}),hide:()=>{h.hidden=true;state.active_certificate_dialog=null;}};
 state.active_certificate_dialog={dialog,mode:'progress',target:'output_tag'};
 const frappe={utils:{escape_html:v=>String(v??'')},show_alert:m=>h.messages.push(m.message),call:async request=>{
  h.calls.push(request);if(h.wait)await h.wait;
  if(h.fail)throw Error('Invalid compound QR');
  return {message:h.result || {printed_expiry:'2027-06-30',first_output_serial:'001234',printing_lot:'B'}};
 }};
 const api=new Function('state','frappe','__','rearm_certificate_scanner','scanner_command_message','open_camera_scanner','add_certificate_input','remove_certificate_input','render_certificate_inputs',helpers+scanner+'\nreturn {scan:handle_certificate_dialog_scan,fields:certificate_capture_fields,menu:certificate_data_menu};')(
  state,frappe,s=>s,()=>h.focus++,m=>h.messages.push(m),callback=>{h.camera=callback;},()=>{},()=>{},()=>{});
 h.state=state;h.dialog=dialog;h.api=api;h.scan=value=>api.scan(dialog,value);return h;
}
async function test(name,fn){await fn();checks++;console.log('PASS '+name);}
(async()=>{
 await test('compound QR updates all fields after server validation and preserves serial zeros',async()=>{
  const h=fixture();await h.scan('CMD:DATE:2027-06-30CMD:BOUNDARY:001234');
  assert.equal(h.dialog.values.printed_expiry,'2027-06-30');assert.equal(h.dialog.values.first_output_serial,'001234');
  assert.equal(h.calls.length,1);assert.equal(h.calls[0].args.cycle_name,'CYCLE');assert(h.focus && h.clears);assert.equal(h.confirms,0);
 });
 await test('invalid compound keeps every prior value and scanner focus',async()=>{
  const h=fixture(),before={...h.dialog.values};h.fail=true;await h.scan('CMD:DATE:badCMD:BOUNDARY:99');
  delete before.scanner_command;const after={...h.dialog.values};delete after.scanner_command;
  assert.deepEqual(after,before);assert(h.messages.includes('Invalid compound QR'));assert(h.focus>0);
 });
 await test('numbered configured field can be armed and entered entirely by scanner',async()=>{
  const h=fixture();await h.scan('CFG:CMD:CERTIFICATE_DATA');assert(h.menu.includes('CFG:SELECT:3'));
  await h.scan('CFG:SELECT:3');await h.scan('LOT-1');assert.equal(h.calls[0].args.payload,'CMD:LOT:LOT-1');
 });
 await test('touch camera callback uses the same scoped scan validator',async()=>{
  const h=fixture();const fields=h.api.fields(h.state.context.certificate_process);
  assert(fields.some(f=>f.fieldname==='cert_data_printing_lot'));
  fields.find(f=>f.fieldname==='certificate_data_camera').click();await h.camera('CMD:LOT:B');assert.equal(h.calls.length,1);
 });
 await test('a late camera read cannot target another dialog or operator',async()=>{
  const h=fixture();h.api.fields(h.state.context.certificate_process).find(f=>f.fieldname==='certificate_data_camera').click();
  h.state.session_token='OTHER';await h.camera('CMD:LOT:B');assert.equal(h.calls.length,0);assert(h.messages.some(m=>m.includes('Work context changed')));
 });
 await test('context/user switch during validation cannot populate another work form',async()=>{
  const h=fixture();let release;h.wait=new Promise(r=>release=r);const pending=h.scan('CMD:LOT:B');
  await Promise.resolve();h.state.operator.employee='OTHER';release();await pending;
  assert.equal(h.dialog.values.cert_data_printing_lot,'A');assert(h.messages.some(m=>m.includes('Work context changed')));
 });
 await test('Confirm waits for scan preview and data cannot alter a pending retry',async()=>{
  const h=fixture();let release;h.wait=new Promise(r=>release=r);const pending=h.scan('CMD:LOT:B');
  await Promise.resolve();await h.scan('CFG:CMD:CONFIRM');assert.equal(h.confirms,0);release();await pending;
  await h.scan('CFG:CMD:CONFIRM');assert.equal(h.confirms,1);
  h.dialog.certificate_progress_pending=true;await h.scan('CMD:LOT:C');assert.equal(h.calls.length,1);
 });
 await test('wrong certificate dialog refuses data; cancel and existing quantity controls work',async()=>{
  const h=fixture();h.state.active_certificate_dialog.mode='start';await h.scan('CMD:LOT:B');assert.equal(h.calls.length,0);
  h.state.active_certificate_dialog.mode='progress';await h.scan('CFG:QTY:GOOD:+5');assert.equal(h.dialog.values.good_qty,5);
  await h.scan('CFG:CMD:CANCEL');assert(h.hidden);
 });
 await test('new actions include global dispatch, command-label catalogue, Help and scoped server calls',async()=>{
  const catalogue=fs.readFileSync(path.join(root,'api/operator.py'),'utf8');
  for(const cmd of ['CERTIFICATE_DATA','RECEIPT_VERIFY_BINDINGS']){assert(panel.includes(cmd+':'));assert(catalogue.includes('CFG:CMD:'+cmd));assert(panel.includes('<code>CFG:CMD:'+cmd+'</code>'));}
  assert(panel.includes('Open Report Certificate Progress or Complete Certificate Process'));
 });
 console.log(`${checks} certificate data UI checks passed`);
})().catch(error=>{console.error(error);process.exitCode=1;});
