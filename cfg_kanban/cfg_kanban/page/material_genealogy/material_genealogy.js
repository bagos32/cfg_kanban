frappe.pages['material-genealogy'].on_page_load = async function(wrapper) {
 const page=frappe.ui.make_app_page({parent:wrapper,title:__('Material Genealogy Explorer'),single_column:true});
 const SESSION='cfg_kanban_operator_session';
 const state={data:null,details:null,sections:[],section:'contents',choices:null,choicePage:0,identifying:false,
  view:'overview',status:null,routeKey:null,sync:null,syncVersion:0,historySections:[],historySection:'timeline',historyFilters:{},episode:'',filterField:null,dateExplicit:false};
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
 function focus(){if(document.activeElement?.matches?.('.genealogy-history-filters input,.genealogy-history-filters select'))return;if(active()&&window.matchMedia('(min-width: 768px) and (hover: hover)').matches)setTimeout(()=>{
  const input=$scanner.find('.genealogy-scan-input')[0];if(input&&active()){input.focus({preventScroll:true});input.select();}
 },40);}
 function message(value){$scanner.find('.genealogy-message').text(value);}
 function clear(value){state.data=null;state.details=null;state.choices=null;state.view='overview';
  state.status=null;state.historyFilters={};state.episode='';state.filterField=null;state.dateExplicit=false;$result.empty();$scanner.find('.genealogy-choices').empty();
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
 await frappe.require('/assets/cfg_kanban/js/genealogy_history_client.js');
 await frappe.require('/assets/cfg_kanban/js/genealogy_overview_client.js');
 client=window.cfg_genealogy_overview_client.create({call,token,user:()=>frappe.session.user,active,clear,error,status:setStatus,
  context(value){state.identifying=value.authenticated===false;if(value.sections)state.sections=value.sections;if(value.history_sections)state.historySections=value.history_sections;
   $scanner.find('.genealogy-identity').text(value.operator_required?(value.employee?__('Employee: {0}',[value.employee]):__('Scan your operator QR before stock tags.')):__('Native ERPNext read permissions'));
  },data(value,meta={}){state.data=value;if(!meta.preserveView){state.view='overview';state.section='contents';}render(meta.passive);if(!meta.passive)focus();},
  details(value,meta={}){state.details=value;if(value){state.view='details';if(!meta.passive){state.historySection=value.section;state.episode=value.episode||'';state.historyFilters={...value.filters};}}else state.view=meta.history?'details':'overview';if(state.data)render(meta.passive);},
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
   if(value.visible_code)return value.name?`<button class="btn btn-link open-unit" data-code="${e(value.name)}">${e(value.visible_code)}</button>`:e(value.visible_code);
   return Object.entries(value).map(([key,item])=>`${e(key)}: ${cell(item)}`).join('<br>');
  }
  return e(value);
 }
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
   ${recent.has_more||recent.incomplete?`<p>${__('More or restricted activity may exist. Older activities are available in History pages.')}</p>`:''}
  </section>`;
 }
 function pendingRows(){const pending=state.data.pending_output||{};if(!pending.items?.length&&!pending.incomplete)return '';
  return `<section class="frappe-card cfg-genealogy-pending"><h3>${__('Pending ERP Output — Separate From Posted Stock')}</h3>
   ${(pending.items||[]).map(row=>`<p><strong>${e(row.item_code)} · ${e(row.qty)} ${e(row.stock_uom)}</strong><br>${e(row.name)} · ${e(row.status)} · ${reference(row.work_order)}</p>`).join('')}
   <p>${__('These declared quantities are not added to the live posted balances above.')}</p>
   ${pending.has_more||pending.incomplete?`<p>${__('Additional or restricted declarations may exist.')}</p>`:''}</section>`;
 }
 function supportedFilters(){return state.historySections.find(row=>row.key===state.historySection)?.filters||['date_from','date_to','exact_reference'];}
 function historyFilters(){const values=state.historyFilters||{};
  return `<div class="genealogy-history-filters"><label>${__('History section')}<select class="form-control" data-history-section>
   ${state.historySections.map(row=>`<option value="${e(row.key)}" ${row.key===state.historySection?'selected':''}>${e(row.title)}</option>`).join('')}</select></label>
   ${[['date_from','From date','date'],['date_to','To date','date'],['exact_reference','Exact document reference','text'],['item_code','Item','text'],['work_order','Work Order','text'],['job_card','Job Card','text'],['event_type','Movement type','text']]
    .filter(([key])=>supportedFilters().includes(key)).map(([key,label,type])=>`<label>${__(label)}<input class="form-control" type="${type}" data-history-filter="${key}" value="${e(values[key]||'')}" autocomplete="off"></label>`).join('')}
   <div class="genealogy-history-filter-actions"><button class="btn btn-primary genealogy-search">${__('Search / Apply')}</button>
    <button class="btn btn-default genealogy-all-dates">${__('All dates')}</button>
    ${[['today','Today'],['7','Last 7 days'],['30','Last 30 days']].map(([value,label])=>`<button class="btn btn-default genealogy-date-preset" data-preset="${value}">${__(label)}</button>`).join('')}<button class="btn btn-default genealogy-clear-filters">${__('Reset filters')}</button></div></div>`;
 }
 function fullRows(){if(state.view!=='details')return '';const data=state.details;
  return `<section class="cfg-genealogy-history"><div class="frappe-card"><h3>${__('Paged History')}</h3>
   <p>${__('One section at a time: 20 history rows or 10 fill episodes per page. History records remain intact; only the selected page is loaded.')}</p>
   ${state.episode?`<p>${__('Selected fill')}: ${e(data?.focus_code||state.episode)} <button class="btn btn-default genealogy-container-history">${__('Back to container fills')}</button></p>`:''}
   ${historyFilters()}
   <p class="genealogy-history-applied">${__('Applied filters')}: ${cell(data?.filters||{})}</p>
   <button class="btn btn-default print-history-genealogy" ${data?'':'disabled'}>${__('Print Current History Page')}</button></div>
   ${data?`<div class="frappe-card cfg-genealogy-table"><h3>${e(data.title)}</h3><div class="genealogy-paging">
    <button class="btn btn-default genealogy-history-page" data-direction="previous" ${data.pagination?.previous?'':'disabled'}>${__('Previous Page')}</button>
    <span>${__('Page')} ${e(data.pagination?.page||1)}</span><button class="btn btn-default genealogy-history-page" data-direction="next" ${data.pagination?.next?'':'disabled'}>${__('Next Page')}</button></div>
    <div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>${data.columns.map(([,label])=>`<th>${e(label)}</th>`).join('')}<th>${__('Inspect')}</th></tr></thead><tbody>
    ${data.rows.map((row,index)=>`<tr class="${data.section==='container_history'&&row.state==='Loaded'?'genealogy-loaded-episode':''}">${data.columns.map(([key])=>`<td>${cell(row[key])}</td>`).join('')}<td>
     ${row.can_select_episode?`<button class="btn btn-default genealogy-inspect" data-index="${index}" data-kind="episode">${__('Inspect Fill')}</button>`:''}
     ${row.trace_detail?`<button class="btn btn-default genealogy-inspect" data-index="${index}" data-kind="trace">${__('Materials / Outputs')}</button>`:''}
     ${row.run_detail?['inputs','outputs','reports'].map(kind=>`<button class="btn btn-default genealogy-inspect" data-index="${index}" data-kind="${kind}">${__(kind)}</button>`).join(''):''}</td></tr>`).join('')||`<tr><td colspan="${data.columns.length+1}">${__('No permitted records match these filters. Try All dates or a different section.')}</td></tr>`}
    </tbody></table></div>${data.incomplete?`<p>${__('This selection reached a permission/read budget. Further pages may contain more permitted records.')}</p>`:''}
    ${(data.notices||[]).map(value=>`<p>${e(value)}</p>`).join('')}</div>`:`<div class="frappe-card">${__('History page is unavailable. Search / Apply retries the selected scope.')}</div>`}</section>`;
 }
 function scrollPosition(){let host=$result[0]?.parentElement;while(host&&!(host.scrollHeight>host.clientHeight&&/auto|scroll/.test(getComputedStyle(host).overflowY)))host=host.parentElement;
  return {host:host||window,top:host?host.scrollTop:window.scrollY,left:host?host.scrollLeft:window.scrollX};}
 function render(passive=false){const data=state.data;if(!data)return;const position=passive?scrollPosition():null;
  const field=passive&&document.activeElement?.dataset.historyFilter,selection=field?{start:document.activeElement.selectionStart,end:document.activeElement.selectionEnd}:null;
  if(!data.activated){$result.html(`<div class="frappe-card"><h3>${e(data.identity?.visible_code)}</h3><p>${__('This registered identity has no activated Handling Unit. No posted stock is implied.')}</p></div>${pendingRows()}`);return;}
  const unit=data.focus;
  $result.html(`<div class="frappe-card cfg-genealogy-focus"><h2>${e(unit.visible_code)}</h2>
   <p>${e(unit.reusable_container_role||unit.tag_kind)} · ${e(unit.inventory_company)} · ${e(unit.current_warehouse||unit.physical_custodian)}</p>
   <p>${__('Generated')}: ${e(data.generated_on)} · ${e(data.permission_mode)}</p>
   <p>${e([unit.identity_state,unit.movement_state,unit.quality_state].filter(Boolean).join(' · '))}</p>
   <div class="cfg-genealogy-view-actions"><button class="btn btn-default genealogy-overview">${__('Overview')}</button>
    <button class="btn btn-default genealogy-details">${__('History / Evidence Pages')}</button><button class="btn btn-default print-genealogy">${__('Print Current Overview')}</button></div>
   <p class="text-muted">${__('The normal scan shows current contents and five recent movements. History loads in separate pages.')}</p>
   ${(data.notices||[]).map(value=>`<p class="text-warning">${e(value)}</p>`).join('')}</div>
   ${state.view==='details'?fullRows():contentRows()+pendingRows()+recentRows()}`);
  $result.find('.open-unit').on('click',function(){load($(this).data('code'));});
  $result.find('.genealogy-overview').on('click',showOverview);
  $result.find('.genealogy-details').on('click',()=>fullEvidence().finally(focus));
  $result.find('.print-genealogy').on('click',()=>client.print().finally(focus));
  $result.find('.print-history-genealogy').on('click',()=>client.print(true).finally(focus));
  $result.find('[data-history-section]').on('change',function(){state.historySection=this.value;for(const key of Object.keys(state.historyFilters))if(key!=='all_dates'&&!supportedFilters().includes(key))delete state.historyFilters[key];render();});
  $result.find('[data-history-filter]').on('input change',function(){const key=$(this).data('historyFilter');state.historyFilters[key]=this.value;if(key.startsWith('date_')){state.historyFilters.all_dates=false;state.dateExplicit=true;}});
  $result.find('.genealogy-search').on('click',()=>searchHistory().finally(focus));
  $result.find('.genealogy-all-dates').on('click',()=>preset('all'));
  $result.find('.genealogy-date-preset').on('click',function(){preset($(this).data('preset'));});
  $result.find('.genealogy-clear-filters').on('click',()=>{state.historyFilters={};state.dateExplicit=false;searchHistory();});
  $result.find('.genealogy-history-page').on('click',function(){changePage('history',$(this).data('direction'));});
  $result.find('.genealogy-container-history').on('click',()=>{state.episode='';state.historySection='container_history';searchHistory();});
  $result.find('.genealogy-inspect').on('click',function(){inspectHistory(Number($(this).data('index')),$(this).data('kind'));});
  $result.find('.genealogy-reference').on('click',function(){client.reference({doctype:$(this).data('doctype'),name:$(this).data('name'),can_open:true},$(this).closest('.cfg-genealogy-history').length>0).finally(focus);});
  $result.find('.genealogy-page').on('click',function(){changePage($(this).data('section'),$(this).data('direction'));});
  $result.find('.genealogy-content-page').on('click',function(){client.pageContents($(this).data('direction')).finally(focus);});
  if(field){const input=$result.find(`[data-history-filter="${field}"]`)[0];input?.focus({preventScroll:true});if(input&&selection&&input.type!=='date')input.setSelectionRange(selection.start,selection.end);}
  if(position)position.host.scrollTo({top:position.top,left:position.left,behavior:'auto'});
 }
 async function changePage(section,direction){
  if(section==='contents')await client.pageContents(direction);
  else{const cursor=state.details?.pagination?.[direction];if(cursor){state.section=section;await client.investigate(cursor);}}
  focus();
 }
 function showOverview(){state.section='contents';client.overview();focus();}
 function fullEvidence(){state.section='history';return searchHistory();}
 function queryFilters(){const values=Object.fromEntries(Object.entries(state.historyFilters).filter(([key])=>key==='all_dates'||supportedFilters().includes(key)));if(values.exact_reference&&!state.dateExplicit){values.date_from='';values.date_to='';values.all_dates=false;}return values;}
 function searchHistory(){state.section='history';state.view='details';render();return client.investigate(null,{section:state.historySection,filters:queryFilters(),episode:state.episode});}
 function preset(kind){const today=String(state.data?.generated_on||'').slice(0,10)||new Date().toISOString().slice(0,10);const date=new Date(today+'T12:00:00Z');
  state.dateExplicit=true;
  if(kind==='all')state.historyFilters={...state.historyFilters,all_dates:true,date_from:'',date_to:''};
  else{date.setUTCDate(date.getUTCDate()-(kind==='today'?0:kind==='30'?29:6));state.historyFilters={...state.historyFilters,all_dates:false,date_from:date.toISOString().slice(0,10),date_to:today};}
  return searchHistory().finally(focus);}
 function inspectHistory(index,kind){const row=state.details?.rows?.[index];if(!row)return;
  if(kind==='episode'&&row.can_select_episode){state.episode=row.episode;state.historySection='timeline';state.historyFilters={all_dates:true};state.dateExplicit=false;}
  else if(kind==='trace'&&row.trace_detail){state.historySection='trace_lines';state.historyFilters={...state.historyFilters,trace:row.trace_detail,exact_reference:''};}
  else if(row.run_detail&&['inputs','outputs','reports'].includes(kind)){state.historySection='certificate_'+kind;state.historyFilters={...state.historyFilters,run:row.run_detail,exact_reference:''};}
  return searchHistory().finally(focus);}
 function filterChoices(){state.choices={kind:'filters',rows:[['exact_reference','Exact document reference'],['date_from','From date YYYY-MM-DD'],['date_to','To date YYYY-MM-DD'],['item_code','Item'],['work_order','Work Order'],['job_card','Job Card'],['event_type','Movement type']].filter(([key])=>supportedFilters().includes(key)).map(([key,label])=>({key,label:__(label)}))};state.choicePage=0;renderChoices();}

 function choices(kind){let rows;
  if(kind==='sections'){
   rows=[{key:'overview',label:__('Overview')},{key:'contents',label:__('Current contents')},{key:'activity',label:__('Recent activity')},
    {key:'details',label:__('Paged History')},{key:'print',label:__('Print current overview')}];
   rows.push(...state.historySections.map(row=>({key:'history:'+row.key,label:__(row.title)})));
  }else{const found=new Map();function tags(value){if(!value||typeof value!=='object')return;if(value.visible_code&&value.name&&!value.restricted)found.set(value.name,{key:value.name,label:value.visible_code});else Object.values(value).forEach(tags);}tags(state.view==='details'?state.details?.rows:state.data?.current_contents?.items);rows=[...found.values()];}
  state.choices={kind,rows};state.choicePage=0;renderChoices();
 }
 function renderChoices(){if(!state.choices)return;
  $scanner.find('.genealogy-choices').html(`<div class="alert alert-info">${__('Scan Select 1–10. Next/Previous Material Choices page this list.')}<br>
   ${state.choices.rows.slice(state.choicePage*10,state.choicePage*10+10).map((r,i)=>`${i+1}. ${e(r.label)}`).join('<br>')||__('No permitted choices on this page.')}</div>`);focus();
 }
 async function select(choice,kind){if(!choice)return;
  if(kind==='tags')return client.scan(choice.key);
  if(kind==='inspect'){const row=state.details?.rows.find(row=>row.name===choice.key),index=state.details?.rows.indexOf(row);if(row?.can_select_episode)return inspectHistory(index,'episode');if(row?.trace_detail)return inspectHistory(index,'trace');if(row?.run_detail){state.choices={kind:'runInspect',rows:[['inputs','Inputs'],['outputs','Outputs'],['reports','Reports']].map(([key,label])=>({key,record:choice.key,label:__(label)}))};state.choicePage=0;return renderChoices();}return message(__('This row changed or has no further detail. Scan Inspect again or choose another section.'));}
  if(kind==='runInspect'){const index=state.details?.rows.findIndex(row=>row.name===choice.record);if(index>=0)return inspectHistory(index,choice.key);return message(__('The selected record changed. Scan Inspect again.'));}
  if(kind==='filters'){state.filterField=choice.key;message(__('Scan {0}, then Confirm / Search to apply.',[choice.label]));return;}
  if(choice.key.startsWith('history:')){state.historySection=choice.key.slice(8);delete state.historyFilters.trace;delete state.historyFilters.run;return searchHistory();}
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
   if(['CFG:CMD:GENEALOGY_DETAILS','CFG:CMD:GENEALOGY_HISTORY'].includes(command))return await fullEvidence();
   if(command==='CFG:CMD:GENEALOGY_FILTERS')return filterChoices();
   if(['CFG:CMD:GENEALOGY_SEARCH','CFG:CMD:CONFIRM'].includes(command)&&state.view==='details')return await searchHistory();
   if(command==='CFG:CMD:GENEALOGY_ALL_DATES')return await preset('all');
   if(command==='CFG:CMD:GENEALOGY_7_DAYS')return await preset('7');
   if(command==='CFG:CMD:GENEALOGY_30_DAYS')return await preset('30');
   if(command==='CFG:CMD:GENEALOGY_TODAY')return await preset('today');
   if(command==='CFG:CMD:GENEALOGY_CLEAR_FILTERS'){state.historyFilters={};state.dateExplicit=false;return await searchHistory();}
   if(command==='CFG:CMD:GENEALOGY_INSPECT'){state.choices={kind:'inspect',rows:(state.details?.rows||[]).filter(row=>row.can_select_episode||row.trace_detail||row.run_detail).map((row,index)=>({key:row.name,label:row.name||row.episode||String(index+1)}))};state.choicePage=0;return renderChoices();}
   if(command==='CFG:CMD:GENEALOGY_CONTAINER'){state.episode='';state.historySection='container_history';return await searchHistory();}
   if(command==='CFG:CMD:GENEALOGY_OVERVIEW')return showOverview();
   if(command==='CFG:CMD:GENEALOGY_SECTIONS')return choices('sections');
   if(command==='CFG:CMD:GENEALOGY_TAGS')return choices('tags');
   if(['CFG:CMD:NEXT_MATERIALS','CFG:CMD:PREVIOUS_MATERIALS'].includes(command)&&state.choices){
    state.choicePage=Math.max(0,Math.min(Math.max(0,Math.ceil(state.choices.rows.length/10)-1),state.choicePage+(command.includes('PREVIOUS')?-1:1)));return renderChoices();}
   if(['CFG:CMD:GENEALOGY_NEXT','CFG:CMD:GENEALOGY_PREVIOUS'].includes(command))return await changePage(state.section,command.endsWith('NEXT')?'next':'previous');
   if(['CFG:CMD:GENEALOGY_REFRESH','CFG:CMD:GENEALOGY'].includes(command))return await client.refresh();
   if(command==='CFG:CMD:CAMERA_CARD')return camera();
   if(/^CFG:CMD:SCROLL_(UP|DOWN|TOP|BOTTOM)$/.test(command))return scroll(command.slice(8));
   if(command==='CFG:CMD:HELP'){message(__('Genealogy: scan a tag/bin for current contents and five movements. GENEALOGY_SECTIONS / TAGS then Select 1–10 choose a view or tag. GENEALOGY_NEXT / PREVIOUS page contents or the selected evidence section. GENEALOGY_HISTORY / DETAILS opens 20-row history pages. GENEALOGY_FILTERS selects a field; scan its value then CONFIRM / GENEALOGY_SEARCH. GENEALOGY_ALL_DATES / TODAY / 7_DAYS / 30_DAYS choose dates. GENEALOGY_INSPECT selects a row/fill/trace. GENEALOGY_CONTAINER returns to container fills; GENEALOGY_OVERVIEW returns. GENEALOGY_PRINT prints the selected view after fresh authorization. GENEALOGY_REFRESH retries current facts. SCROLL_UP / DOWN / TOP / BOTTOM scroll. CANCEL clears; LOGISTICS_PANEL returns. All commands use CFG:CMD:.'));return;}
   const selected=/^(?:CFG:SELECT:)?([1-9]|10)$/.exec(command);
   if(selected&&state.choices){const choice=state.choices.rows[state.choicePage*10+Number(selected[1])-1],kind=state.choices.kind;
    state.choices=null;$scanner.find('.genealogy-choices').empty();return await select(choice,kind);}
   if(command.startsWith('CFG:CMD:'))return message(__('This command does not apply to read-only genealogy.'));
   if(state.filterField){state.historyFilters[state.filterField]=value;if(state.filterField.startsWith('date_')){state.dateExplicit=true;state.historyFilters.all_dates=false;}state.filterField=null;render();message(__('Filter captured. Scan Confirm / Search to apply.'));return;}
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
