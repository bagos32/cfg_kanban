/* Display-state contracts from actual production functions. No ERP/stock writes. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const repo=path.resolve(__dirname,'../..');
const panel=fs.readFileSync(path.join(repo,'cfg_kanban/cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
const helpers=panel.slice(panel.indexOf('\tfunction certificate_progress_current('),panel.indexOf('\tasync function open_certificate_process_progress('));
function fixture(){
 const state={operator:{employee:'EMP'},session_token:'SESSION',context:{card:{name:'CARD'},certificate_process:{run:{name:'RUN',kanban_cycle:'CYCLE'}}}};
 const frappe={session:{user:'terminal'},get_route:()=>['kanban-operator'],msgprint() {throw Error('Pure display evaluation cannot show a popup');}};
 const dialog={values:{good_qty:5,reject_qty:0,output_tag:'TAG'},get_value(key){return this.values[key];},cfg_capture_fields:[]};
 state.active_certificate_dialog={dialog,mode:'progress',target:'output_tag'};
 const api=new Function('state','frappe','__',helpers+'\nreturn {view:certificate_progress_coach_state,current:certificate_progress_current};')(state,frappe,value=>value);
 return {state,frappe,dialog,view:()=>api.view(dialog,state.context.certificate_process),current:()=>api.current(dialog)};
}
test('display evaluation leaves quantities, evidence and retry payload untouched',()=>{
 const h=fixture();h.dialog.cfg_capture_fields=[{field_key:'output_serial',label:'Boundary',scan_identifier:'B',required:1}];
 const original=JSON.stringify(h.dialog),view=h.view();assert.equal(view.next.title,'Capture certificate data');assert.equal(JSON.stringify(h.dialog),original);
 h.dialog.values.cert_data_output_serial='000100';assert.equal(h.view().ready,true);
});
test('missing tag and nonpositive/invalid totals show their next scan without changing data',()=>{
 const h=fixture();h.dialog.values.output_tag='';assert.equal(h.view().next.kind,'tag');h.dialog.values.output_tag='TAG';
 for(const qty of [-1,'invalid',0]){h.dialog.values.good_qty=qty;assert.equal(h.view().next.kind,'quantity');}
 h.dialog.values.good_qty=0;h.dialog.values.reject_qty=2;assert.equal(h.view().ready,true);
});
test('required and optional schema fields retain their configured keys',()=>{
 const h=fixture();h.dialog.cfg_capture_fields=[{field_key:'optional',required:0},{field_key:'printed_expiry',label:'Date',scan_identifier:'D',required:1}];
 assert.match(h.view().next.detail,/Date.*CMD:D:/);h.dialog.values.printed_expiry='2027-01-10';assert.equal(h.view().ready,true);
});
test('receiving mismatch requires explicit first-choice Separate or permitted standalone',()=>{
 const h=fixture(),view={needs_choice:true,warning:'Tag TAG: WO-A / WO-B',can_standalone:true};h.dialog.cfg_destination={view};
 assert.equal(h.view().feedback.tone,'error');assert.match(h.view().feedback.detail,/WO-A.*WO-B/);assert.match(h.view().next.detail,/Select 1: Use Separate Tag/);assert.equal(h.view().ready,false);
 view.selection=1;assert.equal(h.view().next.title,'Confirm tag choice');assert.equal(h.view().ready,false);
 view.needs_choice=false;view.armed=true;h.dialog.values.output_tag='';assert.equal(h.view().next.title,'Scan receiving tag');
});
test('ambiguous genealogy does not suggest an unavailable standalone option',()=>{
 const h=fixture();h.dialog.cfg_destination={view:{needs_choice:true,warning:'Cannot verify shared WO',can_standalone:false}};
 assert.doesNotMatch(h.view().next.detail,/Select 2/);assert.equal(h.view().ready,false);
});
test('capture menu page and armed field remain visible as next action',()=>{
 const h=fixture();h.dialog.cfg_capture_fields=Array.from({length:12},(_,i)=>({field_key:'X'+i,label:'Field '+i}));
 h.dialog.cfg_data_menu=true;h.dialog.cfg_data_page=1;assert.match(h.view().next.detail,/1\. Field 10.*2\. Field 11/);
 h.dialog.cfg_data_menu=false;h.state.active_certificate_dialog.target='cert_data_X11';h.dialog.values.scanner_target='Field 11';assert.equal(h.view().next.detail,'Field 11');
});
test('pending retry is unchanged; asynchronous checks take visible priority',()=>{
 const h=fixture();h.dialog.certificate_progress_pending=true;h.dialog.cfg_data_menu=true;
 assert.equal(h.view().next.title,'Retry original Confirm');assert.equal(h.view().ready,false);
 for(const key of ['cfg_progress_submitting','cfg_capture_busy']){h.dialog[key]=true;assert.equal(h.view().feedback.tone,'checking');h.dialog[key]=false;}
 h.dialog.cfg_destination={view:{busy:true}};assert.equal(h.view().next.kind,'wait');
});
test('full server rejection is retained when receiving-tag controller also has an error',()=>{
 const h=fixture();h.dialog.cfg_destination={view:{error:'Generic receiving-tag review'}};
 h.dialog.cfg_progress_feedback={tone:'error',title:'Nothing recorded',detail:'Exact full server diagnostic'};
 assert.equal(h.view().feedback.detail,'Exact full server diagnostic');assert.equal(h.view().ready,false);
});
test('same Employee may reauthenticate; changed Employee, ERP user, Card, Run or route cannot reuse old UI',()=>{
 const h=fixture();h.dialog.cfg_progress_owner={employee:'EMP',user:'terminal',card:'CARD',run:'RUN',cycle:'CYCLE',route:'["kanban-operator"]'};
 assert.equal(h.current(),true);h.state.session_token='REAUTHORIZED';assert.equal(h.current(),true);
 for(const [object,key,value]of [[h.state.operator,'employee','OTHER'],[h.frappe.session,'user','OTHER'],[h.state.context.card,'name','OTHER'],[h.state.context.certificate_process.run,'name','OTHER'],[h.state.context.certificate_process.run,'kanban_cycle','OTHER']]){
  const old=object[key];object[key]=value;assert.equal(h.current(),false);object[key]=old;
 }
 h.frappe.get_route=()=>['other'];assert.equal(h.current(),false);
});
test('existing printed scroll commands are routed before durable locks and destination scans',()=>{
 const scanner=panel.slice(panel.indexOf('\tasync function handle_certificate_dialog_scan('),panel.indexOf('\tasync function submit_certificate_process('));
 assert.ok(scanner.indexOf('if (scroll && dialog.cfg_certificate_coach)')<scanner.indexOf('dialog.cfg_destination.scan(value)'));
 assert.ok(scanner.indexOf('if (scroll && dialog.cfg_certificate_coach)')<scanner.indexOf('if (dialog.certificate_progress_pending)'));
 const catalogue=fs.readFileSync(path.join(repo,'cfg_kanban/api/operator.py'),'utf8');
 for(const command of ['SCROLL_DOWN','SCROLL_UP','SCROLL_TOP','SCROLL_BOTTOM','REPORT_CERTIFICATE_PROGRESS','CERTIFICATE_DATA','CERTIFICATE_OUTPUT_TAG','CONFIRM','CANCEL'])assert.ok(catalogue.includes('CFG:CMD:'+command));
 assert.match(panel,/Report Certificate Progress keeps this micro-lot/);
});
