/* Ad Hoc assignments reuse the Service Task lifecycle and private media APIs. */
(function(root){
 'use strict';
 const API='cfg_kanban.services.adhoc_tasks.',MEDIA='cfg_kanban.services.adhoc_task_media.';
 const pending=new Map();
 const e=value=>root.frappe.utils.escape_html(String(value??''));
 function scope(env){const token=env.token(),employee=env.employee();return {token,employee,
  valid:()=>env.token()===token&&env.employee()===employee&&root.localStorage.getItem('cfg_kanban_operator_session')===token};}
 async function call(method,args,s){const result=(await root.frappe.call({method,args:{...args,operator_session_token:s.token}})).message;if(!s.valid())throw new Error('Operator changed; reopen the Task under the current operator.');return result;}
 function guard(dialog,env,s=scope(env)){
  let ended=false;
  const check=()=>{if(!s.valid()){dialog.hide();return false;}return true;};
  const changed=event=>{if(event.key==='cfg_kanban_operator_session')check();};
  root.addEventListener('storage',changed);
  const timer=root.setInterval(check,1000);
  dialog.$wrapper.one('hidden.bs.modal.cfg_adhoc',()=>{if(ended)return;ended=true;root.clearInterval(timer);root.removeEventListener('storage',changed);dialog.$wrapper[0]?.querySelectorAll('audio').forEach(audio=>{audio.pause();audio.removeAttribute('src');audio.load();});dialog.$wrapper.find('img').removeAttr('src');if(s.valid())env.focus();else dialog.$wrapper.empty();});
  return {valid:()=>!ended&&check(),scope:s};
 }
 function peopleField(people,name,label,required=false){return {fieldname:name,label,fieldtype:'Select',reqd:required,
  options:[{label:'Choose an employee',value:''},...people.map(row=>({label:row.name+' ('+row.employee+')',value:row.employee}))]};}
 function helpersField(people){return {fieldname:'helpers',label:'Named Helpers (optional)',fieldtype:'MultiSelectList',description:'Helpers may be outside this responsibility team. They can view and report after Start; starting requires the team role and Start permission. Only the owner or an authorized supervisor can complete.',
  get_data:text=>people.filter(row=>(row.name+' '+row.employee).toLowerCase().includes(String(text||'').toLowerCase())).map(row=>({value:row.employee,label:row.name,description:row.employee}))};}
 function payload(values){return Object.fromEntries(['task_name','brief','assigned_employee','assigned_supervisor','helpers','responsible_role','due_on','priority','prerequisites','safety','handover','reporting_preset'].map(key=>[key,key==='helpers'?(values[key]||[]):values[key]||null]));}
 const publishFields=[['brief','Task & Briefing'],['safety','Visible Safety Instructions'],['prerequisites','Prerequisites'],['handover','Handover / Post-work Instructions'],['assigned_supervisor','Follow-up Supervisor']];
 function missingBriefing(values){return publishFields.filter(([name])=>!String(values[name]||'').trim());}
 function intentKey(employee,card){return 'cfg_adhoc_launch:'+employee+':'+card;}
 function intent(storage,employee,card,nonce){const key=intentKey(employee,card),old=storage.getItem(key);if(old)return old;const token=nonce();storage.setItem(key,token);return token;}
 async function open(env,cardName=null,taskName=null){
  const s=scope(env),key=s.employee+':'+(taskName||cardName||'choose');
  if(pending.has(key)){pending.get(key).show();return;}
  let original=null;
  if(taskName){original=await call(API+'get_assignment',{task_name:taskName},s);cardName=original.task.adhoc_card;if(original.task.status!=='Ad Hoc Draft')return inspect(env,taskName);}
  const result=await call(API+'launch_context',{card_name:cardName},s);
  if(!cardName){
   if(!result.cards.length)throw new Error('No authorized Ad Hoc Task Card is configured.');
   const selector=new root.frappe.ui.Dialog({title:'Choose Ad Hoc Task Card',fields:[{fieldname:'card',label:'Reusable Card',fieldtype:'Select',reqd:1,
    options:result.cards.map(row=>({value:row.name,label:row.label+' · '+row.company+' · '+row.remaining+' / '+row.limit+' slots available'}))},{fieldname:'adhoc_scanner',label:'Scanner',fieldtype:'Data'}],primary_action_label:'Continue',primary_action:async values=>{if(!g.valid())return;selector.hide();await open(env,values.card);}});
   const g=guard(selector,env,s);selector.show();bindScan(selector,g,()=>selector.get_primary_btn().trigger('click'));return;
  }
  const card=result.cards[0];if(!card)throw new Error('Ad Hoc Card is no longer available.');
  const originalTask=original?.task,photos=[],urls=new Set();let serverPhotos=(original?.media||[]).filter(row=>!row.content_type?.startsWith('audio/')),saved=originalTask?{task:taskName,modified:originalTask.modified}:null,busy=false;
  const launchId=intent(root.localStorage,s.employee,cardName,()=>root.frappe.utils.get_random(32));
  const fields=[{fieldtype:'HTML',options:`<div class="alert alert-info">${e(card.label)} · ${e(card.company)}<br><b>${card.active_count} / ${card.limit} active · ${card.remaining} slots available</b></div>`},
   {fieldname:'launch_status',fieldtype:'HTML'},
   {fieldname:'task_name',label:'Task / Operation Name',fieldtype:'Data',reqd:1},
   {fieldname:'brief',label:'Task & Briefing',fieldtype:'Small Text',description:'Required before Publish: why we do this task, what we are going to do, and what the expected result is. Drafts may be saved incomplete.'},
   peopleField(result.people,'assigned_employee','Operator in Charge',true),
   {...peopleField(result.supervisors||[],'assigned_supervisor','Follow-up Supervisor'),default:card.default_supervisor,description:'Required before Publish. Responsible for follow-up; any authorised supervisor may review. The actual reviewer is recorded separately.'},
   {fieldname:'due_on',label:'Due By',fieldtype:'Datetime'},
   {fieldname:'responsible_role',label:'Team / Kanban Responsibility',fieldtype:'Select',options:result.responsibilities,default:card.default_responsibility,reqd:1},
   helpersField(result.people),{fieldname:'priority',label:'Priority',fieldtype:'Select',options:['Low','Normal','High','Urgent'],default:'Normal'},
   {fieldtype:'Section Break',label:'Reporting (optional)',collapsible:1},
   {fieldname:'reporting_preset',label:'Reporting Preset',fieldtype:'Select',options:['',...(card.preset_options||card.presets).map(row=>typeof row==='string'?{value:row,label:e(row)}:{value:row.value,label:e(row.label)})],description:'Choose by Schedule Name and ID. Blank uses notes and photos. The selected dynamic fields are saved on this assignment.'},
   {fieldtype:'Section Break',label:'Prerequisites · required before Publish',collapsible:1},{fieldname:'prerequisites',label:'Prerequisites',fieldtype:'Small Text',description:'Required before Publish: materials, tools, checks or conditions needed before work starts. State explicitly if none are needed.'},
   {fieldtype:'Section Break',label:'Visible Safety Instructions · required before Publish',collapsible:1},{fieldname:'safety',label:'Visible Safety Instructions',fieldtype:'Small Text',description:'Required before Publish: hazards, PPE and safe working instructions. Voice is optional and does not replace this visible text.'},
   {fieldtype:'Section Break',label:'Handover / Post-work · required before Publish',collapsible:1},{fieldname:'handover',label:'Handover / Post-work Instructions',fieldtype:'Small Text',description:'Required before Publish: where to leave the finished work, who to notify, and any cleanup or handover checks.'},
   {fieldtype:'Section Break',label:'Instruction Pictures',collapsible:1},
   {fieldname:'pictures',fieldtype:'HTML',options:`<p>Up to ${card.instruction_photos} pictures, ${card.photo_max_mb} MB each. These are supervisor instructions.</p><label class="btn btn-default">Take / Choose Photos<input class="cfg-adhoc-photo-picker" type="file" accept="image/jpeg,image/png,image/webp" capture="environment" multiple hidden></label><div class="cfg-adhoc-photos"></div>`},
   {fieldname:'adhoc_scanner',label:'Scanner',fieldtype:'Data',description:'CFG:SELECT:1–10 selects an input. CONFIRM publishes; ADHOC_TASK_DRAFT saves privately; CANCEL closes.'}];
  const dialog=new root.frappe.ui.Dialog({title:originalTask?'Edit Private Ad Hoc Draft':'New Ad Hoc Task',fields,primary_action_label:'Publish Assigned',primary_action:()=>submit(true)});
  const g=guard(dialog,env,s);pending.set(key,dialog);
  const voices=[];dialog.__cfg_voice_controls={};if(card.voice_enabled){for(const field of ['brief','prerequisites','safety','handover']){const voice=root.cfg_task_voice.mount(dialog.get_field(field).$wrapper,{scope:s,field,seconds:card.voice_seconds,maximumBytes:card.voice_max_mb*1024*1024,existing:(original?.media||[]).find(row=>row.voice_field===field),taskName:()=>saved?.task,remove:id=>call(MEDIA+'archive',{task_name:saved.task,media_id:id},s)});voices.push(voice);dialog.__cfg_voice_controls[field]=voice;}}
  const status=message=>{if(g.valid())dialog.get_field('launch_status').$wrapper.text(message);};
  function publicationWarning(missing){
   const message='Complete before publishing: '+missing.map(row=>row[1]).join(', ')+'. You can still Save Private Draft.';status(message);
   dialog.get_field('launch_status').$wrapper[0].setAttribute('role','alert');
   for(const [name]of publishFields){const control=dialog.get_field(name),invalid=missing.some(row=>row[0]===name);control.$wrapper[0].classList.toggle('has-error',invalid);if(invalid)control.$input[0].setAttribute('aria-invalid','true');else control.$input[0].removeAttribute('aria-invalid');}
   for(const [name]of missing){const wrapper=dialog.get_field(name).$wrapper[0],details=wrapper.closest('details');if(details)details.open=true;const section=wrapper.closest('.form-section');if(section?.classList.contains('collapsed'))section.querySelector('.section-head')?.click();}
   const warning=new root.frappe.ui.Dialog({title:'Complete required task fields',fields:[{fieldtype:'HTML',options:'<div role="alert"><p>This task has not been published. Complete these fields:</p><ul>'+missing.map(row=>'<li>'+e(row[1])+'</li>').join('')+'</ul><p>Your entries are kept. You can still Save Private Draft.</p></div>'},{fieldname:'adhoc_scanner',label:'Scanner',fieldtype:'Data',description:'CONFIRM or CANCEL returns to the task without publishing.'}],primary_action_label:'Return to Task',primary_action:()=>warning.hide()});
   dialog.__cfg_validation=warning;const warningGuard=guard(warning,{...env,focus:()=>{}},s);
   warning.$wrapper.one('hidden.bs.modal.cfg_adhoc_validation',()=>{dialog.__cfg_validation=null;root.setTimeout(()=>{if(!g.valid())return;const control=dialog.get_field(missing[0][0]);control.$input[0]?.focus({preventScroll:true});control.$wrapper[0]?.scrollIntoView({block:'center'});},0);});
   warning.show();bindScan(warning,warningGuard,()=>warning.hide());
  }
  const pictureHost=dialog.get_field('pictures').$wrapper;
  function paint(){if(!g.valid())return;pictureHost.find('.cfg-adhoc-photos').html([
   ...serverPhotos.map(row=>`<div>${e(row.original_filename)} · ${e(row.status)} <button type="button" class="btn btn-default cfg-adhoc-preview" data-media="${e(row.media_id)}">Preview</button> <button type="button" class="btn btn-danger cfg-adhoc-remove-server" data-media="${e(row.media_id)}">Remove</button></div>`),
   ...photos.map((row,index)=>`<div class="cfg-adhoc-photo"><img src="${e(row.url)}" alt="${e(row.file.name)}" style="max-width:180px;max-height:150px"><button type="button" class="btn btn-danger cfg-adhoc-remove" data-index="${index}">Remove</button></div>`)].join(''));}
  pictureHost.on('change','.cfg-adhoc-photo-picker',event=>{if(busy||!g.valid())return;try{const files=Array.from(event.target.files||[]);if(files.length+photos.length+serverPhotos.length>card.instruction_photos)throw new Error('Instruction photo limit exceeded.');for(const file of files){if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>card.photo_max_mb*1024*1024)throw new Error('Choose a supported photo within this Card size limit.');}for(const file of files){const url=URL.createObjectURL(file);urls.add(url);photos.push({file,url,key:root.frappe.utils.get_random(32)});}paint();}catch(error){status(error.message);}finally{event.target.value='';}});
  pictureHost.on('click','.cfg-adhoc-remove',async event=>{if(busy||!g.valid())return;const index=Number(event.currentTarget.dataset.index),photo=photos[index];if(photo.media_id)await call(MEDIA+'archive',{task_name:saved.task,media_id:photo.media_id},s);URL.revokeObjectURL(photo.url);urls.delete(photo.url);photos.splice(index,1);paint();});
  pictureHost.on('click','.cfg-adhoc-preview',async event=>{const view=await call(MEDIA+'view',{task_name:saved.task,media_id:event.currentTarget.dataset.media},s);if(g.valid())root.open(view.url,'_blank','noopener,noreferrer');});
  pictureHost.on('click','.cfg-adhoc-remove-server',async event=>{if(busy||!g.valid())return;const id=event.currentTarget.dataset.media;await call(MEDIA+'archive',{task_name:saved.task,media_id:id},s);serverPhotos=serverPhotos.filter(row=>row.media_id!==id);paint();});
  async function submit(publish){if(busy||!g.valid())return;const values=dialog.get_values();if(!values)return;
   const missing=publish?missingBriefing(values):[];
   if(missing.length){if(!dialog.__cfg_validation)publicationWarning(missing);return;}
   for(const [name]of publishFields){const control=dialog.get_field(name);control.$wrapper[0].classList.remove('has-error');control.$input[0].removeAttribute('aria-invalid');}
   busy=true;voices.forEach(voice=>voice.setLocked(true));dialog.get_primary_btn().prop('disabled',true);
   try{if(voices.some(voice=>voice.isBusy()))throw new Error('Stop recording or wait for voice validation to finish before saving.');status('Saving private draft…');saved=await call(API+'save_draft',{card_name:cardName,values:payload(values),event_token:launchId,expected_modified:saved?.modified,task_name:saved?.task},s);
    if(saved.status!=='Ad Hoc Draft'){status('Existing assignment: '+saved.task+' · '+saved.status);root.localStorage.removeItem(intentKey(s.employee,cardName));dialog.hide();if(['Cancelled','Bypassed'].includes(saved.status))root.frappe.msgprint('The previous assignment was closed. Open New Ad Hoc Task again for a fresh assignment.');await env.refresh();return;}
    for(const photo of photos){if(photo.media_id)continue;status('Uploading instruction picture '+photo.file.name+'…');const upload=await call(MEDIA+'create_upload_url',{task_name:saved.task,stage:'instruction',original_filename:photo.file.name,content_type:photo.file.type,size_bytes:photo.file.size,idempotency_key:photo.key},s);
     if(upload.already_available){photo.media_id=upload.media.media_id;continue;}const body=new FormData();Object.entries(upload.fields||{}).forEach(([k,v])=>body.append(k,v));body.append('file',photo.file);const response=await fetch(upload.url,{method:upload.method,body,credentials:'omit'});if(!response.ok)throw new Error('Private photo upload failed. Retry this draft.');if(!g.valid())return;
     await call(MEDIA+'confirm_upload',{task_name:saved.task,media_id:upload.media_id,confirmation_token:upload.confirmation_token},s);photo.media_id=upload.media_id;}
    for(const voice of voices){status('Saving and validating voice…');await voice.upload(saved.task,'instruction',null);}
    if(publish){const done=await call(API+'publish',{task_name:saved.task,expected_modified:saved.modified},s);status('Assigned: '+done.task);root.localStorage.removeItem(intentKey(s.employee,cardName));dialog.hide();await env.refresh();}
    else{status('Private draft saved: '+saved.task+'. It occupies no active slot.');await env.refresh();}
   }catch(error){if(g.valid())status(error.message||'Could not save. Keep this draft and retry the original request.');}
   finally{busy=false;voices.forEach(voice=>voice.setLocked(false));if(g.valid())dialog.get_primary_btn().prop('disabled',false);}
  }
  dialog.set_secondary_action_label('Save Private Draft');dialog.set_secondary_action(()=>submit(false));
  dialog.$wrapper.one('hidden.bs.modal.cfg_adhoc_files',()=>{dialog.__cfg_validation?.hide();pending.delete(key);voices.forEach(voice=>voice.dispose());for(const url of urls)URL.revokeObjectURL(url);photos.length=0;});
  dialog.show();if(originalTask)dialog.set_values({task_name:originalTask.task_name,brief:originalTask.adhoc_brief,assigned_employee:originalTask.assigned_employee,
   assigned_supervisor:originalTask.assigned_supervisor||card.default_supervisor,
   helpers:originalTask.adhoc_helpers.map(row=>row.employee),due_on:originalTask.due_on,responsible_role:originalTask.responsible_role,priority:originalTask.priority,
   prerequisites:originalTask.adhoc_prerequisites,safety:originalTask.adhoc_safety,handover:originalTask.adhoc_handover,reporting_preset:originalTask.adhoc_reporting_preset});
  paint();bindScan(dialog,g,()=>submit(true),()=>submit(false));
 }
 function bindScan(dialog,g,confirm,draft=null){
  const names=()=>dialog.fields.filter(row=>row.fieldname&&!['HTML','Section Break','Column Break'].includes(row.fieldtype)&&row.fieldname!=='adhoc_scanner'&&!dialog.fields_dict[row.fieldname]?.df.hidden&&!dialog.fields_dict[row.fieldname]?.df.read_only).map(row=>row.fieldname);
  let page=0,selected=names()[0],valueMode=false;
  const input=dialog.fields_dict.adhoc_scanner;if(!input)throw new Error('Scanner input is missing from this task form.');
  function options(){const df=dialog.fields_dict[selected]?.df||{};let rows=df.fieldtype==='MultiSelectList'?df.get_data?.(''):df.fieldtype==='Select'?df.options:[];
   if(typeof rows==='string')rows=rows.split('\n');if(!Array.isArray(rows))return [];
   return rows.map(row=>typeof row==='string'?{value:row,label:row}:row).filter(row=>row.value!==''&&row.value!=null);}
  const choices=()=>valueMode?options():names().map(name=>({value:name,label:dialog.fields_dict[name].df.label}));
  function help(){const rows=choices();page=Math.min(page,Math.max(0,Math.ceil(rows.length/10)-1));input.df.description=(valueMode?'Choose '+dialog.fields_dict[selected].df.label:'Choose input')+' · Page '+(page+1)+' · '+rows.slice(page*10,page*10+10).map((row,index)=>(index+1)+'. '+row.label).join(' · ')+' · NEXT/PREVIOUS_MATERIALS pages; ADHOC_TASK_FIELDS returns to inputs; ADHOC_TASK_CLEAR_FIELD clears the selected input.';input.refresh();}
  async function setValue(value){if(selected==='helpers'){const values=dialog.get_value(selected)||[];await dialog.set_value(selected,[...new Set([...values,value])]);}else await dialog.set_value(selected,value);valueMode=false;page=0;}
  help();input.$input.on('keydown.cfg_adhoc',async event=>{
   if(!['Enter','Tab'].includes(event.key))return;const raw=String(dialog.get_value('adhoc_scanner')||'').trim();if(!raw)return;
   event.preventDefault();dialog.set_value('adhoc_scanner','');if(!g.valid())return;
   try{
    const command=raw.toUpperCase();
    if(command==='CFG:CMD:HELP'){help();return;}
    const voiceAction={'CFG:CMD:VOICE_RECORD':'record','CFG:CMD:VOICE_STOP':'stop','CFG:CMD:VOICE_PLAY':'play','CFG:CMD:VOICE_REMOVE':'remove'}[command];
    if(voiceAction){const control=dialog.__cfg_voice_controls?.[selected];if(!control)throw new Error('Select the instruction or Notes field that has voice controls first.');await control[voiceAction]();return;}
    if(command==='CFG:CMD:CANCEL'){dialog.hide();return;}
    if(['CFG:CMD:CONFIRM','CFG:CMD:ADHOC_TASK_PUBLISH'].includes(command))return await confirm();
    if(command==='CFG:CMD:ADHOC_TASK_DRAFT'&&draft)return await draft();
    if(command==='CFG:CMD:ADHOC_TASK_FIELDS'){valueMode=false;page=0;help();return;}
    if(['CFG:CMD:NEXT_MATERIALS','CFG:CMD:PREVIOUS_MATERIALS'].includes(command)){page=Math.max(0,page+(command.includes('NEXT_')?1:-1));help();return;}
    if(command==='CFG:CMD:ADHOC_TASK_CLEAR_FIELD'){await dialog.set_value(selected,selected==='helpers'?[]:'');help();return;}
    const match=raw.match(/^CFG:SELECT:(10|[1-9])$/i);
    if(match){const choice=choices()[page*10+Number(match[1])-1];if(!choice)throw new Error('Choose a displayed number.');
     if(valueMode)await setValue(choice.value);else{selected=choice.value;page=0;valueMode=options().length>0;}
    }else await setValue(raw);
    help();
   }catch(error){root.frappe.msgprint(error.message);}finally{if(g.valid()&&!dialog.__cfg_validation)input.$input[0]?.focus({preventScroll:true});}
  });input.$input[0]?.focus({preventScroll:true});
 }
 async function inspect(env,name){const s=scope(env),data=await call(API+'get_assignment',{task_name:name},s),task=data.task;
  const actors=data.actors||{},history=[['Started',task.started_by,task.started_on],['Completed / Submitted',task.completed_by,task.completed_on],['Verified',task.verified_by,task.verified_on]].filter(row=>row[1]).map(row=>`<div><b>${row[0]}</b>: ${e(actors[row[1]]||row[1])} · ${e(row[2])}</div>`).join('');
  const fields=[{fieldtype:'HTML',options:`<h4>${e(task.task_name)}</h4><p><b>${e(task.status)}</b> · ${e(task.adhoc_owner_name)} · Due: ${e(task.due_on||'Undated')}</p><p>Follow-up Supervisor: ${e(data.actors?.[task.assigned_supervisor]||task.assigned_supervisor||'Unassigned')}</p>${history}<h5>Task &amp; Briefing</h5><p>${e(task.adhoc_brief)}</p>${[['Prerequisites',task.adhoc_prerequisites],['Visible Safety Instructions',task.adhoc_safety],['Handover / Post-work Instructions',task.adhoc_handover]].filter(row=>row[1]).map(row=>`<h5>${row[0]}</h5><p>${e(row[1])}</p>`).join('')}`},
   {fieldname:'pictures',fieldtype:'HTML',options:data.media.map(row=>`<div><b>${row.evidence_kind==='instruction'?'Supervisor instruction':'Operator progress'}</b> · ${e(row.original_filename)} · ${e(row.operator_employee)}${row.audio_url?`<audio controls preload="none" src="${e(row.audio_url)}"></audio>`:''}${row.preview_url?`<br><img src="${e(row.preview_url)}" alt="${e(row.original_filename)}" loading="lazy" style="max-width:240px;max-height:180px">`:''} <button type="button" class="btn btn-default cfg-adhoc-view" data-media="${e(row.media_id)}">View</button></div>`).join('')}];
  const dialog=new root.frappe.ui.Dialog({title:'Task Instructions and Evidence',fields});const g=guard(dialog,env,s);dialog.show();
  dialog.get_field('pictures').$wrapper.on('click','.cfg-adhoc-view',async event=>{const result=await call(MEDIA+'view',{task_name:name,media_id:event.currentTarget.dataset.media},s);if(g.valid())root.open(result.url,'_blank','noopener,noreferrer');});
 }
 async function reassign(env,task){const s=scope(env),api=task.adhoc_card?API:'cfg_kanban.services.task_assignments.',data=await call(api+'team_context',{task_name:task.name},s);const dialog=new root.frappe.ui.Dialog({title:'Change Task Responsibility',fields:[peopleField(data.people,'assigned_employee','Operator in Charge',Boolean(task.adhoc_card)),peopleField(data.supervisors||[],'assigned_supervisor','Follow-up Supervisor',true),...(task.adhoc_card?[helpersField(data.people)]:[]),{fieldname:'reason',label:'Reassignment Reason',fieldtype:'Small Text',reqd:1},{fieldname:'adhoc_scanner',label:'Scanner',fieldtype:'Data'}],primary_action_label:'Confirm Reassignment',primary_action:async values=>{if(!g.valid())return;await call(api+'reassign',{task_name:task.name,...values,expected_modified:data.modified},s);dialog.hide();await env.refresh();}});const g=guard(dialog,env,s);dialog.show();dialog.set_values({assigned_employee:data.assigned_employee,assigned_supervisor:data.assigned_supervisor,...(task.adhoc_card?{helpers:data.helpers}:{})});bindScan(dialog,g,()=>dialog.get_primary_btn().trigger('click'));}
 const api={open,inspect,reassign,guard,scope,payload,intent,bindScan,missingBriefing};
 root.cfg_adhoc_tasks=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);
