/* Real panel poll/load functions sharing one operator key; no site or stock. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const sessionGuard=require('../public/js/operator_session.js');
const driver=require('../public/js/driver_route.js'),KEY='cfg_kanban_operator_session';
const wait=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
function panel(kind,storage=new Map([[KEY,'TOKEN']])){
 const folder=kind.replaceAll('-','_');
 const source=fs.readFileSync(path.join(process.env.CFG_SESSION_PANEL_SOURCE||path.resolve(__dirname,'..'),`cfg_kanban/page/${folder}/${folder}.js`),'utf8');
 const fns=['load','sync_session_from_storage','clear_session','operator_session_expired','check_live_updates','live_refresh_safe','is_current_panel','load_is_current','clear_work_view','show_load_error','confirm_session_failure'];
 function extract(name){const match=source.match(new RegExp(`\\t(?:async )?function ${name}\\(`));if(!match)return '';const at=match.index,tail=source.slice(at+1),end=tail.search(/\n\t(?:async )?function /);assert(end>=0,name);return source.slice(at,at+end+1);}
 const s={route:kind,visible:true,hidden:false,calls:[],renders:0,alerts:[],state:{token:'TOKEN',operator:{employee:'EMP'},session_token:'TOKEN',tasks:kind==='kanban-tasks'?[{name:'private task'}]:[],routes:[{name:'private route'}],manifest:null,reconciliation:null,lookup:null,service_card:null,scanned_task:null,interaction_epoch:0,live_revision:'old',live_request:false}};
 class Node{constructor(){this.length=1;}find(){return new Node();}is(){return s.visible;}get(){return null;}closest(){return this;}removeClass(){return this;}addClass(){return this;}attr(){return this;}html(){return this;}text(v){s.alerts.push(v);return this;}empty(){s.renders++;return this;}on(){return this;}trigger(){return this;}}
 const wrapper={},$=value=>{const n=new Node();if(typeof value==='string'&&/modal:visible|freeze:visible/.test(value))n.length=0;return n;};
 const read=async({method,args})=>{s.calls.push({method,args});const name=method.split('.').at(-1);if(name==='operator_session_health')return {message:s.health||{kind:'cfg_operator_session_health',version:1,active:false,code:'EXPIRED'}};if(name==='operator_session_status')return{message:{employee:'EMP'}};if(name.endsWith('live_revision'))return s.liveResponse?s.liveResponse():{message:{revision:'new'}};if(s.response)return s.response(method,args);throw{exc_type:'PermissionError',message:'Read denied on CFG Kanban Operator Session'};};
 const context=vm.createContext({cfg_operator_session:sessionGuard,state:s.state,session_key:KEY,last_manifest_key:'LAST',last_reconciliation_key:'COUNT',frappe:{call:read,get_route:()=>[s.route],dom:{freeze_count:0},utils:{escape_html:String}},
  $,_:x=>x,__:x=>x,wrapper,page:{main:{}},document:{get hidden(){return s.hidden;}},localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},
  $scanner:new Node(),$compact_identity:new Node(),$identity:new Node(),$lookup:new Node(),$active:new Node(),$reconciliation:new Node(),$list:new Node(),$active_root:new Node(),$root:new Node(),
  render_identity:()=>s.renders++,render_lookup:()=>s.renders++,render_list:()=>s.renders++,render_active:()=>s.renders++,render_reconciliation:()=>s.renders++,render_task_view:()=>s.renders++,
  update_scanner_mode(){},show_login:()=>s.renders++,show_login_required:()=>s.renders++,focus_scanner(){},scanner_error:message=>s.alerts.push(message),restore_task_scanner:message=>s.alerts.push(message),
  task_list_args:()=>({operator_session_token:s.state.token,service_card:null,scanned_task:null}),server_error_message:(err,fallback)=>err.message||fallback,
  refresh_list:async()=>true,refresh_live_work_context:async()=>true,render_task_section(){},frappe_alert(){}});
 context.frappe.show_alert=()=>{};
 vm.runInContext(fns.map(extract).join('\n'),context);s.api=context;s.storage=storage;return s;
}
for(const kind of ['kanban-logistics','kanban-tasks']){
 test(`${kind}: hidden poll must not synchronize and delete a Driver login`,async()=>{
  const s=panel(kind);s.route='kanban-driver-route';s.visible=false;s.storage.set(KEY,'DRIVER-TOKEN');
  await s.api.check_live_updates();assert.equal(s.storage.get(KEY),'DRIVER-TOKEN');assert.equal(s.calls.length,0);assert.equal(s.state.token,'TOKEN');
 });
 test(`${kind}: background browser tab makes no poll request`,async()=>{
  const s=panel(kind);s.hidden=true;s.storage.set(KEY,'DRIVER-TOKEN');await s.api.check_live_updates();assert.equal(s.calls.length,0);assert.equal(s.storage.get(KEY),'DRIVER-TOKEN');
 });
 test(`${kind}: late denied load cannot restart itself after route/operator switch`,async()=>{
  const s=panel(kind),pending=wait();s.response=()=>pending.promise;const loading=s.api.load();for(let i=0;i<8;i++)await Promise.resolve();
  s.route='kanban-driver-route';s.visible=false;s.storage.set(KEY,'NEW-DRIVER');pending.reject({exc_type:'PermissionError',message:'Native read denied'});await loading;
  assert.equal(s.storage.get(KEY),'NEW-DRIVER');assert.equal(s.renders,kind==='kanban-tasks'?1:0);assert.equal(s.calls.filter(r=>r.args.operator_session_token==='NEW-DRIVER').length,0);
 });
 test(`${kind}: visible permission rejection removes work but retains operator credential`,async()=>{
  const s=panel(kind);await s.api.load();assert.equal(s.storage.get(KEY),'TOKEN');assert.equal(s.state.token,'TOKEN');assert.equal((kind==='kanban-tasks'?s.state.tasks:s.state.routes).length,0);assert(s.alerts.length);
 });
 test(`${kind}: true active-session expiry still requires a new operator login`,async()=>{
  const s=panel(kind);s.response=async()=>{throw{responseJSON:{exception:'frappe.ValidationError: Operator session expired due to inactivity'}};};await s.api.load();assert.equal(s.storage.has(KEY),false);assert.equal(s.state.token,null);
 });
 test(`${kind}: a late expiry reply from a hidden page cannot delete current login`,async()=>{
  const s=panel(kind),pending=wait();s.response=()=>pending.promise;const loading=s.api.load();for(let i=0;i<8;i++)await Promise.resolve();s.route='kanban-driver-route';s.visible=false;
  pending.reject({responseJSON:{exception:'Operator session is not active'}});await loading;assert.equal(s.storage.get(KEY),'TOKEN');
 });
 test(`${kind}: returning to the panel synchronizes the newly scanned operator`,async()=>{
  const s=panel(kind);s.storage.set(KEY,'NEW-DRIVER');s.response=async()=>({message:kind==='kanban-logistics'?{operator:{employee:'NEW'},routes:[]} : []});
  await s.api.check_live_updates();assert.equal(s.storage.get(KEY),'NEW-DRIVER');assert.equal(s.state.token,'NEW-DRIVER');assert(s.calls.length>0);
 });
}
test('limited Driver stays signed in through repeated hidden native-panel polls',async()=>{
 const shared=new Map([[KEY,'OLD']]),panels=['kanban-logistics','kanban-tasks'].map(k=>panel(k,shared));shared.set(KEY,'DRIVER');
 const app=driver.controller({storage:{getItem:k=>shared.get(k)||null,setItem:(k,v)=>shared.set(k,v),removeItem:k=>shared.delete(k)},render(){},
  call:async method=>method.endsWith('get_driver_trips')?{operator:{employee:'SHAH'},trips:[{name:'TRIP'}]}:{trip:{name:'TRIP'},stops:[]}});
 await app.show('TRIP');for(let n=0;n<5;n++){for(const p of panels){p.route='kanban-driver-route';p.visible=false;await p.api.check_live_updates();}await app.refresh('TRIP',false);}
 assert.equal(shared.get(KEY),'DRIVER');assert.equal(app.state.operator.employee,'SHAH');assert.equal(app.state.detail.trip.name,'TRIP');assert(panels.every(p=>p.calls.length===0));
});

test('late success cannot repopulate a hidden panel with the previous operator data',async()=>{
 for(const kind of ['kanban-logistics','kanban-tasks']){
  const s=panel(kind),pending=wait();s.response=()=>pending.promise;const loading=s.api.load();for(let i=0;i<8;i++)await Promise.resolve();
  const rendered=s.renders;s.route='kanban-driver-route';s.visible=false;s.storage.set(KEY,'NEW');
  pending.resolve({message:kind==='kanban-logistics'?{operator:{employee:'OLD'},routes:[{name:'SECRET'}]}:[{name:'SECRET'}]});await loading;
  assert.equal(s.storage.get(KEY),'NEW');assert.equal(s.renders,rendered);
 }
});

test('deactivated profiles remain real sign-in failures on both native panels',async()=>{
 for(const kind of ['kanban-logistics','kanban-tasks']){
  const s=panel(kind);s.response=async()=>{throw{responseJSON:{_server_messages:JSON.stringify([JSON.stringify({message:'This Kanban operator profile is inactive'})])}};};
  await s.api.load();assert.equal(s.storage.has(KEY),false);assert.equal(s.state.token,null);
 }
});

test('flat Frappe profile-deactivation messages retain real authentication handling',()=>{
 for(const kind of ['kanban-logistics','kanban-tasks']){
  const s=panel(kind);const expired={_server_messages:JSON.stringify([JSON.stringify({message:'This Kanban operator profile is inactive'})])};
  assert.equal(s.api.operator_session_expired(expired),true);
  assert.equal(s.api.operator_session_expired({message:'Read permission denied on CFG Kanban Operator Session'}),false);
 }
});

test('a hidden panel cannot continue a load after its revision probe completes',async()=>{
 for(const kind of ['kanban-logistics','kanban-tasks']){
  const s=panel(kind),pending=wait();s.liveResponse=()=>pending.promise;
  const loading=s.api.load();for(let i=0;i<8;i++)await Promise.resolve();s.route='kanban-driver-route';s.visible=false;
  pending.resolve({message:{revision:'new'}});await loading;
  assert.equal(s.calls.some(row=>row.method.endsWith('get_open_tasks')||row.method.endsWith('get_logistics_console')),false);assert.equal(s.storage.get(KEY),'TOKEN');
 }
});

for(const kind of ['kanban-logistics','kanban-tasks']){
 test(`${kind}: an expiry-like read rejection cannot delete a server-confirmed active credential`,async()=>{
  const s=panel(kind);s.health={kind:'cfg_operator_session_health',version:1,active:true,code:'ACTIVE'};
  s.response=async()=>{throw {exc_type:'ValidationError',message:'Operator session is not active; scan your operator QR again'};};
  await s.api.load();assert.equal(s.storage.get(KEY),'TOKEN');assert.equal(s.state.token,'TOKEN');assert.equal((kind==='kanban-tasks'?s.state.tasks:s.state.routes).length,0);
  assert(s.calls.some(row=>row.method.endsWith('operator_session_health')));
 });
 test(`${kind}: visible workspace cannot poll or clear a Driver login`,async()=>{
  const s=panel(kind);s.route='cfg-kanban';s.visible=true;s.hidden=false;s.storage.set(KEY,'DRIVER');
  await s.api.check_live_updates();assert.equal(s.calls.length,0);assert.equal(s.storage.get(KEY),'DRIVER');
 });
}
