/* Execute the actual Master setup hooks; operation scope is checked again on Save. */
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../public/js/cfg_kanban_master.js'),'utf8');
const plain=value=>JSON.parse(JSON.stringify(value));
function fixture(){
 const h={queries:{},hooks:{},updates:[],calls:[],messages:[]};
 const row={certificate_type:'PRINT-R001',source_field:'printed_expiry',target_context:'Finished Batch'};
 const locals={Binding:{ROW:row}};
 const frappe={ui:{form:{on:(name,events)=>h.hooks[name]={...(h.hooks[name]||{}),...events}}},
  model:{set_value:async()=>{}},msgprint:m=>h.messages.push(m),
  call:async request=>{h.calls.push(request);if(h.wait)await h.wait;return {message:{bom:'BOM-A',bom_operations:['Pack','Seal'],
   operations:['Inspect','Pack','Seal'],fields:[{field_key:'printed_expiry',data_type:'Date'}],targets:{expiry_date:'Date'}}};}};
 const context={frappe,locals,__:(text)=>text};vm.runInNewContext(source,context);
 const frm={doc:{name:'MASTER',bom:'BOM-A',operation_profiles:[{operation:'Inspect'},{operation:'Seal'}]},
  is_new:()=>Boolean(h.isNew),set_query:(field,...args)=>{h.queries[field+':'+(args.length===2?args[0]:'')]=args.at(-1);},
  fields_dict:{certificate_data_bindings:{grid:{update_docfield_property:(...args)=>h.updates.push(args),refresh:()=>{}}}}};
 h.hooks['CFG Kanban Master'].setup(frm);
 h.load=()=>h.hooks['CFG Certificate Data Binding'].form_render(frm,'Binding','ROW');
 h.options=()=>plain(h.queries['operation:certificate_data_bindings']().filters.name[1]);
 h.frm=frm;h.row=row;h.locals=locals;return h;
}
let checks=0;
async function test(name,fn){await fn();checks++;console.log('PASS '+name);}
(async()=>{
 await test('dropdown uses BOM and current profile operations, excluding unrelated printing operations',async()=>{
  const h=fixture();await h.load();assert.deepEqual(h.options(),['Inspect','Pack','Seal']);assert(!h.options().includes('Print Date'));
 });
 await test('unsaved profile edits apply immediately and removed profiles do not stay cached',async()=>{
  const h=fixture();await h.load();h.frm.doc.operation_profiles=[{operation:'New Packing'}];assert.deepEqual(h.options(),['New Packing','Pack','Seal']);
 });
 await test('changing BOM excludes stale BOM operations until that route is saved and loaded',async()=>{
  const h=fixture();await h.load();h.frm.doc.bom='BOM-B';assert.deepEqual(h.options(),['Inspect','Seal']);
 });
 await test('a late response cannot configure another selected certificate revision',async()=>{
  const h=fixture();let release;h.wait=new Promise(r=>release=r);const pending=h.load();h.row.certificate_type='PRINT-R002';release();await pending;
  assert.equal(h.updates.length,0);assert.equal(h.frm.__cfg_certificate_binding_scope,undefined);
 });
 await test('new Master is saved before binding setup and empty scope never lists all ERP operations',async()=>{
  const h=fixture();h.isNew=true;h.frm.doc.operation_profiles=[];await h.load();assert.equal(h.calls.length,0);
  assert.deepEqual(h.options(),['']);assert(h.messages.some(m=>m.includes('Save the Master')));
 });
 console.log(`${checks} certificate binding setup UI checks passed`);
})().catch(error=>{console.error(error);process.exitCode=1;});
