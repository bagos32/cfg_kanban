/* Executes the actual shared input picker and scanner functions with browser doubles. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const panel=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
const picker=panel.slice(panel.indexOf('\tfunction open_certificate_process_start()'),panel.indexOf('\tfunction open_certificate_process_completion()'));
const scanner=panel.slice(panel.indexOf('\tasync function handle_certificate_dialog_scan('),panel.indexOf('\n\tasync function submit_certificate_process()'));
let checks=0;
function fixture(){
 const h={calls:[],messages:[],focus:0,reloads:0,dialogs:[],hold:null,failStart:false};
 const state={session_token:'OPERATOR',context:{card:{qr_code:'CARD'},certificate_process:{run:{status:'Ready',unified_inputs:1,kanban_cycle:'CYCLE',planned_qty:100,stock_uom:'Nos'}}}};
 class Dialog{
  constructor(config){this.config=config;this.values={};this.fields_dict={};for(const field of config.fields){this.values[field.fieldname]=field.default;this.fields_dict[field.fieldname]={$wrapper:{html(){return this;},find(){return {on(){}};}},$input:{val:()=>{}},get_value:()=>this.values[field.fieldname]};}h.dialogs.push(this);}
  set_value(name,value){this.values[name]=value;return Promise.resolve();}get_value(name){return this.values[name];}get_field(name){return this.fields_dict[name];}
  hide(){this.hidden=true;}get_primary_btn(){return {trigger:()=>this.config.primary_action({...this.values})};}
 }
 let token=0;
 const frappe={ui:{Dialog},utils:{get_random:()=>`TOKEN-${++token}`,escape_html:v=>String(v??'')},msgprint:m=>h.messages.push(m),
  call:async request=>{h.calls.push(structuredClone(request));if(request.method.endsWith('preview_certificate_input')){if(h.hold)await h.hold;if(request.args.scan_value==='BAD')throw new Error('Wrong Company');return {message:{scan_value:request.args.scan_value,source_identity:'ID:'+request.args.scan_value,source_code:request.args.scan_value,source_kind:request.args.scan_value.startsWith('MESH')?'Declared Output':'ERP Stock',qty:Number(request.args.qty),stock_uom:'Nos'}};}
   if(h.failStart)throw new Error('Lost acknowledgement');return {message:{run:{status:'In Progress'}}};}};
 const activate=(dialog,mode)=>{state.active_certificate_dialog={dialog,mode,target:'source_tag'};};
 const api=new Function('state','frappe','__','activate_certificate_dialog','rearm_certificate_scanner','open_camera_scanner','load_card','scanner_command_message',picker+'\n'+scanner+'\nreturn {open:open_certificate_process_start,scan:handle_certificate_dialog_scan,add:add_certificate_input,remove:remove_certificate_input};')(
  state,frappe,(message,args)=>args?message.replace(/\{(\d+)\}/g,(_,n)=>String(args[n])):message,activate,()=>h.focus++,()=>{},async()=>h.reloads++,message=>h.messages.push(message));
 h.api=api;h.state=state;api.open();h.dialog=h.dialogs[0];h.scan=v=>api.scan(h.dialog,v);h.confirm=()=>h.dialog.config.primary_action({...h.dialog.values});return h;
}
async function test(name,fn){await fn();checks++;console.log('PASS '+name);}
(async()=>{
 await test('one Card accepts pending and posted scans without a technical source-type selector',async()=>{const h=fixture();await h.scan('CFG:QTY:MATERIAL:60');await h.scan('MESH-1');await h.scan('CFG:QTY:MATERIAL:40');await h.scan('HUT-1');await h.scan('CFG:CMD:CONFIRM');const call=h.calls.find(row=>row.method.endsWith('.start_certificate_process'));assert.equal(call.args.qty,100);assert.deepEqual(JSON.parse(call.args.sources),[{scan_value:'MESH-1',qty:60,source_identity:'ID:MESH-1'},{scan_value:'HUT-1',qty:40,source_identity:'ID:HUT-1'}]);assert.equal(h.dialogs.length,1);assert.equal(h.reloads,1);assert(h.focus>0);});
 await test('numbered choice and Remove preserve remaining physical sources',async()=>{const h=fixture();await h.scan('CFG:QTY:MATERIAL:50');await h.scan('MESH-1');await h.scan('HUT-1');await h.scan('CFG:SELECT:1');await h.scan('CFG:CMD:REMOVE_CERTIFICATE_INPUT');assert.equal(h.dialog.cfg_certificate_sources.length,1);assert.equal(h.dialog.cfg_certificate_sources[0].source_code,'HUT-1');});
 await test('duplicate scans and incompatible sources show messages without changing selections',async()=>{const h=fixture();await h.scan('CFG:QTY:MATERIAL:10');await h.scan('HUT-1');await h.scan('HUT-1');await h.scan('BAD');assert.equal(h.dialog.cfg_certificate_sources.length,1);assert(h.messages.some(value=>value.includes('already selected')));assert(h.messages.includes('Wrong Company'));});
 await test('combined quantity is checked before Start and cancelled work does not submit',async()=>{const h=fixture();await h.scan('CFG:QTY:MATERIAL:60');await h.scan('MESH-1');await h.scan('HUT-1');assert.equal(h.dialog.cfg_certificate_sources.length,1);assert(h.messages.some(value=>value.includes('exceed')));await h.scan('CFG:CMD:CANCEL');assert(h.dialog.hidden);assert(!h.calls.some(row=>row.method.endsWith('.start_certificate_process')));});
 await test('lost Start acknowledgement retries the same immutable source list and token',async()=>{const h=fixture();await h.scan('CFG:QTY:MATERIAL:100');await h.scan('MESH-1');h.failStart=true;await assert.rejects(h.confirm(),/Lost acknowledgement/);h.failStart=false;await h.confirm();const calls=h.calls.filter(row=>row.method.endsWith('.start_certificate_process'));assert.deepEqual(calls[0].args,calls[1].args);});
 await test('Confirm waits for source validation rather than starting an incomplete selection',async()=>{const h=fixture();let done;h.hold=new Promise(resolve=>done=resolve);const pending=h.scan('MESH-1');for(let i=0;i<10&&!h.dialog.cfg_input_busy;i++)await Promise.resolve();assert(h.dialog.cfg_input_busy);await h.confirm();assert(!h.calls.some(row=>row.method.endsWith('.start_certificate_process')));done();await pending;assert.equal(h.dialog.cfg_certificate_sources.length,1);});
 await test('all new scanner actions have global dispatch, printable catalogue and Help',async()=>{const catalogue=fs.readFileSync(path.join(__dirname,'../api/operator.py'),'utf8');for(const cmd of ['ADD_CERTIFICATE_INPUT','REMOVE_CERTIFICATE_INPUT','OUTPUT_PROGRESS','OUTPUT_BATCH']){assert(panel.includes(cmd+':'));assert(catalogue.includes('CFG:CMD:'+cmd));assert(panel.includes('CFG:CMD:'+cmd)||panel.includes(cmd+' '));}});
 console.log(`${checks} shared certificate input UI checks passed`);
})().catch(error=>{console.error(error);process.exitCode=1;});
