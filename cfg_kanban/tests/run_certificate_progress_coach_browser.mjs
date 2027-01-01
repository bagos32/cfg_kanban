// Actual Certificate Progress functions/CSS in Chrome kiosk with scanner key events.
// Shared synthetic Frappe controls and ERP responses; not native Bench/hardware acceptance.
import {spawn} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const repo=process.env.CFG_CERTIFICATE_PROGRESS_REPO||path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const panel=await fs.readFile(process.env.CFG_CERTIFICATE_PROGRESS_PANEL||path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
function fragment(name){const match=new RegExp('^([ \\t]+)(?:async )?function '+name+'\\(','m').exec(panel);if(!match)throw Error('Missing '+name);const rest=panel.slice(match.index),next=new RegExp('\\n'+match[1]+'(?:async )?function ').exec(rest.slice(match[0].length));return next?rest.slice(0,match[0].length+next.index):rest;}
const code=['certificate_progress_key', 'read_certificate_progress', 'save_certificate_progress', 'certificate_progress_values', 'lock_certificate_progress_fields', 'certificate_progress_current', 'certificate_progress_foreground', 'certificate_progress_notice', 'certificate_progress_coach_state', 'mount_certificate_progress_coach', 'open_certificate_process_progress', 'certificate_capture_fields', 'certificate_capture_values', 'certificate_data_menu', 'apply_certificate_data_scan', 'activate_certificate_dialog', 'rearm_certificate_scanner', 'handle_certificate_dialog_scan', 'mount_progress_coach', 'mount_material_run_coach', 'material_run_error_message', 'capture_scan_behind_message'].map(fragment).join('\n');
const shared=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/number_qr_browser.html'),'utf8');
const prefix=shared.slice(0,shared.indexOf('<script src="/operator-fragments.js"></script>')).replace('<script src="/jsqr.js"></script>','').replace('</head>',`<style>
:root{--border-color:#d5dbe2;--modal-bg:#fff;--card-bg:#fff;--control-bg:#f3f5f7;--text-color:#202833;--green-500:#23945e;--red-500:#d83d47;--blue-500:#3085c6;--orange-500:#d99a25}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui}body>h1,#messages{display:none}
.modal{position:fixed;inset:0;display:block;max-width:none;margin:0;padding:0;border:0;border-radius:0;background:rgba(0,0,0,.25)}
.modal-dialog{margin:16px auto;width:600px;max-width:calc(100% - 24px)}.modal-content{background:white;border-radius:8px;border:1px solid #bbb}.modal-header{border-bottom:1px solid #ddd}.modal-header h2{font-size:18px;margin:0}.modal-body{padding:16px}.modal-footer{border-top:1px solid #ddd}.fields{display:block}.field{display:flex;margin-bottom:18px}.field[hidden]{display:none}input,select{max-width:100%;font-size:16px}table{width:100%;border-collapse:collapse}th,td{padding:5px;border-bottom:1px solid #ddd}td input{width:100%}button{font-size:14px}.standard-actions button{background:#252d36;color:white;border:0;border-radius:6px}p{margin-top:0}
</style><link rel="stylesheet" href="/operator.css"></head>`);
const bootstrap=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/certificate_progress_coach_browser_bootstrap.js'),'utf8');
const html=prefix+'<script src="/destination.js"></script><script src="/operator-fragments.js"></script><script>'+bootstrap+'</script></body></html>';
const server=http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store');const url=new URL(req.url,'http://localhost');
 if(url.pathname==='/'){res.setHeader('Content-Type','text/html');res.end(html);return;}
 if(url.pathname==='/operator-fragments.js'){res.setHeader('Content-Type','text/javascript');res.end(code);return;}
 const name={'/destination.js':'cfg_kanban/public/js/certificate_output_destination.js','/assets/cfg_kanban/js/number_input.js':'cfg_kanban/public/js/number_input.js','/operator.css':'cfg_kanban/public/css/kanban_operator.css'}[url.pathname];
 if(name){res.setHeader('Content-Type',name.endsWith('.css')?'text/css':'text/javascript');res.end(await fs.readFile(url.pathname==='/operator.css'&&process.env.CFG_CERTIFICATE_PROGRESS_CSS?process.env.CFG_CERTIFICATE_PROGRESS_CSS:path.join(repo,name)));return;}
 res.writeHead(404);res.end();
});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));let browser,socket,closed=false;
const timer=setTimeout(()=>{console.error('Certificate Progress kiosk check timed out');process.exitCode=1;cleanup();},60000);
function cleanup(){if(closed)return;closed=true;clearTimeout(timer);socket?.close();browser?.kill();server.close();}
try{
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 const profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-certificate-progress-coach-'));
 browser=spawn(process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
  '--headless=new','--kiosk','--start-fullscreen','--no-first-run','--no-default-browser-check','--disable-gpu','--disable-background-networking',
  '--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
 let endpoint='',stderr='';browser.stderr.on('data',chunk=>{stderr+=chunk;const match=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(match)endpoint=match[1];});
 for(let i=0;i<100&&!endpoint;i++)await sleep(100);if(!endpoint)throw Error(stderr||'Chrome did not start');
 const tabs=await(await fetch(endpoint.replace(/^ws:/,'http:').replace(/\/devtools\/browser\/.*/,'/json/list'))).json();
 socket=new WebSocket(tabs[0].webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let id=0;const pending=new Map();socket.onmessage=event=>{const value=JSON.parse(event.data);if(value.id&&pending.has(value.id)){const p=pending.get(value.id);pending.delete(value.id);value.error?p.reject(value.error):p.resolve(value.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});socket.send(JSON.stringify({id:n,method,params}));});
 const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
 const wait=async expression=>{for(let i=0;i<160;i++){if(await evaluate(expression))return;await sleep(20);}throw Error('Timed out: '+expression);};
 const assert=async(expression,message)=>{if(!await evaluate(expression))throw Error(message+' '+JSON.stringify(await evaluate('certFixture.geometry()')));};
 const scan=async(text,terminator='Enter')=>{
  await wait('document.activeElement?.id==="f-scanner_command"');await call('Input.insertText',{text});
  await call('Input.dispatchKeyEvent',{type:'keyDown',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await call('Input.dispatchKeyEvent',{type:'keyUp',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await evaluate('certFixture.dialog.cfg_scan_queue');
  await wait('!certFixture.dialog.element.isConnected||certFixture.dialog.get_value("scanner_command")===""');
 };
 await call('Page.enable');await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/'});await wait('window.certFixture?.ready');
 const passed=[];
 const recorded=()=>evaluate('certFixture.calls.filter(row=>row.method.endsWith("record_certificate_process_progress"))');
 const prepare=async(tag='NEW-TAG')=>{await scan('CFG:QTY:GOOD:5');await scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG');await scan(tag);await scan('CMD:D:20270110CMD:B:003850');};
 for(const [width,height] of [[1366,768],[640,900],[390,700],[320,568],[1024,480]]){
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
  await evaluate('certFixture.setup()');
  await assert('certFixture.visible()','Certificate cues, totals, scanner/action must fit '+width+'x'+height);
  await assert('!document.querySelector("#dialogs details")&&document.querySelector("#f-cert_data_extra12")','All certificate fields remain expanded');
  await scan('CFG:CMD:SCROLL_BOTTOM','Tab');await assert('certFixture.geometry().scroll>0&&certFixture.visible()','Bottom retains cues');
  const before=await evaluate('certFixture.geometry()');await scan('CFG:QTY:GOOD:5');await scan('CFG:QTY:GOOD:+1','Tab');await scan('CFG:QTY:GOOD:+1');await scan('CFG:QTY:REJECT:+1');
  await wait('document.querySelector("[data-quantity=good]").textContent==="7"');
  await assert('document.querySelector("[data-quantity=reject]").textContent==="1"&&certFixture.visible()','Visible micro-lot quantities');
  await assert('Math.abs(certFixture.geometry().next.top-'+before.next.top+')<1&&Math.abs(certFixture.geometry().input.bottom-'+before.input.bottom+')<1','No focus/layout jump');
  await scan('CFG:CMD:SCROLL_TOP');await assert('certFixture.geometry().scroll===0','Top');await scan('CFG:CMD:SCROLL_DOWN');await assert('certFixture.geometry().scroll>0','Down');await scan('CFG:CMD:SCROLL_UP');await assert('certFixture.geometry().scroll===0','Up');
  await assert('certFixture.calls.length===0','Scrolling/quantities create no stock or progress event');
  await scan('CFG:CMD:CANCEL');await wait('document.activeElement?.id==="main-scanner"');
  passed.push(width+'x'+height+': fixed cues/totals/dock, expanded certificate details, scrolling, repeated quantity scans and Cancel');
 }
 await call('Emulation.setDeviceMetricsOverride',{width:640,height:900,deviceScaleFactor:1,mobile:false});
 await evaluate('certFixture.setup()');await prepare();
 await assert('certFixture.dialog.get_value("printed_expiry")==="2027-01-10"&&certFixture.dialog.get_value("cert_data_output_serial")==="003850"','Short compound bag QR works with receiving-tag controller');
 await wait('document.querySelector(".cfg-run-coach-result").dataset.tone==="success"');await scan('CFG:CMD:SCROLL_BOTTOM');await scan('CMD:BAD:xx');
 await wait('document.querySelector(".cfg-run-coach-result").dataset.tone==="error"');
 await assert('certFixture.dialog.get_value("cert_data_output_serial")==="003850"&&document.querySelector("[data-fieldname=certificate_validation]").textContent.includes("Full diagnostic detail")&&certFixture.visible()','Invalid CMD retains values and full diagnostic below fixed red cue');
 await scan('CMD:D:20270110CMD:B:003851');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.submit');await wait('!certFixture.dialog.element.isConnected');
 await assert('certFixture.recorded===1&&certFixture.cardLookups.length===1','One acknowledged report');
 await assert('JSON.parse(certFixture.calls.at(-1).args.captured_data).output_serial==="003851"','Original capture field/schema preserved');
 passed.push('Short CMD data, invalid all-or-nothing capture, complete inline diagnostic and one correlated report');

 await evaluate('certFixture.setup()');await scan('CFG:CMD:CERTIFICATE_OUTPUT_TAG');await scan('OTHER-WO');
 await wait('document.querySelector(".cfg-run-coach-next strong").textContent.includes("Choose receiving")');
 await assert('document.querySelector("[data-fieldname=receiving_tag_review]").textContent.includes("MFG-WO-07217")&&document.querySelector("[data-fieldname=receiving_tag_review]").textContent.includes("MFG-WO-07218")','Exact WO warning remains expanded');
 await scan('CFG:CMD:SCROLL_BOTTOM');await scan('CFG:CMD:CONFIRM');await assert('certFixture.recorded===0','Choice cannot be skipped');await scan('CFG:SELECT:1');await scan('CFG:CMD:CONFIRM');
 await wait('document.querySelector(".cfg-run-coach-next strong").textContent.includes("Scan receiving")');await scan('SEPARATE-TAG');await scan('CMD:D:20270110CMD:B:003850');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.submit');
 await assert('certFixture.recorded===1&&certFixture.calls.at(-1).args.output_tag_scan==="SEPARATE-TAG"','Separate choice preserves sources/quantities and exact destination');
 passed.push('First mismatched tag warning, explicit separate choice and replacement without re-entering source data');

 await evaluate('certFixture.setup()');await prepare('OTHER-WO');await scan('CFG:SELECT:2');await scan('CFG:CMD:CONFIRM');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.submit');
 await assert('JSON.parse(certFixture.calls.at(-1).args.destination_acknowledgement).choice==="standalone"&&certFixture.recorded===1','Permitted standalone remains explicit');
 passed.push('Standalone receiving-tag acknowledgement retains original fingerprint/choice');

 await evaluate('certFixture.setup()');await scan('UNKNOWN');await scan('CFG:SELECT:2');await scan('CFG:CMD:CONFIRM');await assert('certFixture.recorded===0&&certFixture.dialog.get_value("output_tag")==="UNKNOWN"','Unverified genealogy cannot select standalone');await scan('CFG:CMD:CANCEL');
 passed.push('Ambiguous receiving genealogy still requires a separate tag');

 await evaluate('certFixture.setup()');await prepare();await scan('CFG:CMD:CERTIFICATE_DATA');await scan('CFG:CMD:NEXT_MATERIALS');await scan('CFG:SELECT:3');
 await wait('document.querySelector(".cfg-run-coach-next p").textContent.includes("Certificate observation 10")');await scan('OBSERVATION-10');await assert('certFixture.dialog.get_value("cert_data_extra10")==="OBSERVATION-10"','Paged selected-field scanner capture');await scan('CFG:CMD:CANCEL');
 passed.push('Certificate Data menu, more than ten fields, numbered choice and raw value retain original mapping');

 await evaluate('certFixture.setup()');await prepare();await evaluate('certFixture.fail="rejected"');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.submit');
 await wait('document.querySelector(".cfg-run-coach-result").dataset.tone==="error"');await assert('document.querySelector("[data-fieldname=certificate_validation]").textContent.includes("Full server diagnostic")&&certFixture.visible()&&!certFixture.dialog.certificate_progress_pending','Rejected outcome unlocks corrections with full inline error');
 const rejected=await recorded();await evaluate('certFixture.fail=null');await scan('CFG:QTY:GOOD:4');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.submit');const corrected=await recorded();
 if(corrected.length!==2||corrected[1].args.event_token===rejected[0].args.event_token||corrected[1].args.good_qty!==4)throw Error('Rejected attempt correction/token changed incorrectly');
 passed.push('Correlated server rejection, preserved fields, new token only after confirmed rejection');

 await evaluate('certFixture.setup({destination:false})');await prepare();await evaluate('certFixture.fail="lost"');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.submit');await wait('document.querySelector(".cfg-run-coach-next strong").textContent.includes("Retry original")');
 const original=await recorded();await scan('CFG:CMD:SCROLL_BOTTOM');await scan('CFG:QTY:GOOD:+100');await scan('DIFFERENT-TAG');await scan('CFG:CMD:CANCEL');
 await evaluate('certFixture.setup({destination:false,keepSaved:true})');await assert('certFixture.dialog.get_value("good_qty")==="5"&&certFixture.dialog.certificate_progress_pending','Saved evidence restored after Cancel/reopen');
 await evaluate('state.session_token="REAUTHORIZED"');await scan('CFG:CMD:SCROLL_TOP');await scan('CFG:CMD:CONFIRM');await evaluate('certFixture.submit');const retried=await recorded();
 const expected={...original[0].args,operator_session_token:'REAUTHORIZED'};
 if(JSON.stringify(retried[0].args)!==JSON.stringify(expected))throw Error('Retry did not preserve exact original payload');
 await assert('!localStorage.getItem("cfg_certificate_progress_v1:CYCLE").includes("SYNTHETIC")','No credentials stored');
 passed.push('Lost acknowledgement: exact durable retry across scrolling, locked edits, Cancel/reopen and reauthentication');

 await evaluate('certFixture.setup()');await prepare();await scan('CFG:CMD:HELP');await evaluate('handle_certificate_dialog_scan(certFixture.dialog,"CFG:QTY:GOOD:+100")');await assert('certFixture.dialog.get_value("good_qty")==="5"','Background dialog cannot consume Help scans');
 await evaluate('document.body.tabIndex=-1;document.body.focus()');for(const key of 'CFG:CMD:CANCEL')await call('Input.dispatchKeyEvent',{type:'keyDown',key,text:key});await call('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});
 await wait('!certFixture.help&&document.activeElement?.id==="f-scanner_command"');await scan('CFG:CMD:CANCEL');
 passed.push('Help overlay, topmost guard, scanner-only return and preserved micro-lot');
 await evaluate('certFixture.setup()');await wait('document.activeElement?.id==="f-scanner_command"');await evaluate('state.operator.employee="OTHER"');await call('Input.insertText',{text:'CFG:CMD:CONFIRM'});await call('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});await wait('!certFixture.dialog.element.isConnected');await assert('certFixture.recorded===0','Changed Employee cannot submit old dialog');
 passed.push('Employee/Card/Run UI scope guard prevents stale submission');
 console.log(JSON.stringify({passed:passed.length,tests:passed,native_frappe:false,physical_scanner:false},null,2));
 if(process.env.CFG_CERTIFICATE_PROGRESS_SCREENSHOT){await evaluate('certFixture.setup()');await prepare();const image=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await fs.writeFile(process.env.CFG_CERTIFICATE_PROGRESS_SCREENSHOT,Buffer.from(image.data,'base64'));}

}catch(error){console.error(error);process.exitCode=1;}finally{cleanup();}
