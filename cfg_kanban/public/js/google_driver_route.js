/* Approved versioned road geometry. This viewer never solves a route or changes delivery. */
(function(root,factory){const api=factory(root);if(typeof module==='object'&&module.exports)module.exports=api;root.cfg_google_driver_route=api;})(typeof window==='undefined'?globalThis:window,function(root){
 'use strict';
 const tr=v=>typeof __==='function'?__(v):v;
 const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
 async function download(meta,fetcher=root.fetch.bind(root)){
  const url=new URL(meta.url);
  if(url.protocol!=='https:'||!/(^|\.)s3[.-][a-z0-9-]+\.amazonaws\.com$/.test(url.hostname)||!Number.isInteger(meta.uncompressed_size)||meta.uncompressed_size<1||meta.uncompressed_size>524288)throw new Error('Invalid private snapshot');
  const response=await fetcher(url.href,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer'});
  if(!response.ok||!response.body)throw new Error('Snapshot unavailable');
  const reader=response.body.getReader(),chunks=[];let size=0;
  try{while(true){const part=await reader.read();if(part.done)break;size+=part.value.length;if(size>524288)throw new Error('Snapshot too large');chunks.push(part.value);}}
  catch(error){await reader.cancel();throw error;}
  const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
  const hash=Array.from(new Uint8Array(await root.crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
  if(hash!==meta.sha256||size!==meta.uncompressed_size)throw new Error('Snapshot integrity failed');
  const saved=JSON.parse(new TextDecoder().decode(bytes));
  if(saved.schema!==1||saved.trip!==meta.trip||saved.company!==meta.company||saved.request!==meta.request||saved.content?.road?.mode!==meta.mode||!Array.isArray(saved.original))throw new Error('Snapshot identity failed');
  if(!Array.isArray(saved.content.road.legs)||saved.content.road.legs.length<2||saved.content.road.legs.length>51)throw new Error('Invalid road legs');
  for(const leg of saved.content.road.legs)root.cfg_google_road_preview.decode(leg.polyline);
  return saved;
 }
 function summary(saved,detail){
  const road=saved.content.road, labels=new Map(saved.original.map(row=>[row.stop_key,row.site_name||row.customer]));
  labels.set('DEPOT_START',tr('Depot departure'));labels.set('DEPOT_END',tr('Depot return'));
  const km=n=>(Number(n)/1000).toFixed(2), minutes=n=>(Number(n)/60).toFixed(1);
  return `<p>${tr('Approved planning estimate')}: ${km(road.summary.distance_meters)} km · ${minutes(road.summary.drive_seconds)} ${tr('driving min')} · ${minutes(road.summary.total_seconds)} ${tr('total min')}. ${tr('This saved plan is not a live traffic recalculation or certified truck navigation.')}</p>
   <div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${tr('Approved journey leg')}</th><th>km</th><th>${tr('Drive min')}</th><th>${tr('Status')}</th></tr></thead><tbody>${road.legs.map((leg,i)=>{
    const stop=detail?.stops.find(row=>row.stop_key===leg.to_label);
    return `<tr><td><button type="button" class="btn btn-default btn-sm" data-google-leg="${i}">${i+1}. ${esc(labels.get(leg.from_label))} → ${esc(labels.get(leg.to_label))}</button></td><td>${km(leg.distance_meters)}</td><td>${minutes(leg.drive_seconds)}</td><td>${esc(stop?.state||'—')}</td></tr>`;
   }).join('')}</tbody></table></div>`;
 }
 function createRouteMap(options){
  const doc=options.document||root.document, f=options.frappe;
  const user=f.session?.user;
  let node=null,view=null,saved=null,meta=null,latest=null,owner=null,trip=null,application=null,epoch=0,busy=false,checkTimer=null,expiryTimer=null,checking=false;
  const identity=()=>options.identity();
  const valid=()=>latest?.active&&!latest.stale&&!doc.hidden&&owner&&owner===identity()&&f.session?.user===user;
  const rpc=args=>(options.rpc?options.rpc(args):f.call({method:'cfg_kanban.services.google_route_application.driver_road_view',args}).then(r=>r.message));
  function detach(){node?.remove();}
  function stopContent(){epoch++;root.clearTimeout(checkTimer);root.clearTimeout(expiryTimer);view?.destroy();view=null;saved=null;meta=null;busy=false;checking=false;}
  function clear(){stopContent();detach();node=null;latest=null;owner=null;trip=null;application=null;doc.removeEventListener?.('visibilitychange',hidden);root.removeEventListener?.('beforeprint',hidden);}
  function message(text){if(node)node.querySelector('[data-google-message]').textContent=tr(text);}
  function draw(){
   if(!node)return;
   node.querySelector('[data-google-summary]').innerHTML=saved?summary(saved,latest.detail):'';
   node.querySelector('[data-google-open]').disabled=busy||!valid();
   for(const button of node.querySelectorAll('[data-google-focus]'))button.disabled=!view||!valid();
   const notice=(url,label)=>/^https:\/\/[^\s<>"']+$/.test(url||'')?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${tr(label)}</a>`:'';
   node.querySelector('[data-google-notices]').innerHTML=meta?[notice(meta.terms_url,'Application Terms'),notice(meta.privacy_url,'Privacy Policy')].filter(Boolean).join(' · '):'';
   if(view)view.progress(latest.detail);
  }
  function makeNode(){
   node=doc.createElement('section');node.className='cfg-driver-map cfg-google-provider-result';
   node.innerHTML=`<h4>${tr('Approved Google Road Route')}</h4><p>${tr('Google Maps')} · ${tr('Office-approved road paths; opening this map makes no optimization request.')}</p>
    <button type="button" class="btn btn-primary" data-google-open>${tr('Open Approved Road Map')}</button>
    <button type="button" class="btn btn-default" data-google-focus="all">${tr('Whole Route')}</button>
    <button type="button" class="btn btn-default" data-google-focus="next">${tr('Current / Next Leg')}</button>
    <button type="button" class="btn btn-default" data-google-focus="selected">${tr('Selected Customer Leg')}</button>
    <div data-google-canvas></div><p data-google-message role="status"></p><div data-google-summary></div>
    <p data-google-notices></p><p>${tr('Green customer pins are completed, blue are current/next, amber need action, red require review; grey lorry GPS is last known.')}</p>`;
   node.addEventListener('click',event=>{
    if(!valid())return;
    if(event.target.closest?.('[data-google-open]')){open();return;}
    const leg=event.target.closest?.('[data-google-leg]');if(leg&&view){view.focus(Number(leg.getAttribute('data-google-leg')));return;}
    const action=event.target.closest?.('[data-google-focus]')?.getAttribute('data-google-focus');
    if(action==='all')view?.focus();else if(action==='selected')fitSelected();else if(action==='next')view?.focusStop(latest.detail.current_stop_key||latest.detail.next_stop_key);
   });
   doc.addEventListener?.('visibilitychange',hidden);root.addEventListener?.('beforeprint',hidden);
  }
  function hidden(){if(doc.hidden||view){stopContent();if(node){node.querySelector('[data-google-canvas]').replaceChildren();message('Road display cleared. Reopen it to recheck access and snapshot expiry.');draw();}}}
  async function access(){
   const result=await rpc({trip_name:trip,operator_session_token:latest.token});
   if(result.trip!==trip||result.company!==latest.detail.trip.company||result.application!==application)throw new Error('Road authority changed');
   return result;
  }
  function schedule(){checkTimer=root.setTimeout(recheck,30000);}
  async function recheck(){
   if(!valid()){stopContent();draw();return;}if(checking)return;checking=true;const ticket=epoch;
   try{const next=await access();if(!valid()||ticket!==epoch)return;
    if(next.artifact!==meta.artifact||next.sha256!==meta.sha256)throw new Error('Road snapshot changed');schedule();
   }catch(_){if(ticket===epoch){stopContent();message('Approved road access changed or expired. Delivery controls remain available; ask the office to review the route.');draw();}}
   finally{if(ticket===epoch)checking=false;}
  }
  async function open(){
   if(!valid()||busy)return;stopContent();const ticket=epoch;busy=true;draw();message('Opening approved road snapshot…');
   try{
    const reference=await access();if(!valid()||ticket!==epoch)return;
    const received=Date.now(),content=await download(reference,options.fetch||root.fetch.bind(root));
    if(!valid()||ticket!==epoch)return;
    const maps=await (options.loadMaps||root.cfg_google_road_preview.loadMaps)(reference.browser_key);
    if(!valid()||ticket!==epoch)return;
    saved=content;meta=reference;
    const element=doc.createElement('div');element.style.cssText='width:100%;height:420px;min-height:300px';node.querySelector('[data-google-canvas]').replaceChildren(element);
    view=root.cfg_google_road_preview.createMap(element,maps,saved.content.road,{original:saved.original});
    view.progress(latest.detail);view.focusStop(latest.detail.current_stop_key||latest.detail.next_stop_key);
    message('Showing the approved saved path. Google Maps destination navigation can choose another path.');
    expiryTimer=root.setTimeout(()=>{stopContent();message('Road view expired. Reopen the approved snapshot; no new optimization request is needed.');draw();},Math.max(0,Math.min(300,Number(reference.display_seconds)||0)*1000-(Date.now()-received)));schedule();
   }catch(_){if(ticket===epoch){stopContent();message('Could not open the approved road route. Check assignment, review settings, expiry and S3 access with the office. Delivery controls remain available.');}}
   finally{if(ticket===epoch){busy=false;draw();}else draw();}
  }
  function update(state,slot){
   const key=identity();
   if(!slot||!state.detail||!state.active||!key){clear();return;}
   if(owner!==key||trip!==state.detail.trip.name||application!==state.detail.trip.google_route_application){clear();owner=key;trip=state.detail.trip.name;application=state.detail.trip.google_route_application;}
   latest=state;if(!node)makeNode();slot.appendChild(node);
   if(saved && JSON.stringify(saved.content.proposed.map(row=>row.stop_key))!==JSON.stringify(state.detail.stops.map(row=>row.stop_key))){stopContent();message('Customer order changed. Ask the office to review the stored road route.');}
   if(state.stale||doc.hidden){stopContent();node.querySelector('[data-google-canvas]').replaceChildren();message('Refresh the route before viewing approved road data.');}
   draw();
  }
  function fitSelected(){if(valid())view?.focusStop(latest.stop||latest.detail.current_stop_key||latest.detail.next_stop_key);}
  return {update,detach,clear,fitSelected,open,recheck};
 }
 return {createRouteMap,download,summary};
});
