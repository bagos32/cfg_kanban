/* Personal Mobile is online-only. Never cache responses or queue requests. */
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
self.addEventListener('fetch',event=>event.respondWith(fetch(event.request,{cache:'no-store'})));
// Push carries only an opaque notice pointer. No business data is fetched here.
self.addEventListener('push',event=>{
 let value;try{value=event.data?.json();}catch(_){return;}
 if(value?.version!==1||value.kind!=='cfg_task_assignment'||typeof value.notice_id!=='string'||!/^[a-f0-9]{32}$/.test(value.notice_id||''))return;
 event.waitUntil(self.registration.showNotification('CFG Kanban task update',{
  body:'Your task responsibility changed. Unlock CFG Kanban Mobile to review your current work.',
  tag:'cfg-task-'+value.notice_id,renotify:false,
  icon:'/assets/cfg_kanban/images/mobile-icon-192.png',
  data:{notice_id:value.notice_id}
 }));
});
self.addEventListener('notificationclick',event=>{
 event.notification.close();const id=event.notification.data?.notice_id;
 if(typeof id!=='string'||!/^[a-f0-9]{32}$/.test(id))return;
 event.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(list=>{
  const client=list.find(c=>{const u=new URL(c.url);return u.origin===self.location.origin&&u.pathname==='/kanban-mobile';});
  if(client)return client.focus().then(()=>client.postMessage({kind:'cfg_task_notice',notice_id:id}));
  return self.clients.openWindow(self.location.origin+'/kanban-mobile?notice='+encodeURIComponent(id));
 }));
});
