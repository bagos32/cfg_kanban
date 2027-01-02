/* One authorized history section/page at a time. No graph or lifetime cache. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.cfg_genealogy_history_client=api;})(typeof window==='undefined'?globalThis:window,function(){
 'use strict';const BASE='cfg_kanban.services.genealogy.';
 function create(options){
  let serial=0,data=null,query=null,request=null,loadedAt=0;
  const now=options.now||Date.now;
  const identity=()=>JSON.stringify([options.user(),options.token()||null]);
  const changed=()=>Object.assign(new Error('History authorization changed. Refresh this identity.'),{status:403});
  const current=(version,actor,root)=>version===serial&&identity()===actor&&options.active()&&options.root()===root;
  function clear(remember=false){serial++;request?.abort?.();request=null;data=null;loadedAt=0;if(!remember)query=null;options.clear?.();}
  async function open(root,values={},cursor=null,passive=false){
   const previous=query?.root===root?query:null;
   const next={root,section:values.section||previous?.section||'timeline',filters:values.filters??previous?.filters??{},
    episode:values.episode??previous?.episode??'',page_size:(values.section||previous?.section)==='container_history'?10:20,cursor};
   serial++;request?.abort?.();const version=serial,actor=identity();query=next;
   options.loading?.(passive);
   try{
    request=options.call(BASE+'get_genealogy_history',{handling_unit:root,section:next.section,filters:next.filters,
     episode:next.episode,cursor:next.cursor,page_size:next.page_size,operator_session_token:options.token()||null,passive:passive?1:0});
    const result=await request;
    if(!current(version,actor,root))return null;
    if(result?.erp_user!==options.user())throw changed();
    if(result.root!==root||result.section!==next.section)throw new Error('History identity or section does not match this request. Search again.');
    request=null;data=result;loadedAt=now();query={...next,filters:result.filters,cursor:result.page_token};
    options.data(result,{passive});return result;
   }catch(error){
    if(current(version,actor,root)){
     request=null;const stale=!data||now()-loadedAt>=60000;
     if(stale){data=null;options.clear?.({remember:true});}
     options.error(error,{passive,stale});
    }
    return null;
   }
  }
  function revalidate(){return query?open(query.root,query,query.cursor,true):Promise.resolve(null);}
  async function print(){
   if(!query||!data)return null;
   const version=serial,actor=identity(),root=query.root,stamp=data.scope_stamp,popup=options.openPrint();
   if(!popup){options.error(new Error('Allow the history print window.'));return null;}
   try{
    const result=await options.call(BASE+'get_genealogy_history_print',{handling_unit:root,section:query.section,filters:query.filters,
     episode:query.episode,cursor:query.cursor,page_size:query.page_size,operator_session_token:options.token()||null});
    if(!current(version,actor,root)){popup.close();return null;}
    if(result.erp_user!==options.user()||result.scope_stamp!==stamp)throw changed();
    popup.document.open();popup.document.write(result.html);popup.document.close();popup.focus();popup.print();return result;
   }catch(error){popup.close();if(current(version,actor,root))options.error(error,{panel:'print',stale:now()-loadedAt>=60000});return null;}
  }
  async function reference(value){
   if(!query||!data||!value?.can_open)return null;
   const version=serial,actor=identity(),root=query.root,stamp=data.scope_stamp;
   try{
    const result=await options.call(BASE+'open_genealogy_history_reference',{handling_unit:root,section:query.section,filters:query.filters,
     episode:query.episode,cursor:query.cursor,page_size:query.page_size,reference_doctype:value.doctype,reference_name:value.name,operator_session_token:options.token()||null});
    if(!current(version,actor,root))return null;
    if(result.erp_user!==options.user()||result.scope_stamp!==stamp)throw changed();
    options.openReference(result);
    return result;
   }catch(error){if(current(version,actor,root))options.error(error,{panel:'reference',stale:now()-loadedAt>=60000});return null;}
  }
  return {open,revalidate,print,reference,clear,get needsRefresh(){return !!query&&(!data||now()-loadedAt>=60000);},get data(){return data;},get query(){return query;}};
 }
 return {create};
});
