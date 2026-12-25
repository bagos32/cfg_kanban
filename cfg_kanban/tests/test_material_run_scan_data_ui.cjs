const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.resolve(__dirname,'../..');
const script=fs.readFileSync(path.join(root,'cfg_kanban/public/js/cfg_kanban_card.js'),'utf8');
const hooks={},calls=[],messages=[];
let fields=[
 {field_key:'first_output_serial',data_type:'Data',value_scope:'Per Report'},
 {field_key:'printed_expiry',data_type:'Date',value_scope:'Shared Value'},
 {field_key:'custom_expiry',data_type:'Date',value_scope:'Shared Value'},
 {field_key:'measurement',data_type:'Float',value_scope:'Shared Value'}];
const frappe={ui:{form:{on:(name,handlers)=>hooks[name]={...(hooks[name]||{}),...handlers}}},
 call:async request=>{calls.push(request);return {message:{fields}};},
 msgprint:message=>messages.push(message)};
vm.runInNewContext(script,{frappe,window:{},__:text=>text});
(async()=>{
 const props={},frm={doc:{name:'CARD',material_run_data_input:'Normal and CMD',material_run_data_certificate_type:'PRINT'},is_new:()=>false,
  set_df_property:(field,key,value)=>props[field+':'+key]=value,set_value:async(key,value)=>frm.doc[key]=value};
 await hooks['CFG Kanban Card'].material_run_data_certificate_type(frm);
 assert.equal(calls[0].args.card_name,'CARD');assert.equal(calls[0].args.certificate_type,'PRINT');
 assert.equal(frm.doc.material_run_data_boundary_field,'first_output_serial');assert.equal(frm.doc.material_run_data_expiry_field,'printed_expiry');
 assert(!props['material_run_data_boundary_field:options'].includes('printed_expiry'));assert(!props['material_run_data_expiry_field:options'].includes('measurement'));
 assert(props['material_run_data_expiry_field:options'].includes('custom_expiry'));
 frm.doc.material_run_data_input='Normal Flow';await hooks['CFG Kanban Card'].material_run_data_input(frm);assert.equal(calls.length,1);
 const card=JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban/cfg_kanban/doctype/cfg_kanban_card/cfg_kanban_card.json'),'utf8'));
 assert.equal(card.fields.find(field=>field.fieldname==='material_run_data_input').default,'Normal Flow');
 const api=fs.readFileSync(path.join(root,'cfg_kanban/api/operator.py'),'utf8'),panel=fs.readFileSync(path.join(root,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 for(const name of ['MATERIAL_RUN_DATA','MATERIAL_RUN_DATA_CLEAR','MATERIAL_RUN_DATA_CAMERA']){
  assert(api.includes('CFG:CMD:'+name));assert(panel.includes(name+':') || panel.includes('"CFG:CMD:'+name+'"'));
 }
 assert(panel.includes('Card → Material Run Scan Commands'));
 fields=[{field_key:'output_serial',data_type:'Data',value_scope:'Per Report'},
  {field_key:'bag_expiry',data_type:'Date',value_scope:'Shared Value'}];
 Object.assign(frm.doc,{material_run_data_input:'Normal and CMD',material_run_data_certificate_type:'PRINT-SHORT',
  material_run_data_boundary_field:'output_serial',material_run_data_expiry_field:'bag_expiry'});
 await hooks['CFG Kanban Card'].material_run_data_certificate_type(frm);
 assert.equal(frm.doc.material_run_data_boundary_field,'output_serial');assert.equal(frm.doc.material_run_data_expiry_field,'bag_expiry');
 assert.equal(props['material_run_data_boundary_field:options'],'\noutput_serial');
 assert.equal(props['material_run_data_expiry_field:options'],'\nbag_expiry');
 fields=[{field_key:'another_boundary',data_type:'Integer',value_scope:'Per Report'},
  {field_key:'report_date',data_type:'Date',value_scope:'Per Report'}];
 frm.doc.material_run_data_certificate_type='PRINT-OTHER';await hooks['CFG Kanban Card'].material_run_data_certificate_type(frm);
 assert.equal(frm.doc.material_run_data_boundary_field,'');assert.equal(frm.doc.material_run_data_expiry_field,'');
 assert.equal(props['material_run_data_boundary_field:options'],'\nanother_boundary');
 assert.equal(props['material_run_data_expiry_field:options'],'');
 console.log('5 Card setup and scanner command contract checks passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
