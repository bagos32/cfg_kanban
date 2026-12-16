const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.join(__dirname,'..');
class Node{
 constructor(tag){this.tag=tag;this.children=[];this.parent=null;this.style={};this.attributes={};this.className='';this.text='';this.events={};}
 appendChild(node){node.parent=this;this.children.push(node);return node;}
 setAttribute(name,value){this.attributes[name]=String(value);}
 set textContent(value){this.text=String(value);this.children=[];}
 get textContent(){return this.text+this.children.map(n=>n.textContent).join(' ');}
}
const walk=node=>[node,...node.children.flatMap(walk)];
function leaf(name,count){return {mode:'stock_balance',snapshot_token:name+'-token',today:'2026-12-16',updated_at:'2026-12-16 12:00:00',data_age_seconds:0,
 profile:{name,title:name,profile_name:name,access_mode:'Read Only',can_control_dispatch:false,page_rows:5,show_statistics:0,refresh_interval_seconds:30,stale_seconds:60},
 group_by:'None',warnings:[],columns:[{key:'item_code',label:'Item',kind:'text',weight:30},{key:'stock_uom',label:'Stock UOM',kind:'text',weight:10},
 {key:'company_0',label:'MFG',company:'Full Company',kind:'stock_quantity',weight:30},{key:'combined_on_hand',label:'Combined On Hand',kind:'stock_quantity',weight:30}],
 rows:Array.from({length:count},(_,i)=>({name:name+i,item_code:name+i,stock_uom:'Nos',company_0:10,combined_on_hand:10}))};}
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
function environment(){
 let time=0,serial=0,modalCount=0,pending=null,assetPending=null,fail=false,version='v1',customEntries=null,rowCounts={A:25,B:10},modes={};
 const calls=[],renders=[],timers=new Map(),events={},dialogs=[],wrapper={},window={},document={hidden:false,documentElement:{},addEventListener:(name,fn)=>{events[name]=fn;},createElement:tag=>new Node(tag)};
 class JQ{
  constructor(nodes=new Node('div')){this.nodes=Array.isArray(nodes)?nodes:[nodes];this.length=this.nodes.length;this.nodes.forEach((n,i)=>{this[i]=n;});}
  appendTo(target){target[0].appendChild(this[0]);return this;}
  prependTo(target){this[0].parent=target[0];target[0].children.unshift(this[0]);return this;}
  empty(){this[0].textContent='';return this;}
  text(value){if(value===undefined)return this[0].textContent;this[0].textContent=value;return this;}
  html(value){this[0].textContent=value;return this;}
  addClass(){return this;}removeClass(){return this;}toggleClass(){return this;}
  attr(name,value){if(value===undefined)return this[0].attributes[name];this[0].setAttribute(name,value);return this;}
  prop(name,value){this[0][name]=value;return this;}
  on(name,...args){this[0].events[name]=args.at(-1);return this;}
  one(name,fn){this.hiddenHandler=fn;return this;}
  find(selector){return new JQ(walk(this[0]).filter(n=>n.className.split(' ').includes(selector.slice(1))));}
  remove(){for(const n of this.nodes)if(n.parent)n.parent.children=n.parent.children.filter(child=>child!==n);return this;}
 }
 const $=input=>{
  if(input==='.modal:visible')return new JQ(Array.from({length:modalCount},()=>new Node('div')));
  if(input instanceof Node)return new JQ(input);
  const n=new Node(typeof input==='string'?(input.match(/^<(\w+)/)||[])[1]||'div':'div');
  n.className=typeof input==='string'?(input.match(/class=['"]([^'"]*)/)||[])[1]||'':'';return new JQ(n);
 };
 const main=new JQ(),history={url:null,replaceState(_,__,url){this.url=url;}};
 const frappe={pages:{'kanban-floor':{}},utils:{get_url_arg:()=>null,escape_html:x=>String(x)},require:async()=>{if(assetPending)await assetPending.promise;},
  ui:{make_app_page:()=>({main,add_field:()=>({df:{},refresh(){},set_value(){},get_value:()=>''}),set_primary_action(){},add_inner_button(){}}),
   Dialog:class{constructor(){this.$wrapper=new JQ();this.body=new JQ();dialogs.push(this);}get_field(){return {$wrapper:this.body};}show(){}hide(){this.$wrapper.hiddenHandler?.();}}},
  call:async request=>{
   calls.push(structuredClone(request));
   if(request.method.endsWith('get_profiles'))return {message:[{name:'COMBINED',profile_name:'Combined',view_type:'Profile Sequence'},{name:'SECOND_COMBINATION',profile_name:'Other',view_type:'Profile Sequence'},{name:'A',profile_name:'A',view_type:'Stock Balance'}]};
   if(request.method.endsWith('get_stock_breakdown')){
    assert(['A','B'].includes(request.args.profile_name));
    return {message:{item_code:request.args.item_code,company:'Full Company',stock_uom:'Nos',qty:10,warehouses:[{warehouse:'Store',qty:10}],updated_at:'NOW'}};
   }
   if(pending)return pending.promise;
   if(fail)throw new Error('Read denied');
   const name=request.args.profile_name;
   if(name==='A')return {message:leaf('A',rowCounts.A)};
   const entries=customEntries||(name==='SECOND_COMBINATION'?['B','A']:['A','B']).map(profile=>({profile,title:profile,page_seconds:5}));
   let index=Number(request.args.sequence_position)||0;
   if(request.args.sequence_version&&request.args.sequence_version!==version)index=0;
   const current=entries[index].profile;
   const data=leaf(current,rowCounts[current]);if(modes[current])data.mode=modes[current];
   return {message:{mode:'profile_sequence',sequence:{name,title:name,version,index,entries,current_profile:current,page_seconds:entries[index].page_seconds},dashboard:data}};
  }};
 vm.runInNewContext(fs.readFileSync(path.join(root,'public/js/sales_delivery_queue.js'),'utf8'),{window,document,Intl});
 const render=window.CFGDashboardList.render;
 window.cfg_logistics_floor={render:()=>{throw Error('Synthetic renderer failure');}};
 window.CFGDashboardList.render=(d,options)=>{const result=render(d,options);renders.push(d.profile.name+':'+result.page);return result;};
 let source=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_floor/kanban_floor.js'),'utf8');
 source=source.replace(/\binitialise\(\);\s*\n};\s*$/, 'wrapper.testing={state,initialise,select_profile,load_dashboard,advance_sequence,toggle_sequence,stock_details,check_sync_age};\n};');
 vm.runInNewContext(source,{frappe,$,window,document,Intl,__:x=>x,history,location:{pathname:'/app/kanban-floor'},performance:{now:()=>time},
  setTimeout:(fn,delay)=>{const id=++serial;timers.set(id,{fn,due:time+delay});return id;},clearTimeout:id=>timers.delete(id)});
 frappe.pages['kanban-floor'].on_page_load(wrapper);
 return {api:wrapper.testing,frappe,calls,renders,timers,events,dialogs,document,main,history,
  fail:value=>{fail=value;},pending:value=>{pending=value;},version:value=>{version=value;},rows:(name,count)=>{rowCounts[name]=count;},modal:value=>{modalCount=value;},
  entries:value=>{customEntries=value;},
  assets:value=>{assetPending=value;},
  mode:(name,value)=>{modes[name]=value;},
  async until(target){let guard=0;while(true){const next=[...timers].filter(([,t])=>t.due<=target).sort((a,b)=>a[1].due-b[1].due)[0];if(!next)break;if(++guard>1000)throw Error('Timer loop');timers.delete(next[0]);time=next[1].due;await next[1].fn();}time=target;},
  tickClock:value=>{time=value;},text:()=>main[0].textContent,
  sequenceFrames:()=>renders.filter((r,i)=>i===0||renders[i-1]!==r)};
}

test('automatic cycle completes all five pages, then both pages, then loops to profile one',async()=>{
 const e=environment();await e.api.initialise();await e.until(35000);
 assert.deepEqual(e.sequenceFrames(),['A:0','A:1','A:2','A:3','A:4','B:0','B:1','A:0']);
 assert.equal(e.api.state.profile,'COMBINED');assert.equal(e.api.state.salesPage,0);
 assert(e.history.url.includes('profile=COMBINED'));assert(e.text().includes('Profile 1/2'));
});
test('each saved combination has its own selected order and playback starts at first entry',async()=>{
 const e=environment();await e.api.initialise();await e.until(10000);
 await e.api.select_profile('SECOND_COMBINATION');
 assert.equal(e.api.state.sourceProfile,'B');assert.equal(e.api.state.salesPage,0);
 assert(e.history.url.includes('SECOND_COMBINATION'));
});
test('each sequence row uses its saved seconds per page',async()=>{
 const e=environment();e.rows('A',0);e.entries([{profile:'A',title:'A',page_seconds:5},{profile:'B',title:'B',page_seconds:10}]);
 await e.api.initialise();await e.until(14999);assert.equal(e.api.state.sourceProfile,'B');assert.equal(e.api.state.salesPage,0);
 await e.until(15000);assert.equal(e.api.state.salesPage,1);await e.until(25000);assert.equal(e.api.state.sourceProfile,'A');
});
test('repeated source profiles still start at page one with a full dwell interval',async()=>{
 const e=environment();e.entries([{profile:'A',title:'A',page_seconds:5},{profile:'A',title:'Again A',page_seconds:5}]);
 await e.api.initialise();await e.until(25000);assert.equal(e.api.state.sequence.index,1);assert.equal(e.api.state.salesPage,0);
 await e.until(29999);assert.equal(e.api.state.salesPage,0);await e.until(30000);assert.equal(e.api.state.salesPage,1);
});
test('background refresh retains the current page and does not restart its dwell clock',async()=>{
 const e=environment();await e.api.initialise();await e.until(6000);
 assert.equal(e.api.state.salesPage,1);const turned=e.api.state.sequenceTurned;
 await e.api.load_dashboard();assert.equal(e.api.state.salesPage,1);assert.equal(e.api.state.sequenceTurned,turned);
 await e.until(10000);assert.equal(e.api.state.salesPage,2);
});
test('page dwell starts after assets and the first source frame actually render',async()=>{
 const e=environment(),p=deferred();e.assets(p);const initial=e.api.initialise();
 for(let i=0;i<6;i++)await Promise.resolve();e.tickClock(9000);p.resolve();await initial;
 assert.equal(e.api.state.salesPage,0);await e.until(13999);assert.equal(e.api.state.salesPage,0);
 await e.until(14000);assert.equal(e.api.state.salesPage,1);
});
test('pause retains page while refresh continues and resume gives a full new page interval',async()=>{
 const e=environment();await e.api.initialise();await e.until(5000);e.api.toggle_sequence();
 await e.until(20000);assert.equal(e.api.state.salesPage,1);
 e.api.toggle_sequence();await e.until(24999);assert.equal(e.api.state.salesPage,1);
 await e.until(25000);assert.equal(e.api.state.salesPage,2);
});
test('stock details use the exact source profile and pause sequence and refresh safely',async()=>{
 const e=environment();await e.api.initialise();await e.until(5000);
 await e.api.stock_details('A5','Full Company');const count=e.calls.length;
 assert.equal(e.calls.at(-1).args.profile_name,'A');await e.until(25000);
 assert.equal(e.api.state.salesPage,1);assert.equal(e.calls.length,count);
 e.dialogs[0].hide();await e.api.load_dashboard();await e.until(30000);
 assert.equal(e.api.state.salesPage,2);
});
test('an unrelated open dialog holds automatic page changes',async()=>{
 const e=environment();await e.api.initialise();e.modal(1);await e.until(15000);
 assert.equal(e.api.state.salesPage,0);e.modal(0);await e.until(20000);assert.equal(e.api.state.salesPage,1);
});
test('browser hidden time never advances the sequence and visible resume starts a fresh interval',async()=>{
 const e=environment();await e.api.initialise();e.document.hidden=true;e.events.visibilitychange();await e.until(20000);
 assert.equal(e.api.state.salesPage,0);e.document.hidden=false;e.events.visibilitychange();await e.until(25000);
 assert.equal(e.api.state.salesPage,1);
});
test('leaving the Floor stops background work, clears sequence data and rechecks access on return',async()=>{
 const e=environment();await e.api.initialise();e.frappe.pages['kanban-floor'].on_page_hide();const count=e.calls.length;
 await e.until(120000);assert.equal(e.calls.length,count);assert.equal(e.api.state.data,null);
 await e.frappe.pages['kanban-floor'].on_page_show();assert(e.api.state.data);assert(e.calls.length>count);
});
test('returning before the first dashboard request completes does not leave the screen blank',async()=>{
 const e=environment(),p=deferred();e.pending(p);const initial=e.api.initialise();
 for(let i=0;i<6;i++)await Promise.resolve();e.frappe.pages['kanban-floor'].on_page_hide();
 e.pending(null);await e.frappe.pages['kanban-floor'].on_page_show();assert.equal(e.api.state.sourceProfile,'A');
 p.resolve({message:leaf('OLD',5)});await initial;assert.equal(e.api.state.sourceProfile,'A');assert(e.api.state.data);
});
test('a non-list source renderer failure clears data and pauses playback for retry',async()=>{
 const e=environment();e.mode('A','logistics');await e.api.initialise();
 assert.equal(e.api.state.data,null);assert(e.text().includes('Sequence paused'));assert.equal(e.api.state.sequence.index,0);
});
test('failed source refresh clears old quantities and freezes the current entry until retry',async()=>{
 const e=environment();await e.api.initialise();await e.until(5000);e.fail(true);await e.api.load_dashboard();
 assert.equal(e.api.state.data,null);assert(e.text().includes('Sequence paused'));
 await e.until(20000);assert.equal(e.api.state.sequence.index,0);assert.equal(e.api.state.salesPage,1);
 e.fail(false);await e.api.load_dashboard();await e.until(24999);assert.equal(e.api.state.salesPage,1);
 await e.until(25000);assert.equal(e.api.state.salesPage,2);
});
test('failed transition shows no old source values under the next profile name',async()=>{
 const e=environment();await e.api.initialise();await e.until(20000);e.fail(true);await e.until(25000);
 assert.equal(e.api.state.data,null);assert(!e.text().includes('A20'));assert.equal(e.api.state.sequence.index,1);
 e.fail(false);await e.api.load_dashboard();assert.equal(e.api.state.sourceProfile,'B');assert.equal(e.api.state.salesPage,0);
});
test('reordered or edited server sequence restarts the selected cycle without accepting old responses',async()=>{
 const e=environment();await e.api.initialise();await e.until(25000);e.version('v2');await e.api.load_dashboard();
 assert.equal(e.api.state.sequence.index,0);assert.equal(e.api.state.salesPage,0);
 const p=deferred();e.pending(p);const old=e.api.load_dashboard();e.pending(null);await e.api.select_profile('SECOND_COMBINATION');
 p.resolve({message:leaf('OLD',5)});await old;assert.equal(e.api.state.sourceProfile,'B');
});
test('a shrinking result finishes its last current page and proceeds rather than wrapping to page one',async()=>{
 const e=environment();await e.api.initialise();await e.until(20000);e.rows('A',10);await e.api.load_dashboard();
 assert.equal(e.api.state.salesPage,1);await e.until(25000);assert.equal(e.api.state.sourceProfile,'B');
});
test('empty result holds one page then advances to the next source',async()=>{
 const e=environment();e.rows('A',0);await e.api.initialise();assert.equal(e.api.state.pageCount,1);await e.until(5000);
 assert.equal(e.api.state.sourceProfile,'B');assert.equal(e.api.state.salesPage,0);
});
test('stale data clears quantities and cannot advance based on an expired readiness snapshot',async()=>{
 const e=environment();await e.api.initialise();e.tickClock(61000);e.api.check_sync_age();
 assert.equal(e.api.state.data,null);assert(e.text().includes('stale'));
 assert.equal(e.api.state.sequence.index,0);
});
test('switching to a standalone profile stops sequence playback and keeps its normal navigation',async()=>{
 const e=environment();await e.api.initialise();await e.api.select_profile('A');await e.until(20000);
 assert.equal(e.api.state.sequence,null);assert.equal(e.api.state.salesPage,0);assert.equal(e.calls.at(-1).args.profile_name,'A');
});
test('combined Profile setup has an ordered entry table, read-only access and an individual-profile picker',async()=>{
 const handlers={},queries={},visibility={},calls=[];
 const frappe={ui:{form:{on:(name,events)=>{handlers[name]=events;}}},call:async request=>{calls.push(request);throw Error('Sequence must not request a column catalogue');}};
 const frm={doc:{name:'MY COMBINATION',view_type:'Profile Sequence',access_mode:'Supervisor'},
  set_query:(...args)=>{queries[args.slice(0,-1).join(':')]=args.at(-1);},
  toggle_display:(fields,on)=>{for(const field of [].concat(fields))visibility[field]=on;},toggle_enable(){},set_value:async(field,value)=>{frm.doc[field]=value;}};
 vm.runInNewContext(fs.readFileSync(path.join(root,'public/js/cfg_kanban_dashboard_profile.js'),'utf8'),{frappe,__:value=>value});
 const events=handlers['CFG Kanban Dashboard Profile'];events.setup(frm);await events.view_type(frm);
 assert.equal(frm.doc.access_mode,'Read Only');assert.equal(visibility.workstations,false);assert.equal(visibility.company,false);assert.equal(visibility.item_group,false);
 assert.equal(calls.length,0);const filters=queries['dashboard_profile:sequence_entries']().filters;
 assert.equal(filters.active,1);assert.equal(filters.view_type[1],'Profile Sequence');assert.equal(filters.name[1],'MY COMBINATION');
 const schema=JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban/doctype/cfg_kanban_dashboard_profile/cfg_kanban_dashboard_profile.json'),'utf8'));
 assert(schema.fields.find(f=>f.fieldname==='view_type').options.includes('Profile Sequence'));
 assert.equal(schema.fields.find(f=>f.fieldname==='sequence_entries').options,'CFG Kanban Dashboard Sequence Entry');
 const child=JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban/doctype/cfg_kanban_dashboard_sequence_entry/cfg_kanban_dashboard_sequence_entry.json'),'utf8'));
 assert.equal(child.istable,1);assert.equal(child.fields.find(f=>f.fieldname==='page_seconds').default,'15');
});
