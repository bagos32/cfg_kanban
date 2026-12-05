// Two isolated local pages: real storage events and controllers; no ERPNext site.
// Uses an existing Playwright/Chrome installation. Installs/upgrades nothing.
import {createRequire} from 'node:module';
import {createServer} from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const require=createRequire(import.meta.url),{chromium}=require(process.env.CFG_PLAYWRIGHT_PACKAGE||'playwright');
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const assets=new Map(await Promise.all(['operator_session','driver_route','trip_handover'].map(async name=>['/'+name+'.js',await fs.readFile(path.join(repo,'cfg_kanban/public/js',name+'.js'),'utf8')])));
const html='<!doctype html><meta charset="utf-8"><title>Offline login test</title><p id="status"></p>'+[...assets.keys()].map(src=>`<script src="${src}"></script>`).join('');
const server=createServer((req,res)=>{res.setHeader('Cache-Control','no-store');res.setHeader('Content-Type',assets.has(req.url)?'application/javascript':'text/html');res.end(assets.get(req.url)||html);});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const origin='http://127.0.0.1:'+server.address().port;
let browser;
try{
 browser=await chromium.launch({executablePath:process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--disable-background-networking']});
 const context=await browser.newContext(),workspace=await context.newPage(),driver=await context.newPage(),errors=[];
 for(const page of [workspace,driver]){page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());}
 await workspace.goto(origin+'/app/cfg-kanban');
 await workspace.evaluate(async()=>{
  const key='cfg_kanban_operator_session';localStorage.setItem(key,'SYNTHETIC-TEST-TOKEN');window.failure=false;window.healthActive=true;window.calls=[];
  window.handover=cfg_trip_handover.controller({storage:localStorage,user:'test@example.invalid',render(){},rpc:async(method,args)=>{
   calls.push(method);
   if(method.endsWith('operator_session_health'))return {kind:'cfg_operator_session_health',version:1,active:healthActive,code:healthActive?'ACTIVE':'PROFILE_INACTIVE'};
   if(failure)throw {exc_type:'ValidationError',message:'Operator session is not active; scan your operator QR again'};
   return {operator:{employee:'TEST-EMP'},trips:[],plans:[],returns:[]};
  }});await handover.showPage('TEST-TRIP');
 });
 await driver.goto(origin+'/app/kanban-driver-route');
 await driver.evaluate(async()=>{
  window.events=[];window.route=cfg_driver_route.controller({storage:localStorage,render:s=>document.querySelector('#status').textContent=s.operator?.employee||s.error||'Signed out',call:async method=>method.endsWith('get_driver_trips')?{operator:{employee:'TEST-EMP'},trips:[]}:{trip:{name:'TEST-TRIP'},stops:[]}});
  window.addEventListener('storage',event=>{if(event.key==='cfg_kanban_operator_session'){events.push({path:new URL(event.url).pathname,present:Boolean(event.newValue)});route.refresh('TEST-TRIP',false);}});
  await route.show('TEST-TRIP');
 });
 await workspace.evaluate(async()=>{failure=true;for(let n=0;n<4;n++)await handover.refresh();});
 await driver.evaluate(()=>route.refresh('TEST-TRIP',false));
 const retained=await driver.evaluate(()=>({signedIn:route.state.operator?.employee==='TEST-EMP',hasToken:Boolean(localStorage.getItem('cfg_kanban_operator_session')),stale:route.state.stale,events}));
 if(!retained.signedIn||!retained.hasToken||retained.events.length)throw new Error('Valid login was lost: '+JSON.stringify(retained));
 await workspace.evaluate(async()=>{healthActive=false;await handover.refresh();});
 await driver.waitForFunction(()=>route.state.token===null&&events.length===1);
 const revoked=await driver.evaluate(()=>({tokenMissing:!localStorage.getItem('cfg_kanban_operator_session'),employeeMissing:!route.state.operator,reason:route.state.error,events}));
 if(!revoked.tokenMissing||!revoked.employeeMissing||!revoked.reason.includes('deactivated')||revoked.events[0].path!=='/app/cfg-kanban')throw new Error('Expiry did not propagate safely: '+JSON.stringify(revoked));
 await driver.evaluate(async()=>{localStorage.setItem('cfg_kanban_operator_session','SECOND-SYNTHETIC');await route.refresh('TEST-TRIP');route.changeOperator();});
 const explicit=await driver.evaluate(()=>({tokenMissing:!localStorage.getItem('cfg_kanban_operator_session'),reasonCleared:!cfg_operator_session.endMessage(localStorage)}));
 if(!explicit.tokenMissing||!explicit.reasonCleared||errors.length)throw new Error(JSON.stringify({explicit,errors}));
 const methods=await workspace.evaluate(()=>calls);
 if(methods.some(method=>!method.endsWith('get_trip_handover')&&!method.endsWith('operator_session_health')))throw new Error('Unexpected non-read operation');
 console.log(JSON.stringify({browser:'Chrome',pages:2,activeSessionRetained:true,confirmedRevocationPropagated:true,sourcePath:'/app/cfg-kanban',explicitOperatorChangePreserved:true,requests:'local simulated reads only',errors},null,2));
}finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
