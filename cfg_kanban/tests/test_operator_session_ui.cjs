const test=require('node:test'),assert=require('node:assert/strict');
const guard=require('../public/js/operator_session.js'),driver=require('../public/js/driver_route.js');
const failure={exc_type:'ValidationError',message:'Operator session is not active; scan your operator QR again'};
const reply=(active,code=active?'ACTIVE':'EXPIRED')=>({kind:'cfg_operator_session_health',version:1,active,code});
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return{promise,resolve};};
function storage(){const values=new Map([['cfg_kanban_operator_session','PRIVATE-TOKEN']]);return {values,getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)};}
test('ordinary Employee or Operator Session document denials cannot become sign-out',async()=>{
 for(const message of ["Employee 'empty' is not permitted",'Read permission denied on CFG Kanban Operator Session']){
  let calls=0;assert.equal(await guard.confirmInvalid({token:'T',error:{exc_type:'PermissionError',message},call:()=>calls++}),null);assert.equal(calls,0);
 }
});
test('an expiry-like workflow error cannot sign out a server-confirmed active session',async()=>{
 let request;assert.equal(await guard.confirmInvalid({token:'T',error:failure,call:async(method,args)=>{request={method,args};return reply(true);}}),null);
 assert.equal(request.method,'cfg_kanban.api.operator.operator_session_health');assert.equal(request.args.operator_session_token,'T');
});
test('only a recognized explicit inactive protocol reply confirms an automatic sign-out',async()=>{
 for(const value of [undefined,{}, {active:false}, {...reply(false),active:'false'}, {...reply(false),version:2}, {...reply(false),kind:'other'},reply(false,'__proto__'),reply(false,'ACTIVE')]){
  assert.equal(await guard.confirmInvalid({token:'T',error:failure,call:async()=>value}),null);
 }
 for(const code of ['INACTIVE','SWITCHED','EXPIRED','WRONG_TERMINAL','WRONG_BROWSER','PROFILE_INACTIVE','DEVELOPMENT_DISABLED']){
  const result=await guard.confirmInvalid({token:'T',error:failure,call:async()=>reply(false,code)});assert.equal(result.code,code);assert(result.message.includes('Scan your operator QR again'));
 }
});
test('failed, denied or unreachable health checks retain the credential',async()=>{
 for(const error of [new Error('Offline'),{exc_type:'PermissionError',message:'Read denied'},{exc_type:'AuthenticationError'}])assert.equal(await guard.confirmInvalid({token:'T',error:failure,call:async()=>{throw error;}}),null);
});
test('parallel failures share one health request and a later request rechecks revocation',async()=>{
 const wait=deferred();let calls=0;const args={token:'SHARED',error:failure,call:async()=>{calls++;return wait.promise;}};
 const a=guard.confirmInvalid(args),b=guard.confirmInvalid(args);await Promise.resolve();assert.equal(calls,1);wait.resolve(reply(true));assert.deepEqual(await Promise.all([a,b]),[null,null]);
 const next=await guard.confirmInvalid({...args,call:async()=>{calls++;return reply(false);}});assert.equal(calls,2);assert.equal(next.code,'EXPIRED');
});
test('hidden or replaced operator cannot start a check or apply a delayed invalid result',async()=>{
 let calls=0;assert.equal(await guard.confirmInvalid({token:'T',error:failure,current:()=>false,call:()=>calls++}),null);assert.equal(calls,0);
 let current=true;const wait=deferred(),pending=guard.confirmInvalid({token:'T',error:failure,current:()=>current,call:()=>wait.promise});current=false;wait.resolve(reply(false));assert.equal(await pending,null);
});
test('cross-page reason contains only known status, fixed panel name and time, never the credential',()=>{
 const s=storage();guard.recordEnd(s,{code:'EXPIRED',message:'PRIVATE-TOKEN'},'Logistics');const entry=JSON.parse(s.getItem('cfg_kanban_operator_session_end_v1'));
 assert.deepEqual(Object.keys(entry).sort(),['at','code','source']);assert(!JSON.stringify(entry).includes('PRIVATE-TOKEN'));assert.match(guard.endMessage(s),/Logistics/);
 s.setItem('cfg_kanban_operator_session_end_v1',JSON.stringify({code:'EXPIRED',source:'<script>',at:Date.now()}));assert.equal(guard.endMessage(s),'');
 guard.recordEnd(s,{code:'EXPIRED'},'Driver Route');entry.at=Date.now()-121000;s.setItem('cfg_kanban_operator_session_end_v1',JSON.stringify(entry));assert.equal(guard.endMessage(s),'');guard.clearEnd(s);assert.equal(guard.endMessage(s),'');
});
for(const health of [reply(true),null])test(`Driver refresh retains identity and token when health is ${health?'active':'unverifiable'}`,async()=>{
 const s=storage();let reject=false;const app=driver.controller({storage:s,render(){},call:async method=>{
  if(method.endsWith('operator_session_health'))return health;
  if(reject)throw failure;
  return method.endsWith('get_driver_trips')?{operator:{employee:'EMP'},trips:[]}:{trip:{name:'TEST'},stops:[]};
 }});
 await app.show('TEST');reject=true;await app.refresh('TEST',false);
 assert.equal(s.getItem('cfg_kanban_operator_session'),'PRIVATE-TOKEN');assert.equal(app.state.operator.employee,'EMP');assert(app.state.stale);assert.equal(app.state.detail,null);
});
test('confirmed expiry propagates a readable reason to another Driver page without exposing old work',async()=>{
 const s=storage(),app=driver.controller({storage:s,render(){},call:async()=>({operator:{employee:'EMP'},trips:[]})});await app.show();
 guard.recordEnd(s,{code:'SWITCHED'},'Logistics');s.removeItem('cfg_kanban_operator_session');await app.refresh();assert.equal(app.state.operator,null);assert.match(app.state.error,/another operator/);
 app.changeOperator();assert.equal(guard.endMessage(s),'');
});

test('a foreign-browser token is cleared only after the matching read-only health verdict',async()=>{
 const error={message:'Operator session belongs to a different browser; scan your operator QR again'};
 assert(guard.candidate(error));
 const result=await guard.confirmInvalid({token:'FOREIGN',error,call:async()=>reply(false,'WRONG_BROWSER')});
 assert.equal(result.code,'WRONG_BROWSER');assert.match(result.message,/tablet/);
 assert.equal(await guard.confirmInvalid({token:'CURRENT',error,call:async()=>reply(true)}),null);
});
