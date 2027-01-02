/* Synthetic kiosk/browser contract. No Frappe site or production connection. */
import fs from 'node:fs/promises';
import {spawn,execFileSync} from 'node:child_process';
import http from 'node:http';
import path from 'node:path';
import os from 'node:os';
import {fileURLToPath} from 'node:url';
const repo=process.env.CFG_GENEALOGY_REPO||path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const fixture=process.env.CFG_GENEALOGY_FIXTURE||await fs.mkdtemp(path.join(os.tmpdir(),'cfg-genealogy-overview-'));
execFileSync(process.env.CFG_PYTHON||'python3',['-B','-m','cfg_kanban.tests.genealogy_overview_browser_fixture',fixture],{cwd:repo});
const assets={'/history-client.js':'cfg_kanban/public/js/genealogy_history_client.js','/overview-client.js':'cfg_kanban/public/js/genealogy_overview_client.js',
 '/page.js':'cfg_kanban/cfg_kanban/page/material_genealogy/material_genealogy.js','/style.css':'cfg_kanban/public/css/kanban_operator.css'};
const server=http.createServer(async(req,res)=>{try{
 const u=new URL(req.url,'http://localhost');let file;
 if(assets[u.pathname])file=path.join(repo,assets[u.pathname]);
 else if(u.pathname==='/')file=path.join(repo,'cfg_kanban/tests/fixtures/genealogy_overview.html');
 else if(u.pathname==='/context.json')file=path.join(fixture,'context.json');
 else if(u.pathname==='/history.json')file=path.join(fixture,'history.json');
 else if(u.pathname==='/payload.json'&&['episodes','lineage','parallel_refs'].includes(u.searchParams.get('case')))file=path.join(fixture,'payload_'+u.searchParams.get('case')+'.json');
 else{res.writeHead(404).end();return;}
 res.setHeader('Cache-Control','no-store');res.setHeader('Content-Type',file.endsWith('.json')?'application/json':file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html');res.end(await fs.readFile(file));
 }catch(e){res.writeHead(500).end(String(e));}});
let browser,socket;const delay=ms=>new Promise(r=>setTimeout(r,ms));
try{
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 const profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-genealogy-g2-chrome-'));
 browser=spawn(process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--kiosk','--no-first-run','--no-default-browser-check','--disable-gpu','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
 let endpoint='',stderr='';browser.stderr.on('data',chunk=>{stderr+=chunk;endpoint=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/)?.[1]||'';});
 for(let i=0;i<100&&!endpoint;i++)await delay(100);if(!endpoint)throw Error(stderr||'Chrome did not start');
 const tabs=await(await fetch(endpoint.replace(/^ws:/,'http:').replace(/\/devtools\/browser\/.*/,'/json/list'))).json();
 socket=new WebSocket(tabs[0].webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let id=0;const pending=new Map();socket.onmessage=event=>{const value=JSON.parse(event.data);if(value.id&&pending.has(value.id)){const p=pending.get(value.id);pending.delete(value.id);value.error?p.reject(value.error):p.resolve(value.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});socket.send(JSON.stringify({id:n,method,params}));});
 const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
 const wait=async expression=>{for(let i=0;i<240;i++){if(await evaluate(expression))return;await delay(25);}throw Error('Timed out: '+expression+' '+JSON.stringify(await evaluate('({error:window.audit?.error,errors:window.audit?.errors,text:document.body.innerText.slice(0,3000)})')));};
 const assert=async(expression,message)=>{if(!await evaluate(expression))throw Error(message+' '+JSON.stringify(await evaluate('({errors:audit.errors,text:document.body.innerText.slice(0,3000)})')));};
 const scan=async(text,terminator='Enter')=>{
  await wait('document.activeElement?.classList.contains("genealogy-scan-input")');
  await call('Input.insertText',{text});const code=terminator==='Tab'?9:13;
  await call('Input.dispatchKeyEvent',{type:'keyDown',key:terminator,code:terminator,windowsVirtualKeyCode:code});
  await call('Input.dispatchKeyEvent',{type:'keyUp',key:terminator,code:terminator,windowsVirtualKeyCode:code});
  await wait('document.querySelector(".genealogy-scan-input").value===""');
 };
 await call('Page.enable');await call('Performance.enable');await call('Emulation.setDeviceMetricsOverride',{width:1280,height:800,deviceScaleFactor:1,mobile:false});
 const passed=[],measurements=[];
 for(const scenario of ['episodes','lineage','parallel_refs']){
  await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/?case='+scenario});await wait('window.audit?.ready');
  await scan('AUDIT TANK',scenario==='lineage'?'Tab':'Enter');await wait('document.querySelector(".cfg-genealogy-live-quantity")');
  await assert('document.querySelector(".cfg-genealogy-live-quantity").textContent.includes("45")','Live fill 45 visible instead of original 50 or physical zero');
  await assert('document.querySelectorAll(".cfg-genealogy-activity").length===5','Five latest activities');
  await assert('audit.calls.filter(c=>c.method.endsWith("get_handling_unit_overview")).length===1','One read per Enter/Tab');
  await assert('!audit.calls.some(c=>c.method.endsWith("get_handling_unit_genealogy"))','No graph call on scan');
  await call('HeapProfiler.collectGarbage');const heap=await call('Runtime.getHeapUsage');
  measurements.push({scenario,...await evaluate('({domElements:document.querySelectorAll("*").length,domNodes:(()=>{const w=document.createTreeWalker(document,NodeFilter.SHOW_ALL);let n=1;while(w.nextNode())n++;return n;})(),render:audit.render.at(-1),scannerFocused:document.activeElement?.classList.contains("genealogy-scan-input")})'),heap});
  passed.push(scenario+': current balance, five events, one scan, no graph');
 }
 await scan('CFG:CMD:GENEALOGY_SECTIONS');await wait('document.querySelector(".genealogy-choices").textContent.includes("Paged History")');
 await scan('CFG:SELECT:3','Tab');await wait('document.querySelector(".genealogy-choices").textContent===""');passed.push('Numbered section selection and Tab');
 await scan('CFG:CMD:SCROLL_BOTTOM');await scan('CFG:CMD:SCROLL_TOP');
 await assert('document.activeElement?.classList.contains("genealogy-scan-input")','Focus retained after scroll commands');passed.push('Scanner scrolling and focus');
 for(const [width,height] of [[1024,600],[768,1024],[1600,900]]){
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
  await scan('CFG:CMD:SCROLL_BOTTOM');
  await assert('(()=>{const r=document.querySelector(".genealogy-scan-input").getBoundingClientRect();return r.top>=0&&r.bottom<innerHeight&&r.right<=innerWidth;})()','Scanner remains visible at '+width+'x'+height);
  await scan('CFG:CMD:SCROLL_TOP');
 }
 passed.push('Sticky scanner visible at desktop/tablet landscape and portrait sizes');
 await call('Emulation.setDeviceMetricsOverride',{width:1280,height:800,deviceScaleFactor:1,mobile:false});
 await evaluate('audit.failDetails=true');await scan('CFG:CMD:GENEALOGY_DETAILS');await wait('document.querySelector(".genealogy-message").textContent.includes("Synthetic detail timeout")');
 await assert('!!document.querySelector(".cfg-genealogy-focus")','Detail timeout keeps root and retry controls');passed.push('Detail error retains authorized root and scoped retry');
 await evaluate('audit.failDetails=false');await scan('CFG:CMD:GENEALOGY_DETAILS');await wait('document.querySelector(".cfg-genealogy-history tbody")');
 await scan('CFG:CMD:GENEALOGY_OVERVIEW');await wait('!document.querySelector(".cfg-genealogy-history")');passed.push('History explicit, overview restores bounded DOM');
 await scan('CFG:CMD:GENEALOGY_PRINT');await wait('audit.prints.at(-1)?.printed');
 await assert('audit.calls.at(-1).method.endsWith("get_handling_unit_overview_print")','Bounded default print');passed.push('Overview print uses fresh bounded endpoint');
 await scan('CFG:CMD:CAMERA_CARD');await evaluate('audit.camera.on_scan({decodedText:"AUDIT TANK"});audit.camera.on_hide()');await wait('document.querySelector(".cfg-genealogy-live-quantity")');passed.push('Camera resolver adapter');
 await evaluate('audit.failOverview=true');await scan('CFG:CMD:GENEALOGY_REFRESH');await wait('document.querySelector(".genealogy-message").textContent.includes("Synthetic overview timeout")');
 await assert('document.querySelector(".genealogy-retry").hidden===false','Visible retry after initial/read error');
 await evaluate('audit.failOverview=false;document.querySelector(".genealogy-retry").click()');await wait('document.querySelector(".cfg-genealogy-live-quantity")');passed.push('Read failure retains scanner and successful retry');
 await scan('SLOW');await scan('SECOND');await wait('document.querySelector(".cfg-genealogy-focus h2")?.textContent==="SECOND"');await delay(350);
 await assert('document.querySelector(".cfg-genealogy-focus h2").textContent==="SECOND"','Late old result cannot replace current identity');passed.push('Latest scanner response wins');
 await evaluate('frappe.set_route("material-genealogy","ROUTE-SLOW")');await delay(50);await evaluate('frappe.set_route("material-genealogy","ROUTE-NEW")');
 await wait('document.querySelector(".cfg-genealogy-focus h2")?.textContent==="ROUTE-NEW"');await delay(350);
 await assert('document.querySelector(".cfg-genealogy-focus h2").textContent==="ROUTE-NEW"','New URL root wins');passed.push('Latest route root wins');
 await scan('CFG:CMD:GENEALOGY_HISTORY');await wait('document.querySelector(".cfg-genealogy-history tbody tr")');
 await assert('document.querySelectorAll(".cfg-genealogy-history tbody tr").length===20','Only twenty history rows');
 await scan('CFG:CMD:GENEALOGY_NEXT');await wait('document.querySelector(".cfg-genealogy-history .genealogy-paging").textContent.includes("2")');
 await scan('CFG:CMD:SCROLL_BOTTOM');const before=await evaluate('({top:scrollY,text:document.querySelector(".cfg-genealogy-history tbody").textContent})');
 await evaluate('audit.clockOffset=60001;(async()=>{for(const fn of audit.timers)await fn();})()');
 await wait('audit.calls.some(c=>c.method.endsWith("get_genealogy_history")&&c.args.passive===1)');await delay(100);
 await assert('!!document.querySelector(".cfg-genealogy-history tbody")','History survives the minute boundary');
 await assert('Math.abs(scrollY-'+before.top+')<5','Passive refresh preserves scroll');
 await assert('document.querySelector(".cfg-genealogy-history tbody").textContent==='+JSON.stringify(before.text),'Passive refresh preserves page two');
 passed.push('Twenty-row history; page two and scroll survive passive 60-second revalidation');
 await call('HeapProfiler.collectGarbage');measurements.push({scenario:'paged_history',...await evaluate('({domElements:document.querySelectorAll("*").length,visibleRows:document.querySelectorAll(".cfg-genealogy-history tbody tr").length,scannerFocused:document.activeElement?.classList.contains("genealogy-scan-input")})'),heap:await call('Runtime.getHeapUsage')});
 const historyPicture=await call('Page.captureScreenshot',{format:'png'});await fs.writeFile(path.join(fixture,'history.png'),Buffer.from(historyPicture.data,'base64'));

 await scan('CFG:CMD:GENEALOGY_PREVIOUS');await wait('document.querySelector(".cfg-genealogy-history .genealogy-paging").textContent.includes("1")');
 await scan('CFG:CMD:GENEALOGY_FILTERS');await scan('CFG:SELECT:1');await scan('OLD-REFERENCE');await scan('CFG:CMD:CONFIRM');
 await wait('document.querySelector(".cfg-genealogy-history tbody").textContent.includes("EXACT-OLD")');
 await assert('audit.calls.at(-1).args.filters.date_from===""','Exact reference crosses default seven-day window');
 await scan('CFG:CMD:GENEALOGY_PRINT');await wait('audit.prints.at(-1)?.printed');
 await assert('audit.calls.at(-1).method.endsWith("get_genealogy_history_print")','History print rebuilds current page');
 passed.push('Scanner-only filter/Confirm, old exact reference and bounded page print');
 await scan('CFG:CMD:GENEALOGY_CLEAR_FILTERS');await scan('CFG:CMD:GENEALOGY_ALL_DATES');
 await scan('CFG:CMD:GENEALOGY_CONTAINER');await wait('document.querySelector(".cfg-genealogy-history tbody").textContent.includes("PAST")');
 await scan('CFG:CMD:GENEALOGY_INSPECT');await wait('document.querySelector(".genealogy-choices").textContent.includes("PAST")');
 await scan('CFG:SELECT:2');await wait('document.querySelector(".cfg-genealogy-history").textContent.includes("Selected fill")');
 passed.push('Scanner-only previous fill episode inspection stays exact');
 await scan('CFG:CMD:GENEALOGY_OVERVIEW');await wait('document.querySelector(".cfg-genealogy-live-quantity")');
 await assert('!audit.calls.some(c=>c.method.endsWith("get_handling_unit_genealogy"))','Full graph never requested by current or history view');
 await evaluate('audit.revoked=true;(async()=>{for(const fn of audit.timers)await fn();})()');await wait('document.querySelector(".cfg-genealogy-result").children.length===0');
 await assert('document.querySelector(".genealogy-message").textContent.includes("Authorization changed")','Revocation has an explicit message');
 passed.push('Scope revocation still clears protected results with a reason');
 await evaluate('audit.revoked=false;audit.clockOffset=0;document.querySelector(".genealogy-retry").click()');await wait('document.querySelector(".cfg-genealogy-live-quantity")');
 await scan('CFG:CMD:CANCEL');await wait('document.querySelector(".cfg-genealogy-result").children.length===0');passed.push('Cancel clears only investigation');
 await scan('AUDIT TANK');await wait('document.querySelector(".cfg-genealogy-live-quantity")');
 await evaluate('localStorage.setItem("cfg_kanban_operator_session","AUDIT-NOT-A-CREDENTIAL");dispatchEvent(new StorageEvent("storage",{key:"cfg_kanban_operator_session"}))');
 await wait('document.querySelector(".cfg-genealogy-result").children.length===0');passed.push('Changed operator identity clears protected prior data');
 await scan('AUDIT TANK');await wait('document.querySelector(".cfg-genealogy-live-quantity")');
 await scan('CFG:CMD:LOGISTICS_PANEL');await assert('frappe.get_route()[0]==="kanban-logistics"','Back to Logistics route');
 await assert('audit.errors.length===0','No unhandled JavaScript errors');passed.push('Back to Logistics and no unhandled errors');
 await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/?case=episodes'});await wait('window.audit?.ready');await scan('AUDIT TANK');await wait('document.querySelector(".cfg-genealogy-live-quantity")');
 const picture=await call('Page.captureScreenshot',{format:'png'});await fs.writeFile(path.join(fixture,'overview.png'),Buffer.from(picture.data,'base64'));
 const output={environment:'Headless Chrome; actual Page/client/CSS with synthetic provider DTOs, native-DOM/Frappe adapters and simulated scanner keys. No production/native Bench/physical scanner.',passed,measurements};
 await fs.writeFile(path.join(fixture,'browser_results.json'),JSON.stringify(output,null,2));console.log(JSON.stringify({...output,artifacts:fixture},null,2));
}catch(e){console.error(e);process.exitCode=1;}finally{socket?.close();browser?.kill();server.close();}
