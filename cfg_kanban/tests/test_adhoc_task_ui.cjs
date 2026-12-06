const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const ui=require('../public/js/adhoc_task_panel.js');
test('launch identity is stable per operator/card and contains no task payload',()=>{
 const data=new Map(),store={getItem:key=>data.get(key),setItem:(key,value)=>data.set(key,value)};let calls=0;
 assert.equal(ui.intent(store,'Sara','CARD',()=>{calls++;return 'REQUEST';}),'REQUEST');
 assert.equal(ui.intent(store,'Sara','CARD',()=>{throw new Error('Must not replace original');}),'REQUEST');
 assert.equal(ui.intent(store,'Other','CARD',()=>{calls++;return 'OTHER';}),'OTHER');assert.equal(calls,2);
 assert(!JSON.stringify([...data]).includes('brief'));
});
test('launch payload has only editable form values, never Company, state or audit facts',()=>{
 const payload=ui.payload({task_name:'Box prep',brief:'20 crates',assigned_employee:'Ahmad',helpers:['Mei'],company:'OTHER',status:'Completed',started_by:'Mei'});
 assert(!('company'in payload));assert(!('status'in payload));assert(!('started_by'in payload));assert.deepEqual(payload.helpers,['Mei']);
});
test('Publish requires all four written briefings while the draft payload permits blanks',()=>{
 const values={assigned_supervisor:'Sara',brief:'Why, work and expected result',safety:'Keep lane clear',prerequisites:'Picking list checked',handover:'Notify dispatch'};
 assert.deepEqual(ui.missingBriefing(values),[]);
 for(const name of Object.keys(values))assert.deepEqual(ui.missingBriefing({...values,[name]:'  \n'}).map(row=>row[0]),[name]);
 assert.equal(ui.payload({task_name:'Draft'}).brief,null);
});
function fixture(){let token='TOKEN',employee='Sara',stored='TOKEN',focus=0,closed=0,scrubbed=0,removed=0,timer;const listeners={},hidden=[];
 const root={frappe:{utils:{escape_html:String}},localStorage:{getItem:()=>stored},addEventListener:(name,fn)=>listeners[name]=fn,removeEventListener:name=>delete listeners[name],setInterval:fn=>(timer=fn,1),clearInterval:()=>{timer=null;}};
 const dialog={$wrapper:{one:(_name,fn)=>hidden.push(fn),find:()=>({removeAttr:()=>removed++}),empty:()=>scrubbed++},hide(){closed++;hidden.forEach(fn=>fn());}};
 const context=vm.createContext({window:root,Map,URL,console});vm.runInContext(fs.readFileSync(path.join(__dirname,'../public/js/adhoc_task_panel.js'),'utf8'),context);
 const guard=root.cfg_adhoc_tasks.guard(dialog,{token:()=>token,employee:()=>employee,focus:()=>focus++});
 return {guard,dialog,root,get focus(){return focus;},get closed(){return closed;},get scrubbed(){return scrubbed;},get removed(){return removed;},get timer(){return timer;},switch(){stored='NEW';employee='Mei';},tick:()=>timer?.(),storage:()=>listeners.storage?.({key:'cfg_kanban_operator_session'})};
}
test('operator switch closes and scrubs protected dialog without deleting the new login',()=>{
 const f=fixture();f.switch();f.storage();assert.equal(f.closed,1);assert.equal(f.scrubbed,1);assert.equal(f.focus,0);assert.equal(f.timer,null);assert.equal(f.root.localStorage.getItem(),'NEW');assert.equal(f.guard.valid(),false);
});
test('same-document operator changes are caught by the guard timer and normal close restores focus',()=>{
 const f=fixture();f.switch();f.tick();assert.equal(f.closed,1);assert.equal(f.scrubbed,1);
 const same=fixture();same.dialog.hide();assert.equal(same.focus,1);assert.equal(same.scrubbed,0);assert.equal(same.removed,1);
});
test('service scanner commands have selectable print catalogue entries',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../api/operator.py'),'utf8'),page=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_tasks/kanban_tasks.js'),'utf8');
 for(const command of ['ADHOC_TASK_NEW','ADHOC_TASK_DRAFT','ADHOC_TASK_PUBLISH','ADHOC_TASK_CLEAR_FIELD','ADHOC_TASK_FIELDS','SERVICE_TASK_START','SERVICE_TASK_PROGRESS','SERVICE_TASK_COMPLETE','SERVICE_TASK_ASSIGN'])assert(source.includes('CFG:CMD:'+command),command);
 for(const command of ['ADHOC_TASK_NEW','SERVICE_TASK_START','SERVICE_TASK_PROGRESS','SERVICE_TASK_COMPLETE','SERVICE_TASK_ASSIGN'])assert(page.includes('CFG:CMD:'+command),command);
});

test('production operator scans cannot query the unscoped null-schedule task pool for an ad hoc card',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../api/operator.py'),'utf8');
 const guard='if card.card_type == "Task Card" and card.get("adhoc_enabled"):';
 assert(source.includes(guard));assert(source.indexOf(guard)<source.indexOf('task_filters["task_schedule"] = card.task_schedule'));
 assert(source.includes('Service Task Panel owns assignment-scoped visibility'));
 const page=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_tasks/kanban_tasks.js'),'utf8');
 assert(page.includes('service-scanner-help'));assert(page.includes('CFG:CMD:HELP'));
});
