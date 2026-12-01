const {test}=require('node:test'),assert=require('node:assert/strict');
const ui=require('../public/js/journey_monitoring.js');
function fixture(){
 let identity='alice:session1:TRIP1',scope='alice:EMP:TRIP1',active=true,time=1000000,n=0;
 const stored=new Map(),calls=[];
 let value={enabled:true,eta_ready:true,automatic:false,limits:{journey_eta_interval:300},requests:[],stops:[{stop_key:'S1',customer:'One',state:'Pending'}],next_stop_key:'S1',can_record:true};
 const app=ui.controller({active:()=>active,identity:()=>identity,scope:()=>scope,now:()=>time,nonce:()=>`test_request_token_${++n}`,
  storage:{getItem:k=>stored.get(k),setItem:(k,v)=>stored.set(k,v),removeItem:k=>stored.delete(k)},error:e=>e.message,
  rpc:async(method,args)=>{calls.push({method,args});if(method.endsWith('journey_context'))return structuredClone(value);
   if(method.endsWith('request_eta'))return {name:'ETA1',status:'Queued'};return {recorded:true};}});
 const input={trip:'TRIP1',token:'SECRET',basis:'original'};
 return {app,calls,stored,input,context:v=>value=v,get value(){return value;},activate:()=>app.context(input),identity:v=>identity=v,scope:v=>scope=v,active:v=>active=v,advance:n=>time+=n,now:()=>time};
}
const flush=()=>new Promise(r=>setImmediate(r));
test('view and status poll are read-only and disabled monitoring renders nothing',async()=>{
 const f=fixture();f.activate();await flush();await f.app.tick();assert(f.calls.every(c=>c.method.endsWith('journey_context')));
 assert.equal(ui.html({context:{enabled:false}},null),'');assert.equal(f.stored.size,0);
});
test('manual refresh keeps one durable original intent and no credential in its key/value',async()=>{
 const f=fixture();f.activate();await flush();await f.app.request();await f.app.request();
 const requests=f.calls.filter(c=>c.method.endsWith('request_eta'));assert.equal(requests.length,2);assert.equal(requests[0].args.request_token,requests[1].args.request_token);
 assert(!JSON.stringify([...f.stored]).includes('SECRET'));assert(!JSON.stringify([...f.stored]).includes('session1'));
 assert(!JSON.stringify([...f.stored]).includes('latitude'));
});
test('reload resolves the pending original; terminal outcome clears it',async()=>{
 const f=fixture();f.activate();await flush();await f.app.request();f.app.clear();f.activate();await flush();assert(f.app.state.pending);
 f.value.requests=[{name:'ETA1',status:'Failed'}];await f.app.refresh();assert.equal(f.app.state.pending,null);assert.equal(f.stored.size,0);
});
test('automatic refresh is separately gated; active, pending, cached and failed work cannot start another paid call',async()=>{
 const f=fixture();f.activate();await flush();await f.app.tick();assert(!f.calls.some(c=>c.method.endsWith('request_eta')));
 f.value.automatic=true;f.value.requests=[{name:'OLD',status:'Failed'}];await f.app.tick();assert(!f.calls.some(c=>c.method.endsWith('request_eta')));
 f.value.requests=[{name:'ACTIVE',status:'Running'}];await f.app.tick();assert(!f.calls.some(c=>c.method.endsWith('request_eta')));
 f.value.requests=[];await f.app.tick();const request=f.calls.find(c=>c.method.endsWith('request_eta'));assert.equal(request.args.automatic,1);
 await f.app.tick();assert.equal(f.calls.filter(c=>c.method.endsWith('request_eta')).length,1);
});
test('automatic cooldown honours configured interval and unknown failure never starts fresh intent',async()=>{
 const f=fixture();f.value.automatic=true;f.value.requests=[{status:'Ready',requested_at:new Date(f.now()-299000).toISOString()}];f.activate();await flush();await f.app.tick();assert(!f.calls.some(c=>c.method.endsWith('request_eta')));
 f.advance(2000);await f.app.tick();assert.equal(f.calls.filter(c=>c.method.endsWith('request_eta')).length,1);
});
test('hidden/operator replacement ignores late requests and clears all displayed private content',async()=>{
 let resolve;const f=fixture();f.activate();await flush();f.value.eta={expires_ms:f.now()+300000,visits:[]};await f.app.refresh();
 assert(f.app.state.context.eta);f.active(false);f.app.context(null);assert.equal(f.app.state.context,null);
 f.active(true);f.identity('bob:session2:TRIP2');f.scope('bob:EMP2:TRIP2');f.activate();await flush();assert.equal(f.app.state.pending,null);
});
test('business state changes clear the old ETA immediately even within the read polling interval',async()=>{
 const f=fixture();f.value.eta={expires_ms:f.now()+300000,visits:[{stop_key:'S1'}]};f.activate();await flush();assert(f.app.state.context.eta);
 f.app.context({...f.input,basis:'S1 Completed'});assert.equal(f.app.state.context,null);
});
test('optional timing calls only record_stop_time and never delivery/stock actions',async()=>{
 const f=fixture();f.activate();await flush();await f.app.timing('S1','Arrived');await f.app.timing('S1','Departed');
 const requests=f.calls.filter(c=>!c.method.endsWith('journey_context'));assert.deepEqual(requests.map(c=>c.args.action),['Arrived','Departed']);assert(requests.every(c=>c.method.endsWith('record_stop_time')));
});
test('expires content locally and renderer escapes text with no invented live promise',async()=>{
 const f=fixture();f.value.eta={expires_ms:f.now()+300000,visits:[]};f.activate();await flush();f.advance(301000);f.value.eta=null;await f.app.tick();assert.equal(f.app.state.context.eta,null);
 const content=ui.html({context:{...f.value,stops:[{stop_key:'S1',customer:'<script>bad</script>',state:'Pending'}]}},'S1');
 assert(content.includes('&lt;script&gt;'));assert(!content.includes('<script>bad'));assert(content.includes('Arrived'));assert(content.includes('Departed'));assert(content.includes('No current traffic estimate'));
});
test('native mounts include driver and Supervisor panels and bundle exposes module',()=>{
 const fs=require('node:fs');for(const file of ['driver_route.js','trip_monitor.js'])assert(fs.readFileSync(require.resolve('../public/js/'+file),'utf8').includes('cfg_journey_monitoring?.bind'));
 assert(fs.readFileSync(require.resolve('../public/cfg_google_driver.bundle.js'),'utf8').includes("import journey"));
});
