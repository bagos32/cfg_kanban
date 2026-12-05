/* Shared-login failures reproduced with real panel/controller functions, no ERP site. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const sessionGuard=require('../public/js/operator_session.js');
const KEY='cfg_kanban_operator_session',root=process.env.CFG_LOGOUT_SOURCE||path.resolve(__dirname,'..');
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
function harness(kind){
 const data=new Map([[KEY,'TOKEN']]),calls=[];let fail=null,hold=null,active=true,health={kind:'cfg_operator_session_health',version:1,active:false,code:'EXPIRED'};
 const storage={getItem:k=>data.get(k)||null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
 const s={data,calls,storage,setFailure:e=>fail=e,setHold:p=>hold=p,setActive:v=>active=v,setHealth:v=>health=v};
 const rpc=async(method,args)=>{calls.push({method,args});if(method.endsWith('operator_session_health'))return health;if(hold)return hold;if(fail)throw fail;return {operator:{employee:'EMP'},employee:'EMP',trips:[],plans:[],returns:[],lines:[],visits:[],blockers:[],notice:'Ready',rows:[],filters:{},states:[],companies:[],counts:{}};};
 if(kind==='production'){
  const source=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
  const extract=name=>{const match=source.match(new RegExp(`\\t(?:async )?function ${name}\\(`));if(!match)return '';const tail=source.slice(match.index+1),end=tail.search(/\n\t(?:async )?function /);assert(end>=0);return source.slice(match.index,match.index+end+1);};
  class Node{empty(){return this;}hide(){return this;}is(){return active;}}
  const state={session_token:'TOKEN',operator:{employee:'EMP'},context:{private:'work'}};
  const context=vm.createContext({cfg_operator_session:sessionGuard,state,session_key:KEY,localStorage:storage,frappe:{call:async x=>({message:await rpc(x.method,x.args)}),get_route:()=>[active?'kanban-operator':'kanban-driver-route'],show_alert(){}},document:{get hidden(){return !active;}},wrapper:{},$:()=>new Node(),$operator_identity:new Node(),$current_action:new Node(),__:(v)=>v,render(){},show_operator_login(){},set_scanner_message(){},focus_scanner(){}});
  vm.runInContext(['restore_operator','sync_session_from_storage','clear_operator','is_current_panel','operator_session_expired'].map(extract).join('\n'),context);
  s.c={state};s.open=()=>context.restore_operator();s.refresh=s.open;
 }else{
  const file={'handover':'trip_handover','follow-on':'trip_continuation','qc':'return_qc_monitor'}[kind];
  const api=require(path.join(root,'public/js',file+'.js'));
  s.c=api.controller({storage,rpc,active:()=>active,source:'TEST-TRIP',warehouse:'TEST-LORRY',user:'test@example.invalid',today:'2026-12-05',render(){}});
  s.open=()=>kind==='handover'?s.c.showPage('TEST-TRIP'):kind==='qc'?s.c.show():s.c.refresh();s.refresh=()=>s.c.refresh();
 }
 return s;
}
for(const kind of ['handover','follow-on','qc','production']){
 for(const denial of ['Read permission denied on CFG Kanban Operator Session',"Not allowed: Requested By Employee 'empty'"]){
  test(`${kind}: document Read denial retains shared login and removes private work`,async()=>{
   const h=harness(kind);await h.open();h.c.state[kind==='qc'?'detail':'context']={private:'work'};h.setFailure({exc_type:'PermissionError',message:denial});try{await h.refresh();}catch(_){}
   assert.equal(h.data.get(KEY),'TOKEN');assert.equal(h.c.state[kind==='qc'?'detail':'context']??null,null);
  });
 }
 for(const reason of ['Operator session is not active; scan your operator QR again','Operator session expired due to inactivity; scan your QR again','This Kanban operator profile is inactive','Operator session belongs to a different terminal login']){
  test(`${kind}: actual authentication rejection still removes invalid login: ${reason}`,async()=>{
   const h=harness(kind);await h.open();h.setFailure({responseJSON:{exc_type:'ValidationError',_server_messages:JSON.stringify([JSON.stringify({message:reason})])}});try{await h.refresh();}catch(_){}
   assert.equal(h.data.has(KEY),false);assert.equal(h.c.state.operator,null);
  });
 }
 test(`${kind}: late expiry cannot erase a newer operator login or identity`,async()=>{
  const h=harness(kind);await h.open();const wait=deferred();h.setHold(wait.promise);const loading=h.refresh();await Promise.resolve();h.data.set(KEY,'NEW');h.c.state[kind==='production'?'session_token':'token']='NEW';h.c.state.operator={employee:'NEW'};
  wait.reject({exc_type:'ValidationError',message:'Operator session is not active; scan your operator QR again'});try{await loading;}catch(_){}
  assert.equal(h.data.get(KEY),'NEW');assert.notEqual(h.c.state.operator,null);
 });
}
test('follow-on: permission denial preserves the original pending handover',async()=>{
 const h=harness('follow-on');await h.open();const pending={user:'test@example.invalid',operator:'EMP',source:'TEST-TRIP',event:'ORIGINAL',payload:{}};
 const key='cfg_follow_on_v1:test@example.invalid:TEST-TRIP';h.data.set(key,JSON.stringify(pending));h.setFailure({exc_type:'PermissionError',message:'Read denied'});await assert.rejects(h.refresh());
 assert.equal(h.data.get(KEY),'TOKEN');assert.deepEqual(JSON.parse(h.data.get(key)),pending);assert.equal(h.c.state.context,null);assert.equal(h.c.state.operator.employee,'EMP');
});
test('production and follow-on: late hidden-panel expiry cannot clear active Driver login',async()=>{
 for(const kind of ['production','follow-on']){const h=harness(kind);await h.open();const wait=deferred();h.setHold(wait.promise);const loading=h.refresh();await Promise.resolve();h.setActive(false);wait.reject({exc_type:'ValidationError',message:'Operator session is not active; scan your operator QR again'});try{await loading;}catch(_){}assert.equal(h.data.get(KEY),'TOKEN');}
});
test('production: hidden restore makes no request and does not synchronize a new driver token',async()=>{
 const h=harness('production');h.setActive(false);h.data.set(KEY,'DRIVER');await h.open();assert.equal(h.calls.length,0);assert.equal(h.c.state.session_token,'TOKEN');assert.equal(h.data.get(KEY),'DRIVER');
});

for(const kind of ['handover','follow-on','qc','production']){
 test(`${kind}: active server session survives an expiry-like workflow failure`,async()=>{
  const h=harness(kind);await h.open();h.setHealth({kind:'cfg_operator_session_health',version:1,active:true,code:'ACTIVE'});
  h.setFailure({exc_type:'ValidationError',message:'Operator session is not active; scan your operator QR again'});try{await h.refresh();}catch(_){}
  assert.equal(h.data.get(KEY),'TOKEN');assert.equal(h.c.state[kind==='production'?'session_token':'token'],'TOKEN');
 });
}
