/* Own decision envelope only; Google order, geometry, estimates and signed URLs never enter storage. */
(function(root,factory){const api=factory(root);if(typeof module==='object'&&module.exports)module.exports=api;root.cfg_google_route_apply=api;})(typeof window==='undefined'?globalThis:window,function(root){
 'use strict';
 const tr=v=>typeof __==='function'?__(v):v;
 const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
 function render(state){
  const c=state.context;if(!c)return state.error?`<p role="alert" class="alert alert-warning">${esc(state.error)}</p>`:'';
  if(c.recorded)return `<div class="alert alert-success">${tr('Google proposal applied')}: ${esc(c.recorded.application)} · ${esc(c.recorded.applied_by)} · ${esc(c.recorded.applied_on)}<br>${tr('Trip order and LIFO were saved together. Return to Delivery Trip to review them.')}</div>`;
  return `<section class="border rounded p-3"><h4>${tr('Review / Apply Google Proposal')}</h4><p>${esc(c.trip)} · ${esc(c.mode)} · ${esc(c.artifact)}</p><p>${tr('Apply updates this unused Draft Trip’s customer sequence and LIFO. It creates no Dispatch Plan or stock document. Confirm that the displayed saved road snapshot and staffing are the intended plan.')}</p>
   <label>${tr('Decision reason')}<textarea maxlength="500" data-google-apply-reason class="form-control"${state.pending||state.busy?' disabled':''}>${esc(state.reason)}</textarea></label>
   ${c.assisted_crew_required?`<p><label><input type="checkbox" data-google-apply-crew ${state.crew?'checked':''}${state.pending||state.busy?' disabled':''}> ${tr('The assisted staffing for this Trip is arranged')}</label></p>`:''}
   ${state.error?`<p role="alert" class="alert alert-warning">${esc(state.error)}</p>`:''}
   <button type="button" class="btn btn-primary" data-google-apply-submit${state.busy?' disabled':''}>${tr(state.pending?'Check / Retry Original Apply':'Apply Reviewed Google Proposal')}</button>
   ${state.pending?`<p>${tr('The original decision is retained until its outcome is confirmed. Retry uses the same identity.')}</p>`:''}</section>`;
 }
 function mount(options){
  const owner=root.frappe.session.user,storage=options.storage||root.sessionStorage;
  const state={context:null,reason:'',crew:false,pending:null,busy:false,error:''};let destroyed=false,element=null,epoch=0;
  const valid=()=>!destroyed&&owner===root.frappe.session.user&&options.valid();
  const key=artifact=>'cfg-google-apply:'+owner+':'+options.trip+':'+artifact;
  const rpc=(method,args)=>root.frappe.call({method:'cfg_kanban.services.google_route_application.'+method,args}).then(r=>r.message);
  function draw(){if(destroyed)return;if(!element){element=root.document.createElement('div');element.className='cfg-google-apply-panel';element.addEventListener('click',event=>{if(event.target.closest?.('[data-google-apply-submit]'))submit();});}element.innerHTML=render(state);options.host()?.appendChild(element);}
  function detach(){element?.remove();}
  async function open(artifact){
   if(!valid()||state.busy||state.pending&&state.pending.artifact_name!==artifact)return;
   state.busy=true;state.error='';const ticket=++epoch;draw();
   try{
    const c=await rpc('get_apply_context',{artifact_name:artifact});if(!valid()||ticket!==epoch)return;
    state.context=c;
    let saved;try{saved=JSON.parse(storage.getItem(key(artifact))||'null');}catch(_){}
    if(c.recorded){storage.removeItem(key(artifact));state.pending=null;}
    else if(saved?.artifact_name===artifact&&saved?.event_token&&saved?.expected_modified){state.pending=saved;state.reason=saved.reason;state.crew=Boolean(saved.assisted_crew_confirmed);}
    else {state.pending=null;state.reason='';state.crew=false;}
   }catch(_){if(valid()&&ticket===epoch){state.context=null;state.error=tr('Apply is unavailable. Review the server message and the Company operational review settings. No Trip or stock was changed.');}}
   finally{if(ticket===epoch){state.busy=false;draw();}}
  }
  async function submit(){
   const c=state.context;if(!valid()||state.busy||!c?.ready)return;
   if(!state.pending){
    state.reason=element.querySelector('[data-google-apply-reason]').value.trim();state.crew=Boolean(element.querySelector('[data-google-apply-crew]')?.checked);
    if(!state.reason||state.reason.length>500||c.assisted_crew_required&&!state.crew){state.error=tr('Enter a decision reason and confirm required assisted staffing.');draw();return;}
    state.busy=true;draw();
    const confirmed=await new Promise(resolve=>root.frappe.confirm(tr('Apply this reviewed Google proposal to the Draft Trip and rebuild LIFO?'),()=>resolve(true),()=>resolve(false)));
    state.busy=false;if(!confirmed||!valid()){draw();return;}
    const args={artifact_name:c.artifact,expected_modified:c.expected_modified,reason:state.reason,assisted_crew_confirmed:Number(state.crew),event_token:root.crypto.randomUUID().replaceAll('-','')};
    try{storage.setItem(key(c.artifact),JSON.stringify(args));}catch(_){state.error=tr('Decision recovery storage is unavailable. Allow session storage before applying.');draw();return;}
    state.pending=args;
   }
   state.busy=true;state.error='';draw();const ticket=++epoch;
   try{
    const result=await rpc('apply_proposal',state.pending);if(!valid()||ticket!==epoch)return;
    storage.removeItem(key(c.artifact));state.pending=null;state.context={recorded:result};options.applied?.(result);
   }catch(error){if(valid()&&ticket===epoch){
    const rejected=['ValidationError','PermissionError','DoesNotExistError'].includes(error?.exc_type||error?.responseJSON?.exc_type);
    if(rejected){storage.removeItem(key(c.artifact));state.pending=null;state.error=tr('The server rejected this Apply. No decision was saved. Review its message, reload the Trip and reopen this review.');state.context=null;}
    else state.error=tr('Apply outcome is unconfirmed. Check / Retry Original Apply before changing this decision.');
   }}finally{if(ticket===epoch){state.busy=false;draw();}}
  }
  function destroy(){destroyed=true;epoch++;detach();element=null;state.context=null;state.pending=null;}
  return {open,submit,draw,detach,destroy,state};
 }
 return {mount,render};
});
