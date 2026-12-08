/* Explicit opt-in Web Push. Subscription credentials stay encrypted on the server. */
(function(root){
 'use strict';
 const API='cfg_kanban.services.mobile_notifications.';
 const validNotice=value=>typeof value==='string'&&/^[a-f0-9]{32}$/.test(value);
 const decode=value=>Uint8Array.from(atob(value.replaceAll('-','+').replaceAll('_','/')+'='.repeat((4-value.length%4)%4)),c=>c.charCodeAt(0));
 function supported(win){return Boolean(win.isSecureContext&&win.Notification&&win.PushManager&&win.navigator?.serviceWorker);}
 function blocked(work){return Boolean(work.pending||work.working||work.dirty||work.recording||work.submitting);}
 function create({rpc,win=root}){
  let prefs=null,busy=false;
  async function ready(){
   let timer;
   try{return await Promise.race([win.navigator.serviceWorker.ready,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Mobile notification worker did not become ready. Reload the app and check browser settings; My Tasks still works.')),12000);})]);}
   finally{clearTimeout(timer);}
  }
  async function enable(){
   if(busy)throw Error('Notification setup is already running');
   if(!prefs?.allowed)throw Error(prefs?.reason||'Load task notification settings first');
   if(!supported(win))throw Error('Use a supported HTTPS browser. On iPhone, install on the Home Screen and pair inside that app first.');
   // Called directly from a tap: requestPermission must precede any await/network.
   const permission=win.Notification.permission==='default'?win.Notification.requestPermission():Promise.resolve(win.Notification.permission);
   busy=true;
   try{
    if(await permission!=='granted')throw Error('Notifications are blocked or dismissed. My Tasks still works. Enable notifications in browser/device settings when ready.');
    const registration=await ready();
    let sub=await registration.pushManager.getSubscription();
    const key=decode(prefs.public_key);
    if(sub){const old=sub.options?.applicationServerKey;
     if(!old||String(new Uint8Array(old))!==String(key)){
      await rpc(API+'disable');await sub.unsubscribe();sub=null;
     }
    }
    sub=sub||await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
    await rpc(API+'enable',{subscription:sub.toJSON()});
    prefs={...prefs,enabled:true,key_changed:false,state:'Enabled'};return prefs;
   }finally{busy=false;}
  }
  async function disable(){
   if(busy)throw Error('Notification setup is already running');busy=true;
   try{
    await rpc(API+'disable');prefs={...prefs,enabled:false,state:'Disabled'};
    // Server stop is authoritative even if browser unsubscription fails.
    if(supported(win))try{const r=await ready();const sub=await r.pushManager.getSubscription();if(sub)await sub.unsubscribe();}catch(_){}
    return prefs;
   }finally{busy=false;}
  }
  async function load(){prefs=await rpc(API+'preferences');return prefs;}
  function render(host){
   const box=win.document.createElement('section');box.className='cfg-mobile-notifications';
   const title=win.document.createElement('h3');title.textContent='Task notifications';box.append(title);
   const line=win.document.createElement('p');line.setAttribute('role','status');line.textContent='Checking this device’s notification settings…';box.append(line);host.append(box);
   function draw(){
    for(const b of box.querySelectorAll('button'))b.remove();
    line.textContent=prefs.reason||(!supported(win)?'On iPhone use the installed Home Screen app (iOS/iPadOS 16.4+), and pair inside it. On Android use a supported browser over HTTPS.':prefs.enabled&&win.Notification.permission!=='granted'?'Browser notifications are blocked. My Tasks still works; check this browser/device’s notification settings.':prefs.key_changed?'Server signing key changed. Enable task alerts again.':prefs.enabled?'Task alerts enabled for this paired device. Lock-screen messages contain no task details.':'Task alerts are off for this device. Enable only on your own phone.');
    function button(label,work){const b=win.document.createElement('button');b.type='button';b.textContent=label;b.onclick=()=>{for(const x of box.querySelectorAll('button'))x.disabled=true;const action=work();Promise.resolve(action).then(draw).catch(e=>{draw();line.textContent=e.message||'Notification setup failed. My Tasks still works.';});};box.append(b);}
    if(prefs.allowed&&supported(win))button(prefs.enabled&&!prefs.key_changed?'Refresh browser permission / subscription':'Enable task alerts',enable);
    if(prefs.enabled)button('Disable task alerts on this device',disable);
    button('Check notification settings',async()=>{await load();});
    const note=win.document.createElement('small');note.textContent='New assignments and reassignments only. Delivery depends on the browser/OS and network; check My Tasks for current work. Signing out pauses future alerts.';
    box.querySelector('small')?.remove();box.append(note);
   }
   load().then(()=>{if(box.isConnected)draw();}).catch(e=>{line.textContent=e.message||'Notification settings unavailable. My Tasks still works.';});
   return box;
  }
  return {load,enable,disable,render};
 }
 const api={create,supported,validNotice,blocked};if(typeof module!=='undefined')module.exports=api;root.cfg_mobile_task_notifications=api;
})(typeof window!=='undefined'?window:globalThis);
