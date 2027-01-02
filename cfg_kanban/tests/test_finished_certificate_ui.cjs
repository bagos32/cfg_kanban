const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const view=require('../public/js/finished_certificate_data.js');
const {createController}=require('../public/js/output_declarations.js');
const escape=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
let count=0;
async function test(name,fn){await fn();count++;console.log('PASS '+name);}
(async()=>{
 await test('tag scan renders explicit expiry and every configured value safely',()=>{
  const html=view.html({expiry_date:'2027-06-30',status:'ERP Posted',fields:[{label:'<img onerror=x>',value:'<svg onload=x>',value_scope:'Shared Value'}]},escape);
  assert(html.includes('Expiry: 2027-06-30'));assert(html.includes('ERP Posted'));assert(!html.includes('<svg'));assert(!html.includes('<img'));
 });
 await test('per-report serials preserve zeros and identify their provenance scope',()=>{
  const html=view.html({fields:[{label:'Printed serial',value_scope:'Per Report',reports:[{value:'00001',certificate_progress:'CP-1'},{value:'00101',certificate_progress:'CP-2'}]}]},escape);
  assert(html.includes('00001'));assert(html.includes('00101'));assert(html.includes('not allocated finished serials'));
 });
 await test('pending ERP data is visibly pending and malformed historical data does not crash',()=>{
  assert(view.html({expiry_date:'2027-06-30',status:'Pending ERP',fields:[]},escape).includes('Pending ERP'));
  assert(view.fromSnapshot('bad json','2027-06-30',escape).includes('supervisor review'));
 });
 await test('inherited fields retain exact numbered source groups without enabling certification',async()=>{
  const calls=[],saved=new Map();
  const choice={work_order:'WO',available_qty:200,stock_uom:'Nos',output_data_enabled:true,handoff_enabled:false,
   progress_choices:[{name:'P1',available_qty:100,expiry_date:'2027-06-30'},{name:'P2',available_qty:100,expiry_date:'2027-07-31'}]};
  const c=createController({owner:()=> 'EMP',nonce:()=> 'ONCE',render(){},close(){},success(){},
   storage:{getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v),removeItem:k=>saved.delete(k)},locks:{request:async(_,fn)=>fn()},
   rpc:async(method,args)=>{calls.push({method,args});if(method==='preview_output_bundle')return args.group_key?{sources:[{source_progress:'P2',qty:100}],qty:100}:{needs_group:true,groups:[{key:'G1',available_qty:100},{key:'G2',available_qty:100}]};return method==='station_output_context'?{station_scan:'STATION',workstation:'WS',choices:[choice]}:method==='classify_output_identity'?{kind:'tag',code:args.scan_value}:{name:'DECL'};}});
  await c.scan('STATION');c.quantity(100);await c.identity('TAG');await c.confirm();
  assert.equal(c.state.selectGroups,true);assert.equal(calls.filter(row=>row.method==='declare_output').length,0);
  await c.scan('CFG:SELECT:2');await c.scan('CFG:CMD:CONFIRM');await c.scan('CFG:CMD:CONFIRM');
  const rows=calls.filter(row=>row.method==='declare_output');assert.equal(rows.length,1);assert.equal(rows[0].args.sources[0].source_progress,'P2');assert.equal(rows[0].args.planned_batch,null);
 });
 await test('binding setup exposes generic fields and allows expiry only for shared Dates',async()=>{
  const hooks={},updates=[],row={certificate_type:'PRINT',source_field:'printed_expiry',target_context:'Finished Stock Tag',target_field:'source_evidence'};
  let field={field_key:'printed_expiry',data_type:'Date',value_scope:'Shared Value'};
  const f={ui:{form:{on:(name,obj)=>hooks[name]={...(hooks[name]||{}),...obj}}},model:{set_value:async(_,__,key,value)=>row[key]=value},
   call:async()=>({message:{fields:[field],targets:{expiry_date:'Date'}}}),msgprint(){}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../public/js/cfg_kanban_master.js'),'utf8'),{frappe:f,locals:{Child:{ROW:row}},__:v=>v});
  const frm={doc:{name:'MASTER'},is_new:()=>false,fields_dict:{certificate_data_bindings:{grid:{update_docfield_property:(...a)=>updates.push(a),refresh(){}}}}};
  await hooks['CFG Certificate Data Binding'].form_render(frm,'Child','ROW');assert.equal(row.target_field,'expiry_date');
  field={field_key:'serial',data_type:'Data',value_scope:'Per Report'};row.source_field='serial';
  await hooks['CFG Certificate Data Binding'].source_field(frm,'Child','ROW');assert.equal(row.target_field,'certificate_data');
  assert(!updates.at(-1)[2].includes('expiry_date'));
 });
 await test('receipt review ignores a late response after user switch or closing the dialog',async()=>{
  const panel=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
  const code=panel.slice(panel.indexOf('    async function review_receipt_bindings('),panel.indexOf('\tfunction manufacture_receipt_dialog('));
  let finish,rendered=0,visible=true;
  const dialog={$wrapper:{is:()=>visible},get_field:()=>({$wrapper:{html:()=>rendered++}})};
  const state={session_token:'ONE',operator:{employee:'EMP'},active_command_dialog:dialog};
  const review=new Function('frappe','state','__','scanner_command_message','window',code+'return review_receipt_bindings;')(
   {call:()=>new Promise(resolve=>finish=resolve),utils:{escape_html:escape}},state,v=>v,()=>{},{});
  const flow={certificate_binding_policy:true,cycle:'CYCLE'};
  let pending=review(dialog,flow);state.session_token='TWO';finish({message:{}});assert.equal(await pending,false);assert.equal(rendered,0);
  pending=review(dialog,flow);visible=false;finish({message:{}});assert.equal(await pending,false);assert.equal(rendered,0);
  visible=true;pending=review(dialog,flow);finish({message:{finished_outputs:[{tag:'TAG',qty:5,source_progress:'P1'}]}});
  assert.equal(await pending,true);assert.equal(rendered,1);
 });
 await test('native reference and scan display use read-only endpoints without new scanner commands',()=>{
  const script=fs.readFileSync(path.join(__dirname,'../public/js/finished_certificate_data.js'),'utf8');
  assert(script.includes('get_finished_output_data'));assert(!script.includes('insert('));
  const logistics=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_logistics/kanban_logistics.js'),'utf8');
  assert(logistics.includes('cfg-tag-expiry'));assert(logistics.includes('finished_output_data?.expiry_date'));
  const operator=fs.readFileSync(path.join(__dirname,'../api/operator.py'),'utf8');assert(operator.includes('CFG:CMD:OUTPUT_PROGRESS'));assert(operator.includes('CFG:CMD:RECEIPT_VERIFY_BINDINGS'));
 });
 console.log(`${count} inherited finished field UI checks passed`);
})().catch(error=>{console.error(error);process.exitCode=1;});
