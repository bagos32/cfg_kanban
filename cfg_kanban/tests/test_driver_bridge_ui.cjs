/* Real page-local bridge RPC facade with offline native responses. */
const assert=require('node:assert/strict');
const {facade}=require('../public/js/driver_bridge_client.js');
function fixture(){
 const s={token:'QR-SECRET',active:true,calls:[],answers:[],waits:0};
 const native={utils:{get_random:()=>String(++s.waits).padStart(24,'r')},call:async args=>{
  s.calls.push(args);const answer=s.answers.shift();if(answer instanceof Error)throw answer;
  if(typeof answer==='function')return answer(args);return answer||{message:{}};
 }};
 s.native=native;s.f=facade(native,{token:()=>s.token,active:()=>s.active,wait:async()=>{s.waits++;s.onwait?.();}});
 s.job=(state='Queued',extra={})=>({message:{_cfg_driver_bridge:true,job_name:'DBJ-1',state,...extra}});
 s.call=(method='cfg_kanban.services.driver_routes.get_driver_trip',args={trip_name:'TRIP',operator_session_token:s.token},extra={})=>s.f.call({method,args,...extra});
 return s;
}
const tests=[];function test(name,fn){tests.push([name,fn]);}
test('only known driver APIs use the bridge and unrelated native calls keep their result',async()=>{
 const s=fixture();s.answers=[{message:{native:true}}];const result=await s.call('frappe.client.get_list',{doctype:'Item'});
 assert.equal(s.calls[0].method,'frappe.client.get_list');assert(result.message.native);assert.notEqual(s.f,s.native);
});
test('queued read polls the same private receipt and unwraps the authorised DTO',async()=>{
 const s=fixture();s.answers=[s.job(),s.job('Running'),s.job('Completed',{value:{trip:{name:'TRIP'}}})];
 const result=await s.call();assert.equal(result.message.trip.name,'TRIP');assert(s.calls[0].method.endsWith('.dispatch'));
 assert(s.calls.slice(1).every(c=>c.method.endsWith('.result')&&c.args.job_name==='DBJ-1'));
});
test('one mutation submits once and keeps its original action identity',async()=>{
 const s=fixture();s.answers=[s.job(),s.job('Completed',{value:{status:'Recorded'}})];
 const result=await s.call('cfg_kanban.services.driver_route_actions.perform_driver_action',{trip_name:'TRIP',event_token:'ORIGINAL-EVENT',action:'Start Route'});
 assert.equal(result.message.status,'Recorded');assert.equal(s.calls[0].args.request_token,'ORIGINAL-EVENT');
 assert.equal(s.calls.filter(c=>c.method.endsWith('.dispatch')).length,1);
});
test('callback receives the final result once rather than an unfinished envelope',async()=>{
 const s=fixture();s.answers=[s.job(),s.job('Completed',{value:{status:'Recorded'}})];const received=[];
 await s.call(undefined,undefined,{callback:r=>received.push(r)});assert.equal(received.length,1);assert.equal(received[0].message.status,'Recorded');
});
test('permission rejection retains the operator token and exposes no private diagnostic',async()=>{
 const s=fixture();s.answers=[s.job(),s.job('Denied',{message:'Review Company and mirrored permissions'})];
 await assert.rejects(()=>s.call(),e=>e.exc_type==='DriverBridgeRejected'&&!e.message.includes('private valuation'));
 assert.equal(s.token,'QR-SECRET');assert.equal(s.calls.filter(c=>c.method.endsWith('.dispatch')).length,1);
});
test('operator switch discards the old result without clearing the new login',async()=>{
 const s=fixture();s.answers=[s.job()];s.onwait=()=>{s.token='NEW-OPERATOR';};
 await assert.rejects(()=>s.call(),e=>e.exc_type==='DriverActionConflict');assert.equal(s.token,'NEW-OPERATOR');assert.equal(s.calls.length,1);
});
test('leaving the page stops result polling and never resubmits a write',async()=>{
 const s=fixture();s.answers=[s.job()];s.onwait=()=>{s.active=false;};await assert.rejects(()=>s.call(),e=>e.exc_type==='DriverActionConflict');assert.equal(s.calls.length,1);
});
test('an expired result preserves the original request for reconciliation',async()=>{
 const s=fixture();s.answers=[s.job('Completed',{expired:true,message:'Result expired; reconcile the original'})];
 await assert.rejects(()=>s.call(),e=>e.exc_type==='DriverActionConflict');assert.equal(s.calls.length,1);assert.equal(s.token,'QR-SECRET');
});
test('uncertain worker state does not invent a fresh posting request',async()=>{
 const s=fixture();s.answers=[s.job('Needs Reconciliation',{message:'Interrupted Driver execution'})];
 await assert.rejects(()=>s.call(),e=>e.exc_type==='DriverActionConflict');assert.equal(s.calls.length,1);
});
test('browser pairing remains on the real browser session instead of the private worker',async()=>{
 const s=fixture();s.answers=[{message:{status:'approved'}}];await s.call('cfg_kanban.services.label_bridge_pairing.pairing',{action:'status',driver_print_ticket:'scoped-ticket'});
 assert.equal(s.calls[0].method,'cfg_kanban.services.label_bridge_pairing.pairing');assert.equal(s.calls[0].args.driver_print_ticket,'scoped-ticket');
});
test('signature lookup uses the scoped read worker and retains the original print job on denial',async()=>{
 const s=fixture(),args={trip_name:'TRIP',print_job:'PRINT',delivery_note:'DN',proof_name:'PROOF',media_id:'IMAGE',version:'V',operator_session_token:s.token};
 s.answers=[s.job(),s.job('Completed',{value:{url:'https://private-s3.example/signed'}})];
 const result=await s.call('cfg_kanban.services.delivery_note_printing.driver_signature_view_url',args);
 assert.equal(result.message.url,'https://private-s3.example/signed');assert(s.calls[0].method.endsWith('.dispatch'));
 assert.deepEqual(s.calls[0].args.arguments,args);
 const denied=fixture();denied.answers=[denied.job('Denied',{message:'Evidence Read denied'})];
 await assert.rejects(()=>denied.call('cfg_kanban.services.delivery_note_printing.driver_signature_view_url',args),/Evidence Read denied/);
 assert.equal(denied.calls.length,1);assert.equal(denied.token,'QR-SECRET');
});
test('known Driver APIs can return a native result with no worker polling',async()=>{
 const s=fixture(),value={trip:{name:'TRIP'}},received=[];
 s.answers=[{message:value}];const result=await s.call(undefined,undefined,{callback:r=>received.push(r)});
 assert.deepEqual(result.message,value);assert.equal(s.calls.length,1);assert.equal(received.length,1);
 assert(s.calls[0].method.endsWith('.dispatch'));
});
test('native Driver result is discarded after switching operator',async()=>{
 const s=fixture();s.answers=[()=>{s.token='NEW-OPERATOR';return {message:{trip:{name:'OLD'}}};}];
 await assert.rejects(()=>s.call(),e=>e.exc_type==='DriverActionConflict');
 assert.equal(s.token,'NEW-OPERATOR');assert.equal(s.calls.length,1);
});
test('native Driver result is discarded after leaving the route page',async()=>{
 const s=fixture();s.answers=[()=>{s.active=false;return {message:{trip:{name:'OLD'}}};}];
 await assert.rejects(()=>s.call(),e=>e.exc_type==='DriverActionConflict');assert.equal(s.calls.length,1);
});
test('native device lease responses preserve existing background publisher behavior',async()=>{
 const s=fixture();s.active=false;s.answers=[{message:{accepted:true}}];
 const result=await s.call('cfg_kanban.services.trip_gps.publish_position',{trip_name:'TRIP',lease_id:'LEASE',sequence_no:1,position_data:{latitude:1,longitude:2}});
 assert.equal(result.message.accepted,true);assert.equal(s.calls.length,1);
});
(async()=>{for(const [name,fn] of tests){await fn();console.log('ok '+name);}console.log(`${tests.length} Driver bridge UI checks passed`);})().catch(error=>{console.error(error);process.exitCode=1;});
