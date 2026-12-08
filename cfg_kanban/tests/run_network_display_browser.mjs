// Offline Chromium/Firefox demonstration. Synthetic HTTP server, no ERP/site writes.
import {spawn,spawnSync} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import assetBuild from './frappe_asset_build.cjs';
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const mode=process.env.CFG_BROWSER||'chrome';
const esbuild=process.env.CFG_ESBUILD;
const assets=new Map();
let styleURL;
const chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const firefox='/Applications/Firefox.app/Contents/MacOS/firefox';
let browser,socket,shutdown=false;let finish;
const outcome=new Promise(resolve=>finish=resolve);
let receiptNumber=0;const receipts=new Set();const health={reports:0,acks:0,piggybacks:0,last_state:''};
const salesFixture=JSON.parse(await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/sales_delivery_queue.json'),'utf8'));
const serviceFixture=JSON.parse(await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/service_task_floor.json'),'utf8'));
const syncFixture=JSON.parse(await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/process_sync_board.json'),'utf8'));
const state={sync:false,service:false,sales:false,approved:false,good:3,offline:false,csrf:false,state:'Active'};
function productionData(){const receipt='fixture-receipt-'+(++receiptNumber);receipts.add(receipt);return {render_receipt:receipt,state:state.state,device:{name:'Floor TV',location:'Rinse floor',display_scale:100,page_seconds:15,stale_seconds:90,reload_revision:0,display_theme:'Dark'},
 profile:{title:'Production A',columns:2,show_alerts:true,show_statistics:true,refresh_seconds:30},statistics:{running:2,ready:2},
 updated_at:'2026-12-02 10:00:00',data_age_seconds:0,stations:['RINSE','PACK','HOPPER'].map((workstation,i)=>({workstation,total_queued:3,rows:[{name:'EXEC'+i,operation:'Rinse <script class="injected">bad</script>',status:i?'Ready':'In Progress',item_code:'RAW',item_name:'Rice',target_qty:10,good_qty:state.good,reject_qty:0,progress_percent:state.good*10,work_order:'WO-TEST',job_card:'JC-TEST',readiness:'Ready',input_available_qty:5,effective_priority:'High'}]}))};}
function data(){const base=productionData(),source=state.sync?syncFixture:state.service?serviceFixture:state.sales?salesFixture:null;return source?{...structuredClone(source),device:base.device,render_receipt:base.render_receipt,state:base.state,data_age_seconds:0}:base;}
const server=http.createServer(async(req,res)=>{
 const url=new URL(req.url,'http://localhost');let body='';for await(const part of req)body+=part;
 res.setHeader('Cache-Control','no-store');
 if(url.pathname==='/fixture-result'){res.end('ok');finish(JSON.parse(body));return;}
 if(url.pathname==='/fixture-health'){res.setHeader('Content-Type','application/json');res.end(JSON.stringify(health));return;}
 if(url.pathname==='/fixture-control'){Object.assign(state,JSON.parse(body));res.end('{}');return;}
 if(url.pathname.startsWith('/api/method/')){
  if(state.csrf||req.headers['x-frappe-csrf-token']!=='fixture'){res.writeHead(400,{'Content-Type':'application/json'});res.end(JSON.stringify({exc_type:'CSRFTokenError',exception:'Invalid Request'}));return;}
  if(state.offline){res.writeHead(503);res.end('{}');return;}
  const method=url.pathname.split('.').at(-1),cookie=req.headers.cookie||'';let message;
  const payload=JSON.parse(body||'{}');
  if(method==='display_data'){
   message=cookie.includes('fixture_device')?data():{state:'Unpaired'};
   message.acknowledged=message.state==='Active'&&receipts.has(payload.render_receipt);
   if(message.acknowledged)health.piggybacks++;
  }else if(method==='report_display'){
   health.reports++;health.last_state=payload.client_state||'Live';
   message={state:state.state,acknowledged:state.state==='Active'&&payload.client_state==='Live'&&receipts.has(payload.render_receipt)};
   if(message.acknowledged)health.acks++;
  }
  else if(method==='begin_pairing'){res.setHeader('Set-Cookie','fixture_pending=opaque; HttpOnly; SameSite=Strict; Path=/');message={state:'Pending',pairing_code:'483921',expires_in:300};}
  else if(method==='pairing_status'&&state.approved&&cookie.includes('fixture_pending')){
   res.setHeader('Set-Cookie','fixture_device=opaque; HttpOnly; SameSite=Strict; Path=/');message={state:'Active'};
  }else message={state:'Pending',pairing_code:'483921',expires_in:299};
  res.setHeader('Content-Type','application/json');res.end(JSON.stringify({message}));return;
 }
 if(url.pathname==='/kanban-display'){
  let html=await fs.readFile(path.join(repo,'cfg_kanban/www/kanban-display.html'),'utf8');
  html=html.replace(/\{\{ include_style[^}]+\}\}/,'<link rel="stylesheet" href="'+styleURL+'">')
   .replace(/\{\{ include_script[^}]+\}\}/,'<script>window.CFG_DISPLAY_TEST=true;</script><script src="/display.js"></script><script src="/tests.js"></script>')
   .replace(/\{\{ csrf_token \| e \}\}/,'fixture');
  if(mode==='firefox')html=html.replace('</body>','<script>runNetworkDisplayTests().then(x=>fetch("/fixture-result",{method:"POST",body:JSON.stringify(x)})).catch(e=>fetch("/fixture-result",{method:"POST",body:JSON.stringify({error:e.stack})}));</script></body>');
  res.setHeader('Content-Type','text/html');res.end(html);return;
 }
 const files={'/display.js':'cfg_kanban/public/js/network_display.js','/tests.js':'cfg_kanban/tests/fixtures/network_display_browser.js'};
 if(assets.has(url.pathname)){res.setHeader('Content-Type',url.pathname.endsWith('.css')?'text/css':'text/javascript');res.end(assets.get(url.pathname));return;}
 if(files[url.pathname]){res.setHeader('Content-Type',url.pathname.endsWith('.css')?'text/css':'text/javascript');res.end(await fs.readFile(path.join(repo,files[url.pathname])));return;}
 res.writeHead(404);res.end();
});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const timer=setTimeout(()=>{finish({error:'Browser fixture timed out'});cleanup();},60000);
async function cleanup(){if(shutdown)return;shutdown=true;clearTimeout(timer);socket?.close();browser?.kill();server.close();}
try{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const port=server.address().port;
 const profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-network-display-'));
 if(!esbuild)throw new Error('Set CFG_ESBUILD to the installed esbuild executable');
 const build=spawnSync(esbuild,['cfg_kanban/public/cfg_network_display.bundle.js','--bundle','--minify','--target=es2017','--outdir='+profile+'/assets'],{cwd:repo,encoding:'utf8'});
 if(build.status!==0)throw new Error(build.stderr);
 assets.set('/display.js',await fs.readFile(profile+'/assets/cfg_network_display.bundle.js'));
 const styleBuild=await assetBuild.buildStyle({entryPoint:path.join(repo,'cfg_kanban/public/cfg_network_display.bundle.scss'),outdir:profile+'/styles'});
 const style=styleBuild.assets.find(asset=>asset.key==='cfg_network_display.bundle.css');
 if(!style)throw new Error('Native display CSS manifest key changed');
 styleURL='/assets/cfg_kanban/dist/css/'+path.basename(style.file);
 assets.set(styleURL,await fs.readFile(style.file));
 if(mode==='firefox'){
  await fs.writeFile(path.join(profile,'user.js'),'user_pref("app.update.auto",false);user_pref("browser.shell.checkDefaultBrowser",false);');
  browser=spawn(firefox,['--headless','--no-remote','--profile',profile,`http://127.0.0.1:${port}/kanban-display`]);
  browser.on('error',e=>finish({error:String(e)}));const result=await outcome;if(result.error)throw new Error(result.error);console.log(JSON.stringify({browser:mode,...result}));
 }else{
  browser=spawn(chrome,['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
  let endpoint='',stderr='';browser.stderr.on('data',b=>{stderr+=b;const m=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m)endpoint=m[1];});
  for(let i=0;i<100&&!endpoint;i++)await sleep(100);if(!endpoint)throw new Error(stderr);
  const tabs=await(await fetch(endpoint.replace(/^ws:/,'http:').replace(/\/devtools\/browser\/.*/, '/json/list'))).json();
  socket=new WebSocket(tabs[0].webSocketDebuggerUrl);await new Promise((r,j)=>{socket.onopen=r;socket.onerror=j;});let id=0;const pending=new Map();
  socket.onmessage=e=>{const v=JSON.parse(e.data);if(v.id&&pending.has(v.id)){const p=pending.get(v.id);pending.delete(v.id);v.error?p.reject(v.error):p.resolve(v.result);}};
  const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});socket.send(JSON.stringify({id:n,method,params}));});
  await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url:`http://127.0.0.1:${port}/kanban-display`});
  for(let i=0;i<100;i++){const r=await call('Runtime.evaluate',{expression:'typeof window.runNetworkDisplayTests === "function"'});if(r.result?.value)break;await sleep(100);}
  const result=await call('Runtime.evaluate',{expression:'runNetworkDisplayTests()',awaitPromise:true,returnByValue:true});
  if(result.exceptionDetails)throw new Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);
  const sizes=[];
  for(const sourceMode of ['production','sales','service','sync']){
   await call('Runtime.evaluate',{expression:'(async()=>{await fetch("/fixture-control",{method:"POST",body:JSON.stringify({sync:'+String(sourceMode==='sync')+',sales:'+String(sourceMode==='sales')+',service:'+String(sourceMode==='service')+'})});fixtureDisplay.poll();for(let i=0;i<100;i++){if(!fixtureDisplay.busy)return;await new Promise(r=>setTimeout(r,30));}})()',awaitPromise:true});
  for(const [width,height] of [[1920,1080],[3840,2160],[1080,1920]]){
   for(const scale of ['service','sync'].includes(sourceMode)?[100,150]:[100]){
   for(const layout of sourceMode==='sync'?['Resource Tiles','Horizontal Rows','List','Process Stages']:[null]){
   await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
   if(layout)await call('Runtime.evaluate',{expression:'fixtureDisplay.data.profile.layout='+JSON.stringify(layout)});
   for(const theme of sourceMode==='sync'?['Dark','Light']:['Dark']){
   await call('Runtime.evaluate',{expression:'fixtureDisplay.data.device.display_theme='+JSON.stringify(theme)});
   const r=await call('Runtime.evaluate',{expression:'fixtureDisplay.data.device.display_scale='+scale+';fixtureDisplay.render(); ({overflow:document.documentElement.scrollWidth>innerWidth||document.documentElement.scrollHeight>innerHeight, clipped:[...document.querySelectorAll(".job,.station,.cfg-soq,.cfg-soq-table,.cfg-sync-board,.cfg-sync-tile")].some(x=>x.scrollHeight>x.clientHeight+2)})',returnByValue:true});
   if(r.result.value.overflow||r.result.value.clipped)throw new Error('Clipped '+sourceMode+' display at '+width+'x'+height+' scale '+scale+': '+JSON.stringify(r.result.value));
   if(sourceMode==='sync'){const colour=await call('Runtime.evaluate',{expression:'getComputedStyle(document.querySelector(".cfg-sync-heading")).color===getComputedStyle(document.body).color',returnByValue:true});if(!colour.result.value)throw new Error('Resource heading does not follow '+theme+' theme');}
   sizes.push(sourceMode+' '+(layout||'')+' '+width+'x'+height+' scale '+scale+' '+theme);
   if(process.env.CFG_DISPLAY_SCREENSHOTS){const shot=await call('Page.captureScreenshot',{format:'png'});await fs.writeFile(path.join(process.env.CFG_DISPLAY_SCREENSHOTS,'network-display-'+sourceMode+'-'+width+'x'+height+(scale===100?'':'-'+scale)+(layout?'-'+layout.replaceAll(' ','-').toLowerCase()+'-'+theme.toLowerCase():'')+'.png'),Buffer.from(shot.data,'base64'));}
  }
  }
  }
  }
  }
  console.log(JSON.stringify({browser:mode,...result.result.value,layouts:sizes},null,2));
 }
}catch(e){console.error(e);process.exitCode=1;}finally{await cleanup();}
