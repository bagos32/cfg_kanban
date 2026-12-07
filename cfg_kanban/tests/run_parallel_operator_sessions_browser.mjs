// Ten isolated browser contexts + real operator_auth functions over synthetic DB.
// No Frappe site, actual ERP cookie, stock posting or external network is used.
import {spawn}from'node:child_process';
import {createServer}from'node:http';
import {createInterface}from'node:readline';
import fs from'node:fs/promises';
import os from'node:os';
import path from'node:path';
import crypto from'node:crypto';
import {fileURLToPath}from'node:url';
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const python=process.env.CFG_SESSION_TEST_PYTHON;if(!python)throw Error('Set CFG_SESSION_TEST_PYTHON to the existing test Python interpreter');
const helper=spawn(python,['-u','-B','-m','cfg_kanban.tests.test_operator_terminal_isolation','--rpc-fixture'],{cwd:repo,stdio:['pipe','pipe','pipe']});
const queue=[];let helperError='';helper.stderr.on('data',chunk=>helperError+=chunk);
createInterface({input:helper.stdout}).on('line',line=>{const next=queue.shift();try{next?.resolve(JSON.parse(line));}catch(error){next?.reject(error);}});
helper.on('exit',code=>{while(queue.length)queue.shift().reject(new Error('Test helper exited '+code+' '+helperError));});
const rpc=request=>new Promise((resolve,reject)=>{queue.push({resolve,reject});helper.stdin.write(JSON.stringify(request)+'\n');});
const checks=[];const check=(value,label)=>{if(!value)throw Error(label);checks.push(label);};
const guard=await fs.readFile(path.join(repo,'cfg_kanban/public/js/operator_session.js'),'utf8');
const html=`<!doctype html><meta charset="utf-8"><title>Tablet isolation fixture</title><p id="identity">Signed out</p><script src="/operator_session.js"></script><script>
const key='cfg_kanban_operator_session';
async function api(operation,values={}){const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation,...values})});const v=await r.json();if(!v.ok)throw new Error(v.message);return v.result;}
async function status(){const token=localStorage.getItem(key);if(!token){document.querySelector('#identity').textContent='Signed out';return null;}try{const value=await api('status',{token});document.querySelector('#identity').textContent=value.employee;return value.employee;}catch(error){const verdict=await cfg_operator_session.confirmInvalid({token,error,call:()=>api('health',{token})});if(verdict){localStorage.removeItem(key);document.querySelector('#identity').textContent=verdict.code;}throw error;}}
async function login(badge,station=''){const result=await api('login',{badge,station});localStorage.setItem(key,result.session_token);return status();}
async function work(){return api('work',{token:localStorage.getItem(key)});}
async function logout(){await api('logout',{token:localStorage.getItem(key)});localStorage.removeItem(key);return status();}
window.addEventListener('storage',event=>{if(event.key===key)status().catch(()=>{});});window.fixtureReady=true;
</script>`;
let base,browser,socket,profile,sequence=0;const waiting=new Map();
const server=createServer(async(req,res)=>{try{
 if(req.url==='/operator_session.js'){res.writeHead(200,{'Content-Type':'application/javascript','Cache-Control':'no-store'});res.end(guard);return;}
 if(req.url==='/api'){
  let body='';for await(const chunk of req)body+=chunk;const request=JSON.parse(body),scope=(req.headers.cookie||'').match(/(?:^|;\s*)fixture_erp_sid=([^;]+)/)?.[1];
  if(!scope)throw Error('Missing test ERP login');
  const value=await rpc({...request,browser:scope});res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(value));return;
 }
 const headers={'Content-Type':'text/html','Cache-Control':'no-store'};if(!(req.headers.cookie||'').includes('fixture_erp_sid='))headers['Set-Cookie']='fixture_erp_sid='+crypto.randomUUID()+'; HttpOnly; SameSite=Strict; Path=/';res.writeHead(200,headers);res.end(html);
}catch(error){res.writeHead(500,{'Content-Type':'application/json'});res.end(JSON.stringify({ok:false,message:error.message}));}});
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
try{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));base='http://127.0.0.1:'+server.address().port;profile=await fs.mkdtemp(path.join(os.tmpdir(),'cfg-parallel-terminals-'));
 browser=spawn(process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank']);
 let stderr='',endpoint;browser.stderr.on('data',chunk=>{stderr+=chunk;endpoint=stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/)?.[1];});
 for(let n=0;n<100&&!endpoint;n++)await pause(100);if(!endpoint)throw Error(stderr);
 socket=new WebSocket(endpoint);await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 socket.onmessage=event=>{const value=JSON.parse(event.data);if(value.id&&waiting.has(value.id)){const next=waiting.get(value.id);waiting.delete(value.id);value.error?next.reject(new Error(JSON.stringify(value.error))):next.resolve(value.result);}};
 const cdp=(method,params={},sessionId)=>new Promise((resolve,reject)=>{const id=++sequence;waiting.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}));});
 const evaluate=async(tab,expression)=>{const result=await cdp('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true},tab.session);if(result.exceptionDetails)throw Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);return result.result?.value;};
 async function tab(context){const target=await cdp('Target.createTarget',{url:'about:blank',browserContextId:context}),session=await cdp('Target.attachToTarget',{targetId:target.targetId,flatten:true});const item={context,session:session.sessionId};await cdp('Page.enable',{},item.session);await cdp('Page.navigate',{url:base+'/app/kanban-tasks'},item.session);for(let n=0;n<100;n++){if(await evaluate(item,'Boolean(window.fixtureReady)'))return item;await pause(30);}throw Error('Test page did not load');}
 const tabs=[];for(let i=0;i<10;i++){const ctx=await cdp('Target.createBrowserContext');tabs.push(await tab(ctx.browserContextId));}
 const identities=await Promise.all(tabs.map((t,i)=>evaluate(t,`login(${i})`)));check(identities.every((value,i)=>value==='EMP-'+i),'Ten independent browser logins retain ten Employee identities under one ERP account');check((await rpc({operation:'count'})).result.active===10,'All ten server sessions remain active after concurrent browser sign-ins');
 await rpc({operation:'advance',seconds:120});const work=await Promise.all(tabs.map(t=>evaluate(t,'work()')));check(work.every((value,i)=>value.employee==='EMP-'+i),'Two minutes of simulated parallel operation preserve all ten identities');
 await evaluate(tabs[0],"login(9,'Packing')");check((await rpc({operation:'count'})).result.active===10,'Changing operator on tablet one leaves nine other active sessions intact');
 check((await Promise.all(tabs.slice(1).map(t=>evaluate(t,'status()')))).every((value,i)=>value==='EMP-'+(i+1)),'Other tablets keep their original operators after the switch');
 const copied=await evaluate(tabs[0],"localStorage.getItem('cfg_kanban_operator_session')");const foreign=await evaluate(tabs[1],`api('health',{token:${JSON.stringify(copied)}})`);check(foreign.code==='WRONG_BROWSER'&&foreign.active===false,'A token from one tablet is denied in another browser even with the same ERP account');
 const sameBrowserTab=await tab(tabs[0].context);await evaluate(sameBrowserTab,"login(3,'Packing')");
 for(let n=0;n<40&&await evaluate(tabs[0],"document.querySelector('#identity').textContent")!=='EMP-3';n++)await pause(25);
 check(await evaluate(tabs[0],"document.querySelector('#identity').textContent")==='EMP-3','Tabs of one browser intentionally share their operator and reflect a local switch');
 await evaluate(tabs[0],'logout()');check((await rpc({operation:'count'})).result.active===9,'Explicit local logout ends only that browser terminal');
 check((await Promise.all(tabs.slice(1).map(t=>evaluate(t,'status()')))).every((value,i)=>value==='EMP-'+(i+1)),'Other tablets stay signed in after local logout');
 console.log(JSON.stringify({passed:checks.length,checks,browser_contexts:10,native_frappe:'Not connected',physical_tablets:'Not tested',transactions:'Synthetic operator sessions only'},null,2));
}finally{socket?.close();browser?.kill('SIGTERM');helper.kill('SIGTERM');server.close();}
