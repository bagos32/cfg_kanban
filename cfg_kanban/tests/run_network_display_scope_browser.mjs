// Offline Chrome/Firefox TV demonstration, isolated browser, no ERP/site writes.
import {spawn,spawnSync} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import assetBuild from './frappe_asset_build.cjs';
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const mode=process.env.CFG_BROWSER||'chrome',assets=new Map();
const stock=JSON.parse(await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/network_display_stock.json'),'utf8'));
const sales=JSON.parse(await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/sales_delivery_queue.json'),'utf8'));
sales.rows=sales.rows.slice(0,2);sales.profile.page_rows=1;
const state={approved:false,sequence:true,denied:false,offline:false,age:0};
let counter=0,styleURL,browser,socket,closed=false,finish;const resultPromise=new Promise(r=>finish=r);
const receipts=new Set();
const server=http.createServer(async(req,res)=>{
 const url=new URL(req.url,'http://localhost');let body='';for await(const b of req)body+=b;
 res.setHeader('Cache-Control','no-store');
 if(url.pathname==='/fixture-control'){Object.assign(state,JSON.parse(body));res.end('{}');return;}
 if(url.pathname==='/fixture-result'){res.end('ok');finish(JSON.parse(body));return;}
 if(url.pathname.startsWith('/api/method/')){
  if(state.offline){res.writeHead(503);res.end('{}');return;}
  if(req.headers['x-frappe-csrf-token']!=='fixture'){res.writeHead(400);res.end(JSON.stringify({exc_type:'CSRFTokenError'}));return;}
  const method=url.pathname.split('.').at(-1),payload=JSON.parse(body||'{}'),paired=(req.headers.cookie||'').includes('fixture_device=');let message;
  if(method==='begin_pairing'){res.setHeader('Set-Cookie','fixture_pending=opaque; HttpOnly; SameSite=Strict; Path=/');message={state:'Pending',pairing_code:'483921',expires_in:300};}
  else if(method==='pairing_status'){
   if(state.approved){res.setHeader('Set-Cookie','fixture_device=opaque; HttpOnly; SameSite=Strict; Path=/');message={state:'Active'};}
   else message={state:'Pending',pairing_code:'483921',expires_in:300};
  }else if(!paired)message={state:'Unpaired'};
  else if(state.denied)message={state:'Authorization Required',acknowledged:false};
  else if(method==='report_display')message={state:'Active',acknowledged:receipts.has(payload.render_receipt)};
  else{
   const index=state.sequence&&Number(payload.sequence_position)===1?1:0;
   message=structuredClone(index?sales:stock);message.state='Active';message.data_age_seconds=state.age;
   message.device={name:'Shared TV',location:'Two-company floor',display_scale:100,display_theme:'Dark',page_seconds:15,stale_seconds:60,reload_revision:0};
   if(state.sequence)message.sequence={name:'COMBINED',title:'Company A + B',version:'v1',index,current_profile:index?'SALES':'STOCK',page_seconds:5,entries:[{profile:'STOCK'},{profile:'SALES'}]};
   message.render_receipt='scope-receipt-'+(++counter);receipts.add(message.render_receipt);
   message.acknowledged=receipts.has(payload.render_receipt);
  }
  res.setHeader('Content-Type','application/json');res.end(JSON.stringify({message}));return;
 }
 if(url.pathname==='/kanban-display'){
  let html=await fs.readFile(path.join(repo,'cfg_kanban/www/kanban-display.html'),'utf8');
  html=html.replace(/\{\{ include_style[^}]+\}\}/,'<link rel="stylesheet" href="'+styleURL+'">')
   .replace(/\{\{ include_script[^}]+\}\}/,'<script>window.CFG_DISPLAY_TEST=true;</script><script src="/display.js"></script><script src="/tests.js"></script>')
   .replace(/\{\{ csrf_token \| e \}\}/,'fixture');
  if(mode==='firefox')html=html.replace('</body>','<script>runNetworkDisplayScopeTests().then(x=>fetch("/fixture-result",{method:"POST",body:JSON.stringify(x)})).catch(e=>fetch("/fixture-result",{method:"POST",body:JSON.stringify({error:e.stack})}));</script></body>');
  res.setHeader('Content-Type','text/html');res.end(html);return;
 }
 if(url.pathname==='/tests.js'){res.setHeader('Content-Type','text/javascript');res.end(await fs.readFile(path.join(repo,'cfg_kanban/tests/fixtures/network_display_scope_browser.js')));return;}
 if(assets.has(url.pathname)){res.setHeader('Content-Type',url.pathname.endsWith('.css')?'text/css':'text/javascript');res.end(assets.get(url.pathname));return;}
 res.writeHead(404);res.end();
});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const deadline=setTimeout(()=>{finish({error:'TV scope browser test timed out'});cleanup();},90000);
function cleanup(){if(closed)return;closed=true;clearTimeout(deadline);socket?.close();browser?.kill();server.close();}
try{
 await new Promise((r,j)=>{server.once('error',j);server.listen(0,'127.0.0.1',r);});
 const port=server.address().port,profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-tv-scope-browser-'));
 if(!process.env.CFG_ESBUILD)throw new Error('Set CFG_ESBUILD to installed esbuild executable');
 const js=spawnSync(process.env.CFG_ESBUILD,['cfg_kanban/public/cfg_network_display.bundle.js','--bundle','--minify','--target=es2017','--outdir='+profile+'/assets'],{cwd:repo,encoding:'utf8'});
 if(js.status!==0)throw new Error(js.stderr);assets.set('/display.js',await fs.readFile(profile+'/assets/cfg_network_display.bundle.js'));
 const css=await assetBuild.buildStyle({entryPoint:path.join(repo,'cfg_kanban/public/cfg_network_display.bundle.scss'),outdir:profile+'/styles'});
 const style=css.assets.find(a=>a.key==='cfg_network_display.bundle.css');styleURL='/assets/cfg_kanban/dist/css/'+path.basename(style.file);assets.set(styleURL,await fs.readFile(style.file));
 if(mode==='firefox'){
  await fs.writeFile(profile+'/user.js','user_pref("app.update.auto",false);user_pref("browser.shell.checkDefaultBrowser",false);');
  browser=spawn(process.env.CFG_FIREFOX||'/Applications/Firefox.app/Contents/MacOS/firefox',['--headless','--no-remote','--profile',profile,`http://127.0.0.1:${port}/kanban-display`]);
  browser.on('error',e=>finish({error:String(e)}));const result=await resultPromise;if(result.error)throw new Error(result.error);console.log(JSON.stringify({browser:mode,...result}));
 }else{
  browser=spawn(process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
  let endpoint='',stderr='';browser.stderr.on('data',b=>{stderr+=b;const m=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m)endpoint=m[1];});
  for(let i=0;i<100&&!endpoint;i++)await sleep(100);if(!endpoint)throw new Error(stderr);
  const tabs=await(await fetch(endpoint.replace(/^ws:/,'http:').replace(/\/devtools\/browser\/.*/, '/json/list'))).json();
  socket=new WebSocket(tabs[0].webSocketDebuggerUrl);await new Promise((r,j)=>{socket.onopen=r;socket.onerror=j;});let id=0;const pending=new Map();
  socket.onmessage=e=>{const v=JSON.parse(e.data);if(v.id&&pending.has(v.id)){const p=pending.get(v.id);pending.delete(v.id);v.error?p.reject(v.error):p.resolve(v.result);}};
  const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});socket.send(JSON.stringify({id:n,method,params}));});
  const evaluate=async(expression,options={})=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,...options});if(r.exceptionDetails)throw new Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
  await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url:`http://127.0.0.1:${port}/kanban-display`});
  for(let i=0;i<100;i++){if(await evaluate('typeof window.runNetworkDisplayScopeTests==="function"'))break;await sleep(100);}
  const result=await evaluate('runNetworkDisplayScopeTests()',{timeout:60000});
  const layouts=[];
  for(const companyCount of [2,8]){
  if(companyCount===8)await evaluate(`(()=>{const d=scopeDisplay.data;d.statistics.companies=8;const i=d.columns.findIndex(c=>c.key==='combined_on_hand');const extra=[];for(let n=2;n<8;n++){extra.push({key:'company_'+n,company:'Company '+n,label:'Company '+n+' Manufacturing and Trading',weight:3.5,kind:'stock_quantity',precision:6});d.rows.forEach(r=>r['company_'+n]=0);}d.columns.splice(i,0,...extra);d.columns.filter(c=>c.company).forEach(c=>c.weight=3.5);})()`);
  for(const [width,height] of [[1920,1080],[3840,2160],[1080,1920]])for(const scale of [100,150])for(const theme of ['Dark','Light']){
   await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
   const sizing=await evaluate(`(()=>{const d=scopeDisplay.data;d.profile.page_rows=25;d.device.display_scale=${scale};d.device.display_theme=${JSON.stringify(theme)};scopeDisplay.render();return {overflow:document.documentElement.scrollWidth>innerWidth||document.documentElement.scrollHeight>innerHeight,clipped:[...document.querySelectorAll('.cfg-soq,.cfg-soq-table')].some(x=>x.scrollHeight>x.clientHeight+2),controls:document.querySelectorAll('main button,main a,main input,main select').length};})()`);
   if(sizing.overflow||sizing.clipped||sizing.controls)throw new Error('Stock TV layout '+companyCount+' Companies '+width+'x'+height+' scale '+scale+' '+theme+': '+JSON.stringify(sizing));
   layouts.push(companyCount+' Companies '+width+'x'+height+' '+scale+' '+theme);
   if(process.env.CFG_DISPLAY_SCREENSHOTS){const shot=await call('Page.captureScreenshot',{format:'png'});await fs.writeFile(path.join(process.env.CFG_DISPLAY_SCREENSHOTS,'stock-tv-'+companyCount+'-'+width+'x'+height+'-'+scale+'-'+theme+'.png'),Buffer.from(shot.data,'base64'));}
  }
  }
  console.log(JSON.stringify({browser:mode,...result,layouts,css:path.basename(style.file)},null,2));
 }
}catch(error){console.error(error);process.exitCode=1;}finally{cleanup();}
