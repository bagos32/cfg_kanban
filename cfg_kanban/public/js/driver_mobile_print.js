/* Native-format driver documents, durable requests, and explicit Label Bridge handoff. */
(function(root,factory){const api=factory(root);if(typeof module==='object'&&module.exports)module.exports=api;else root.cfg_driver_mobile_print=api;})(typeof window==='undefined'?globalThis:window,function(root){
 'use strict';
 const service='cfg_kanban.services.mobile_printing.';
 let memoryKey=null;
 function forget(){memoryKey?.signer.forget();memoryKey=null;}
 const commands=['PRINT_STOP_DOCUMENTS','DRIVER_CURRENT_CUSTOMER','MOBILE_PRINT','PRINT_NATIVE','PRINT_SEND','PRINT_OPEN','PRINT_CONFIRM','PRINT_UNKNOWN','PRINT_SETUP','PRINT_PAIR','PRINT_PAIR_BROWSER','PRINT_PAIR_LEGACY','PRINT_FORGET','CREATE_DRIVER_INVOICE','CREATE_RETURN_LABEL','MOBILE_PRINT_BACK'];
 function nativeLink(entry,format,noLetterhead){return '/printview?'+new URLSearchParams({doctype:entry.doctype,name:entry.name,format,no_letterhead:noLetterhead?'1':'0'});}
 function unfinishedJobs(jobs,e){return jobs.map(row=>{
  const label=[row.name,row.document_name,row.status,row.operator,row.delivery_trip,row.stop_key||'Trip documents'].filter(Boolean).map(e).join(' · ');
  return row.can_resume===false?`<div class="mt-2">${label}<br><a class="btn btn-default" href="/app/cfg-kanban-mobile-print-job/${encodeURIComponent(row.name)}" target="_blank" rel="noopener">Open Print Job for Office Recovery</a><small>Another operator or Trip owns this job. Office closure requires authority and a reason.</small></div>`:`<button class="btn btn-default" data-mobile="resume" data-job="${e(row.name)}">Resume / Review · ${label}</button>`;
 }).join('');}
 function nextStopDocument(tasks,attempted=new Set()){return (tasks||[]).find(row=>!attempted.has(row.name)&&['Pending','Prepared','Awaiting Confirmation'].includes(row.status));}
 function documentChecklist(tasks,e,errors={}){return !tasks?.length?'':`<div class="cfg-stop-documents mt-3"><b>Customer document checklist</b>${tasks.map(row=>`<div>${e(row.task_type)} · ${e(row.source_name)} · ${e(row.status)}${row.invoice?' · '+e(row.invoice):''}${row.print_job?' · '+e(row.print_job):''}${row.copies?' · '+e(row.copies)+' copies (separate handoffs)':''}${errors[row.name]?' · '+e(errors[row.name]):''}</div>`).join('')}<button class="btn btn-primary" data-mobile="auto">Continue customer documents</button><p>You can close this panel and choose another customer at any time. Preparation is not confirmation of paper output.</p></div>`;}
 function documentChoice(row,index){return (index+1)+'. '+row.name+' · '+(row.label||row.doctype||'')+(row.docstatus===0&&['Sales Invoice','Delivery Note','Credit Note'].includes(row.doctype)?' · Draft':'');}
 function availableDocuments(documents,e){return !documents?.length?'':`<div class="cfg-mobile-document-list mt-3"><b>Available documents</b><p>Choose a document here or in the Document field below.</p>${documents.map((row,index)=>`<div><button type="button" class="btn btn-default" data-mobile="choose-document" data-choice="${index+1}">${e(documentChoice(row,index))}</button>${row.reprint_reason_required?'<small>Reprint reason required</small>':''}</div>`).join('')}</div>`;}
 function copies(frames,count){if(!Number.isInteger(count)||count<1||count>5)throw new Error('Select one to five copies.');const out=[];for(let n=0;n<count;n++)out.push(...frames);if(out.length>1000)throw new Error('Too many print segments; use normal ERPNext printing.');return out;}
 function signatureResolver(rpc,trip,job){return async src=>{
  const url=new URL(src);
  if(job.document_type!=='Delivery Note'||url.searchParams.get('delivery_note')!==job.document_name)throw new Error('Signature reference does not match this Delivery Note print job.');
  const result=await rpc('cfg_kanban.services.delivery_note_printing.driver_signature_view_url',{
   trip_name:trip,print_job:job.name,delivery_note:job.document_name,proof_name:url.searchParams.get('proof_name'),
   media_id:url.searchParams.get('media_id'),version:url.searchParams.get('version')});
  if(!result||typeof result.url!=='string')throw new Error('The authorized delivery signature view was not returned. Refresh Documents and resume the saved print job.');
  return result.url;
 };}
 async function reviewedFrames(bridge,html,settings,count,manifest,env={}){
  let frames=copies(await bridge.render(html,settings,env),count);
  if(manifest!=null&&!Array.isArray(manifest))throw new Error('Saved print segment layout is invalid. Review the original job.');
  const matches=()=>frames.length===manifest.length&&frames.every((frame,index)=>frame.hash===manifest[index]);
  if(manifest?.length&&!matches()){
   frames=copies(await bridge.render(html,settings,{...env,legacyBudget:true}),count);
   if(!matches())throw new Error('The saved print segment layout cannot be reproduced. Review or close the original job with a reason.');
  }
  return frames;
 }
 function nextPage(job,frames){for(let n=1;n<=frames.length;n++)if(job.segments?.pages?.[String(n)]?.status!=='Operator Confirmed')return n;return null;}
 function copyProgress(job,frames){const page=nextPage(job,frames),count=Number(job.copies),parts=frames.length/count;if(!page)return null;
  if(!Number.isInteger(parts)||parts<1)throw new Error('Print copy layout is invalid. Review the original job.');
  const copy=Math.floor((page-1)/parts)+1,part=(page-1)%parts+1,receipt=['Delivery Note','Sales Invoice','Credit Note','CFG Kanban Return Case'].includes(job.document_type),label=count===2&&receipt?(copy===1?'Recipient copy':'Office copy'):'Copy '+copy;
  return {page,copy,part,parts,count,label};}
 function pairingEntry(){let input=null,approved=null,editing=false;
  function clear(){approved=null;editing=false;if(input)input.value='';}
  return {clear,
   bind(node,nonce){clear();input=node;if(!input)throw new Error('Printer key input is unavailable. Refresh the panel.');
    input.type='text';input.value='';input.style.webkitTextSecurity='disc';
    for(const [name,value] of Object.entries({name:'cfg_bridge_entry_'+nonce,autocomplete:'off',autocapitalize:'none',autocorrect:'off',spellcheck:'false',inputmode:'text','data-lpignore':'true','data-1p-ignore':'true','data-bwignore':'true'}))input.setAttribute(name,value);
    input.addEventListener('keydown',event=>{editing=!!event.isTrusted&&!event.ctrlKey&&!event.metaKey&&!event.altKey&&!['Shift','Control','Alt','Meta','Tab','Enter','Escape','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key);});
    input.addEventListener('keyup',()=>{editing=false;});input.addEventListener('blur',()=>{editing=false;});
    input.addEventListener('beforeinput',event=>{if(event.isTrusted&&['insertText','insertCompositionText','insertFromPaste','deleteContentBackward','deleteContentForward'].includes(event.inputType))editing=true;});
    input.addEventListener('paste',event=>{if(event.isTrusted)editing=true;});
    input.addEventListener('input',()=>{if(editing)approved=input.value;editing=false;});
   },
   scanned(){if(!input)throw new Error('Choose the displayed pairing field.');approved=input.value;editing=false;},
   take(){try{if(!input||approved===null||input.value.trim()!==approved.trim())throw new Error('Paste, type or scan the current Browser key from Label Bridge before pairing. An unnoticed autofill is not accepted.');return input.value.trim();}finally{clear();}}
  };
 }
 function open(options){
  const f=options.frappe,host=options.host,e=f.utils.escape_html,bridge=root.cfg_mobile_print_bridge;
  if(!bridge||!root.cfg_driver_route_actions)throw new Error('Printing assets are unavailable; refresh the driver page.');
  const owner=options.owner(),token=options.token(),erpUser=()=>f.session?.user||f.boot?.user?.name||'',openedUser=erpUser();let signer=bridge.signer();
  let browserPair=null,legacy=true,restoreAttempted=false,pairNote=null,pairReturn='setup',pairTimer=null,setupDraft=null;
  let closed=false,mode='choose',context=null,controls={},fields=[],scanner=null,camera=null,cameraVersion=0,version=0,
      prefs=null,prefStore=null,job=null,frames=[],prepared=null,handed=false,loading=false,message='',requirements=null,
      jobName=null,jobStop=options.stop||null,releaseLease=null,leaseReady=false,selected=null,selectedLabel=null;
  let automatic=Boolean(options.automatic),autoCustody=null;const attemptedTasks=new Set(),taskErrors={};
  let tail=Promise.resolve(),attention=false,reasonPrompt='';const inputLocks=new WeakMap(),keyEntry=pairingEntry();
  const valid=()=>!closed&&options.active()&&options.owner()===owner&&options.token()===token&&erpUser()===openedUser;
  const rpc=async(method,args)=>{try{const answer=(await f.call({method,args:{...args,operator_session_token:token}})).message;if(!valid())throw new Error('Operator or page changed.');return answer;}
   catch(error){if(valid())await options.onSessionError?.(error,token);throw error;}};
  const focus=()=>{if(valid())host.find('.cfg-mobile-scan')[0]?.focus({preventScroll:true});};
  function stopPairPoll(){clearTimeout(pairTimer);pairTimer=null;}
  function pairSource(){const source=job?{doctype:job.document_type,name:job.document_name,driver_print_ticket:job.driver_print_ticket}:(selected||context?.documents?.find(row=>row.doctype==='CFG Kanban Delivery Trip')||context?.documents?.[0]);if(!source)throw new Error('Choose an authorized printable document first.');return source;}
  function pollLater(){stopPairPoll();if(valid()&&mode==='pair'&&pairNote?.uri)pairTimer=setTimeout(()=>{if(!root.document?.hidden)queue(checkPairing);else pollLater();},2500);}
  async function checkPairing(){if(!browserPair||mode!=='pair'||!valid())return;const answer=await browserPair.check(pairSource());if(!valid()||mode!=='pair')return;
   if(answer?.status==='approved'){stopPairPoll();browserPair.activate(signer);restoreAttempted=true;legacy=false;pairNote=null;mode=pairReturn;message='Browser approved. Review the print and open Label Bridge when ready.';draw();if(mode==='job')await stageNext();return;}
   if(answer?.status==='pending'){message='Compare the six-digit code in Label Bridge, approve it there, then return here.';update();pollLater();return;}
   stopPairPoll();if(pairNote)pairNote={...pairNote,uri:null,status:answer?.status||'expired'};message='Pairing expired or was revoked. Start a fresh pairing request.';draw();
  }
  function returnedToBrowser(){if(valid()&&mode==='pair'&&!root.document?.hidden)queue(checkPairing);}
  function stopCamera(){cameraVersion++;try{camera?.stop_scan?.();camera?.dialog?.hide?.();}catch(_){}camera=null;}
  function queue(work){tail=tail.then(async()=>{if(!valid())return;try{await work();}catch(error){if(valid()){
   message=options.error(error);attention=true;
   if(!c.state.pending&&controls.reason&&(error.cfgMobileReason||/Give a (?:retry )?reason|give a reason to retry/i.test(message))){reasonPrompt=message;attention='reason';const index=fields.findIndex(row=>row.name==='reason');if(scanner&&index>=0){scanner.state.page=Math.floor(index/10);scanner.field('reason');}}
   update();
  }}finally{focus();if(attention&&valid())host.find(attention==='handoff'?'.cfg-mobile-handoff':attention==='reason'?'.cfg-mobile-reason-help':'.cfg-mobile-message')[0]?.scrollIntoView?.({block:'nearest'});attention=false;}});return tail;}
  function field(df,target='.cfg-mobile-fields'){const node=$('<div class="mt-3"></div>').appendTo(host.find(target));node[0].dataset.cfgPrintField=df.fieldname;const control=f.ui.form.make_control({parent:node,df,render_input:true});controls[df.fieldname]=control;fields.push({...df,name:df.fieldname,control});if(df.default!==undefined)control.set_value(df.default);if(df.fieldname==='signing_key')keyEntry.bind(control.$input?.[0]||node[0]?.querySelector('input'),options.nonce());return control;}
  function value(key){const control=controls[key];return control?.df.fieldtype==='Table'?(control.grid?.get_data?.()||control.get_value?.()||[]):control?.get_value?.();}
  function values(){return Object.fromEntries(fields.filter(row=>row.name!=='signing_key').map(row=>[row.name,value(row.name)]));}
  function custodySelection(){const index=Number(value('return_line'))-1;selectedLabel=Number.isInteger(index)&&index>=0?(context?.custody_lines||[])[index]||null:null;if(controls.qty)controls.qty.set_value(selectedLabel?selectedLabel.remaining_qty:null);}
  function selectedEntry(){const index=Number(value('document'))-1;return value('document')!==''&&Number.isInteger(index)?context.documents[index]:null;}
  function reasonRule(){if(reasonPrompt)return reasonPrompt;
   if(mode==='choose'&&selectedEntry()?.reprint_reason_required)return 'Give a reprint reason before preparing another copy of this tag.';
   if(mode==='job'&&job&&frames.length&&!prepared&&!handed&&job.segments?.pages?.[String(nextPage(job,frames))])return 'Give a retry reason before preparing this segment again. Check the paper first.';
   return '';
  }
  function requireReason(rule){if(rule&&!String(value('reason')||'').trim()){const error=new Error(rule);error.cfgMobileReason=true;throw error;}}
  function reasonHelp(){const rule=reasonRule(),missing=Boolean(rule)&&!c.state.pending&&!String(value('reason')||'').trim();
   const helper=host.find('.cfg-mobile-reason-help')[0],selection=host.find('.cfg-mobile-input-help')[0],wrapper=host.find('[data-cfg-print-field="reason"]')[0];
   const index=fields.findIndex(row=>row.name==='reason'),number=index%10+1;
   if(helper){helper.hidden=!missing;helper.textContent=missing?rule+' Scan CFG:SELECT:'+number+' to select '+(controls.reason?.df.label||'Reason')+', then scan or type the reason.':'';}
   selection?.classList.toggle('cfg-mobile-reason-required',missing);wrapper?.classList.toggle('cfg-mobile-reason-required',missing);
   const input=wrapper?.querySelector('input,textarea');if(input){input.setAttribute('aria-required',String(Boolean(rule)));input.setAttribute('aria-invalid',String(missing&&Boolean(reasonPrompt)));}
  }
  function update(){if(!valid())return;
   host.find('.cfg-mobile-message').text(message||c.state.message||'');
   const pending=c.state.pending,busy=loading||c.state.busy;
   for(const node of host.find('.cfg-mobile-fields')[0]?.querySelectorAll('input,select,textarea,button')||[]){
    if(busy||pending){if(!inputLocks.has(node))inputLocks.set(node,node.disabled);node.disabled=true;}
    else if(inputLocks.has(node)){node.disabled=inputLocks.get(node);inputLocks.delete(node);}
   }
   host.find('[data-mobile]').prop('disabled',busy);
   host.find('[data-mobile="retry"],[data-mobile="readback"]').toggle(!!pending);
   host.find('[data-mobile="confirm"]').prop('disabled',busy||!!pending);
   host.find('.cfg-mobile-pending').text(pending?`Unconfirmed ${pending.request.action}. Original details are retained. Retry or read back the result before editing.`:'');
   if(mode==='choose'){
    const entry=selectedEntry(),format=value('format');
    const href=entry&&format&&!pending&&!busy?nativeLink(entry,format,value('no_letterhead')):null;
    const link=host.find('.cfg-mobile-native');if(href)link.attr('href',href).removeAttr('aria-disabled');else link.removeAttr('href').attr('aria-disabled','true');
    for(const node of host.find('.cfg-mobile-document-list')[0]?.querySelectorAll('[data-choice]')||[]){const chosen=node.dataset.choice===value('document');node.classList.toggle('cfg-mobile-document-selected',chosen);node.setAttribute('aria-pressed',String(chosen));}
   }
   reasonHelp();
  }
  async function lease(){if(leaseReady)return;if(!options.locks?.request)throw new Error('Direct printing requires HTTPS and Web Locks.');
   await new Promise((resolve,reject)=>{options.locks.request('cfg_mobile_print_device', {ifAvailable:true},async lock=>{
    if(!lock){reject(new Error('Another tab has the printer panel open. Close it before sending another print.'));return;}
    if(!valid()){resolve();return;}leaseReady=true;resolve();await new Promise(done=>{releaseLease=done;});
   }).catch(reject);});
  }
  async function load(){loading=true;update();const ticket=++version;
   try{const next=await rpc(service+'get_mobile_print_context',{trip_name:options.trip,stop_key:options.stop||null});if(ticket!==version||!valid())return;context={...next,dispatch_plan:null};
    if(memoryKey&&memoryKey.owner===owner&&memoryKey.token===token&&memoryKey.company===next.company&&memoryKey.user===openedUser){if(signer!==memoryKey.signer)signer.forget();signer=memoryKey.signer;}else{forget();memoryKey={owner,token,company:next.company,user:openedUser,signer};}
    if(!browserPair&&root.cfg_label_bridge_pairing&&openedUser){browserPair=root.cfg_label_bridge_pairing.client({user:openedUser,origin:root.location.origin,crypto:root.crypto,rpc,valid});
     browserPair.onChange(()=>{signer.forget();prepared=null;pairNote=null;stopPairPoll();restoreAttempted=false;host.find('.cfg-mobile-handoff').empty();});}
    legacy=!browserPair?.supported()||signer.version?.()===1;
    if(browserPair?.supported()&&!signer.paired()&&!restoreAttempted&&next.documents?.length){restoreAttempted=true;
     try{const restored=await browserPair.restore(pairSource());if(!valid())return;if(restored?.status==='approved'){browserPair.activate(signer);legacy=false;}else if(restored)message='Finish browser approval in Label Bridge, or start a fresh pairing request.';}
     catch(error){if(!valid())return;message='Browser pairing could not be restored: '+options.error(error)+'. Pair Browser again, or use the legacy Browser key.';}}
    prefStore=bridge.preferences(options.storage,root.location.origin,next.company);prefs=prefStore.load(next.defaults);mode='choose';draw();}
   finally{loading=false;update();}
  }
  function scheduleAutomatic(){if(automatic&&valid()&&!c.state.pending)setTimeout(()=>queue(runNext),0);}
  async function printCreatedCustodyLabel(){
   if(!autoCustody||!valid()||loading||c.state.busy||c.state.pending)return;
   const entry=context.documents.find(row=>row.doctype==='CFG Kanban Return Custody Label'&&row.name===autoCustody.name);
   if(!entry){autoCustody=null;message='Custody label was created. Refresh Documents to print it; automatic preparation could not find its authorized entry.';update();return;}
   const existing=context.active_jobs?.find(row=>row.document_type===entry.doctype&&row.document_name===entry.name);
   if(existing){autoCustody=null;if(existing.can_resume===false){message='Custody label was created. Its unfinished print belongs to another operator; use office print recovery.';update();return;}await lease();await showJob(existing.name);return;}
   try{
    await lease();
    const receipt=await c.mutate(context,'Prepare Mobile Print',{doctype:entry.doctype,name:entry.name,print_format:entry.default_format,copies:1,no_letterhead:0,reason:'',printer_settings:{dpi:prefs.dpi,printable_width:prefs.printable_width,paper_width_mm:prefs.paper_width_mm}});
    if(!valid()||!autoCustody)return;
    if(receipt?.status!=='Recorded'||!job||job.document_name!==autoCustody.name){autoCustody=null;return;}
    autoCustody.job=job.name;
    if(!signer.paired()){autoCustody=null;message='Custody label prepared as one copy. Pair Label Bridge, then tap Print.';update();return;}
    await stageNext();
    autoCustody=null;
   }catch(error){autoCustody=null;throw error;}
  }
  async function runNext(chosen){
   if(!valid()||loading||c.state.busy||c.state.pending||mode!=='choose')return;
   const task=chosen?context?.stop_documents?.find(row=>row.name===chosen):nextStopDocument(context?.stop_documents,attemptedTasks);
   if(!task){message=nextStopDocument(context?.stop_documents)?'Some document steps need attention. Review the checklist and choose a task, or continue to another customer.':'No pending customer document steps. Review any closed jobs; choose another customer when ready.';update();return;}
   attemptedTasks.add(task.name);
   try{
    message='Preparing '+task.task_type+' · '+task.source_name+'…';update();
    if(task.can_resume===false)throw new Error('Another operator owns '+task.print_job+'. Ask the office to review its print outcome; no new copy will be prepared.');
    if(task.print_job){await lease();await showJob(task.print_job);return stageNext();}
    if(task.task_type!=='Create Draft Invoice')await lease();
    const result=await c.mutate(context,'Run Stop Document',{document_task:task.name});
    delete taskErrors[task.name];
    if(result?.status==='Recorded'&&result.result?.print_job)return stageNext();
   }catch(error){
    if(!valid())return;
    automatic=false;taskErrors[task.name]=options.error(error);
    message='Automatic customer documents paused at '+task.task_type+' · '+task.source_name+': '+taskErrors[task.name]+
     (c.state.pending?' Retry or check the saved outcome of the original request.':' Review the checklist and resolve this step, or choose another task explicitly.');
    attention=true;draw();
   }
  }
  async function showJob(name){jobName=name;mode='job';prepared=null;handed=false;loading=true;message='Loading print job '+name+'…';if(job?.name!==name){job=null;frames=[];}draw();const ticket=++version;
   const original=context.active_jobs.find(row=>row.name===name);jobStop=original?(original.stop_key||null):(options.stop||null);
   try{const next=await rpc(service+'get_mobile_print_job',{trip_name:options.trip,print_job:name});if(ticket!==version||!valid())return;
    if(Object.prototype.hasOwnProperty.call(next,'stop_key'))jobStop=next.stop_key||null;
    const dimensions=prefStore.validate(next.printer_settings||prefs),settings=JSON.stringify(dimensions),old=job;job=next;
    if(!frames.length||old?.name!==next.name||old?.render_hash!==next.render_hash||old?.settings!==settings){message='Rendering 80mm preview for '+name+'… No new printer handoff has been made.';update();const rendered=await reviewedFrames(bridge,next.html,dimensions,Number(next.copies),next.segments?.hashes,{signatureView:signatureResolver(rpc,options.trip,next)});if(ticket!==version||!valid())return;frames=rendered;}
    job.settings=settings;message='Preview ready: '+frames.length+' part(s) across '+job.copies+' copy/copies. Review the preview. '+(signer.paired()?'Use the ready Print button to open Label Bridge.':'Pair Browser once, or enter the legacy companion key; the current copy will then be prepared automatically.');mode='job';draw();
   }catch(error){if(ticket!==version||!valid())return;job=null;frames=[];prepared=null;
    message='Print job '+name+' could not be previewed: '+options.error(error)+'. No new printer handoff was made. Use Documents to resume/review this job or Normal ERPNext Print; close the unfinished job with a reason before preparing another.';attention=true;draw();
   }finally{loading=false;update();}
  }
  async function recorded(receipt){if(!valid())return;message='';const result=receipt.result||{};
   if(receipt.action==='Run Stop Document'){
    if(result.print_job&&result.job_status!=='Operator Confirmed'){await showJob(result.print_job);if(valid()&&job)setTimeout(()=>queue(stageNext),0);return;}
    await load();scheduleAutomatic();return;
   }
   if(receipt.action==='Prepare Mobile Print'){await showJob(result.print_job);return;}
   if(receipt.action==='Record Print Segment'){
    if(result.job_status==='Operator Confirmed'){message='All segments were confirmed by the operator. This is not a printer acknowledgement.';job=null;frames=[];jobName=null;await load();scheduleAutomatic();return;}
    await showJob(result.print_job);
    if(result.outcome==='Awaiting Confirmation'&&frames.length){const page=nextPage(job,frames);message='Preparing Label Bridge handoff…';update();
     const signed=await signer.prepare(frames[page-1].payload);if(!valid())return;prepared=signed;handed=false;
     message='Handoff ready. Tap Print below to open Label Bridge, then check the paper before confirming this segment.';attention='handoff';draw();
     if(autoCustody?.job===job.name){const expectedJob=job.name,expectedPrepared=prepared;autoCustody=null;
      setTimeout(()=>queue(async()=>{if(!valid()||job?.name!==expectedJob||prepared!==expectedPrepared||c.state.pending)return;
       if(root.navigator?.userActivation&&!root.navigator.userActivation.isActive){message='Custody label is ready. Tap Print to allow this browser to open Label Bridge.';update();return;}
       openBridge(true);
      }),0);
     }
    }
    return;
   }
   if(receipt.action==='Close Mobile Print'){job=null;frames=[];jobName=null;await load();return;}
   await options.refresh();if(!valid())return;
   await load();
   if(result.custody_label&&result.auto_print_custody_label){autoCustody={name:result.custody_label};message='Custody label created. Preparing one copy with its configured Print Format…';update();setTimeout(()=>queue(printCreatedCustodyLabel),0);return;}
   message=result.invoice?`Invoice ${result.invoice} · ${result.docstatus===1?'Submitted':'Draft'}${result.existing_draft?' · existing office draft reused':''}`:result.custody_label?`Custody label ${result.custody_label} created. Select it below to print.`:'Action recorded.';
   update();
  }
  function recordedError(error,receipt){if(!valid())return;prepared=null;handed=false;
   automatic=false;
   const name=receipt.result?.print_job||jobName;
   message=(name?'Print job '+name+'. ':'')+'The action was recorded, but the next print step failed: '+options.error(error)+'. Review the original job and check the paper. If no paper was printed, enter a reason and prepare this segment again.';
   attention=true;update();
  }
  const c=root.cfg_driver_route_actions.controller({storage:options.storage,locks:options.locks,owner:options.owner,token:options.token,nonce:options.nonce,
   rpc,render:update,success:recorded,onRecordedError:recordedError});
  function formats(){selected=selectedEntry();reasonPrompt='';if(!selected){update();return;}
   const saved=prefs.formats[selected.doctype];const choices=selected.formats;
   const chosen=choices.includes(saved)?saved:selected.default_format;
   controls.format.df.options=choices;controls.format.refresh();controls.format.set_value(chosen);controls.copies.set_value(selected.default_copies||1);update();}
  function bindScanner(){if(!root.cfg_delivery_action_scanner)return;
   scanner=root.cfg_delivery_action_scanner.createController({fields,owner:options.owner,openedOwner:owner,
    editable:()=>!loading&&!c.state.busy&&!c.state.pending,
    values,nonce:options.nonce,set:async(name,val)=>{if(c.state.pending||c.state.busy||loading)throw new Error('Resolve the original request before editing.');if(!controls[name])throw new Error('Choose a displayed input.');if(controls[name].df.cannot_add_rows&&Array.isArray(val)&&val.length!==(value(name)||[]).length)throw new Error('Fill the mapped Invoice rows; adding or deleting source Items is not allowed.');await controls[name].set_value(val);if(name==='signing_key')keyEntry.scanned();},
    read:name=>value(name),render:s=>{if(valid()){host.find('.cfg-mobile-input-help').text((s.message||'')+' '+scanner.choices().slice(s.page*10,s.page*10+10).map((row,index)=>`${index+1}. ${row.label||row.name}`).join(' · '));reasonHelp();}},
    submit:()=>confirm(),success:()=>{},close:()=>{},camera:startCamera});
   host.find('.cfg-mobile-input-help').text(fields.map((row,index)=>`${index+1}. ${row.label}`).join(' · '));
  }
  function invoiceERPFields(){return root.cfg_dispatch_recovery.erpFields(requirements?.fields||[]).map((df,index)=>requirements.fields[index]?.fieldname==='items'?{...df,cannot_add_rows:true,cannot_delete_rows:true}:df);}
  function pairingControls(body){
   if(browserPair?.supported()&&!legacy){body.append(`<p>${signer.paired()?'Browser approval is ready for this ERPNext user.':'Use Label Bridge 0.4.0 or newer. No Browser key needs to be copied.'}</p><button class="btn btn-primary${signer.paired()?'':' cfg-mobile-positive'}" data-mobile="pair">${signer.paired()?'Re-pair Browser':'Pair Browser'}</button><button class="btn btn-default" data-mobile="legacy">Use Legacy Browser Key</button><button class="btn btn-default" data-mobile="forget">Forget Browser Pairing</button>`);}
   else{field({fieldname:'signing_key',label:'Legacy Browser key from Label Bridge (not saved)',fieldtype:'Data'});body.append('<button class="btn btn-default" data-mobile="pair">Pair Key for This Tab</button><button class="btn btn-default" data-mobile="forget">Forget Key</button>');if(browserPair?.supported())body.append('<button class="btn btn-default cfg-mobile-positive" data-mobile="browser">Use Browser Approval</button>');}
  }
  function draw(){if(!valid())return;stopCamera();keyEntry.clear();reasonPrompt='';controls={};fields=[];scanner=null;
   host.html(`<section class="frappe-card p-4 cfg-mobile-panel"><h3>Driver documents &amp; printing</h3><div class="cfg-mobile-message" role="status" aria-live="polite"></div><div class="cfg-mobile-pending alert-warning"></div>
    <div class="cfg-mobile-tools"><button class="btn btn-default" data-mobile="back">Documents</button><button class="btn btn-default" data-mobile="setup">Printer Setup</button><button class="btn btn-default" data-mobile="invoice">Create Invoice</button><button class="btn btn-default" data-mobile="label">Create Return Custody Label</button><button class="btn btn-default" data-mobile="close">Close</button></div>
    <div class="cfg-mobile-body"></div><div class="cfg-mobile-fields"></div><div class="cfg-mobile-preview"></div><div class="cfg-mobile-handoff"></div>
    <div class="cfg-mobile-controls"><button class="btn btn-primary" data-mobile="confirm">Confirm</button><button class="btn btn-default" data-mobile="retry">Retry original request</button><button class="btn btn-default" data-mobile="readback">Read back result</button></div>
    <div class="cfg-mobile-scan-row"><input class="form-control cfg-mobile-scan" autocomplete="off" placeholder="Scanner ready"><button class="btn btn-default" data-mobile="camera">Scan with Camera</button></div><small class="cfg-mobile-input-help"></small><div class="cfg-mobile-reason-help" role="status" aria-live="polite" hidden></div></section>`);
   const body=host.find('.cfg-mobile-body'),confirmButton=host.find('[data-mobile="confirm"]');
   if(!context){body.html('<p>Loading office printer setup…</p><a class="btn btn-default" href="/app/cfg-kanban-mobile-print-profile">Open Office Mobile Print Profiles</a>');confirmButton.hide();update();return;}
   if(mode==='choose'){
    body.html(`<p>${e(context.company)} · ${e(prefs.alias||'Label Bridge companion app')} · ${e(prefs.printable_width)} dots / ${e(prefs.dpi)} DPI</p><p>Choose a document and its ERPNext Print Format. Preview every segment before a direct print. Printer pairing and Bluetooth selection are handled in the companion app.</p><a class="btn btn-default cfg-mobile-native" target="_blank" rel="noopener">Normal ERPNext Print</a>`);
    field({fieldname:'document',label:'Document',fieldtype:'Select',options:[{label:'Choose a document',value:''},...context.documents.map((row,index)=>({label:documentChoice(row,index),value:String(index+1)}))],default:'',change:formats});
    field({fieldname:'format',label:'ERPNext Print Format',fieldtype:'Select',options:['Standard'],default:'Standard',change:update});
    field({fieldname:'copies',label:'Complete copies (1–5)',fieldtype:'Int',default:1});
    field({fieldname:'no_letterhead',label:'No letterhead',fieldtype:'Check',default:0,change:update});
    field({fieldname:'reason',label:'Reprint reason (required for an already printed tag)',fieldtype:'Small Text',change:update});
    confirmButton.text('Prepare Print');
    body.append(documentChecklist(context.stop_documents,e,taskErrors));
    body.append(availableDocuments(context.documents,e));
    const queued=(context.stop_documents||[]).filter(row=>['Pending','Prepared','Awaiting Confirmation'].includes(row.status));
    if(queued.length)field({fieldname:'document_task',label:'Customer document task (optional)',fieldtype:'Select',options:[{label:'Next pending task',value:''},...queued.map(row=>({label:row.task_type+' · '+row.source_name,value:row.name}))],default:''});
    if(context.active_jobs.length)body.append(`<div class="mt-3"><b>Unfinished print jobs</b><p>Resume your own job on this Trip here, keeping its original stop. For another operator or Trip, ask the office to review and close the original job with a reason. Check the paper first; closing does not confirm printing or cancel the document.</p>${unfinishedJobs(context.active_jobs,e)}</div>`);
   }else if(mode==='setup'){
    body.html(`<p>Saved printer settings belong to this browser and Company. Select the Bluetooth printer inside Label Bridge.</p><a class="btn btn-default" href="/app/cfg-kanban-mobile-print-profile/${encodeURIComponent(context.profile)}">Open Office Print / Invoice Policy</a>`);
    if(browserPair?.supported())body.append(`<p>In Label Bridge, set <b>ERPNext pairing endpoint</b> to:<br><code>${e(browserPair.endpoint)}</code></p>`);
    const draft=setupDraft||prefs;
    field({fieldname:'alias',label:'Device printer name (reference only)',fieldtype:'Data',default:draft.alias});
    field({fieldname:'paper_width_mm',label:'Paper width (mm)',fieldtype:'Float',default:draft.paper_width_mm});
    field({fieldname:'printable_width',label:'Printable width (dots, multiple of 8)',fieldtype:'Int',default:draft.printable_width});
    field({fieldname:'dpi',label:'Printer DPI',fieldtype:'Int',default:draft.dpi});
    pairingControls(body);body.append('<button class="btn btn-default" data-mobile="reset">Reset Device Settings</button>');
    confirmButton.text('Save Device Settings');
   }else if(mode==='pair'){
    body.html(`<p>In Label Bridge 0.4.0+, configure this exact trusted endpoint:<br><code>${e(browserPair.endpoint)}</code></p><p>Compare this code in both apps before approving:</p><p class="cfg-mobile-pair-code" style="font-size:2rem;letter-spacing:.2em"><b>${e(pairNote?.code||'—')}</b></p><p>Approval expires after two minutes. Return here after approving. Pairing does not send a print.</p>`);
    if(pairNote?.uri)body.append('<a class="btn btn-primary cfg-mobile-open-pair" href="#">Open Label Bridge to Approve</a>');
    confirmButton.text(pairNote?.uri?'Check Approval':'Start New Pairing');
   }else if(mode==='invoice'){
    body.text(`Office policy: ${context.invoice_mode}. Invoice creation is a separate accounting action, with native numbering, taxes and billing checks. It does not issue stock again.`);
    field({fieldname:'delivery_note',label:'Submitted Delivery Note',fieldtype:'Select',options:['',...context.invoice_sources],default:context.invoice_sources.length===1?context.invoice_sources[0]:'',change:()=>queue(invoiceFields)});
    host.find('.cfg-mobile-fields').append('<div class="cfg-mobile-erp-fields"></div>');
    if(requirements)for(const df of invoiceERPFields())field(df,'.cfg-mobile-erp-fields');
    confirmButton.text(context.invoice_mode==='Automatic Submission'?'Create and Submit Invoice':'Create Invoice Draft');
   }else if(mode==='label'){
    body.html('<div class="alert alert-info"><strong>Create a return custody label</strong><p>Choose the collected Item below and enter the quantity for this label.</p>Old customer return custody only. Pending QC — not available stock. This creates neither ERP stock nor customer credit.</div>'+`<p>Auto print after creation: <b>${context.auto_print_custody_label?'On — one copy':'Off'}</b> (Customer Scan Point setting).</p>`);
    field({fieldname:'return_line',label:'Collected return Item row',fieldtype:'Select',options:[{label:'Choose a returned Item',value:'0'},...(context.custody_lines||[]).map((row,index)=>({label:(index+1)+'. '+row.return_case+' · '+row.item_code+' · '+row.remaining_qty+' '+row.stock_uom+' · '+(row.batch_no||'No Batch')+' · '+(row.expiry_date||'No expiry'),value:String(index+1)}))],default:context.custody_lines.length===1?'1':'0',change:custodySelection});
    field({fieldname:'qty',label:'Quantity on this custody label (stock UOM)',fieldtype:'Float'});custodySelection();confirmButton.text('Create Custody Label');
   }else if(mode==='job'){
    body.html(`<p>${e(jobName)} · ${e(job?.document_name||'')} · ${e(job?.print_format||'')}</p><p>Label Bridge does not acknowledge paper output. After opening it, check the receipt and confirm this segment before continuing. An uncertain result is never retried automatically.</p>`);
    field({fieldname:'reason',label:'Reason for retry or closing an unfinished job',fieldtype:'Small Text',change:update});
    pairingControls(body);body.append('<button class="btn btn-default" data-mobile="abandon">Close Unfinished Job</button>');
    if(job&&frames.length){const progress=copyProgress(job,frames),{page,copy,part,parts,count,label}=progress,frame=frames[page-1],prior=job.segments?.pages?.[String(page)];
     body.append(`<p><b>${e(label)} · Copy ${copy} of ${count} · Part ${part} of ${parts} · ${e(prior?.status||'Not handed off')}</b></p><p>Each click sends one part of one copy. Tear off the recipient copy before opening the office copy.</p>`);
     const canvas=root.document.createElement('canvas');canvas.width=frame.width;canvas.height=frame.height;
     const ctx=canvas.getContext('2d'),image=ctx.createImageData(frame.width,frame.height);
     for(let pixel=0;pixel<frame.width*frame.height;pixel++){const color=frame.bytes[pixel>>3]&(128>>(pixel&7))?0:255,at=pixel*4;image.data[at]=color;image.data[at+1]=color;image.data[at+2]=color;image.data[at+3]=255;}ctx.putImageData(image,0,0);
     canvas.className='cfg-mobile-raster';host.find('.cfg-mobile-preview').append(canvas);
     if(prepared&&!handed){host.find('.cfg-mobile-handoff').html(`<a href="#" class="btn btn-primary cfg-mobile-positive cfg-mobile-open-bridge">Print ${e(label)}${parts>1?' — Part '+part+' of '+parts:''} · Open Label Bridge</a>`);confirmButton.hide();}
     confirmButton.text(prior?'Prepare Explicit Retry of This Segment':'Prepare This Segment for Handoff');
     if(prior)body.append(`<button class="btn btn-primary cfg-mobile-confirmed" data-mobile="printed">${parts===1?e(label)+' printed':'Confirm This Part Printed'}</button><button class="btn btn-warning cfg-mobile-uncertain" data-mobile="unknown">Outcome Unknown</button>`);
    }else{body.append('<p>Preparing preview, or the source has changed. Close this job with a reason if it cannot be resumed.</p>');confirmButton.hide();}
   }
   bindScanner();update();focus();
  }
  async function invoiceFields(){const name=value('delivery_note');if(requirements?.delivery_note===name)return;requirements=null;host.find('.cfg-mobile-erp-fields').empty();
   fields=fields.filter(row=>row.name==='delivery_note');controls=Object.fromEntries(fields.map(row=>[row.name,row.control]));
   if(!name){bindScanner();return;}const ticket=++version;
   const next=await rpc(service+'get_driver_invoice_requirements',{trip_name:options.trip,stop_key:options.stop,delivery_note:name});if(ticket!==version||mode!=='invoice')return;
   if(next.profile_version!==context.profile_version||next.invoice_mode!==context.invoice_mode)throw new Error('Office Invoice policy changed. Refresh Documents and review the current policy.');
   requirements=next;
   if(next.existing_draft)message=`Existing draft ${next.existing_draft} will be reused and will not be auto-submitted.`;
   for(const df of invoiceERPFields())field(df,'.cfg-mobile-erp-fields');
   bindScanner();update();
  }
  async function confirm(){if(loading||c.state.busy||c.state.pending)throw new Error('Resolve the original request before confirming new details.');
   if(mode==='pair')return pairNote?.uri?checkPairing():pairBrowser();
   if(mode==='setup'){const v=values();prefs=prefStore.save({...v,formats:prefs.formats});setupDraft=null;message='Device settings saved. Pairing is managed separately.';mode='choose';draw();return;}
   if(mode==='choose'){const entry=selectedEntry();if(!entry)throw new Error('Choose a document first.');requireReason(reasonRule());message='Checking direct-print access…';update();await lease();
    message='Preparing print job… No new printer handoff has been made.';update();
    prefs=prefStore.save({...prefs,formats:{...prefs.formats,[entry.doctype]:value('format')}});
    const result=await c.mutate(context,'Prepare Mobile Print',{doctype:entry.doctype,name:entry.name,print_format:value('format'),copies:Number(value('copies')),no_letterhead:Number(value('no_letterhead'))||0,reason:value('reason')||'',printer_settings:{dpi:prefs.dpi,printable_width:prefs.printable_width,paper_width_mm:prefs.paper_width_mm}});
    if(result?.status==='Recorded')return stageNext();return result;}
   if(mode==='invoice'){if(!requirements||value('delivery_note')!==requirements.delivery_note)throw new Error('Select a Delivery Note and wait for its Invoice requirements.');
    return c.mutate(context,'Create Sales Invoice',{delivery_note:value('delivery_note'),required_erp_inputs:root.cfg_dispatch_recovery.erpValues(requirements.fields||[],values()),profile_version:context.profile_version,invoice_mode:context.invoice_mode});}
   if(mode==='label'){const line=value('return_line')!==''?context.custody_lines[Number(value('return_line'))-1]:null;if(!line)throw new Error('Choose a collected return Item row.');
    return c.mutate(context,'Create Custody Label',{return_case:line.return_case,return_line:line.return_line,qty:Number(value('qty'))});}
   if(mode==='job'){if(!job||!frames.length)throw new Error('Load the current print job first.');if(!signer.paired())throw new Error('Pair the companion app key first.');await lease();
    return segment('Awaiting Confirmation');}
  }
  async function segment(outcome){const page=nextPage(job,frames);if(!page)throw new Error('All segments are already confirmed.');
   if(outcome==='Awaiting Confirmation'&&job.segments?.pages?.[String(page)])requireReason('Give a retry reason before preparing this segment again. Check the paper first.');
   return c.mutate({...context,stop_key:jobStop},'Record Print Segment',{print_job:job.name,page,frame_hashes:frames.map(row=>row.hash),outcome,reason:value('reason')||''});}
  async function stageNext(){if(!valid()||!job||!frames.length||!signer.paired()||loading||c.state.pending)return;
   const page=nextPage(job,frames);if(!page||job.segments?.pages?.[String(page)]?.status)return;
   await lease();return segment('Awaiting Confirmation');}
  async function pair(){let text;try{text=keyEntry.take();}finally{await controls.signing_key?.set_value('');}await signer.pair(text);message='Signing key paired in memory for this tab.';update();}
  async function pairBrowser(){if(!browserPair?.supported())throw new Error('Browser approval is unavailable. Use the legacy Browser key.');await lease();stopPairPoll();signer.forget();prepared=null;
   if(mode!=='pair')pairReturn=mode;loading=true;message='Creating browser approval request…';update();
   try{const note=await browserPair.begin(pairSource());if(!valid())return;pairNote=note;legacy=false;mode='pair';message='Compare the six-digit code and approve in Label Bridge.';draw();pollLater();}
   finally{loading=false;update();}}
  function startCamera(){stopCamera();if(!f.ui.Scanner)throw new Error('Camera scanner is unavailable. Use the Scanner field.');const ticket=cameraVersion;let accepted=false;
   camera=new f.ui.Scanner({dialog:true,multiple:false,on_scan:data=>{if(accepted||ticket!==cameraVersion||!valid())return;accepted=true;stopCamera();scan(data.decodedText);}});camera.dialog?.$wrapper?.on('hidden.bs.modal.cfg_mobile',focus);}
  async function command(name,node){if(name==='close')return close();if(name==='camera')return startCamera();
   if(name==='retry'||(name==='confirm'&&c.state.pending))return c.retry();if(name==='readback')return c.reconcile();
   if(c.state.pending)throw new Error('Retry or read back the original request first.');
   if(mode==='setup'&&['pair','browser','legacy','forget'].includes(name))setupDraft=values();
   prepared=null;handed=false;
   if(name==='choose-document'){const choice=String($(node).attr('data-choice')||'');if(mode!=='choose'||!context.documents[Number(choice)-1])throw new Error('Choose a current available document.');await controls.document.set_value(choice);formats();return;}
   if(name==='confirm')return confirm();if(name==='pair'){if(!legacy&&browserPair?.supported())return pairBrowser();await pair();if(mode==='job')return stageNext();return;}
   if(name==='browser'){legacy=false;return pairBrowser();}
   if(name==='legacy'){stopPairPoll();pairNote=null;if(mode==='pair')mode=pairReturn;legacy=true;signer.forget();message='Legacy mode: deliberately enter the Browser key shown by the companion app.';draw();return;}
   if(name==='forget'){keyEntry.clear();await controls.signing_key?.set_value('');signer.forget();stopPairPoll();pairNote=null;
    if(browserPair?.supported()){await browserPair.unpair(pairSource());message='Browser key removed here. Also use Remove approved browsers in Label Bridge to remove device trust.';}else message='Signing key forgotten.';draw();return;}
   if(name==='auto'){const chosen=value('document_task');automatic=true;attemptedTasks.clear();await load();return runNext(chosen);}
   if(name==='back'){stopPairPoll();pairNote=null;setupDraft=null;if(c.state.pending){mode='choose';draw();return;}return load();}
   if(name==='setup'){mode='setup';draw();return;}
   if(name==='reset'){setupDraft=null;prefStore.reset();prefs=prefStore.load(context.defaults);message='Device settings reset to office defaults.';draw();return;}
   if(name==='invoice'){if(!options.stop||!context.invoice_sources.length)throw new Error('Select a stop with a submitted Delivery Note and authorized Invoice policy.');mode='invoice';requirements=null;draw();if(value('delivery_note'))await invoiceFields();return;}
   if(name==='label'){if(!options.stop||!context.custody_lines.length)throw new Error('Select the customer stop where the old goods were collected. New labels require unlabelled collected returns awaiting QC receipt; use Documents to reprint an existing label.');mode='label';draw();return;}
   if(name==='resume'){await lease();return showJob($(node).attr('data-job'));}
   if(name==='printed'){const result=await segment('Operator Confirmed');if(result?.status==='Recorded')return stageNext();return result;}if(name==='unknown')return segment('Outcome Unknown');
   if(name==='abandon'){if(!jobName)throw new Error('Select an unfinished job.');requireReason('Give a reason to close this unfinished print job. Check the paper first.');return c.mutate({...context,stop_key:jobStop},'Close Mobile Print',{print_job:jobName,reason:value('reason')||''});}
  }
  function scan(raw){if(String(raw||'').trim().toUpperCase()==='CFG:CMD:DRIVER_CURRENT_CUSTOMER'){options.currentCustomer?.();return Promise.resolve();}if(String(raw||'').trim().toUpperCase()==='CFG:CMD:PRINT_OPEN'){if(mode==='pair')openPairing();else openBridge();return Promise.resolve();}return queue(async()=>{const text=String(raw||'').trim(),upper=text.toUpperCase();if(!text)return;
   const names={PRINT_STOP_DOCUMENTS:'auto',MOBILE_PRINT_BACK:'back',PRINT_SETUP:'setup',CREATE_DRIVER_INVOICE:'invoice',CREATE_RETURN_LABEL:'label',PRINT_PAIR:'pair',PRINT_PAIR_BROWSER:'browser',PRINT_PAIR_LEGACY:'legacy',PRINT_FORGET:'forget',PRINT_CONFIRM:'printed',PRINT_UNKNOWN:'unknown',PRINT_SEND:'confirm',CONFIRM:'confirm',REFRESH:mode==='pair'?'confirm':'readback',CANCEL:'close',DELIVERY_CAMERA:'camera'};
   const key=upper.replace(/^CFG:CMD:/,'');if(names[key])return command(names[key]);
   if(key==='HELP'){message='CREATE_RETURN_LABEL opens collected-return labelling. Customer Scan Point may auto print one new custody label; pairing/browser permission may require a Print tap. Check paper before PRINT_CONFIRM; recovery never automatically resends it. PRINT_STOP_DOCUMENTS resumes the saved customer checklist; two copies pause for separate Print taps. DRIVER_CURRENT_CUSTOMER scrolls to the selected customer, which stays selected after delivery. You can move freely. PRINT_SETUP opens printer settings. PRINT_PAIR starts browser approval (or pairs an explicitly selected legacy key); PRINT_PAIR_BROWSER explicitly selects browser approval. PRINT_OPEN opens the six-digit approval in pairing mode or the ready copy in print mode. Confirm/Refresh checks approval. PRINT_PAIR_LEGACY selects the older app key input; use CFG:SELECT:1–10 to choose inputs, then scan values. PRINT_FORGET removes local browser pairing/key; remove device trust inside Label Bridge too. After checking paper PRINT_CONFIRM stages the next part/copy, waiting for PRINT_OPEN. No automatic resend. Cancel closes safely.';update();return;}
   if(key==='PRINT_NATIVE'){const href=host.find('.cfg-mobile-native').attr('href');if(!href)throw new Error('Choose a document and Print Format.');root.open(href,'_blank','noopener');return;}
   if(loading||c.state.busy||c.state.pending)throw new Error('Resolve the original request before editing or scanning another document.');
   const matches=context.documents.map((row,index)=>({row,index})).filter(({row})=>row.scan_code===text||row.name===text);
   if(mode==='choose'&&matches.length===1){await controls.document.set_value(String(matches[0].index+1));formats();return;}
   if(mode==='choose'&&matches.length>1)throw new Error('More than one document matches this scan. Choose its exact document type.');
   if(upper.startsWith('CFG:CMD:')||/^CFG:SELECT:/.test(upper)||scanner?.state?.field)return scanner?.scan(text);
   throw new Error('Choose an input with a numbered scanner label, then scan its value.');});}
  function close(){if(closed)return;closed=true;autoCustody=null;version++;stopCamera();stopPairPoll();pairNote=null;browserPair?.dispose();root.document?.removeEventListener('visibilitychange',returnedToBrowser);root.removeEventListener?.('focus',returnedToBrowser);keyEntry.clear();if(!options.active()||options.owner()!==owner||options.token()!==token)forget();else if(signer!==memoryKey?.signer)signer.forget();prepared=null;frames=[];job=null;
   releaseLease?.();releaseLease=null;c.close();host.off('.cfg_mobile').empty();options.onClose();}
  host.on('click.cfg_mobile','[data-mobile]',event=>{const node=event.currentTarget,name=$(node).attr('data-mobile');event.preventDefault();queue(()=>command(name,node));});
  host.on('input.cfg_mobile','[data-cfg-print-field="reason"] textarea,[data-cfg-print-field="reason"] input',()=>update());
  host.on('click.cfg_mobile','.cfg-mobile-native',event=>{if(!valid()||loading||c.state.pending||!host.find('.cfg-mobile-native').attr('href'))event.preventDefault();});
  function openBridge(automaticHandoff=false){const original=prepared;try{if(!valid()||loading||c.state.busy||c.state.pending||handed||!leaseReady)throw new Error('Prepare the current operator’s print handoff first.');
    const uri=signer.current(prepared);handed=true;prepared=null;message='Label Bridge opened; physical outcome is unknown. Check the paper, then confirm or record Outcome Unknown.';draw();root.location.href=uri;
   }catch(error){if(automaticHandoff&&['NotAllowedError','SecurityError'].includes(error.name)){prepared=original;handed=false;message='Browser requires a tap. Use Print to open Label Bridge for this ready custody label.';draw();}else{message=options.error(error);update();}}finally{focus();}}
  host.on('click.cfg_mobile','.cfg-mobile-open-bridge',event=>{event.preventDefault();openBridge();});
  function openPairing(){try{if(!valid()||mode!=='pair'||!pairNote?.uri||Date.now()>pairNote.expires)throw new Error('Pairing request expired. Start a fresh request.');root.location.href=pairNote.uri;}catch(error){message=options.error(error);update();}finally{focus();}}
  host.on('click.cfg_mobile','.cfg-mobile-open-pair',event=>{event.preventDefault();openPairing();});
  root.document?.addEventListener('visibilitychange',returnedToBrowser);root.addEventListener?.('focus',returnedToBrowser);
  host.on('keydown.cfg_mobile','.cfg-mobile-scan',event=>{if(!['Enter','Tab'].includes(event.key)||event.shiftKey||event.ctrlKey||event.altKey||event.metaKey||event.isComposing)return;const text=host.find('.cfg-mobile-scan').val();if(!String(text||'').trim())return;event.preventDefault();event.stopPropagation();host.find('.cfg-mobile-scan').val('');scan(text);});
  c.restore(options.trip);draw();queue(async()=>{await load();scheduleAutomatic();});
  return {close,focus,scan,controller:c,refresh:()=>queue(()=>c.state.pending?c.reconcile():load()),valid};
 }
 return {commands,nativeLink,unfinishedJobs,nextStopDocument,documentChecklist,documentChoice,availableDocuments,copies,reviewedFrames,nextPage,copyProgress,pairingEntry,signatureResolver,open,forget};
});
