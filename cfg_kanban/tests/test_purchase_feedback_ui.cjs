const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..');
function setup(){
 const alerts=[],messages=[],window={};
 const e=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const frappe={show_alert:a=>alerts.push(a),msgprint:m=>messages.push(m),utils:{escape_html:e}};
 const __=(s,args=[])=>s.replace(/\{(\d+)\}/g,(_,n)=>String(args[n]));
 vm.runInNewContext(fs.readFileSync(path.join(root,'public/js/purchase_feedback.js'),'utf8'),{window,frappe,__});
 return {alerts,messages,show:window.cfg_purchase_feedback.show,frappe,__,window};
}
test('partial PO failure stays orange, identifies retained MR/Cycle and explains retry',()=>{
 const x=setup();x.show({purchase_execution:{status:'Purchase Attention Required',attention_required:true,error:'Create permission on Purchase Order',material_request:'MR-1',cycle:'CYCLE-1'}});
 assert.equal(x.alerts.length,1);assert.equal(x.alerts[0].indicator,'orange');assert.equal(x.messages[0].indicator,'orange');
 assert.match(x.messages[0].message,/MR-1/);assert.match(x.messages[0].message,/CYCLE-1/);assert.match(x.messages[0].message,/Retry Purchase Automation/);assert.match(x.messages[0].message,/Do not trigger another/);
});
test('draft result explicitly identifies the existing PO rather than implying submission',()=>{
 const x=setup();x.show({status:'Purchase Order Draft',purchase_order:'PO-1',cycle:'CYCLE-1'});
 assert.equal(x.alerts[0].indicator,'green');assert.match(x.messages[0].message,/Purchase Order Draft/);assert.match(x.messages[0].message,/purchase-order\/PO-1/);
});
test('scanner feedback adds no modal or new focus target',()=>{
 const x=setup();x.show({purchase_execution:{status:'Purchase Attention Required',attention_required:true}},{modal:false});
 assert.equal(x.alerts[0].indicator,'orange');assert.equal(x.messages.length,0);
});
test('ERP validation text and record names cannot inject HTML into feedback',()=>{
 const x=setup();x.show({status:'Purchase Attention Required',error:'<img src=x onerror=alert(1)>',cycle:'CYCLE"<script>'});
 assert.doesNotMatch(x.messages[0].message,/<img|<script>/);assert.match(x.messages[0].message,/&lt;img/);assert.match(x.messages[0].message,/CYCLE%22%3Cscript%3E/);
});
test('Signal, Supervisor, Cycle retry and scanner use the same actual-result feedback',()=>{
 for(const p of ['public/js/cfg_kanban_signal.js','cfg_kanban/page/kanban_supervisor/kanban_supervisor.js','public/js/cfg_kanban_cycle.js','cfg_kanban/page/kanban_operator/kanban_operator.js']){
  const s=fs.readFileSync(path.join(root,p),'utf8');assert.match(s,/cfg_purchase_feedback\.show/);
 }
 const s=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');assert.match(s,/modal:false/);assert.match(s,/data-live-focus="purchase-result"/);
 assert.match(fs.readFileSync(path.join(root,'public/cfg_kanban_field_ui.bundle.js'),'utf8'),/purchase_feedback\.js/);
});
test('operator activation handles returned attention, reloads the card and keeps the existing scanner action',async()=>{
 const x=setup(),s=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 const body=s.slice(s.indexOf('\tasync function consume_card('),s.indexOf('\n\tasync function propose_runtime_selection('));
 const loaded=[],state={context:{card:{qr_code:'QR',current_state:'Available',card_type:'Physical Unit Card'}},operator:{permissions:{consume:1}},session_token:'TEST'};
 x.frappe.call=async()=>({message:{purchase_execution:{status:'Purchase Attention Required',attention_required:true}}});x.frappe.utils.get_random=()=> 'EVENT';
 const context={window:x.window,frappe:x.frappe,__:x.__,state,load_card:async qr=>loaded.push(qr)};
 vm.runInNewContext(body+'\nthis.activate=consume_card;',context);await context.activate(true);
 assert.deepEqual(loaded,['QR']);assert.equal(x.alerts.length,1);assert.equal(x.alerts[0].indicator,'orange');assert.equal(x.messages.length,0);
});
