const assert=require('node:assert/strict');
const {test}=require('node:test');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const view=require('../public/js/finished_certificate_data.js');
const escape=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const item=changes=>({code:'103-20',item_code:'BAG',stock_uom:'Nos',warehouse:'F02',posted_qty:200,
 reserved_qty:100,material_held:100,free_qty:0,pending_output_qty:0,records:[],...changes});
function fixture(){
 const h={html:[],requests:[],pending:[],visible:true};
 h.dialog={get_field:()=>({$wrapper:{html:value=>h.html.push(value)}}),$wrapper:{is:()=>h.visible}};
 h.state={session_token:'TOKEN',context:{certificate_process:{run:{name:'RUN',kanban_cycle:'CYCLE',selected_qty:100,good_qty:25,reject_qty:5,stock_uom:'Nos'},input_rows:[]}},active_certificate_dialog:{dialog:h.dialog}};
 h.frappe={utils:{escape_html:escape},call:args=>{h.requests.push(args);return new Promise((resolve,reject)=>h.pending.push({resolve,reject}));}};
 h.inspect=(field,scan,inputName)=>view.inspectCertificateScan({dialog:h.dialog,state:h.state,frappe:h.frappe,field,scan,inputName});
 return h;
}

test('posted, reserved, floor-held and pending balances remain separate',()=>{
 const html=view.stockActivityHTML({items:[item({pending_output_qty:10,blocked:true})]},escape);
 for(const label of ['Posted tag stock','Reserved tag quantity','Material Run hold','Free after quantity holds','Pending certified output','200 Nos','100 Nos','0 Nos','10 Nos','Stock remains blocked'])assert(html.includes(label),label);
 assert(html.includes('Pending quantities are not ERP stock'));
});
test('unposted declaration reports its whole quantity, claim and remainder without fake ERP zero',()=>{
 const html=view.stockActivityHTML({items:[item({posted_qty:null,reserved_qty:null,material_held:null,pending_declared_qty:75,pending_claimed_qty:10,free_qty:65})]},escape);
 for(const text of ['Unavailable','Unposted production declaration','75 Nos','10 Nos','65 Nos'])assert(html.includes(text),text);
 assert(!html.includes('Posted tag stock: <strong>0'));
});
test('linked records expose exact source balance and native Draft/Submitted state without extra controls',()=>{
 const html=view.stockActivityHTML({items:[item({records:[{kind:'Certification output',name:'COUT1',good_qty:10,status:'Pending',
  run:{name:'PCR1',status:'Awaiting ERP Submission',repack_stock_entry:'REP1',erp:{name:'REP1',docstatus:0,purpose:'Repack'},
  sources:[{source_code:'MESH1',source_declaration:'OUT1',bound_stock_entry:'MFG1',qty:10,status:'Reserved',balance:{current_qty:75,reserved_qty:10,free_qty:65}}]}}]})]},escape);
 for(const value of ['PCR1','REP1','Repack','Draft','MESH1','OUT1','MFG1','Source posted stock','75','65'])assert(html.includes(value),value);
 assert(!/<(?:input|button|a|audio|video)\b/.test(html));
});
test('captured text is escaped and restricted/limited history is explicit',()=>{
 const html=view.stockActivityHTML({items:[item({code:'<img>',restricted:true,records:[{kind:'Posted tag movement',name:'<svg>',reference_name:'<script>',quantity_delta:0}]})],truncated:true},escape);
 assert(!/<(?:img|svg|script)\b/.test(html));assert(html.includes('Read permission'));assert(html.includes('History is limited'));
});
test('confirmed input summary preserves claimed source and remaining physical reporting quantity',()=>{
 const h=fixture(),context=h.state.context.certificate_process;
 context.input_rows=[{source_code:'ORIGINAL-MESH',source_kind:'Declared Output',qty:100,released_qty:20,status:'Pending ERP',source_declaration:'OUT1'}];
 const html=view.certificateInputsHTML(context,escape);
 assert(html.includes('70 Nos'));assert(html.includes('80 Nos'));assert(html.includes('OUT1'));
});
test('newest scan wins without changing scan target, form data or focus',async()=>{
 const h=fixture();h.dialog.values={output_tag:'CURRENT',good_qty:10};
 const first=h.inspect('output_tag','OLD'),second=h.inspect('output_tag','NEW');
 h.pending[1].resolve({message:{items:[item({code:'NEW'})]}});await second;
 const rendered=h.html.at(-1);
 h.pending[0].resolve({message:{items:[item({code:'OLD'})]}});await first;
 assert.equal(h.html.at(-1),rendered);assert(rendered.includes('NEW'));assert(!rendered.includes('OLD'));
 assert.deepEqual(h.dialog.values,{output_tag:'CURRENT',good_qty:10});
});
test('source and output snapshots coexist and exact claim IDs are sent for source refresh',async()=>{
 const h=fixture();const source=h.inspect('input:CIN1',undefined,'CIN1'),output=h.inspect('output_tag','DEST');
 assert.equal(h.requests[0].args.input_name,'CIN1');assert.equal(h.requests[0].args.scan_value,undefined);
 h.pending[0].resolve({message:{items:[item({code:'SOURCE'})]}});await source;
 h.pending[1].resolve({message:{items:[item({code:'DEST'})]}});await output;
 assert(h.html.at(-1).includes('SOURCE'));assert(h.html.at(-1).includes('DEST'));
});
test('late response is ignored after operator switch, cycle switch, dialog close or replacement',async()=>{
 for(const change of [h=>h.state.session_token='OTHER',h=>h.state.context.certificate_process.run={name:'NEW'},h=>h.visible=false,h=>h.state.active_certificate_dialog=null]){
  const h=fixture(),pending=h.inspect('output_tag','TAG');const count=h.html.length;change(h);
  h.pending[0].resolve({message:{items:[item()]}});await pending;assert.equal(h.html.length,count);
 }
});
test('read failures stay inline and leave the ordinary workflow usable',async()=>{
 const h=fixture(),pending=h.inspect('output_tag','TAG');h.pending[0].reject(Error('Read denied'));await pending;
 assert(h.html.at(-1).includes('normal source/output validation still applies'));
 assert.equal(h.state.session_token,'TOKEN');assert.equal(h.requests.length,1);
});
test('hidden or inactive dialog makes no inspection request',async()=>{
 const h=fixture();h.visible=false;await h.inspect('output_tag','TAG');assert.equal(h.requests.length,0);
});
test('actual scanner observes physical source/output scans while preserving CMD and focus routing',async()=>{
 const panel=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 const code=panel.slice(panel.indexOf('\tasync function handle_certificate_dialog_scan('),panel.indexOf('\tasync function submit_certificate_process('));
 const reads=[],focus=[],data=[],values={};
 const dialog={get_field:()=>({$input:{val(){}}}),set_value:async(k,v)=>{values[k]=v;},hide(){},cfg_capture_fields:[]};
 const state={active_certificate_dialog:{dialog,mode:'start',target:'source_tag'}};
 const env={state,globalThis:{cfg_finished_certificate_data:{inspectCertificateScan:args=>reads.push(args)}},
  frappe:{show_alert(){},msgprint(){}},__:v=>v,rearm_certificate_scanner:d=>focus.push(d),
  scanner_command_message(){},run_scanner_dialog_action(){},apply_certificate_data_scan:async(d,v)=>data.push(v)};
 vm.createContext(env);vm.runInContext(code+';globalThis.scan=handle_certificate_dialog_scan;',env);
 await env.globalThis.scan(dialog,'SOURCE');assert.equal(reads[0].field,'source_tag');
 state.active_certificate_dialog.mode='progress';state.active_certificate_dialog.target='output_tag';
 await env.globalThis.scan(dialog,'DEST');assert.equal(reads[1].field,'output_tag');
 await env.globalThis.scan(dialog,'CMD:D:20270630');assert.equal(data.length,1);assert.equal(reads.length,2);
 await env.globalThis.scan(dialog,'CFG:CMD:CERTIFICATE_EXPIRY');
 await env.globalThis.scan(dialog,'2027-06-30');assert.equal(reads.length,2);
 assert.equal(values.printed_expiry,'2027-06-30');assert(focus.length>=4);
});
