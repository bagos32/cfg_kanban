const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const DT='CFG Kanban Stock Tag Reconciliation',LINE=DT+' Line';
const source=fs.readFileSync(path.join(__dirname,'../public/js/stock_tag_reconciliation.js'),'utf8');
function fixture({state='Draft',error=false,dirty=false,key='review-original',camera=true}={}) {
 const hooks={},buttons=new Map(),calls=[],properties=[],saved=[],choices=[],messages=[],cameras=[],queries=[],confirmations=[];let focused=0;
 const wrapper={html(value){this.value=value;}};
 const grid={df:{},update_docfield_property(...a){choices.push(a);}};
 const input={trigger(name){if(name==='focus')focused++;}};
 const frm={doc:{name:'KSR-TEST',company:'TEST',state,warehouse:'STORE',item_code:'ITEM',lines:[],review_hash:key,review_json:null,balance_json:null},
  fields_dict:{scan_value:{$input:input},tag_to_add:{$input:input},review_display:{$wrapper:wrapper},lines:{grid}},
  is_new:()=>false,is_dirty:()=>dirty,async save(){saved.push(true);dirty=false;},
  async reload_doc(){if(!error){const action=calls.at(-1)?.method.split('.').at(-1);if(action==='review')this.doc.state='Reviewed';if(action==='apply')this.doc.state='Applied';}},
  clear_table(name){this.doc[name]=[];},dirty(){dirty=true;},
  set_query(...args){queries.push(args);},set_df_property(...p){properties.push(p);},add_custom_button(name,fn){buttons.set(name,fn);},
  async set_value(name,value){this.doc[name]=value;},refresh_field(){}};
 const f={utils:{escape_html:value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')},
  ui:{form:{on(name,handlers){hooks[name]=handlers;}},...(camera?{Scanner:class {constructor(options){this.options=options;cameras.push(this);}stop_scan(){}hide_dialog(){}}}:{})},
  model:{async set_value(cdt,cdn,field,value){Object.assign(frm.doc.lines.find(r=>r.name===cdn),typeof field==='object'?field:{[field]:value});}},
  confirm:(msg,fn)=>{confirmations.push(msg);return fn();},msgprint:msg=>messages.push(msg),throw(msg){throw Error(msg);},
  async call(request){calls.push(structuredClone(request));if(error)throw Error('Response lost');return {message:request.method.endsWith('transfer_rows')?[{value:'SED1',label:'1. Item 6 Kg'}]:{}};}};
 let token='SESSION';vm.runInNewContext(source,{frappe:f,__:s=>s,localStorage:{getItem:()=>token},locals:{[LINE]:new Proxy({},{get:(_,name)=>frm.doc.lines.find(r=>r.name===name)})}});
 hooks[DT].setup(frm);hooks[DT].refresh(frm);
 return {frm,hooks,buttons,calls,properties,saved,choices,messages,cameras,wrapper,queries,confirmations,token:v=>token=v,focus:()=>focused};
}
test('normal form loads only after saving and sends current Supervisor session',async()=>{
 const f=fixture({dirty:true});await f.buttons.get('Load Kanban Tags (No Scan)')();
 assert.equal(f.saved.length,1);assert.match(f.calls[0].method,/load_tags$/);assert.equal(f.calls[0].args.operator_session_token,'SESSION');
 assert.equal(f.focus(),1);assert.equal(f.frm.fields_dict.lines.grid.cannot_add_rows,true);assert.equal(f.frm.fields_dict.lines.grid.cannot_delete_rows,false);
});
test('Review is separate from Apply and Apply is exposed only after review',async()=>{
 const f=fixture();assert(!f.buttons.has('Apply Tag Reconciliation'));await f.buttons.get('Review Corrections')();
 assert.equal(f.calls[0].method.split('.').at(-1),'review');f.hooks[DT].refresh(f.frm);
 await f.buttons.get('Apply Tag Reconciliation')();assert.equal(f.calls[1].args.expected_review_hash,'review-original');
 assert.equal(f.frm.doc.state,'Applied');
});
test('unsaved edits cannot apply an older review',async()=>{
 const f=fixture({state:'Reviewed',dirty:true});await f.buttons.get('Apply Tag Reconciliation')();
 assert.equal(f.calls.length,0);assert.match(f.messages[0],/Save and review/);
});
test('lost response retries the same record and review identity',async()=>{
 const f=fixture({state:'Reviewed',error:true});
 await assert.rejects(f.buttons.get('Apply Tag Reconciliation')(),/Response lost/);
 await assert.rejects(f.buttons.get('Apply Tag Reconciliation')(),/Response lost/);
 assert.deepEqual(f.calls[0].args,f.calls[1].args);assert.equal(f.focus(),2);assert.equal(f.frm._stock_reconciliation_busy,false);
});
test('rapid repeated confirmation dispatches only one request',async()=>{
 const f=fixture({state:'Reviewed'});await Promise.all([f.buttons.get('Apply Tag Reconciliation')(),f.buttons.get('Apply Tag Reconciliation')()]);
 assert.equal(f.calls.length,1);
});
test('missing Supervisor session does not save or send a request and restores focus',async()=>{
 const f=fixture({dirty:true});f.token(null);await assert.rejects(f.buttons.get('Review Corrections')(),/Supervisor QR/);
 assert.equal(f.calls.length,0);assert.equal(f.saved.length,0);assert.equal(f.focus(),1);
});
test('keyboard scan adds a tag and clears the scan field after success',async()=>{
 const f=fixture();f.frm.doc.scan_value=' P001 ';await f.hooks[DT].scan_value(f.frm);
 assert.equal(f.calls[0].args.scan_value,'P001');assert.equal(f.frm.doc.scan_value,'');assert(f.focus()>0);
});
test('camera offers one scan with duplicate decode suppression',async()=>{
 const f=fixture();f.buttons.get('Scan With Camera')();const camera=f.cameras[0];
 camera.options.on_scan({decodedText:'P001'});camera.options.on_scan({decodedText:'P001'});
 await new Promise(setImmediate);assert.equal(f.calls.length,1);assert.equal(f.calls[0].args.scan_value,'P001');
});
test('missing camera leaves the ordinary tag input available',()=>{
 const f=fixture({camera:false});f.buttons.get('Scan With Camera')();assert.match(f.messages[0],/Camera scanning is unavailable/);assert.equal(f.calls.length,0);
});
test('warehouse change clears the prior transfer reference',async()=>{
 const f=fixture();f.frm.doc.lines=[{name:'ROW1',transfer_stock_entry:'OLD',transfer_detail:'OLDR'}];
 await f.hooks[LINE].destination_warehouse(f.frm,LINE,'ROW1');assert.equal(f.frm.doc.lines[0].transfer_stock_entry,'');assert.equal(f.frm.doc.lines[0].transfer_detail,'');
});
test('transfer rows are selected on the existing form',async()=>{
 const f=fixture();f.frm.doc.lines=[{name:'ROW1',item_code:'ITEM',destination_warehouse:'DEST',transfer_stock_entry:'SE1',transfer_detail:''}];
 await f.hooks[LINE].transfer_stock_entry(f.frm,LINE,'ROW1');
 assert.equal(f.calls[0].args.stock_entry,'SE1');assert.equal(f.calls[0].args.destination_warehouse,'DEST');
 assert(f.choices.some(x=>x[0]==='transfer_detail'&&x[2].some(r=>r.value==='SED1')));
});
test('loaded ERP mismatch and reviewed counts are escaped and visibly distinct',()=>{
 const f=fixture();f.frm.doc.balance_json=JSON.stringify([{warehouse:'STORE',item_code:'<img>',batch_no:'B',tagged_qty:10,erp_qty:5,tagged_excess:5,untagged_qty:0}]);
 f.frm.doc.review_json=JSON.stringify({adjustments:[{tag_code:'<script>',item:'I',before:10,after:5,uom:'Kg',source:'STORE',destination:'STORE'}],balances:[]});
 f.hooks[DT].refresh(f.frm);assert(f.wrapper.value.includes('table-danger'));assert(!f.wrapper.value.includes('<script>'));assert(f.wrapper.value.includes('&lt;script&gt;'));
});
test('Applied record has no execution controls',()=>{
 const f=fixture({state:'Applied'});assert.equal(f.buttons.size,0);assert(f.properties.some(x=>x[0]==='lines'&&x[2]===true));
});
test('schemas and hooks expose a controlled ordinary DocType with safe attribution fields',()=>{
 const root=path.join(__dirname,'../cfg_kanban/doctype');
 const parent=JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban_stock_tag_reconciliation/cfg_kanban_stock_tag_reconciliation.json')));
 const child=JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban_stock_tag_reconciliation_line/cfg_kanban_stock_tag_reconciliation_line.json')));
 assert.equal(parent.quick_entry||0,0);assert.equal(child.istable,1);
 for(const d of [parent,child]){assert.equal(new Set(d.field_order).size,d.field_order.length);for(const f of d.fields){assert(d.field_order.includes(f.fieldname));assert(!(f.hidden&&f.reqd&&!f.default));}}
 for(const name of ['applied_by','applied_operator'])assert.equal(parent.fields.find(f=>f.fieldname===name).ignore_user_permissions,1);
 const hooks=fs.readFileSync(path.join(__dirname,'../hooks.py'),'utf8');assert(hooks.includes('services.stock_tag_reconciliation.protect_transfer_cancellation'));assert(hooks.includes('public/js/stock_tag_reconciliation.js'));
 const workspace=JSON.parse(fs.readFileSync(path.join(__dirname,'../cfg_kanban/workspace/cfg_dispatch_control/cfg_dispatch_control.json')));
 assert(workspace.shortcuts.some(r=>r.link_to===DT));assert(JSON.parse(workspace.content).some(r=>r.data?.shortcut_name==='Stock Tag Reconciliation'));
});
test('inventory report opens the normal reconciliation form with its selected warehouse',()=>{
 const file=fs.readFileSync(path.join(__dirname,'../cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.js'),'utf8');
 for (const allowed of [false,true]) {
  const buttons=new Map(),opened=[];
  const wrapper={off(){return this;},on(){return this;}};
  const f={query_reports:{},boot:{user:{can_create:allowed?[DT]:[]}},new_doc:(...args)=>opened.push(args)};
  const report={page:{wrapper,add_inner_button:(name,fn)=>buttons.set(name,fn)},get_filter_value:k=>({company:'TEST',warehouse:'STORE',item_code:'ITEM'})[k]};
  vm.runInNewContext(file,{frappe:f,__:s=>s});f.query_reports['Kanban Operational Inventory Balance'].onload(report);
  assert.equal(buttons.has('Reconcile Stock Tags'),allowed);
  if (allowed){buttons.get('Reconcile Stock Tags')();assert.equal(opened[0][0],DT);assert.equal(opened[0][1].warehouse,'STORE');}
 }
});
test('existing tag is added by Link selection without a scanner',async()=>{
 const f=fixture();f.frm.doc.tag_to_add='HUT-TEST-1';await f.hooks[DT].tag_to_add(f.frm);
 assert.equal(f.calls[0].args.tag_name,'HUT-TEST-1');assert.equal(f.calls[0].args.scan_value,undefined);
 assert.equal(f.frm.doc.tag_to_add,'');assert(f.focus()>0);
 const query=f.queries.find(r=>r[0]==='tag_to_add')[1]();
 assert.equal(query.filters.current_warehouse,'STORE');assert.equal(query.filters.inventory_company,'TEST');
 assert.equal(query.filters.item_code,'ITEM');assert.equal(query.filters.identity_state,'Active');
});
test('native v15 draft row-delete flag is enabled while arbitrary row-add stays disabled',()=>{
 const f=fixture();assert.equal(f.frm.fields_dict.lines.grid.df.cannot_delete_rows,false);
 assert.equal(f.frm.fields_dict.lines.grid.cannot_add_rows,true);
 const applied=fixture({state:'Applied'});assert.equal(applied.frm.fields_dict.lines.grid.df.cannot_delete_rows,true);
});
test('clear draft list saves the empty draft without calling a stock action',async()=>{
 const f=fixture();f.frm.doc.lines=[{name:'ROW1',handling_unit:'HUT1'}];f.hooks[DT].refresh(f.frm);
 await f.buttons.get('Clear Draft List')();assert.equal(f.frm.doc.lines.length,0);
 assert.equal(f.saved.length,1);assert.equal(f.calls.length,0);assert(f.focus()>0);
});
test('Clear Draft List is absent from Applied documents and empty drafts',()=>{
 assert(!fixture({state:'Applied'}).buttons.has('Clear Draft List'));
 assert(!fixture().buttons.has('Clear Draft List'));
});
test('busy form cannot clear a list or select another tag during an unresolved action',async()=>{
 const f=fixture();f.frm.doc.lines=[{name:'ROW1'}];f.hooks[DT].refresh(f.frm);
 f.frm._stock_reconciliation_busy=true;f.frm.doc.tag_to_add='HUT2';
 await f.buttons.get('Clear Draft List')();await f.hooks[DT].tag_to_add(f.frm);
 assert.equal(f.frm.doc.lines.length,1);assert.equal(f.saved.length,0);assert.equal(f.calls.length,0);
});
test('no-scan list instructions distinguish exclusion from a verified zero count',()=>{
 const f=fixture();assert(f.wrapper.value.includes('no physical scan is required'));
 assert(f.wrapper.value.includes('zero if none remain'));assert(f.wrapper.value.includes('Removing a row does not correct or delete'));
});

test('partial reduction shows a visible reviewed excess and both tagged totals',()=>{
 const f=fixture({state:'Reviewed'});
 f.frm.doc.review_json=JSON.stringify({reductions_only:true,has_remaining_excess:true,
  adjustments:[{tag_code:'S',item:'I',before:300,after:0,uom:'Nos',source:'STORE',destination:'STORE'}],
  balances:[{warehouse:'STORE',item_code:'I',batch_no:'',erp_qty:2121,tagged_before:2474,
   tagged_after:2174,tag_excess_before:353,tag_excess_after:53,untagged_after:0,stock_uom:'Nos'}]});
 f.hooks[DT].refresh(f.frm);
 assert(f.wrapper.value.includes('alert-warning'));
 assert(f.wrapper.value.includes('Tag excess remains in this review'));
 for(const value of ['2474','2174','2121','53','Tagged before','Remaining Tag Excess'])assert(f.wrapper.value.includes(value));
 assert(f.buttons.has('Apply Tag Reconciliation'));
});
test('partial apply confirmation explicitly warns about the remaining excess',async()=>{
 const f=fixture({state:'Reviewed'});
 f.frm.doc.review_json=JSON.stringify({has_remaining_excess:true,balances:[{
  tagged_before:2474,tagged_after:2174,erp_qty:2121,tag_excess_after:53}]});
 f.hooks[DT].refresh(f.frm);await f.buttons.get('Apply Tag Reconciliation')();
 assert.match(f.confirmations.at(-1),/still exceed ERP stock/);
 assert.equal(f.calls.length,1);assert(f.focus()>0);
 f.buttons.clear();f.hooks[DT].refresh(f.frm);
 assert(f.wrapper.value.includes('Tag excess remains in this review'));
 assert(f.wrapper.value.includes('The selected tag corrections were applied.'));
 assert(!f.buttons.has('Apply Tag Reconciliation'));
});
test('fully balanced review has no partial warning and older audits remain readable',()=>{
 const f=fixture({state:'Reviewed'});
 f.frm.doc.review_json=JSON.stringify({adjustments:[],balances:[{
  warehouse:'STORE',item_code:'I',erp_qty:10,tagged_after:8,untagged_after:2,stock_uom:'Kg'}]});
 f.hooks[DT].refresh(f.frm);
 assert(!f.wrapper.value.includes('Tag excess remains in this review'));
 assert(f.wrapper.value.includes('Not recorded'));
 assert(f.buttons.has('Apply Tag Reconciliation'));
});
test('partial excess summary escapes source labels',()=>{
 const f=fixture({state:'Reviewed'});
 f.frm.doc.review_json=JSON.stringify({has_remaining_excess:true,balances:[{
  warehouse:'<img onerror=bad>',item_code:'<script>',certificate_set:'<iframe>',
  erp_qty:1,tagged_before:3,tagged_after:2,tag_excess_after:1,stock_uom:'Nos'}]});
 f.hooks[DT].refresh(f.frm);
 assert(!f.wrapper.value.includes('<img'));assert(!f.wrapper.value.includes('<script>'));
 assert(f.wrapper.value.includes('&lt;iframe&gt;'));
});
test('draft guidance explains individual reductions and the limits on increases or moves',()=>{
 const f=fixture();
 assert(f.wrapper.value.includes('one tag at a time'));
 assert(f.wrapper.value.includes('Quantity increases and warehouse moves'));
});

test('load with unresolved certificates shows the real Item total and explicit unknown buckets',()=>{
 const f=fixture();
 f.frm.doc.balance_json=JSON.stringify([
  {warehouse:'STORE',item_code:'I',certificate_set:'CERT',allocation_unresolved:true,
   erp_qty:null,tagged_qty:300,tagged_excess:null,untagged_qty:null},
  {warehouse:'STORE',item_code:'I',certificate_set:'',is_scope_total:true,allocation_unresolved:true,
   erp_qty:2121,tagged_qty:2474,tagged_excess:353,untagged_qty:0}]);
 f.hooks[DT].refresh(f.frm);
 assert(f.wrapper.value.includes('Certificate allocation unresolved when tags were loaded'));
 assert(f.wrapper.value.includes('Overall Item stock (all certificates)'));
 assert(f.wrapper.value.includes('<td>Unresolved</td><td>300</td><td>Unresolved</td>'));
 assert(f.wrapper.value.includes('2121'));assert(f.wrapper.value.includes('do not add it to certificate rows'));
 assert(f.buttons.has('Review Corrections'));
});
test('unresolved allocation review warns before Apply and remains explicit after Apply',async()=>{
 const f=fixture({state:'Reviewed'});
 f.frm.doc.review_json=JSON.stringify({has_unresolved_allocations:true,has_remaining_excess:false,
  balances:[{warehouse:'STORE',item_code:'I',is_scope_total:true,allocation_unresolved:true,
   erp_qty:2121,tagged_before:300,tagged_after:0,tag_excess_after:0,untagged_after:2121,stock_uom:'Nos'},
  {warehouse:'STORE',item_code:'I',certificate_set:'CERT',allocation_unresolved:true,
   erp_qty:null,tagged_before:300,tagged_after:0,tag_excess_after:null,untagged_after:null,stock_uom:'Nos'}]});
 f.hooks[DT].refresh(f.frm);
 assert(f.wrapper.value.includes('Certificate allocation unresolved in this review'));
 assert(!f.wrapper.value.includes('Tag excess remains in this review'));
 await f.buttons.get('Apply Tag Reconciliation')();
 assert.match(f.confirmations.at(-1),/certificate allocation will remain unresolved/);
 f.buttons.clear();f.hooks[DT].refresh(f.frm);
 assert(f.wrapper.value.includes('The selected tag decreases were applied.'));
 assert(f.wrapper.value.includes('did not resolve ERP certificate allocation'));
 assert(!f.buttons.has('Apply Tag Reconciliation'));
});
test('unknown certificate quantities never fall back to a fabricated zero excess',()=>{
 const f=fixture({state:'Reviewed'});
 f.frm.doc.review_json=JSON.stringify({balances:[
  {warehouse:'STORE',item_code:'I',certificate_set:'CERT',allocation_unresolved:true,
   erp_qty:null,tagged_before:10,tagged_after:8,tag_excess_after:null,untagged_after:null,stock_uom:'Nos'},
  {warehouse:'STORE',item_code:'I',is_scope_total:true,allocation_unresolved:true,
   erp_qty:20,tagged_before:10,tagged_after:8,tag_excess_after:0,untagged_after:12,stock_uom:'Nos'}]});
 f.hooks[DT].refresh(f.frm);
 assert(f.wrapper.value.includes('<td>Unresolved</td><td>10</td><td>8</td><td>Unresolved Nos</td>'));
 assert(!f.wrapper.value.includes('Tag excess remains in this review'));
});
test('allocation warning escapes warehouse item and certificate labels',()=>{
 const f=fixture();f.frm.doc.balance_json=JSON.stringify([
  {warehouse:'<img>',item_code:'<script>',certificate_set:'<iframe>',allocation_unresolved:true,
   erp_qty:null,tagged_qty:1,tagged_excess:null,untagged_qty:null},
  {warehouse:'<img>',item_code:'<script>',is_scope_total:true,allocation_unresolved:true,
   erp_qty:1,tagged_qty:1,tagged_excess:0,untagged_qty:0}]);
 f.hooks[DT].refresh(f.frm);
 assert(!f.wrapper.value.includes('<img>'));assert(!f.wrapper.value.includes('<script>'));
 assert(f.wrapper.value.includes('&lt;iframe&gt;'));
});
