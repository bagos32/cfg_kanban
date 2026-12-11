/* Paired Take & Return UI. Identity stays in cookies; confirmations stay in memory. */
(function(root){
 'use strict';
 const labels={take:'Take',report_return:'Report Returned',return:'Confirm Return',lost:'Mark Lost / Missing',damaged:'Mark Damaged',recover:'Found / Return to Service',correct_due:'Correct Due Time',reassign_custodian:'Reassign Loan Custodian',propose_handover:'Propose Shift Handover',accept_handover:'Accept Shift Handover',reject_handover:'Reject Shift Handover',cancel_handover:'Cancel Shift Handover',expire_handover:'Record Handover Expiry',issue_assignment:"Issue Employee Assignment",accept_assignment:"Accept Employee Assignment",reject_assignment:"Reject Employee Assignment",cancel_assignment:"Cancel Assignment Issue",expire_assignment:"Record Assignment Expiry",clear_assignment:"Recover Unaccepted Assignment",review_assignment:"Record Assignment Review",change_assignment_dates:"Correct Assignment Dates",request_assignment_return:"Request Assignment Return",receive_assignment:"Receive Assigned Item"};
 const modes=["My Open Loans", "My Assigned Items", "Assignments Awaiting Me", "Active Assignments", "Review Due", "Return Overdue", "Incoming Handovers", "Pending Handovers", "Available Items", "Open Loans", "Overdue", "Awaiting Return Confirmation", "Unavailable"];
 function create(env){
  const {content,text,button,op,control}=env;
  let generation=0;
  const current=()=>({generation:++generation,identity:env.identity()});
  const valid=stamp=>stamp.generation===generation&&stamp.identity===env.identity()&&env.visible();
  const date=value=>value||'No deadline';
  function open(values={}){env.context({custody:true,...values});return render();}
  function navigation(){content.append(button('My Open Loans',()=>open()),button('My Assigned Items',()=>open({custody_mode:'My Assigned Items'})),button('Assignments Awaiting Me',()=>open({custody_mode:'Assignments Awaiting Me'})),button('Incoming Handovers',()=>open({custody_mode:'Incoming Handovers'})),button('Recent custody requests',()=>open({custody_requests:true})),button('Back to My Tasks',env.back));}
  function assignmentText(row){const a=row.assignment;return !a?'':[a.recipient_name?(row.loan?.status==='Awaiting Assignment Acceptance'||row.loan?.status==='Awaiting Assignment Recovery'?'Named recipient: ':'Original assignee: ')+a.recipient_name:null,a.assignment_review_on?'Review: '+date(a.assignment_review_on):null,a.assignment_planned_return_on?'Planned return: '+date(a.assignment_planned_return_on):a.recipient_name?'No planned return date':null,a.review_due?'REVIEW DUE':null,a.return_overdue?'RETURN OVERDUE':null,a.acceptance_expired?'ACCEPTANCE EXPIRED — physical recovery required':null,a.holder_profile_active===false?'Holder Employee/profile inactive — custodian follow-up':null].filter(Boolean).join(' · ');}
  function handoverText(row){return !row.handover?'':row.handover.name?'Shift Handover '+row.handover.name+' · '+row.handover.from_name+' → '+row.handover.to_name+' · '+(row.handover.expired?'EXPIRED — awaiting resolution':'Accept by '+date(row.handover.expires_on)):'Shift Handover pending';}
  function paint(row){
   text(content,'h2',row.item_reference+' · '+row.display_name);
   text(content,'p',row.card_type+' · '+row.availability+(row.overdue?' · OVERDUE':''));
   text(content,'p','Company: '+row.company+' · Home: '+row.home_point+(row.assignment?'':' · Due: '+date(row.due_on)));
   if(row.loan){text(content,'p','Holder: '+row.loan.holder_name+' · Issued by: '+row.loan.issuer_name);text(content,'p','Loan: '+row.loan.name+' · '+row.loan.return_policy+' · Checked out: '+date(row.loan.issued_on));}
   else if(['On Loan','Awaiting Return Confirmation'].includes(row.availability))text(content,'small','Holder details are restricted to the assigned person and authorised custodians/supervisors.');
   if(row.return_notice)text(content,'p',row.return_notice,'alert');
   if(row.assignment){const a=row.assignment;text(content,'p',assignmentText(row));if(a.assignment_issue_condition)text(content,'p','Issue condition: '+a.assignment_issue_condition);if(a.assignment_decision_reason)text(content,'p',a.assignment_decision+' · '+a.assignment_decision_reason);if(a.assignment_return_request_reason)text(content,'p','Return request: '+a.assignment_return_request_reason);if(row.loan?.status==='Awaiting Assignment Acceptance')text(content,'strong','Issuer remains accountable until the named Employee scans and accepts. Accept by '+date(a.assignment_acceptance_due_on));if(row.loan?.status==='Awaiting Assignment Recovery')text(content,'strong','Physical recovery must be confirmed before this item is available again.');if(a.reviewed_by_name)text(content,'p','Last review: '+a.reviewed_by_name+' · '+date(a.assignment_last_review_on)+' · '+a.assignment_last_review_note);}
   if(row.handover){text(content,'p',handoverText(row));if(row.handover.condition_note)text(content,'p',row.handover.condition_note);if(row.handover.handover_reference)text(content,'p',row.handover.handover_reference);text(content,'strong','The current holder remains responsible until the named recipient accepts the physical item.');}
   if(row.hold_kind)text(content,'p',row.hold_kind+' · '+(row.hold_reason||'Office review required'));
   if(row.last_action?.event_type)text(content,'small','Latest: '+row.last_action.event_type+' · '+date(row.last_action.occurred_on));
  }
  async function list(){
   const stamp=current(),context=env.state(),mode=modes.includes(context.custody_mode)?context.custody_mode:modes[0];
   const result=await op('custody_list',{company:env.company(),mode,home_point:context.custody_point||null});if(!valid(stamp))return;
   env.clear();env.form(null);text(content,'h2','Take & Return');text(content,'p','Scan the permanent item QR. Scanning reads custody; every Take or Return requires a separate confirmation.');
   const select=control(content,{fieldname:'custody_mode',label:'View',fieldtype:'Select',options:modes,default:mode},{});
   select.input.onchange=()=>env.run(()=>open({custody_mode:select.value(),custody_point:point.value().trim()}));
   const point=control(content,{fieldname:'custody_point',label:'Home Return Point filter — exact value',default:context.custody_point||''},{});
   content.append(button('Apply custody filter',()=>open({custody_mode:select.value(),custody_point:point.value().trim()})),button('Refresh custody',list));
   const scan=control(content,{fieldname:'custody_scan',label:'Permanent item QR'},{});
   const lookup=()=>item(null,scan.value().trim());
   scan.input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();env.run(lookup);}};
   content.append(button('Find custody item',lookup),button('Scan custody QR',()=>env.camera(value=>item(null,value))));
   text(content,'small',result.rows.length+' authorised items · '+(result.incoming_count||0)+' incoming handovers · '+(result.assignment_count||0)+' assignments awaiting you · '+result.timezone);
   for(const row of result.rows){const a=document.createElement('article');a.className=row.overdue?'overdue':row.availability==='Unavailable'?'warning':'';
    text(a,'h3',row.item_reference+' · '+row.display_name);text(a,'p',row.card_type+' · '+row.availability+(row.overdue?' · OVERDUE':''));
    if(row.loan)text(a,'p','Holder: '+row.loan.holder_name+' · Checked out: '+date(row.loan.issued_on));
    if(row.handover)text(a,'p',handoverText(row));if(row.assignment)text(a,'p',assignmentText(row));
    text(a,'p',(row.assignment?'':'Due: '+date(row.due_on)+' · ')+'Home: '+row.home_point);a.append(button('Open '+row.item_reference,()=>item(row.item)));content.append(a);}
   if(!result.rows.length)text(content,'p','No authorised items in this view. Choose Available Items or scan an eligible item. Custodians receive through Open Loans or Awaiting Return Confirmation.');
   navigation();
  }
  async function item(name,scan=null){
   const stamp=current(),args={company:env.company(),...(scan?{scan_value:scan}:{item_name:name})};
   const row=await op('custody_context',args);if(!valid(stamp))return;
   env.context({custody:true,custody_item:row.item});env.form(null);env.clear();paint(row);
   for(const [action,label]of Object.entries(labels))if(row.actions[action]&&env.operate())content.append(button(label,()=>confirm(row,action),action==='take'||action==='return'));
   content.append(button('Custody history',()=>history(row.item)),button('Refresh this item',()=>item(row.item)));navigation();
  }
  async function history(name){
   const stamp=current(),rows=await op('custody_history',{company:env.company(),item_name:name});if(!valid(stamp))return;
   env.clear();text(content,'h2','Authorised custody history');for(const row of rows){const a=document.createElement('article');text(a,'h3',row.event_type+' · '+row.card_type);text(a,'p',row.occurred_on+' · '+(row.actor_name||'Office setup')+' · '+(row.loan||'Item setup'));
    if(row.holder_name)text(a,'p','Holder: '+row.holder_name+' · Issuer: '+row.issuer_name);
    if(row.accepted_by_name)text(a,'p','Accepted by: '+row.accepted_by_name+' · Hand-in: '+(row.handed_in_name||'Unknown / not recorded'));
    if(row.handover_request)text(a,'p',[row.handover_request,row.details?.from_employee?row.details.from_employee+' → '+row.details.to_employee:null,row.details?.condition_note,row.details?.handover_reference,row.details?.assignment_recipient,row.details?.assignment_decision,row.details?.unaccepted_disposition,row.details?.review_on?"Review: "+date(row.details.review_on):null,row.details?.planned_return_on?"Planned return: "+date(row.details.planned_return_on):null].filter(Boolean).join(' · '));
    text(a,'p',(row.previous_state||'')+' → '+row.new_state);if(row.reason)text(a,'p',row.reason);content.append(a);}
   if(!rows.length)text(content,'p','No history is available within your current scope.');content.append(button('Back to custody item',()=>item(name)));navigation();
  }
  async function requests(){
   const stamp=current(),rows=await op('custody_requests',{company:env.company()});if(!valid(stamp))return;
   env.clear();env.form(null);text(content,'h2','Recent custody requests');text(content,'p','Requests from this paired device and Employee only. Reopening reads the original outcome and current custody; it never repeats the action.');
   for(const row of rows){const a=document.createElement('article');text(a,'h3',row.item_reference+' · '+row.action);text(a,'p',row.name+' · '+row.state+' · '+row.requested_on);a.append(button('Check '+row.name,()=>receipt(row.name)));content.append(a);}
   if(!rows.length)text(content,'p','No recent permitted custody confirmations from this device.');navigation();
  }
  async function receipt(job){
   const stamp=current(),result=await env.receipt(job);if(!valid(stamp))return;
   env.form(null);env.context({custody:true,custody_job:job});env.clear();text(content,'h2','Original custody result');
   text(content,'p',(labels[result.receipt.action]||result.receipt.action)+' · '+(result.receipt.handover_status||result.receipt.loan_status)+' · '+result.receipt.loan+' · '+result.receipt.occurred_on);
   text(content,'small','This is the original receipt. Current custody below may belong to a later loan.');paint(result.current);content.append(button('Open current custody',()=>item(result.current.item)));navigation();
  }
  async function confirm(row,action){
   const stamp=current();if(!env.operate()||!row.actions[action])throw Error('This custody action is not permitted');
   const definitions=[],selectPeople=async(fieldname,label,purpose,required=false)=>{const people=await op('custody_people',{company:env.company(),item_name:row.item,purpose});definitions.push({fieldname,label,fieldtype:'Select',options:people,reqd:required});};
   if(action==='take'&&row.can_issue)await selectPeople('borrower','Named Borrower','borrower',true);
   else if(action==='take')definitions.push({fieldname:'borrower',label:'Borrower — paired Employee',default:env.employee(),read_only:1});
   if(action==='issue_assignment'){await selectPeople('recipient','Named Assignee','assignment_recipient',true);definitions.push({fieldname:'review_on',label:'Review Due',fieldtype:'Datetime',default:row.assignment.defaults.review_on,reqd:1},{fieldname:'planned_return_on',label:'Planned Return By (optional)',fieldtype:'Datetime'},{fieldname:'condition_note',label:'Issue Condition / Included Accessories',fieldtype:'Small Text',reqd:1});}
   if(['review_assignment','change_assignment_dates'].includes(action))definitions.push({fieldname:'review_on',label:action==='review_assignment'?'Next Review Due':'Corrected Review Due',fieldtype:'Datetime',default:action==='review_assignment'?row.assignment.next_review_default_on:row.assignment.assignment_review_on,reqd:1});
   if(action==='change_assignment_dates')definitions.push({fieldname:'planned_return_on',label:'Planned Return By — blank removes date',fieldtype:'Datetime',default:row.assignment.assignment_planned_return_on});
   if(action==='clear_assignment')definitions.push({fieldname:'unaccepted_disposition',label:'Physical Recovery',fieldtype:'Select',options:['Never Handed Out','Physically Received Back'],reqd:1});
   if(['clear_assignment','receive_assignment'].includes(action))definitions.push({fieldname:'condition_note',label:'Received-back Condition / Accessories',fieldtype:'Small Text',reqd:1},{fieldname:'physical_verified',label:action==='receive_assignment'?'I physically received and checked this item':'I physically checked this item is back or was never handed out',fieldtype:'Check',reqd:1});
   if(action==='receive_assignment')await selectPeople('handed_in_by','Known Hand-in Employee (optional)','handed_in_by');
   if(action==='propose_handover'){await selectPeople('recipient','Named Incoming Employee','handover_recipient',true);definitions.push({fieldname:'condition_note',label:'Condition / Handover Notes (optional)',fieldtype:'Small Text'},{fieldname:'handover_reference',label:'Shift / Vehicle / Station Reference (optional)'});}
   if(['accept_handover','reject_handover','cancel_handover','expire_handover'].includes(action))definitions.push({fieldname:'handover_request',label:'Exact Handover Request',default:row.handover.name,read_only:1});
   if(['accept_handover','accept_assignment'].includes(action))definitions.push({fieldname:'item_scan',label:'Scan This Item’s Permanent QR',reqd:1},{fieldname:'physical_verified',label:'I physically received and checked this item',fieldtype:'Check',reqd:1});
   if(action==='return'){
    if(row.can_receive)await selectPeople('handed_in_by','Known Hand-in Employee (optional)','handed_in_by');
    else if(row.loan.require_home_scan)definitions.push({fieldname:'location_scan',label:'Scan Saved Home Location Card',reqd:1});
   }
   if(['lost','damaged','recover','correct_due','reassign_custodian','reject_handover','cancel_handover','reject_assignment','cancel_assignment','clear_assignment','review_assignment','change_assignment_dates','request_assignment_return'].includes(action))definitions.push({fieldname:'reason',label:'Reason',fieldtype:'Small Text',reqd:1});
   if(action==='recover'){
    definitions.push({fieldname:'physical_verified',label:'I physically verified the item and its condition',fieldtype:'Check',reqd:1});
    if(row.loan){definitions.push({fieldname:'loan_disposition',label:'Existing Loan',fieldtype:'Select',options:['Keep Current Loan',...(row.can_receive&&row.card_type!=='Employee Assignment'?['Confirm Physical Return']:[])],reqd:1});if(row.can_receive&&row.card_type!=='Employee Assignment')await selectPeople('handed_in_by','Known Hand-in Employee (optional)','handed_in_by');}
   }
   if(action==='correct_due')definitions.push({fieldname:'due_on',label:'Corrected Due By — blank removes deadline',fieldtype:'Datetime',default:row.due_on});
   if(action==='reassign_custodian')await selectPeople('custodian_employee','Replacement Named Custodian','custodian',true);
   if(!valid(stamp))return;env.clear();paint(row);text(content,'h3',labels[action]+' — review before confirming');
   const f=document.createElement('form'),editor={custody:true,dirty:false,submitting:false};env.form(editor);content.append(f);
   const inputs=definitions.map(df=>{const c=control(f,df,{});c.input.required=Boolean(df.reqd);if(df.fieldname==='handed_in_by')c.input.options[0].textContent='Unknown / not recorded';return c;});
   if(inputs.some(c=>c.key==='location_scan'))f.append(button('Scan home location QR',()=>env.camera(value=>{inputs.find(c=>c.key==='location_scan').input.value=value;editor.dirty=true;})));
   if(inputs.some(c=>c.key==='item_scan'))f.append(button('Scan item QR for receipt',()=>env.camera(value=>{inputs.find(c=>c.key==='item_scan').input.value=value;editor.dirty=true;})));
   text(f,'p',action==='accept_assignment'?'Only the named assignee may accept. Scan this item and confirm physical receipt.':action==='issue_assignment'?'Issue reserves the item to its named recipient. The issuer remains accountable until acceptance.':action==='clear_assignment'?'Confirm only after checking the item is physically back or was never handed out. Rejection or expiry alone does not release it.':action==='accept_handover'?'Only the named incoming Employee may accept. Scan the same permanent item QR and confirm physical receipt. The loan and due time stay unchanged.':action==='propose_handover'?'Proposing does not transfer custody. Keep the item until the named recipient accepts it.':action==='take'?'Confirm only when the named borrower is taking the physical item.':action==='report_return'?'Reporting keeps the loan open until an authorised custodian confirms physical receipt.':'Confirm only when the physical custody and the selected action agree.');
   const line=text(f,'p','');line.setAttribute('role','status');line.setAttribute('data-mobile-status','');
   let original=null,request=null;
   f.append(button(action==='take'?'Confirm Take — item in hand':action==='return'?'Confirm Physical Return':'Confirm '+labels[action],async()=>{
    if(editor.submitting)return;if(!original){if(!f.reportValidity()){line.textContent='Complete the highlighted inputs before confirming.';return;}
     original={company:env.company(),item_name:row.item,action,expected_revision:row.state_revision,expected_loan:row.loan?.name||'',values:Object.fromEntries(inputs.map(c=>[c.key,c.value()]))};request=env.nonce();}
    editor.submitting=true;try{const result=await op('custody_perform',original,request);if(!valid(stamp))return;editor.dirty=false;env.form(null);await item(result.current.item);env.tell('Recorded: '+labels[action]+' · '+(result.receipt.handover_status||result.receipt.loan_status)+'. Current custody reloaded.');}
    catch(error){if(valid(stamp))line.textContent='Confirmation not finished. Check the original request if pending; otherwise close and refresh this item before trying again.';throw error;}
    finally{editor.submitting=false;if(original)for(const c of inputs)c.input.disabled=true;}
   },true),button('Cancel custody confirmation',async()=>{if(!await env.leave())return;await item(row.item);}));f.onsubmit=e=>e.preventDefault();
  }
  function render(){const c=env.state();return c.custody_job?receipt(c.custody_job):c.custody_requests?requests():c.custody_item?item(c.custody_item):list();}
  function refreshSafe(){const c=env.state();if(!c.custody||c.custody_item||c.custody_job||c.custody_requests||content.querySelector('input:focus,select:focus,textarea:focus'))return;
   if(content.querySelector('[name=custody_scan]')?.value||content.querySelector('[name=custody_point]')?.value!==(c.custody_point||''))return;
   const scroll=root.scrollY;env.run(async()=>{await list();root.scrollTo({top:scroll,behavior:'instant'});});}
  return {open,render,list,item,requests,refreshSafe};
 }
 const api={create,modes,labels};root.cfg_mobile_custody=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);
