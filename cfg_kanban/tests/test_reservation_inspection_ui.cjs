/* Real dialog/scanner controller; only Frappe controls and transport are simulated. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),test=require('node:test');
const root=path.resolve(__dirname,'../..');
const helper=fs.readFileSync(path.join(root,'cfg_kanban/public/js/reservation_inspection.js'),'utf8');
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function harness(count=5, savedStorage=null) {
 const h={calls:[],focus:0,messages:[],openWork:[],closes:[],employee:'EMP',token:'TOKEN',storage:savedStorage||new Map()};
 const context={window:{setTimeout:fn=>fn(),crypto:{randomUUID:()=> 'UUID'}}};
 vm.runInNewContext(helper,context);h.api=context.window.cfg_reservations;
 const rows=Array.from({length:count},(_,i)=>({key:'trace:L'+i,name:'L'+i,quantity:5,stock_uom:'Kg',kind:'Draft trace reservation',
  status:'Draft',action:'Cancel Draft reservation',action_name:'L'+i,work_order:'WO'+i,material_run:'KMR'+i,stock_entry:'SE'+i,trace:'MTR'+i,source:'H1',owner_scan:'CARDQR',note:'Recorded use remains intact.'}));
 h.rows=rows;
 h.respond=async req=>{
  const {args}=req;
  if(req.method.endsWith('.inspect'))return {message:{subject:{name:'BIN',label:'HOLDING TANK 1',company:'CO'},page:args.page,total:rows.length,
   rows:rows.slice(args.page*8,args.page*8+8),has_next:(args.page+1)*8<rows.length,notices:[],events:[],
   balances:[{tag:'VCONT-stock',item_code:'RAW',stock_uom:'Kg',warehouse:'F02',posted_qty:17,reserved_qty:10,material_hold:5,consume_pending:5,after_quantity_holds:2,note:'Quantity only.'}]}};
  if(req.method.endsWith('.preview_release'))return {message:{action:args.kind,name:args.name,expected:'HASH',affected:[{name:args.name,source:'H1',item_code:'RAW',warehouse:'F02',quantity:5,stock_uom:'Kg'}]}};
  return {message:{status:'Released'}};
 };
 const f=h.f={session:{user:'terminal'},utils:{escape_html:escape},call:async req=>{h.calls.push(JSON.parse(JSON.stringify(req)));return h.respond(req);},ui:{Dialog:class {
  constructor(options){this.options=options;this.values={};this.fields={};this.hidden=true;this.$wrapper={is:()=>!this.hidden};
   for(const df of options.fields){const input={value:'',attr(){return this;},on(name,fn){this.handler=fn;return this;},val(value){if(arguments.length){this.value=value;return this;}return this.value;}};
    this.values[df.fieldname]=df.default;this.fields[df.fieldname]={$input:input,$wrapper:{html:value=>{this.fields[df.fieldname].html=value;}},set_focus:()=>h.focus++};}}
  get_field(name){return this.fields[name];}get_value(name){return this.values[name];}
  async set_value(name,value){const changed=this.values[name]!==value;this.values[name]=value;if(changed)this.options.fields.find(df=>df.fieldname===name)?.onchange?.();}
  set_df_property(name,key,value){this.options.fields.find(df=>df.fieldname===name)[key]=value;}
  show(){this.hidden=false;}hide(){this.hidden=true;this.onhide?.();}
  disable_primary_action(){this.disabled=true;}enable_primary_action(){this.disabled=false;}
 }}};
 h.open=(initialScan='BIN')=>{h.controller=h.api.open({frappe:f,token:()=>h.token,employee:()=>h.employee,initialScan,notify:message=>h.messages.push(message),
  storage:{getItem:k=>h.storage.get(k),setItem:(k,v)=>h.storage.set(k,v),removeItem:k=>h.storage.delete(k)},
  onOpenWork:(scan,row)=>h.openWork.push({scan,row}),onClose:value=>h.closes.push(value)});h.dialog=h.controller.dialog;return h.controller;};
 h.scan=async(value,end='Enter')=>{const input=h.dialog.get_field('scanner').$input;input.value+=value;
  input.handler({key:end,preventDefault(){},stopPropagation(){}});assert.equal(input.value,'');await tick();await tick();};
 h.click=name=>h.dialog.options.fields.find(df=>df.fieldname===name).click();
 return h;
}

test('default scope shows stock, reserved and used holds separately and names owning records',async()=>{
 const h=harness();await h.open().ready;assert.equal(h.calls[0].args.scan_value,'BIN');assert.equal(h.calls[0].args.view,'All');
 assert.match(h.dialog.get_field('results').html,/17 Kg/);assert.match(h.dialog.get_field('results').html,/Consume Pending/);
 await h.scan('CFG:SELECT:1','Tab');assert.match(h.dialog.get_field('details').html,/WO0/);assert.match(h.dialog.get_field('details').html,/MTR0/);
 assert.equal(h.calls.length,1);assert(h.focus>0);
});
test('scanner review, reason and confirm release exactly one selected reservation',async()=>{
 const h=harness();await h.open().ready;await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls.length,1);
 await h.scan('CFG:SELECT:2');await h.scan('CFG:CMD:RESERVATION_RELEASE');assert(h.calls.at(-1).method.endsWith('.preview_release'));
 await h.scan('CFG:CMD:CONFIRM');assert(!h.calls.some(r=>r.method.endsWith('.release')));
 await h.scan('CFG:CMD:RESERVATION_REASON');await h.scan('Unneeded draft');await h.scan('CFG:CMD:CONFIRM');
 const release=h.calls.filter(r=>r.method.endsWith('.release'));assert.equal(release.length,1);
 assert.equal(release[0].args.name,'L1');assert.equal(release[0].args.reason,'Unneeded draft');assert.equal(release[0].args.expected,'HASH');
 assert.equal(release[0].args.event_token,'UUID');assert.equal(h.storage.size,0);
});
test('touch selection and release use the same explicit two-stage confirmation',async()=>{
 const h=harness();await h.open().ready;await h.dialog.set_value('selected','trace:L2');await h.click('release');
 assert.match(h.dialog.get_field('preview').html,/L2/);assert.match(h.dialog.get_field('preview').html,/F02/);
 await h.dialog.set_value('reason','Cancelled allocation');await h.dialog.options.primary_action();
 assert.equal(h.calls.filter(r=>r.method.endsWith('.release')).length,1);
});
test('used material never acquires a generic release action',async()=>{
 const h=harness(1);h.rows[0]={...h.rows[0],kind:'Consume Pending',action:null,used_qty:5,source:'ORIGINAL-TAG',job_card:'JOB',material_run:'KMR',note:'Settle exact original draws.'};
 await h.open().ready;await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:RESERVATION_RELEASE');
 assert.equal(h.calls.length,1);assert.match(h.dialog.get_field('details').html,/ORIGINAL-TAG/);assert.match(h.dialog.get_field('details').html,/JOB/);
 assert.equal(h.dialog.options.fields.find(df=>df.fieldname==='release').hidden,1);
});
test('Consume Pending filter and numbered paging stay scanner operable',async()=>{
 const h=harness(25);await h.open().ready;await h.scan('CFG:SELECT:9');assert.equal(h.calls.at(-1).args.page,1);
 const choices=h.dialog.options.fields.find(df=>df.fieldname==='selected').options;assert.equal(choices.length,11);
 await h.scan('CFG:CMD:RESERVATION_NEXT');assert.equal(h.calls.at(-1).args.page,2);
 await h.scan('CFG:CMD:RESERVATION_PREVIOUS');assert.equal(h.calls.at(-1).args.page,1);
 await h.scan('CFG:CMD:RESERVATION_CONSUME_PENDING');assert.equal(h.calls.at(-1).args.view,'Consume Pending');assert.equal(h.calls.at(-1).args.page,0);
 await h.scan('CFG:CMD:RESERVATION_ALL');assert.equal(h.calls.at(-1).args.view,'All');
});
test('plain numbers remain physical identity scans, explicit Select commands choose rows',async()=>{
 const h=harness();await h.open().ready;await h.scan('103-18');assert.equal(h.calls.at(-1).args.scan_value,'103-18');
 await h.scan('CFG:CMD:RESERVATION_SOURCE');await h.scan('123');assert.equal(h.calls.at(-1).args.scan_value,'123');
 assert(!h.calls.some(r=>r.method.endsWith('.release')));
});
test('unknown release survives cancel/reopen and reuses the exact original request',async()=>{
 const h=harness();const respond=h.respond;let fail=true;
 h.respond=async req=>{if(req.method.endsWith('.release')&&fail)throw Error('Timeout');return respond(req);};
 await h.open().ready;await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:RESERVATION_RELEASE');await h.dialog.set_value('reason','Original reason');await h.scan('CFG:CMD:CONFIRM');
 const first=h.calls.find(r=>r.method.endsWith('.release'));assert.equal(h.storage.size,1);
 await h.scan('CFG:CMD:RESERVATION_SOURCE');await h.scan('OTHER');assert.equal(h.calls.at(-1),first);
 await h.scan('CFG:CMD:CANCEL');assert(h.dialog.hidden);
 h.open('OTHER');await h.controller.ready;assert.match(h.dialog.get_field('pending').html,/Retry original release/);assert.equal(h.dialog.get_value('source'),'BIN');
 fail=false;await h.scan('CFG:CMD:RESERVATION_RETRY');const releases=h.calls.filter(r=>r.method.endsWith('.release'));
 assert.equal(releases.length,2);assert.deepEqual(releases[0].args,releases[1].args);assert.equal(h.storage.size,0);
});
test('known server rejection requires a fresh review and clears only the rejected attempt',async()=>{
 const h=harness(),respond=h.respond;h.respond=async r=>{if(r.method.endsWith('.release'))throw {responseJSON:{exc_type:'ValidationError'}};return respond(r);};
 await h.open().ready;await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:RESERVATION_RELEASE');await h.dialog.set_value('reason','Reason');await h.scan('CFG:CMD:CONFIRM');
 assert.equal(h.storage.size,0);await h.scan('CFG:CMD:CONFIRM');assert.equal(h.calls.filter(r=>r.method.endsWith('.release')).length,1);
});
test('operator switch suppresses late results, closes dialog and cannot replay as another employee',async()=>{
 const h=harness();await h.open().ready;let resolve;h.respond=()=>new Promise(r=>{resolve=r;});
 const pending=h.controller.scan('CFG:CMD:RESERVATION_REFRESH');await tick();h.employee='OTHER';
 resolve({message:{subject:{name:'BIN'},page:0,rows:[],total:0,balances:[],notices:[],events:[]}});await pending;
 assert(h.dialog.hidden);assert.equal(h.closes.length,1);
});
test('source edit invalidates prior release preview and output is escaped',async()=>{
 const h=harness(1);h.rows[0].work_order='<img src=x onerror=bad()>IR';await h.open().ready;
 await h.scan('CFG:SELECT:1');assert(!h.dialog.get_field('details').html.includes('<img'));assert.match(h.dialog.get_field('details').html,/&lt;img/);
 await h.scan('CFG:CMD:RESERVATION_RELEASE');await h.dialog.set_value('source','OTHER');await h.dialog.set_value('reason','Reason');await h.scan('CFG:CMD:CONFIRM');
 assert(!h.calls.some(r=>r.method.endsWith('.release')));
});
test('scanner focus and empty Tab remain safe on success, error and cancellation',async()=>{
 const h=harness();await h.open().ready;const first=h.focus;await h.scan('CFG:CMD:BOGUS');assert(h.focus>first);
 let prevented=false;h.dialog.get_field('scanner').$input.handler({key:'Tab',preventDefault(){prevented=true;},stopPropagation(){}});assert.equal(prevented,false);
 await h.scan('CFG:CMD:CANCEL');assert(h.dialog.hidden);assert.equal(h.closes.length,1);
});
test('owning Work Card navigation requires an exact selected original Card',async()=>{
 const h=harness();await h.open().ready;await h.scan('CFG:CMD:RESERVATION_OPEN_WORK');assert.equal(h.openWork.length,0);
 await h.scan('CFG:SELECT:2');await h.scan('CFG:CMD:RESERVATION_OPEN_WORK');assert.equal(h.openWork[0].scan,'CARDQR');assert(h.dialog.hidden);
});
test('global commands, page buttons, catalog, help and asset registration ship together',()=>{
 const prod=fs.readFileSync(path.join(root,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 const log=fs.readFileSync(path.join(root,'cfg_kanban/cfg_kanban/page/kanban_logistics/kanban_logistics.js'),'utf8');
 const catalog=fs.readFileSync(path.join(root,'cfg_kanban/api/operator.py'),'utf8');
 const hooks=fs.readFileSync(path.join(root,'cfg_kanban/hooks.py'),'utf8');
 const api=require('../public/js/reservation_inspection.js');
 for(const cmd of api.COMMANDS){assert(catalog.includes('CFG:CMD:'+cmd));assert(prod.includes(cmd));}
 assert(prod.includes('state.active_reservations.scan(value)'));assert(log.includes('active_reservations.scan(raw)'));
 assert(log.includes('lookup-reservations'));assert(prod.includes('Reservations / Consume Pending'));assert(hooks.includes('reservation_inspection.js'));
});
test('scanner Cancel closes immediately during an outstanding request and retains release details',async()=>{
 const h=harness();await h.open().ready;await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:RESERVATION_RELEASE');await h.dialog.set_value('reason','Original');
 let resolve;const respond=h.respond;h.respond=r=>r.method.endsWith('.release')?new Promise(done=>{resolve=done;}):respond(r);
 const release=h.controller.scan('CFG:CMD:CONFIRM');await tick();assert.equal(h.storage.size,1);
 await h.controller.scan('CFG:CMD:CANCEL');assert(h.dialog.hidden);assert.equal(h.closes.length,1);
 resolve({message:{status:'Released'}});await release;assert.equal(h.storage.size,1);
});
test('malformed success response is unknown, retains request and never claims release succeeded',async()=>{
 const h=harness(),respond=h.respond;h.respond=req=>req.method.endsWith('.release')?Promise.resolve({message:null}):respond(req);
 await h.open().ready;await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:RESERVATION_RELEASE');await h.dialog.set_value('reason','Reason');await h.scan('CFG:CMD:CONFIRM');
 assert.equal(h.storage.size,1);assert.match(h.dialog.get_field('pending').html,/Retry original release/);
 assert(!h.messages.some(m=>m.includes('release confirmed')));
});
test('corrupt retained release data allows inspection but blocks a new write',async()=>{
 const storage=new Map([['cfg-reservation-release-v1:terminal:EMP','{broken']]);const h=harness(1,storage);
 await h.open().ready;await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:RESERVATION_RELEASE');await h.dialog.set_value('reason','Reason');await h.scan('CFG:CMD:CONFIRM');
 assert(!h.calls.some(r=>r.method.endsWith('.release')));assert(!h.calls.some(r=>r.method.endsWith('.preview_release')));
 assert.equal(h.storage.size,1);assert(h.messages.some(m=>m.includes('administrator')));
});
