const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_logistics/kanban_logistics.js'),'utf8');
function code(name) {
 const start = source.indexOf(`\tasync function ${name}(`) >= 0 ? source.indexOf(`\tasync function ${name}(`) : source.indexOf(`\tfunction ${name}(`);
 assert.ok(start>=0,name);
 const rest=source.slice(start+1),next=rest.search(/\n\t(?:async )?function /);
 return next<0?rest:rest.slice(0,next);
}
function fixture(call) {
 const calls=[],messages=[],focus=[],state={token:'TOKEN',manifest:{name:'KMF1',state:'Prepared',manifest_type:'Internal Warehouse Transfer'}};
 const node={find:()=>node,prop:()=>node,text:()=>node};
 const env={state,session_key:'session',localStorage:{getItem:()=>state.token,setItem(){},removeItem(){}},
  is_current_panel:()=>true,TERMINAL_STATES:new Set(['Received']),$active:node,$scanner:node,
  __:(s,args=[])=>s.replace(/\{(\d+)\}/g,(_,i)=>args[i]),setTimeout:fn=>fn(),
  unique_token:()=> 'EVT',render_active(){},refresh_list:async()=>{},focus_scanner:()=>focus.push(true),
  scanner_error:msg=>messages.push(msg),server_error_message:(err,fallback)=>err.message||err.responseJSON?.exception||fallback,
  frappe:{call:async opts=>{calls.push(opts);return await call(opts,state)},utils:{escape_html:s=>s},
   msgprint:opts=>messages.push(opts.message),confirm:(msg,fn)=>{env.confirm=fn;}}};
 vm.createContext(env);
 for(const name of ['wait_dispatch','dispatch_failure','manifest_action','confirm_dispatch'])vm.runInContext(code(name),env);
 return {env,calls,messages,focus,state};
}
const queued={_cfg_dispatch_bridge:true,job_name:'CMD1',state:'Pending'};

test('queued posting polls status and reads the Manifest, without another mutation',async()=>{
 const f=fixture(async opts=>({message:opts.method.endsWith('.confirm_dispatch')?queued:
  opts.method.endsWith('.result')?{...queued,state:'Completed',value:{manifest_name:'KMF1'}}:{name:'KMF1',state:'Received'}}));
 await f.env.manifest_action('confirm_dispatch','Dispatch');
 assert.equal(f.calls.filter(r=>r.method.endsWith('.confirm_dispatch')).length,1);
 assert.equal(f.calls.filter(r=>r.method.endsWith('.result')).length,1);
 assert.equal(f.state.manifest.state,'Received');assert.equal(f.state.dispatch_busy,false);assert.ok(f.focus.length);
});

test('denied worker outcome produces a visible message and retains identity',async()=>{
 const f=fixture(async opts=>({message:opts.method.endsWith('.confirm_dispatch')?queued:
  opts.method.endsWith('.result')?{...queued,state:'Failed',message:'Review ERP Command CMD1'}:{name:'KMF1',state:'Exception'}}));
 await f.env.manifest_action('confirm_dispatch','Dispatch');
 assert.match(f.messages.join(' '),/Review ERP Command CMD1/);assert.equal(f.state.token,'TOKEN');assert.equal(f.state.dispatch_busy,false);
});

test('lost posting response is read back and never automatically posted again',async()=>{
 const f=fixture(async opts=>{if(opts.method.endsWith('.confirm_dispatch'))throw new Error('Network outcome unknown');return {message:{name:'KMF1',state:'Dispatch Document Pending'}}});
 await f.env.manifest_action('confirm_dispatch','Dispatch');
 assert.equal(f.calls.filter(r=>r.method.endsWith('.confirm_dispatch')).length,1);
 assert.equal(f.calls.filter(r=>r.method.endsWith('.get_manifest')).length,1);
 assert.match(f.messages.join(' '),/Network outcome unknown/);
});

test('double tap does not enqueue a second request',async()=>{
 let release;const gate=new Promise(resolve=>release=resolve);
 const f=fixture(async opts=>{if(opts.method.endsWith('.confirm_dispatch')){await gate;return {message:{name:'KMF1',state:'Received'}}}return {message:{}}});
 const first=f.env.manifest_action('confirm_dispatch','Dispatch');
 await f.env.manifest_action('confirm_dispatch','Dispatch');release();await first;
 assert.equal(f.calls.filter(r=>r.method.endsWith('.confirm_dispatch')).length,1);
});

test('changing operator while waiting cannot overwrite the newly selected workflow',async()=>{
 const f=fixture(async(opts,state)=>{if(opts.method.endsWith('.result')){state.token='NEW';state.manifest={name:'OTHER',state:'Draft'};return {message:{...queued,state:'Completed',value:{manifest_name:'KMF1'}}}}return {message:queued}});
 await f.env.manifest_action('confirm_dispatch','Dispatch');
 assert.equal(f.state.token,'NEW');assert.equal(f.state.manifest.name,'OTHER');assert.equal(f.calls.filter(r=>r.method.endsWith('.get_manifest')).length,0);
 assert.match(f.messages.join(' '),/View or operator changed/);
});

test('requirements can be queued before showing the existing confirmation dialog',async()=>{
 const f=fixture(async opts=>({message:opts.method.endsWith('.get_dispatch_requirements')?{...queued,job_name:'DPR-1',state:'Queued'}:
  {...queued,job_name:'DPR-1',state:'Completed',value:{fields:[]}}}));
 await f.env.confirm_dispatch();assert.equal(typeof f.env.confirm,'function');assert.equal(f.state.dispatch_busy,false);
 assert.equal(f.calls.filter(r=>r.method.endsWith('.confirm_dispatch')).length,0);
});

test('native permission rejection in dialog callback is visible and handled',async()=>{
 const f=fixture(async opts=>{if(opts.method.endsWith('.get_dispatch_requirements'))return {message:{fields:[]}};
  if(opts.method.endsWith('.confirm_dispatch'))throw {responseJSON:{exception:'Stock Entry Create denied'}};
  return {message:{name:'KMF1',state:'Prepared'}}});
 await f.env.confirm_dispatch();await f.env.confirm();assert.match(f.messages.join(' '),/Stock Entry Create denied/);
 assert.equal(f.state.dispatch_busy,false);
});

test('safe background refresh excludes an active dispatch request and shows persisted pending state',()=>{
 assert.match(source,/return !state\.dispatch_busy && is_current_panel/);
 assert.match(source,/m\.dispatch_posting_request/);
 assert.match(source,/The recorded transfer is waiting for the worker/);
});


test('confirmation dialog cannot post after the operator or Manifest changes',async()=>{
 const f=fixture(async opts=>({message:{fields:[]}}));
 await f.env.confirm_dispatch();f.state.token='NEW';f.state.manifest={name:'OTHER'};
 await f.env.confirm();assert.equal(f.calls.filter(r=>r.method.endsWith('.confirm_dispatch')).length,0);
 assert.match(f.messages.join(' '),/Manifest or operator changed/);
});
