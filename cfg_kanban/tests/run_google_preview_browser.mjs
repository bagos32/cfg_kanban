// Standalone offline smoke test: Node 22+ and Chrome/Firefox. No real ERPNext or printer.
import {spawn,spawnSync} from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const chrome=process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const mode=process.env.CFG_BROWSER||'chrome';
const firefox=process.env.CFG_FIREFOX||'/Applications/Firefox.app/Contents/MacOS/firefox';
let finishFirefox;const firefoxResult=new Promise(resolve=>finishFirefox=resolve);
const esbuild=process.env.CFG_ESBUILD||path.resolve(repo,'../frappe/node_modules/.bin/esbuild');
let bundleURL,bundle,driverURL;const bundles=new Map();
const files=['cfg_kanban/tests/fixtures/google_preview_browser.html','cfg_kanban/public/js/delivery_maps.js'];
const server=http.createServer(async(req,res)=>{
 const rel=new URL(req.url,'http://localhost').pathname.slice(1);
 if(bundles.has('/'+rel)){res.setHeader('Content-Type','text/javascript');res.end(bundles.get('/'+rel));return;}
 if(mode==='firefox'&&rel==='cfg-fixture-result'&&req.method==='POST'){
  let body='';for await(const chunk of req){body+=chunk;if(body.length>200000){res.writeHead(413);res.end();finishFirefox({error:'Fixture result too large'});return;}}
  res.end('ok');try{finishFirefox(JSON.parse(body));}catch(_){finishFirefox({error:'Invalid Firefox fixture result'});}return;
 }
 if(!files.includes(rel)){res.writeHead(404);res.end();return;}
 try{let source=await fs.readFile(path.join(repo,rel));
  if(rel.endsWith('.html'))source=source.toString().replace('__CFG_GOOGLE_PREVIEW_BUNDLE__',bundleURL).replace('__CFG_GOOGLE_DRIVER_BUNDLE__',driverURL);
  if(mode==='firefox'&&rel.endsWith('.html'))source=source.toString()+`<script>runGooglePreviewTests().then(result=>fetch('/cfg-fixture-result',{method:'POST',body:JSON.stringify(result)})).catch(error=>fetch('/cfg-fixture-result',{method:'POST',body:JSON.stringify({error:String(error.message||error),stack:error.stack})}));</script>`;
  res.setHeader('Content-Type',rel.endsWith('.html')?'text/html; charset=utf-8':rel.endsWith('.css')?'text/css':'text/javascript');res.end(source);}
 catch(_){res.writeHead(500);res.end();}
});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let browser,socket,profile;let shutdown=false;
const deadline=setTimeout(()=>{console.error('Offline browser check timed out');process.exitCode=1;finishFirefox({error:'Offline Firefox check timed out'});cleanup();},60000);
async function cleanup(){if(shutdown)return;shutdown=true;clearTimeout(deadline);socket?.close();browser?.kill('SIGTERM');server.close();}
try{
 if(!['chrome','firefox'].includes(mode))throw new Error('CFG_BROWSER must be chrome or firefox.');
 if(mode==='chrome'&&typeof WebSocket==='undefined')throw new Error('Node 22+ with WebSocket is required for this standalone browser test.');
 await fs.access(mode==='firefox'?firefox:chrome);profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-google-preview-browser-'));
 const meta=path.join(profile,'assets.json');
 const compiled=spawnSync(esbuild,[path.join(repo,'cfg_kanban/public/cfg_google_preview.bundle.js'),path.join(repo,'cfg_kanban/public/cfg_google_driver.bundle.js'),'--bundle','--minify','--target=es2017','--entry-names=[name].[hash]','--outdir='+path.join(profile,'assets'),'--metafile='+meta],{encoding:'utf8'});
 if(compiled.error||compiled.status!==0)throw new Error(compiled.error?.message||compiled.stderr);
 const outputs=JSON.parse(await fs.readFile(meta,'utf8')).outputs;
 const entry=Object.keys(outputs).find(file=>outputs[file].entryPoint?.endsWith('cfg_google_preview.bundle.js'));
 const driverEntry=Object.keys(outputs).find(file=>outputs[file].entryPoint?.endsWith('cfg_google_driver.bundle.js'));
 if(!driverEntry)throw new Error('Missing hashed Google driver bundle');
 driverURL='/assets/cfg_kanban/dist/js/'+path.basename(driverEntry);bundles.set(driverURL,await fs.readFile(driverEntry));
 if(!entry||path.basename(outputs[entry].entryPoint)!=='cfg_google_preview.bundle.js')throw new Error('Unexpected native bundle key');
 bundle=await fs.readFile(entry);bundleURL='/assets/cfg_kanban/dist/js/'+path.basename(entry);bundles.set(bundleURL,bundle);
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 const port=server.address().port;
 if(mode==='firefox'){
  if(process.env.CFG_GOOGLE_PREVIEW_SCREENSHOT)throw new Error('Screenshots are supported by the Chrome runner only.');
  await fs.writeFile(path.join(profile,'user.js'),'user_pref("app.update.auto",false);\nuser_pref("browser.shell.checkDefaultBrowser",false);\nuser_pref("datareporting.policy.dataSubmissionEnabled",false);\n');
  browser=spawn(firefox,['--headless','--no-remote','--profile',profile,`http://127.0.0.1:${port}/cfg_kanban/tests/fixtures/google_preview_browser.html`]);
  let stderr='';browser.stderr.on('data',data=>stderr=(stderr+data).slice(-4000));browser.on('error',error=>finishFirefox({error:String(error)}));browser.on('exit',()=>{if(!shutdown)finishFirefox({error:'Firefox exited before fixture completion',stderr});});
  const result=await firefoxResult;if(result.error)throw new Error(result.error+'\n'+(result.stack||result.stderr||''));
  console.log(JSON.stringify({browser:mode,...result},null,2));
 }else{
 browser=spawn(chrome,['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu',
  '--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
 let endpoint='',stderr='';browser.stderr.on('data',data=>{stderr+=data;const m=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m)endpoint=m[1];});
 for(let i=0;i<100&&!endpoint;i++)await sleep(100);
 if(!endpoint)throw new Error('Isolated Chrome did not start: '+stderr.slice(-1000));
 const httpEndpoint=endpoint.replace(/^ws:/,'http:').replace(/\/devtools\/browser\/.*/,'');
 const tabs=await(await fetch(httpEndpoint+'/json/list')).json();
 socket=new WebSocket(tabs[0].webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let counter=0;const pending=new Map();
 socket.onmessage=e=>{const v=JSON.parse(e.data);if(v.id&&pending.has(v.id)){const {resolve,reject}=pending.get(v.id);pending.delete(v.id);v.error?reject(v.error):resolve(v.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++counter;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:900,height:1100,deviceScaleFactor:1,mobile:false});
 await call('Page.navigate',{url:`http://127.0.0.1:${port}/cfg_kanban/tests/fixtures/google_preview_browser.html`});
 for(let i=0;i<100;i++){const v=await call('Runtime.evaluate',{expression:'typeof window.runGooglePreviewTests === "function" && typeof window.cfg_google_route_preview?.mount === "function" && typeof window.cfg_google_road_preview?.render === "function" && typeof window.cfg_google_driver_route?.createRouteMap === "function"'});if(v.result?.value===true)break;await sleep(100);}
 const result=await call('Runtime.evaluate',{expression:'window.runGooglePreviewTests()',awaitPromise:true,returnByValue:true,timeout:45000});
 if(result.exceptionDetails)throw new Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);
 console.log(JSON.stringify(result.result.value,null,2));
 if(process.env.CFG_GOOGLE_PREVIEW_SCREENSHOT){const shot=await call('Page.captureScreenshot',{format:'png'});await fs.writeFile(process.env.CFG_GOOGLE_PREVIEW_SCREENSHOT,Buffer.from(shot.data,'base64'));}
 }
}catch(error){console.error(error);process.exitCode=1;}finally{await cleanup();}
