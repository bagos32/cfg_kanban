/* Confirm automatic sign-out independently of document/bridge permissions. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.cfg_operator_session=api;})(typeof window==='undefined'?globalThis:window,function(){
 'use strict';
 const KIND='cfg_operator_session_health',END='cfg_kanban_operator_session_end_v1';
 const reasons={MISSING:'No operator login was supplied.',INACTIVE:'The operator session was ended.',SWITCHED:'This terminal signed in as another operator.',EXPIRED:'The operator session expired due to inactivity.',WRONG_TERMINAL:'The operator session belongs to another ERPNext login.',WRONG_BROWSER:'The operator session belongs to another browser. Identify the operator on this tablet.',PROFILE_INACTIVE:'The Kanban operator profile was deactivated.',DEVELOPMENT_DISABLED:'The development operator bypass was disabled.'};
 const sources=new Set(['Driver Route','Logistics','Service Tasks','Production','Trip Handover','Follow-on Trip','Customer Return QC']);
 const pending=new Map();
 function candidate(error){const body=error?.responseJSON||error||{},text=[error?.message,body.message,body.exception,body.exc,body._server_messages].filter(Boolean).join(' ');return /operator session (?:expired|is not active|belongs to a different (?:terminal login|browser))|scan your operator QR (?:before using Kanban|again)|(?:this kanban )?operator profile is inactive|an authenticated kanban terminal user is required|ERP user is not authorized as a Kanban terminal/i.test(text);}
 async function confirmInvalid({token,error,call,current=()=>true}){
  if(!token||!candidate(error)||!current())return null;
  let request=pending.get(token);
  if(!request){
   request=Promise.resolve().then(()=>call('cfg_kanban.api.operator.operator_session_health',{operator_session_token:token})).catch(()=>null);
   pending.set(token,request);
  }
  let reply;try{reply=await request;}finally{if(pending.get(token)===request)pending.delete(token);}
  if(!current()||reply?.kind!==KIND||reply.version!==1||reply.active!==false||!Object.prototype.hasOwnProperty.call(reasons,reply.code))return null;
  return {code:reply.code,message:reasons[reply.code]+' Scan your operator QR again.'};
 }
 function recordEnd(storage,result,source){if(!result||!Object.prototype.hasOwnProperty.call(reasons,result.code)||!sources.has(source))return;try{storage.setItem(END,JSON.stringify({code:result.code,source,at:Date.now()}));}catch(_){} }
 function endMessage(storage){try{const value=JSON.parse(storage.getItem(END)||'null'),age=Date.now()-value?.at;if(value&&age>=0&&age<120000&&Object.prototype.hasOwnProperty.call(reasons,value.code)&&sources.has(value.source))return reasons[value.code]+' ('+value.source+'). Scan your operator QR again.';}catch(_){}return '';}
 function clearEnd(storage){try{storage.removeItem(END);}catch(_){} }
 return {confirmInvalid,candidate,recordEnd,endMessage,clearEnd};
});
