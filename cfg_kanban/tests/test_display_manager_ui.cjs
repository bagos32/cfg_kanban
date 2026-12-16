const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_display_manager/kanban_display_manager.js'),'utf8');
const settle=()=>new Promise(resolve=>setImmediate(resolve));
async function setup(){
 const e={elements:[],calls:[],reads:[],errors:[],defer:false,release:null,timers:new Map(),groups:[],listeners:{},wrapper:{}};
 e.devices=[{name:'DEVICE-A',device_name:'TV A',company:'A',location:'Rinse',dashboard_profile:'PROD',state:'Active',display_scale:100,page_seconds:15,stale_seconds:90,display_theme:'Dark'}];
 class Element{
  constructor(html=''){this.html=html;this.children=[];this.handlers={};this.label='';this.props={};e.elements.push(this);}
  appendTo(target){if(target?.children)target.children.push(this);return this;}
  text(value){this.label=String(value??'');return this;}
  find(){return new Element();}
  empty(){this.children=[];return this;}
  prop(key,value){this.props[key]=value;return this;}
  on(event,handler){this.handlers[event]=handler;return this;}
 }
 class Fields{
  constructor({fields}){this.fields=fields;this.values={};for(const field of fields)if(field.fieldname)this.values[field.fieldname]=field.default??'';e.form=this;e.groups.push(this);}
  make(){}
  get_value(key){return this.values[key];}
  get_values(){return {...this.values};}
  set_value(key,value){this.values[key]=value;const field=this.fields.find(f=>f.fieldname===key);field?.change?.();}
 }
 const frappe={pages:{'kanban-display-manager':{}},ui:{FieldGroup:Fields,make_app_page:()=>({main:new Element(),add_inner_button(label,fn){const element=new Element();element.label=label;element.handlers.click=fn;}})},
  throw(message){e.errors.push(message);throw new Error(message);},
  async call(request){
   const method=typeof request==='string'?request:request.method;
   if(method.endsWith('.manager_state')){
    const args=request.args||{};e.reads.push(args);
    const reply=e.readReply;
    if(e.deferRead)await new Promise(resolve=>e.releaseRead=resolve);
    if(e.failRead)throw e.failRead;
    return {message:reply||{enabled:true,devices:e.devices.map(d=>({...d})),selected_accessible:!e.denied,summary:{registered:e.devices.length,Online:1},updated_on:'now',total_matching:e.devices.length}};
   }
   if(method.endsWith('.display_history')){if(e.failHistory)throw e.failHistory;return {message:{events:[],has_more:false}};}
   if(method.endsWith('.display_configuration'))return {message:{...e.devices.find(d=>d.name===request.args.device_name),approved_companies:[...(e.devices.find(d=>d.name===request.args.device_name)?.approved_companies||['A'])]}};
   assert(method.endsWith('.register_display')||method.endsWith('.configure_display'));
   const args=JSON.parse(JSON.stringify(request.args));e.calls.push({method,args});
   if(e.defer)await new Promise(resolve=>e.release=resolve);
   if(method.endsWith('.register_display')){
    const name=args.replace_device||'DEVICE-'+(e.devices.length+1);
    let row=e.devices.find(d=>d.name===name);
    if(!row){row={name};e.devices.push(row);}
    Object.assign(row,{name,device_name:args.device_name,company:args.company,location:args.location,dashboard_profile:args.dashboard_profile,state:'Active'});
    for(const key of ['display_scale','page_seconds','stale_seconds','display_theme','notes','allowed_networks'])if(args.settings[key]!==undefined)row[key]=args.settings[key];
    return {message:{device:name,state:'Active'}};
   }
   return {message:{device:args.device_name,state:'Active'}};
  }};
 const doc={hidden:false,addEventListener:(name,fn)=>e.listeners[name]=fn};e.document=doc;
 vm.runInNewContext(source,{frappe,$:value=>value===e.wrapper?(e.wrapperElement||=new Element()):new Element(value),__:text=>text,console,document:doc,
  setTimeout(fn,delay){const id=e.timers.size+1;e.timers.set(id,{fn,delay});return id;},clearTimeout(id){e.timers.delete(id);}});
 frappe.pages['kanban-display-manager'].on_page_load(e.wrapper);await settle();e.filters=e.groups[0];
 e.click=label=>{const el=e.elements.find(x=>x.label===label&&x.handlers.click);assert(el,'Missing action '+label);return el.handlers.click();};
 e.fill=values=>{for(const [key,value] of Object.entries(values))e.form.set_value(key,value);};
 return e;
}

test('registering another TV cannot silently re-pair a selected existing display',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A',pairing_code:'123456',reason:'new television'});
 await e.click('Register New Display');
 assert.equal(e.calls.length,0);assert.match(e.errors.at(-1),/Choose New Display/);
 assert.equal(e.devices[0].device_name,'TV A');
});

test('New Display clears identity and replacement intent, retaining Company/profile setup defaults',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A'});await settle();e.fill({pairing_code:'123456',replace_confirmed:1,reason:'old reason'});
 await e.click('New Display');
 for(const key of ['selected_device','pairing_code','device_name','location','reason'])assert.equal(e.form.get_value(key),'');
 assert.equal(e.form.get_value('replace_confirmed'),0);assert.equal(e.form.get_value('company'),'A');assert.equal(e.form.get_value('dashboard_profile'),'PROD');
 e.fill({device_name:'TV B',location:'Packing',pairing_code:'654321'});await e.click('Register New Display');
 assert.equal(e.calls.length,1);assert.equal(e.calls[0].args.replace_device,null);assert.equal(e.calls[0].args.replace_confirmed,0);
 assert.equal(e.devices.length,2);assert.equal(e.devices[0].device_name,'TV A');assert.equal(e.devices[1].device_name,'TV B');
});

test('re-pairing needs the explicit checkbox and a reason before an API call',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A'});await settle();e.fill({pairing_code:'123456',reason:'hardware replacement'});
 await e.click('Re-pair Existing Display');assert.equal(e.calls.length,0);assert.match(e.errors.at(-1),/replacement confirmation/);
 e.fill({replace_confirmed:1});await e.click('Re-pair Existing Display');
 assert.equal(e.calls.length,1);assert.equal(e.calls[0].args.replace_device,'DEVICE-A');assert.equal(e.calls[0].args.replace_confirmed,1);
 assert.equal(e.form.get_value('replace_confirmed'),0);assert.equal(e.form.get_value('pairing_code'),'');
});

test('selecting another existing display clears the old code and replacement confirmation',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A'});await settle();e.fill({pairing_code:'123456',replace_confirmed:1});
 e.devices.push({...e.devices[0],name:'DEVICE-B',device_name:'TV B'});
 // Reload manager data through the available Configure action first.
 e.fill({reason:'refresh settings'});await e.click('Configure');
 e.fill({selected_device:'DEVICE-B'});await settle();
 assert.equal(e.form.get_value('pairing_code'),'');assert.equal(e.form.get_value('replace_confirmed'),0);
});

test('duplicate clicks and another New Display action cannot change an in-flight registration',async()=>{
 const e=await setup();e.fill({device_name:'TV C',company:'A',location:'QC',dashboard_profile:'PROD',pairing_code:'123456'});
 e.defer=true;const pending=e.click('Register New Display');
 assert.equal(e.calls.length,1);await e.click('Register New Display');await e.click('New Display');
 assert.equal(e.calls.length,1);assert.equal(e.form.get_value('pairing_code'),'123456');
 e.fill({pairing_code:'654321',device_name:'Another TV'});
 assert.equal(e.calls[0].args.pairing_code,'123456');assert.equal(e.calls[0].args.device_name,'TV C');
 e.release();await pending;
});


test('fleet status colours and separate screen/contact times are rendered as text',async()=>{
 const e=await setup();
 const all=e.elements.map(x=>x.label).join(' ');
 assert.match(all,/Online: 1/);assert.match(all,/Last Server Contact/);assert.match(all,/Browser Screen Update/);
 assert(e.elements.some(x=>x.html.includes('indicator-pill green')&&x.label==='Online: 1'));
 assert(e.timers.size>0);assert.equal([...e.timers.values()][0].delay,15000);
});

test('automatic refresh preserves unfinished registration edits and pending pairing code',async()=>{
 const e=await setup();e.fill({device_name:'Unfinished TV',location:'My edits',pairing_code:'654321',company:'A',dashboard_profile:'PROD'});
 e.devices[0].device_name='Refreshed saved TV';
 await e.click('Refresh Displays'); // Inner button is captured below by the harness.
 assert.equal(e.form.get_value('device_name'),'Unfinished TV');assert.equal(e.form.get_value('pairing_code'),'654321');
});

test('filters issue scoped requests and a late earlier response is discarded',async()=>{
 const e=await setup();e.deferRead=true;
 e.readReply={enabled:true,devices:[{...e.devices[0],device_name:'OLD RESPONSE'}],summary:{registered:1},total_matching:1};
 const pending=e.click('Refresh Displays');
 e.filters.set_value('company','B');e.filters.set_value('status','Offline');
 assert.equal(e.reads.length,2); // Existing + one outstanding; no overlapping request.
 e.readReply={enabled:true,devices:[{...e.devices[0],device_name:'NEW RESPONSE'}],summary:{registered:1},total_matching:1};
 e.deferRead=false;e.releaseRead();await pending;await settle();
 assert.equal(e.reads.at(-1).company,'B');assert.equal(e.reads.at(-1).status,'Offline');
 assert.equal(e.reads.at(-1).start,0);
 assert(e.elements.some(x=>x.label.startsWith('NEW RESPONSE')));assert(!e.elements.some(x=>x.label.startsWith('OLD RESPONSE')));
});

test('tab/page visibility pauses polling; returning refreshes and does not multiply timers',async()=>{
 const e=await setup();const count=e.reads.length;
 e.document.hidden=true;e.listeners.visibilitychange();assert.equal(e.timers.size,0);
 e.document.hidden=false;e.listeners.visibilitychange();await settle();assert.equal(e.reads.length,count+1);
 e.wrapperElement.handlers.hide();assert.equal(e.timers.size,0);
 e.wrapperElement.handlers.show();await settle();assert.equal(e.timers.size,1);
});

test('selected record permission loss clears editor/history; filter absence alone does not',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A'});await settle();e.fill({notes:'draft note',pairing_code:'123456'});
 e.readReply={enabled:true,devices:[],summary:{registered:0},selected_accessible:true};await e.click('Refresh Displays');
 assert.equal(e.form.get_value('notes'),'draft note');assert.equal(e.form.get_value('pairing_code'),'123456');
 e.readReply.selected_accessible=false;await e.click('Refresh Displays');
 assert.equal(e.form.get_value('selected_device'),'');assert.equal(e.form.get_value('company'),'');assert.equal(e.form.get_value('notes'),'');
});

test('network failure clears fleet readings but preserves edits and backs off',async()=>{
 const e=await setup();e.fill({device_name:'Unfinished',pairing_code:'123456'});e.failRead=new Error('network');
 await e.click('Refresh Displays');assert.equal(e.form.get_value('device_name'),'Unfinished');
 assert.equal([...e.timers.values()][0].delay,30000);
 e.failRead={exc_type:'PermissionError'};await e.click('Refresh Displays');assert.equal(e.form.get_value('pairing_code'),'');
});

test('profile picker delegates complete approved scope to the controlled server query',async()=>{
 const e=await setup(),field=e.form.fields.find(f=>f.fieldname==='dashboard_profile');
 e.fill({company:'A',approved_companies:['A','B']});const query=field.get_query();
 assert.equal(query.query,'cfg_kanban.services.network_display.profile_query');
 assert.equal(query.filters.primary_company,'A');assert.deepEqual(query.filters.approved_companies,['A','B']);
 const sourceScope=fs.readFileSync(path.join(__dirname,'../services/network_display_scope.py'),'utf8');
 for(const type of ['Service Task Floor','Stock Balance','Profile Sequence'])assert(sourceScope.includes(type));
 assert(!sourceScope.includes('Management Overview'));
});

test('profile choices follow live Approved Companies and preserve them during health polls',async()=>{
 const e=await setup(),field=e.form.fields.find(f=>f.fieldname==='dashboard_profile');
 e.fill({selected_device:'DEVICE-A'});await settle();
 assert.equal(field.get_query().filters.primary_company,'A');
 assert.deepEqual(Array.from(e.form.get_value('approved_companies')),['A']);
 e.fill({approved_companies:['A','B']});await e.click('Refresh Displays');
 assert.deepEqual(field.get_query().filters.approved_companies,['A','B']);
 e.fill({reason:'Approve both companies'});await e.click('Configure');
 assert.deepEqual(e.calls.at(-1).args.settings.approved_companies,['A','B']);
});

test('clearing a selected display explicitly clears the native multi-select array',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A'});await settle();e.fill({approved_companies:['A','B']});
 e.readReply={enabled:true,devices:[],summary:{registered:0},selected_accessible:false};await e.click('Refresh Displays');
 assert.deepEqual(Array.from(e.form.get_value('approved_companies')),[]);
});
