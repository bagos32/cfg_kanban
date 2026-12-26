/* Personal display settings for existing material-confirmation grids. */
(function(root,factory){const api=factory(root);if(typeof module==='object'&&module.exports)module.exports=api;else root.cfg_material_columns=api;})(typeof window==='undefined'?globalThis:window,function(root){
 'use strict';
 const DEFINITIONS=[['item_code','Item',2,true],['qty','Actual Qty',2,true],['stock_uom','Stock UOM',1,false],
  ['source_warehouse','Source Warehouse',2,false],['available_qty','Available',2,false],['operation','Operation',1,false]];
 const allowed=new Map(DEFINITIONS.map(row=>[row[0],row]));
 const memory=new Map();
 function defaults(){return DEFINITIONS.map(([fieldname])=>({fieldname,visible:true}));}
 function normalize(rows){
  if(!Array.isArray(rows))return defaults();
  const found=new Set(),result=[];
  for(const row of [...rows,...defaults()]){
   if(!row || !allowed.has(row.fieldname) || found.has(row.fieldname))continue;
   found.add(row.fieldname);result.push({fieldname:row.fieldname,visible:allowed.get(row.fieldname)[3] || row.visible===true || row.visible===1});
  }
  return result;
 }
 function key(user,employee,kind){return 'cfg_material_columns:v1:'+encodeURIComponent(user || '')+':'+encodeURIComponent(employee || '')+':'+encodeURIComponent(kind || 'materials');}
 function read(storage,scope){
  if(memory.has(scope))return normalize(memory.get(scope));
  try{const saved=JSON.parse(storage?.getItem(scope) || 'null');if(saved?.version===1)return normalize(saved.rows);}catch(_){}
  return normalize(memory.get(scope));
 }
 function save(storage,scope,rows){
  const normalized=normalize(rows);memory.set(scope,normalized);
  try{if(!storage)throw Error('No browser storage');storage.setItem(scope,JSON.stringify({version:1,rows:normalized}));return true;}catch(_){return false;}
 }
 function fields(base,rows){
  const choices=normalize(rows),definitions=new Map(base.map(df=>[df.fieldname,df]));
  const result=choices.map(row=>{
   const original=definitions.get(row.fieldname);if(!original)return null;
   return {...original,in_list_view:row.visible?1:0,hidden:row.fieldname==='stock_uom'?0:original.hidden,
    columns:allowed.get(row.fieldname)[2]};
  }).filter(Boolean);
  return [...result,...base.filter(df=>!allowed.has(df.fieldname)).map(df=>({...df}))];
 }
 function apply(grid,base,rows){
  const definitions=fields(base,rows);
  grid.df.fields=definitions;grid.docfields=definitions;
  grid.fields_map=Object.fromEntries(definitions.map(df=>[df.fieldname,df]));
  grid.visible_columns=[];grid.user_defined_columns=[];
  grid.reset_grid();
 }
 function mount({dialog,state,frappe,translate=value=>value,bindScanner,kind='materials',storage}){
  const grid=dialog.get_field('materials')?.grid;
  if(!grid?.df?.fields || !grid.reset_grid)return null;
  const employee=state.operator?.employee,user=frappe.session?.user || state.access?.terminal_user || '';
  if(!employee)return null;
  const token=state.session_token,scope=key(user,employee,kind),base=grid.df.fields.map(df=>({...df}));
  const valid=()=>state.session_token===token && state.operator?.employee===employee &&
   (frappe.session?.user || state.access?.terminal_user || '')===user && dialog.$wrapper.is(':visible');
  let store=storage;
  if(store===undefined){try{store=root.localStorage;}catch(_){store=null;}}
  let current=read(store,scope),editor=null;
  apply(grid,base,current);
  const e=value=>frappe.utils.escape_html(String(value ?? '')),t=value=>e(translate(value));
  function resume(){
   if(!valid())return;
   if(!state.active_command_dialog || state.active_command_dialog===editor)state.active_command_dialog=dialog;
   root.setTimeout(()=>{if(valid() && state.active_command_dialog===dialog)dialog.get_field('scanner_command')?.set_focus();},80);
  }
  function open(){
   if(!valid())return;
   if(editor?.$wrapper.is(':visible'))return editor;
   let draft=normalize(current),selected=0;
   function render(){
    const html=`<p>${t('Choose optional columns and their order. Item and Actual Qty always remain visible. Quantities and posting rules are unchanged.')}</p>`+
     draft.map((row,index)=>{
      const definition=allowed.get(row.fieldname);
      return `<div class="border rounded p-2 mb-2 ${index===selected?'bg-light':''}"><button type="button" class="btn btn-default btn-sm" data-column-select="${index}">${index+1}. ${t(definition[1])}${index===selected?' ✓':''}</button>
       <label class="ml-2"><input type="checkbox" data-column-visible="${index}" ${row.visible?'checked':''} ${definition[3]?'disabled':''}> ${t(definition[3]?'Always shown':'Show')}</label>
       <button type="button" class="btn btn-default btn-xs ml-2" data-column-move="up" data-column-index="${index}">${t('Move Up')}</button>
       <button type="button" class="btn btn-default btn-xs" data-column-move="down" data-column-index="${index}">${t('Move Down')}</button></div>`;
     }).join('')+`<button type="button" class="btn btn-default btn-sm" data-column-reset>${t('Reset to Default')}</button>
     <p class="text-muted mt-2">CFG:SELECT:1–6 · CFG:CMD:COLUMN_SHOW_HIDE · CFG:CMD:COLUMN_UP · CFG:CMD:COLUMN_DOWN · CFG:CMD:COLUMN_RESET · CFG:CMD:CONFIRM / CFG:CMD:CANCEL</p>`;
    editor.get_field('column_choices').$wrapper.html(html);
   }
   function act(action,index=selected){
    if(!valid())return;
    if(action==='reset'){draft=defaults();selected=0;render();return;}
    if(!Number.isInteger(index)||index<0||index>=draft.length)return;
    selected=index;
    if(action==='toggle'){
     if(allowed.get(draft[index].fieldname)[3])frappe.show_alert({message:translate('Item and Actual Qty must stay visible.'),indicator:'orange'});
     else draft[index].visible=!draft[index].visible;
    }
    if(action==='up'&&index>0){[draft[index-1],draft[index]]=[draft[index],draft[index-1]];selected--;}
    if(action==='down'&&index<draft.length-1){[draft[index+1],draft[index]]=[draft[index],draft[index+1]];selected++;}
    render();
   }
   editor=new frappe.ui.Dialog({title:translate('Material Table Columns'),fields:[
    {fieldname:'column_choices',fieldtype:'HTML'},{fieldname:'scanner_command',fieldtype:'Data',label:translate('Scanner Input')}],
    primary_action_label:translate('Apply Columns'),primary_action:()=>{
     if(!valid()){editor.hide();return;}
     current=normalize(draft);apply(grid,base,current);
     if(!save(store,scope,current))frappe.show_alert({message:translate('Columns applied for this session; browser storage is unavailable.'),indicator:'orange'});
     editor.hide();
    }});
   editor.cfg_require_prefixed_selection=true;
   editor.cfg_numbered_selection_handler=index=>act('select',index);
   editor.cfg_material_column_action=action=>act(action);
   const commands={COLUMN_SHOW_HIDE:'toggle',COLUMN_UP:'up',COLUMN_DOWN:'down',COLUMN_RESET:'reset'};
   editor.cfg_raw_scanner_handler=value=>{
    const action=commands[String(value).toUpperCase().replace(/^CFG:CMD:/,'')];
    if(action)act(action);else frappe.show_alert({message:translate('Select a column, change its visibility/order, then Confirm or Cancel.'),indicator:'orange'});
   };
   editor.onhide=resume;
   editor.show();render();
   const wrapper=editor.get_field('column_choices').$wrapper;
   wrapper.on('click.cfg_material_columns','[data-column-select]',event=>{act('select',Number(event.currentTarget.dataset.columnSelect));editor.get_field('scanner_command').set_focus();});
   wrapper.on('change.cfg_material_columns','[data-column-visible]',event=>{act('toggle',Number(event.currentTarget.dataset.columnVisible));editor.get_field('scanner_command').set_focus();});
   wrapper.on('click.cfg_material_columns','[data-column-move]',event=>{act(event.currentTarget.dataset.columnMove,Number(event.currentTarget.dataset.columnIndex));editor.get_field('scanner_command').set_focus();});
   wrapper.on('click.cfg_material_columns','[data-column-reset]',()=>{act('reset');editor.get_field('scanner_command').set_focus();});
   bindScanner(editor,true);
   return editor;
  }
  const original=dialog.cfg_raw_scanner_handler;
  dialog.cfg_raw_scanner_handler=value=>String(value).toUpperCase()==='CFG:CMD:MATERIAL_TABLE_COLUMNS'?open():original?.(value);
  grid.add_custom_button?.(translate('Table Columns'),open,'top');
  return dialog.cfg_material_columns={open};
 }
 return {defaults,normalize,key,read,save,fields,apply,mount};
});
