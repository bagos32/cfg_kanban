const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const data=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/process_sync_board.json'),'utf8'));
function ui(w=1920,h=1080){
 class Node{
  constructor(tag){this.tag=tag;this.children=[];this.style={setProperty(k,v){this[k]=v;}};this.attributes={};this.className='';this.text='';this.classList={toggle(){}};}
  append(...nodes){this.children.push(...nodes);}appendChild(n){this.children.push(n);return n;}removeChild(n){this.children.splice(this.children.indexOf(n),1);}get firstChild(){return this.children[0];}
  setAttribute(k,v){this.attributes[k]=v;}set textContent(v){this.text=String(v);this.children=[];}get textContent(){return this.text+this.children.map(n=>n.textContent).join(' ');}
 }
 const body=new Node('body'),window={innerWidth:w,innerHeight:h,CFG_DISPLAY_TEST:true,addEventListener(){}};
 const document={createElement:t=>new Node(t),body,documentElement:new Node('html'),addEventListener(){},hidden:false};
 const env={window,document,setTimeout(){return 1;},clearTimeout(){},setInterval(){}};
 for(const f of ['sales_delivery_queue','process_sync_board','network_display'])vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../public/js/'+f+'.js'),'utf8'),env);
 const walk=n=>[n,...n.children.flatMap(walk)];
 return {window,Node,document,render:window.CFGDashboardList.render,walk,api:window.CFGProcessSync};
}
test('one shared view renderer supports Floor and TV and all four layouts',()=>{
 const u=ui();for(const layout of ['Resource Tiles','Horizontal Rows','List','Process Stages'])for(const network of [false,true]){
  const d=structuredClone(data);d.profile.layout=layout;const v=u.render(d,{network}),nodes=u.walk(v.element);assert(v.element.textContent.includes('Read only'));
  assert(!nodes.some(n=>['button','input','a','audio','video','img','script'].includes(n.tag)));assert(v.element.textContent.includes('Next Action')||layout!=='List');
 }
});
test('default pilot has 4 resources in 2 by 2 at 1080p and 4K',()=>{
 for(const [w,h]of [[1920,1080],[3840,2160]]){const u=ui(w,h),v=u.render(data,{network:true});assert.equal(v.pages,1);assert.equal(u.walk(v.element).filter(n=>n.attributes['data-resource']).length,4);assert(u.walk(v.element).some(n=>n.style['--sync-columns']==='2'));}
});
test('scaling and portrait pagination leave every resource reachable without hidden rows',()=>{
 for(const [w,h,scale]of [[1920,1080,150],[3840,2160,150],[1080,1920,150]]){
  const u=ui(w,h),d=structuredClone(data);d.profile.text_scale=150;const v=u.render(d,{network:true,scale}),seen=new Set();
  for(let page=0;page<v.pages;page++)for(const n of u.walk(u.render(d,{network:true,scale,page}).element))if(n.attributes['data-resource'])seen.add(n.attributes['data-resource']);
  assert.equal(seen.size,4);assert(v.pages>=2);
 }
});
test('custom status labels cannot hide real Hold state and text is escaped',()=>{
 const u=ui(),d=structuredClone(data);d.rows[0].status='QC Hold';d.rows[0].display_label='Review next';d.rows[0].resource_name='<img src=bad onerror=bad>';
 const v=u.render(d),text=v.element.textContent;assert(text.includes('Review next · QC Hold'));assert(text.includes('<img src=bad onerror=bad>'));assert(!u.walk(v.element).some(n=>n.tag==='img'));
});
test('reported quantity supports actual zero and configured number format and alignment',()=>{
 const u=ui(),d=structuredClone(data);d.columns.find(c=>c.key==='quantity').display_format='One Decimal';d.columns.find(c=>c.key==='quantity').alignment='right';
 const v=u.render(d);assert(v.element.textContent.includes('0.0 Nos'));assert(v.element.textContent.includes('not a sensor reading'));assert(u.walk(v.element).some(n=>n.tag==='dd'&&n.style.textAlign==='right'));
});
test('Process Stages groups actual statuses once instead of splitting each sequence',()=>{
 const u=ui(),d=structuredClone(data);d.profile.layout='Process Stages';d.profile.page_rows=8;d.rows[3].status=d.rows[0].status;d.rows[3].display_label=d.rows[0].display_label;
 const v=u.render(d);assert.equal(u.walk(v.element).filter(n=>n.className==='cfg-sync-stage').length,3);
});
function display(){const u=ui();let now=1000,done;const app=new u.window.CFGNetworkDisplay.Display({main:new u.Node('main'),status:new u.Node('status'),footer:new u.Node('footer'),now:()=>now,request:(method,cb)=>{done=cb;}});app.schedule=()=>{};app.report=()=>{};app.didRender=()=>{};
 const d={...structuredClone(data),state:'Active',device:{stale_seconds:12,page_seconds:15,display_scale:100,reload_revision:0}};
 return {...u,app,d,advance:ms=>now+=ms,reply:()=>done(null,d)};}
test('TV clears resource readiness immediately on failed refresh',()=>{
 const h=display();h.app.receive(null,h.d);assert(h.app.data);h.app.receive({network:true});assert.equal(h.app.data,null);assert(!h.walk(h.app.main).some(n=>n.attributes['data-resource']));
});
test('a slow response cannot appear live by resetting the freshness clock',()=>{
 const h=display();h.app.poll();h.advance(13000);h.reply();assert.equal(h.app.data,null);assert(h.app.status.textContent.includes('Data Stale'));
});
test('hung polling clears previous readiness at the expiry deadline',()=>{
 const h=display();h.app.receive(null,h.d);h.app.poll();h.advance(12001);h.app.tick();assert.equal(h.app.data,null);
});
test('read-only routing, paired display manager and Desk stale watchdog are integrated',()=>{
 const base=path.join(__dirname,'../'),floor=fs.readFileSync(base+'cfg_kanban/page/kanban_floor/kanban_floor.js','utf8'),tv=fs.readFileSync(base+'public/js/network_display.js','utf8'),manager=fs.readFileSync(base+'cfg_kanban/page/kanban_display_manager/kanban_display_manager.js','utf8');
 assert(floor.includes('state.staleTimer=setTimeout(check_sync_age'));assert(floor.includes('requested_at+(Number(state.data.profile.stale_seconds)'));assert(manager.includes('network_display.profile_query'));assert(fs.readFileSync(path.join(__dirname,'../services/network_display_scope.py'),'utf8').includes('Process Synchronization Board'));assert(tv.includes("data.mode === 'process_synchronization'"));assert(!tv.includes('production_resources.act'));
});
