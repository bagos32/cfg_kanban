/* Native modal/field adapters only. Production dialog/scanner/controller code is loaded separately. */
window.certFixture=fixture;
Wrap.prototype.text=function(value){for(const node of this.nodes)node.textContent=value;return this;};
Wrap.prototype.trigger=function(type){for(const node of this.nodes){if(type==='click')node.click();else node.dispatchEvent(new Event(type,{bubbles:true}));}return this;};
const OriginalCertificateDialog=frappe.ui.Dialog;
frappe.ui.Dialog=class extends OriginalCertificateDialog{
 constructor(options){let instance;super({...options,primary_action:()=>{fixture.submit=options.primary_action(instance.get_values());}});instance=this;this.fields_dict=this.fields;
  for(const [name,field]of Object.entries(this.fields)){field.get_value=()=>this.get_value(name);field.$wrapper[0].dataset.fieldname=name;}
  const dialog=document.createElement('div'),content=document.createElement('div'),header=document.createElement('div'),body=document.createElement('div'),footer=document.createElement('div'),actions=document.createElement('div');
  dialog.className='modal-dialog';content.className='modal-content';header.className='modal-header';body.className='modal-body';footer.className='modal-footer';actions.className='standard-actions';
  header.append(this.element.querySelector('h2'));body.append(this.element.querySelector('.fields'));actions.append(this.primary);footer.append(actions);content.append(header,body,footer);dialog.append(content);this.element.append(dialog);this.primary.className='btn btn-primary';
 }
 get_values(){return Object.fromEntries(Object.keys(this.fields).map(name=>[name,this.get_value(name)]));}
};
frappe.session={user:'terminal'};frappe.get_route=()=>['kanban-operator'];
function focus_scanner(){document.querySelector('#main-scanner').focus({preventScroll:true});}
function open_camera_scanner(){throw Error('Scanner-only check may not use camera/touch');}
function dispatch_scanner_command(value){
 if(value!=='CFG:CMD:HELP')throw Error('Unexpected command '+value);
 const help=document.createElement('div');help.className='modal';help.innerHTML='<div class="modal-dialog"><div class="modal-content"><div class="modal-header">Scanner Help</div><div class="modal-body">Scan Cancel to return.</div></div></div>';document.querySelector('#dialogs').append(help);fixture.help=help;return true;
}
function dismiss_visible_message(){fixture.help?.remove();fixture.help=null;rearm_certificate_scanner(fixture.dialog);}
fixture.setup=async function({destination=true,keepSaved=false}={}){
 fixture.dialog?.hide();fixture.help?.remove();fixture.help=null;if(!keepSaved)localStorage.clear();
 fixture.calls=[];fixture.messages=[];fixture.cardLookups=[];fixture.recorded=0;fixture.lastRejection=null;fixture.fail=null;fixture.version=1;
 state.active_command_dialog=null;state.active_progress_dialog=null;state.modal_scan_buffer='';state.modal_scan_at=0;
 state.operator={employee:'EMP',permissions:{complete:true}};state.session_token='SYNTHETIC';
 state.context={card:{name:'CARD',qr_code:'CARD-QR'},certificate_process:{output_destination_check:destination,output_destination:{},
  capture_expiry:true,capture_schema:{fields:[{field_key:'printed_expiry',label:'Printed expiry',data_type:'Date',scan_identifier:'D',required:1},
   {field_key:'output_serial',label:'Output boundary',data_type:'Data',scan_identifier:'B',required:1},
   ...Array.from({length:13},(_,i)=>({field_key:'extra'+i,label:'Certificate observation '+i,data_type:'Data',scan_identifier:'X'+i}))]},
  input_rows:[{name:'INPUT',source_code:'MESH_CONTAINER_3',source_declaration:'OUT-TEST',qty:10,status:'Pending ERP'}],
  run:{name:'RUN',kanban_cycle:'CYCLE',status:'In Progress',progress_mode:'Consolidated Partial Progress',unified_inputs:1,selected_qty:10,good_qty:0,reject_qty:0,stock_uom:'Nos'}}};
 await open_certificate_process_progress();
};
frappe.call=async request=>{
 fixture.calls.push(structuredClone(request));const a=request.args;
 if(request.method.endsWith('preview_certificate_destination')){
  const status=a.scan_value==='OTHER-WO'?'work_order_mismatch':a.scan_value==='UNKNOWN'?'unverified':'normal';
  return {message:{tag_code:a.scan_value,status,fingerprint:a.scan_value+fixture.version,can_standalone:status==='work_order_mismatch',
   warning:status==='normal'?'':status==='unverified'?'Shared use cannot be verified. Use a separate tag.':'Tag OTHER-WO already holds 60 Nos from MFG-WO-07217. This run uses stock from MFG-WO-07218.'}};
 }
 if(request.method.endsWith('preview_capture')){
  const match=/^CMD:D:(\d{4})(\d{2})(\d{2})CMD:B:(\d+)$/.exec(a.payload);
  if(match)return {message:{printed_expiry:match[1]+'-'+match[2]+'-'+match[3],output_serial:match[4]}};
  const field=/^CMD:(D|B|X\d+):(.+)$/.exec(a.payload);
  if(field)return {message:{[field[1]==='D'?'printed_expiry':field[1]==='B'?'output_serial':'extra'+field[1].slice(1)]:field[2]}};
  throw {responseJSON:{_server_messages:JSON.stringify([JSON.stringify({message:'Invalid certificate data. '+('Full diagnostic detail. '.repeat(35))})])}};
 }
 if(!request.method.endsWith('record_certificate_process_progress'))throw Error('Unexpected '+request.method);
 if(fixture.fail==='lost')throw Error('Synthetic lost acknowledgement');
 if(fixture.fail==='rejected')return {message:{outcome:'rejected',event_token:a.event_token},_server_messages:JSON.stringify([JSON.stringify({message:'Exact certificate field mismatch. '+('Full server diagnostic. '.repeat(35))})])};
 fixture.recorded++;return {message:{outcome:'recorded',event_token:a.event_token}};
};
fixture.geometry=()=>{
 const dialog=fixture.dialog.element,body=dialog.querySelector('.modal-body'),rect=element=>{const r=element.getBoundingClientRect();return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,height:r.height};};
 return {next:rect(dialog.querySelector('.cfg-run-coach-next')),result:rect(dialog.querySelector('.cfg-run-coach-result')),totals:rect(dialog.querySelector('.cfg-progress-coach-totals')),input:rect(dialog.querySelector('#f-scanner_command')),primary:rect(fixture.dialog.primary),body:rect(body),scroll:body.scrollTop,max:body.scrollHeight-body.clientHeight};
};
fixture.visible=()=>{const g=fixture.geometry();return ['next','result','totals','input','primary'].every(key=>g[key].top>=0&&g[key].bottom<=innerHeight+1&&g[key].left>=0&&g[key].right<=innerWidth+1)&&g.body.height>25;};
document.addEventListener('keydown',capture_scan_behind_message);
fixture.ready=true;
