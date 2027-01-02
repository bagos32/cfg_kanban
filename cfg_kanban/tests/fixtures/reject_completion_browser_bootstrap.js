// Synthetic local controls/server responses. Actual changed production functions are loaded above.
window.rejectFixture=fixture;fixture.errors=[];fixture.actions=[];fixture.ready=false;
const BaseDialog=frappe.ui.Dialog;
frappe.ui.Dialog=class extends BaseDialog{
 constructor(options){let instance;super({...options,primary_action:()=>{const p=options.primary_action(instance.get_values());if(p?.catch)p.catch(e=>{fixture.errors.push(String(e));restore_scanner_focus();});}});instance=this;
  options.fields.forEach((df,index)=>{if(df.fieldtype==='HTML')this.element.querySelector('.fields').children[index].innerHTML=df.options||'';});
  for(const [name,field] of Object.entries(this.fields))if(field.df.fieldtype==='Table'){field.$input?.[0]?.remove();delete field.$input;field.data=structuredClone(field.df.data||[]);field.grid={refresh(){}};}
 }
 get_value(name){const f=this.fields[name];if(f?.df.fieldtype==='Table')return f.data;if(['Float','Check'].includes(f?.df.fieldtype))return Number(super.get_value(name)||0);return super.get_value(name);}
 get_values(){return Object.fromEntries(Object.keys(this.fields).filter(k=>k!=='undefined').map(k=>[k,this.get_value(k)]));}
};
function progress_dialog(){throw Error('Do not report existing production again');}
function configure_material_confirmation_scanner(dialog){dialog.cfg_material_rows=[];}
function material_run_error_message(error){return error.message||String(error);}
function review_receipt_bindings(){return true;}
fixture.setup=({count=1,permission=true,verified=true}={})=>{
 fixture.dialog?.hide();fixture.actions=[];fixture.calls=[];fixture.errors=[];fixture.messages=[];fixture.fail=false;fixture.submitted=false;
 state.operator.permissions={complete:permission,production_receipt:true,report_progress:true};
 state.context={card:{qr_code:'CARD'},cycle:{name:'CYCLE'},executions:Array.from({length:count},(_,i)=>({name:'EXEC-'+i,operation:'Cendol Packing',job_card:'PO-JOB13066',status:'In Progress',job_card_target_reached:verified,job_card_docstatus:0})),
  production_material_flow:{cycle:'CYCLE',mode:'Skip WIP Transfer',all_job_cards_completed:true,remaining_output_qty:99,materials:[],manufacture_posting_mode:'Create Draft for Review',output_warehouse:'Finished',
   reject_completion:{target_qty:100,good_qty:99,loss_qty:1},material_run_receipt_actuals:[{item_code:'PLS',used_qty:100,settled_qty:100,pending_qty:0,stock_uom:'Nos'}]}};
 restore_scanner_focus();
};
frappe.call=async request=>{
 fixture.calls.push(structuredClone(request));
 if(fixture.fail)throw Error('Synthetic permission / QC rejection');
 if(request.method.endsWith('run_job_card_action')){fixture.actions.push([request.args.execution_name,request.args.action]);return {message:{job_card:'PO-JOB13066'}};}
 if(request.method.endsWith('prepare_manufacture_receipt')){if(Number(request.args.output_qty)!==99)throw Error('Accepted quantity must remain 99');fixture.submitted=true;return {message:{stock_entry:'DRAFT',docstatus:0}};}
 throw Error('Unexpected API '+request.method);
};
document.querySelector('#main-scanner').addEventListener('keydown',event=>{
 if(!['Enter','Tab'].includes(event.key))return;
 const input=event.target,command=input.value.trim().toUpperCase();input.value='';event.preventDefault();
 if(command==='CFG:CMD:COMPLETE_JOB_CARD')run_context_execution_action('complete');
 else if(command==='CFG:CMD:PREPARE_RECEIPT')manufacture_receipt_dialog(state.context.production_material_flow,true);
});
fixture.setup();fixture.ready=true;
