/* Shared synthetic native controls extended with real checkbox/table behaviour. */
window.progressFixture=fixture;
Wrap.prototype.prop=function(name,value){for(const element of this.nodes)element[name]=value;return this;};
const originalOn=Wrap.prototype.on;
Wrap.prototype.on=function(spec,selector,handler){return originalOn.call(this,spec,typeof selector==='string'?selector.replaceAll(':input',':is(input,select,textarea,button)'):selector,handler);};
const NativeProgressAdapter=frappe.ui.Dialog;
frappe.ui.Dialog=class extends NativeProgressAdapter{
 constructor(options){let instance;super({...options,primary_action:()=>options.primary_action(instance.get_values())});instance=this;
  for(const [name,field] of Object.entries(this.fields)){
   field.$wrapper[0].dataset.fieldname=name;
   if(field.df.fieldtype==='Table'){
    field.data=structuredClone(field.df.data||[]);field.$input?.[0]?.remove();delete field.$input;
    field.grid={refresh:()=>{field.$wrapper[0].querySelector('table')?.remove();const table=document.createElement('table');table.innerHTML='<thead><tr><th>Item</th><th>UOM</th><th>Used (0 = BOM)</th></tr></thead>';const body=document.createElement('tbody');
     for(const row of field.data){const tr=document.createElement('tr');for(const value of [row.item_code,row.stock_uom]){const td=document.createElement('td');td.textContent=value;tr.append(td);}const td=document.createElement('td'),input=document.createElement('input');input.type='number';input.value=row.qty;input.readOnly=Boolean(field.df.read_only);input.addEventListener('change',()=>row.qty=Number(input.value));td.append(input);tr.append(td);body.append(tr);}table.append(body);field.$wrapper[0].append(table);}};
    field.grid.refresh();
   }
   if(field.df.fieldtype==='Check'){
    const make=field.make_input;field.make_input=()=>{make();if(field.$input?.[0]){field.$input[0].type='checkbox';field.$input[0].checked=Boolean(Number(this.model[name]));}};field.make_input();
   }
  }
  const dialog=document.createElement('div'),content=document.createElement('div'),header=document.createElement('div'),body=document.createElement('div'),footer=document.createElement('div'),actions=document.createElement('div');
  dialog.className='modal-dialog';content.className='modal-content';header.className='modal-header';body.className='modal-body';footer.className='modal-footer';actions.className='standard-actions';
  header.append(this.element.querySelector('h2'));body.append(this.element.querySelector('.fields'));actions.append(this.primary);footer.append(actions);content.append(header,body,footer);dialog.append(content);this.element.append(dialog);this.primary.className='btn btn-primary';
 }
 get_value(name){const field=this.fields[name];if(field?.df.fieldtype==='Table')return field.data;if(field?.df.fieldtype==='Check')return field.$input?.[0]?.checked?1:0;return super.get_value(name);}
 get_values(){return Object.fromEntries(Object.keys(this.fields).filter(name=>name!=='undefined').map(name=>[name,this.get_value(name)]));}
 set_value(name,value){if(this.fields[name]?.df.fieldtype==='Check'){this.model[name]=value;if(this.fields[name].$input?.[0])this.fields[name].$input[0].checked=Boolean(Number(value));return Promise.resolve();}return super.set_value(name,value);}
 set_df_property(name,key,value){super.set_df_property(name,key,value);if(this.fields[name].df.fieldtype==='Table')this.fields[name].grid.refresh();}
};
frappe.session={user:'terminal'};frappe.get_route=()=>['kanban-operator'];
function focus_scanner(){document.querySelector('#main-scanner').focus({preventScroll:true});}
function dispatch_scanner_command(value){if(value==='CFG:CMD:HELP'){const help=document.createElement('div');help.className='modal';help.innerHTML='<div class="modal-dialog"><div class="modal-content"><div class="modal-header">Scanner Help</div><div class="modal-body">Scan Cancel to return.</div></div></div>';document.querySelector('#dialogs').append(help);fixture.help=help;return true;}fixture.forwarded.push(value);return false;}
function dismiss_visible_message(){fixture.help?.remove();fixture.help=null;focus_progress_scanner();}
const scan={set_value:value=>document.querySelector('#main-scanner').value=value};
const defaultFields=()=>Array.from({length:18},(_,i)=>({field_key:'check'+i,label:'Operation observation '+i,field_type:'Data',mandatory:0}));
const requiredCheckbox={field_key:'qc',label:'QC check completed',field_type:'Check',mandatory:1};
fixture.setup=async function({type='Physical Batch Card',definitions=defaultFields(),materials=0,reject=true}={}){
 fixture.dialog?.hide();fixture.help?.remove();fixture.help=null;fixture.calls=[];fixture.messages=[];fixture.cardLookups=[];fixture.forwarded=[];fixture.lastRejection=null;fixture.fail=null;fixture.delay=0;
 fixture.definitions=definitions;fixture.materials=Array.from({length:materials},(_,i)=>({rule_row:'M'+i,item_code:'MATERIAL-'+i,stock_uom:i===10?'Kg':'Nos',qty:0}));
 state.operator={employee:'EMP',permissions:{report_progress:true,report_reject:reject}};state.session_token='SYNTHETIC';state.context={card:{name:'CARD',qr_code:'CARD-QR',card_type:type},cycle:{name:'CYCLE'},master:{stock_uom:'Nos'}};
 await progress_dialog({name:'EXEC',operation:'Cendol Packing',job_card:type==='Process Card'?'JC-PROCESS':'JC-PRODUCTION'});
};
frappe.call=async request=>{
 fixture.calls.push(structuredClone(request));
 if(request.method.endsWith('get_execution_form'))return {message:{execution:{name:'EXEC',operation:'Cendol Packing'},fields:fixture.definitions,material_choices:fixture.materials}};
 if(!request.method.endsWith('submit_progress'))throw Error('Unexpected '+request.method);
 if(fixture.delay)await new Promise(resolve=>setTimeout(resolve,fixture.delay));
 if(fixture.fail==='rejected')throw {responseJSON:{exc_type:'ValidationError',_server_messages:JSON.stringify([JSON.stringify({message:'Certificate / source gate rejected this report. '+('Full diagnostic detail. '.repeat(40))})])}};
 if(fixture.fail==='unknown')throw Error('Synthetic connection lost before acknowledgement');
 return {message:{name:'PROGRESS',erp_result:fixture.deferred?{auto_submit_deferred:true}:null}};
};
fixture.geometry=()=>{
 const dialog=fixture.dialog.element,body=dialog.querySelector('.modal-body'),rect=element=>{const r=element.getBoundingClientRect();return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,height:r.height};};
 return {next:rect(dialog.querySelector('.cfg-run-coach-next')),result:rect(dialog.querySelector('.cfg-run-coach-result')),totals:rect(dialog.querySelector('.cfg-progress-coach-totals')),input:rect(document.querySelector('#f-scanner_command')),primary:rect(fixture.dialog.primary),body:rect(body),scroll:body.scrollTop,max:body.scrollHeight-body.clientHeight};
};
fixture.visible=()=>{const g=fixture.geometry();return ['next','result','totals','input','primary'].every(key=>g[key].top>=0&&g[key].bottom<=innerHeight+1&&g[key].left>=0&&g[key].right<=innerWidth+1)&&g.body.height>25;};
document.addEventListener('keydown',capture_scan_behind_message);
fixture.ready=true;
