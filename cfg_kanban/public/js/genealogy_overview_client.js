/* Current-state transport. The legacy graph is requested only by investigate(). */
(function(root,factory){
 const legacy=typeof module==='object'&&module.exports?require('./genealogy_client.js'):root.cfg_genealogy_client;
 const api=factory(legacy);if(typeof module==='object'&&module.exports)module.exports=api;else root.cfg_genealogy_overview_client=api;
})(typeof window==='undefined'?globalThis:window,function(legacy){
 'use strict';
 const BASE='cfg_kanban.services.genealogy.';
 function create(options){
  const now=options.now||Date.now;
  let serial=0,data=null,context=null,key=null,loadedAt=0,last=null,polling=false,request=null;
  let contentCursor=null,contentPages=[null],contentPage=0,detailsData=null,detailsVersion=0,clearing=false;
  const identity=()=>JSON.stringify([options.user(),options.token()||null]);
  const active=(version,expected)=>serial===version&&identity()===expected&&options.active();
  const status=(state,message,panel='overview')=>options.status?.({state,message,panel});
  function clear(message='',remember=false){
   serial++;request?.abort?.();request=null;data=null;detailsData=null;loadedAt=0;
   contentCursor=null;contentPages=[null];contentPage=0;
   if(!remember)last=null;
   clearing=true;details.clear();clearing=false;options.clear(message);
  }
  function accept(value){
   if(value?.erp_user&&value.erp_user!==options.user()){
    clear('ERP login changed. Reload ERPNext.');return false;
   }
   return true;
  }
  function permissionError(error){
   const value=error?.responseJSON||error||{};
   return [401,403].includes(error?.status)||['PermissionError','AuthenticationError','SessionExpired'].includes(value.exc_type)||
    /operator session|operator QR|active Employee|terminal login|different browser|profile is inactive/i.test(String(value.exception||error?.message||''));
  }
  function fail(error,panel='overview'){
   if(panel==='overview'||permissionError(error)||!data||now()-loadedAt>=60000){clear('',true);status('error','Read failed. Refresh or scan again to recheck access.');}
   else status('error',panel==='details'?'Full Evidence failed. Current overview remains fresh. Retry Full Evidence.':
    panel==='print'?'Print failed. Current overview remains fresh. Retry Print.':'Reference could not be opened. Current overview remains fresh.',panel);
   options.error(error,{panel,retained:!!data});
  }
  const details=legacy.create({...options,
   clear(message){detailsData=null;if(clearing)return;options.details?.(null);if(message)status('expired',message,'details');},
   context(value){if(value.sections)options.context?.(value);},
   data(value){
    if(!active(detailsVersion,key)||!data)return;
    if(value.scope_stamp!==data.scope_stamp){clear('Genealogy authorization changed. Refresh the identity.',true);return;}
    detailsData=value;options.details?.(value);status('ready','Explicit Full Evidence loaded. This is the existing bounded investigation.','details');
   },error(error){if(active(detailsVersion,key))fail(error,'details');}
  });
  async function start(){
   const version=serial,expected=identity();key=expected;
   try{
    const value=await options.call(BASE+'get_genealogy_access_context',{operator_session_token:options.token()||null});
    if(!active(version,expected)||!accept(value))return null;
    context=value;options.context?.(value);return value;
   }catch(error){if(active(version,expected))fail(error);return null;}
  }
  async function scan(scanValue,rootName=null,nextCursor=null,keep=false){
   const saved=keep?{pages:contentPages,index:contentPage}:null;
   const lookup={scanValue:scanValue||null,rootName:rootName||null};
   clear();last=lookup;key=identity();
   if(saved){contentPages=saved.pages;contentPage=saved.index;}
   const version=serial,expected=key;
   status('loading','Loading current contents and five recent activities. Scanner remains ready.');
   try{
    const args={operator_session_token:options.token()||null};
    if(rootName)args.handling_unit=rootName;else args.scan_value=scanValue;
    if(nextCursor)args.content_cursor=nextCursor;
    request=options.call(BASE+'get_handling_unit_overview',args);
    const value=await request;
    if(!active(version,expected)||!accept(value))return null;
    request=null;data=value;context=value;contentCursor=nextCursor;loadedAt=now();
    options.context?.(value);options.data(value);
    status('ready','Current facts loaded. Full history has not been requested.');return value;
   }catch(error){if(active(version,expected)){request=null;fail(error);}return null;}
  }
  function refresh(){
   if(!last)return Promise.resolve(null);
   const saved={...last};return scan(saved.scanValue,saved.rootName);
  }
  async function pageContents(direction){
   if(!data?.focus)return null;
   let index=contentPage+(direction==='previous'?-1:1);
   if(index<0)return null;
   let cursor;
   if(direction==='previous')cursor=contentPages[index];
   else{
    cursor=data.current_contents?.next_cursor;if(!cursor)return null;
    contentPages=contentPages.slice(0,contentPage+1);contentPages.push(cursor);
    if(contentPages.length>5){contentPages.shift();index--;}
   }
   const root=data.focus.name;contentPage=index;
   return scan(null,root,cursor,true);
  }
  async function investigate(cursor=null){
   if(!data?.focus)return null;
   detailsVersion=serial;status('loading','Loading explicit Full Evidence. Current overview remains visible.','details');
   return details.scan(cursor?null:data.focus.name,cursor,data.focus.name);
  }
  function overview(){
   details.clear();detailsData=null;options.details?.(null);status(data?'ready':'expired',
    data?'Current overview selected.':'Refresh or scan an identity for current facts.');
  }
  async function print(full=false){
   if(full&&detailsData)return details.print();
   if(!data?.focus)return null;
   const version=serial,expected=identity(),root=data.focus.name,stamp=data.scope_stamp;
   const popup=options.openPrint();
   if(!popup){options.error(new Error('Allow the genealogy print window.'));return null;}
   try{
    const result=await options.call(BASE+'get_handling_unit_overview_print',{
     handling_unit:root,content_cursor:contentCursor,operator_session_token:options.token()||null});
    if(!active(version,expected)||!accept(result)){popup.close();return null;}
    if(result.scope_stamp!==stamp){popup.close();clear('Genealogy authorization changed. Refresh before printing.',true);return null;}
    popup.document.open();popup.document.write(result.html);popup.document.close();popup.focus();popup.print();return result;
   }catch(error){popup.close();if(active(version,expected))fail(error,'print');return null;}
  }
  async function reference(value,full=false){
   if(full&&detailsData)return details.reference(value);
   if(!data?.focus||!value?.can_open)return null;
   const version=serial,expected=identity(),stamp=data.scope_stamp;
   try{
    const result=await options.call(BASE+'open_genealogy_overview_reference',{
     handling_unit:data.focus.name,content_cursor:contentCursor,reference_doctype:value.doctype,
     reference_name:value.name,operator_session_token:options.token()||null});
    if(!active(version,expected)||!accept(result))return null;
    if(result.scope_stamp!==stamp){clear('Genealogy authorization changed. Refresh before opening a reference.',true);return null;}
    options.openReference(result);return result;
   }catch(error){if(active(version,expected))fail(error,'reference');return null;}
  }
  async function check(){
   if(!options.active()){if(data)clear();return;}
   if(key&&key!==identity()){clear('Operator or ERP login changed. Identify the current operator.');context=null;key=identity();return start();}
   if(data&&now()-loadedAt>=60000){clear('Displayed facts expired. Refresh to recheck authorization and live contents.',true);
    status('expired','Displayed facts expired. Your operator credential has not been removed. Refresh or scan again.');return;}
   if(!data||polling)return;
   polling=true;const version=serial,expected=identity(),stamp=data.scope_stamp;
   try{
    const result=await options.call(BASE+'get_genealogy_access_context',{
     handling_unit:data.focus?.name,operator_session_token:options.token()||null});
    if(active(version,expected)&&accept(result)&&(!result.authenticated||result.scope_stamp!==stamp)){
     clear('Genealogy authorization changed. Refresh or identify the operator.',true);
     status('expired','Authorization changed. Protected facts were cleared. Refresh to recheck access.');
    }
   }catch(error){if(active(version,expected)){clear('',true);status('error','Authorization check interrupted. Refresh to recheck access.');options.error(error,{panel:'authorization',retained:false});}}
   finally{polling=false;}
  }
  return {start,scan,refresh,pageContents,investigate,overview,print,reference,check,clear,
   get data(){return data;},get context(){return context;},get details(){return detailsData;},
   get canPreviousContents(){return contentPage>0;},get canRefresh(){return !!last;}};
 }
 return {create};
});
