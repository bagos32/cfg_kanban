/* Synthetic fixture only. No ERPNext site or production credentials. */
window.runNetworkDisplayTests = async function () {
    const tests=[];
    function assert(value,message){if(!value)throw new Error(message);}
    const wait=async test=>{for(let i=0;i<100;i++){if(test())return;await new Promise(r=>setTimeout(r,40));}throw new Error('Timed out waiting for display');};
    async function control(values){await fetch('/fixture-control',{method:'POST',body:JSON.stringify(values)});}
    let now=1000;
    let reloads=0,schedules=0;
    const app=new CFGNetworkDisplay.Display({now:()=>now,reload:()=>reloads++});
    app.schedule=()=>{schedules++;};
    app.poll();await wait(()=>document.querySelector('.pair-code'));
    assert(document.querySelector('.pair-code').textContent==='483921','six-digit pending code');
    assert(!document.querySelector('.job'),'pending browser has no business data');tests.push('unauthorized browser shows pairing only');
    assert(!document.cookie.includes('fixture_pending'),'pending cookie is HttpOnly');
    await control({approved:true});app.poll();await wait(()=>!app.busy);app.poll();await wait(()=>document.querySelector('.job'));
    assert(document.getElementById('display-state').textContent==='Live','approved state');
    assert(document.querySelector('.job').textContent.includes('Rice'),'production rows rendered');
    assert(!document.cookie.includes('fixture_device'),'device cookie is HttpOnly');
    assert(!localStorage.length&&!sessionStorage.length,'no business data in permanent browser storage');tests.push('approved browser loads production through one URL');
    assert(getComputedStyle(document.querySelector('.station-grid')).display==='grid','native compiled CSS loaded');
    assert(/cfg_network_display\.bundle\.[A-Z0-9]+\.css/.test(document.querySelector('link[rel=stylesheet]').href),'hashed native stylesheet is used');
    assert(!document.querySelector('main button,main input,main a'),'no operational controls');
    assert(!document.querySelector('script.injected'),'business text did not inject HTML');tests.push('read-only escaped rendering');
    const pages=CFGNetworkDisplay.chunks({...app.data,stations:[{workstation:'PACK',total_queued:10,rows:Array(10).fill(app.data.stations[0].rows[0])}]},1920,1080);
    assert(pages.pages.length===2,'automatic pagination holds all 10 queue rows');
    assert(CFGNetworkDisplay.chunks(app.data,1080,1920).columns===1,'portrait support');
    const before=document.getElementById('display-updated').textContent;now+=16000;app.tick();
    assert(app.page===1,'automatic page rotation');tests.push('queue pagination and rotation');
    await control({good:6});app.poll();await wait(()=>!app.busy);
    assert(document.querySelector('.job').textContent.includes('Good 6'),'updated quantity');tests.push('live production refresh');
    await control({offline:true});app.poll();await wait(()=>!app.busy);
    assert(document.getElementById('display-state').textContent.includes('Stale'),'network errors never label cached data Live');
    now+=91000;app.tick();assert(!document.querySelector('.job'),'stale data cleared');tests.push('offline maximum stale lifetime clears business data');
    await control({offline:false});app.poll();await wait(()=>!app.busy);
    assert(document.querySelector('.job'),'reconnect restores fresh data');tests.push('automatic connection recovery');
    await control({state:'Revoked'});app.poll();await wait(()=>!app.busy);
    assert(!document.querySelector('.job')&&document.querySelector('main').textContent.includes('Revoked'),'revocation clears immediately');tests.push('revocation clears at next authorization check');
    await control({state:'Active'});app.poll();await wait(()=>!app.busy);
    assert(document.querySelector('.job'),'authorized data restored in synthetic fixture');
    const scheduledBefore=schedules;
    await control({csrf:true});app.poll();await wait(()=>!app.busy);
    assert(document.getElementById('display-state').textContent==='Reload Required','CSRF rejection has a useful state');
    assert(!document.querySelector('.job'),'CSRF rejection clears confidential data');
    assert(schedules===scheduledBefore,'invalid CSRF request is not retried automatically');
    let unexpected=0;const original=app.transport;app.transport=()=>unexpected++;app.poll();app.begin();
    assert(unexpected===0,'blocked page cannot continue polling or pairing with stale token');app.transport=original;
    const reloadButton=document.querySelector('main button');assert(reloadButton.textContent==='Reload display page','reload action is available');
    reloadButton.click();assert(reloads===1,'reload obtains a fresh page rather than bypassing CSRF');
    tests.push('native CSRF rejection clears data and offers page reload without retry loop');
    // Model the new page after reload, keeping only its HttpOnly device cookie.
    await control({csrf:false});const fresh=new CFGNetworkDisplay.Display({now:()=>now});fresh.schedule=()=>{};
    fresh.poll();await wait(()=>document.querySelector('.job'));
    window.fixtureDisplay=fresh;
    return {passed:tests.length,tests};
};
