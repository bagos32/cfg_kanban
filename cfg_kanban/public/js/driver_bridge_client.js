/* Driver-page-local facade. Native frappe.call and other ERP pages are unchanged. */
(function(root){
 'use strict';
 const prefix='cfg_kanban.api.driver_bridge.';
 const operations={"cfg_kanban.services.driver_routes.get_driver_trip":"read","cfg_kanban.services.driver_route_actions.driver_action_context":"read","cfg_kanban.services.driver_route_actions.perform_driver_action":"action","cfg_kanban.services.driver_route_actions.reconcile_driver_action":"reconcile","cfg_kanban.services.driver_route_actions.preview_driver_collection":"read","cfg_kanban.services.driver_route_actions.preview_driver_quantities":"read","cfg_kanban.services.loose_tags.preview_open_quantities":"read","cfg_kanban.services.loose_tags.scan_loose_tag":"write","cfg_kanban.services.mobile_printing.get_mobile_print_context":"read","cfg_kanban.services.mobile_printing.get_mobile_print_job":"read","cfg_kanban.services.mobile_printing.get_driver_invoice_requirements":"read","cfg_kanban.services.delivery_note_printing.driver_signature_view_url":"read","cfg_kanban.services.google_route_application.driver_road_view":"read","cfg_kanban.services.journey_monitoring.journey_context":"read","cfg_kanban.services.journey_monitoring.request_eta":"write","cfg_kanban.services.journey_monitoring.record_stop_time":"write","cfg_kanban.services.trip_gps.driver_context":"read","cfg_kanban.services.trip_gps.source_status":"device-read","cfg_kanban.services.trip_gps.publish_position":"device-write","cfg_kanban.services.trip_gps.pause_source":"device-write","cfg_kanban.services.trip_gps.stop_source":"device-write","cfg_kanban.api.media.list_delivery_proof_media":"read","cfg_kanban.api.media.create_delivery_proof_view_url":"read","cfg_kanban.api.media.get_delivery_proof_camera_stamp":"read","cfg_kanban.api.media.create_delivery_proof_upload_url":"write","cfg_kanban.api.media.confirm_delivery_proof_upload":"write","cfg_kanban.api.media.archive_delivery_proof_media":"write"};
 let sequence=0;
 function facade(native,options={}){
  const f=Object.create(native),wait=options.wait||((ms)=>new Promise(resolve=>setTimeout(resolve,ms)));
  const token=options.token||(()=>root.localStorage.getItem('cfg_kanban_operator_session'));
  const active=options.active||(()=>native.get_route()?.[0]==='kanban-driver-route'&&!root.document.hidden);
  const erpUser=()=>native.session?.user||native.boot?.user?.name||'';
  let generation=0;
  const pendingReads=new Map(),coalescible=new Set([
   'cfg_kanban.services.driver_routes.get_driver_trip',
   'cfg_kanban.services.driver_route_actions.driver_action_context',
   'cfg_kanban.services.mobile_printing.get_mobile_print_context',
   'cfg_kanban.services.trip_gps.driver_context',
   'cfg_kanban.services.journey_monitoring.journey_context']);
  async function execute(input){
   const original=token(),openedUser=erpUser(),callback=input.callback,args=input.args||{};
   const kind=operations[input.method];
   const progressId=++sequence,started=Date.now();
   const report=(state,done=false)=>{if(!kind)return;try{options.onProgress?.({id:progressId,method:input.method,state,done,elapsed_ms:Date.now()-started});}catch(_){} };
   report('Checking permissions');
   try{
   const requestToken=input.method.endsWith('.perform_driver_action')?args.event_token:args.request_token||args.idempotency_key||(kind==='device-write'?JSON.stringify([args.trip_name,args.lease_id,args.sequence_no,args.position_data]):null);
   const nonce=()=>root.crypto?.randomUUID?.()||`driver-read-${Date.now()}-${++sequence}-${native.utils.get_random(24)}`;
   const response=await native.call(kind?{method:prefix+'dispatch',type:'POST',args:{method:input.method,arguments:args,operator_session_token:args.operator_session_token||original,request_token:requestToken&&String(requestToken).length<=200?String(requestToken):nonce()}}:{...input,callback:undefined});
   const finish=value=>{if(typeof callback==='function')callback(value);return value;};
   let job=response?.message;
   const valid=()=>active()&&token()===original&&erpUser()===openedUser;
   if(!job?._cfg_driver_bridge){
    if(kind&&!kind.startsWith('device-')&&!valid())throw Object.assign(new Error('Driver operator or page changed.'),{exc_type:'DriverActionConflict'});
    return finish(response);
   }
   for(let n=0;n<120;n++){
    if(!valid())throw Object.assign(new Error('Driver view changed; reopen the same recorded action to review its outcome.'),{exc_type:'DriverActionConflict'});
    if(job.state==='Completed'&&Object.prototype.hasOwnProperty.call(job,'value'))return finish({...response,message:job.value});
    if(job.expired)throw Object.assign(new Error(job.message),{exc_type:'DriverActionConflict'});
    if(['Denied','Failed','Needs Reconciliation'].includes(job.state))throw Object.assign(new Error(`${job.message} (${job.job_name})`),{exc_type:job.state==='Needs Reconciliation'?'DriverActionConflict':'DriverBridgeRejected'});
    report(job.state==='Running'?'Processing':'Waiting for worker');
    await wait(n<5?250:1000);
    if(!valid())continue;
    const next=await native.call({method:prefix+'result',type:'POST',args:{job_name:job.job_name,
     operator_session_token:args.operator_session_token||original,lease_id:args.lease_id||null,publish_token:args.publish_token||null}});
    if(!valid())throw Object.assign(new Error('Driver operator or page changed.'),{exc_type:'DriverActionConflict'});
    job=next.message;
   }
   throw Object.assign(new Error('Driver execution is still pending. Keep the original request and use Retry or Reconcile; do not create another.'),{exc_type:'DriverActionConflict'});
   }finally{report('',true);}
  }
  f.call=function(input){
   const kind=operations[input.method],writing=kind&&!['read','device-read'].includes(kind);
   if(writing)generation++;
   const key=coalescible.has(input.method)?JSON.stringify([generation,erpUser(),token(),input.method,input.args||{}]):null;
   let work=key&&pendingReads.get(key);
   if(!work){
    const request={...input,callback:undefined};
    work=execute(request).finally(()=>{if(key&&pendingReads.get(key)===work)pendingReads.delete(key);if(writing)generation++;});
    if(key)pendingReads.set(key,work);
   }
   return work.then(response=>{
    const result=key?(typeof structuredClone==='function'?structuredClone(response):JSON.parse(JSON.stringify(response))):response;
    if(typeof input.callback==='function')input.callback(result);return result;
   });
  };
  return f;
 }
 const api={facade};if(typeof module!=='undefined'&&module.exports)module.exports=api;root.cfg_driver_bridge_client=api;
})(typeof window==='undefined'?globalThis:window);
