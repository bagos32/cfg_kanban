const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {create}=require('../public/js/genealogy_client.js');
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
function fixture(){
 const state={user:'terminal',token:'A',active:true,time:1000,requests:[],data:[],cleared:[],errors:[],windows:[],references:[]};
 const client=create({user:()=>state.user,token:()=>state.token,active:()=>state.active,now:()=>state.time,
  call:(method,args)=>{const pending=deferred();state.requests.push({method,args,...pending});return pending.promise;},
  clear:value=>state.cleared.push(value),data:value=>state.data.push(value),error:error=>state.errors.push(error),
  openReference:value=>state.references.push(value),openPrint:()=>{const w={closed:false,printed:0,html:'',close(){this.closed=true;},focus(){},print(){this.printed++;},document:{open(){},close(){},write(html){w.html=html;}}};state.windows.push(w);return w;}});
 return {state,client};
}
const payload=(name='TAG-A')=>({erp_user:'terminal',focus:{name,visible_code:name},scope_stamp:'SCOPE-A'});
async function load(fx){const pending=fx.client.scan('TAG-A');fx.state.requests.at(-1).resolve(payload());await pending;}
test('scan request carries the Employee credential in API args and has no native retry',async()=>{
 const fx=fixture();const pending=fx.client.scan('TAG-A');assert.equal(fx.state.requests[0].args.operator_session_token,'A');
 fx.state.requests[0].reject(new Error('Bridge denied'));await pending;
 assert.equal(fx.state.requests.length,1);assert.equal(fx.state.token,'A');assert.equal(fx.client.data,null);
});
test('newer scan wins while a late older result cannot restore data',async()=>{
 const fx=fixture(),first=fx.client.scan('FIRST'),second=fx.client.scan('SECOND');
 fx.state.requests[1].resolve(payload('SECOND'));await second;fx.state.requests[0].resolve(payload('FIRST'));await first;
 assert.equal(fx.client.data.focus.name,'SECOND');assert.equal(fx.state.data.length,1);
});
test('Employee switch during a read discards the protected response',async()=>{
 const fx=fixture(),pending=fx.client.scan('TAG-A');fx.state.token='B';fx.state.requests[0].resolve(payload());await pending;
 assert.equal(fx.client.data,null);assert.equal(fx.state.data.length,0);
});
test('navigation and logout discard reads already in flight',async()=>{
 for(const change of [state=>state.active=false,state=>state.user='Guest']){
  const fx=fixture(),pending=fx.client.scan('TAG-A');change(fx.state);fx.state.requests[0].resolve(payload());await pending;
  assert.equal(fx.client.data,null);assert.equal(fx.state.data.length,0);
 }
});
test('real ERP user mismatch clears rather than rendering under stale browser identity',async()=>{
 const fx=fixture(),pending=fx.client.scan('TAG-A');fx.state.requests[0].resolve({...payload(),erp_user:'other-user'});await pending;
 assert.equal(fx.client.data,null);assert.match(fx.state.cleared.at(-1),/ERP login changed/);
});
test('periodic current scope revocation clears already displayed facts',async()=>{
 const fx=fixture();await load(fx);const pending=fx.client.check();fx.state.requests.at(-1).resolve({authenticated:true,erp_user:'terminal',scope_stamp:'REVOKED'});await pending;
 assert.equal(fx.client.data,null);assert.match(fx.state.cleared.at(-1),/authorization changed/);
});
test('denied periodic root read clears the result without clearing credential storage',async()=>{
 const fx=fixture();await load(fx);const pending=fx.client.check();fx.state.requests.at(-1).reject(new Error('Root denied'));await pending;
 assert.equal(fx.client.data,null);assert.equal(fx.state.token,'A');
});
test('displayed investigation expires after one minute even with no auth change',async()=>{
 const fx=fixture();await load(fx);fx.state.time+=60000;await fx.client.check();
 assert.equal(fx.client.data,null);assert.equal(fx.state.requests.length,1);assert.match(fx.state.cleared.at(-1),/expired/);
});
test('operator storage change clears the screen and rechecks the new actor',async()=>{
 const fx=fixture();await load(fx);fx.state.token='B';const pending=fx.client.check();
 assert.equal(fx.client.data,null);assert.equal(fx.state.requests.at(-1).args.operator_session_token,'B');
 fx.state.requests.at(-1).resolve({authenticated:true,erp_user:'terminal'});await pending;
});
test('print is a fresh POST API result and never a token-bearing native print URL',async()=>{
 const fx=fixture();await load(fx);const pending=fx.client.print(),request=fx.state.requests.at(-1);
 assert.match(request.method,/get_handling_unit_genealogy_print$/);assert.equal(request.args.handling_unit,'TAG-A');
 request.resolve({erp_user:'terminal',scope_stamp:'SCOPE-A',html:'<html>Fresh fixed report</html>'});await pending;
 assert.equal(fx.state.windows[0].printed,1);assert.match(fx.state.windows[0].html,/Fresh fixed report/);
});
test('operator switch or late revoked print result never reaches the print window',async()=>{
 const fx=fixture();await load(fx);const pending=fx.client.print();fx.state.token='B';
 fx.state.requests.at(-1).resolve({erp_user:'terminal',html:'SECRET'});await pending;
 assert.equal(fx.state.windows[0].html,'');assert.equal(fx.state.windows[0].closed,true);
});
test('print denial closes its empty window and clears protected facts',async()=>{
 const fx=fixture();await load(fx);const pending=fx.client.print();fx.state.requests.at(-1).reject(new Error('Denied'));await pending;
 assert.equal(fx.state.windows[0].closed,true);assert.equal(fx.client.data,null);
});
test('a native reference is reauthorized by the server before navigation',async()=>{
 const fx=fixture();await load(fx);const pending=fx.client.reference({doctype:'Work Order',name:'WO-A',can_open:true});
 assert.match(fx.state.requests.at(-1).method,/open_genealogy_reference$/);assert.equal(fx.state.references.length,0);
 fx.state.requests.at(-1).reject(new Error('Permission changed'));await pending;assert.equal(fx.state.references.length,0);
});
test('continuation carries the opaque cursor and exact authorized original root',async()=>{
 const fx=fixture(),pending=fx.client.scan(null,'opaque-server-cursor','HU-A');
 assert.deepEqual(fx.state.requests[0].args,{operator_session_token:'A',cursor:'opaque-server-cursor',handling_unit:'HU-A'});
 fx.state.requests[0].resolve(payload());await pending;
});
test('global field navigation supports each printed genealogy command without changing Employee identity',()=>{
 const ui=require('../public/js/field_ui.js'),routes=[];global.frappe={set_route:(...args)=>routes.push(args)};
 for(const name of ['GENEALOGY','GENEALOGY_PRINT','GENEALOGY_REFRESH','GENEALOGY_TAGS','GENEALOGY_SECTIONS','GENEALOGY_NEXT','GENEALOGY_PREVIOUS']){
  assert.equal(ui.command('CFG:CMD:'+name,{employee:'EMP-A'}),true);assert.deepEqual(routes.at(-1),['material-genealogy']);
  assert.equal(global.frappe.route_options.cfg_genealogy_command,'CFG:CMD:'+name);
 }
});
test('page preserves Enter/Tab scanner, choices, camera and clear/return focus contracts',()=>{
 const root=path.join(__dirname,'..'),source=fs.readFileSync(path.join(root,'cfg_kanban/page/material_genealogy/material_genealogy.js'),'utf8');
 for(const contract of ["['Enter','Tab']","CFG:SELECT:","CFG:CMD:CANCEL","CFG:CMD:LOGISTICS_PANEL","CFG:CMD:GENEALOGY_SECTIONS",'cfg_kanban_sync_genealogy_route','frappe.ui.Scanner','focus();'])assert.ok(source.includes(contract),contract);
 assert.ok(!source.includes('/printview'));assert.ok(!source.includes('removeItem(SESSION)'));
 const catalog=fs.readFileSync(path.join(root,'api/operator.py'),'utf8'),operator=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 for(const name of ['GENEALOGY','GENEALOGY_PRINT','GENEALOGY_REFRESH','GENEALOGY_TAGS','GENEALOGY_SECTIONS','GENEALOGY_NEXT','GENEALOGY_PREVIOUS']){
  assert.ok(catalog.includes('CFG:CMD:'+name));assert.ok(operator.includes("'"+name+"'"));
 }
});
