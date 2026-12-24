/* Fixed supervisor flow; pending requests retain their original retry identity. */
(function(root){
 "use strict";
 const base="cfg_kanban.services.production_short_close.", key="cfg_production_short_close_pending_v1";
 const commands={PRODUCTION_SHORT_CLOSE:"Request Short Close",SHORT_CLOSE_APPROVE:"Approve Short Close",SHORT_CLOSE_REPLAN:"Replan Short Close",SHORT_CLOSE_FINALIZE:"Finalize Short Close",SHORT_CLOSE_WITHDRAW:"Withdraw Short Close"};
 function choices(data){
  const status=data?.short_close?.status;
  return !status?["Request Short Close"]:status==="Requested"?["Approve Short Close","Withdraw Short Close"]:
   status==="Approved"?["Replan Short Close","Withdraw Short Close"]:status==="Awaiting ERP Settlement"?["Finalize Short Close"]:[];
 }
 function controller(env){
  const s={data:null,action:null,qty:0,reason:"",busy:false,pending:null,closed:false,message:""};
  const show=()=>env.render(s), fail=m=>{throw new Error(m);};
  function guard(){if(s.closed||!env.owner()||env.owner()!==env.initialOwner)fail("Operator changed. Close and reopen the review with the original supervisor.");}
  async function refresh(){guard();s.data=await env.rpc(base+"get_context",{cycle_name:env.cycle});guard();s.action=null;show();return s.data;}
  function choose(action){guard();if(s.busy||s.pending)fail("Reconcile the original pending request first.");if(!choices(s.data).includes(action))fail("That action is not available in the current short-close state.");s.action=action;show();}
  async function confirm(){
   guard();if(s.busy)return;
   const stored=JSON.parse(env.storage.getItem(key)||"null");
   if(stored&&(stored.owner!==env.owner()||stored.cycle!==env.cycle))fail("Another supervisor or Work Order owns a pending short-close request. Reopen its original review.");
   if(!stored){
    if(!choices(s.data).includes(s.action))fail("Choose a numbered short-close action first.");
    if(["Request Short Close","Withdraw Short Close"].includes(s.action)&&!s.reason.trim())fail("Scan or enter a detailed reason before confirming.");
    if(s.action==="Request Short Close"&&!(Number.isFinite(Number(s.qty))&&Number(s.qty)>0))fail("Scan the verified Good Quantity first.");
   }
   s.busy=true;show();
   try{
    const pending=stored||{owner:env.owner(),cycle:env.cycle,args:{cycle_name:env.cycle,action:s.action,event_token:env.nonce(),physical_good_qty:s.qty,reason:s.reason,short_close:s.data.short_close?.name||null}};
    env.storage.setItem(key,JSON.stringify(pending));s.pending=pending;show();
    let result=pending.job?await env.rpc("cfg_kanban.services.supervisor_bridge.get_job",{job_name:pending.job}):await env.rpc(base+"submit_action",pending.args);
    guard();pending.job=result.supervisor_bridge_job;env.storage.setItem(key,JSON.stringify(pending));
    for(let count=0;["Queued","Running"].includes(result.state)&&count<90;count++){
     s.message=`${result.state}: ${pending.args.action} · ${pending.job}. Keep this review open; Confirm retries the same request.`;show();await env.wait(700);guard();
     result=await env.rpc("cfg_kanban.services.supervisor_bridge.get_job",{job_name:pending.job});
    }
    if(["Queued","Running"].includes(result.state))fail("The supervisor Job is still pending. Confirm checks its result without repeating the operation.");
    env.storage.removeItem(key);s.pending=null;
    if(result.state!=="Completed")fail(`${result.message||"Short close was not completed"} (${pending.job})`);
    s.message=result.message;s.reason="";await refresh();await env.success(result);return result;
   }catch(error){
    // Only an explicit server rejection of the initial request proves it did not queue.
    if(!s.pending?.job&&(error?.responseJSON?.exc_type||error?.exc_type)){env.storage.removeItem(key);s.pending=null;}
    throw error;
   }finally{s.busy=false;show();}
  }
  async function scan(raw){
   const value=String(raw||"").trim(), upper=value.toUpperCase();
   if(upper==="CFG:CMD:CANCEL"){if(s.busy)return;s.closed=true;env.close();return;}
   guard();if(upper==="CFG:CMD:CONFIRM")return confirm();
   if(s.busy||s.pending)fail("Check the pending request with Confirm, or Cancel to leave it retained.");
   const command=commands[upper.replace(/^CFG:CMD:/,"")];if(command)return choose(command);
   const select=/^CFG:SELECT:(10|[1-9])$/.exec(upper);if(select){const action=choices(s.data)[Number(select[1])-1];if(!action)fail("That numbered action is not available.");return choose(action);}
   const qty=/^CFG:QTY:GOOD:(\+?)(\d+(?:\.\d+)?)$/.exec(upper);if(qty){s.qty=(qty[1]?Number(s.qty):0)+Number(qty[2]);show();return;}
   if(upper.startsWith("CFG:"))fail("Use a short-close action, Good Quantity, reason, Confirm or Cancel.");
   s.reason=value;show();
  }
  function restore(){const p=JSON.parse(env.storage.getItem(key)||"null");if(p&&p.owner===env.owner()&&p.cycle===env.cycle){s.pending=p;s.message="Unacknowledged request retained. Confirm checks the original action.";show();}}
  return {state:s,refresh,choose,confirm,scan,restore};
 }
 async function open(options){
  const f=options.frappe,e=f.utils.escape_html;let dialog,c,queue=Promise.resolve();const owner=options.owner();
  function focus(){if(dialog?.$wrapper.is(":visible"))dialog.fields_dict.scanner_command.set_focus();}
  const enqueue=fn=>{queue=queue.then(fn).catch(error=>{const box=f.msg_dialog;if(box&&box!==dialog&&box.$wrapper?.is(":visible")){box.$wrapper.one("hidden.bs.modal",focus);box.hide();}c.state.message=options.error(error);render(c.state);}).finally(focus);return queue;};
  function render(s){
   if(!dialog)return;const d=s.data,sc=d?.short_close,rows=choices(d);
   const retained=s.pending?`<p>Pending ${e(s.pending.args.action)} · ${e(s.pending.job||"Checking acknowledgment")} · Physical good ${e(s.pending.args.physical_good_qty)} · ${e(s.pending.args.reason)}</p>`:"";
   const text=sc?`${sc.name} · ${sc.status}<br>Original target: ${sc.original_qty} · Accepted good: ${sc.accepted_qty} · Unproduced: ${sc.unproduced_qty}`:`Original target: ${d?.facts?.planned_qty??"—"} · Final-operation reported good: ${d?.facts?.reported_good_qty??"—"}`;
   dialog.fields_dict.review.$wrapper.html(`<div class="alert alert-warning">Unproduced Short Close. No rejects or loss are invented. ERP settlement is required before the physical Card is released.</div><strong>${e(d?.work_order||"Loading…")} · ${e(d?.permission_mode||"")}</strong>${retained}<p>${text}</p>${(d?.jobs||[]).map(j=>`<p>${e(j.name)} · ${e(j.operation)}: ${e(j.good)} / ${e(j.target)} · ${j.docstatus===1?"Submitted":"Draft"}</p>`).join("")}<p>${e((d?.facts?.blockers||[]).join("; "))}</p>${rows.map((a,i)=>`<button type="button" class="btn btn-default m-1 short-close-choice" data-number="${i+1}" ${s.busy||s.pending?"disabled":""}>${i+1}. ${e(a)}</button>`).join("")}<p>Selected: ${e(s.action||"Choose an action")}</p><div class="alert ${s.pending?"alert-warning":"alert-info"}" role="status">${e(s.message||"Scan a numbered action, Good Quantity and reason, then Confirm. Cancel exits safely.")}</div>`);
   dialog.fields_dict.review.$wrapper.find(".short-close-choice").on("click",function(){enqueue(()=>c.choose(rows[Number(this.dataset.number)-1]));});
   dialog.get_primary_btn().prop("disabled",s.busy);for(const name of ["physical_good_qty","reason"])dialog.set_df_property(name,"read_only",!!(s.pending||s.busy));
  }
  dialog=new f.ui.Dialog({title:"Supervisor Production Short Close",size:"large",fields:[
   {fieldname:"review",fieldtype:"HTML"},
   {fieldname:"physical_good_qty",label:"Verified Physical Good Quantity",fieldtype:"Float",change:()=>{if(c&&!c.state.busy&&!c.state.pending)c.state.qty=Number(dialog.get_value("physical_good_qty"));}},
   {fieldname:"reason",label:"Detailed Reason — Unproduced Quantity",fieldtype:"Small Text",change:()=>{if(c&&!c.state.busy&&!c.state.pending)c.state.reason=dialog.get_value("reason")||"";}},
   {fieldname:"scanner_command",label:"Scanner Input",fieldtype:"Data",description:"CFG:SELECT:n or a Short Close action → CFG:QTY:GOOD:n → reason QR → Confirm. Cancel retains pending requests."}
  ],primary_action_label:"Confirm Selected Action",primary_action:()=>enqueue(()=>{if(!c.state.pending){c.state.qty=Number(dialog.get_value("physical_good_qty"));c.state.reason=dialog.get_value("reason")||c.state.reason;}return c.confirm();}),secondary_action_label:"Cancel",secondary_action:()=>enqueue(()=>c.scan("CFG:CMD:CANCEL"))});
  c=controller({cycle:options.cycle,owner:options.owner,initialOwner:owner,storage:localStorage,nonce:()=>crypto.randomUUID(),render,
   rpc:async(method,args)=>(await f.call({method,args:{...args,operator_session_token:options.token()},error:()=>{}})).message,
   wait:ms=>new Promise(resolve=>setTimeout(resolve,ms)),success:options.success,close:()=>dialog.hide()});
  const scan=value=>enqueue(async()=>{await c.scan(value);if(!c.state.pending){await dialog.set_value("physical_good_qty",c.state.qty);await dialog.set_value("reason",c.state.reason);}});
  dialog.fields_dict.scanner_command.$input.attr({autocomplete:"off",inputmode:"none"}).on("keydown",event=>{if(["Enter","Tab"].includes(event.key)){event.preventDefault();const value=dialog.fields_dict.scanner_command.$input.val();dialog.fields_dict.scanner_command.$input.val("");dialog.set_value("scanner_command","");scan(value);}});
  dialog.$wrapper.on("hide.bs.modal",event=>{if(c.state.busy)event.preventDefault();});
  dialog.$wrapper.on("hidden.bs.modal",()=>{c.state.closed=true;options.onClose();});dialog.show();await enqueue(async()=>{c.restore();await c.refresh();});focus();return {dialog,controller:c,focus,scan};
 }
 function supervisor(options){
  const f=options.frappe,e=f.utils.escape_html;let identity=null,opened=null,opening=false;
  async function refresh(){
   const token=options.token();if(opened||opening||!token){if(!token)options.host.empty();return;}
   try{
    const result=(await f.call({method:base+"list_reviews",args:{operator_session_token:token},error:()=>{}})).message;
    if(token!==options.token())return;
    if(result.enabled===false){options.host.empty();return;}
    identity={employee:result.employee,started_on:result.started_on};
    options.host.html(`<h4>Production Short Close</h4><p>Supervised unproduced-quantity reviews. Scan the exact Production Card to create a new request.</p>${result.rows.map(row=>`<div class="border rounded p-2 mb-2"><strong>${e(row.work_order)} · ${e(row.status)}</strong><br>Original ${e(row.original_qty)} · Good ${e(row.accepted_qty)} · Unproduced ${e(row.unproduced_qty)} <button type="button" class="btn btn-warning ml-2" data-short-cycle="${e(row.kanban_cycle)}">Review</button></div>`).join("")||"<p>No accessible pending short-close reviews.</p>"}`);
    options.host.find('[data-short-cycle]').on('click',async function(){
     if(opened||opening)return;opening=true;options.busy(true);
     try{
      opened=await open({frappe:f,cycle:this.dataset.shortCycle,token:options.token,
       owner:()=>options.token()===token?identity.employee+":"+identity.started_on:null,
       error:options.error,success:async()=>{},onClose:()=>{opened=null;options.busy(false);refresh();}});
     }catch(error){options.busy(false);f.msgprint(options.error(error));}
     finally{opening=false;}
    });
   }catch(error){if(token===options.token())options.host.html('<p class="text-muted"></p>').find('p').text(options.error(error));}
  }
  return {refresh};
 }
 const api={choices,controller,open,commands,supervisor};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.cfg_production_short_close=api;
})(typeof window==="undefined"?globalThis:window);
