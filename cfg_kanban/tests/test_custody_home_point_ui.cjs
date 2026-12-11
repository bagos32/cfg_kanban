/* Actual Logistics home-point functions with offline DOM/RPC adapters. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {test}=require('node:test');
const root=path.resolve(__dirname,'..');
const source=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_logistics/kanban_logistics.js'),'utf8');
function extract(name){
 const start=source.search(new RegExp(`\\t(?:async )?function ${name}\\(`));assert(start>=0,name);
 const tail=source.slice(start+1),next=tail.search(/\n\t(?:async )?function /);
 return source.slice(start,start+1+next);
}
function point(rows=1){return {location_card:'HOME',location_reference:'Key Drawer',card_number:'DRAWER-01',company:'CFG',
 rows:Array.from({length:rows},(_,i)=>({item_reference:'KEY-'+String(i+1).padStart(3,'0'),display_name:'Key '+(i+1),availability:'Available',card_type:'Shared Item Loan',home_point:'Drawer',due_on:null,holder_name:null})),
 totals:{Available:rows},checked_on:'2026-12-11 15:00:00',timezone:'Asia/Kuala_Lumpur'};}
function fixture(){
 const s={state:{token:'TOKEN',operator:{employee:'OP'},lookup_epoch:0,home_point_page:0,scan_mode:'lookup',lookup:{home_point_contents:point()}},stored:'TOKEN',calls:[],focus:0,errors:[],rendered:0};
 class Element{
  constructor(html=''){this.content=html;this.length=1;this.children=[];this.events={};}
  find(key){this.fields??={};return this.fields[key]??=new Element();}
  val(v){if(arguments.length){this.value=v;return this;}return this.value||'';}
  html(v){this.content=v;return this;}empty(){this.content='';this.children=[];return this;}
  prependTo(parent){parent.children.unshift(this);return this;}
  on(name,fn){this.events[name]=fn;return this;}
  closest(){return {get:()=>s.scroll};}
 }
 s.scroll={scrollTop:151};s.lookup=new Element();s.scanner=new Element();
 const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const context=vm.createContext({console,URL,URLSearchParams,Set,Map,$:v=>v instanceof Element?v:new Element(v),
  state:s.state,$lookup:s.lookup,$scanner:s.scanner,session_key:'SESSION',page:{main:{}},
  localStorage:{getItem:()=>s.stored},is_current_panel:()=>s.route!==false,
  __:value=>value,frappe:{utils:{escape_html:escape},datetime:{str_to_user:value=>value},
   call:async options=>{s.calls.push(options);if(s.request)return s.request(options);return {message:options.method.endsWith('home_point_contents')?point():{home_point_contents:point()}};}},
  scanner_error:message=>s.errors.push(message),server_error_message:(e,fallback)=>e.message||fallback,focus_scanner:()=>s.focus++,
  clear_manifest_view:options=>{if(!options?.keep_lookup){s.state.lookup_epoch++;s.state.lookup=null;}},
  render_logistics_lookup:()=>{s.rendered++;s.lookup.html('WAREHOUSE');},
  open_manifest:async()=>{},create_dispatch_plan_dialog:()=>{},
 });
 const names=['render_lookup','home_point_contents_html','home_point_scan_command','home_point_command','refresh_home_point_contents','lookup_tag'];
 vm.runInContext(names.map(extract).join('\n')+'\nthis.api={'+names.join(',')+'};',context);
 s.api=context.api;return s;
}
test('home point renders item statuses, allowed holder and a physical-check explanation',()=>{
 const s=fixture(),p=point();Object.assign(p.rows[0],{availability:'On Loan',holder_name:'Aina',overdue:true});p.totals={'On Loan':1};
 const html=s.api.home_point_contents_html(p,0);
 for(const text of ['Home Point Contents','Key Drawer','KEY-001','On Loan','Aina','Overdue','physical presence','does not receive or return'])assert(html.includes(text),text);
 assert(!html.includes('data-mobile'));assert(!html.includes('data-action'));assert(!html.includes('/app/'));
});
test('restricted holder is not inferred from another field and empty contents are explicit',()=>{
 const s=fixture(),p=point();p.rows[0].availability='On Loan';p.rows[0].employee='SECRET';
 const html=s.api.home_point_contents_html(p,0);assert(html.includes('Not shown'));assert(!html.includes('SECRET'));
 assert(s.api.home_point_contents_html(point(0),0).includes('No authorized items'));
});
test('point and item values are escaped before entering HTML',()=>{
 const s=fixture(),p=point();p.location_reference='<img onerror=x>';p.rows[0].display_name='<script>evil</script>';p.rows[0].holder_name='<svg onload=x>';
 const html=s.api.home_point_contents_html(p,0);assert(!html.includes('<script>'));assert(!html.includes('<img'));assert(!html.includes('<svg'));assert(html.includes('&lt;script&gt;'));
});
test('read-only paging limits the visible rows and never calls a write method',async()=>{
 const s=fixture();s.state.lookup.home_point_contents=point(22);
 let html=s.api.home_point_contents_html(s.state.lookup.home_point_contents,0);assert(html.includes('KEY-020'));assert(!html.includes('KEY-021'));
 await s.api.home_point_command('NEXT');assert.equal(s.state.home_point_page,1);
 html=s.lookup.children[0].content;assert(html.includes('KEY-021'));assert(!html.includes('KEY-001'));
 await s.api.home_point_command('NEXT');assert.equal(s.state.home_point_page,1);
 await s.api.home_point_command('PREVIOUS');assert.equal(s.state.home_point_page,0);assert.equal(s.calls.length,0);
});
test('home view appears alongside an existing warehouse view',()=>{
 const s=fixture();s.state.lookup.warehouse_operations={warehouse:'Stores'};s.api.render_lookup();
 assert.equal(s.rendered,1);assert.equal(s.lookup.content,'WAREHOUSE');assert(s.lookup.children[0].content.includes('Home Point Contents'));
});
test('refresh revalidates the exact point without writing or moving scroll/focus',async()=>{
 const s=fixture();assert(await s.api.refresh_home_point_contents('TOKEN'));
 assert.equal(s.calls[0].method,'cfg_kanban.api.custody.home_point_contents');assert.equal(s.calls[0].args.location_card,'HOME');
 assert.equal(s.scroll.scrollTop,151);assert.equal(s.focus,0);
});
test('an access or network failure removes stale readiness and retains the operator login',async()=>{
 const s=fixture();s.request=async()=>{throw new Error('Access revoked');};assert.equal(await s.api.refresh_home_point_contents('TOKEN'),false);
 assert.equal(s.state.lookup,null);assert.equal(s.stored,'TOKEN');assert.deepEqual(s.errors,['Access revoked']);
});
test('a late refresh cannot restore contents after user switching',async()=>{
 const s=fixture();let finish;s.request=()=>new Promise(resolve=>finish=resolve);
 const pending=s.api.refresh_home_point_contents('TOKEN');s.stored='OTHER';s.state.token='OTHER';s.state.lookup=null;
 finish({message:{home_point_contents:point()}});assert.equal(await pending,false);assert.equal(s.state.lookup,null);
});
test('a late refresh cannot replace a different point or clear an open action',async()=>{
 const s=fixture();let finish;s.request=()=>new Promise(resolve=>finish=resolve);
 const pending=s.api.refresh_home_point_contents('TOKEN',()=>s.safe!==false);s.safe=false;
 finish({message:{home_point_contents:point(5)}});assert.equal(await pending,false);assert.equal(s.state.lookup.home_point_contents.rows.length,1);
});
test('latest lookup wins even when two point responses arrive in reverse order',async()=>{
 const s=fixture(),done=[];s.request=()=>new Promise(resolve=>done.push(resolve));
 const first=s.api.lookup_tag('UUID-A'),second=s.api.lookup_tag('UUID-B');const p=point();p.location_card='SECOND';
 done[1]({message:{home_point_contents:p}});await second;done[0]({message:{home_point_contents:point()}});await first;
 assert.equal(s.state.lookup.home_point_contents.location_card,'SECOND');assert.equal(s.calls.length,2);
});
test('manual clear is read-only and transaction scan modes reject home commands',async()=>{
 const s=fixture();s.state.scan_mode='receipt';await s.api.home_point_command('REFRESH');assert.equal(s.calls.length,0);assert(s.errors.length);
 s.state.scan_mode='lookup';await s.api.home_point_command('CLEAR');assert.equal(s.state.lookup,null);assert.equal(s.calls.length,0);
});
test('scanner refresh/paging/clear have dispatch and printable command entries',()=>{
 const catalog=fs.readFileSync(path.join(root,'api/operator.py'),'utf8');
 for(const command of ['REFRESH','NEXT','PREVIOUS','CLEAR'])assert(catalog.includes('CFG:CMD:CUSTODY_HOME_'+command));
 assert(source.includes('CUSTODY_HOME_(REFRESH|NEXT|PREVIOUS|CLEAR)'));assert(source.includes('Home Point Contents lists only your authorized items'));
 assert(source.includes('state.scan_mode === "lookup" && state.lookup?.home_point_contents'));
});
test('physical scanner command labels accept the AIM prefix and never become operator credentials',()=>{
 const s=fixture();
 for(const command of ['REFRESH','NEXT','PREVIOUS','CLEAR']){
  assert.equal(s.api.home_point_scan_command(']Q3cfg:cmd:custody_home_'+command.toLowerCase()),command);
 }
 assert.equal(s.api.home_point_scan_command('CFG:CMD:CUSTODY_HOME_UNKNOWN'),null);
 const scan=extract('process_scan');assert(scan.indexOf('home_point_scan_command(raw)')<scan.indexOf('login_operator(operator || raw)'));
});
test('shared and mobile item views show the independent-return notice',()=>{
 for(const file of ['custody_panel.js','mobile_custody.js'])assert(fs.readFileSync(path.join(root,'public/js',file),'utf8').includes('return_notice'));
});
