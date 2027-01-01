// Offline Chrome scanner-input test. Synthetic Frappe adapter, no ERPNext site.
import {spawn} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const repo=process.env.CFG_NUMBER_REPO||path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const panel=await fs.readFile(process.env.CFG_NUMBER_PANEL||path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
function fragment(name){let index=panel.indexOf('\tasync function '+name+'(');if(index<0)index=panel.indexOf('\tfunction '+name+'(');if(index<0)throw Error('Missing production function '+name);const rest=panel.slice(index+1),next=/\n\t(?:async )?function /.exec(rest);return next?rest.slice(0,next.index):rest;}
const code=['material_run_candidates','open_material_run_dialog','material_run_feedback','material_run_coach_state','mount_material_run_coach','material_run_error_message','material_run_readiness','refresh_material_run_guide','material_run_boundary_command','bind_confirmation_scanner','handle_confirmation_scanner_value','capture_scan_behind_message'].map(fragment).join('\n');
const routes=new Map([['/','cfg_kanban/tests/fixtures/number_qr_browser.html'],['/assets/cfg_kanban/js/number_input.js','cfg_kanban/public/js/number_input.js'],['/jsqr.js','cfg_kanban/public/js/vendor/jsQR-1.4.0.js']]);
const qrPath=process.env.CFG_NUMBER_QR_IMAGES;
const server=http.createServer(async(req,res)=>{const url=new URL(req.url,'http://localhost');res.setHeader('Cache-Control','no-store');
 if(url.pathname==='/operator-fragments.js'){res.setHeader('Content-Type','text/javascript');res.end(code);return;}
 if(url.pathname==='/qr-images.json'&&qrPath){res.setHeader('Content-Type','application/json');res.end(await fs.readFile(qrPath));return;}
 if(!routes.has(url.pathname)){res.writeHead(404);res.end();return;}res.setHeader('Content-Type',url.pathname==='/'?'text/html':'text/javascript');res.end(await fs.readFile(path.join(repo,routes.get(url.pathname))));});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let browser,socket,stopped=false;
const deadline=setTimeout(()=>{console.error('Number QR browser fixture timed out');process.exitCode=1;cleanup();},60000);
function cleanup(){if(stopped)return;stopped=true;clearTimeout(deadline);socket?.close();browser?.kill();server.close();}
try{
 await new Promise((r,j)=>{server.once('error',j);server.listen(0,'127.0.0.1',r);});const port=server.address().port,profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-number-qr-browser-'));
 browser=spawn(process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
 let endpoint='',stderr='';browser.stderr.on('data',b=>{stderr+=b;const m=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m)endpoint=m[1];});
 for(let i=0;i<100&&!endpoint;i++)await sleep(100);if(!endpoint)throw Error(stderr);
 const tabs=await(await fetch(endpoint.replace(/^ws:/,'http:').replace(/\/devtools\/browser\/.*/, '/json/list'))).json();socket=new WebSocket(tabs[0].webSocketDebuggerUrl);await new Promise((r,j)=>{socket.onopen=r;socket.onerror=j;});let id=0;const pending=new Map();
 socket.onmessage=e=>{const v=JSON.parse(e.data);if(v.id&&pending.has(v.id)){const p=pending.get(v.id);pending.delete(v.id);v.error?p.reject(v.error):p.resolve(v.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});socket.send(JSON.stringify({id:n,method,params}));});
 const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
 const wait=async predicate=>{for(let i=0;i<100;i++){if(await evaluate(predicate))return;await sleep(30);}throw Error('Timed out: '+predicate);};
 const assert=async(expression,message)=>{if(!await evaluate(expression))throw Error(message);};
 const scan=async(text,{body=false,terminator='Enter'}={})=>{
  if(body)await evaluate('document.body.focus()');else await wait('document.activeElement?.id==="f-scanner_command"');
  if(body){for(const key of text)await call('Input.dispatchKeyEvent',{type:'keyDown',key,text:key});}else await call('Input.insertText',{text});
  await call('Input.dispatchKeyEvent',{type:'keyDown',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});await call('Input.dispatchKeyEvent',{type:'keyUp',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await wait('!numberFixture.dialog.element.isConnected || numberFixture.dialog.get_value("scanner_command")===""');
 };
 await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1365,height:1000,deviceScaleFactor:1,mobile:false});await call('Page.navigate',{url:`http://127.0.0.1:${port}/`});await wait('window.numberFixture?.ready');
 const passed=[];await evaluate('numberFixture.setup()');
 await wait('document.activeElement?.id==="f-scanner_command"');
 await assert('numberFixture.expiryInputMissingAtConstruction&&!numberFixture.dialog.get_field("printed_expiry").$input','Normal Flow must initialize with no hidden expiry input');
 await assert('document.querySelectorAll(".cfg-material-run-checklist .alert-danger").length===2','Existing red boundary and material checklist must render');
 await assert('state.active_command_dialog===numberFixture.dialog','Scanner dialog must be registered');passed.push('Initially hidden Date control preserves the original red checklist and scanner focus');
 await scan('100');await scan('+5');await assert('numberFixture.dialog.get_value("output_serial_boundary")==="105"','100 plus 5 must be 105');await assert('numberFixture.dialog.get_value("material_quantity")==="0"','boundary scan must not change material quantity');passed.push('Keyboard-wedge plain and additive scans update only New Output Boundary');
 await scan('+5',{body:true,terminator:'Tab'});await wait('numberFixture.dialog.get_value("output_serial_boundary")==="110"');await wait('document.activeElement?.id==="f-scanner_command"');passed.push('Scan captured after focus leaves the scanner field restores focus');
 await scan('999');await assert('numberFixture.dialog.get_value("output_serial_boundary")==="110"','numeric physical source must not overwrite boundary');await scan('CFG:CMD:MATERIAL_RUN_BOUNDARY');await scan('999');await assert('numberFixture.dialog.get_value("output_serial_boundary")==="999"','explicit boundary capture');await scan('CFG:QTY:MATERIAL:5');await scan('CFG:CMD:CONFIRM');await wait('!numberFixture.dialog.element.isConnected');await assert('numberFixture.calls.find(c=>c.method.endsWith("start_scanner_run")).args.output_serial_boundary==="999"','saved boundary payload');await assert('state.context.executions[0].status==="Ready"','preparation must not start operation');passed.push('Numeric source identity priority, explicit capture and existing Confirm payload preserved');
 await evaluate('numberFixture.setup()');await evaluate('numberFixture.dialog.model.scanner_command=""');await scan('100');await scan('+1');await scan('+1',{terminator:'Tab'});await scan('+1');await wait('numberFixture.dialog.get_value("output_serial_boundary")==="103"');await sleep(650);await assert('numberFixture.dialog.get_value("scanner_command")===""&&numberFixture.dialog.model.scanner_command===""','delayed model updates must not restore a previous scan');await scan('+1');await wait('numberFixture.dialog.get_value("output_serial_boundary")==="104"');await assert('numberFixture.dialog.get_value("material_quantity")==="0"','repeated additions must leave material quantity unchanged');await scan('20');await scan('+1',{terminator:'Tab'});await wait('numberFixture.dialog.get_value("output_serial_boundary")==="21"');await scan('CFG:CMD:CANCEL');passed.push('Repeated +1 scans stay separate with an already blank Frappe model, Enter/Tab and delayed input events');
 await evaluate('numberFixture.setup()');await evaluate('numberFixture.dialog.set_value("output_serial_boundary","LOT-A")');await scan('+5');await wait('String(numberFixture.dialog.cfg_material_scan_error||"").includes("non-numeric")');await assert('numberFixture.dialog.get_value("output_serial_boundary")==="LOT-A"','failed addition preserves text');await wait('document.activeElement?.id==="f-scanner_command"');await scan('100');await scan('CFG:CMD:CANCEL');await wait('document.activeElement?.id==="main-scanner"');passed.push('Non-numeric addition errors preserve values; success/error/cancel restore focus');
 await evaluate('numberFixture.setup({count:2})');await scan('100');await assert('numberFixture.dialog.get_value("execution_name")===""','plain number must not silently choose operation');await scan('CFG:SELECT:2');await scan('100');await scan('+5');await assert('numberFixture.dialog.get_value("execution_name")==="EXEC-1"&&numberFixture.dialog.get_value("output_serial_boundary")==="105"','explicit operation selection');await scan('CFG:CMD:CANCEL');passed.push('Multiple operations still require CFG:SELECT rather than a raw-number choice');
 await evaluate('numberFixture.setup()');await scan('100');await scan('CFG:QTY:MATERIAL:5');await scan('TAG');await evaluate('numberFixture.failStart=true');await scan('CFG:CMD:CONFIRM');await wait('Boolean(numberFixture.dialog.cfg_material_run_pending_request)');await scan('+5');await assert('numberFixture.dialog.get_value("output_serial_boundary")==="100"','uncertain request must freeze numeric edits');await scan('CFG:CMD:CANCEL');passed.push('Unacknowledged confirmation keeps its original numeric boundary frozen');
 await evaluate('numberFixture.setup({cmd:true})');await wait('document.activeElement?.id==="f-scanner_command"');
 await evaluate('(()=>{numberFixture.dialog.cfg_material_scan_error="Previous error";const input=document.querySelector("#f-printed_expiry");input.value="2027-07-31";input.dispatchEvent(new Event("change",{bubbles:true}));})()');
 await assert('numberFixture.dialog.cfg_selection_locked&&!numberFixture.dialog.cfg_material_scan_error&&document.querySelector("#dialogs").textContent.includes("2027-07-31")','Expiry change after lazy rendering must lock the operation, clear stale errors and refresh review');
 await scan('CFG:CMD:CANCEL');passed.push('Deferred expiry input retains its existing edit and review behavior');
 await evaluate('numberFixture.setup({cmd:true})');await wait('document.activeElement?.id==="f-scanner_command"');
 await assert('numberFixture.expiryInputMissingAtConstruction&&Boolean(numberFixture.dialog.get_field("printed_expiry").$input)','CMD flow must reveal the Date input after constructing its control');
 await assert('document.querySelectorAll(".cfg-material-run-checklist .alert-danger").length===2','CMD flow must retain both red checklist rows');
 await scan('CMD:D:20270630CMD:B:001234');await wait('numberFixture.dialog.get_value("printed_expiry")==="2027-06-30"');
 await assert('numberFixture.dialog.get_value("output_serial_boundary")==="001234"','Compact CMD must preserve serial zeros');
 await assert('document.querySelectorAll(".cfg-material-run-checklist .alert-danger").length===1','CMD must leave missing source material red');
 await scan('+1',{body:true,terminator:'Tab'});await wait('numberFixture.dialog.get_value("output_serial_boundary")==="001235"');
 await scan('CFG:QTY:MATERIAL:5');await scan('TAG');await assert('document.querySelectorAll(".cfg-material-run-checklist .alert-danger").length===0','Actual source/quantity should turn checklist green');
 await scan('CFG:CMD:CONFIRM');await wait('!numberFixture.dialog.element.isConnected');
 await assert('JSON.parse(numberFixture.calls.find(c=>c.method.endsWith("start_scanner_run")).args.material_run_data).values.output_serial==="001235"','Custom key and adjusted boundary must reach original start endpoint');
 await assert('numberFixture.calls.find(c=>c.method.endsWith("start_scanner_run")).args.printed_expiry==="2027-06-30"','CMD date must be retained');passed.push('Same compact D/B QR, red-to-green checklist, +1 and original source/Confirm flow work together');
 await evaluate('numberFixture.setup({cmd:true})');await scan('CMD:D:20270630CMD:B:001234');await scan('CMD:X:invalid');
 await wait('numberFixture.messages.some(m=>m.includes("Unavailable certificate scan identifier"))');
 await assert('numberFixture.dialog.get_value("output_serial_boundary")==="001234"&&numberFixture.dialog.get_value("printed_expiry")==="2027-06-30"','Rejected CMD must preserve prior data');
 await wait('document.activeElement?.id==="f-scanner_command"');await scan('CMD:D:20270630CMD:B:001234');await scan('CFG:CMD:CANCEL');await wait('document.activeElement?.id==="main-scanner"');
 await assert('numberFixture.cardLookups.length===0','Dialog scans must not fall through to Card lookup');passed.push('CMD validation error and Cancel preserve data and restore scanner focus without Card lookup');
 if(qrPath){const decoded=await evaluate(`(async()=>{const rows=await(await fetch('/qr-images.json')).json();const result=[];for(const row of rows){const img=new Image();img.src=row.qr_svg;await img.decode();const canvas=document.createElement('canvas');canvas.width=img.width+40;canvas.height=img.height+40;const c=canvas.getContext('2d');c.fillStyle='white';c.fillRect(0,0,canvas.width,canvas.height);c.drawImage(img,20,20);const image=c.getImageData(0,0,canvas.width,canvas.height);const qr=jsQR(image.data,image.width,image.height);result.push({expected:row.payload,actual:qr?.data});}return result;})()`);if(decoded.some(r=>r.expected!==r.actual))throw Error('QR decode mismatch: '+JSON.stringify(decoded));passed.push('Actual get_qr_svg numbers and +numbers decode to exact literal payloads');}
 console.log(JSON.stringify({passed:passed.length,tests:passed,qr_images_verified:Boolean(qrPath)},null,2));
}catch(error){console.error(error);process.exitCode=1;}finally{cleanup();}
