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
    await wait(()=>app.reportedLive && !app.healthBusy);
    let health=await(await fetch('/fixture-health')).json();
    assert(health.acks===1,'first screen acknowledges after render');
    assert(document.getElementById('display-state').textContent==='Live','approved state');
    assert(document.querySelector('.job').textContent.includes('Rice'),'production rows rendered');
    assert(document.getElementById('display-updated').textContent.includes('Floor TV'),'assigned display name identifies this TV');
    assert(!document.cookie.includes('fixture_device'),'device cookie is HttpOnly');
    assert(!localStorage.length&&!sessionStorage.length,'no business data in permanent browser storage');tests.push('approved browser loads production through one URL');
    assert(getComputedStyle(document.querySelector('.station-grid')).display==='grid','native compiled CSS loaded');
    assert(/cfg_network_display\.bundle\.[A-Z0-9]+\.css/.test(document.querySelector('link[rel=stylesheet]').href),'hashed native stylesheet is used');
    assert(!document.querySelector('main button,main input,main a'),'no operational controls');
    assert(!document.querySelector('script.injected'),'business text did not inject HTML');tests.push('read-only escaped rendering');
    const pages=CFGNetworkDisplay.chunks({...app.data,stations:[{workstation:'PACK',total_queued:10,rows:Array(10).fill(app.data.stations[0].rows[0])}]},1920,1080);
    assert(pages.pages.length===2,'automatic pagination holds all 10 queue rows');
    assert(CFGNetworkDisplay.chunks(app.data,1080,1920).columns===1,'portrait support');

    const production=app.data;
    const pending={name:'bundle:WO',kind:'followup',item_code:'WR1,5KG',item_name:'Washed finished output',status:'Waiting to bundle / tag',qty:75,stock_uom:'Nos',next_action:'Scan the Workstation Queue Card → Bundle / Tag Finished Output',work_order:'WO',reference:'WO',tone:'warning',reported_qty:100,received_qty:0,pending_declared_qty:25};
    app.data={...production,stations:[{workstation:'WASHING',total_queued:0,total_followups:1,rows:[pending]}]};app.render();
    assert(document.querySelector('.output-followup').textContent.includes('75 Nos'),'washing available quantity visible');
    assert(document.querySelector('.output-next').textContent.includes('Bundle / Tag'),'next action visible');
    assert(!document.querySelector('.output-followup .progress'),'follow-up is not a second production progress total');
    const many=CFGNetworkDisplay.chunks({...app.data,stations:[{workstation:'WASHING',total_queued:0,total_followups:45,rows:Array.from({length:45},(_,i)=>({...pending,name:'followup-'+i}))}]},1920,1080);
    assert(many.pages.flat().flatMap(s=>s.rows).length===45,'every follow-up reaches pagination; queue depth cannot hide it');
    assert(many.pages.flat().every(s=>s.rows.length<=2),'follow-up panels leave room for next action');
    app.data=production;app.render();tests.push('washing bundling quantity and receipt facts, distinct next action and complete follow-up pagination');

    const before=document.getElementById('display-updated').textContent;now+=16000;app.tick();
    assert(app.page===1,'automatic page rotation');tests.push('queue pagination and rotation');
    await control({good:6});app.poll();await wait(()=>!app.busy);
    assert(document.querySelector('.job').textContent.includes('Good 6'),'updated quantity');tests.push('live production refresh');
    await wait(()=>!!app.pendingAck);
    const reportsBefore=(await(await fetch('/fixture-health')).json()).reports;
    app.poll();await wait(()=>!app.busy);
    health=await(await fetch('/fixture-health')).json();
    assert(health.piggybacks>0,'steady refresh piggybacks previous screen receipt');
    assert(health.reports===reportsBefore,'steady refresh does not double TV request rate');
    tests.push('device render acknowledgement and steady piggyback');
    await control({offline:true});app.poll();await wait(()=>!app.busy);
    assert(document.getElementById('display-state').textContent.includes('Stale'),'network errors never label cached data Live');
    now+=91000;app.tick();assert(!document.querySelector('.job'),'stale data cleared');tests.push('offline maximum stale lifetime clears business data');
    await control({offline:false});app.poll();await wait(()=>!app.busy);
    assert(document.querySelector('.job'),'reconnect restores fresh data');tests.push('automatic connection recovery');
    await control({state:'Revoked'});app.poll();await wait(()=>!app.busy);
    assert(!document.querySelector('.job')&&document.querySelector('main').textContent.includes('Revoked'),'revocation clears immediately');tests.push('revocation clears at next authorization check');
    await control({state:'Active'});app.poll();await wait(()=>!app.busy);
    assert(document.querySelector('.job'),'authorized data restored in synthetic fixture');
    await control({state:'Authorization Required'});app.poll();await wait(()=>!app.busy);
    assert(!document.querySelector('.job'),'read-scope rejection clears production data');
    assert(document.querySelector('main').textContent.includes('This browser is paired'),'read-scope rejection explains office review');
    assert(!document.querySelector('main button'),'permission review does not request another pairing code');
    await control({state:'Active'});app.poll();await wait(()=>document.querySelector('.job'));
    tests.push('paired read-scope rejection requests office review instead of unnecessary re-pairing');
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
    await wait(()=>fresh.reportedLive && !fresh.healthBusy);
    const originalRender=fresh.render;fresh.render=()=>{throw new Error('synthetic rendering error');};
    fresh.poll();await wait(()=>!fresh.busy && !fresh.healthBusy);
    assert(!document.querySelector('.job'),'render failure removes business data');
    health=await(await fetch('/fixture-health')).json();assert(health.last_state==='Render Error','render failure reports static state');
    fresh.render=originalRender;fresh.poll();await wait(()=>fresh.reportedLive && !fresh.healthBusy);
    tests.push('render error is reported and recovery acknowledges a fresh snapshot');
    fresh.start();await wait(()=>!fresh.busy);
    window.dispatchEvent(new Event('pagehide'));await wait(()=>!fresh.healthBusy);
    assert(!document.querySelector('.job'),'hiding page clears production DOM');
    health=await(await fetch('/fixture-health')).json();assert(health.last_state==='Hidden','page hide reports state');
    clearInterval(fresh.interval);
    fresh.poll();await wait(()=>document.querySelector('.job'));
    tests.push('page hide clears data and reports hidden state');
    await wait(()=>fresh.reportedLive && !fresh.healthBusy);
    await control({sales:true});fresh.poll();await wait(()=>document.querySelector('.cfg-soq-row'));
    assert(fresh.data.mode==='sales_order_delivery','Sales provider selected');
    assert(!document.querySelector('.station,.job'),'sales queue has no production controls/cards');

    assert(!document.querySelector('.cfg-soq img, .cfg-soq script, .cfg-soq input, .cfg-soq button'),'read-only safe sales rendering');
    const seen=new Set();let sawMTO=false;
    const salesPages=CFGSalesDeliveryQueue.render(fresh.data,{network:true,scale:100}).pages;
    for(let i=0;i<salesPages+1;i++){
        sawMTO=sawMTO||document.querySelector('.cfg-soq').textContent.includes('In production: 7 Carton');
        if(now-fresh.received>60000){fresh.poll();await wait(()=>!fresh.busy);}
        document.querySelectorAll('.cfg-soq-row').forEach(row=>seen.add(row.dataset.line));
        now+=16000;fresh.tick();
    }
    assert(seen.size===fresh.data.rows.length,'rotation exposes every sales line');
    assert(sawMTO,'MTO in-making quantity is shown on its page');
    tests.push('Sales Order provider, MTO supply and safe read-only rendering');
    tests.push('sales page rotation retains all lines');
    await wait(()=>!fresh.healthBusy);await control({state:'Authorization Required'});fresh.poll();await wait(()=>!fresh.busy);
    assert(!document.querySelector('.cfg-soq'),'sales data clears on authorization rejection');
    await control({state:'Active'});fresh.poll();await wait(()=>document.querySelector('.cfg-soq-row'));
    tests.push('sales permission loss clears customer/order content');
    await control({sales:false});fresh.poll();await wait(()=>document.querySelector('.job'));
    await control({service:true});fresh.poll();await wait(()=>document.querySelector('.cfg-service-row'));
    assert(fresh.data.mode==='service_task_floor','Service Task provider selected');
    assert(document.querySelector('.cfg-service-floor').textContent.includes('Assigned Operator'),'assigned operator column is prominent');
    assert(document.querySelector('.cfg-service-floor').textContent.includes('Assigned Supervisor'),'supervisor absence is explicit');
    assert(!document.querySelector('.cfg-service-floor button,.cfg-service-floor a,.cfg-service-floor img,.cfg-service-floor audio'),'Service Task TV has no write controls or private media');
    const taskSeen=new Set(),taskPages=CFGDashboardList.render(fresh.data,{network:true,scale:100}).pages;
    for(let i=0;i<taskPages+1;i++){
        document.querySelectorAll('.cfg-service-row[data-line]').forEach(row=>taskSeen.add(row.getAttribute('data-line')));
        fresh.turned-=16000;fresh.tick();
    }
    assert(taskSeen.size===fresh.data.rows.length,'every Task occurrence survives TV rotation');
    tests.push('Service Task grouping, names, separate statuses and independent occurrences');
    await control({state:'Authorization Required'});fresh.poll();await wait(()=>!document.querySelector('.cfg-service-floor'));
    assert(!document.body.textContent.includes('Ahmad Name'),'Service Task permission loss clears personnel');
    tests.push('Service Task authorization loss clears all Task/person content');
    await control({state:'Active',service:false});fresh.poll();await wait(()=>document.querySelector('.job'));
    window.fixtureDisplay=fresh;
    return {passed:tests.length,tests};
};
