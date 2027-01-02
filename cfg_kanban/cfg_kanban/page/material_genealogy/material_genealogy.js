frappe.pages['material-genealogy'].on_page_load = async function(wrapper) {
 const page=frappe.ui.make_app_page({parent:wrapper,title:__('Material Genealogy Explorer'),single_column:true});
 const SESSION='cfg_kanban_operator_session';
 const state={data:null,details:null,sections:[],section:'contents',choices:null,choicePage:0,identifying:false,
  view:'overview',status:null,routeKey:null,sync:null,syncVersion:0};
 const e=value=>frappe.utils.escape_html(String(value==null?'Unavailable':value)).replace(/"/g,'&quot;').replace(/'/g,'&#39;');
 const active=()=>frappe.get_route()[0]==='material-genealogy';
 const token=()=>{try{return localStorage.getItem(SESSION);}catch(_){return null;}};
 let client;
 const $scanner=$(`<div class="frappe-card cfg-genealogy-scanner cfg-genealogy-current-scanner">
  <div class="cfg-genealogy-scan-heading"><strong>${__('Scan Stock Tag or Container')}</strong>
   <span class="text-muted">${__('Read-only')}</span></div>
  <div class="cfg-genealogy-scan-row"><input class="form-control genealogy-scan-input" aria-label="${__('Scan Stock Tag or Container')}" autocomplete="off" spellcheck="false">
   <button class="btn btn-primary find-genealogy">${__('Find')}</button><button class="btn btn-default camera-genealogy">${__('Camera')}</button>
   <button class="btn btn-default identify-genealogy">${__('Identify Operator')}</button></div>
  <div class="genealogy-identity"></div><div class="genealogy-message" role="status" aria-live="polite">${__('Checking access...')}</div>
  <div class="genealogy-choices"></div><button class="btn btn-default genealogy-retry" hidden>${__('Refresh / Retry')}</button>
 </div>`).appendTo(page.main);
 const $result=$('<div class="cfg-genealogy-result mt-3"></div>').appendTo(page.main);
 function focus(){if(active()&&window.matchMedia('(min-width: 768px) and (hover: hover)').matches)setTimeout(()=>{
  const input=$scanner.find('.genealogy-scan-input')[0];if(input&&active()){input.focus({preventScroll:true});input.select();}
 },40);}
 function message(value){$scanner.find('.genealogy-message').text(value);}
 function clear(value){state.data=null;state.details=null;state.choices=null;state.view='overview';
  state.status=null;$result.empty();$scanner.find('.genealogy-choices').empty();
  $scanner.find('.genealogy-retry').prop('hidden',!(value&&client?.canRefresh));
  $scanner.find('.genealogy-message').attr('data-state','idle');message(value||__('Scanner ready'));}
 function setStatus(value){state.status=value;
  $scanner.find('.genealogy-message').attr('data-state',value.state).text(__(value.message));
  $scanner.find('.genealogy-retry').prop('hidden',!(['error','expired'].includes(value.state)&&client?.canRefresh));
  if(value.state==='loading'&&value.panel==='overview')$result.html(`<div class="frappe-card genealogy-loading" aria-busy="true">${__('Loading live contents and five recent activities...')}</div>`);
  focus();
 }
 function error(value,meta={}){let text=value?.message||__('Read failed. Review the validation message, then refresh or scan again.');
  try{const messages=JSON.parse(value?._server_messages||value?.responseJSON?._server_messages||'[]');if(messages.length)text=JSON.parse(messages[0]).message;}catch(_){}
  message(text);$scanner.find('.genealogy-message').attr('data-state','error');
  $scanner.find('.genealogy-retry').prop('hidden',!client?.canRefresh);focus();
 }
 function call(method,args){const request=frappe.call({method,args});const result=Promise.resolve(request).then(r=>r.message);
  if(typeof request?.abort==='function')result.abort=()=>request.abort();return result;}
 await frappe.require('/assets/cfg_kanban/js/genealogy_client.js');
 await frappe.require('/assets/cfg_kanban/js/genealogy_overview_client.js');
 client=window.cfg_genealogy_overview_client.create({call,token,user:()=>frappe.session.user,active,clear,error,status:setStatus,
  context(value){state.identifying=value.authenticated===false;if(value.sections)state.sections=value.sections;
   $scanner.find('.genealogy-identity').text(value.operator_required?(value.employee?__('Employee: {0}',[value.employee]):__('Scan your operator QR before stock tags.')):__('Native ERPNext read permissions'));
  },data(value){state.data=value;state.view='overview';state.section='contents';render();focus();},
  details(value){state.details=value;if(value)state.view='details';else state.view='overview';if(state.data)render();},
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
 function paging(key){const value=state.details?.pagination?.[key];if(!value)return '';
  return `<div class="genealogy-paging"><button class="btn btn-default genealogy-page" data-section="${e(key)}" data-direction="previous" ${value.previous?'':'disabled'}>${__('Previous Page')}</button>
   <span>${__('Page')} ${value.page}</span><button class="btn btn-default genealogy-page" data-section="${e(key)}" data-direction="next" ${value.next?'':'disabled'}>${__('Next Page')}</button></div>`;}
 function table(section){const rows=state.details[section.key]||[],columns=section.columns;
  return `<section class="frappe-card cfg-genealogy-table" data-section="${e(section.key)}"><h3>${__(section.title)}</h3>${paging(section.key)}
   <div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>${columns.map(([,label])=>`<th>${__(label)}</th>`).join('')}</tr></thead><tbody>
   ${rows.map(row=>row.restricted?`<tr><td colspan="${columns.length}">${__('Restricted Company or source evidence')}</td></tr>`:
    `<tr>${columns.map(([field])=>`<td>${cell(row[field])}</td>`).join('')}</tr>`).join('')||`<tr><td colspan="${columns.length}">${__('No authorized evidence on this page')}</td></tr>`}
   </tbody></table></div></section>`;}
 function contentRows(){const content=state.data.current_contents||{},items=content.items||[];
  return `<section class="frappe-card cfg-genealogy-current-contents" data-current-section="contents"><h3>${__('Live Current Contents')}</h3>
   ${content.incomplete?`<div class="alert alert-warning">${e(content.note||__('Some current contents are unavailable under the current permissions or need controlled review. No complete total is implied.'))}</div>`:''}
   ${items.map(row=>`<article class="cfg-genealogy-current-item"><div class="cfg-genealogy-current-item-title">
    <strong>${e(row.item_code)}</strong><button class="btn btn-link open-unit" data-code="${e(row.name)}">${e(row.visible_code)}</button></div>
    <div class="cfg-genealogy-live-quantity">${e(row.current_qty)} <small>${e(row.stock_uom)}</small></div>
    <p>${__('Batch')}: ${e(Object.prototype.hasOwnProperty.call(row,'batch_no')?(row.batch_no||__('No Batch')):undefined)} · ${__('Expiry')}: ${e(row.expiry_date)}</p>
    <p>${__('Tag reserved')}: ${e(row.reserved_qty)} · ${__('Tag available')}: ${e(row.available_qty)}</p>
    ${row.pending_certification?`<div class="alert alert-warning">${__('This tag remains held for pending certification. Physical progress does not release it.')}</div>`:''}
    ${row.pending_production?`<div class="alert alert-warning">${__('Production top-up is pending ERP. Keep the tag blocked until its authorized posting settles.')}</div>`:''}
    <p>${__('Lifecycle')}: ${e([row.identity_state,row.quality_state].filter(Boolean).join(' · '))}</p>
    <p>${__('ERP Origin')}: ${reference(row.origin)} ${row.work_order?' · '+reference(row.work_order):''}</p>
    <p>${__('Certificate Set')}: ${reference(row.certificate_set)}</p>
    ${(row.inherited_fields||[]).map(field=>`<p><strong>${e(field.label)}</strong>: ${cell(field.value)}</p>`).join('')}
   </article>`).join('')||`<p>${content.empty?__('No posted contents are loaded.'):__('No live balance is available on this page.')}</p>`}
   <div class="genealogy-paging"><button class="btn btn-default genealogy-content-page" data-direction="previous" ${client.canPreviousContents?'':'disabled'}>${__('Previous contents')}</button>
    <span>${__('Page')} ${e(content.page||1)}</span><button class="btn btn-default genealogy-content-page" data-direction="next" ${content.next_cursor?'':'disabled'}>${__('More contents')}</button></div>
   ${content.has_more?`<p>${__('More current contents exist. This page is not a complete container total.')}</p>`:''}
  </section>`;
 }
 function recentRows(){const recent=state.data.recent_activity||{};
  return `<section class="frappe-card cfg-genealogy-recent" data-current-section="activity"><h3>${__('Five Latest Quantity / Movement Activities')}</h3>
   ${(recent.items||[]).map(row=>`<article class="cfg-genealogy-activity"><strong>${e(row.event_type)}</strong> · ${e(row.posting_datetime)}
    <p>${e(row.stock_qty)} ${e(row.stock_uom)} · ${cell(row.source_tag)} → ${cell(row.destination_tag)}</p>
    <p>${e(row.source_warehouse)} → ${e(row.destination_warehouse)} · ${reference(row.reference)}</p></article>`).join('')||`<p>${__('No permitted recent movements were returned.')}</p>`}
   ${recent.has_more||recent.incomplete?`<p>${__('More or restricted activity may exist. Full Evidence is available separately.')}</p>`:''}
  </section>`;
 }
 function pendingRows(){const pending=state.data.pending_output||{};if(!pending.items?.length&&!pending.incomplete)return '';
  return `<section class="frappe-card cfg-genealogy-pending"><h3>${__('Pending ERP Output — Separate From Posted Stock')}</h3>
   ${(pending.items||[]).map(row=>`<p><strong>${e(row.item_code)} · ${e(row.qty)} ${e(row.stock_uom)}</strong><br>${e(row.name)} · ${e(row.status)} · ${reference(row.work_order)}</p>`).join('')}
   <p>${__('These declared quantities are not added to the live posted balances above.')}</p>
   ${pending.has_more||pending.incomplete?`<p>${__('Additional or restricted declarations may exist.')}</p>`:''}</section>`;
 }
 function fullRows(){const data=state.details;if(!data)return '';
  return `<section class="cfg-genealogy-full-details"><div class="frappe-card"><h3>${__('Full Evidence')}</h3>
   <p>${__('Additional history was explicitly requested. Existing evidence limits and permission checks still apply.')}</p>
   <button class="btn btn-default print-full-genealogy">${__('Print Fresh Full Evidence')}</button>
   ${(data.notices||[]).map(value=>`<p class="text-warning">${e(value)}</p>`).join('')}
   <h4>${__('Inherited Product Attributes / Expiry')}</h4>${(data.focus?.inherited_fields||[]).map(field=>`<p><strong>${e(field.label)}</strong>: ${cell(field.value_scope==='Shared Value'?field.value:field.reports)} · ${e(field.provenance)}</p>`).join('')||'<p>—</p>'}</div>
   ${paging('nodes')}<div class="cfg-genealogy-columns">${cards('Upstream Materials',data.upstream)}${cards('Downstream Products',data.downstream)}</div>${cards('Related Recorded Materials',data.related)}
   ${state.sections.filter(section=>!['upstream','downstream','related'].includes(section.key)).map(table).join('')}</section>`;
 }
 function render(){const data=state.data;if(!data)return;
  if(!data.activated){$result.html(`<div class="frappe-card"><h3>${e(data.identity?.visible_code)}</h3><p>${__('This registered identity has no activated Handling Unit. No posted stock is implied.')}</p></div>${pendingRows()}`);return;}
  const unit=data.focus;
  $result.html(`<div class="frappe-card cfg-genealogy-focus"><h2>${e(unit.visible_code)}</h2>
   <p>${e(unit.reusable_container_role||unit.tag_kind)} · ${e(unit.inventory_company)} · ${e(unit.current_warehouse||unit.physical_custodian)}</p>
   <p>${__('Generated')}: ${e(data.generated_on)} · ${e(data.permission_mode)}</p>
   <p>${e([unit.identity_state,unit.movement_state,unit.quality_state].filter(Boolean).join(' · '))}</p>
   <div class="cfg-genealogy-view-actions"><button class="btn btn-default genealogy-overview">${__('Overview')}</button>
    <button class="btn btn-default genealogy-details">${__('Load Full Evidence')}</button><button class="btn btn-default print-genealogy">${__('Print Current Overview')}</button></div>
   <p class="text-muted">${__('The normal scan shows live contents and five recent movements. Additional history loads only when requested.')}</p>
   ${(data.notices||[]).map(value=>`<p class="text-warning">${e(value)}</p>`).join('')}</div>
   ${contentRows()}${pendingRows()}${recentRows()}${fullRows()}`);
  $result.find('.open-unit').on('click',function(){load($(this).data('code'));});
  $result.find('.genealogy-overview').on('click',showOverview);
  $result.find('.genealogy-details').on('click',()=>fullEvidence().finally(focus));
  $result.find('.print-genealogy').on('click',()=>client.print().finally(focus));
  $result.find('.print-full-genealogy').on('click',()=>client.print(true).finally(focus));
  $result.find('.genealogy-reference').on('click',function(){client.reference({doctype:$(this).data('doctype'),name:$(this).data('name'),can_open:true},$(this).closest('.cfg-genealogy-full-details').length>0).finally(focus);});
  $result.find('.genealogy-page').on('click',function(){changePage($(this).data('section'),$(this).data('direction'));});
  $result.find('.genealogy-content-page').on('click',function(){client.pageContents($(this).data('direction')).finally(focus);});
 }
 async function changePage(section,direction){
  if(section==='contents')await client.pageContents(direction);
  else{const cursor=state.details?.pagination?.[section]?.[direction];if(cursor){state.section=section;await client.investigate(cursor);}}
  focus();
 }
 function showOverview(){state.section='contents';client.overview();focus();}
 function fullEvidence(){state.section='nodes';return client.investigate();}
 function choices(kind){let rows;
  if(kind==='sections'){
   rows=[{key:'overview',label:__('Overview')},{key:'contents',label:__('Current contents')},{key:'activity',label:__('Recent activity')},
    {key:'details',label:__('Load Full Evidence')},{key:'print',label:__('Print current overview')}];
   if(state.details)rows.push({key:'nodes',label:__('Tag generations')},...state.sections.filter(s=>state.details.pagination?.[s.key]).map(s=>({key:s.key,label:__(s.title)})));
  }else rows=(state.view==='details'?[...(state.details?.upstream||[]),...(state.details?.downstream||[]),...(state.details?.related||[])]:
    state.data?.current_contents?.items||[]).filter(r=>!r.restricted).map(r=>({key:r.name,label:r.visible_code}));
  state.choices={kind,rows};state.choicePage=0;renderChoices();
 }
 function renderChoices(){if(!state.choices)return;
  $scanner.find('.genealogy-choices').html(`<div class="alert alert-info">${__('Scan Select 1–10. Next/Previous Material Choices page this list.')}<br>
   ${state.choices.rows.slice(state.choicePage*10,state.choicePage*10+10).map((r,i)=>`${i+1}. ${e(r.label)}`).join('<br>')||__('No permitted choices on this page.')}</div>`);focus();
 }
 async function select(choice,kind){if(!choice)return;
  if(kind==='tags')return client.scan(choice.key);
  if(choice.key==='details')return fullEvidence();
  if(choice.key==='print')return client.print();
  if(choice.key==='overview')return showOverview();
  if(['contents','activity'].includes(choice.key))client.overview();
  state.section=choice.key;
  if(['contents','activity'].includes(choice.key))$result.find(`[data-current-section="${choice.key}"]`)[0]?.scrollIntoView({block:'start'});
  message(__('Selected section: {0}',[choice.label]));
 }
 async function login(raw,pin){let credential=raw;try{credential=new URLSearchParams(new URL(raw).hash.replace(/^#/,'' )).get('operator')||raw;}catch(_){}
  client.clear();try{const result=await call('cfg_kanban.api.operator.login_operator',{token:credential,pin,station:localStorage.getItem('cfg_kanban_station')||''});
   localStorage.setItem(SESSION,result.session_token);state.identifying=false;await client.start();message(__('Operator identified. Scan the Stock Tag.'));return true;
  }catch(value){error(value);return false;}finally{focus();}
 }
 function identify(){client.clear();state.identifying=true;message(__('Scan your operator QR, or enter its credential and PIN in Identify Operator.'));focus();}
 function identifyDialog(){identify();const dialog=new frappe.ui.Dialog({title:__('Identify Genealogy Operator'),fields:[
  {fieldname:'token',label:__('Operator Credential'),fieldtype:'Data',reqd:1},{fieldname:'pin',label:__('PIN'),fieldtype:'Password'}],
  primary_action_label:__('Continue'),primary_action:async values=>{if(await login(values.token,values.pin))dialog.hide();}});dialog.show();}
 function scroll(name){let host=$result[0]?.parentElement;
  while(host&&!(host.scrollHeight>host.clientHeight&&/auto|scroll/.test(getComputedStyle(host).overflowY)))host=host.parentElement;
  const target=host||window,height=host?.clientHeight||window.innerHeight;
  if(name==='SCROLL_TOP'||name==='SCROLL_BOTTOM')target.scrollTo({top:name==='SCROLL_TOP'?0:(host?.scrollHeight||document.documentElement.scrollHeight),behavior:'auto'});
  else target.scrollBy({top:(name==='SCROLL_UP'?-1:1)*height*.65,behavior:'auto'});focus();
 }
 async function load(raw){const value=String(raw||$scanner.find('.genealogy-scan-input').val()||'').trim();if(!value)return focus();
  $scanner.find('.genealogy-scan-input').val('');const command=value.toUpperCase();
  try{
   if(command==='CFG:CMD:LOGISTICS_PANEL')return frappe.set_route('kanban-logistics');
   if(['CFG:CMD:CANCEL','CFG:CMD:NEXT_CARD'].includes(command)){client.clear();return;}
   if(command==='CFG:CMD:SWITCH_OPERATOR')return identify();
   if(command==='CFG:CMD:GENEALOGY_PRINT')return await client.print(state.view==='details');
   if(command==='CFG:CMD:GENEALOGY_DETAILS')return await fullEvidence();
   if(command==='CFG:CMD:GENEALOGY_OVERVIEW')return showOverview();
   if(command==='CFG:CMD:GENEALOGY_SECTIONS')return choices('sections');
   if(command==='CFG:CMD:GENEALOGY_TAGS')return choices('tags');
   if(['CFG:CMD:NEXT_MATERIALS','CFG:CMD:PREVIOUS_MATERIALS'].includes(command)&&state.choices){
    state.choicePage=Math.max(0,Math.min(Math.max(0,Math.ceil(state.choices.rows.length/10)-1),state.choicePage+(command.includes('PREVIOUS')?-1:1)));return renderChoices();}
   if(['CFG:CMD:GENEALOGY_NEXT','CFG:CMD:GENEALOGY_PREVIOUS'].includes(command))return await changePage(state.section,command.endsWith('NEXT')?'next':'previous');
   if(['CFG:CMD:GENEALOGY_REFRESH','CFG:CMD:GENEALOGY'].includes(command))return await client.refresh();
   if(command==='CFG:CMD:CAMERA_CARD')return camera();
   if(/^CFG:CMD:SCROLL_(UP|DOWN|TOP|BOTTOM)$/.test(command))return scroll(command.slice(8));
   if(command==='CFG:CMD:HELP'){message(__('Genealogy: scan a tag/bin for current contents and five movements. GENEALOGY_SECTIONS / TAGS then Select 1–10 choose a view or tag. GENEALOGY_NEXT / PREVIOUS page contents or the selected evidence section. GENEALOGY_DETAILS loads Full Evidence; GENEALOGY_OVERVIEW returns. GENEALOGY_PRINT prints the selected view after fresh authorization. GENEALOGY_REFRESH retries current facts. SCROLL_UP / DOWN / TOP / BOTTOM scroll. CANCEL clears; LOGISTICS_PANEL returns. All commands use CFG:CMD:.'));return;}
   const selected=/^(?:CFG:SELECT:)?([1-9]|10)$/.exec(command);
   if(selected&&state.choices){const choice=state.choices.rows[state.choicePage*10+Number(selected[1])-1],kind=state.choices.kind;
    state.choices=null;$scanner.find('.genealogy-choices').empty();return await select(choice,kind);}
   if(command.startsWith('CFG:CMD:'))return message(__('This command does not apply to read-only genealogy.'));
   if(state.identifying)return await login(value);
   return await client.scan(value);
  }finally{focus();}
 }
 function camera(){if(!frappe.ui?.Scanner)return message(__('Use the scanner input on this device.'));
  new frappe.ui.Scanner({dialog:true,multiple:false,on_scan:value=>load(value.decodedText),on_hide:focus});}
 $scanner.find('.genealogy-scan-input').on('keydown',event=>{if(['Enter','Tab'].includes(event.key)&&!event.shiftKey&&String($scanner.find('.genealogy-scan-input').val()||'').trim()){event.preventDefault();load();}});
 $scanner.find('.find-genealogy').on('click',()=>load());$scanner.find('.camera-genealogy').on('click',camera);
 $scanner.find('.identify-genealogy').on('click',identifyDialog);$scanner.find('.genealogy-retry').on('click',()=>
  (state.status?.panel==='details'&&state.data?fullEvidence():state.status?.panel==='print'&&state.data?client.print():client.refresh()).finally(focus));
 page.add_inner_button(__('Clear'),()=>{client.clear();focus();});page.add_inner_button(__('Back to Logistics'),()=>frappe.set_route('kanban-logistics'));
 page.add_inner_button(__('Scanner Help'),()=>load('CFG:CMD:HELP'));
 let timer;
 function ensureTimer(){if(!timer)timer=setInterval(()=>client.check(),10000);}
 function routeValue(value){try{return decodeURIComponent(value);}catch(_){return value;}}
 wrapper.cfg_kanban_sync_genealogy_route=()=>{
  const currentKey=JSON.stringify([frappe.get_route()[1]||null,frappe.session.user,token()]);
  if(state.sync&&state.routeKey===currentKey)return state.sync;
  const pending=frappe.route_options?.cfg_genealogy_command;if(pending)delete frappe.route_options.cfg_genealogy_command;
  if(state.routeKey===currentKey&&client.context){if(pending)return load(pending);focus();return client.check();}
  state.routeKey=currentKey;
  const version=++state.syncVersion,value=frappe.get_route()[1];
  state.sync=(async()=>{client.clear();ensureTimer();const ctx=await client.start();if(!ctx||!active()||version!==state.syncVersion)return;
   if(value&&ctx.authenticated!==false)await client.scan(routeValue(value));
   if(version!==state.syncVersion)return;
   if(pending&&ctx.authenticated!==false)await load(pending);focus();})().finally(()=>{if(version===state.syncVersion)state.sync=null;});
  return state.sync;
 };
 frappe.router?.on('change',()=>{if(!active()){state.syncVersion++;state.sync=null;client.clear();state.routeKey=null;clearInterval(timer);timer=null;}});
 window.addEventListener('storage',event=>{if(event.key===SESSION)client.check();});
 window.addEventListener('focus',()=>client.check());document.addEventListener('visibilitychange',()=>{if(!document.hidden)client.check();});
 await wrapper.cfg_kanban_sync_genealogy_route();
};
frappe.pages['material-genealogy'].on_page_show=function(wrapper){wrapper.cfg_kanban_sync_genealogy_route?.();};
