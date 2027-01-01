// Actual Production/Process progress functions/CSS in Chrome kiosk with scanner key events.
// Shared synthetic Frappe controls and ERP responses; not native Bench/hardware acceptance.
import {spawn} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const repo=process.env.CFG_PROGRESS_REPO||path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const panel=await fs.readFile(process.env.CFG_PROGRESS_PANEL||path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
function fragment(name){const match=new RegExp('^([ \\t]+)(?:async )?function '+name+'\\(','m').exec(panel);if(!match)throw Error('Missing '+name);const rest=panel.slice(match.index),next=new RegExp('\\n'+match[1]+'(?:async )?function ').exec(rest.slice(match[0].length));return next?rest.slice(0,match[0].length+next.index):rest;}
const code=["progress_feedback", "progress_visible_checks", "progress_check_issues", "progress_coach_state", "refresh_progress_coach", "mount_progress_coach", "progress_scan_value", "handle_progress_check_scan", "progress_check_command", "progress_scan_is_local", "progress_is_foreground", "progress_scan_input", "handle_progress_scan", "progress_dialog", "dialog_field", "configure_dynamic_visibility", "visible_dynamic_definitions", "parse_visible_condition", "parse_condition_value", "evaluate_visible_condition", "condition_truthy", "refresh_progress_material_guide", "handle_progress_material_quantity", "apply_scanned_quantity", "submit_active_progress", "cancel_active_dialog", "focus_progress_scanner", "mount_material_run_coach", "material_run_error_message", "process_scan", "capture_scan_behind_message"].map(fragment).join('\n');
const shared=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/number_qr_browser.html'),'utf8');
const prefix=shared.slice(0,shared.indexOf('<script src="/operator-fragments.js"></script>')).replace('<script src="/jsqr.js"></script>','').replace('</head>',`<style>
:root{--border-color:#d5dbe2;--modal-bg:#fff;--card-bg:#fff;--control-bg:#f3f5f7;--text-color:#202833;--green-500:#23945e;--red-500:#d83d47;--blue-500:#3085c6;--orange-500:#d99a25}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui}body>h1,#messages{display:none}
.modal{position:fixed;inset:0;display:block;max-width:none;margin:0;padding:0;border:0;border-radius:0;background:rgba(0,0,0,.25)}
.modal-dialog{margin:16px auto;width:600px;max-width:calc(100% - 24px)}.modal-content{background:white;border-radius:8px;border:1px solid #bbb}.modal-header{border-bottom:1px solid #ddd}.modal-header h2{font-size:18px;margin:0}.modal-body{padding:16px}.modal-footer{border-top:1px solid #ddd}.fields{display:block}.field{display:flex;margin-bottom:18px}.field[hidden]{display:none}input,select{max-width:100%;font-size:16px}table{width:100%;border-collapse:collapse}th,td{padding:5px;border-bottom:1px solid #ddd}td input{width:100%}button{font-size:14px}.standard-actions button{background:#252d36;color:white;border:0;border-radius:6px}p{margin-top:0}
</style><link rel="stylesheet" href="/operator.css"></head>`);
const bootstrap=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/progress_coach_browser_bootstrap.js'),'utf8');
const html=prefix+'<script src="/operator-fragments.js"></script><script>'+bootstrap+'</script></body></html>';
const server=http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store');const url=new URL(req.url,'http://localhost');
 if(url.pathname==='/'){res.setHeader('Content-Type','text/html');res.end(html);return;}
 if(url.pathname==='/operator-fragments.js'){res.setHeader('Content-Type','text/javascript');res.end(code);return;}
 const name={'/assets/cfg_kanban/js/number_input.js':'cfg_kanban/public/js/number_input.js','/operator.css':'cfg_kanban/public/css/kanban_operator.css'}[url.pathname];
 if(name){res.setHeader('Content-Type',name.endsWith('.css')?'text/css':'text/javascript');res.end(await fs.readFile(url.pathname==='/operator.css'&&process.env.CFG_PROGRESS_CSS?process.env.CFG_PROGRESS_CSS:path.join(repo,name)));return;}
 res.writeHead(404);res.end();
});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));let browser,socket,closed=false;
const timer=setTimeout(()=>{console.error('Progress kiosk check timed out');process.exitCode=1;cleanup();},60000);
function cleanup(){if(closed)return;closed=true;clearTimeout(timer);socket?.close();browser?.kill();server.close();}
try{
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 const profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-progress-coach-'));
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
 const assert=async(expression,message)=>{if(!await evaluate(expression))throw Error(message+' '+JSON.stringify(await evaluate('progressFixture.geometry()')));};
 const scan=async(text,terminator='Enter')=>{
  await wait('document.activeElement?.id==="f-scanner_command"');await call('Input.insertText',{text});
  await call('Input.dispatchKeyEvent',{type:'keyDown',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await call('Input.dispatchKeyEvent',{type:'keyUp',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await evaluate('state.active_progress_dialog?.scan_queue');
  await wait('!progressFixture.dialog.element.isConnected||progressFixture.dialog.get_value("scanner_command")===""');
 };
 await call('Page.enable');await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/'});await wait('window.progressFixture?.ready');
 const passed=[];
 for(const [width,height] of [[1366,768],[640,900],[390,700],[320,568],[1024,480]]){
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
  for(const type of ['Physical Batch Card','Process Card']){
   await evaluate('progressFixture.setup({type:'+JSON.stringify(type)+'})');
   await assert('progressFixture.visible()','Progress cues, totals, scanner and action must fit '+type+' '+width+'x'+height);
   await assert('!document.querySelector("#dialogs details")&&document.querySelector("#f-dynamic_check17")','All operation fields remain expanded');
   await scan('CFG:CMD:SCROLL_BOTTOM','Tab');await assert('progressFixture.geometry().scroll>0&&progressFixture.visible()','Scroll bottom must retain cues');
   const before=await evaluate('progressFixture.geometry()');await scan('CFG:QTY:GOOD:+1');await scan('CFG:QTY:GOOD:+1','Tab');await scan('CFG:QTY:REJECT:+1');
   await assert('progressFixture.dialog.get_value("good_qty")==="2"&&progressFixture.dialog.get_value("reject_qty")==="1"','Repeated quantity scans');
   await assert('document.querySelector("[data-quantity=good]").textContent==="2"&&document.querySelector("[data-quantity=reject]").textContent==="1"&&progressFixture.visible()','Visible current Good/Reject totals');
   await assert('Math.abs(progressFixture.geometry().next.top-'+before.next.top+')<1&&Math.abs(progressFixture.geometry().input.bottom-'+before.input.bottom+')<1','No focus/layout jump');
   await scan('CFG:CMD:SCROLL_TOP');await assert('progressFixture.geometry().scroll===0','Top');await scan('CFG:CMD:SCROLL_DOWN');await assert('progressFixture.geometry().scroll>0','Down');await scan('CFG:CMD:SCROLL_UP');await assert('progressFixture.geometry().scroll===0','Up');
   await scan('CFG:CMD:CANCEL');await wait('document.activeElement?.id==="main-scanner"');
  }
  passed.push(width+'x'+height+': both Card types; fixed next/result/totals/dock, expanded fields, scrolling, quantity scans and Cancel');
 }
 await call('Emulation.setDeviceMetricsOverride',{width:640,height:900,deviceScaleFactor:1,mobile:false});
 await evaluate('progressFixture.setup({definitions:[requiredCheckbox]})');await scan('CFG:QTY:GOOD:5');await scan('CFG:CMD:CONFIRM');
 await assert('progressFixture.calls.length===1&&document.querySelector(".cfg-run-coach-result").dataset.tone==="error"','Missing required check must be visible without submission');
 await scan('CFG:CMD:PROGRESS_CHECKS');await scan('CFG:SELECT:1');await scan('CFG:CMD:SCROLL_BOTTOM');await scan('CFG:CMD:PROGRESS_NO');
 await assert('progressFixture.dialog.get_value("dynamic_qc")===0&&document.querySelector(".cfg-run-coach-result").dataset.tone==="error"','No cannot auto-approve a required check');
 await scan('CFG:CMD:PROGRESS_CHECKS');await scan('CFG:SELECT:1');await scan('CFG:CMD:PROGRESS_YES');await scan('CFG:CMD:CONFIRM');await wait('!progressFixture.dialog.element.isConnected');
 await assert('progressFixture.calls.filter(row=>row.method.endsWith("submit_progress")).length===1&&progressFixture.calls.at(-1).args.values[0].value===1','One successful required-checkbox report');
 passed.push('Required checkbox via scanner choices/Yes/No, visible red missing check, no automatic approval and one report');
 await evaluate('progressFixture.setup({type:"Process Card",definitions:[{field_key:"toggle",label:"Needs reference",field_type:"Check"},{field_key:"reference",label:"Reference",field_type:"Data",mandatory:1,visible_condition:"toggle == 1"}]})');
 await scan('CFG:QTY:GOOD:3');await scan('CFG:CMD:PROGRESS_CHECKS');await scan('CFG:SELECT:1');await scan('1');
 await assert('!progressFixture.dialog.get_field("dynamic_reference").df.hidden&&progressFixture.dialog.get_field("dynamic_reference").df.reqd','Conditional operation field visible/required');
 await scan('CFG:CMD:PROGRESS_CHECKS');await scan('CFG:SELECT:2');await scan('REF-123');await scan('CFG:CMD:CONFIRM');await wait('!progressFixture.dialog.element.isConnected');
 await assert('progressFixture.calls.at(-1).args.values.some(row=>row.field_key==="reference"&&row.value==="REF-123")','Process Card retains conditional answers');
 passed.push('Process Card conditional fields, raw scanner value and original visible-value payload');
 await evaluate('progressFixture.setup({definitions:[],materials:12})');await scan('CFG:QTY:GOOD:10');await scan('CFG:CMD:NEXT_MATERIALS');await scan('CFG:SELECT:1');await scan('CFG:QTY:MATERIAL:5');await scan('CFG:QTY:MATERIAL:+2');await scan('CFG:CMD:CONFIRM');await wait('!progressFixture.dialog.element.isConnected');
 await assert('JSON.stringify(progressFixture.calls.at(-1).args.material_usage)===JSON.stringify({M10:7})','Paged actual material use, UOM and BOM zero semantics');
 passed.push('Material choice past ten rows, additive use and unchanged 0=BOM payload');
 await evaluate('progressFixture.setup({type:"Process Card",definitions:[{field_key:"kind",label:"Result",field_type:"Select",mandatory:1,options:Array.from({length:12},(_,i)=>"RESULT-"+i).join("\\n")},{field_key:"day",label:"Inspection date",field_type:"Date",mandatory:1}]})');
 await scan('CFG:QTY:GOOD:2');await scan('CFG:CMD:PROGRESS_CHECKS');await scan('CFG:SELECT:1');await scan('CFG:CMD:NEXT_MATERIALS');await scan('CFG:SELECT:2');
 await assert('progressFixture.dialog.get_value("dynamic_kind")==="RESULT-11"','Paged Select check values');
 await scan('CFG:CMD:PROGRESS_CHECKS');await scan('CFG:SELECT:2');await scan('2027-02-30');await assert('document.querySelector(".cfg-run-coach-result").dataset.tone==="error"','Malformed date stays red');await scan('2027-02-28');
 await scan('CFG:CMD:CONFIRM');await wait('!progressFixture.dialog.element.isConnected');await assert('progressFixture.calls.at(-1).args.values.find(row=>row.field_key==="day").value==="2027-02-28"','Date retained in original progress payload');
 passed.push('Process Card Select options over ten and ISO date validation use scanner-only value entry');

 await evaluate('progressFixture.setup({definitions:[]})');await scan('CFG:QTY:GOOD:5');await evaluate('progressFixture.fail="rejected"');await scan('CFG:CMD:CONFIRM');
 await assert('progressFixture.dialog.element.isConnected&&document.querySelector(".cfg-run-coach-result").dataset.tone==="error"&&progressFixture.visible()','Persistent server rejection and fixed cues');
 await assert('document.querySelector("[data-fieldname=progress_validation]").textContent.includes("Full diagnostic detail")','Full server message below');
 await assert('progressFixture.dialog.get_value("good_qty")==="5"&&!progressFixture.dialog.get_field("scanner_command").df.read_only','Captured inputs and scanner retained');
 await evaluate('progressFixture.fail=null');await scan('CFG:CMD:CONFIRM');await wait('!progressFixture.dialog.element.isConnected');
 passed.push('Full inline server rejection, quantities retained and controlled correction/submission');
 await evaluate('progressFixture.setup({definitions:[]})');await scan('CFG:QTY:GOOD:2');await evaluate('progressFixture.fail="unknown"');await scan('CFG:CMD:CONFIRM');
 await scan('CFG:CMD:SCROLL_BOTTOM');await scan('CFG:CMD:CONFIRM');await scan('CFG:QTY:GOOD:+1');
 await assert('progressFixture.calls.filter(row=>row.method.endsWith("submit_progress")).length===1&&progressFixture.dialog.get_value("good_qty")==="2"','Unknown outcome cannot auto-resubmit');
 await scan('CFG:CMD:CANCEL');await wait('document.activeElement?.id==="main-scanner"');passed.push('Unknown acknowledgement freezes edits/submission while scrolling/Cancel remain usable');
 await evaluate('progressFixture.setup()');await scan('CFG:QTY:GOOD:4');await scan('CFG:CMD:HELP');await evaluate('handle_progress_scan(state.active_progress_dialog,"CFG:QTY:GOOD:+100")');await assert('progressFixture.dialog.get_value("good_qty")==="4"','Background progress cannot consume another popup scan');await evaluate('document.body.focus()');
 const text='CFG:CMD:CANCEL';for(const key of text)await call('Input.dispatchKeyEvent',{type:'keyDown',key,text:key});
 await call('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});await wait('!progressFixture.help&&document.activeElement?.id==="f-scanner_command"');
 await assert('progressFixture.dialog.element.isConnected&&progressFixture.dialog.get_value("good_qty")==="4"','Help dismissal preserves report');await scan('CFG:CMD:CANCEL');
 passed.push('Help/global command forwarding, topmost-modal guard and scanner-only return without losing progress');
 await evaluate('progressFixture.setup()');await wait('document.activeElement?.id==="f-scanner_command"');await evaluate('state.operator.employee="OTHER"');
 await call('Input.insertText',{text:'CFG:CMD:CONFIRM'});await call('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});
 await wait('!progressFixture.dialog.element.isConnected');await assert('progressFixture.calls.length===1','Changed Employee cannot submit the old report');passed.push('Employee/Card scope guard refuses stale report submission');
 console.log(JSON.stringify({passed:passed.length,tests:passed,native_frappe:false,physical_scanner:false},null,2));
 if(process.env.CFG_PROGRESS_SCREENSHOT){await evaluate('progressFixture.setup({type:"Process Card"})');await scan('CFG:QTY:GOOD:50');await scan('CFG:QTY:REJECT:2');const image=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await fs.writeFile(process.env.CFG_PROGRESS_SCREENSHOT,Buffer.from(image.data,'base64'));}

}catch(error){console.error(error);process.exitCode=1;}finally{cleanup();}
