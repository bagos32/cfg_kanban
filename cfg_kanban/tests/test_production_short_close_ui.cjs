'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const api=require('../public/js/production_short_close.js');
function harness(){
 const data={work_order:'WO',facts:{planned_qty:100,reported_good_qty:75}};
 const values=new Map(),calls=[];let owner='SARA:START1',count=0,mode='normal';
 const storage={getItem:key=>values.get(key)||null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
 const env={cycle:'CYCLE',initialOwner:owner,owner:()=>owner,storage,nonce:()=>`stable-request-${++count}`,render:()=>{},close:()=>{env.closed=true;},success:async()=>{},wait:async()=>{},
  rpc:async(method,args)=>{calls.push({method,args});if(method.endsWith('get_context'))return structuredClone(data);
   if(method.endsWith('submit_action')){if(mode==='lost'){mode='normal';throw new Error('connection lost');}return {supervisor_bridge_job:'JOB',state:'Queued'};}
   if(method.endsWith('get_job'))return {supervisor_bridge_job:'JOB',state:mode==='denied'?'Denied':'Completed',message:mode==='denied'?'Wrong Company':'Completed'};
   throw Error(method);}};
 return {c:api.controller(env),calls,env,data,storage,setOwner:value=>owner=value,setMode:value=>mode=value};
}
test('scanner request requires explicit choice, quantity and reason',async()=>{
 const h=harness();await h.c.refresh();await assert.rejects(()=>h.c.confirm(),/Choose a numbered/);
 await h.c.scan('CFG:SELECT:1');await h.c.scan('CFG:QTY:GOOD:75');
 await assert.rejects(()=>h.c.confirm(),/detailed reason/);await h.c.scan('Missing 25 were never produced');await h.c.scan('CFG:CMD:CONFIRM');
 const sent=h.calls.find(row=>row.method.endsWith('submit_action')).args;
 assert.equal(sent.physical_good_qty,75);assert.equal(sent.reason,'Missing 25 were never produced');assert.equal(sent.action,'Request Short Close');
 assert.equal(h.c.state.pending,null);
});
test('lost acknowledgement retries the same payload and key',async()=>{
 const h=harness();await h.c.refresh();h.c.choose('Request Short Close');h.c.state.qty=75;h.c.state.reason='Not produced';h.setMode('lost');
 await assert.rejects(()=>h.c.confirm(),/connection lost/);await h.c.confirm();
 const sent=h.calls.filter(row=>row.method.endsWith('submit_action'));assert.equal(sent.length,2);assert.deepEqual(sent[0].args,sent[1].args);
});
test('server worker denial is visible and releases only the rejected pending request',async()=>{
 const h=harness();await h.c.refresh();h.c.choose('Request Short Close');h.c.state.qty=75;h.c.state.reason='Not produced';h.setMode('denied');
 await assert.rejects(()=>h.c.confirm(),/Wrong Company.*JOB/);assert.equal(h.c.state.pending,null);
});
test('another session cannot mutate or claim the pending request; Cancel is safe',async()=>{
 const h=harness();await h.c.refresh();h.setOwner('SARA:START2');await assert.rejects(()=>h.c.scan('CFG:CMD:CONFIRM'),/Operator changed/);
 await h.c.scan('CFG:CMD:CANCEL');assert.equal(h.env.closed,true);assert.equal(h.calls.length,1);
});
test('approval/replanning/finalization stay distinct, old states cannot be selected',async()=>{
 const h=harness();h.data.short_close={name:'SC',status:'Requested'};await h.c.refresh();
 await assert.rejects(()=>h.c.scan('CFG:CMD:SHORT_CLOSE_FINALIZE'),/not available/);await h.c.scan('CFG:CMD:SHORT_CLOSE_APPROVE');assert.equal(h.c.state.action,'Approve Short Close');
 assert.deepEqual(api.choices({short_close:{status:'Approved'}}),['Replan Short Close','Withdraw Short Close']);
 assert.deepEqual(api.choices({short_close:{status:'Awaiting ERP Settlement'}}),['Finalize Short Close']);assert.deepEqual(api.choices({short_close:{status:'Completed'}}),[]);
});
test('production actions have catalogue, global dispatch, touch access and scanner focus',()=>{
 const root=path.resolve(__dirname,'..'),panel=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 const catalog=fs.readFileSync(path.join(root,'api/operator.py'),'utf8');
 for(const command of Object.keys(api.commands)){assert.ok(catalog.includes(`CFG:CMD:${command}`));assert.ok(panel.includes(`${command}: () => open_production_short_close`));}
 assert.ok(panel.includes('if (state.active_short_close) return state.active_short_close.scan(value)'));
 assert.ok(panel.includes('add_action($actions, __("Supervisor Short Close")'));
 assert.ok(panel.includes('if (state.active_short_close) return state.active_short_close.focus()'));
});
