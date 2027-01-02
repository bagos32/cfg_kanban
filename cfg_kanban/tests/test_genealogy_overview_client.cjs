const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {create}=require('../public/js/genealogy_overview_client.js');
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
function fixture(){
 const state={user:'terminal',token:'OP-A',active:true,time:1000,requests:[],data:[],details:[],cleared:[],statuses:[],errors:[],windows:[],references:[],aborts:0};
 const client=create({user:()=>state.user,token:()=>state.token,active:()=>state.active,now:()=>state.time,
  call:(method,args)=>{const p=deferred();p.promise.abort=()=>state.aborts++;state.requests.push({method,args,...p});return p.promise;},
  clear:value=>state.cleared.push(value),data:value=>state.data.push(value),details:value=>state.details.push(value),
  status:value=>state.statuses.push(value),context(){},error:(error,meta)=>state.errors.push({error,meta}),
  openReference:value=>state.references.push(value),openPrint:()=>{const w={closed:false,html:'',printed:0,close(){this.closed=true;},focus(){},print(){this.printed++;},document:{open(){},close(){},write(html){w.html=html;}}};state.windows.push(w);return w;}});
 return {state,client};
}
const overview=(name='HU-A')=>({view:'overview',authenticated:true,erp_user:'terminal',scope_stamp:'SCOPE',focus:{name,visible_code:'TAG-'+name},current_contents:{items:[],page:1},recent_activity:{items:[]}});
const full=()=>({...overview(),view:'history',root:'HU-A',section:'timeline',filters:{all_dates:true},rows:[{name:'EVENT'}],page_token:'PAGE',pagination:{page:1,next:'NEXT'}});
async function load(fx){const p=fx.client.scan('TAG-A');fx.state.requests.at(-1).resolve(overview());await p;}
test('normal scan uses only the overview endpoint and keeps operator credential in POST args',async()=>{
 const fx=fixture();await load(fx);assert.equal(fx.state.requests.length,1);
 assert.match(fx.state.requests[0].method,/get_handling_unit_overview$/);
 assert.deepEqual(fx.state.requests[0].args,{scan_value:'TAG-A',operator_session_token:'OP-A'});
 assert.equal(fx.client.details,null);assert.equal(fx.client.data.focus.name,'HU-A');
});
test('failed initial load keeps a retry target and never removes the operator credential',async()=>{
 const fx=fixture();const p=fx.client.scan('TANK');fx.state.requests[0].reject(new Error('Gateway timeout'));await p;
 assert.equal(fx.client.data,null);assert.equal(fx.client.canRefresh,true);assert.equal(fx.state.token,'OP-A');
 const retry=fx.client.refresh();assert.equal(fx.state.requests.at(-1).args.scan_value,'TANK');
 fx.state.requests.at(-1).resolve(overview('TANK'));await retry;assert.equal(fx.client.data.focus.name,'TANK');
});
test('rapid second scan aborts when possible and rejects a late older result',async()=>{
 const fx=fixture(),first=fx.client.scan('FIRST'),second=fx.client.scan('SECOND');
 assert.equal(fx.state.aborts,1);fx.state.requests[1].resolve(overview('SECOND'));await second;
 fx.state.requests[0].resolve(overview('FIRST'));await first;assert.equal(fx.client.data.focus.name,'SECOND');
});
test('60-second freshness revalidates current facts without blanking or removing credentials',async()=>{
 const fx=fixture();await load(fx);fx.state.time+=60000;const before=fx.state.cleared.length,p=fx.client.check();
 fx.state.requests.at(-1).resolve({erp_user:'terminal',authenticated:true,scope_stamp:'SCOPE'});await new Promise(setImmediate);
 assert.ok(fx.client.data);assert.equal(fx.state.requests.at(-1).args.passive,1);
 fx.state.requests.at(-1).resolve(overview());await p;
 assert.ok(fx.client.data);assert.equal(fx.state.cleared.length,before);assert.equal(fx.state.token,'OP-A');
});
test('background refresh preserves the exact history page and passively rechecks it',async()=>{
 const fx=fixture();await load(fx);let p=fx.client.investigate(null,{section:'timeline',filters:{all_dates:true}});fx.state.requests.at(-1).resolve(full());await p;
 fx.state.time+=60000;p=fx.client.check();fx.state.requests.at(-1).resolve({erp_user:'terminal',authenticated:true,scope_stamp:'SCOPE'});await new Promise(setImmediate);
 fx.state.requests.at(-1).resolve(overview());await new Promise(setImmediate);
 assert.match(fx.state.requests.at(-1).method,/get_genealogy_history$/);assert.equal(fx.state.requests.at(-1).args.cursor,'PAGE');assert.equal(fx.state.requests.at(-1).args.passive,1);
 fx.state.requests.at(-1).resolve(full());await p;assert.equal(fx.client.details.page_token,'PAGE');
});
test('network interruption at stale boundary clears facts with an explicit reason and retains retry',async()=>{
 const fx=fixture();await load(fx);fx.state.time+=60000;const p=fx.client.check();fx.state.requests.at(-1).reject(new Error('Network interrupted'));await p;
 assert.equal(fx.client.data,null);assert.equal(fx.client.canRefresh,true);assert.equal(fx.state.token,'OP-A');assert.match(fx.state.statuses.at(-1).message,/Unable to revalidate/);
});
test('scope revocation clears already displayed contents without native fallback',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.check();fx.state.requests.at(-1).resolve({erp_user:'terminal',authenticated:true,scope_stamp:'REVOKED'});await p;
 assert.equal(fx.client.data,null);assert.equal(fx.state.token,'OP-A');assert.equal(fx.state.requests.length,2);
});
test('technical authorization-check error also clears sensitive facts but does not pretend logout',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.check();fx.state.requests.at(-1).reject(new Error('Network interrupted'));await p;
 assert.ok(fx.client.data);assert.equal(fx.client.canRefresh,true);assert.equal(fx.state.token,'OP-A');
 assert.equal(fx.state.errors.at(-1).meta.panel,'authorization');
});
test('Full Evidence is requested explicitly, using the exact authorized root',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.investigate();
 assert.match(fx.state.requests.at(-1).method,/get_genealogy_history$/);assert.equal(fx.state.requests.at(-1).args.handling_unit,'HU-A');
 fx.state.requests.at(-1).resolve(full());await p;assert.ok(fx.client.details);assert.equal(fx.client.data.view,'overview');
});
test('technical Full Evidence failure retains fresh overview and offers panel retry',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.investigate();fx.state.requests.at(-1).reject(new Error('Worker timed out'));await p;
 assert.equal(fx.client.data.focus.name,'HU-A');assert.equal(fx.client.details,null);assert.equal(fx.state.token,'OP-A');
 assert.equal(fx.state.statuses.at(-1).panel,'details');assert.equal(fx.state.errors.at(-1).meta.retained,true);
});
test('permission rejection in Full Evidence clears the overview as well',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.investigate();
 fx.state.requests.at(-1).reject({status:403,responseJSON:{exc_type:'PermissionError'}});await p;
 assert.equal(fx.client.data,null);assert.equal(fx.state.token,'OP-A');
});
test('new scan prevents old Full Evidence from attaching to the new identity',async()=>{
 const fx=fixture();await load(fx);const old=fx.client.investigate(),oldRequest=fx.state.requests.at(-1),next=fx.client.scan('NEW');
 fx.state.requests.at(-1).resolve(overview('NEW'));await next;oldRequest.resolve(full());await old;
 assert.equal(fx.client.data.focus.name,'NEW');assert.equal(fx.client.details,null);
});
test('stale retained facts cannot survive a late technical detail failure',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.investigate();fx.state.time+=60001;fx.state.requests.at(-1).reject(new Error('Timeout'));await p;
 assert.equal(fx.client.data,null);assert.equal(fx.client.canRefresh,true);
});
test('actor switch clears both data and retry target then checks the new operator',async()=>{
 const fx=fixture();await load(fx);fx.state.token='OP-B';const p=fx.client.check();
 assert.equal(fx.client.data,null);assert.equal(fx.client.canRefresh,false);assert.equal(fx.state.requests.at(-1).args.operator_session_token,'OP-B');
 fx.state.requests.at(-1).resolve({erp_user:'terminal',authenticated:true,scope_stamp:'NEW'});await p;
});
test('operator switch during a read never applies that response',async()=>{
 const fx=fixture(),p=fx.client.scan('TAG-A');fx.state.token='OP-B';fx.state.requests[0].resolve(overview());await p;
 assert.equal(fx.client.data,null);assert.equal(fx.state.data.length,0);
});
test('default printing rebuilds bounded overview and never invokes full graph print',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.print();assert.match(fx.state.requests.at(-1).method,/get_handling_unit_overview_print$/);
 fx.state.requests.at(-1).resolve({erp_user:'terminal',scope_stamp:'SCOPE',html:'<html>Current facts</html>'});await p;
 assert.equal(fx.state.windows[0].printed,1);assert.equal(fx.state.windows[0].html,'<html>Current facts</html>');
});
test('changed print scope closes the blank popup and does not print protected results',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.print();fx.state.requests.at(-1).resolve({erp_user:'terminal',scope_stamp:'CHANGED',html:'PRIVATE'});await p;
 assert.equal(fx.state.windows[0].closed,true);assert.equal(fx.state.windows[0].printed,0);assert.equal(fx.state.windows[0].html,'');assert.equal(fx.client.data,null);
});
test('technical print failure retains fresh overview and closes popup',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.print();fx.state.requests.at(-1).reject(new Error('Print timeout'));await p;
 assert.equal(fx.state.windows[0].closed,true);assert.equal(fx.client.data.focus.name,'HU-A');
});
test('native reference uses bounded reauthorization and changed scope does not navigate',async()=>{
 const fx=fixture();await load(fx);const p=fx.client.reference({doctype:'Stock Entry',name:'STE',can_open:true});
 assert.match(fx.state.requests.at(-1).method,/open_genealogy_overview_reference$/);
 fx.state.requests.at(-1).resolve({erp_user:'terminal',scope_stamp:'OTHER',doctype:'Stock Entry',name:'STE'});await p;
 assert.equal(fx.state.references.length,0);assert.equal(fx.client.data,null);
});
test('current content paging stays root-bound and returns to previous opaque page',async()=>{
 const fx=fixture();const p=fx.client.scan('TANK');const first=overview('TANK');first.current_contents.next_cursor='CURSOR';fx.state.requests[0].resolve(first);await p;
 const next=fx.client.pageContents('next');assert.equal(fx.state.requests.at(-1).args.content_cursor,'CURSOR');assert.equal(fx.state.requests.at(-1).args.handling_unit,'TANK');
 const second=overview('TANK');second.current_contents.page=2;fx.state.requests.at(-1).resolve(second);await next;
 assert.equal(fx.client.canPreviousContents,true);const prev=fx.client.pageContents('previous');
 assert.equal(fx.state.requests.at(-1).args.content_cursor,undefined);fx.state.requests.at(-1).resolve(first);await prev;
 assert.equal(fx.client.canPreviousContents,false);
});
test('Cancel clears pending protected requests and cannot be undone by a late response',async()=>{
 const fx=fixture(),p=fx.client.scan('TAG-A');fx.client.clear();fx.state.requests[0].resolve(overview());await p;
 assert.equal(fx.client.data,null);assert.equal(fx.client.canRefresh,false);assert.equal(fx.state.token,'OP-A');
});
test('new command labels have global routes, production dispatch, catalogue and help',()=>{
 const root=path.join(__dirname,'..'),ui=require('../public/js/field_ui.js'),routes=[];global.frappe={set_route:(...a)=>routes.push(a)};
 const catalogue=fs.readFileSync(path.join(root,'api/operator.py'),'utf8'),production=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
 for(const name of ['GENEALOGY_DETAILS','GENEALOGY_OVERVIEW','GENEALOGY_HISTORY','GENEALOGY_FILTERS','GENEALOGY_SEARCH','GENEALOGY_ALL_DATES','GENEALOGY_TODAY','GENEALOGY_7_DAYS','GENEALOGY_30_DAYS','GENEALOGY_CLEAR_FILTERS','GENEALOGY_INSPECT','GENEALOGY_CONTAINER']){
  assert.equal(ui.command('CFG:CMD:'+name,{}),true);assert.deepEqual(routes.at(-1),['material-genealogy']);
  assert.ok(catalogue.includes('CFG:CMD:'+name));assert.ok(production.includes("'"+name+"'"));
 }
 const page=fs.readFileSync(path.join(root,'cfg_kanban/page/material_genealogy/material_genealogy.js'),'utf8');
 for(const contract of ["['Enter','Tab']",'CFG:SELECT:','CFG:CMD:CANCEL','CFG:CMD:LOGISTICS_PANEL','CFG:CMD:GENEALOGY_DETAILS','CFG:CMD:GENEALOGY_OVERVIEW',
  'preventScroll:true','genealogy-overview','genealogy-retry','frappe.ui.Scanner','SCROLL_(UP|DOWN|TOP|BOTTOM)'])assert.ok(page.includes(contract),contract);
 assert.ok(!page.includes('removeItem(SESSION)'));
});
