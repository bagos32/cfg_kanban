// Real Chrome + keyboard-wedge events against the actual dialog/controller.
// Synthetic read-only ERP adapter; this is not a native ERPNext acceptance run.
import {spawn} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const panel=await fs.readFile(path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
function fragment(name){const found=new RegExp('^([ \t]+)(?:async )?function '+name+'\\(','m').exec(panel);if(!found)throw Error('Missing '+name);const rest=panel.slice(found.index),next=new RegExp('\\n'+found[1]+'(?:async )?function ').exec(rest.slice(found[0].length));return next?rest.slice(0,found[0].length+next.index):rest;}
const code=['open_certificate_process_start','render_certificate_inputs','add_certificate_input','remove_certificate_input',
 'certificate_progress_key','read_certificate_progress','save_certificate_progress','certificate_progress_values','lock_certificate_progress_fields',
 'certificate_progress_current','certificate_progress_foreground','certificate_progress_notice','certificate_progress_coach_state','mount_certificate_progress_coach','mount_progress_coach','mount_material_run_coach','material_run_error_message',
 'open_certificate_process_progress','activate_certificate_dialog','rearm_certificate_scanner','handle_certificate_dialog_scan'].map(fragment).join('\n');
// Share the existing real-DOM Frappe/jQuery test adapter rather than copying it.
const numberFixture=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/number_qr_browser.html'),'utf8');
const prefix=numberFixture.slice(0,numberFixture.indexOf('<script src="/operator-fragments.js"></script>')).replace(/<script src="[^"]+"><\/script>/g,'');
const bootstrap=`
window.certFixture=fixture;
Wrap.prototype.trigger=function(type){for(const n of this.nodes){if(type==='click')n.click();else n.dispatchEvent(new Event(type,{bubbles:true}));}return this;};
const OriginalDialog=frappe.ui.Dialog;
frappe.ui.Dialog=class extends OriginalDialog{constructor(options){let instance;super({...options,primary_action:()=>options.primary_action(Object.fromEntries(options.fields.map(f=>[f.fieldname,instance.get_value(f.fieldname)])))});instance=this;this.fields_dict=this.fields;for(const [name,f]of Object.entries(this.fields))f.get_value=()=>this.get_value(name);}};
function focus_scanner(){document.querySelector('#main-scanner').focus();}
function open_camera_scanner(){throw Error('Scanner-only test may not use the camera');}
function certificate_capture_fields(){return [];}
function certificate_capture_values(){return {};}
fixture.setup=function({barcode=false,progress=false}={}){
 fixture.dialog?.hide();fixture.calls=[];fixture.messages=[];fixture.started=0;fixture.recorded=0;fixture.changed=0;fixture.lastRejection=null;
 state.session_token='SYNTHETIC';state.operator={employee:'EMP',permissions:{start:true,complete:true}};
 state.context={card:{qr_code:'CARD'},certificate_process:{output_destination_check:true,output_destination:progress?{tag_code:'103-26'}:{},
 item_barcode_gate:{required:barcode,expected_item:'ITEM',item_name:'Certified bags'},
 run:{name:'RUN',status:progress?'In Progress':'Ready',unified_inputs:1,kanban_cycle:'CYCLE',planned_qty:100,selected_qty:100,good_qty:0,reject_qty:0,stock_uom:'Nos',progress_mode:'Consolidated Partial Progress'}}};
 return progress?open_certificate_process_progress():open_certificate_process_start();
};
frappe.call=async request=>{
 fixture.calls.push(structuredClone(request));const a=request.args;
 if(request.method.endsWith('scan_item_barcode'))return {message:{scan_event:'SCAN',barcode:'000111',matched_item:'ITEM'}};
 if(request.method.endsWith('preview_certificate_input'))return {message:{scan_value:a.scan_value,source_identity:'DECL:'+a.scan_value,source_code:a.scan_value,source_kind:'Declared Output',qty:Number(a.qty),...(state.context.certificate_process.item_barcode_gate.required?{barcode_verification:'PROOF',item_barcode:'000111'}:{})}};
 if(request.method.endsWith('preview_certificate_destination')){const status=a.scan_value==='103-26'?'work_order_mismatch':a.scan_value==='UNKNOWN'?'unverified':'normal';return {message:{tag_code:a.scan_value,status,fingerprint:JSON.stringify([a.scan_value,a.sources,fixture.changed]),can_standalone:status==='work_order_mismatch',warning:status==='work_order_mismatch'?'Tag 103-26 already holds 60 Nos from Work Order MFG-WO-07217. This run uses stock from MFG-WO-07218.':status==='unverified'?'Shared use cannot be verified. Use a separate tag.':''}};}
 if(request.method.endsWith('start_certificate_process')){fixture.started++;return {message:{run:{status:'In Progress'}}};}
 if(request.method.endsWith('record_certificate_process_progress')){fixture.recorded++;return {message:{outcome:'recorded',event_token:a.event_token}};}
 throw Error('Unexpected '+request.method);
};
document.querySelector('h1').textContent='Certification receiving tag — offline kiosk scanner test';
fixture.ready=true;
`;
const html=prefix+'<script src="/controller.js"></script><script src="/barcode.js"></script><script src="/operator-fragments.js"></script><script>'+bootstrap+'</script></body></html>';
const server=http.createServer(async(req,res)=>{res.setHeader('Cache-Control','no-store');const url=new URL(req.url,'http://localhost');
 if(url.pathname==='/'){res.setHeader('Content-Type','text/html');res.end(html);return;}
 if(url.pathname==='/operator-fragments.js'){res.setHeader('Content-Type','text/javascript');res.end(code);return;}
 const file={'/controller.js':'certificate_output_destination.js','/barcode.js':'certificate_item_barcode.js'}[url.pathname];
 if(file){res.setHeader('Content-Type','text/javascript');res.end(await fs.readFile(path.join(repo,'cfg_kanban/public/js',file)));return;}
 res.writeHead(404);res.end();});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let browser,socket,closed=false,profile;
const timer=setTimeout(()=>{console.error('Receiving-tag Chrome test timed out');process.exitCode=1;cleanup();},60000);
function cleanup(){if(closed)return;closed=true;clearTimeout(timer);socket?.close();browser?.kill();server.close();}
try{
 await new Promise((r,j)=>{server.once('error',j);server.listen(0,'127.0.0.1',r);});
 profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-certificate-receiving-'));
 browser=spawn(process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
 '--headless=new','--kiosk','--start-fullscreen','--no-first-run','--no-default-browser-check','--disable-gpu','--disable-background-networking',
 '--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
 let endpoint='',stderr='';browser.stderr.on('data',chunk=>{stderr+=chunk;const found=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(found)endpoint=found[1];});
 for(let i=0;i<100&&!endpoint;i++)await sleep(100);if(!endpoint)throw Error(stderr||'Chrome did not start');
 const tabs=await(await fetch(endpoint.replace(/^ws:/,'http:').replace(/\/devtools\/browser\/.*/,'/json/list'))).json();
 socket=new WebSocket(tabs[0].webSocketDebuggerUrl);await new Promise((r,j)=>{socket.onopen=r;socket.onerror=j;});
 let id=0;const pending=new Map();socket.onmessage=event=>{const value=JSON.parse(event.data);if(value.id&&pending.has(value.id)){const p=pending.get(value.id);pending.delete(value.id);value.error?p.reject(value.error):p.resolve(value.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});socket.send(JSON.stringify({id:n,method,params}));});
 const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
 const wait=async expression=>{for(let i=0;i<120;i++){if(await evaluate(expression))return;await sleep(25);}throw Error('Timed out: '+expression);};
 const assert=async(expression,message)=>{if(!await evaluate(expression))throw Error(message);};
 const scan=async(text,terminator='Enter')=>{
  await wait('document.activeElement?.id==="f-scanner_command"');await call('Input.insertText',{text});
  await call('Input.dispatchKeyEvent',{type:'keyDown',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await call('Input.dispatchKeyEvent',{type:'keyUp',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await evaluate('certFixture.dialog.cfg_scan_queue');await wait('!certFixture.dialog.element.isConnected||certFixture.dialog.get_value("scanner_command")===""');
 };
 await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
 await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/'});await wait('window.certFixture?.ready');
 const passed=[];
 await evaluate('certFixture.setup()');await scan('CFG:QTY:MATERIAL:5');await scan('MESH_CONTAINER_3');await scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG');await scan('103-26');
 await assert('document.querySelector("#dialogs").textContent.includes("MFG-WO-07217")&&document.querySelector("#dialogs").textContent.includes("MFG-WO-07218")','Both actual WOs must appear before Start');
 await scan('CFG:CMD:CONFIRM');await assert('certFixture.started===0','Unchosen warning must block Start');
 await scan('CFG:SELECT:1');await scan('CFG:CMD:CONFIRM');await scan('SEPARATE-TAG','Tab');await scan('CFG:CMD:CONFIRM');
 await assert('certFixture.started===1&&JSON.parse(certFixture.calls.find(c=>c.method.endsWith("start_certificate_process")).args.sources)[0].qty===5','Replacement must keep the selected physical inputs');
 await wait('document.activeElement?.id==="main-scanner"');passed.push('1920x1080 kiosk wedge: first warning, separate choice, replacement, Start, focus restoration; Enter and Tab');
 await evaluate('certFixture.setup({barcode:true})');await scan('000111');await scan('CFG:QTY:MATERIAL:5');await scan('MESH_CONTAINER_3');await scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG');await scan('103-26');
 await scan('CFG:SELECT:2');await scan('CFG:CMD:CONFIRM');await scan('CFG:CMD:CONFIRM');
 await assert('certFixture.started===1&&JSON.parse(certFixture.calls.find(c=>c.method.endsWith("start_certificate_process")).args.output_destination).choice==="standalone"','Printed barcode flow must retain explicit standalone acknowledgement');
 passed.push('Printed Item Barcode gate and existing output-tag/Select/Confirm labels coexist without mouse input');
 await evaluate('certFixture.setup({progress:true})');await scan('CFG:QTY:GOOD:5');await scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG');await scan('103-26');await scan('CFG:SELECT:1');await scan('CFG:CMD:CONFIRM');await scan('SEPARATE-TAG');await scan('CFG:CMD:CONFIRM');
 await wait('certFixture.recorded===1');
 await assert('certFixture.recorded===1&&certFixture.calls.find(c=>c.method.endsWith("record_certificate_process_progress")).args.good_qty===5&&JSON.parse(certFixture.calls.find(c=>c.method.endsWith("record_certificate_process_progress")).args.destination_acknowledgement).tag_code==="SEPARATE-TAG"','Progress must review a changed output and send its bound acknowledgement');
 passed.push('Scanner-only output reporting binds the replacement and records one increment');
 await evaluate('certFixture.setup()');await scan('CFG:QTY:MATERIAL:5');await scan('MESH_CONTAINER_3');await scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG');await scan('103-26');await scan('CFG:SELECT:2');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.changed++');await scan('CFG:CMD:CONFIRM');
 await assert('certFixture.started===0','Changed genealogy must invalidate the earlier choice');await scan('CFG:CMD:CANCEL');await wait('document.activeElement?.id==="main-scanner"');
 passed.push('Changed genealogy reopens review; Cancel restores the panel scanner');
 await evaluate('certFixture.setup()');await scan('CFG:QTY:MATERIAL:5');await scan('MESH_CONTAINER_3');await scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG');await scan('UNKNOWN');
 await assert('!document.querySelector("#dialogs").textContent.includes("2. Continue")','Unverified genealogy must not offer standalone');await scan('CFG:SELECT:1');await scan('CFG:CMD:CONFIRM');await scan('CFG:CMD:CANCEL');
 await wait('document.activeElement?.id==="main-scanner"');await assert('certFixture.started===0&&!certFixture.lastRejection','Safe Cancel must not start or leave an unhandled scanner error');
 passed.push('Unknown genealogy and replacement cancellation remain scanner-only and create no Start');
 console.log(JSON.stringify({passed:passed.length,tests:passed,native_erpnext:false,physical_scanner:false},null,2));
}catch(error){console.error(error);process.exitCode=1;}finally{cleanup();}
