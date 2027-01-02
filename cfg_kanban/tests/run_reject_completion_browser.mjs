// Actual reject-aware completion/receipt functions in Chrome kiosk with scanner key events.
// Shared synthetic Frappe controls and ERP responses; not native Bench/hardware acceptance.
import {spawn} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const panel=await fs.readFile(path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
function fragment(name){const match=new RegExp('^([ \\t]+)(?:async )?function '+name+'\\(','m').exec(panel);if(!match)throw Error('Missing '+name);const rest=panel.slice(match.index),next=new RegExp('\\n'+match[1]+'(?:async )?function ').exec(rest.slice(match[0].length));return next?rest.slice(0,match[0].length+next.index):rest;}
const code=['run_context_execution_action','select_scanner_execution_action','job_action','manufacture_receipt_dialog','material_confirmation_fields','bind_confirmation_scanner','handle_confirmation_scanner_value'].map(fragment).join('\n');
const shared=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/number_qr_browser.html'),'utf8');
const prefix=shared.slice(0,shared.indexOf('<script src="/operator-fragments.js"></script>')).replace('<script src="/jsqr.js"></script>','').replace('</head>',`<style>
:root{--border-color:#d5dbe2;--modal-bg:#fff;--card-bg:#fff;--control-bg:#f3f5f7;--text-color:#202833;--green-500:#23945e;--red-500:#d83d47;--blue-500:#3085c6;--orange-500:#d99a25}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui}body>h1,#messages{display:none}
.modal{position:fixed;inset:0;display:block;max-width:none;margin:0;padding:0;border:0;border-radius:0;background:rgba(0,0,0,.25)}
.modal-dialog{margin:16px auto;width:600px;max-width:calc(100% - 24px)}.modal-content{background:white;border-radius:8px;border:1px solid #bbb}.modal-header{border-bottom:1px solid #ddd}.modal-header h2{font-size:18px;margin:0}.modal-body{padding:16px}.modal-footer{border-top:1px solid #ddd}.fields{display:block}.field{display:flex;margin-bottom:18px}.field[hidden]{display:none}input,select{max-width:100%;font-size:16px}table{width:100%;border-collapse:collapse}th,td{padding:5px;border-bottom:1px solid #ddd}td input{width:100%}button{font-size:14px}.standard-actions button{background:#252d36;color:white;border:0;border-radius:6px}p{margin-top:0}
</style><link rel="stylesheet" href="/operator.css"></head>`);
const bootstrap=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/reject_completion_browser_bootstrap.js'),'utf8');
const html=prefix+'<script src="/operator-fragments.js"></script><script>'+bootstrap+'</script></body></html>';
const server=http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store');const url=new URL(req.url,'http://localhost');
 if(url.pathname==='/'){res.setHeader('Content-Type','text/html');res.end(html);return;}
 if(url.pathname==='/operator-fragments.js'){res.setHeader('Content-Type','text/javascript');res.end(code);return;}
 const name={'/assets/cfg_kanban/js/number_input.js':'cfg_kanban/public/js/number_input.js','/operator.css':'cfg_kanban/public/css/kanban_operator.css'}[url.pathname];
 if(name){res.setHeader('Content-Type',name.endsWith('.css')?'text/css':'text/javascript');res.end(await fs.readFile(path.join(repo,name)));return;}
 res.writeHead(404);res.end();
});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));let browser,socket,closed=false;
const timer=setTimeout(()=>{console.error('Reject completion kiosk check timed out');process.exitCode=1;cleanup();},60000);
function cleanup(){if(closed)return;closed=true;clearTimeout(timer);socket?.close();browser?.kill();server.close();}
try{
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 const profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-reject-completion-'));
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
 const assert=async(expression,message)=>{if(!await evaluate(expression))throw Error(message+' '+JSON.stringify(await evaluate('({messages:rejectFixture.messages,errors:rejectFixture.errors})')));};
 const scan=async(text,terminator='Enter')=>{
  await wait('document.activeElement?.id==="f-scanner_command"||document.activeElement?.id==="main-scanner"');await call('Input.insertText',{text});
  await call('Input.dispatchKeyEvent',{type:'keyDown',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await call('Input.dispatchKeyEvent',{type:'keyUp',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await evaluate('Promise.resolve()');
  await wait('!rejectFixture.dialog?.element.isConnected||rejectFixture.dialog.get_value("scanner_command")===""');
 };
 await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1280,height:800,deviceScaleFactor:1,mobile:false});
 await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/'});await wait('window.rejectFixture?.ready');
 const passed=[];
 await scan('CFG:CMD:COMPLETE_JOB_CARD');await wait('rejectFixture.actions.length===1');
 await assert('rejectFixture.actions[0][1]==="complete"','Existing recorded work completed without new progress');passed.push('Single exact completion via scanner');
 await evaluate('rejectFixture.setup({count:2})');await scan('CFG:CMD:COMPLETE_JOB_CARD');await wait('document.activeElement?.id==="f-scanner_command"');
 await scan('CFG:CMD:CONFIRM');await assert('rejectFixture.actions.length===0','Ambiguous completion requires an explicit selection');
 await scan('CFG:SELECT:2','Tab');await scan('CFG:CMD:CONFIRM');await wait('rejectFixture.actions.length===1');
 await assert('rejectFixture.actions[0][0]==="EXEC-1"','Explicit numbered choice');passed.push('Ambiguous executions use numbered Select and Confirm');
 await evaluate('rejectFixture.setup({count:2})');await scan('CFG:CMD:COMPLETE_JOB_CARD');await scan('CFG:CMD:CANCEL');
 await assert('rejectFixture.actions.length===0&&document.activeElement.id==="main-scanner"','Cancel leaves work untouched and restores focus');passed.push('Cancel preserves work and scanner focus');
 for(const config of [{permission:false},{verified:false}]){await evaluate('rejectFixture.setup('+JSON.stringify(config)+')');await scan('CFG:CMD:COMPLETE_JOB_CARD');await assert('rejectFixture.calls.length===0','Unqualified completion must not call API');}
 passed.push('Missing permission and unverified rejection do not dispatch');
 await evaluate('rejectFixture.setup();rejectFixture.fail=true');await scan('CFG:CMD:COMPLETE_JOB_CARD');
 await assert('document.activeElement.id==="main-scanner"&&rejectFixture.actions.length===0','Native rejection restores focus');passed.push('Native error restores scan readiness');
 await evaluate('rejectFixture.setup()');await scan('CFG:CMD:PREPARE_RECEIPT');await wait('document.activeElement?.id==="f-scanner_command"');
 await assert('Number(rejectFixture.dialog.get_value("output_qty"))===99','Accepted good defaults to 99');
 await assert('document.body.textContent.includes("ERP gross quantity")&&document.body.textContent.includes("100")&&document.body.textContent.includes("Recorded process loss")','Gross/loss shown separately');
 await scan('CFG:CMD:CONFIRM','Tab');await wait('rejectFixture.submitted');
 await assert('Number(rejectFixture.calls.at(-1).args.output_qty)===99&&rejectFixture.calls.at(-1).args.defer_submit_for_scanning===1','Scanner creates exact 99-good draft');
 passed.push('Receipt shows original100/loss1/good99 and scanner confirmation submits good99 to preparation');
 await evaluate('rejectFixture.setup()');await scan('CFG:CMD:PREPARE_RECEIPT');await scan('CFG:CMD:CANCEL');await assert('rejectFixture.calls.length===0','Receipt Cancel creates no document');passed.push('Receipt Cancel is safe');
 await assert('!rejectFixture.lastRejection&&rejectFixture.errors.length===0','No uncaught JavaScript errors');
 const destination=process.env.CFG_REJECT_ARTIFACTS||await fs.mkdtemp(path.join(os.tmpdir(),'cfg-reject-browser-'));await fs.mkdir(destination,{recursive:true});
 await fs.writeFile(path.join(destination,'browser_results.json'),JSON.stringify({environment:'Headless Chrome kiosk, actual production functions, synthetic controls/server, no native Bench or physical scanner',passed},null,2));
 console.log(JSON.stringify({passed,artifacts:destination},null,2));

}catch(error){console.error(error);process.exitCode=1;}finally{cleanup();}
