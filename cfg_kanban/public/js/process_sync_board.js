/* Resource view strategy within the existing shared Dashboard list renderer. */
(function(root){
 'use strict';
 const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n;};
 function contrast(color){const c=color.slice(1);return .2126*parseInt(c.slice(0,2),16)+.7152*parseInt(c.slice(2,4),16)+.0722*parseInt(c.slice(4,6),16)>145?'#101827':'#ffffff';}
 function value(row,c){const v=row[c.key];if(v===null||v===undefined||v==='')return '—';if(['quantity','percent','minutes'].includes(c.kind)){
   const digits=c.display_format==='Whole Number'?0:c.display_format==='One Decimal'?1:null;
   const number=digits!==null?Number(v).toFixed(digits):c.kind==='quantity'?Number(v).toLocaleString(undefined,{maximumFractionDigits:3}):Number(v).toFixed(1);
   if(c.display_format==='Text')return String(v);
   return number+(c.kind==='quantity'?' '+row.uom:c.kind==='percent'?'%':' min');
  }return String(v);}
 function statusText(row){return row.display_label===row.status?row.status:row.display_label+' · '+row.status;}
 function pageSize(data,options={}){
  const maximum=Number(data.profile.page_rows)||4;if(!options.network)return maximum;
  const w=Number(root.innerWidth)||1920,h=Number(root.innerHeight)||1080,scale=(Number(data.profile.text_scale)||100)/100*(Number(options.scale)||100)/100;
  const font=Math.min(54,Math.max(16,w*.0155))*scale;
  const height=h*.84-font*2.8-35,columns=w<h?1:Number(data.profile.columns)||2;
  const detailCount=Math.max(0,data.columns.length-3);
  if(data.profile.layout==='List')return Math.max(1,Math.min(maximum,Math.floor(height/(font*2.8+30))));
  const minTile=Math.max(font*5,font*(detailCount*.87+4.5))+86;
  const perRow=['Horizontal Rows','Process Stages'].includes(data.profile.layout)?1:columns;
  const rowHeight=data.profile.layout==='Horizontal Rows'?Math.max(font*5,font*(Math.ceil(detailCount/2)*.87+4.5))+86:minTile;
  return Math.max(1,Math.min(maximum,perRow*Math.max(1,Math.floor(height/(rowHeight+(data.profile.layout==='Process Stages'?font+8:0))))));
 }
 function render(data,options={}){
  const per=pageSize(data,options),pages=Math.max(1,Math.ceil(data.rows.length/per)),page=Math.max(0,Number(options.page)||0)%pages;
  let ordered=data.rows;
  if(data.profile.layout==='Process Stages'){
   const stages=[...new Set(data.rows.map(r=>r.status))];ordered=[...data.rows].sort((a,b)=>stages.indexOf(a.status)-stages.indexOf(b.status));
  }
  const rows=ordered.slice(page*per,(page+1)*per),network=Boolean(options.network);
  const section=make('section',null,'cfg-sync-board'+(network?' cfg-sync-network':''));
  section.style.setProperty('--sync-scale',String((Number(data.profile.text_scale)||100)/100*(Number(options.scale)||100)/100));
  const heading=make('header',null,'cfg-sync-heading');heading.append(make('h2',data.profile.title),make('small','Read only · '+data.profile.layout+' · Page '+(page+1)+'/'+pages));section.append(heading);
  if(data.profile.show_statistics){const stats=make('div',null,'cfg-sync-statistics');for(const [key,label]of [['ready_to_fill','Ready to fill'],['awaiting_qc','QC queue'],['awaiting_verification','Verify'],['ready_for_consumption','Ready to consume'],['consuming','Consuming'],['cleaning','Clean'],['holds','Hold / Unavailable']])stats.append(make('span',label+': '+Number(data.statistics[key]||0)));section.append(stats);}
  for(const warning of data.warnings||[])section.append(make('p',warning,'cfg-sync-warning'));
  if(data.profile.layout==='List'){
   const table=make('table',null,'cfg-sync-table'),head=make('tr');let total=data.columns.reduce((a,c)=>a+c.weight,0);
   for(const c of data.columns){const th=make('th',c.label);th.style.width=(100*c.weight/total)+'%';head.append(th);}const thead=make('thead');thead.append(head);table.append(thead);
   const tbody=make('tbody');for(const r of rows){const tr=make('tr');tr.style.borderLeftColor=r.color;for(const c of data.columns){const td=make('td',c.key==='status'?statusText(r):value(r,c));if(c.alignment!=='auto')td.style.textAlign=c.alignment;tr.append(td);}tbody.append(tr);}table.append(tbody);section.append(table);
  }else{
   const grid=make('div',null,'cfg-sync-grid'+(data.profile.layout==='Horizontal Rows'?' cfg-sync-rows':''));
   grid.style.setProperty('--sync-columns',String(root.innerWidth<root.innerHeight?1:Number(data.profile.columns)||2));
   let lastStage=null;
   for(const row of rows){
    if(data.profile.layout==='Process Stages'&&row.status!==lastStage){const h=make('h3',statusText(row),'cfg-sync-stage');grid.append(h);lastStage=row.status;}
    const tile=make('article',null,'cfg-sync-tile'+(row.waiting_alert?' cfg-sync-'+row.waiting_alert.toLowerCase():''));tile.setAttribute('data-resource',row.name);tile.setAttribute('data-state',row.status);tile.style.setProperty('--resource-color',row.color);
    const title=make('div',null,'cfg-sync-title');title.append(make('h3',row.resource_name));const badge=make('strong',statusText(row),'cfg-sync-state');badge.style.background=row.color;badge.style.color=contrast(row.color);title.append(badge);tile.append(title);
    const body=make('div',null,'cfg-sync-tile-body'),shape=make('div',null,'cfg-sync-shape cfg-sync-shape-'+String(row.shape||'Generic').toLowerCase());shape.setAttribute('aria-label','Reported '+(row.fill_percent===null?'unknown':Number(row.fill_percent).toFixed(1)+'%')+' of configured capacity');shape.style.setProperty('--resource-level',String(Math.max(0,Math.min(100,Number(row.fill_percent)||0)))+'%');shape.append(make('span',row.fill_percent===null?'—':Number(row.fill_percent).toFixed(1)+'%'));if(data.columns.some(c=>c.key==='fill_percent'))body.append(shape);
    const details=make('dl',null,'cfg-sync-details');for(const c of data.columns){if(['resource_name','status','next_action'].includes(c.key))continue;const dd=make('dd',value(row,c));if(c.alignment!=='auto')dd.style.textAlign=c.alignment;details.append(make('dt',c.label),dd);}body.append(details);tile.append(body);
    tile.append(make('p',row.next_action,'cfg-sync-next-action'));if(row.blocking_reason)tile.append(make('p',row.blocking_reason,'cfg-sync-blocking'));
    if(row.waiting_alert)tile.append(make('strong',row.waiting_alert+' waiting threshold reached','cfg-sync-waiting'));
    tile.append(make('small','Reported material balance · not a sensor reading','cfg-sync-basis'));grid.append(tile);
   }
   if(!rows.length)grid.append(make('p','No resources match this authorised profile.','cfg-sync-empty'));
   section.append(grid);
  }
  return {element:section,page,pages};
 }
 const previous=root.CFGDashboardList?.render;
 if(previous)root.CFGDashboardList.render=(data,options)=>data.mode==='process_synchronization'?render(data,options):previous(data,options);
 const api={render,value,contrast,pageSize,statusText};root.CFGProcessSync=api;if(typeof module!=='undefined')module.exports=api;
})(typeof window!=='undefined'?window:globalThis);
