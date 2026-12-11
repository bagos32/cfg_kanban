/* Shared-terminal custody. No token or QR credential is persisted in pending receipts. */
(function (root) {
 "use strict";
 const API = "cfg_kanban.api.custody.", PREFIX = "CFG:CUSTODY:ITEM:", SESSION = "cfg_kanban_operator_session";
 const MODES = ["My Open Loans", "My Assigned Items", "Assignments Awaiting Me", "Active Assignments", "Review Due", "Return Overdue", "Incoming Handovers", "Pending Handovers", "Available Items", "Open Loans", "Overdue", "Awaiting Return Confirmation", "Unavailable"];
 const LABELS = {take:"Take", report_return:"Report Returned", return:"Confirm Return", lost:"Mark Lost / Missing",
  damaged:"Mark Damaged", recover:"Found / Return to Service", correct_due:"Correct Due Time", reassign_custodian:"Reassign Loan Custodian",
  propose_handover:"Propose Shift Handover", accept_handover:"Accept Shift Handover", reject_handover:"Reject Shift Handover", cancel_handover:"Cancel Shift Handover", expire_handover:"Record Handover Expiry", issue_assignment:"Issue Employee Assignment", accept_assignment:"Accept Employee Assignment", reject_assignment:"Reject Employee Assignment", cancel_assignment:"Cancel Assignment Issue", expire_assignment:"Record Assignment Expiry", clear_assignment:"Recover Unaccepted Assignment", review_assignment:"Record Assignment Review", change_assignment_dates:"Correct Assignment Dates", request_assignment_return:"Request Assignment Return", receive_assignment:"Receive Assigned Item"};
 const COMMANDS = {CUSTODY_TAKE:"take", CUSTODY_REPORT_RETURN:"report_return", CUSTODY_RETURN:"return",
  CUSTODY_LOST:"lost", CUSTODY_DAMAGED:"damaged", CUSTODY_RECOVER:"recover", CUSTODY_CORRECT_DUE:"correct_due",
  CUSTODY_REASSIGN_CUSTODIAN:"reassign_custodian", CUSTODY_HANDOVER_PROPOSE:"propose_handover",
  CUSTODY_HANDOVER_ACCEPT:"accept_handover", CUSTODY_HANDOVER_REJECT:"reject_handover", CUSTODY_HANDOVER_CANCEL:"cancel_handover", CUSTODY_HANDOVER_EXPIRE:"expire_handover", CUSTODY_ASSIGN_ISSUE:"issue_assignment", CUSTODY_ASSIGN_ACCEPT:"accept_assignment", CUSTODY_ASSIGN_REJECT:"reject_assignment", CUSTODY_ASSIGN_CANCEL:"cancel_assignment", CUSTODY_ASSIGN_EXPIRE:"expire_assignment", CUSTODY_ASSIGN_RECOVER:"clear_assignment", CUSTODY_ASSIGN_REVIEW:"review_assignment", CUSTODY_ASSIGN_DATES:"change_assignment_dates", CUSTODY_ASSIGN_REQUEST_RETURN:"request_assignment_return", CUSTODY_ASSIGN_RECEIVE:"receive_assignment"};
 let active = null;
 const escape = value => root.frappe.utils.escape_html(String(value ?? ""));
 const id = () => root.crypto.randomUUID().replace(/-/g, "");
 const normalizeScan = value => String(value || "").trim().replace(/^\][A-Za-z][0-9]/, "").trim();
 const isScan = value => normalizeScan(value).toUpperCase().startsWith(PREFIX);
 const isIdentity = value => /^(?:[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|KCRD-|https?:\/\/|\/app\/cfg-kanban-card\/)/i.test(value);
 const user = () => root.frappe.session?.user || root.frappe.boot?.user?.name || "terminal";
 const pendingKey = employee => "cfg_custody_pending_v1:" + user() + ":" + employee;
 function errorText(error) {
  const body = error?.responseJSON || error || {};
  try { const rows = JSON.parse(body._server_messages || "[]"); if (rows.length) return JSON.parse(rows[0]).message.replace(/<[^>]*>/g, ""); } catch (_) {}
  return String(body.message || body.exception || error?.message || "Custody request failed. Review the current item before retrying.");
 }
 function pending(employee) { try { return JSON.parse(root.localStorage.getItem(pendingKey(employee)) || "null"); } catch (_) { return null; } }
 function forget(employee, request) { const old = pending(employee); if (old?.request_token === request) root.localStorage.removeItem(pendingKey(employee)); }

 async function open(env, initial = {}) {
  const token = env.token(), employee = env.employee();
  if (!token || !employee) throw new Error("Identify a Kanban operator before opening Take & Return");
  if (active?.valid() && active.token === token) {
   if(!active.state.child)active.dialog.show(); if (initial.scan) await active.scan(initial.scan); return active;
  }
  active?.dialog.hide();
  const state = {closed:false, busy:false, epoch:0, mode:"My Open Loans", rows:[], page:0, context:null, view:"list", child:null, childScan:null, queuedItemScan:null, lastInput:0};
  const valid = () => !state.closed && env.token() === token && env.employee() === employee &&
   root.localStorage.getItem(SESSION) === token && root.frappe.get_route()?.[0] === "kanban-tasks";
  const dialog = new root.frappe.ui.Dialog({title:"Take & Return", size:"extra-large", fields:[
   {fieldname:"custody_message",fieldtype:"HTML"}, {fieldname:"custody_body",fieldtype:"HTML"},
   {fieldname:"custody_scan",label:"Custody Scanner",fieldtype:"Data",description:"Scan the item QR. CFG:SELECT:1–10 chooses a visible item/action. CONFIRM and CANCEL work inside confirmations."}],
   primary_action_label:"Refresh",primary_action:()=>state.view === "list" ? browse(false) : showItem(state.context?.item)});
  const body = dialog.get_field("custody_body").$wrapper, statusBox = dialog.get_field("custody_message").$wrapper;
  const status = (text, failed=false) => { if(valid())statusBox.html('<div role="status" class="alert '+(failed?'alert-warning':'alert-info')+'">'+escape(text)+'</div>'); };
  const focus = () => { if(valid() && !state.child && !state.busy)root.setTimeout(()=>{if(valid()&&!state.child)dialog.get_field("custody_scan").$input[0]?.focus({preventScroll:true});},0); };
  function drainScan(){if(valid()&&!state.busy&&!state.child&&state.queuedItemScan){const raw=state.queuedItemScan;state.queuedItemScan=null;root.setTimeout(()=>{if(valid())scan(raw);},0);}}
  async function call(method, args={}) {
   if (!valid()) throw new Error("Operator changed; reopen custody under the current identity");
   const result = await root.frappe.call({method:API+method,type:"POST",args:{...args,operator_session_token:token},error:()=>{}});
   if (!valid()) throw new Error("Operator changed; the old result was not displayed");
   return result.message;
  }
  const date = value => value ? (root.frappe.datetime?.str_to_user?.(value) || value) : "No deadline";
  const assignmentText = row => {const a=row.assignment;if(!a)return "";return [a.recipient_name?(row.loan?.status==="Awaiting Assignment Acceptance"||row.loan?.status==="Awaiting Assignment Recovery"?"Named recipient: ":"Original assignee: ")+a.recipient_name:null,a.assignment_review_on?"Review: "+date(a.assignment_review_on):null,a.assignment_planned_return_on?"Planned return: "+date(a.assignment_planned_return_on):a.recipient_name?"No planned return date":null,a.review_due?"REVIEW DUE":null,a.return_overdue?"RETURN OVERDUE":null,a.acceptance_expired?"ACCEPTANCE EXPIRED — physical recovery required":null,a.holder_profile_active===false?"Holder Employee/profile inactive — custodian follow-up":null].filter(Boolean).join(" · ");};
  const assignmentDetail = row => {const a=row.assignment;return !a?"":'<div class="alert alert-info">'+escape(assignmentText(row))+'<p>'+escape(a.assignment_issue_condition||"")+'</p><p>'+escape(a.assignment_return_request_reason||"")+'</p>'+(a.assignment_decision_reason?'<p>'+escape(a.assignment_decision+" · "+a.assignment_decision_reason)+'</p>':'')+(a.assignment_acceptance_due_on&&row.loan?.status==="Awaiting Assignment Acceptance"?'<strong>'+escape("Issuer remains accountable until the named Employee scans and accepts. Accept by "+date(a.assignment_acceptance_due_on))+'</strong>':'')+(a.reviewed_by_name?'<p>'+escape("Last review: "+a.reviewed_by_name+" · "+date(a.assignment_last_review_on)+" · "+a.assignment_last_review_note)+'</p>':'')+(row.loan?.status==="Awaiting Assignment Recovery"?'<strong>Rejected or expired issue remains reserved until an authorised receiver confirms physical recovery.</strong>':'')+'</div>';};
  const handoverText = row => !row.handover ? "" : row.handover.name ? "Shift Handover "+row.handover.name+" · "+row.handover.from_name+" → "+row.handover.to_name+" · "+(row.handover.expired?"EXPIRED — awaiting resolution":"Accept by "+date(row.handover.expires_on)) : "Shift Handover pending";
  const activity = row => (row.loan?.issued_on?'<span>'+escape("Checked out: "+date(row.loan.issued_on))+'</span>':"")+
   (row.last_action?.event_type?'<span>'+escape("Latest: "+row.last_action.event_type+" · "+date(row.last_action.occurred_on))+'</span>':"");
  const buttons = (rows, key, label) => rows.map((row,index)=>'<button type="button" class="btn btn-default" data-'+key+'="'+escape(index)+'">'+escape((index+1)+". "+label(row))+'</button>').join("");
  function paintList() {
   if (!valid()) return;
   const oldScroll = body.find(".cfg-custody-panel")[0]?.scrollTop || 0, pageRows = state.rows.slice(state.page*10,state.page*10+10);
   body.html('<div class="cfg-custody-panel"><label>View <select class="form-control" data-custody-mode>'+MODES.map(m=>'<option '+(m===state.mode?'selected':'')+'>'+escape(m)+'</option>').join("")+'</select></label>'+
    '<div class="cfg-custody-filters"><label>Company <input class="form-control" data-custody-company value="'+escape(state.company||"")+'" placeholder="Exact Company or blank"></label><label>Home Return Point <input class="form-control" data-custody-point value="'+escape(state.home_point||"")+'" placeholder="Exact point or blank"></label><button class="btn btn-default" data-custody-filter>Apply Filters</button><button class="btn btn-default" data-custody-camera>Scan with Camera</button></div>'+
    '<p>'+escape(state.rows.length+" authorized items · "+(state.incoming||0)+" incoming handovers · "+(state.assignments||0)+" assignments awaiting you · "+(state.timezone||"site time"))+'</p><div class="cfg-custody-items">'+(pageRows.length?pageRows.map((row,index)=>'<button type="button" class="btn btn-default cfg-custody-item" data-item-index="'+index+'"><strong>'+escape((index+1)+". "+row.item_reference+" · "+row.display_name)+'</strong><span>'+escape(row.card_type+" · "+row.availability+(row.overdue?" · OVERDUE":""))+'</span><span>'+escape(row.loan?.holder_name?"Holder: "+row.loan.holder_name:row.own_loan?"Your loan":"")+'</span><span>'+escape(row.home_point+(row.assignment?"":" · "+date(row.due_on)))+'</span>'+activity(row)+'<span>'+escape(handoverText(row))+'</span><span>'+escape(assignmentText(row))+'</span></button>').join(""):'<p>No authorized items in this view. Scan an eligible item or select Available Items.</p>')+'</div><p>Page '+(state.page+1)+' / '+Math.max(1,Math.ceil(state.rows.length/10))+'</p><button class="btn btn-default" data-custody-prev>Previous</button><button class="btn btn-default" data-custody-next>Next</button><button class="btn btn-default" data-custody-readback>Check Last Request</button></div>');
   body.find("[data-item-index]").on("click",e=>showItem(pageRows[Number(e.currentTarget.dataset.itemIndex)].item));
   body.find("[data-custody-mode]").on("change",e=>{state.mode=e.currentTarget.value;state.page=0;browse(false);});
   body.find("[data-custody-filter]").on("click",()=>{state.company=body.find("[data-custody-company]")[0].value.trim();state.home_point=body.find("[data-custody-point]")[0].value.trim();state.page=0;browse(false);});
   body.find("[data-custody-prev]").on("click",()=>page(-1));body.find("[data-custody-next]").on("click",()=>page(1));
   body.find("[data-custody-camera]").on("click",camera);body.find("[data-custody-readback]").on("click",readBack);
   body.find(".cfg-custody-panel")[0].scrollTop=oldScroll;
  }
  function page(delta) {state.page=Math.min(Math.max(0,state.page+delta),Math.max(0,Math.ceil(state.rows.length/10)-1));paintList();focus();}
  async function browse(automatic=false) {
   if (!valid() || state.child || state.busy) return;
   const epoch=++state.epoch;state.view="list";state.context=null;state.busy=true;
   try {
    const result=await call("list_items",{mode:state.mode,company:state.company||null,home_point:state.home_point||null});
    if(epoch!==state.epoch||state.child)return;
    state.rows=result.rows;state.timezone=result.timezone;state.incoming=result.incoming_count||0;state.assignments=result.assignment_count||0;state.page=Math.min(state.page,Math.max(0,Math.ceil(state.rows.length/10)-1));
    paintList();status(pending(employee)?"An earlier submission needs a result check. Use Check Last Request before another action.":"Scan a permanent item QR, or choose an item. Scanning alone changes nothing.");
   } catch(error) {status(errorText(error),true);} finally {state.busy=false;drainScan();if(!automatic)focus();}
  }
  function paintItem() {
   const c=state.context;if(!valid()||!c)return;
   dialog.set_title("Take & Return · "+escape(c.item_reference));
   const permitted=Object.keys(LABELS).filter(action=>c.actions[action]);state.actionChoices=permitted;
   body.html('<div class="cfg-custody-panel"><h3>'+escape(c.item_reference+" · "+c.display_name)+'</h3><p><strong>'+escape(c.card_type+" · "+c.availability+(c.overdue?" · OVERDUE":""))+'</strong></p><p>Home: '+escape(c.home_point)+(c.assignment?'':' · Due: '+escape(date(c.due_on)))+'</p><p>'+activity(c)+'</p>'+
    (c.return_notice?'<p class="alert alert-info" role="status">'+escape(c.return_notice)+'</p>':"")+
    (c.loan?'<p>Holder: <strong>'+escape(c.loan.holder_name)+'</strong> · Issued by '+escape(c.loan.issuer_name)+' · '+escape(date(c.loan.issued_on))+'</p><p>Loan: '+escape(c.loan.name)+' · '+escape(c.loan.return_policy)+'</p>':'<p>'+escape(c.availability==="On Loan"||c.availability==="Awaiting Return Confirmation"?"Holder details are restricted to the assigned person and authorized custodians/supervisors.":"")+'</p>')+
    assignmentDetail(c)+
    (c.handover?'<div class="alert alert-info">'+escape(handoverText(c))+'<p>'+escape(c.handover.condition_note||'')+'</p><p>'+escape(c.handover.handover_reference||'')+'</p><strong>The current holder remains responsible until the named recipient accepts the physical item.</strong></div>':'')+
    (c.hold_kind?'<div class="alert alert-warning">'+escape(c.hold_kind+" · "+(c.hold_reason||"Office review required"))+'</div>':'')+
    '<div class="cfg-custody-actions">'+buttons(permitted,"custody-action",action=>LABELS[action])+'</div><hr><button class="btn btn-default" data-custody-browse>My Open Loans</button><button class="btn btn-default" data-custody-assigned>My Assigned Items</button><button class="btn btn-default" data-custody-assignment-inbox>Assignments Awaiting Me</button><button class="btn btn-default" data-custody-incoming>Incoming Handovers</button><button class="btn btn-default" data-custody-history>History</button><button class="btn btn-default" data-custody-camera>Scan with Camera</button><button class="btn btn-default" data-custody-readback>Check Last Request</button></div>');
   body.find("[data-custody-action]").on("click",e=>openAction(permitted[Number(e.currentTarget.dataset.custodyAction)]));
   body.find("[data-custody-browse]").on("click",()=>{state.mode="My Open Loans";browse(false);});
   body.find("[data-custody-assigned]").on("click",()=>{state.mode="My Assigned Items";browse(false);});
   body.find("[data-custody-assignment-inbox]").on("click",()=>{state.mode="Assignments Awaiting Me";browse(false);});
   body.find("[data-custody-incoming]").on("click",()=>{state.mode="Incoming Handovers";browse(false);});
   body.find("[data-custody-history]").on("click",showHistory);body.find("[data-custody-camera]").on("click",camera);body.find("[data-custody-readback]").on("click",readBack);
  }
  async function showItem(item, scanValue=null) {
   if(!valid()||state.child||state.busy)return;
   const epoch=++state.epoch;state.busy=true;
   try {const c=await call("context",scanValue?{scan_value:scanValue}:{item_name:item});if(epoch!==state.epoch)return;state.context=c;state.view="item";paintItem();status("Review the item and named person, then choose and confirm an action.");}
   catch(error){status(errorText(error),true);}finally{state.busy=false;drainScan();focus();}
  }
  async function showHistory() {
   if(!state.context||state.busy)return;state.busy=true;
   try {const rows=await call("history",{item_name:state.context.item});state.view="history";
    body.html('<div class="cfg-custody-panel"><h3>Authorized Custody History</h3>'+rows.map(row=>'<article><strong>'+escape(row.event_type+" · "+row.card_type)+'</strong><p>'+escape(date(row.occurred_on)+" · "+(row.actor_name||"Office setup")+" · "+(row.loan||"Item setup"))+'</p><p>'+escape(row.holder_name?"Holder: "+row.holder_name+" · Issuer: "+row.issuer_name:"")+'</p><p>'+escape(row.accepted_by_name?"Accepted by: "+row.accepted_by_name+" · Hand-in: "+(row.handed_in_name||"Unknown / not recorded"):"")+'</p><p>'+escape((row.previous_state||"")+" → "+row.new_state)+'</p><p>'+escape(row.reason||"")+'</p><p>'+escape([row.handover_request,row.details?.from_employee?row.details.from_employee+" → "+row.details.to_employee:null,row.details?.condition_note,row.details?.handover_reference,row.details?.assignment_recipient,row.details?.assignment_decision,row.details?.unaccepted_disposition,row.details?.review_on?"Review: "+date(row.details.review_on):null,row.details?.planned_return_on?"Planned return: "+date(row.details.planned_return_on):null].filter(Boolean).join(" · "))+'</p></article>').join("")+'<button class="btn btn-default" data-custody-back>Back to Item</button></div>');
    body.find("[data-custody-back]").on("click",()=>{state.view="item";paintItem();focus();});
   }catch(error){status(errorText(error),true);}finally{state.busy=false;drainScan();focus();}
  }
  async function readBack() {
   const ref=pending(employee);if(!ref){status("No unresolved custody request is saved in this browser.");return;}
   if(state.busy)return;state.busy=true;
   try {const result=await call("receipt",{item_name:ref.item,request_token:ref.request_token});
    state.context=result.current;state.view="item";paintItem();
    if(result.state==="Recorded") {forget(employee,ref.request_token);status("Original result: "+LABELS[result.receipt.action]+" · "+(result.receipt.handover_status||result.receipt.loan_status)+". The item below shows current custody.");}
    else {status("No committed result was found. Review the current custody below before beginning a fresh confirmation.",true);
     body.append('<button class="btn btn-warning" data-custody-clear-pending>I reviewed the current item — allow a fresh confirmation</button>');
     body.find("[data-custody-clear-pending]").on("click",()=>{forget(employee,ref.request_token);paintItem();status("Current state reviewed. Choose an action only if physical custody agrees.");});}
   }catch(error){status(errorText(error),true);}finally{state.busy=false;drainScan();focus();}
  }
  function camera() {
   if(!root.frappe.ui.Scanner){status("Camera scanning is unavailable. Use the scanner input.",true);return;}
   new root.frappe.ui.Scanner({dialog:true,multiple:false,on_scan:data=>scan(String(data?.decodedText||""))});
  }
  async function openAction(action) {
   if(state.busy||state.queuedItemScan){status("Wait for the current item scan to finish before choosing an action.",true);return;}
   const c=state.context;if(!valid()||state.child||!c||!c.actions[action]){status("Scan one eligible item before selecting this action.",true);return;}
   if(pending(employee)){status("Check the previous request's result before starting another custody action.",true);return;}
   state.busy=true;const fields=[{fieldname:"custody_status",fieldtype:"HTML",options:'<p>'+escape(LABELS[action]+" · "+c.item_reference+" · "+c.card_type)+'</p><p>'+escape("Home: "+c.home_point+(c.loan?" · Current holder: "+c.loan.holder_name:""))+'</p>'}];
   const peopleField=async(name,label,purpose,reqd=false)=>{const options=await call("people",{item_name:c.item,purpose});fields.push({fieldname:name,label,fieldtype:"Select",options:[{value:"",label:reqd?"Choose one Employee":"Unknown / not recorded"},...options.map(r=>({value:r.value,label:escape(r.label)}))],reqd:!!reqd,default:purpose==="borrower"&&options.some(r=>r.value===employee)?employee:""});};
   try {
    if(action==="take") {
     if(c.can_issue)await peopleField("borrower","Named Borrower","borrower",true);
     else fields.push({fieldname:"borrower",label:"Borrower — signed-in Employee",fieldtype:"Data",default:employee,read_only:1});
    }
    if(action==="issue_assignment") {
     await peopleField("recipient","Named Assignee","assignment_recipient",true);
     fields.push({fieldname:"review_on",label:"Review Due",fieldtype:"Datetime",default:c.assignment.defaults.review_on,reqd:1},{fieldname:"planned_return_on",label:"Planned Return By (optional)",fieldtype:"Datetime"},{fieldname:"condition_note",label:"Issue Condition / Included Accessories",fieldtype:"Small Text",reqd:1});
    }
    if(["review_assignment","change_assignment_dates"].includes(action))fields.push({fieldname:"review_on",label:action==="review_assignment"?"Next Review Due":"Corrected Review Due",fieldtype:"Datetime",default:action==="review_assignment"?c.assignment.next_review_default_on:c.assignment.assignment_review_on,reqd:1});
    if(action==="change_assignment_dates")fields.push({fieldname:"planned_return_on",label:"Planned Return By — blank removes date",fieldtype:"Datetime",default:c.assignment.assignment_planned_return_on});
    if(action==="clear_assignment")fields.push({fieldname:"unaccepted_disposition",label:"Physical Recovery",fieldtype:"Select",options:["","Never Handed Out","Physically Received Back"],reqd:1});
    if(["clear_assignment","receive_assignment"].includes(action))fields.push({fieldname:"condition_note",label:"Received-back Condition / Accessories",fieldtype:"Small Text",reqd:1},{fieldname:"physical_verified",label:action==="receive_assignment"?"I physically received and checked this item":"I physically checked this item is back or was never handed out",fieldtype:"Check",reqd:1});
    if(action==="receive_assignment")await peopleField("handed_in_by","Known Hand-in Employee (optional)","handed_in_by");
    if(action==="propose_handover") {
     await peopleField("recipient","Named Incoming Employee","handover_recipient",true);
     fields.push({fieldname:"condition_note",label:"Condition / Handover Notes (optional)",fieldtype:"Small Text"},{fieldname:"handover_reference",label:"Shift / Vehicle / Station Reference (optional)",fieldtype:"Data"});
    }
    if(["accept_handover","reject_handover","cancel_handover","expire_handover"].includes(action))fields.push({fieldname:"handover_request",label:"Exact Handover Request",fieldtype:"Data",default:c.handover.name,read_only:1});
    if(["accept_handover","accept_assignment"].includes(action))fields.push({fieldname:"item_scan",label:"Scan This Item’s Permanent QR",fieldtype:"Data",reqd:1},{fieldname:"physical_verified",label:"I physically received and checked this item",fieldtype:"Check",reqd:1});
    if(action==="return") {
     if(c.can_receive)await peopleField("handed_in_by","Known Hand-in Employee (optional)","handed_in_by");
     else if(c.loan.require_home_scan)fields.push({fieldname:"location_scan",label:"Scan Saved Home Location Card",fieldtype:"Data",reqd:1});
    }
    if(["lost","damaged","recover","correct_due","reassign_custodian","reject_handover","cancel_handover","reject_assignment","cancel_assignment","clear_assignment","review_assignment","change_assignment_dates","request_assignment_return"].includes(action))fields.push({fieldname:"reason",label:"Reason",fieldtype:"Small Text",reqd:1});
    if(action==="recover") {
     fields.push({fieldname:"physical_verified",label:"I physically verified the item and its condition",fieldtype:"Check",reqd:1});
     if(c.loan){fields.push({fieldname:"loan_disposition",label:"Existing Loan",fieldtype:"Select",options:["","Keep Current Loan",...(c.can_receive&&c.card_type!=="Employee Assignment"?["Confirm Physical Return"]:[])],reqd:1});if(c.can_receive&&c.card_type!=="Employee Assignment")await peopleField("handed_in_by","Known Hand-in Employee (optional)","handed_in_by");}
    }
    if(action==="correct_due")fields.push({fieldname:"due_on",label:"Corrected Due By — blank removes deadline",fieldtype:"Datetime",default:c.due_on});
    if(action==="reassign_custodian")await peopleField("custodian_employee","Replacement Named Custodian","custodian",true);
   }catch(error){status(errorText(error),true);state.busy=false;return;}
   state.busy=false;if(!valid())return;
   const controls=fields.filter(f=>f.fieldtype!=="HTML"&&!f.read_only);let selected=null,choicePage=0,sending=false,verifying=false,scanError="",original=null;
   fields.push({fieldname:"custody_choices",fieldtype:"HTML"},{fieldname:"custody_scan",label:"Confirmation Scanner",fieldtype:"Data",description:"CFG:SELECT:1–10 chooses fields/values; CUSTODY_FIELDS returns to fields; CONFIRM submits; CANCEL closes."});
   const child=new root.frappe.ui.Dialog({title:LABELS[action],fields,primary_action_label:action==="take"?"Confirm Take — item in hand":action==="return"?"Confirm Physical Return":LABELS[action],primary_action:submit});
   state.child=child;child.$wrapper.addClass("cfg-custody-confirmation");
   const childStatus=text=>{if(valid()&&state.child===child)child.get_field("custody_status").$wrapper.text(text);};
   const childFocus=()=>root.setTimeout(()=>{if(valid()&&state.child===child&&!sending)child.get_field("custody_scan").$input[0]?.focus({preventScroll:true});},0);
   const optionsFor=field=>field.fieldtype==="Check"?[{value:1,label:"Yes"},{value:0,label:"No"}]:field.fieldtype==="Select"?(Array.isArray(field.options)?field.options:String(field.options).split("\n")).map(r=>typeof r==="string"?{value:r,label:r||"Blank"}:r):[];
   function choices() {
    const rows=selected?optionsFor(selected):controls.map(f=>({value:f.fieldname,label:f.label}));
    child.get_field("custody_choices").$wrapper.html('<div class="cfg-custody-choices">'+escape(selected?"Input: "+selected.label:"Choose an input field")+'<ol>'+rows.slice(choicePage*10,choicePage*10+10).map(r=>'<li>'+escape(r.label)+'</li>').join("")+'</ol><small>'+escape(selected&&!rows.length?"Scan the value and Enter; then CONFIRM or CUSTODY_FIELDS.":"Scan CFG:SELECT:1–10. NEXT_MATERIALS / PREVIOUS_MATERIALS changes the choice page.")+'</small></div>');
   }
   function setField(field,value){if(!valid()||state.child!==child||sending||original)return;child.set_value(field.fieldname,value);selected=null;choicePage=0;choices();childFocus();}
   async function verifyIdentity(raw){
    const itemField=controls.find(f=>f.fieldname==="item_scan"),homeField=controls.find(f=>f.fieldname==="location_scan");
    verifying=true;childStatus("Checking the scanned identity for this exact item and loan…");
    try{
     const result=await call("scan_confirmation",{item_name:c.item,action,expected_revision:c.state_revision,expected_loan:c.loan?.name||"",scan_value:raw});
     if(!valid()||state.child!==child||original||sending)return;
     scanError="";
     if(result.kind==="Item"){
      if(itemField){setField(itemField,result.value);childStatus("Item QR verified. Confirm physical receipt, then scan CONFIRM.");}
      else childStatus("Item "+result.item_reference+" recognised. "+(homeField?"Scan its saved home Location Card, then CONFIRM.":"Review this item and scan CONFIRM; custody has not changed."));
     }else if(result.kind==="Location"&&homeField){setField(homeField,result.value);childStatus("Saved home Location Card verified. Scan CONFIRM to record the return.");}
     else{scanError="This identity is not an input for this confirmation.";childStatus(scanError);}
    }catch(error){
     if(!valid()||state.child!==child)return;
     scanError=errorText(error);for(const f of [itemField,homeField].filter(Boolean))child.set_value(f.fieldname,"");childStatus(scanError+" Scan the correct identity, or CANCEL. Nothing was submitted.");
    }finally{verifying=false;childFocus();}
   }
   async function command(raw) {
    if(!valid()||state.child!==child)return;
    raw=normalizeScan(raw);const upper=raw.toUpperCase();
    if(upper==="CFG:CMD:CANCEL"){child.hide();return;}
    if(upper==="CFG:CMD:CUSTODY_READBACK"){child.hide();await readBack();return;}
    if(verifying){childStatus("Scan verification is still running. Wait for its result before confirming.");return;}
    if(upper==="CFG:CMD:CONFIRM"||upper==="CFG:CMD:CUSTODY_RETRY"){await submit();return;}
    if(sending||original){childStatus("Retry the original submission or read back its result; its inputs are frozen.");childFocus();return;}
    if(upper==="CFG:CMD:CUSTODY_FIELDS"){selected=null;choicePage=0;choices();childFocus();return;}
    if(upper==="CFG:CMD:CUSTODY_CLEAR_FIELD"&&selected){setField(selected,selected.fieldtype==="Check"?0:"");return;}
    if(["CFG:CMD:NEXT_MATERIALS","CFG:CMD:PREVIOUS_MATERIALS"].includes(upper)){
     const length=selected?optionsFor(selected).length:controls.length;choicePage=Math.max(0,Math.min(Math.max(0,Math.ceil(length/10)-1),choicePage+(upper.includes("PREVIOUS")?-1:1)));choices();childFocus();return;}
    const choice=upper.match(/^CFG:SELECT:([1-9]|10)$/);
    if(choice){const index=choicePage*10+Number(choice[1])-1;
     if(!selected){selected=controls[index]||null;choicePage=0;choices();}
     else{const option=optionsFor(selected)[index];if(option)setField(selected,option.value);}childFocus();return;}
    const homeField=controls.find(f=>f.fieldname==="location_scan");
    if(isScan(raw)||(homeField&&(!selected||selected.fieldname==="location_scan"||isIdentity(raw)))){await verifyIdentity(raw);return;}
    if(isIdentity(raw)&&!selected){childStatus("Scan the custody Item QR or select an input before scanning this barcode.");childFocus();return;}
    if(selected){const options=optionsFor(selected);if(options.length){const option=options.find(r=>String(r.value)===raw);if(option)setField(selected,option.value);else childStatus("Choose one of the listed values.");}
     else if(isScan(raw)&&!["location_scan","item_scan"].includes(selected.fieldname))childStatus("An item QR is not a value for this field.");
     else setField(selected,raw);
    }else childStatus("Choose an input with CFG:SELECT:1–10, or scan CONFIRM / CANCEL.");childFocus();
   }
   async function submit() {
    if(!valid()||state.child!==child||sending)return;
    if(verifying||scanError){childStatus(verifying?"Wait for scan verification before confirming.":scanError+" Scan the correct identity, or CANCEL.");return;}
    if(!original){const values=child.get_values();if(!values){childFocus();return;}const clean={};for(const f of fields)if(!["HTML"].includes(f.fieldtype)&&!["custody_scan"].includes(f.fieldname)&&values[f.fieldname]!==undefined)clean[f.fieldname]=values[f.fieldname];
     original={item_name:c.item,action,expected_revision:c.state_revision,expected_loan:c.loan?.name||"",request_token:id(),values:clean};
     root.localStorage.setItem(pendingKey(employee),JSON.stringify({item:c.item,action,request_token:original.request_token}));
     for(const f of controls){child.get_field(f.fieldname).$input?.prop("disabled",true);}
    }
    sending=true;childStatus("Confirming exact custody. Keep this dialog open while the result is checked.");
    try {const result=await call("perform",original);forget(employee,original.request_token);if(!valid())return;
     if(state.child!==child){status("The earlier confirmation was recorded. Refresh the item to review its current custody.");return;}
     state.context=result.current;state.view="item";child.hide();paintItem();status((result.replayed?"Original result recovered. ":"Recorded. ")+LABELS[action]+" · "+(result.receipt.handover_status||result.receipt.state)+". Physical custody must agree with the current item shown.");}
    catch(error){if(!valid())return;const type=(error?.responseJSON||error)?.exc_type;
     if(["PermissionError","ValidationError","ValueError","DoesNotExistError"].includes(type)){forget(employee,original.request_token);childStatus(errorText(error)+" Close this confirmation and refresh the item before trying again.");}
     else childStatus(errorText(error)+" Outcome is uncertain. Retry the ORIGINAL request with CONFIRM, or close and use Check Last Request.");
    }finally{sending=false;childFocus();}
   }
   child.get_field("custody_scan").$input.on("keydown.cfg_custody",event=>{if(event.key==="Enter"){event.preventDefault();const raw=event.target.value;event.target.value="";command(raw);}});
   for(const f of controls.filter(f=>["item_scan","location_scan"].includes(f.fieldname))){
    const input=child.get_field(f.fieldname).$input;
    input.on("input.cfg_custody",()=>{if(!verifying&&!original)scanError="";});
    input.on("keydown.cfg_custody",event=>{if(event.key==="Enter"){event.preventDefault();event.stopPropagation();command(event.target.value);}});
   }
   state.childScan=command;
   child.$wrapper.one("hidden.bs.modal.cfg_custody",()=>{if(state.child===child){state.child=null;state.childScan=null;}child.$wrapper[0].replaceChildren();child.$wrapper[0].remove();drainScan();focus();});
   child.show();choices();childFocus();
  }
  async function scan(raw) {
   if(!valid())return;state.lastInput=Date.now();raw=normalizeScan(raw);
   if(state.child&&state.childScan){await state.childScan(raw);return;}
   if(isScan(raw)&&state.busy){
    if(state.view==="list"&&!state.queuedItemScan){state.queuedItemScan=raw;status("Item QR received. It will open when the current lookup finishes.");}
    else status("An item lookup is in progress. Wait for its result before another scan.",true);
    return;
   }
   if(isScan(raw)){await showItem(null,raw);return;}
   const command=raw.toUpperCase().replace(/^CFG:CMD:/,"");
   if(command==="CANCEL"){dialog.hide();return;}
   if(command==="CUSTODY_OPEN"||command==="CUSTODY_MY_LOANS"){state.mode="My Open Loans";await browse(false);return;}
   const assignmentModes={CUSTODY_ASSIGN_MY:"My Assigned Items",CUSTODY_ASSIGN_INBOX:"Assignments Awaiting Me",CUSTODY_ASSIGN_ACTIVE:"Active Assignments",CUSTODY_ASSIGN_REVIEWS:"Review Due",CUSTODY_ASSIGN_OVERDUE:"Return Overdue"};
   if(assignmentModes[command]){state.mode=assignmentModes[command];await browse(false);return;}
   if(command==="CUSTODY_HANDOVER_INCOMING"){state.mode="Incoming Handovers";await browse(false);return;}
   if(command==="CUSTODY_READBACK"){await readBack();return;}
   if(command==="CUSTODY_HISTORY"){await showHistory();return;}
   if(COMMANDS[command]){await openAction(COMMANDS[command]);return;}
   if(command==="NEXT_MATERIALS"||command==="PREVIOUS_MATERIALS"){page(command==="NEXT_MATERIALS"?1:-1);return;}
   const choice=raw.toUpperCase().match(/^CFG:SELECT:([1-9]|10)$/);
   if(choice){const index=Number(choice[1])-1;if(state.view==="list"){const row=state.rows[state.page*10+index];if(row)await showItem(row.item);}else if(state.view==="item"){const action=state.actionChoices[index];if(action)await openAction(action);}return;}
   status("Scan the permanent Take & Return QR, or choose a listed item/action.",true);focus();
  }
  dialog.get_field("custody_scan").$input.on("keydown.cfg_custody",event=>{state.lastInput=Date.now();if(event.key==="Enter"){event.preventDefault();const raw=event.target.value;event.target.value="";scan(raw);}});
  const identityChanged=event=>{if((!event||event.key===SESSION||event.key===null)&&!valid())dialog.hide();};
  root.addEventListener("storage",identityChanged);
  const identityTimer=root.setInterval(()=>identityChanged(),1000);
  dialog.$wrapper.addClass("cfg-custody-dialog").one("hidden.bs.modal.cfg_custody",()=>{state.closed=true;state.epoch++;state.queuedItemScan=null;root.clearInterval(timer);root.clearInterval(identityTimer);root.removeEventListener("storage",identityChanged);state.child?.hide();state.childScan=null;state.rows=[];state.context=null;dialog.$wrapper[0].replaceChildren();dialog.$wrapper[0].remove();if(active?.dialog===dialog)active=null;if(env.token()===token&&env.employee()===employee)env.focus?.();});
  const timer=root.setInterval(()=>{if(!valid()){dialog.hide();return;}const anotherModal=[...root.document.querySelectorAll(".modal")].some(el=>el!==dialog.$wrapper[0]&&el.getClientRects().length);if(!root.document.hidden&&!anotherModal&&state.view==="list"&&!state.child&&!state.busy&&Date.now()-state.lastInput>2000&&!dialog.get_field("custody_scan").get_value()&&!body.find("input:focus,select:focus,textarea:focus").length)browse(true);},10000);
  active={dialog,token,valid,scan,state};dialog.show();
  if(initial.scan)await scan(initial.scan);else await browse(false);
  return active;
 }
 async function forwardScan(raw){if(!active?.valid())return false;await active.scan(raw);return true;}
 const exported={open,isScan,normalizeScan,forwardScan,pendingKey,commands:COMMANDS,modes:MODES};
 root.cfg_custody=exported;
 if(typeof module!=="undefined"&&module.exports)module.exports=exported;
})(typeof globalThis!=="undefined"?globalThis:window);
