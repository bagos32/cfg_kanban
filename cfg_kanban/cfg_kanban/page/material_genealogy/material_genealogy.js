frappe.pages['material-genealogy'].on_page_load = async function(wrapper) {
 const page=frappe.ui.make_app_page({parent:wrapper,title:__('Material Genealogy Explorer'),single_column:true});
 const SESSION='cfg_kanban_operator_session',state={data:null,sections:[],section:'nodes',choices:null,choicePage:0,identifying:false};
 const e=value=>frappe.utils.escape_html(String(value==null?'Unavailable':value));
 const active=()=>frappe.get_route()[0]==='material-genealogy';
 const token=()=>{try{return localStorage.getItem(SESSION);}catch(_){return null;}};
 const $scanner=$(`<div class="frappe-card cfg-genealogy-scanner"><h3>${__('Scan Any Physical Stock Tag')}</h3>
  <p>${__('Read-only upstream/downstream evidence. Restricted Company segments remain private. Stock actions stay in their existing panels.')}</p>
  <div class="cfg-genealogy-scan-row"><input class="form-control genealogy-scan-input" autocomplete="off" spellcheck="false">
  <button class="btn btn-primary find-genealogy">${__('Find Trace')}</button><button class="btn btn-default camera-genealogy">${__('Scan with Camera')}</button>
  <button class="btn btn-default identify-genealogy">${__('Identify Operator')}</button></div>
  <div class="genealogy-identity"></div><div class="genealogy-message text-muted">${__('Scanner ready')}</div><div class="genealogy-choices"></div></div>`).appendTo(page.main);
 const $result=$('<div class="cfg-genealogy-result mt-3"></div>').appendTo(page.main);
 function focus(){if(active()&&window.matchMedia('(min-width: 768px) and (hover: hover)').matches)setTimeout(()=>$scanner.find('.genealogy-scan-input').trigger('focus').select(),40);}
 function message(value){$scanner.find('.genealogy-message').text(value);}
 function clear(value){state.data=null;state.choices=null;$result.empty();$scanner.find('.genealogy-choices').empty();message(value||__('Scanner ready'));}
 function error(value){let text=value?.message||__('Genealogy could not be loaded. Review the validation message.');
  try{const messages=JSON.parse(value?._server_messages||value?.responseJSON?._server_messages||'[]');if(messages.length)text=JSON.parse(messages[0]).message;}catch(_){}
  message(text);focus();}
 await frappe.require('/assets/cfg_kanban/js/genealogy_client.js');
 const client=window.cfg_genealogy_client.create({
  call:async(method,args)=>(await frappe.call({method,args})).message,token,user:()=>frappe.session.user,active,
  clear,error,context(value){state.identifying=value.authenticated===false;
   if(value.sections)state.sections=value.sections;
   $scanner.find('.genealogy-identity').text(value.operator_required?(value.employee?__('Employee: {0}',[value.employee]):__('Scan your operator QR before stock tags.')):__('Native ERPNext read permissions'));
  },data(value){state.data=value;render();message(__('Fresh trace loaded. Existing stock and pending evidence are shown separately.'));focus();},
  openPrint:()=>window.open('','_blank'),openReference:value=>frappe.set_route('Form',value.doctype,value.name)
 });
 function reference(value){if(!value)return '<span class="text-muted">—</span>';
  if(value.restricted)return e(value.label||__('Restricted reference'));
  const label=e(`${value.doctype}: ${value.name}`);
  return value.can_open?`<button class="btn btn-link genealogy-reference" data-doctype="${e(value.doctype)}" data-name="${e(value.name)}">${label}</button>`:
   `${label}<small> ${__('Reference only')}</small>`;}
 function cell(value){
  if(value==null)return '<span class="text-muted">'+__('Unavailable')+'</span>';
  if(Array.isArray(value))return value.map(cell).join('<br>')||'—';
  if(typeof value==='object'){
   if(value.restricted)return e(value.label||value.visible_code||__('Restricted Company segment'));
   if(value.doctype)return reference(value);
   if(value.visible_code)return e(value.visible_code);
   return Object.entries(value).map(([key,item])=>`${e(key)}: ${cell(item)}`).join('<br>');
  }
  return e(value);
 }
 function cards(title,rows){return `<section class="frappe-card"><h3>${__(title)}</h3>${(rows||[]).map(row=>row.restricted?
  `<div class="alert alert-warning">${e(row.visible_code)} · ${__('Details restricted; this is not an alternate Stock Tag.')}</div>`:
  `<button class="btn btn-default open-unit" data-code="${e(row.visible_code)}"><strong>${e(row.visible_code)}</strong> · ${e(row.item_code)} · ${__('Generation')} ${Math.abs(row.level||0)}</button>`).join('')||`<p>${__('No authorized tags on this page')}</p>`}</section>`;}
 function paging(key){const value=state.data?.pagination?.[key];if(!value)return '';
  return `<div class="genealogy-paging"><button class="btn btn-default genealogy-page" data-section="${e(key)}" data-direction="previous" ${value.previous?'':'disabled'}>${__('Previous Page')}</button>
   <span>${__('Page')} ${value.page}</span><button class="btn btn-default genealogy-page" data-section="${e(key)}" data-direction="next" ${value.next?'':'disabled'}>${__('Next Page')}</button></div>`;}
 function table(section){const rows=state.data[section.key]||[],columns=section.columns;
  return `<section class="frappe-card cfg-genealogy-table" data-section="${e(section.key)}"><h3>${__(section.title)}</h3>${paging(section.key)}
   <div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>${columns.map(([,label])=>`<th>${__(label)}</th>`).join('')}</tr></thead><tbody>
   ${rows.map(row=>row.restricted?`<tr><td colspan="${columns.length}">${__('Restricted Company or source evidence')}</td></tr>`:
    `<tr>${columns.map(([field])=>`<td>${cell(row[field])}</td>`).join('')}</tr>`).join('')||`<tr><td colspan="${columns.length}">${__('No authorized evidence on this page')}</td></tr>`}
   </tbody></table></div></section>`;}
 function render(){const data=state.data;if(!data)return;
  if(!data.activated){$result.html(`<div class="frappe-card"><h3>${e(data.identity?.visible_code)}</h3><p>${__('This registered identity has not been activated as a Handling Unit. No ERP stock or material genealogy is implied.')}</p></div>`);return;}
  const unit=data.focus;
  $result.html(`${(data.notices||[]).map(value=>`<div class="alert alert-warning">${e(value)}</div>`).join('')}
   <div class="frappe-card cfg-genealogy-focus"><h2>${e(unit.visible_code)}</h2><strong>${e(unit.item_code)}</strong>
   <button class="btn btn-primary print-genealogy">${__('Print Trace Report')}</button>
   <p>${__('Exact Handling Unit')} · ${e(data.permission_mode)} · ${__('Generated')} ${e(data.generated_on)}</p>
   <div class="cfg-genealogy-facts">${[['Company',unit.inventory_company],['Current Location',unit.current_warehouse||unit.physical_custodian],
    ['Batch',unit.batch_no||__('No Batch')],['Packed On',unit.packed_on],['Expiry',unit.expiry_date],['Current Qty',unit.current_qty],['Available Qty',unit.available_qty],['UOM',unit.stock_uom],
    ['Lifecycle',[unit.identity_state,unit.movement_state,unit.quality_state].filter(Boolean).join(' · ')]]
    .map(([label,value])=>`<div><small>${__(label)}</small><strong>${cell(value)}</strong></div>`).join('')}</div>
    <p>${__('ERP Origin')}: ${reference(unit.origin)}</p><p>${(unit.references||[]).map(reference).join(' · ')}</p>
    <h4>${__('Inherited Product Attributes / Expiry')}</h4>${(unit.inherited_fields||[]).map(field=>`<p><strong>${e(field.label)}</strong>: ${cell(field.value_scope==='Shared Value'?field.value:field.reports)}<small> · ${e(field.provenance)}</small></p>`).join('')||'<p>—</p>'}</div>
   ${paging('nodes')}<div class="cfg-genealogy-columns">${cards('Upstream Materials',data.upstream)}${cards('Downstream Products',data.downstream)}</div>${cards('Related Recorded Materials',data.related)}
   <p class="text-muted">${__('Tables show current authorized pages. Choose a section, then Next / Previous Page. Print rechecks authorization and states any remaining limits.')}</p>
   ${state.sections.filter(section=>!['upstream','downstream','related'].includes(section.key)).map(table).join('')}`);
  $result.find('.open-unit').on('click',function(){load($(this).data('code'));});
  $result.find('.print-genealogy').on('click',()=>client.print().finally(focus));
  $result.find('.genealogy-reference').on('click',function(){client.reference({doctype:$(this).data('doctype'),name:$(this).data('name'),can_open:true});});
  $result.find('.genealogy-page').on('click',function(){changePage($(this).data('section'),$(this).data('direction'));});
 }
 async function changePage(section,direction){const cursor=state.data?.pagination?.[section]?.[direction],root=state.data?.focus?.name;
  if(cursor&&root){state.section=section;await client.scan(null,cursor,root);}focus();}
 function choices(kind){const rows=kind==='sections'?[{key:'nodes',label:__('Tag generations')},...state.sections.filter(s=>state.data?.pagination?.[s.key]).map(s=>({key:s.key,label:__(s.title)}))]:
  [...(state.data?.upstream||[]),...(state.data?.downstream||[]),...(state.data?.related||[])].filter(r=>!r.restricted).map(r=>({key:r.visible_code,label:r.visible_code}));
  state.choices={kind,rows};state.choicePage=0;renderChoices();}
 function renderChoices(){if(!state.choices)return;$scanner.find('.genealogy-choices').html(`<div class="alert alert-info">${__('Scan Select 1–10, then use Next/Previous Material Choices for more choices.')}<br>
  ${state.choices.rows.slice(state.choicePage*10,state.choicePage*10+10).map((r,i)=>`${i+1}. ${e(r.label)}`).join('<br>')}</div>`);focus();}
 async function login(raw,pin){let credential=raw;try{credential=new URLSearchParams(new URL(raw).hash.replace(/^#/,'' )).get('operator')||raw;}catch(_){}
  client.clear();try{const result=(await frappe.call({method:'cfg_kanban.api.operator.login_operator',args:{token:credential,pin,station:localStorage.getItem('cfg_kanban_station')||''}})).message;
   localStorage.setItem(SESSION,result.session_token);state.identifying=false;await client.start();message(__('Operator identified. Scan the Stock Tag.'));return true;
  }catch(value){error(value);focus();return false;}finally{focus();}}
 function identify(){client.clear();state.identifying=true;message(__('Scan your operator QR, or enter the credential and PIN in Identify Operator.'));focus();}
 function identifyDialog(){identify();const dialog=new frappe.ui.Dialog({title:__('Identify Genealogy Operator'),fields:[
  {fieldname:'token',label:__('Operator Credential'),fieldtype:'Data',reqd:1},{fieldname:'pin',label:__('PIN'),fieldtype:'Password'}],
  primary_action_label:__('Continue'),primary_action:async values=>{if(await login(values.token,values.pin))dialog.hide();}});dialog.show();}
 async function load(raw){const value=String(raw||$scanner.find('.genealogy-scan-input').val()||'').trim();if(!value)return focus();
  $scanner.find('.genealogy-scan-input').val('');const command=value.toUpperCase();
  if(command==='CFG:CMD:LOGISTICS_PANEL')return frappe.set_route('kanban-logistics');
  if(['CFG:CMD:CANCEL','CFG:CMD:NEXT_CARD'].includes(command)){client.clear();focus();return;}
  if(command==='CFG:CMD:SWITCH_OPERATOR')return identify();
  if(command==='CFG:CMD:GENEALOGY_PRINT')return client.print().finally(focus);
  if(command==='CFG:CMD:GENEALOGY_SECTIONS')return choices('sections');
  if(command==='CFG:CMD:GENEALOGY_TAGS')return choices('tags');
  if(['CFG:CMD:NEXT_MATERIALS','CFG:CMD:PREVIOUS_MATERIALS'].includes(command)&&state.choices){
   state.choicePage=Math.max(0,Math.min(Math.ceil(state.choices.rows.length/10)-1,state.choicePage+(command.includes('PREVIOUS')?-1:1)));return renderChoices();}
  if(['CFG:CMD:GENEALOGY_NEXT','CFG:CMD:GENEALOGY_PREVIOUS'].includes(command))return changePage(state.section,command.endsWith('NEXT')?'next':'previous');
  if(['CFG:CMD:GENEALOGY_REFRESH','CFG:CMD:GENEALOGY'].includes(command)){if(state.data?.focus)return client.scan(state.data.focus.visible_code);focus();return;}
  if(command==='CFG:CMD:CAMERA_CARD')return camera();
  if(command==='CFG:CMD:HELP'){message(__('Genealogy: scan a Stock Tag; GENEALOGY_TAGS or GENEALOGY_SECTIONS then Select 1–10. GENEALOGY_NEXT / PREVIOUS page the selected section. GENEALOGY_PRINT prints fresh authorized evidence. GENEALOGY_REFRESH refreshes. CANCEL clears. LOGISTICS_PANEL returns. All commands use CFG:CMD:.'));return focus();}
  const selected=/^(?:CFG:SELECT:)?([1-9]|10)$/.exec(command);
  if(selected&&state.choices){const choice=state.choices.rows[state.choicePage*10+Number(selected[1])-1],kind=state.choices.kind;state.choices=null;$scanner.find('.genealogy-choices').empty();
   if(choice){if(kind==='tags')await client.scan(choice.key);else{state.section=choice.key;message(__('Selected section: {0}',[choice.label]));}}return focus();}
  if(command.startsWith('CFG:CMD:')){message(__('This command does not apply to read-only genealogy.'));return focus();}
  if(state.identifying)return login(value);
  await client.scan(value);focus();
 }
 function camera(){if(!frappe.ui?.Scanner)return message(__('Use the scanner input on this device.'));
  new frappe.ui.Scanner({dialog:true,multiple:false,on_scan:value=>load(value.decodedText),on_hide:focus});}
 $scanner.find('.genealogy-scan-input').on('keydown',event=>{if(['Enter','Tab'].includes(event.key)&&!event.shiftKey&&String($scanner.find('.genealogy-scan-input').val()||'').trim()){event.preventDefault();load();}});
 $scanner.find('.find-genealogy').on('click',()=>load());$scanner.find('.camera-genealogy').on('click',camera);$scanner.find('.identify-genealogy').on('click',identifyDialog);
 page.add_inner_button(__('Clear'),()=>{client.clear();focus();});page.add_inner_button(__('Back to Logistics'),()=>frappe.set_route('kanban-logistics'));
 page.add_inner_button(__('Scanner Help'),()=>load('CFG:CMD:HELP'));
 let timer;
 function ensureTimer(){if(!timer)timer=setInterval(()=>client.check(),10000);}
 wrapper.cfg_kanban_sync_genealogy_route=async()=>{client.clear();ensureTimer();const ctx=await client.start();if(!ctx)return;
  const pending=frappe.route_options?.cfg_genealogy_command;if(pending)delete frappe.route_options.cfg_genealogy_command;
  const value=frappe.get_route()[1];if(value&&ctx.authenticated!==false)await client.scan(decodeURIComponent(value));
  if(pending&&ctx.authenticated!==false)await load(pending);focus();};
 frappe.router?.on('change',()=>{if(!active()){client.clear();clearInterval(timer);timer=null;}});
 window.addEventListener('storage',event=>{if(event.key===SESSION)client.check();});
 window.addEventListener('focus',()=>client.check());
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)client.check();});
 await wrapper.cfg_kanban_sync_genealogy_route();
};
frappe.pages['material-genealogy'].on_page_show=function(wrapper){wrapper.cfg_kanban_sync_genealogy_route?.();};
