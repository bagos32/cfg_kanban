/* Exact-draw review only. Native settlement remains a separate stock action. */
(function(root){
 "use strict";
 const base="cfg_kanban.services.material_source_recovery.", key="cfg_material_source_recovery_pending_v1";
 function controller(env){
  const s={data:null,group:null,page:0,review:null,reason:"",busy:false,pending:null,message:"",closed:false};
  const show=()=>env.render(s), fail=message=>{throw new Error(message);};
  function guard(){if(s.closed||!env.owner()||env.owner()!==env.initialOwner)fail("Operator changed. Reopen this review with the original supervisor.");}
  function editable(){guard();if(s.busy||s.pending)fail("Confirm the retained request or Cancel without deleting it.");}
  async function refresh(){guard();s.data=await env.rpc(base+"get_context",{cycle_name:env.cycle});guard();show();}
  function choose(index){editable();const group=s.data?.groups[index];if(!group)fail("Select an available numbered draw group.");s.group=group;s.review=null;s.error=false;show();}
  async function review(){editable();if(!s.group)fail("Select the exact draw group first.");s.busy=true;show();try{s.review=await env.rpc(base+"review",{cycle_name:env.cycle,draw_names:s.group.draws});guard();s.message="Review original ERP source, actual source, exact tag and submitted receipts. Enter the reason before approval.";}finally{s.busy=false;show();}}
  async function confirm(){
   guard();if(s.busy)return;
   if(!env.locks?.request)fail("Safe confirmation requires browser Web Locks. Keep this review and use a supported secure browser.");
   return env.locks.request(key,{ifAvailable:true},async lock=>{
    if(!lock)fail("Another window is confirming recovery. Wait, then check the original request.");
    guard();const stored=JSON.parse(env.storage.getItem(key)||"null");
    if(stored&&(stored.owner!==env.owner()||stored.cycle!==env.cycle))fail("A retained request belongs to another operator or Work Order.");
    if(!stored&&(!s.review||s.reason.trim().length<10))fail("Review source evidence and enter a detailed reason before approval.");
    const pending=stored||{owner:env.owner(),cycle:env.cycle,args:{cycle_name:env.cycle,draw_names:[...s.group.draws],review_hash:s.review.review_hash,reason:s.reason.trim(),event_token:env.nonce()}};
    env.storage.setItem(key,JSON.stringify(pending));s.pending=pending;s.busy=true;show();
    try{
     const result=await env.rpc(base+"approve",pending.args);guard();
     env.storage.removeItem(key);s.pending=null;s.review=null;s.group=null;s.reason="";s.message=result.message;s.error=false;await refresh();show();
     return result;
    }catch(error){
     if(error?.responseJSON?.exc_type||error?.exc_type){env.storage.removeItem(key);s.pending=null;s.review=null;}
     throw error;
    }finally{s.busy=false;show();}
   });
  }
  async function scan(raw){
   const value=String(raw||"").trim(), command=value.toUpperCase();
   if(command==="CFG:CMD:CANCEL"){if(s.busy)return;s.closed=true;env.close();return;}
   guard();if(["CFG:CMD:CONFIRM","CFG:CMD:SOURCE_RECOVERY_APPROVE"].includes(command))return confirm();
   if(command==="CFG:CMD:SOURCE_RECOVERY_REVIEW")return review();
   editable();const selected=/^CFG:SELECT:(10|[1-9])$/.exec(command);
   if(selected)return choose(s.page*10+Number(selected[1])-1);
   if(command==="CFG:CMD:NEXT_MATERIALS"||command==="CFG:CMD:PREVIOUS_MATERIALS"){
    s.page=Math.max(0,Math.min(Math.ceil((s.data?.groups.length||0)/10)-1,s.page+(command.includes("NEXT_")?1:-1)));show();return;
   }
   if(command.startsWith("CFG:")||/^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(value))fail("Use a numbered group, Review Source Evidence, reason, Approve or Cancel.");
   s.reason=value;show();
  }
  function restore(){const p=JSON.parse(env.storage.getItem(key)||"null");if(p&&p.owner===env.owner()&&p.cycle===env.cycle){s.pending=p;s.message="Unacknowledged approval retained. Confirm checks the exact original request.";show();}}
  return {state:s,refresh,choose,review,confirm,scan,restore};
 }
 async function open(options){
  const f=options.frappe,e=f.utils.escape_html,initialOwner=options.owner();let c,dialog,queue=Promise.resolve();
  const focus=()=>{if(dialog?.$wrapper.is(":visible"))dialog.fields_dict.scanner_command.set_focus();};
  const enqueue=fn=>{queue=queue.then(fn).catch(error=>{c.state.message=options.error(error);c.state.error=true;const box=f.msg_dialog;if(box&&box!==dialog&&box.$wrapper?.is(":visible")){box.$wrapper.one("hidden.bs.modal",focus);box.hide();}render(c.state);}).finally(focus);return queue;};
  function render(s){
   if(!dialog)return;
   const groups=(s.data?.groups||[]).slice(s.page*10,s.page*10+10),facts=s.review?.facts;
   dialog.fields_dict.review.$wrapper.html(`<div class="alert alert-warning">Approval records an exact exception only. It does not change ERP stock, the Work Order, the completed Job Card or original scan history.</div><strong>${e(s.data?.work_order||"Loading…")}</strong>${groups.map((g,i)=>`<p><button type="button" class="btn btn-default cfg-source-choice" data-index="${s.page*10+i}" ${s.busy||s.pending?"disabled":""}>${i+1}. ${e(g.item_code)} · ${e(g.qty)} ${e(g.stock_uom)} · ${e(g.job_card)}<br>ERP: ${e(g.erp_source_warehouse)} → recorded actual: ${e(g.source_warehouse)}</button></p>`).join("")||"<p>No mismatched unposted draw groups.</p>"}<p>Selected draws: ${e(s.group?.draws.join(", ")||"Select a numbered group")}</p>${facts?facts.draws.map(d=>`<p><strong>${e(d.name)} · ${e(d.used_qty)} ${e(d.stock_uom)}</strong><br>Tag ${e(facts.tags[d.name].visible_code)} · ${e(d.source_warehouse)} · ${e(d.batch_no||"No Batch")}<br>ERP source ${e(facts.components[d.name].source_warehouse)}<br>Submitted receipts: ${facts.tags[d.name].proofs.map(p=>e(p.doctype)+" "+e(p.name)).join(", ")}</p>`).join(""):""}<div role="alert" class="alert ${s.error?"alert-danger":"alert-info"}">${e(s.message||"Select group → Review Source Evidence → detailed reason → Approve. Cancel exits safely.")}</div>`);
   dialog.fields_dict.review.$wrapper.find('.cfg-source-choice').on('click',function(){enqueue(()=>c.choose(Number(this.dataset.index)));});
   if((s.data?.groups.length||0)>10){dialog.fields_dict.review.$wrapper.append(`<button type="button" class="btn btn-default cfg-source-prev">Previous Choices</button> <button type="button" class="btn btn-default cfg-source-next">Next Choices</button>`);dialog.fields_dict.review.$wrapper.find('.cfg-source-prev').on('click',()=>enqueue(()=>c.scan('CFG:CMD:PREVIOUS_MATERIALS')));dialog.fields_dict.review.$wrapper.find('.cfg-source-next').on('click',()=>enqueue(()=>c.scan('CFG:CMD:NEXT_MATERIALS')));}
   dialog.get_primary_btn().prop('disabled',s.busy);dialog.set_df_property('reason','read_only',!!(s.busy||s.pending));
  }
  dialog=new f.ui.Dialog({title:"Supervisor Material Source Recovery",size:"large",fields:[
   {fieldname:"review",fieldtype:"HTML"},
   {fieldname:"review_sources",label:"Review Source Evidence",fieldtype:"Button",click:()=>enqueue(()=>c.review())},
   {fieldname:"reason",label:"Detailed Reason and Physical Evidence",fieldtype:"Small Text",change:()=>{if(c&&!c.state.busy&&!c.state.pending)c.state.reason=dialog.get_value('reason')||"";}},
   {fieldname:"scanner_command",label:"Scanner Input",fieldtype:"Data",description:"CFG:SELECT:n → SOURCE_RECOVERY_REVIEW → reason QR → Confirm / SOURCE_RECOVERY_APPROVE. Next/Previous Material Choices page groups. Cancel retains pending requests."}
  ],primary_action_label:"Approve Exact Source Recovery",primary_action:()=>enqueue(()=>{if(!c.state.pending)c.state.reason=dialog.get_value('reason')||c.state.reason;return c.confirm();}),secondary_action_label:"Cancel",secondary_action:()=>enqueue(()=>c.scan('CFG:CMD:CANCEL'))});
  c=controller({cycle:options.cycle,owner:options.owner,initialOwner,storage:localStorage,locks:navigator.locks,nonce:()=>crypto.randomUUID(),render,close:()=>dialog.hide(),rpc:async(method,args)=>(await f.call({method,args:{...args,operator_session_token:options.token()},error:()=>{}})).message});
  const scan=value=>enqueue(async()=>{await c.scan(value);if(!c.state.pending)await dialog.set_value('reason',c.state.reason);});
  dialog.fields_dict.scanner_command.$input.attr({autocomplete:'off',inputmode:'none'}).on('keydown',event=>{if(['Enter','Tab'].includes(event.key)){event.preventDefault();const value=dialog.fields_dict.scanner_command.$input.val();dialog.fields_dict.scanner_command.$input.val('');dialog.set_value('scanner_command','');scan(value);}});
  dialog.$wrapper.on('hide.bs.modal',event=>{if(c.state.busy)event.preventDefault();});dialog.$wrapper.on('hidden.bs.modal',()=>{c.state.closed=true;options.onClose();});dialog.show();await enqueue(async()=>{c.restore();await c.refresh();});focus();return {controller:c,focus,scan};
 }
 const api={controller,open,key};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.cfg_material_source_recovery=api;
})(typeof window==='undefined'?globalThis:window);
