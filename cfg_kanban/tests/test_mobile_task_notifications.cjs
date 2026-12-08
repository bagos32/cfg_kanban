const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const ui=require('../public/js/mobile_task_notifications.js');
const PUB=Buffer.concat([Buffer.from([4]),Buffer.alloc(64,1)]).toString('base64url');
function fixture(){
 const calls=[],events=[];let current=null;const server={allowed:true,enabled:false,public_key:PUB,key_id:'key'};
 const win={isSecureContext:true,PushManager:function(){},Notification:{permission:'default',requestPermission(){events.push('permission');return Promise.resolve('granted');}},navigator:{serviceWorker:{ready:Promise.resolve({pushManager:{getSubscription:async()=>current,subscribe:async args=>{events.push('subscribe');assert.equal(args.userVisibleOnly,true);current={options:{applicationServerKey:args.applicationServerKey},toJSON:()=>({endpoint:'https://fcm.googleapis.com/opaque',keys:{auth:'opaque',p256dh:'opaque'}}),unsubscribe:async()=>{events.push('unsubscribe');current=null;return true;}};return current;}}})}}};
 const rpc=async(method,args)=>{events.push(method.split('.').at(-1));calls.push({method,args});if(method.endsWith('.preferences'))return server;return{enabled:method.endsWith('.enable')};};
 return {ui:ui.create({rpc,win}),win,calls,events,server,setSub:value=>{current=value;}};
}
test('permission requires explicit employee action and is requested before asynchronous work',async()=>{
 const f=fixture();await f.ui.load();assert(!f.events.includes('permission'));
 const result=f.ui.enable();assert.deepEqual(f.events,['preferences','permission']);await result;
 assert.deepEqual(f.events,['preferences','permission','subscribe','enable']);assert.equal(f.calls.at(-1).args.subscription.endpoint,'https://fcm.googleapis.com/opaque');
});
test('denied browser permission or a paused employee/device does not subscribe or affect tasks',async()=>{
 const f=fixture();await f.ui.load();f.win.Notification.permission='denied';await assert.rejects(f.ui.enable(),/My Tasks still works/);assert.equal(f.calls.length,1);
 f.server.allowed=false;f.server.reason='Paused by administrator';await f.ui.load();await assert.rejects(f.ui.enable(),/Paused/);assert(!f.events.includes('subscribe'));
});
test('unsupported browser keeps normal work available with Home Screen guidance',async()=>{
 const f=fixture();await f.ui.load();delete f.win.PushManager;
 assert(!ui.supported(f.win));await assert.rejects(f.ui.enable(),/Home Screen/);assert.equal(f.calls.length,1);
});
test('server pause happens before browser unsubscribe and duplicate setup is guarded',async()=>{
 const f=fixture();await f.ui.load();const first=f.ui.enable();await assert.rejects(f.ui.enable(),/already running/);await first;
 f.events.length=0;await f.ui.disable();assert.deepEqual(f.events,['disable','unsubscribe']);
});
test('key rotation drops the old subscription and never grants a business permission',async()=>{
 const f=fixture();await f.ui.load();f.setSub({options:{applicationServerKey:Uint8Array.from([1,2])},unsubscribe:async()=>{f.events.push('unsubscribe');}});
 await f.ui.enable();assert.deepEqual(f.events,['preferences','permission','disable','unsubscribe','subscribe','enable']);
});
test('a notification cannot auto-open over a draft, recording or in-flight request',()=>{
 assert(!ui.blocked({}));for(const key of ['pending','working','dirty','recording','submitting'])assert(ui.blocked({[key]:true}),key);
 for(const id of ['TASK-A','https://evil.invalid','a'.repeat(31),'b'.repeat(33)])assert(!ui.validNotice(id));assert(ui.validNotice('a'.repeat(32)));
});
function worker(){
 const handlers={},shown=[],opened=[],posted=[];let focused=0,clients=[];
 const context={URL,encodeURIComponent,fetch:()=>{throw Error('Notification must not fetch task data');},self:{location:{origin:'https://cfg.test'},addEventListener:(name,fn)=>{handlers[name]=fn;},registration:{showNotification:async(title,options)=>{shown.push({title,options});}},clients:{claim:()=>{},matchAll:async()=>clients,openWindow:async url=>{opened.push(url);}},skipWaiting:()=>{}}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../public/js/mobile_network_worker.js'),'utf8'),context);
 return {handlers,shown,opened,posted,focus:()=>focused,setClients:value=>{clients=value;},client:{url:'https://cfg.test/kanban-mobile?existing=1',focus:async()=>{focused++;},postMessage:value=>posted.push(value)}};
}
test('service worker renders a fixed generic alert, and duplicate sends share one tag',async()=>{
 const w=worker();let work;const id='c'.repeat(32);
 for(let n=0;n<2;n++){w.handlers.push({data:{json:()=>({version:1,kind:'cfg_task_assignment',notice_id:id,task:'SECRET',title:'malicious',url:'https://evil.invalid'})},waitUntil:p=>{work=p;}});await work;}
 assert.equal(w.shown.length,2);assert.equal(w.shown[0].title,'CFG Kanban task update');assert.equal(w.shown[0].options.tag,w.shown[1].options.tag);
 assert(!JSON.stringify(w.shown).includes('SECRET'));assert(!JSON.stringify(w.shown).includes('evil'));assert.deepEqual(Object.keys(w.shown[0].options.data),['notice_id']);
 w.handlers.push({data:{json:()=>({notice_id:'TASK-ID'})},waitUntil:()=>assert.fail('invalid event')});assert.equal(w.shown.length,2);
});
test('click focuses existing app and posts an opaque pointer without navigation or task action',async()=>{
 const w=worker();w.setClients([w.client]);let work,closed=false;w.handlers.notificationclick({notification:{data:{notice_id:'d'.repeat(32)},close:()=>{closed=true;}},waitUntil:p=>{work=p;}});await work;
 assert(closed);assert.equal(w.focus(),1);assert.equal(w.opened.length,0);assert.equal(w.posted[0].kind,'cfg_task_notice');assert.equal(w.posted[0].notice_id,'d'.repeat(32));
});
test('a closed app can only open its same-origin mobile path with a validated opaque ID',async()=>{
 const w=worker();let work;w.handlers.notificationclick({notification:{data:{notice_id:'e'.repeat(32),url:'https://evil.invalid'},close:()=>{}},waitUntil:p=>{work=p;}});await work;
 assert.deepEqual(w.opened,['https://cfg.test/kanban-mobile?notice='+'e'.repeat(32)]);
});
