/* Shared Trip monitoring. Paid work is explicit or separately configured; no routing mutation. */
(function(root){
 'use strict';
 const METHOD='cfg_kanban.services.journey_monitoring.', TTL=300000;
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 function controller(env){
  const state={identity:null,context:null,busy:false,error:'',pending:null},now=()=>env.now?env.now():Date.now();
  let input=null,epoch=0,fetching=false,lastRead=0,basis=null;
  function key(){return 'cfg-journey-intent:'+(env.scope?env.scope():state.identity);}
  function persist(){try{if(state.pending)env.storage?.setItem(key(),JSON.stringify(state.pending));else env.storage?.removeItem(key());}catch(_){}}
  function valid(id=state.identity){return id&&input&&env.active()&&env.identity()===id;}
  function paint(){env.render?.(state);}
  function clear(){epoch++;input=null;state.identity=null;state.context=null;state.pending=null;state.busy=false;state.error='';fetching=false;lastRead=0;basis=null;paint();}
  function context(value){
   const id=env.identity();
   if(!value||!id||!env.active()){clear();return;}
   input=value;
   if(state.identity!==id){clear();input=value;state.identity=id;try{const p=JSON.parse(env.storage?.getItem(key())||'null');if(p&&/^[A-Za-z0-9_-]{16,80}$/.test(p.token))state.pending=p;}catch(_){} }
   if(basis!==value.basis){epoch++;basis=value.basis;state.context=null;lastRead=0;fetching=false;state.busy=false;}
   if(state.context?.eta&&state.context.eta.expires_ms<=now())state.context.eta=null;
   paint();if(!fetching&&now()-lastRead>=10000)refresh();
  }
  async function refresh(){
   if(!valid()||fetching)return;const id=state.identity,ticket=epoch;fetching=true;
   try{const value=await env.rpc(METHOD+'journey_context',{trip_name:input.trip,operator_session_token:input.token});
    if(!valid(id)||ticket!==epoch)return;
    state.context=value;state.error='';lastRead=now();
    const pending=state.pending,receipt=pending?.receipt;
    if(receipt){const row=value.requests?.find(r=>r.name===(receipt.shared_request||receipt.name));
     if(row&&!['Queued','Running'].includes(row.status)){state.pending=null;persist();}}
    if(value.eta&&(value.eta.expires_ms<=now()||value.eta.expires_ms>now()+TTL+10000))value.eta=null;
   }catch(e){if(valid(id)&&ticket===epoch){state.context=null;state.error=env.error(e);}}
   finally{if(ticket===epoch){fetching=false;paint();}}
  }
  async function request(automatic=false){
   if(!valid()||state.busy||!state.context?.eta_ready)return;
   const id=state.identity,ticket=epoch;
   if(!state.pending){state.pending={token:env.nonce()};persist();}
   const token=state.pending.token;state.busy=true;state.error='';paint();
   try{const row=await env.rpc(METHOD+'request_eta',{trip_name:input.trip,operator_session_token:input.token,request_token:token,automatic:automatic?1:0});
    if(!valid(id)||ticket!==epoch)return;
    state.pending.receipt=row;persist();await refresh();
   }catch(e){if(valid(id)&&ticket===epoch)state.error=env.error(e)+' Original request retained; use Retry Original ETA Request.';}
   finally{if(ticket===epoch){state.busy=false;paint();}}
  }
  async function timing(stop,action){
   if(!valid()||state.busy)return;const id=state.identity,ticket=epoch;state.busy=true;state.error='';paint();
   try{await env.rpc(METHOD+'record_stop_time',{trip_name:input.trip,operator_session_token:input.token,stop_key:stop,action});
    if(valid(id)&&ticket===epoch){await refresh();env.recorded?.();}}
   catch(e){if(valid(id)&&ticket===epoch)state.error=env.error(e);}
   finally{if(ticket===epoch){state.busy=false;paint();}}
  }
  async function tick(){
   if(!valid()){clear();return;}
   if(state.context?.eta&&state.context.eta.expires_ms<=now()){state.context.eta=null;paint();}
   await refresh();
   const c=state.context;
   if(!valid()||!c?.automatic||!c.eta_ready||state.busy||state.pending||state.error||c.eta)return;
   const rows=c.requests||[],last=rows[rows.length-1];
   if(rows.some(r=>['Queued','Running'].includes(r.status))||last?.status==='Failed')return;
   if(last&&now()-Date.parse(last.requested_at)<c.limits.journey_eta_interval*1000)return;
   return request(true);
  }
  return {state,context,clear,refresh,request,timing,tick};
 }
 function html(s,selected){
  const c=s.context;if(!c)return s.error?`<section class="frappe-card p-3"><p role="status">${esc(s.error)}</p></section>`:'';
  if(!c.enabled)return '';
  const stamp=value=>value?esc(new Date(value).toLocaleString(undefined,{timeZone:c.timezone||'Asia/Kuala_Lumpur'})):'—';
  const next=c.stops?.find(r=>r.stop_key===(selected||c.next_stop_key));
  const eta=c.eta,lookup=new Map((eta?.visits||[]).map(r=>[r.stop_key,r]));
  const button=(action,title,disabled)=>`<button type="button" class="btn btn-default" data-journey-action="${action}" ${disabled||s.busy?'disabled':''}>${title}</button>`;
  return `<section class="frappe-card p-3 cfg-journey-panel"><h4>Live Journey / Traffic ETA</h4>
   <p>Optional driver-confirmed times. Delivery, proof, stock and the approved route remain controlled by their existing workflows.</p>
   ${next?`<p><strong>${esc(next.customer)}</strong> · ${esc(next.state)}</p>${button('arrive','Arrived',!c.can_record||next.arrived_at||next.stop_key!==c.next_stop_key)} ${button('depart','Departed',!c.can_record||!next.arrived_at||next.departed_at)}`:''}
   <div class="table-responsive"><table class="table table-bordered"><thead><tr><th>Customer / status</th><th>Actual arrival</th><th>Actual departure / service</th><th>Updated service start</th><th>Receiving window</th></tr></thead><tbody>${(c.stops||[]).map(row=>{const e=lookup.get(row.stop_key);return `<tr${e?.late_alert?' class="text-danger"':''}><td>${esc(row.customer)}<br>${esc(row.state)}</td><td>${stamp(row.arrived_at)}</td><td>${stamp(row.departed_at)}${row.service_seconds!=null?` · ${(row.service_seconds/60).toFixed(1)} min`:''}</td><td>${stamp(e?.start_time)}</td><td>${e?.next_day?'Next day; confirm receiving hours. ':''}${e?(e.late_seconds==null?'Not configured':e.late_seconds>0?`${(e.late_seconds/60).toFixed(1)} min late`:'Within window'):'—'}</td></tr>`;}).join('')}</tbody></table></div>
   ${button('refresh',s.pending?'Retry Original ETA Request':'Refresh Traffic ETA',!c.eta_ready)} ${button('check','Check Saved Request / Status',false)}
   <p role="status">${esc(s.error||c.message)}</p>
   ${eta?`<p><strong>Google Maps</strong> · GPS origin: ${stamp(eta.origin_captured_ms)} · Calculated: ${stamp(eta.calculated_ms)} · Expires: ${stamp(eta.expires_ms)}<br>Remaining road distance: ${(eta.distance_meters/1000).toFixed(1)} km · Driving: ${(eta.drive_seconds/60).toFixed(1)} min · Estimated return: ${stamp(eta.return_at)}<br>${eta.traffic_unavailable?'Traffic unavailable on one or more legs. ':''}${eta.traffic_infeasible?'Traffic timing inconsistencies: office review required. ':''}Fixed stop order; newly estimated roads may differ from the approved polyline. Estimates are not truck navigation or proof of arrival.</p>`:'<p>No current traffic estimate. Opening or checking this panel makes no paid request.</p>'}
   ${c.usage?`<p>Company month: ${c.usage.requests} / ${c.limits.journey_eta_month_limit} requests · ${c.usage.units} / ${c.limits.journey_eta_unit_limit} shipment units. Trip: ${c.usage.trip_requests} / ${c.limits.journey_eta_trip_limit}. Automatic refresh: ${c.automatic?'enabled while this assigned-driver page is visible':'off'}.</p>`:''}
   <details><summary>Request status / interrupted recovery</summary>${(c.requests||[]).map(r=>`<p>${esc(r.name)} · ${esc(r.status)} · ${esc(r.outcome_code||'')}${c.can_interrupt&&['Queued','Running'].includes(r.status)?` <button type="button" class="btn btn-default" data-journey-interrupt="${esc(r.name)}">Close interrupted request</button>`:''}</p>`).join('')}</details>
   ${['terms_url','privacy_url'].map((k,i)=>/^https:\/\/[^\s<>"']+$/.test(c[k]||'')?`<a href="${esc(c[k])}" target="_blank" rel="noopener noreferrer">${i?'Privacy Policy':'Application Terms'}</a>`:'').join(' · ')}
   </section>`;
 }
 function bind(options){
  const node=options.host[0]||options.host,f=options.frappe;
  let value=null,timer=null,selected=null;
  const active=()=>options.active()&&!root.document.hidden;
  const app=controller({active,identity:options.identity,storage:root.sessionStorage,scope:options.scope,nonce:()=>root.crypto.randomUUID(),
   rpc:async(method,args)=>(await f.call({method,args})).message,error:options.error,
   recorded:options.recorded,render:s=>{node.innerHTML=html(s,selected);}});
  node.addEventListener('click',async e=>{
   const action=e.target.closest?.('[data-journey-action]')?.getAttribute('data-journey-action');
   if(action==='refresh')await app.request();else if(action==='check')await app.refresh();
   else if(action==='arrive'||action==='depart')await app.timing(selected||app.state.context?.next_stop_key,action==='arrive'?'Arrived':'Departed');
   const name=e.target.closest?.('[data-journey-interrupt]')?.getAttribute('data-journey-interrupt');
   const baseline=options.identity(),target=value?{...value}:null;
   if(name&&active())f.prompt([{fieldname:'reason',fieldtype:'Small Text',label:'Supervisor reason (may already have been billed)',reqd:1}],async data=>{
    if(!active()||!target||baseline!==options.identity())return;try{await f.call({method:METHOD+'close_interrupted_eta',args:{trip_name:target.trip,operator_session_token:target.token,eta_name:name,reason:data.reason}});await app.refresh();}catch(err){f.msgprint(options.error(err));}
   },'Close interrupted ETA request');
  });
  function clear(){if(timer)root.clearInterval(timer);timer=null;app.clear();}
  const api={context(s){
   if(!s?.active||s.stale||!s.token||!s.operator||!s.detail||!active()){value=null;clear();return;}
   selected=s.stop||s.detail.next_stop_key;
   value={trip:s.detail.trip.name,token:s.token,basis:JSON.stringify([s.detail.trip.driver_route_state,s.detail.trip.planning_revision,s.detail.stops.map(r=>[r.stop_key,r.state])])};app.context(value);
   if(!timer)timer=root.setInterval(()=>app.tick(),15000);
  },clear,controller:app};
  root.document.addEventListener('visibilitychange',()=>{if(root.document.hidden)clear();});
  root.addEventListener('beforeprint',clear);root.addEventListener('storage',()=>{if(!options.identity())clear();});
  return api;
 }
 const api={controller,html,bind};if(typeof module!=='undefined'&&module.exports)module.exports=api;root.cfg_journey_monitoring=api;
})(typeof window==='undefined'?globalThis:window);
