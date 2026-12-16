/* Synthetic cookie/server fixture only; never contacts an ERPNext site. */
window.runNetworkDisplayScopeTests=async function(){
 const tests=[],wait=async(fn,ms=6000)=>{const end=performance.now()+ms;while(performance.now()<end){if(fn())return;await new Promise(r=>setTimeout(r,40));}throw new Error('Timed out waiting for TV scope fixture');};
 const assert=(value,label)=>{if(!value)throw new Error(label);};
 const control=values=>fetch('/fixture-control',{method:'POST',body:JSON.stringify(values)});
 const app=new CFGNetworkDisplay.Display();window.scopeDisplay=app;app.schedule=()=>{};
 app.poll();await wait(()=>document.querySelector('.pair-code'));
 assert(!document.querySelector('.cfg-soq'),'unapproved TV cannot view stock');tests.push('Browser Pairing required before any stock data');
 await control({approved:true});app.poll();await wait(()=>!app.busy);app.poll();await wait(()=>app.data?.sequence);
 assert(!document.cookie.includes('fixture_device'),'HttpOnly device credential');
 assert(app.pages===5,'five pages for first profile');
 assert(!document.querySelector('main button,main a,main input,main select,main form'),'TV has no drill or write controls');
 assert(document.querySelector('.cfg-stock-floor').textContent.includes('2,400'),'combined stock value');
 assert(document.querySelector('.cfg-stock-floor').textContent.includes('Safety Stock'),'safety reference');
 tests.push('Stock Balance uses shared read-only renderer and combined quantity');
 assert(!localStorage.length&&!sessionStorage.length,'no stored business data or JS credentials');
 const history=[],began=performance.now();
 const record=()=>{if(!app.data?.sequence)return;const key=app.data.sequence.index+':'+app.page;if(history.at(-1)!==key)history.push(key);};
 const timer=setInterval(()=>{app.tick();record();},100);record();
 try{await wait(()=>history.length>=8,43000);}finally{clearInterval(timer);}
 assert(JSON.stringify(history.slice(0,8))===JSON.stringify(['0:0','0:1','0:2','0:3','0:4','1:0','1:1','0:0']),'all five pages, then all two pages, then loop');
 assert(performance.now()-began>=34900,'real five-second dwell, no page skipped by poll');
 tests.push('Real 5-second cadence completes five Stock pages then two Sales pages before looping');
 assert(app.data.sequence.index===0,'loop returns to first source');
 const elapsed=Math.round(performance.now()-began);
 await control({sequence:false});app.poll();await wait(()=>!app.busy&&app.data&&!app.data.sequence);
 await wait(()=>!app.healthBusy);await control({offline:true});app.poll();await wait(()=>!app.busy);
 assert(!document.querySelector('.cfg-stock-floor'),'transport error clears stock immediately');tests.push('Stock quantities cleared on refresh failure');
 await control({offline:false});app.poll();await wait(()=>app.data?.mode==='stock_balance');
 await wait(()=>!app.healthBusy);await control({denied:true});app.poll();await wait(()=>!app.busy);
 assert(!document.querySelector('.cfg-soq'),'authorization change clears all company data');assert(document.body.textContent.includes('office must review'),'paired credentials remain paired');
 tests.push('Permission rejection requests office review and clears data');
 await control({denied:false,age:61});app.poll();await wait(()=>!app.busy);
 assert(!document.querySelector('.cfg-stock-floor'),'old server snapshot never renders');tests.push('Server age is included in stale-data protection');
 await control({age:0});app.poll();await wait(()=>app.data?.mode==='stock_balance');
 tests.push('Fresh scope recovers using the same paired browser');
 return {passed:tests.length,tests,elapsed_ms:elapsed,history:history.slice(0,8)};
};
