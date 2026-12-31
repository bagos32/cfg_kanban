/* Scope-safe read/print transport. No stock mutation or credential-bearing URLs. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.cfg_genealogy_client=api;})(typeof window==='undefined'?globalThis:window,function(){
 'use strict';
 const BASE='cfg_kanban.services.genealogy.';
 function create(options){
  let serial=0,data=null,context=null,loadedAt=0,key=null,polling=false,cursor=null;
  const now=options.now||Date.now;
  const identity=()=>JSON.stringify([options.user(),options.token()||null]);
  const current=(version,expected)=>version===serial&&expected===identity()&&options.active();
  function clear(message){serial++;data=null;cursor=null;loadedAt=0;options.clear(message||'');}
  function accept(value){if(value?.erp_user&&value.erp_user!==options.user()){clear('ERP login changed. Reload ERPNext.');return false;}return true;}
  async function start(){
   const expected=identity(),version=serial;
   try{const result=await options.call(BASE+'get_genealogy_access_context',{operator_session_token:options.token()||null});
    if(!current(version,expected)||!accept(result))return null;
    context=result;key=expected;options.context?.(result);return result;
   }catch(error){if(current(version,expected)){clear();options.error(error);}return null;}
  }
  async function scan(scanValue,continuation=null,rootName=null){
   clear();const version=serial,expected=identity();key=expected;
   try{const args={operator_session_token:options.token()||null};
    if(continuation){args.cursor=continuation;args.handling_unit=rootName;}else args.scan_value=scanValue;
    const result=await options.call(BASE+'get_handling_unit_genealogy',args);
    if(!current(version,expected)||!accept(result))return null;
    data=result;cursor=continuation;loadedAt=now();context=result;options.context?.(result);options.data(result);return result;
   }catch(error){if(current(version,expected)){clear();options.error(error);}return null;}
  }
  async function print(){
   if(!data?.focus)return;
   const version=serial,expected=identity(),root=data.focus.name,sourceCursor=cursor;
   const window=options.openPrint();if(!window){options.error(new Error('Allow the genealogy print window.'));return;}
   try{const result=await options.call(BASE+'get_handling_unit_genealogy_print',{
     handling_unit:root,operator_session_token:options.token()||null,cursor:sourceCursor});
    if(!current(version,expected)||!accept(result)){window.close();return;}
    if(result.scope_stamp!==data?.scope_stamp)clear('Genealogy authorization changed. Scan again.');
    window.document.open();window.document.write(result.html);window.document.close();window.focus();window.print();
   }catch(error){window.close();if(current(version,expected)){clear();options.error(error);}}
  }
  async function reference(value){
   if(!data?.focus||!value?.can_open)return;
   const version=serial,expected=identity();
   try{const result=await options.call(BASE+'open_genealogy_reference',{
     handling_unit:data.focus.name,reference_doctype:value.doctype,reference_name:value.name,
     operator_session_token:options.token()||null,cursor});
    if(current(version,expected)&&accept(result))options.openReference(result);
   }catch(error){if(current(version,expected)){clear();options.error(error);}}
  }
  async function check(){
   if(!options.active()){if(data)clear();return;}
   if(key&&key!==identity()){clear('Operator or ERP login changed. Scan again.');context=null;key=identity();return start();}
   if(data&&now()-loadedAt>=60000){clear('This investigation expired. Rescan for current authorization and stock facts.');return;}
   if(!data||polling)return;
   polling=true;const version=serial,expected=identity(),stamp=data.scope_stamp;
   try{const result=await options.call(BASE+'get_genealogy_access_context',{
     handling_unit:data.focus?.name,operator_session_token:options.token()||null});
    if(current(version,expected)&&accept(result)&&(!result.authenticated||result.scope_stamp!==stamp))clear('Genealogy authorization changed. Scan again.');
   }catch(error){if(current(version,expected)){clear();options.error(error);}}
   finally{polling=false;}
  }
  return {start,scan,print,reference,check,clear,get data(){return data;},get context(){return context;}};
 }
 return {create};
});
