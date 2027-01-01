// Actual Material Run functions/CSS in Chrome kiosk with scanner key events.
// Shared synthetic Frappe controls and ERP responses; not native Bench/hardware acceptance.
import {spawn} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const repo=process.env.CFG_COACH_REPO||path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const panel=await fs.readFile(process.env.CFG_COACH_PANEL||path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
function fragment(name){const match=new RegExp('^([ \\t]+)(?:async )?function '+name+'\\(','m').exec(panel);if(!match)throw Error('Missing '+name);const rest=panel.slice(match.index),next=new RegExp('\\n'+match[1]+'(?:async )?function ').exec(rest.slice(match[0].length));return next?rest.slice(0,match[0].length+next.index):rest;}
const code=['material_run_candidates','open_material_run_dialog','material_run_feedback','material_run_coach_state',
 'mount_material_run_coach','material_run_error_message','material_run_readiness','refresh_material_run_guide',
 'bind_confirmation_scanner','handle_confirmation_scanner_value'].map(fragment).join('\n');
const shared=await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/number_qr_browser.html'),'utf8');
const prefix=shared.slice(0,shared.indexOf('<script src="/operator-fragments.js"></script>')).replace('<script src="/jsqr.js"></script>','').replace('</head>',`<style>
:root{--border-color:#d5dbe2;--modal-bg:#fff;--card-bg:#fff;--control-bg:#f3f5f7;--text-color:#202833;--green-500:#23945e;--red-500:#d83d47;--blue-500:#3085c6;--orange-500:#d99a25}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui}body>h1,#messages{display:none}
.modal{position:fixed;inset:0;display:block;max-width:none;margin:0;padding:0;border:0;border-radius:0;background:rgba(0,0,0,.25)}
.modal-dialog{margin:16px auto;width:600px;max-width:calc(100% - 24px)}.modal-content{background:white;border-radius:8px;border:1px solid #bbb}.modal-header{border-bottom:1px solid #ddd}.modal-header h2{font-size:18px;margin:0}.modal-body{padding:16px}.modal-footer{border-top:1px solid #ddd}.fields{display:block}.field{display:flex;margin-bottom:18px}.field[hidden]{display:none}input,select{max-width:100%;font-size:16px}button{font-size:14px}.standard-actions button{background:#252d36;color:white;border:0;border-radius:6px}p{margin-top:0}
</style><link rel="stylesheet" href="/operator.css"></head>`);
const bootstrap=String.raw`
window.coachFixture=fixture;
const NativeAdapter=frappe.ui.Dialog;
frappe.ui.Dialog=class extends NativeAdapter{
 constructor(options){super(options);const dialog=document.createElement('div'),content=document.createElement('div'),header=document.createElement('div'),body=document.createElement('div'),footer=document.createElement('div'),actions=document.createElement('div');
 dialog.className='modal-dialog';content.className='modal-content';header.className='modal-header';body.className='modal-body';footer.className='modal-footer';actions.className='standard-actions';
 header.append(this.element.querySelector('h2'));body.append(this.element.querySelector('.fields'));actions.append(this.primary);footer.append(actions);content.append(header,body,footer);dialog.append(content);this.element.append(dialog);this.primary.className='btn btn-primary';
 }
};
const originalCall=frappe.call;
frappe.call=async request=>{
 if(fixture.checkDelay&&request.method.includes('identify_material_run_scan'))await new Promise(resolve=>setTimeout(resolve,fixture.checkDelay));
 if(request.args?.scan_value==='WRONG-WAREHOUSE'){
  fixture.calls.push(structuredClone(request));const message='BAG: scanned source F01 - FZD differs from released ERP source F02 - FZD. '+('Full diagnostic detail. '.repeat(35));
  throw {responseJSON:{exc_type:'ValidationError',_server_messages:JSON.stringify([JSON.stringify({message})])}};
 }
 return originalCall(request);
};
fixture.setup=async function({cmd=true,count=1}={}){
 fixture.dialog?.hide();fixture.calls=[];fixture.messages=[];fixture.cardLookups=[];fixture.failStart=false;fixture.lastRejection=null;fixture.mode='Every Material Run';fixture.checkDelay=0;
 state.operator={employee:'EMP',permissions:{report_progress:true}};state.session_token='SYNTHETIC';state.context.card={name:'CARD',qr_code:'CARD-QR'};
 state.context.executions=Array.from({length:count},(_,i)=>({name:'EXEC-'+i,status:'Ready',operation:'Cendol Packing',job_card:'JC-'+i,material_run_control:'Required Before Progress',material_run_context:{
  execution_status:'Ready',boundary_mode:'Every Material Run',boundary_required:true,material_rules:[{rule_row:'BAG',item_code:'BAG',stock_uom:'Nos',qty_per_output:1}],
  ...(cmd?{data_scan_schema:{schema_hash:'SHORT-SCHEMA',boundary_field:'output_serial',expiry_field:'printed_expiry',fields:[{field_key:'printed_expiry',label:'Expiry'},{field_key:'output_serial',label:'Boundary'}]}}:{})
 }}));await open_material_run_dialog();
};
fixture.geometry=()=>{
 const dialog=fixture.dialog.element,body=dialog.querySelector('.modal-body'),rect=element=>{const r=element.getBoundingClientRect();return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,width:r.width,height:r.height};};
 return {next:rect(dialog.querySelector('.cfg-run-coach-next')),result:rect(dialog.querySelector('.cfg-run-coach-result')),input:rect(document.querySelector('#f-scanner_command')),primary:rect(fixture.dialog.primary),body:rect(body),scroll:body.scrollTop,max:body.scrollHeight-body.clientHeight,viewport:innerHeight};
};
fixture.visible=()=>{const g=fixture.geometry();return ['next','result','input','primary'].every(key=>g[key].top>=0&&g[key].bottom<=innerHeight+1&&g[key].left>=0&&g[key].right<=innerWidth+1)&&g.body.height>30;};
fixture.ready=true;
`;
const html=prefix+'<script src="/operator-fragments.js"></script><script>'+bootstrap+'</script></body></html>';
const server=http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store');const url=new URL(req.url,'http://localhost');
 if(url.pathname==='/'){res.setHeader('Content-Type','text/html');res.end(html);return;}
 if(url.pathname==='/operator-fragments.js'){res.setHeader('Content-Type','text/javascript');res.end(code);return;}
 const name={'/assets/cfg_kanban/js/number_input.js':'cfg_kanban/public/js/number_input.js','/operator.css':'cfg_kanban/public/css/kanban_operator.css'}[url.pathname];
 if(name){res.setHeader('Content-Type',name.endsWith('.css')?'text/css':'text/javascript');res.end(await fs.readFile(url.pathname==='/operator.css'&&process.env.CFG_COACH_CSS?process.env.CFG_COACH_CSS:path.join(repo,name)));return;}
 res.writeHead(404);res.end();
});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));let browser,socket,closed=false;
const timer=setTimeout(()=>{console.error('Material Run kiosk check timed out');process.exitCode=1;cleanup();},60000);
function cleanup(){if(closed)return;closed=true;clearTimeout(timer);socket?.close();browser?.kill();server.close();}
try{
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 const profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-material-run-coach-'));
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
 const assert=async(expression,message)=>{if(!await evaluate(expression))throw Error(message+' '+JSON.stringify(await evaluate('coachFixture.geometry()')));};
 const scan=async(text,terminator='Enter')=>{
  await wait('document.activeElement?.id==="f-scanner_command"');await call('Input.insertText',{text});
  await call('Input.dispatchKeyEvent',{type:'keyDown',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await call('Input.dispatchKeyEvent',{type:'keyUp',key:terminator,code:terminator,windowsVirtualKeyCode:terminator==='Tab'?9:13});
  await wait('!coachFixture.dialog.element.isConnected||!coachFixture.dialog.cfg_material_run_checking');
  await wait('!coachFixture.dialog.element.isConnected||coachFixture.dialog.get_value("scanner_command")===""');
 };
 await call('Page.enable');await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/'});await wait('window.coachFixture?.ready');
 const passed=[];
 for(const [width,height] of [[1366,768],[640,900],[390,700],[320,568],[1024,480]]){
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});await evaluate('coachFixture.setup()');
  await assert('coachFixture.visible()','Pinned cues/scanner/actions must fit '+width+'x'+height);
  await assert('!document.querySelector("#dialogs details")&&document.querySelector("#f-output_serial_boundary")','Details must stay expanded');
  await scan('CFG:CMD:SCROLL_BOTTOM','Tab');await assert('coachFixture.geometry().scroll>0&&coachFixture.visible()','Scroll bottom must retain both cues');
  const before=await evaluate('coachFixture.geometry()');await scan('100');await scan('+1','Tab');await scan('+1');
  await assert('coachFixture.dialog.get_value("output_serial_boundary")==="102"&&coachFixture.visible()','Repeated number scans must preserve layout');
  await assert('Math.abs(coachFixture.geometry().next.top-'+before.next.top+')<1&&Math.abs(coachFixture.geometry().input.bottom-'+before.input.bottom+')<1','Focus must not move the pinned cues');
  await scan('CFG:CMD:SCROLL_TOP');await assert('coachFixture.geometry().scroll===0','Top command');
  await scan('CFG:CMD:SCROLL_DOWN');await assert('coachFixture.geometry().scroll>0','Down command');
  await scan('CFG:CMD:SCROLL_UP');await assert('coachFixture.geometry().scroll===0','Up command');
  await scan('CFG:CMD:CANCEL');await wait('document.activeElement?.id==="main-scanner"');
  passed.push(width+'x'+height+': fixed cue/result/dock, expanded details, four scanner scroll commands, repeated +1 and Cancel');
 }
 await call('Emulation.setDeviceMetricsOverride',{width:640,height:900,deviceScaleFactor:1,mobile:false});await evaluate('coachFixture.setup()');
 await scan('CMD:D:20270630CMD:B:001234');await scan('CFG:QTY:MATERIAL:5');await scan('CFG:CMD:SCROLL_BOTTOM');
 await scan('WRONG-WAREHOUSE');await assert('document.querySelector(".cfg-run-coach-result").dataset.tone==="error"&&coachFixture.visible()','Persistent red rejection must fit with full details below');
 await assert('document.querySelector(".cfg-material-run-checklist").textContent.includes("F02 - FZD")&&document.querySelector(".cfg-material-run-checklist").textContent.includes("Full diagnostic detail")','Complete server error stays in expanded details');
 await assert('coachFixture.dialog.get_value("output_serial_boundary")==="001234"&&coachFixture.dialog.get_value("printed_expiry")==="2027-06-30"','Rejection must retain CMD data');
 await scan('TAG','Tab');await assert('document.querySelector(".cfg-run-coach-result").dataset.tone==="success"&&document.querySelector(".cfg-run-coach-next").textContent.includes("Scan Confirm")','Valid source must show result and next Confirm');
 await scan('CFG:CMD:CONFIRM');await wait('!coachFixture.dialog.element.isConnected');
 await assert('coachFixture.calls.filter(row=>row.method.endsWith("start_scanner_run")).length===1&&state.context.executions[0].status==="Ready"','One prepare must not start physical operation');
 passed.push('CMD D/B, persistent server rejection/full error, preserved values, source correction, exact Confirm and separate Start Operation');
 await evaluate('coachFixture.setup()');await scan('TAG');await assert('document.querySelector(".cfg-run-coach-next").textContent.includes("Scan material quantity")','Source-first next quantity');
 await scan('CFG:QTY:MATERIAL:5');await scan('CFG:CMD:MATERIAL_RUN_BOUNDARY');await scan('CFG:CMD:SCROLL_DOWN');await scan('200');
 await assert('coachFixture.dialog.get_value("output_serial_boundary")==="200"&&coachFixture.dialog.cfg_material_draws.length===1','Scroll cannot alter armed boundary or source-first material');
 await scan('CFG:CMD:CANCEL');passed.push('Source-first and armed boundary capture survive details scrolling');
 await evaluate('coachFixture.setup({count:2})');await assert('coachFixture.dialog.get_value("execution_name")===""&&document.querySelector(".cfg-run-coach-next").textContent.includes("Select operation")','No ambiguous operation selection');
 await scan('CFG:SELECT:2');await scan('100');await scan('CFG:QTY:MATERIAL:5');await scan('TAG');await evaluate('coachFixture.failStart=true');await scan('CFG:CMD:CONFIRM');
 await wait('Boolean(coachFixture.dialog.cfg_material_run_pending_request)');const original=await evaluate('JSON.stringify(coachFixture.dialog.cfg_material_run_pending_request)');
 await scan('CFG:CMD:SCROLL_BOTTOM');await scan('+1');await assert('JSON.stringify(coachFixture.dialog.cfg_material_run_pending_request)==='+JSON.stringify(original),'Uncertain original payload must remain frozen');
 await assert('document.querySelector(".cfg-run-coach-next").textContent.includes("Retry original Confirm")','Uncertain confirmation next cue');
 await evaluate('coachFixture.failStart=false');await scan('CFG:CMD:CONFIRM');await wait('!coachFixture.dialog.element.isConnected');
 await assert('coachFixture.calls.filter(row=>row.method.endsWith("start_scanner_run")).every(row=>row.args.execution_name==="EXEC-1"&&JSON.stringify(row.args)==='+JSON.stringify(original)+')','Retry uses same token, payload and explicit operation');
 passed.push('Explicit numbered lane, frozen uncertain confirmation, safe scroll and exact original retry');
 console.log(JSON.stringify({passed:passed.length,tests:passed,native_frappe:false,physical_scanner:false},null,2));
 if(process.env.CFG_COACH_SCREENSHOT){await evaluate('coachFixture.setup()');const image=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await fs.writeFile(process.env.CFG_COACH_SCREENSHOT,Buffer.from(image.data,'base64'));}
}catch(error){console.error(error);process.exitCode=1;}finally{cleanup();}
