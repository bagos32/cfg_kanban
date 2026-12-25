/* Station bundles are pending declarations; ERP submission activates their stock. */
(function(root){
 "use strict";
 const usesProgress=choice=>Boolean(choice?.handoff_enabled||choice?.output_data_enabled);
 const key="cfg_kanban_pending_output_declaration_v1",lock="cfg_kanban_output_declaration_submit_v1";
 function createController(env){
  const originalOwner=env.owner();
  const s={station:null,choice:null,page:0,qty:0,tag:"",bin:"",progress:"",batch:"",selectProgress:false,selectGroups:false,groups:[],groupKey:"",plan:null,pendingBundle:null,notes:"Operator bundled reported final output",arm:"",mode:"pack",cancel:null,pending:null,busy:false,done:false,closed:false,message:""};
  const changed=()=>env.render(s),fail=message=>{throw new Error(message);};
  function physicalOrText(value){if(/^[a-z]+:\/\//i.test(String(value))&&/[#?&]operator=/i.test(String(value)))fail("Cancel this dialog before switching operators.");return value;}
  function editable(){if(env.owner()!==originalOwner)fail("The original operator must reconcile this action; close and reopen after switching identity.");if(s.pending||s.busy||s.done||s.closed)fail("Reconcile the original confirmation before changing the declaration.");}
  function saved(){const raw=env.storage.getItem(key);if(!raw)return null;let row;try{row=JSON.parse(raw);}catch(_){fail("Pending declaration data is unreadable. Reconcile this terminal before another declaration.");}if(!row?.args?.event_token||!row.owner||!row.method)fail("Pending declaration data is incomplete. Reconcile this terminal.");return row;}
  function invalidate(){s.plan=null;s.groups=[];s.selectGroups=false;s.message="";}
  function rows(){if(s.selectGroups)return s.groups;if(s.selectProgress)return s.choice?.progress_choices||[];return s.mode==="cancel"?(s.choice?.declarations||[]).filter(row=>["Declared","Bound to Draft"].includes(row.status)&&row.workstation===s.station.workstation):(s.station?.choices||[]);}
  async function station(value){editable();physicalOrText(value);s.station=await env.rpc("station_output_context",{station_scan:value});s.choice=null;s.selectProgress=false;s.progress="";s.batch="";s.page=0;s.qty=0;s.tag="";s.bin="";s.topup=null;s.pendingBundle=null;s.groupKey="";invalidate();s.mode="pack";if(s.station.choices.length===1)choose(1);changed();}
  function choose(number){editable();const row=rows()[s.page*10+number-1];if(!row||number<1||number>10)fail("Select a displayed numbered choice from 1 to 10.");
   if(s.selectGroups){s.groupKey=row.key;s.selectGroups=false;s.page=0;return review();}
   if(s.selectProgress){s.progress=row.name;s.groupKey="";s.selectProgress=false;s.page=0;invalidate();}
   else if(s.mode==="cancel")s.cancel=row;
   else{s.choice=row;s.qty=0;s.tag="";s.bin="";s.topup=null;s.pendingBundle=null;s.progress="";s.batch="";s.groupKey="";invalidate();if(usesProgress(row)&&row.progress_choices?.length===1)s.progress=row.progress_choices[0].name;}changed();}

  function quantity(value,add=false){editable();value=Number(value);if(!Number.isFinite(value)||value<=0)fail("Enter a finite positive quantity.");s.qty=add?s.qty+value:value;invalidate();changed();}
  function notes(value){editable();physicalOrText(value);s.notes=String(value||"").trim();changed();}
  async function identity(value,kind){editable();physicalOrText(value);if(!s.choice)fail("Select the exact Work Order before scanning an output tag/bin.");const result=await env.rpc("classify_output_identity",{station_scan:s.station.station_scan,work_order:s.choice.work_order,scan_value:value});if(kind&&kind!==result.kind)fail("This identity is not the requested output tag/bin type.");
   if(result.tag_code&&s.tag&&result.tag_code!==s.tag)fail("That bin belongs to a different pending tag. Scan its exact identity.");
   if(result.container_code&&s.bin&&result.container_code!==s.bin)fail("That tag belongs to a different pending bin. Scan its exact identity.");
   if(result.kind==="bin")s.bin=result.code;else s.tag=result.code;
   if(result.output_mode==="Add Pending"){s.pendingBundle=result;if(result.tag_code)s.tag=result.tag_code;if(result.container_code)s.bin=result.container_code;}
   s.topup=result.output_mode==="Merge Existing"?result:null;if(result.batch_no&&!s.batch)s.batch=result.batch_no;invalidate();changed();}

  function progress(value){editable();const row=(s.choice?.progress_choices||[]).find(row=>row.name===String(value||"").trim());if(!row)fail("Choose an exact Production Progress from the displayed list.");s.progress=row.name;s.selectProgress=false;s.groupKey="";s.page=0;invalidate();changed();}
  function batch(value){editable();s.batch=String(value||"").trim();invalidate();changed();}
  function progressMode(){editable();if(!usesProgress(s.choice))fail("This Work Order does not require exact Progress for handoff or finished field inheritance.");invalidate();s.selectProgress=true;s.page=0;changed();}
  function combineMode(){editable();if(!usesProgress(s.choice))fail("This Work Order does not need exact tranche selection.");s.progress="";s.groupKey="";s.selectProgress=false;invalidate();s.page=0;changed();}
  async function review(){editable();if(!s.choice||!s.station||!Number.isFinite(s.qty)||s.qty<=0||(!s.tag&&!s.bin))fail("Choose the Work Order, bundle quantity and destination tag/bin first.");
   if(!usesProgress(s.choice))return;
   if(s.choice.batch_controlled&&!s.batch)fail("Scan the planned Batch before reviewing this bundle.");
   const result=await env.rpc("preview_output_bundle",{station_scan:s.station.station_scan,work_order:s.choice.work_order,qty:s.qty,group_key:s.groupKey||null,source_progress:s.progress||null,destination_scan:s.bin||s.tag});
   for(const field of ["available_qty","station_good_qty","pending_declared_qty","already_received_qty"])if(result[field]!==undefined)s.choice[field]=result[field];
   if(result.needs_group){s.groups=result.groups;s.selectGroups=true;s.page=0;s.plan=null;s.message="Several compatible groups are available. Choose the exact numbered group; different expiry/shared values stay separate.";}
   else{if(!Array.isArray(result.sources)||!result.sources.length)fail("No exact tranche plan was returned. Refresh and review again.");s.plan=result;s.groups=[];s.selectGroups=false;s.message="Source quantities reviewed. Confirm again to record this physical bundle.";}
   changed();return result;}
  function cancelMode(){editable();s.selectProgress=false;if(!s.choice)fail("Select the Work Order first.");s.mode="cancel";s.selectGroups=false;s.cancel=null;s.page=0;s.notes="";changed();}
  function packMode(){editable();s.mode="pack";s.cancel=null;s.page=0;s.notes="Operator bundled reported final output";invalidate();changed();}
  function request(){
   if(!s.station||!s.choice)fail("Scan the station and select the exact Work Order.");
   if(s.mode==="cancel"){if(!s.cancel||!s.notes)fail("Select the exact declaration and scan/enter a cancellation reason.");return {method:"cancel_declaration",args:{declaration_name:s.cancel.name,reason:s.notes,event_token:env.nonce()}};}
   if(!Number.isFinite(s.qty)||s.qty<=0||s.qty>Number(s.choice.available_qty)+0.000001||(!s.tag&&!s.bin))fail("Use available reported good quantity and scan an unused tag, a compatible active main tag, or an eligible production output bin.");
   if(usesProgress(s.choice)&&(!s.progress&&!s.plan||s.choice.batch_controlled&&!s.batch))fail("Review exact source tranches and scan the planned Batch where required before confirming.");
   if(s.progress&&!s.plan&&s.qty>Number((s.choice.progress_choices||[]).find(r=>r.name===s.progress)?.available_qty||0)+0.000001)fail("This exact tranche cannot supply the quantity. Choose Combine Compatible Tranches to use several reports.");
   return {method:"declare_output",args:{station_scan:s.station.station_scan,work_order:s.choice.work_order,qty:s.qty,tag_code:s.tag||null,container_code:s.bin||null,notes:s.notes,...(usesProgress(s.choice)?{...(s.plan?{sources:s.plan.sources}:{source_progress:s.progress}),planned_batch:s.batch||null}:s.topup||s.pendingBundle?{planned_batch:s.batch||null}:{}),event_token:env.nonce()}};
  }
  async function confirm(){
   if(s.busy||s.done||s.closed)return;
   if(!s.pending&&env.owner()!==originalOwner)fail("The original operator must reopen this bundle before confirmation.");
   if(!s.pending&&usesProgress(s.choice)&&!s.progress&&!s.plan&&s.mode!=="cancel")return review();
   if(!env.locks?.request)fail("Use HTTPS and a browser with Web Locks support.");s.busy=true;changed();
   try{return await env.locks.request(lock,async()=>{
    if(s.closed||s.done)return;const stored=saved();
    if(stored&&(!s.pending||stored.args.event_token!==s.pending.args.event_token)){s.pending=stored;changed();fail("Another output action is pending. Reopen and reconcile that original action first.");}
    if(stored&&stored.owner!==env.owner())fail("The original operator must reconcile this terminal's pending output action.");
    if(!stored&&s.pending)fail("This output action was reconciled in another tab. Close and reopen.");
    const pending=stored||{owner:env.owner(),...request()};if(!pending.owner)fail("Identify an operator first.");
    env.storage.setItem(key,JSON.stringify(pending));s.pending=pending;changed();
    let result;try{result=await env.rpc(pending.method,pending.args);}catch(error){if(error?.exc_type||error?.responseJSON?.exc_type){env.storage.removeItem(key);s.pending=null;s.plan=null;}throw error;}
    if(pending.owner!==env.owner())fail("The original operator must reconcile this result after switching identity.");
    env.storage.removeItem(key);s.pending=null;s.done=true;changed();await env.success(result);return result;
   });}finally{s.busy=false;changed();}
  }
  async function scan(raw){
   const value=String(raw||"").trim(),upper=value.toUpperCase();if(!value)return;
   if(upper==="CFG:CMD:CANCEL"){if(!s.busy){s.closed=true;env.close();}return;}if(upper==="CFG:CMD:CONFIRM")return confirm();editable();
   if(upper==="CFG:CMD:OUTPUT_REVIEW")return review();if(upper==="CFG:CMD:OUTPUT_COMBINE")return combineMode();
   if(upper==="CFG:CMD:OUTPUT_PROGRESS")return progressMode();if(upper==="CFG:CMD:OUTPUT_BATCH"){s.arm="batch";changed();return;}
   if(upper==="CFG:CMD:CANCEL_OUTPUT_DECLARATION")return cancelMode();if(upper==="CFG:CMD:PACK_FINISHED_OUTPUT")return packMode();
   const arms={"CFG:CMD:OUTPUT_STATION":"station","CFG:CMD:OUTPUT_TAG":"tag","CFG:CMD:OUTPUT_BIN":"bin","CFG:CMD:OUTPUT_REASON":"reason"};if(arms[upper]){s.arm=arms[upper];changed();return;}
   if(upper==="CFG:CMD:NEXT_MATERIALS"||upper==="CFG:CMD:PREVIOUS_MATERIALS"){s.page=Math.max(0,Math.min(Math.ceil(rows().length/10)-1,s.page+(upper==="CFG:CMD:NEXT_MATERIALS"?1:-1)));changed();return;}
   const selection=/^CFG:SELECT:(10|[1-9])$/.exec(upper);if(selection)return choose(Number(selection[1]));
   const qty=/^CFG:QTY:GOOD:(\+?)(\d+(?:\.\d+)?)$/.exec(upper);if(qty)return quantity(qty[2],!!qty[1]);
   if(upper.startsWith("CFG:"))fail("Use an output declaration command or a physical station/tag/bin label.");
   physicalOrText(value);const arm=s.arm;s.arm="";if(!s.station||arm==="station")return station(value);if(arm==="batch")return batch(value);if(arm==="reason"||s.mode==="cancel")return notes(value);return identity(value,arm||null);
  }
  function restore(){s.pending=saved();changed();return s.pending;}
  return {state:s,rows,station,choose,quantity,notes,identity,progress,batch,progressMode,combineMode,review,cancelMode,packMode,confirm,scan,restore};
 }
 async function open(options){
  const f=options.frappe,e=f.utils.escape_html;let dialog,c,queue=Promise.resolve();
  function focus(){if(dialog?.$wrapper.is(":visible"))dialog.fields_dict.scan.$input.trigger("focus");}
  const enqueue=action=>{queue=queue.then(action).catch(error=>{const message=f.msg_dialog;if(message&&message!==dialog&&message.$wrapper?.is(":visible")){message.$wrapper.one("hidden.bs.modal.cfg_output_focus",focus);message.hide();}c.state.message=options.errorMessage(error,error.message||"Output confirmation was not acknowledged. Retry its original data.");render(c.state);}).finally(focus);return queue;};
  function render(s){
   if(!dialog)return;
   const choices=c.rows().slice(s.page*10,s.page*10+10).map((row,i)=>`<button type="button" class="btn btn-default output-choice" data-number="${i+1}">${i+1}. ${s.selectGroups?`${e(row.expiry_date||"No expiry")} · ${e(String(row.available_qty))} compatible · ${e((row.fields||[]).filter(f=>f.value_scope==="Shared Value").map(f=>`${f.label||f.key}: ${f.value}`).join(" · "))}`:s.selectProgress?`${e(row.name)} · ${e(row.available_qty)} available · ${e(row.material_run)}${row.expiry_date?` · Expiry: ${e(row.expiry_date)}`:""}`:s.mode==="cancel"?`${e(row.name)} · ${e(row.tag_code||row.container_code)} · ${e(row.qty)} · ${e(row.status)}`:`${e(row.work_order)} · ${e(row.item_code)} · ${e(row.available_qty)} ${e(row.stock_uom)} available`}</button>`).join("<br>");
   const pending=s.pending?`<div class="alert alert-warning">Unacknowledged ${e(s.pending.method)}: ${e(s.pending.args.work_order||s.pending.args.declaration_name)} · ${e(s.pending.args.qty||"")} · ${e(s.pending.args.tag_code||s.pending.args.container_code||"")}. Retry original Confirm. Cancel retains this action across reopen/refresh.</div>`:"";
   const selectedProgress=(s.choice?.progress_choices||[]).find(row=>row.name===s.progress);
   const selectedData=s.plan||selectedProgress;
   const inherited=selectedData&&root.cfg_finished_certificate_data?root.cfg_finished_certificate_data.html({...selectedData,status:"Pending ERP"},e):"";
   const allocation=s.plan?`<div class="alert alert-info"><strong>Reviewed tranche allocation</strong>${s.plan.expiry_date?`<div>Expiry: ${e(s.plan.expiry_date)}</div>`:""}${s.plan.sources.map(row=>`<div>${e(row.source_progress)} · ${e(String(row.qty))} · ${e(row.material_run||"")}</div>`).join("")}<div>Left in this compatible group: ${e(String(s.plan.remaining_compatible_qty??0))}</div></div>`:"";
   const held=s.pendingBundle?`<div class="alert alert-info">Existing pending bundle: ${e(s.pendingBundle.pending_declaration)} · ${e(String(s.pendingBundle.qty_before))} already bundled. This adds ${e(String(s.qty))}; total ${e(String(Number(s.pendingBundle.qty_before)+Number(s.qty)))} pending ERP.</div>`:"";
   const summary=s.choice?`<p><strong>${e(s.choice.work_order)} · ${e(s.choice.item_code)}</strong><br>Station good: ${e(s.choice.station_good_qty)} · Already received: ${e(String(s.choice.already_received_qty??0))} · Pending declarations: ${e(s.choice.pending_declared_qty)}<br><strong>Available to bundle: ${e(s.choice.available_qty)} ${e(s.choice.stock_uom)}</strong></p>`:"Scan the station and select the Work Order.";
   dialog.fields_dict.summary.$wrapper.html(`${pending}<p>${e(s.station?.workstation||"Station required")}</p>${summary}${choices}${allocation}${held}<p>${s.mode==="cancel"?`Cancel declaration: ${e(s.cancel?.name||"Select one")}`:`Bundle: ${e(s.qty)} · Tag: ${e(s.tag||"—")} · Bin: ${e(s.bin||"—")}`}</p>${s.topup?`<div class="alert alert-warning">Existing ${s.topup.kind==="bin"?"bin":"tag"}: ${e(s.topup.code)} · ERP quantity before: ${e(s.topup.qty_before)}. New additions stay pending and the tag is held until Manufacture submits.</div>`:""}<p>${e(s.notes)}</p>${inherited}${usesProgress(s.choice)?`<p>Sources: ${e(s.plan?"Reviewed compatible tranches":s.progress||"Combine compatible tranches (review on Confirm)")} · Planned Batch: ${e(s.batch||"Not entered")}</p>`:""}<p class="text-danger">${e(s.message)}</p>`);
   dialog.fields_dict.summary.$wrapper.find(".output-choice").on("click",function(){enqueue(()=>c.choose(Number(this.dataset.number)));});
   for(const name of ["station","read_station","qty","set_qty","identity","read_identity","reason","set_reason","cancel_declaration","pack_mode","progress","set_progress","batch","set_batch","choose_progress","combine","review"])dialog.set_df_property(name,"read_only",!!(s.pending||s.busy));dialog.get_primary_btn().prop("disabled",s.busy);
   const qtyField=dialog.fields_dict.qty;if(qtyField&&dialog.get_value("qty")!==s.qty&&typeof qtyField.set_value==="function")qtyField.set_value(s.qty);
  }
  dialog=new f.ui.Dialog({title:"Bundle / Tag Finished Output — Pending ERP",size:"large",fields:[
   {fieldname:"summary",fieldtype:"HTML"},{fieldname:"scan",label:"Scanner",fieldtype:"Data",description:"Station → Work Order choice → Good Quantity → tag/bin → Confirm. Optional tag and bin may be scanned in either order. Next/Previous Material Choices page lists."},
   {fieldname:"station",label:"Workstation Queue Card",fieldtype:"Data"},{fieldname:"read_station",label:"Read Station",fieldtype:"Button"},
   {fieldname:"qty",label:"Quantity to Add to This Tag / Bin",fieldtype:"Float",change:()=>{if(c&&!c.state.busy&&!c.state.pending){const value=Number(dialog.get_value("qty"));if(value>0&&value!==c.state.qty)enqueue(()=>c.quantity(value));}}},{fieldname:"set_qty",label:"Set Quantity",fieldtype:"Button"},
   {fieldname:"identity",label:"Main Tag / New or Compatible Same-WO Bin",fieldtype:"Data"},{fieldname:"read_identity",label:"Read Tag / Bin",fieldtype:"Button"},
   {fieldname:"progress",label:"Exact Single Tranche (optional override)",fieldtype:"Data"},{fieldname:"set_progress",label:"Set Exact Progress",fieldtype:"Button"},{fieldname:"choose_progress",label:"Choose Production Progress",fieldtype:"Button"},
   {fieldname:"combine",label:"Combine Compatible Tranches",fieldtype:"Button"},{fieldname:"review",label:"Review Bundle Sources",fieldtype:"Button"},
   {fieldname:"batch",label:"Planned Receipt Batch",fieldtype:"Data"},{fieldname:"set_batch",label:"Set Planned Batch",fieldtype:"Button"},
   {fieldname:"reason",label:"Notes / Cancellation Reason",fieldtype:"Small Text"},{fieldname:"set_reason",label:"Set Reason",fieldtype:"Button"},
   {fieldname:"cancel_declaration",label:"Cancel a Declaration",fieldtype:"Button"},{fieldname:"pack_mode",label:"Back to Bundle / Tag",fieldtype:"Button"},
   {fieldname:"help",fieldtype:"HTML",options:"<small>Enter the quantity that fits the physical bin. Compatible progress tranches can be combined; a partial allocation leaves the balance available. First Confirm reviews exact source quantities; Confirm again records the bundle. OUTPUT_COMBINE selects compatible tranches; OUTPUT_PROGRESS selects one exact report. Different expiry/shared values require separate groups. Use OUTPUT_BATCH where Batch-controlled. Only reported good final-operation output is available. This does not report production again or create stock. Supervisor receipt preparation adopts the exact bundles. Unbound, unclaimed pending tags/bins can receive more same-WO output. Compatible ERP-backed bins retain their exact existing fill. Tagged stock is held until Manufacture submits. Only the submitted quantity is added and its original tag identity is retained. Bound-Draft cancellation requires a supervisor. CFG:CMD:CANCEL exits safely.</small>"}
  ],primary_action_label:"Confirm",primary_action:()=>enqueue(()=>{if(!c.state.pending&&!c.state.busy){const value=Number(dialog.get_value("qty"));if(value>0&&value!==c.state.qty)c.quantity(value);const reason=dialog.get_value("reason");if(reason)c.notes(reason);}return c.confirm();}),secondary_action_label:"Cancel",secondary_action:()=>enqueue(()=>c.scan("CFG:CMD:CANCEL"))});
  c=createController({storage:localStorage,locks:navigator.locks,owner:options.owner,nonce:options.nonce,render,rpc:(method,args)=>f.call({method:`cfg_kanban.services.output_declarations.${method}`,args:{...args,operator_session_token:options.token()},freeze:true,error:()=>{}}).then(response=>response.message),close:()=>dialog.hide(),success:async result=>{dialog.hide();await options.success(result);}});
  for(const [button,method,field] of [["read_station","station","station"],["set_qty","quantity","qty"],["read_identity","identity","identity"],["set_reason","notes","reason"],["set_progress","progress","progress"],["set_batch","batch","batch"]])dialog.fields_dict[button].$input.on("click",()=>enqueue(()=>c[method](dialog.get_value(field))));
  dialog.fields_dict.combine.$input.on("click",()=>enqueue(()=>c.combineMode()));dialog.fields_dict.review.$input.on("click",()=>enqueue(()=>c.review()));
  dialog.fields_dict.choose_progress.$input.on("click",()=>enqueue(()=>c.progressMode()));
  dialog.fields_dict.cancel_declaration.$input.on("click",()=>enqueue(()=>c.cancelMode()));dialog.fields_dict.pack_mode.$input.on("click",()=>enqueue(()=>c.packMode()));
  dialog.fields_dict.scan.$input.on("keydown",event=>{if(["Enter","Tab"].includes(event.key)){event.preventDefault();const value=dialog.fields_dict.scan.$input.val?.()??dialog.get_value("scan");dialog.fields_dict.scan.$input.val?.("");dialog.set_value("scan","");enqueue(()=>c.scan(value));}});
  dialog.$wrapper.on("hidden.bs.modal",()=>{c.state.closed=true;options.onClose();});dialog.show();
  try{c.restore();}catch(error){dialog.hide();throw error;}
  if(options.stationScan&&!c.state.pending)await enqueue(()=>c.station(options.stationScan));focus();return {controller:c,dialog,focus,scan:value=>enqueue(()=>c.scan(value))};
 }
 const api={createController,open,pendingKey:key};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.cfg_output_declarations=api;
})(typeof window==="undefined"?globalThis:window);
