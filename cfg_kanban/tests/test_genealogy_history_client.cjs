const test=require('node:test'),assert=require('node:assert/strict');
const {create}=require('../public/js/genealogy_history_client.js');
function fixture(){
 const s={user:'terminal',token:'OP',active:true,root:'HU-A',now:0,calls:[],data:[],clear:[],errors:[],opened:[]};
 const c=create({user:()=>s.user,token:()=>s.token,active:()=>s.active,root:()=>s.root,now:()=>s.now,
  call:(method,args)=>new Promise((resolve,reject)=>s.calls.push({method,args,resolve,reject})),data:(v,m)=>s.data.push({v,m}),clear:m=>s.clear.push(m),error:(e,m)=>s.errors.push({e,m}),openReference:v=>s.opened.push(v),openPrint:()=>s.popup});
 return {s,c};
}
const dto=(section='timeline')=>({erp_user:'terminal',scope_stamp:'S',root:'HU-A',section,rows:[{name:'ROW'}],filters:{all_dates:true},page_token:'PAGE2',pagination:{page:2,next:'NEXT',previous:'PREV'}});
async function load(f){const p=f.c.open('HU-A',{section:'timeline',filters:{all_dates:true}},'NEXT');f.s.calls.at(-1).resolve(dto());await p;}
test('one exact root/section/filter/continuation, POST credential and bounded page size',async()=>{
 const f=fixture();await load(f);assert.match(f.s.calls[0].method,/get_genealogy_history$/);assert.equal(f.s.calls[0].args.cursor,'NEXT');assert.equal(f.s.calls[0].args.page_size,20);assert.equal(f.s.calls[0].args.operator_session_token,'OP');assert.ok(!('scan_value' in f.s.calls[0].args));
});
test('page replacement retains only the newest page, not a lifetime result cache',async()=>{
 const f=fixture();await load(f);const p=f.c.open('HU-A',{},'NEXT');f.s.calls.at(-1).resolve({...dto(),rows:[{name:'NEW'}]});await p;assert.deepEqual(f.c.data.rows,[{name:'NEW'}]);assert.ok(!('pages' in f.c));
});
test('passive revalidation uses exact page token and never extends session by default',async()=>{
 const f=fixture();await load(f);f.s.now=60001;assert.equal(f.c.needsRefresh,true);const p=f.c.revalidate();assert.equal(f.s.calls.at(-1).args.cursor,'PAGE2');assert.equal(f.s.calls.at(-1).args.passive,1);f.s.calls.at(-1).resolve(dto());await p;assert.equal(f.c.needsRefresh,false);assert.equal(f.s.data.at(-1).m.passive,true);
});
test('late page cannot replace newer selection',async()=>{
 const f=fixture(),first=f.c.open('HU-A'),second=f.c.open('HU-A',{section:'certificate_runs'});f.s.calls[1].resolve(dto('certificate_runs'));await second;f.s.calls[0].resolve(dto());await first;assert.equal(f.c.data.section,'certificate_runs');
});
test('actor/root switch and Cancel reject in-flight data',async()=>{
 for(const change of [f=>f.s.token='NEW',f=>f.s.root='OTHER',f=>f.c.clear()]){const f=fixture(),p=f.c.open('HU-A');change(f);f.s.calls[0].resolve(dto());await p;assert.equal(f.c.data,null);}
});
test('transient failure retains fresh page; stale failure clears only its facts and keeps query',async()=>{
 const f=fixture();await load(f);let p=f.c.revalidate();f.s.calls.at(-1).reject(Error('network'));await p;assert.ok(f.c.data);f.s.now=60001;p=f.c.revalidate();f.s.calls.at(-1).reject(Error('network'));await p;assert.equal(f.c.data,null);assert.equal(f.c.query.cursor,'PAGE2');assert.equal(f.s.token,'OP');
});
test('print reauthorizes the current page and closes a scope-mismatched response',async()=>{
 const f=fixture();await load(f);const w={printed:0,closed:false,document:{open(){},write(){},close(){}},close(){this.closed=true},focus(){},print(){this.printed++}};f.s.popup=w;
 let p=f.c.print();assert.match(f.s.calls.at(-1).method,/get_genealogy_history_print$/);assert.equal(f.s.calls.at(-1).args.cursor,'PAGE2');f.s.calls.at(-1).resolve({erp_user:'terminal',scope_stamp:'S',html:'PAGE ONLY'});await p;assert.equal(w.printed,1);
 p=f.c.print();f.s.calls.at(-1).resolve({erp_user:'terminal',scope_stamp:'NEW',html:'PRIVATE'});await p;assert.equal(w.closed,true);assert.equal(w.printed,1);
});
test('linked ERP reference requires fresh exact-page membership',async()=>{
 const f=fixture();await load(f);const p=f.c.reference({doctype:'Stock Entry',name:'STE',can_open:true});assert.match(f.s.calls.at(-1).method,/open_genealogy_history_reference$/);assert.equal(f.s.calls.at(-1).args.cursor,'PAGE2');f.s.calls.at(-1).resolve({erp_user:'terminal',scope_stamp:'S',doctype:'Stock Entry',name:'STE'});await p;assert.equal(f.s.opened.length,1);
});
test('a response for another root or section is rejected before display',async()=>{
 for(const value of [{...dto(),root:'HU-OTHER'},dto('certificate_runs')]){const f=fixture(),p=f.c.open('HU-A');f.s.calls.at(-1).resolve(value);await p;assert.equal(f.c.data,null);assert.equal(f.s.data.length,0);assert.match(f.s.errors[0].e.message,/does not match/);}
});
