const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.join(__dirname,'..'),ui=require('../public/js/mobile_custody.js');
test('paired custody exposes the same shipped workflow and action names',()=>{
 assert.deepEqual(Object.keys(ui.labels),['take','report_return','return','lost','damaged','recover','correct_due','reassign_custodian']);
 assert.deepEqual(ui.modes,['My Open Loans','Available Items','Open Loans','Overdue','Awaiting Return Confirmation','Unavailable']);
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
