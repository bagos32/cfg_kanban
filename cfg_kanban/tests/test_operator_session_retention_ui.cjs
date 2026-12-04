/* Actual page refresh handlers: workflow/network errors must not revoke a shared login. */
const {test}=require('node:test');const assert=require('node:assert/strict');
const fs=require('node:fs');const path=require('node:path');const vm=require('node:vm');
const base=path.resolve(__dirname,'../cfg_kanban/page');
function extract(source,name){
 const start=source.search(new RegExp(`\\t(?:async )?function ${name}\\(`));assert(start>=0,name);
 const rest=source.slice(start+1),next=rest.search(/\n\t(?:async )?function /);assert(next>=0,name);
 return source.slice(start,start+1+next);
}
function fixture(page,method){
 const data=new Map([['cfg_kanban_operator_session','TOKEN']]),messages=[],errors=[];
 const state={token:'TOKEN',session_token:'TOKEN',operator:{employee:'DRIVER'},tasks:[],service_card:null,scanned_task:null};
 const $={html(){return this;},find(){return this;},text(){return this;},};
 const ctx={state,localStorage:{getItem:k=>data.get(k)||null,removeItem:k=>data.delete(k)},session_key:'cfg_kanban_operator_session',
  __:s=>s,$active_root:$,$root:$,last_manifest_key:'LAST',last_reconciliation_key:'REC',
  sync_session_from_storage(){},task_list_args:()=>({service_card:null,scanned_task:null}),
  render_identity(){},render_lookup(){},render_active(){},render_reconciliation(){},render_list(){},render_task_view(){},render(){},
  restore_task_scanner:m=>messages.push(m),scanner_error:m=>messages.push(m),
  server_error_message:(e,f)=>e.message||f,show_login:m=>errors.push(m),show_operator_login:()=>errors.push('LOGIN'),show_login_required:m=>errors.push(m),
  clear_operator:()=>{data.delete('cfg_kanban_operator_session');state.operator=null;},
  clear_session:(t,keep=false)=>{if(!keep)data.delete('cfg_kanban_operator_session');state.operator=null;},
  frappe:{call:async()=>{throw ctx.error;},show_alert:({message})=>messages.push(message)},console};
 const source=fs.readFileSync(path.join(base,page,page+'.js'),'utf8');vm.createContext(ctx);
 const names=[method,'operator_session_expired'];
 vm.runInContext(names.map(n=>extract(source,n)).join('\n'),ctx);
 return {ctx,data,messages,errors};
}
for(const page of ['kanban_logistics','kanban_tasks','kanban_operator']){
 const method=page==='kanban_operator'?'restore_operator':'load';
 for(const error of [new Error('Network offline'),{message:'Read denied for another Employee',exc_type:'PermissionError'}]){
  test(`${page}: ${error.message} retains shared login and provides retry feedback`,async()=>{
   const h=fixture(page,method);h.ctx.error=error;await h.ctx[method]();
   assert.equal(h.data.get('cfg_kanban_operator_session'),'TOKEN');assert.equal(h.errors.length,0);
   assert(h.messages.length);assert.match(h.messages.at(-1),/retained|denied|offline/i);
  });
 }
 test(`${page}: true expired session clears login and asks for identification`,async()=>{
  const h=fixture(page,method);h.ctx.error=new Error('Operator session is not active; scan your operator QR again');
  await h.ctx[method]();assert.equal(h.data.has('cfg_kanban_operator_session'),false);assert(h.errors.length);
 });
}
