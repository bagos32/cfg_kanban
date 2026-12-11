const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.join(__dirname,'..'),ui=require('../public/js/mobile_custody.js');
test('shared custody recognises wedge-prefixed Item QR and routes scans before Service fallback',()=>{
 const shared=require('../public/js/custody_panel.js'),qr='CFG:CUSTODY:ITEM:'+'abcdef01'.repeat(4);
 for(const raw of [qr,']Q3'+qr,qr.toLowerCase(),'  '+qr+'\r\n'])assert(shared.isScan(raw));
 assert.equal(shared.normalizeScan(']Q3'+qr),qr);
 const source=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_tasks/kanban_tasks.js'),'utf8');
 assert(source.indexOf('forwardScan?.(custody_raw)')<source.indexOf('load_service_card(raw)'));
 assert(source.includes('!operator_token_from_url(raw)'));
});
test('paired custody exposes the same shipped workflow and action names',()=>{
 assert.deepEqual(Object.keys(ui.labels),['take','report_return','return','lost','damaged','recover','correct_due','reassign_custodian','propose_handover','accept_handover','reject_handover','cancel_handover','expire_handover','issue_assignment','accept_assignment','reject_assignment','cancel_assignment','expire_assignment','clear_assignment','review_assignment','change_assignment_dates','request_assignment_return','receive_assignment']);
 assert.deepEqual(ui.modes,['My Open Loans','My Assigned Items','Assignments Awaiting Me','Active Assignments','Review Due','Return Overdue','Incoming Handovers','Pending Handovers','Available Items','Open Loans','Overdue','Awaiting Return Confirmation','Unavailable']);
});
test('Employee Assignment has scanner commands, named issue, distinct dates and physical recovery',()=>{
 const shared=require('../public/js/custody_panel.js');
 for(const [suffix,action]of [['ISSUE','issue_assignment'],['ACCEPT','accept_assignment'],['REJECT','reject_assignment'],['CANCEL','cancel_assignment'],['EXPIRE','expire_assignment'],['RECOVER','clear_assignment'],['REVIEW','review_assignment'],['DATES','change_assignment_dates'],['REQUEST_RETURN','request_assignment_return'],['RECEIVE','receive_assignment']])assert.equal(shared.commands['CUSTODY_ASSIGN_'+suffix],action);
 for(const file of ['custody_panel.js','mobile_custody.js']){
  const source=fs.readFileSync(path.join(root,'public/js',file),'utf8');
  for(const field of ['assignment_recipient','review_on','planned_return_on','unaccepted_disposition','condition_note','REVIEW DUE','RETURN OVERDUE'])assert(source.includes(field),file+' '+field);
 }
});
test('handover requires exact request, item scan and physical receipt in both channels',()=>{
 const shared=require('../public/js/custody_panel.js');
 for(const [suffix,action]of [['PROPOSE','propose_handover'],['ACCEPT','accept_handover'],['REJECT','reject_handover'],['CANCEL','cancel_handover'],['EXPIRE','expire_handover']])assert.equal(shared.commands['CUSTODY_HANDOVER_'+suffix],action);
 assert.deepEqual(shared.modes,ui.modes);
 for(const file of ['custody_panel.js','mobile_custody.js']){
  const source=fs.readFileSync(path.join(root,'public/js',file),'utf8');
  for(const field of ['handover_request','item_scan','physical_verified','handover_recipient','handover_status'])assert(source.includes(field),file+' '+field);
 }
});
test('mobile custody is bundled before the shell and uses no shared-terminal credential or persistent payload',()=>{
 const bundle=fs.readFileSync(path.join(root,'public/cfg_mobile.bundle.js'),'utf8'),source=fs.readFileSync(path.join(root,'public/js/mobile_custody.js'),'utf8');
 assert(bundle.indexOf("import './js/mobile_custody.js'")<bundle.indexOf("import './js/mobile_app.js'"));
 for(const prohibited of ['localStorage','sessionStorage','indexedDB','operator_session_token','frappe.call','innerHTML'])assert(!source.includes(prohibited),prohibited);
 assert(source.includes('expected_revision:row.state_revision'));assert(source.includes("expected_loan:row.loan?.name||''"));
 assert(source.includes("request=env.nonce()"));assert(source.includes("op('custody_perform',original,request)"));
});
test('custody refresh never replaces a confirmation, recording, camera or in-flight mobile request',()=>{
 const shell=fs.readFileSync(path.join(root,'public/js/mobile_app.js'),'utf8'),source=fs.readFileSync(path.join(root,'public/js/mobile_custody.js'),'utf8');
 assert(shell.includes('!form&&!working&&!pending&&!activeCamera&&!document.hidden'));
 assert(shell.includes('if(context.custody)custodyView?.refreshSafe()'));
 assert(source.includes("input:focus,select:focus,textarea:focus"));assert(source.includes('root.scrollTo'));
 assert(source.includes('stamp.identity===env.identity()'));assert(source.includes('env.visible()'));
});
test('recovering a mobile write reloads current custody and recent receipts remain reads',()=>{
 const shell=fs.readFileSync(path.join(root,'public/js/mobile_app.js'),'utf8'),source=fs.readFileSync(path.join(root,'public/js/mobile_custody.js'),'utf8');
 assert(shell.includes("'receive_supplier_confirm','custody_perform'].includes(completed.operation)"));
 assert(source.includes("op('custody_requests'"));assert(source.includes('env.receipt(job)'));
 assert(source.includes('Original custody result'));assert(source.includes('Current custody below may belong to a later loan'));
});
