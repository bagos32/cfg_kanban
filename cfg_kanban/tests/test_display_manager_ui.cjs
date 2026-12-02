const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_display_manager/kanban_display_manager.js'),'utf8');
const settle=()=>new Promise(resolve=>setImmediate(resolve));
async function setup(){
 const e={elements:[],calls:[],errors:[],defer:false,release:null};
 e.devices=[{name:'DEVICE-A',device_name:'TV A',company:'A',location:'Rinse',dashboard_profile:'PROD',state:'Active',display_scale:100,page_seconds:15,stale_seconds:90,display_theme:'Dark'}];
 class Element{
  constructor(){this.children=[];this.handlers={};this.label='';e.elements.push(this);}
  appendTo(target){if(target?.children)target.children.push(this);return this;}
  text(value){this.label=String(value??'');return this;}
  find(){return new Element();}
  empty(){this.children=[];return this;}
  prop(){return this;}
  on(event,handler){this.handlers[event]=handler;return this;}
 }
 class Fields{
  constructor({fields}){this.fields=fields;this.values={};for(const field of fields)if(field.fieldname)this.values[field.fieldname]=field.default??'';e.form=this;}
  make(){}
  get_value(key){return this.values[key];}
  get_values(){return {...this.values};}
  set_value(key,value){this.values[key]=value;const field=this.fields.find(f=>f.fieldname===key);field?.change?.();}
 }
 const frappe={pages:{'kanban-display-manager':{}},ui:{FieldGroup:Fields,make_app_page:()=>({main:new Element(),add_inner_button(){}})},
  throw(message){e.errors.push(message);throw new Error(message);},
  async call(request){
   const method=typeof request==='string'?request:request.method;
   if(method.endsWith('.manager_state'))return {message:{enabled:true,devices:e.devices.map(d=>({...d}))}};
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
 vm.runInNewContext(source,{frappe,$:()=>new Element(),__:text=>text,console});
 frappe.pages['kanban-display-manager'].on_page_load({});await settle();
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
 const e=await setup();e.fill({selected_device:'DEVICE-A',pairing_code:'123456',replace_confirmed:1,reason:'old reason'});
 await e.click('New Display');
 for(const key of ['selected_device','pairing_code','device_name','location','reason'])assert.equal(e.form.get_value(key),'');
 assert.equal(e.form.get_value('replace_confirmed'),0);assert.equal(e.form.get_value('company'),'A');assert.equal(e.form.get_value('dashboard_profile'),'PROD');
 e.fill({device_name:'TV B',location:'Packing',pairing_code:'654321'});await e.click('Register New Display');
 assert.equal(e.calls.length,1);assert.equal(e.calls[0].args.replace_device,null);assert.equal(e.calls[0].args.replace_confirmed,0);
 assert.equal(e.devices.length,2);assert.equal(e.devices[0].device_name,'TV A');assert.equal(e.devices[1].device_name,'TV B');
});

test('re-pairing needs the explicit checkbox and a reason before an API call',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A',pairing_code:'123456',reason:'hardware replacement'});
 await e.click('Re-pair Existing Display');assert.equal(e.calls.length,0);assert.match(e.errors.at(-1),/replacement confirmation/);
 e.fill({replace_confirmed:1});await e.click('Re-pair Existing Display');
 assert.equal(e.calls.length,1);assert.equal(e.calls[0].args.replace_device,'DEVICE-A');assert.equal(e.calls[0].args.replace_confirmed,1);
 assert.equal(e.form.get_value('replace_confirmed'),0);assert.equal(e.form.get_value('pairing_code'),'');
});

test('selecting another existing display clears the old code and replacement confirmation',async()=>{
 const e=await setup();e.fill({selected_device:'DEVICE-A',pairing_code:'123456',replace_confirmed:1});
 e.devices.push({...e.devices[0],name:'DEVICE-B',device_name:'TV B'});
 // Reload manager data through the available Configure action first.
 e.fill({reason:'refresh settings'});await e.click('Configure');
 e.fill({selected_device:'DEVICE-B'});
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
