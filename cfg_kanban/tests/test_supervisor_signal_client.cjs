const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {create, KEY} = require('../public/js/supervisor_signal_client.js');
function fixture(existing) {
    const map=existing || new Map(), calls=[];
    let employee='EMP', session='TOKEN', failure=null, reply={signal:'SIGNAL'}, polls=[], count=0;
    const options={storage:{getItem:key=>map.get(key)||null,setItem:(key,value)=>map.set(key,value),removeItem:key=>map.delete(key)},
        owner:()=>employee,token:()=>session,nonce:()=>`event-000000000000${++count}`,active:()=>true,
        wait:async()=>{},rpc:async(method,args)=>{calls.push({method,args});if(failure)throw failure;
            return method.endsWith('get_job')?polls.shift():reply;}};
    return {client:create(options),map,calls,options,employee:value=>employee=value,session:value=>session=value,
        reply:value=>reply=value,polls:value=>polls=value,failure:value=>failure=value};
}
test('native reply keeps original API and clears the completed request',async()=>{
    const f=fixture();f.employee('native');f.session(null);
    assert.deepEqual(await f.client.perform('approve',{signal_name:'SIGNAL'}),{signal:'SIGNAL'});
    assert.equal(f.map.size,0);
});
test('mirror queues visibly, polls its fixed result API, and returns the original result',async()=>{
    const f=fixture();f.reply({supervisor_bridge_job:'KSB-1',state:'Queued',message:'Queued'});
    f.polls([{supervisor_bridge_job:'KSB-1',state:'Running',message:'Running'},
        {supervisor_bridge_job:'KSB-1',state:'Completed',result:{signal:'SIGNAL'}}]);
    assert.equal((await f.client.perform('approve',{signal_name:'SIGNAL'})).signal,'SIGNAL');
    assert.equal(f.calls.length,3);assert.equal(f.calls[1].method,'cfg_kanban.services.supervisor_bridge.get_job');
    assert.equal(f.map.size,0);
});
test('lost acknowledgement retains the same event and exact cancellation inputs on retry',async()=>{
    const f=fixture();f.failure(Error('Network'));
    await assert.rejects(()=>f.client.perform('cancel',{signal_name:'SIGNAL',reason:'Mistake'}));
    const first=f.calls[0].args;
    const g=fixture(f.map);await g.client.perform('cancel',{signal_name:'SIGNAL',reason:'Mistake'});
    assert.deepEqual(g.calls[0].args,first);
});
test('pending storage contains no operator session token',async()=>{
    const f=fixture();f.failure(Error('lost'));
    await assert.rejects(()=>f.client.perform('approve',{signal_name:'SIGNAL'}));
    assert(!f.map.get(KEY).includes('TOKEN'));
});
test('another employee or Signal cannot overwrite an unresolved request',async()=>{
    const f=fixture();f.failure(Error('lost'));await assert.rejects(()=>f.client.perform('approve',{signal_name:'SIGNAL'}));
    const stored=f.map.get(KEY);f.employee('OTHER');
    await assert.rejects(()=>f.client.perform('approve',{signal_name:'SIGNAL'}),/different Supervisor/);
    assert.equal(f.map.get(KEY),stored);
});
test('a cancellation retry cannot edit the original reason',async()=>{
    const f=fixture();f.failure(Error('lost'));await assert.rejects(()=>f.client.perform('cancel',{signal_name:'SIGNAL',reason:'First'}));
    await assert.rejects(()=>f.client.perform('cancel',{signal_name:'SIGNAL',reason:'Changed'}),/original cancellation/);
});
test('confirmed worker denial is an actionable error, never a silent success',async()=>{
    const f=fixture();f.reply({supervisor_bridge_job:'KSB-2',state:'Denied',message:'Review mirrored rights'});
    await assert.rejects(()=>f.client.perform('approve',{signal_name:'SIGNAL'}),/Review mirrored rights.*KSB-2/);
    assert.equal(f.map.size,0);
});
test('double tap sends one RPC',async()=>{
    const f=fixture();let finish;
    f.options.rpc=()=>new Promise(resolve=>finish=resolve);
    // create() captures the RPC implementation at construction.
    const client=create(f.options);
    const first=client.perform('approve',{signal_name:'SIGNAL'});
    await assert.rejects(()=>client.perform('approve',{signal_name:'SIGNAL'}),/still being processed/);
    finish({signal:'SIGNAL'});await first;
});
test('switching operator while waiting retains the request and refuses the old result',async()=>{
    const f=fixture();f.reply({supervisor_bridge_job:'KSB-1',state:'Queued',message:'Queued'});
    f.options.wait=async()=>f.employee('OTHER');
    f.polls([{supervisor_bridge_job:'KSB-1',state:'Completed',result:{signal:'SIGNAL'}}]);
    const client=create(f.options);
    await assert.rejects(()=>client.perform('approve',{signal_name:'SIGNAL'}),/identity changed/);
    assert(f.map.has(KEY));
});
test('storage failure prevents posting',async()=>{
    const f=fixture();f.options.storage.setItem=()=>{throw Error('No storage');};
    await assert.rejects(()=>create(f.options).perform('approve',{signal_name:'SIGNAL'}));
    assert.equal(f.calls.length,0);
});
test('invalid saved request is retained and cannot become a fresh duplicate',async()=>{
    const f=fixture();f.map.set(KEY,'garbled');
    await assert.rejects(()=>f.client.perform('approve',{signal_name:'SIGNAL'}),/cannot be read/);
    assert.equal(f.map.get(KEY),'garbled');assert.equal(f.calls.length,0);
});
test('the real Supervisor page passes identity and pauses refresh while a decision is pending',()=>{
    const panel=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_supervisor/kanban_supervisor.js'),'utf8');
    assert(panel.includes('operator_session_token: operatorToken'));
    assert(panel.includes('if (state.busy ||'));
    assert(panel.includes('state.signalClient.perform'));
    assert(panel.includes('operatorToken !== localStorage.getItem'));
    assert(panel.includes('Supervisor action not completed'));
    assert(!panel.includes('removeItem("cfg_kanban_operator_session")'));
    assert(panel.includes('row.permission_mode === \'Mirrored ERP Roles\''));
});
