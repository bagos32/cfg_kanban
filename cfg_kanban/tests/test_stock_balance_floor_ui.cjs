const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.join(__dirname,'..');
class Node{
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.attributes={};this.className='';this.text='';}
 appendChild(node){this.children.push(node);return node;}
 setAttribute(name,value){this.attributes[name]=String(value);}
 set textContent(value){this.text=String(value);this.children=[];}
 get textContent(){return this.text+this.children.map(n=>n.textContent).join(' ');}
}
const walk=node=>[node,...node.children.flatMap(walk)];
function data(){return {mode:'stock_balance',snapshot_token:'a'.repeat(64),updated_at:'2026-12-16 12:00:00',today:'2026-12-16',data_age_seconds:0,
 profile:{title:'Posted stock',page_rows:5,show_statistics:1,refresh_interval_seconds:30,stale_seconds:60},
 statistics:{items:2,companies:2,warehouses:3},statistics_labels:{items:'Items',companies:'Companies',warehouses:'Warehouses'},
 group_by:'None',warnings:[],columns:[{key:'item',label:'Item',weight:26,kind:'text'},{key:'stock_uom',label:'Stock UOM',weight:10,kind:'text'},
 {key:'company_0',label:'Manufacturing Co.',company:'A',weight:16,kind:'stock_quantity',precision:6,alignment:'right'},
 {key:'company_1',label:'Sales Co.',company:'B',weight:16,kind:'stock_quantity',precision:6,alignment:'right'},
 {key:'combined_on_hand',label:'Combined On Hand',weight:18,kind:'stock_quantity',precision:6,alignment:'right'}],
 rows:[{name:'FLV_WATER',item_code:'FLV_WATER',item:'FLV_WATER · Flavored Water',stock_uom:'Litre',company_0:1800,company_1:600,combined_on_hand:2400},
 {name:'TPJ',item_code:'TPJ',item:'TPJ · Flour',stock_uom:'Bag',company_0:50,company_1:0,combined_on_hand:50}]};}
function renderer(){const window={innerWidth:1920,innerHeight:1080};vm.runInNewContext(fs.readFileSync(path.join(root,'public/js/sales_delivery_queue.js'),'utf8'),{window,Intl,document:{createElement:tag=>new Node(tag)}});return window.CFGDashboardList;}
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
function floor(){
 const wrapper={},calls=[],dialogs=[],timers=new Map(),events={};let timerId=0,clock=1000,reply=data(),failure=false,pending=null,detailPending=null,assetFailure=false;
 class JQ{
  constructor(node=new Node('div')){this[0]=node;this.hiddenHandler=null;}
  appendTo(target){if(target instanceof JQ)target[0].appendChild(this[0]);return this;}
  empty(){this[0].textContent='';return this;} text(value){if(value===undefined)return this[0].textContent;this[0].textContent=value;return this;}
  html(value){this[0].textContent=value;return this;} addClass(){return this;} removeClass(){return this;} toggleClass(){return this;}
  attr(name,value){if(value===undefined)return this[0].attributes[name];this[0].setAttribute(name,value);return this;}
  on(){return this;} one(event,callback){this.hiddenHandler=callback;return this;} prop(){return this;}
 }
 const main=new JQ(),window={},document={hidden:false,documentElement:{},addEventListener:(key,fn)=>{events[key]=fn;}};
 const $=()=>new JQ();
 const frappe={pages:{'kanban-floor':{}},ui:{make_app_page:()=>({main,add_field:()=>({df:{},refresh(){},get_value:()=>'',set_value(){}}),set_primary_action(){},add_inner_button(){}}),
 Dialog:class{constructor(){this.$wrapper=new JQ();this.body=new JQ();dialogs.push(this);}get_field(){return {$wrapper:this.body};}show(){}hide(){this.$wrapper.hiddenHandler?.();}}},
 utils:{get_url_arg:()=>null,escape_html:x=>String(x)},require:async()=>{if(assetFailure)throw new Error('Asset missing');},
 call:async args=>{
  calls.push(args);
  if(args.method.endsWith('get_profiles'))return {message:[{name:'STOCK',profile_name:'Stock',view_type:'Stock Balance'},{name:'SECOND',profile_name:'Second',view_type:'Stock Balance'}]};
  if(args.method.endsWith('get_stock_breakdown')){
   if(detailPending)return detailPending.promise;
   return {message:{item_code:'FLV_WATER',company:'A',stock_uom:'Litre',qty:1800,warehouses:[{warehouse:'Production Store',qty:1200},{warehouse:'Finished Store',qty:600}],updated_at:reply.updated_at,quantity_precision:6}};
  }
  if(pending)return pending.promise;
  if(failure)throw new Error('Denied');
  return {message:structuredClone(reply)};
 }};
 window.CFGDashboardList=renderer();
 let source=fs.readFileSync(path.join(root,'cfg_kanban/page/kanban_floor/kanban_floor.js'),'utf8');
 source=source.replace(/\binitialise\(\);\s*\n};\s*$/, 'wrapper.testing={state,initialise,load_dashboard,select_profile,stock_details,check_sync_age,render_sales};\n};');
 vm.runInNewContext(source,{frappe,$,window,document,Intl,__:x=>x,history:{replaceState(){}},location:{pathname:'/app/kanban-floor'},
 performance:{now:()=>clock},setTimeout:(fn,delay)=>{const id=++timerId;timers.set(id,{fn,delay});return id;},clearTimeout:id=>timers.delete(id)});
 frappe.pages['kanban-floor'].on_page_load(wrapper);
 return {api:wrapper.testing,calls,dialogs,main,timers,events,
   clock:value=>{clock=value;},reply:value=>{reply=value;},fail:value=>{failure=value;},
   pending:value=>{pending=value;},detailPending:value=>{detailPending=value;},assetFail:value=>{assetFailure=value;}};
}

test('shared engine renders dynamic companies, numeric zero and combined stock with separate UOM rows',()=>{
 const view=renderer().render(data()),nodes=walk(view.element),text=view.element.textContent;
 assert.equal(nodes.filter(n=>n.tag==='th').map(n=>n.text).join('|'),'Item|Stock UOM|Manufacturing Co.|Sales Co.|Combined On Hand');
 assert.equal(nodes.filter(n=>n.tag==='button').length,4);
 assert(nodes.some(n=>n.tag==='button'&&n.text==='0'));assert(text.includes('2,400'));assert(text.includes('Litre'));assert(text.includes('Bag'));
 assert(nodes.some(n=>n.className==='cfg-stock-combined'));assert(text.includes('refreshed 2026-12-16 12:00:00'));
 assert(!text.includes('Deadline indicators'));assert(!text.includes('Due Today'));
});
test('missing data remains unavailable and negative native quantities retain precision',()=>{
 const d=data();d.rows[0].company_0=-3.123456;d.rows[0].company_1=null;
 const text=renderer().render(d).element.textContent;
 assert(text.includes('-3.123456'));assert(text.includes('Unavailable'));
});
test('Safety Stock shows once per Item and below-threshold rows include text as well as colour',()=>{
 const d=data();d.profile.highlight_safety=true;d.statistics.below_safety=1;d.statistics_labels.below_safety='Below Safety Stock';
 d.columns.push({key:'safety_stock',label:'Safety Stock',kind:'stock_quantity',weight:10,precision:6});
 d.rows[0].safety_stock=2500;d.rows[0].below_safety=true;d.rows[1].safety_stock=0;d.rows[1].below_safety=false;
 const view=renderer().render(d),nodes=walk(view.element);
 assert.equal(nodes.filter(n=>n.tag==='th'&&n.text==='Safety Stock').length,1);
 assert.equal(nodes.filter(n=>n.tag==='tr'&&n.className.includes('cfg-stock-below-safety')).length,1);
 assert.equal(nodes.filter(n=>n.className==='cfg-stock-safety-note'&&n.text==='Below Safety Stock').length,1);
 assert(view.element.textContent.includes('No positive threshold'));
 assert(view.element.textContent.includes('Below Safety Stock: 1'));
 d.profile.highlight_safety=false;
 assert(!walk(renderer().render(d).element).some(n=>n.className.includes('cfg-stock-below-safety')));
});
test('selected detail columns, their order and explicit display rounding do not change raw totals',()=>{
 const d=data();d.columns=[{key:'item_name',label:'Item Name',kind:'text',weight:20}, {...d.columns[2],display_format:'One Decimal'},d.columns[1],d.columns[4]];
 d.rows[0].item_name='Water';d.rows[0].company_0=1800.125678;
 const v=renderer().render(d),nodes=walk(v.element);
 assert.deepEqual(nodes.filter(n=>n.tag==='th').map(n=>n.text),['Item Name','Manufacturing Co.','Stock UOM','Combined On Hand']);
 assert(v.element.textContent.includes('1,800.1'));assert.equal(d.rows[0].company_0,1800.125678);
 assert.equal(nodes.filter(n=>n.tag==='button').length,2);
 assert.equal(nodes.find(n=>n.tag==='button').attributes['data-item'],'FLV_WATER');
});
test('stock labels are literal text, never HTML or executable links',()=>{
 const d=data();d.rows[0].item='<img src=x onerror=alert(1)>';d.columns[2].label='<script>bad</script>';
 const v=renderer().render(d),nodes=walk(v.element);
 assert(v.element.textContent.includes('<img'));assert(!nodes.some(n=>['img','script','audio','video'].includes(n.tag)));
});
test('abbreviated company headers keep full Company identities for warehouse drill-down',()=>{
 const d=data();d.columns[2].label='MFG';d.columns[3].label='SALE';
 const view=renderer().render(d),nodes=walk(view.element);
 assert(nodes.some(n=>n.tag==='th'&&n.text==='MFG'));assert(nodes.some(n=>n.tag==='th'&&n.text==='SALE'));
 assert.equal(nodes.find(n=>n.tag==='button').attributes['data-company'],'A');
 assert(nodes.find(n=>n.tag==='button').attributes['aria-label'].endsWith('/ A'));
 assert(view.element.textContent.includes('2,400'));
});
test('pagination preserves every Item and all company totals before slicing',()=>{
 const d=data();d.rows=Array.from({length:12},(_,i)=>({...d.rows[0],name:'ITEM'+i,item_code:'ITEM'+i}));
 const seen=new Set();for(let page=0;page<3;page++)for(const n of walk(renderer().render(d,{page}).element))if(n.attributes['data-line'])seen.add(n.attributes['data-line']);
 assert.equal(seen.size,12);
});
test('paired-TV Stock Balance uses literal quantity text with no drill buttons or controls',()=>{
 const view=renderer().render(data(),{network:true}),nodes=walk(view.element);
 assert(view.element.textContent.includes('2,400'));assert(view.element.textContent.includes('Manufacturing Co.'));
 assert(!nodes.some(n=>['button','a','input','select','textarea','form'].includes(n.tag)));
});
test('Floor requests only a saved profile and preserves the existing shared renderer',async()=>{
 const e=floor();await e.api.initialise();assert.equal(e.api.state.data.mode,'stock_balance');
 assert.equal(e.calls.at(-1).method,'cfg_kanban.api.dashboard.get_dashboard');
 assert.equal(Object.keys(e.calls.at(-1).args).join(','),'profile_name');
});
test('warehouse drill sends Item, Company and exact stock snapshot, with no client warehouse override',async()=>{
 const e=floor();await e.api.initialise();await e.api.stock_details('FLV_WATER','A');
 const request=e.calls.find(c=>c.method.endsWith('get_stock_breakdown'));
 assert.equal(request.args.profile_name,'STOCK');assert.equal(request.args.item_code,'FLV_WATER');assert.equal(request.args.company,'A');
 assert.equal(request.args.snapshot_token,'a'.repeat(64));assert(!('warehouse' in request.args));
 assert(e.dialogs[0].body.text().includes('Production Store'));assert(e.dialogs[0].body.text().includes('1,800'));
 const count=e.calls.length;await e.api.load_dashboard();assert.equal(e.calls.length,count,'refresh pauses while breakdown is open');
});
test('refresh failure clears all old stock numbers immediately',async()=>{
 const e=floor();await e.api.initialise();e.fail(true);await e.api.load_dashboard();
 assert.equal(e.api.state.data,null);assert(e.main[0].children[0].textContent.includes('could not refresh'));
 assert(!e.main[0].children[0].textContent.includes('2,400'));
});
test('bundle loading failure clears old stock quantities and offers retry',async()=>{
 const e=floor();await e.api.initialise();e.assetFail(true);await e.api.load_dashboard();
 assert.equal(e.api.state.data,null);assert(e.main[0].children[0].textContent.includes('could not load'));
 assert(!e.main[0].children[0].textContent.includes('2,400'));
});
test('stock expiry clears the board and any open warehouse breakdown',async()=>{
 const e=floor();await e.api.initialise();await e.api.stock_details('FLV_WATER','A');e.clock(61001);
 assert.equal(e.api.check_sync_age(),false);assert.equal(e.api.state.data,null);
 assert(e.dialogs[0].body.text().includes('expired'));
 assert(e.main[0].children[0].textContent.includes('Stock data stale'));
});
test('denied drill-down clears cached Floor quantities as well as the detail',async()=>{
 const e=floor();await e.api.initialise();const p=deferred();e.detailPending(p);
 const opened=e.api.stock_details('FLV_WATER','A');p.reject(new Error('Permission revoked'));await opened;
 assert.equal(e.api.state.data,null);assert(e.dialogs[0].body.text().includes('unavailable'));
 assert(!e.main[0].children[0].textContent.includes('2,400'));
});
test('late response for another profile cannot replace the selected board',async()=>{
 const e=floor();await e.api.initialise();const p=deferred();e.pending(p);const old=e.api.load_dashboard();
 e.pending(null);const second=data();second.profile.title='Second';e.reply(second);await e.api.select_profile('SECOND');
 p.resolve({message:data()});await old;
 assert.equal(e.api.state.profile,'SECOND');assert.equal(e.api.state.data.profile.title,'Second');
});
test('out-of-order responses for the same profile keep the newest refresh',async()=>{
 const e=floor();await e.api.initialise();const p=deferred();e.pending(p);const old=e.api.load_dashboard();
 e.pending(null);const fresh=data();fresh.updated_at='NEWEST';e.reply(fresh);await e.api.load_dashboard();p.resolve({message:data()});await old;
 assert.equal(e.api.state.data.updated_at,'NEWEST');
});
test('profile change dismisses an old detail and ignores its late data',async()=>{
 const e=floor();await e.api.initialise();const p=deferred();e.detailPending(p);const old=e.api.stock_details('FLV_WATER','A');
 await e.api.select_profile('SECOND');p.resolve({message:{warehouses:[{warehouse:'OLD SECRET',qty:999}]}});await old;
 assert.equal(e.api.state.stockDialog,null);assert(!e.dialogs[0].body.text().includes('OLD SECRET'));
});
test('small-screen stacking and required profile metadata are present',()=>{
 const css=fs.readFileSync(path.join(root,'public/css/sales_delivery_queue.css'),'utf8');assert(css.includes('@media(max-width:760px)'));assert(css.includes('.cfg-stock-floor td:before'));
 const schema=JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban/doctype/cfg_kanban_dashboard_profile/cfg_kanban_dashboard_profile.json'),'utf8'));
 assert(schema.fields.find(f=>f.fieldname==='view_type').options.split('\n').includes('Stock Balance'));
 for(const name of ['stock_companies','stock_warehouses','stock_items','stock_page_rows','stock_max_items','stock_include_zero_items','stock_columns','stock_layout_preview','stock_highlight_safety','stock_company_abbreviations'])assert(schema.fields.some(f=>f.fieldname===name));
 assert.equal(schema.fields.find(f=>f.fieldname==='stock_items').fieldtype,'Table MultiSelect');
 assert.equal(schema.fields.find(f=>f.fieldname==='stock_item').hidden,1);
 const itemSchema=JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban/doctype/cfg_kanban_stock_item/cfg_kanban_stock_item.json'),'utf8'));
 assert.equal(itemSchema.istable,1);assert.equal(itemSchema.fields.length,1);assert.equal(itemSchema.fields[0].options,'Item');
 assert.equal(itemSchema.fields[0].reqd,1);assert.equal(itemSchema.fields[0].in_list_view,1);
 for(const slug of ['cfg_kanban_stock_company','cfg_kanban_stock_warehouse'])assert.equal(JSON.parse(fs.readFileSync(path.join(root,'cfg_kanban/doctype',slug,slug+'.json'),'utf8')).istable,1);
});

test('Dashboard Profile uses the existing column grid for Stock, including defaults, picker options and reset',async()=>{
 const handlers={},buttons={},requests=[],queries={},toggled={},gridOptions=[];
 const labels=['Item','Item Name','Stock UOM','Company Balances','Combined On Hand','Safety Stock'];
 const catalogue={columns:labels.map((label,i)=>({key:'k'+i,label})),defaults:labels.map((label,i)=>['k'+i,10+i])};
 const frm={doc:{view_type:'Stock Balance',active:0,access_mode:'Supervisor',stock_companies:[{company:'A'}],stock_columns:[],delivery_columns:[{column:'Customer'}]},
  fields_dict:{stock_columns:{grid:{update_docfield_property:(...args)=>gridOptions.push(args)}}},
  get_field:()=>null,clear_table:name=>{frm.doc[name]=[];},add_child:(name,row)=>frm.doc[name].push(row),refresh_field(){},
  set_query:(...args)=>queries[args.slice(0,-1).join(':')]=args.at(-1),toggle_display:(fields,show)=>{for(const f of [].concat(fields))toggled[f]=show;},
  toggle_enable(){},set_value:async(name,value)=>{frm.doc[name]=value;},is_new:()=>true,
  add_custom_button:(label,fn)=>{buttons[label]=fn;return {addClass(){}};}};
 const frappe={ui:{form:{on:(name,events)=>{handlers[name]=events;}}},call:async request=>{requests.push(request);return {message:catalogue};},msgprint:assert.fail};
 vm.runInNewContext(fs.readFileSync(path.join(root,'public/js/cfg_kanban_dashboard_profile.js'),'utf8'),{frappe,__:x=>x,locals:{warehouse:{one:{company:'A'}}}});
 const profile=handlers['CFG Kanban Dashboard Profile'];profile.setup(frm);await profile.view_type(frm);
 assert.equal(frm.doc.access_mode,'Read Only');assert.deepEqual(Array.from(frm.doc.stock_columns,r=>r.column),labels);
 assert.equal(gridOptions[0][2],labels.join('\n'));assert.equal(requests[0].args.view_type,'Stock Balance');
 assert.equal(toggled.item_group,true);assert.equal(toggled.company,false);
 assert.equal(queries.stock_items().filters.is_stock_item,1);assert.equal(queries.stock_items().filters.disabled,0);
 assert.equal(queries['warehouse:stock_warehouses'](null,'warehouse','one').filters.company,'A');
 profile.refresh(frm);await new Promise(resolve=>setImmediate(resolve));
 frm.doc.stock_columns=[{column:'Item'}];await buttons['Reset Default Columns']();
 assert.equal(frm.doc.stock_columns.length,6);assert.equal(frm.doc.delivery_columns[0].column,'Customer');
 assert.equal(typeof handlers['CFG Kanban Dashboard Column'].stock_columns_move,'function');
});

test('dense multi-company TVs stack labelled quantities while Desk keeps its saved table',()=>{
 const d=data();for(let i=2;i<8;i++)d.columns.push({key:'company_'+i,company:'Company '+i,label:'Company '+i,weight:3.5,kind:'stock_quantity'});
 assert(renderer().render(d,{network:true}).element.className.includes('cfg-stock-cards'));
 assert(!renderer().render(d).element.className.includes('cfg-stock-cards'));
});
