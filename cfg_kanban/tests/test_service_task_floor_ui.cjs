const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const fixture=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/service_task_floor.json'),'utf8'));
function ui(width=1920,height=1080){
 class Node{constructor(tag){this.tag=tag;this.children=[];this.style={};this.attributes={};this.className='';this.text='';}appendChild(n){this.children.push(n);return n;}setAttribute(k,v){this.attributes[k]=v;}set textContent(v){this.text=String(v);this.children=[];}get textContent(){return this.text+this.children.map(n=>n.textContent).join(' ');}}
 const window={innerWidth:width,innerHeight:height};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../public/js/sales_delivery_queue.js'),'utf8'),{window,document:{createElement:tag=>new Node(tag)}});
 const walk=node=>[node,...node.children.flatMap(walk)];assert.equal(window.CFGDashboardList,window.CFGSalesDeliveryQueue);
 return {render:window.CFGDashboardList.render,walk};
}
test('Service Task Floor uses the same list engine for Desk and TV with prominent assignments',()=>{
 const u=ui();for(const options of [{},{network:true}]){const v=u.render(fixture,options),nodes=u.walk(v.element),text=v.element.textContent;
 assert(nodes.some(n=>n.tag==='th'&&n.text==='Assigned Operator'));assert(nodes.some(n=>n.tag==='th'&&n.text==='Assigned Supervisor'));
 assert(text.includes('Not Configured'));assert(text.includes('Deadline indicators overlap lifecycle totals'));
 assert(!nodes.some(n=>['button','input','a','img','audio','video','script'].includes(n.tag)));
 }
});
test('every independent Task remains reachable across TV pages, scale and orientation',()=>{
 for(const [w,h,scale]of [[1920,1080,100],[3840,2160,130],[1080,1920,150]]){
 const u=ui(w,h),view=u.render(fixture,{network:true,scale}),seen=new Set();
 for(let page=0;page<view.pages;page++)for(const node of u.walk(u.render(fixture,{network:true,scale,page}).element))if(node.attributes['data-line'])seen.add(node.attributes['data-line']);
 assert.equal(seen.size,fixture.rows.length);
 }
});
test('group headings preserve identity and show lifecycle and overlapping follow-up counts',()=>{
 const u=ui(),view=u.render(fixture),text=view.element.textContent;
 assert(u.walk(view.element).some(n=>n.className==='cfg-service-group'));
 assert(text.includes('In Progress'));assert(text.includes('Verification'));assert(text.includes('Overdue'));assert(text.includes('Follow-up'));
 const states=new Set(fixture.rows.map(r=>r.status)),allText=Array.from({length:view.pages},(_,page)=>u.render(fixture,{page}).element.textContent).join(' ');
 for(const state of states)assert(allText.includes(state));
});
test('column formatting, alignment and zero report counts are effective without HTML execution',()=>{
 const d=structuredClone(fixture);d.rows=d.rows.slice(0,1);d.rows[0].task_name='<img src=bad onerror=bad>';d.rows[0].progress_count=0;
 d.columns.find(c=>c.key==='task_name').alignment='right';d.columns.find(c=>c.key==='progress_count').display_format='One Decimal';
 d.columns.find(c=>c.key==='due_on').display_format='Date Only';
 const u=ui(),view=u.render(d),nodes=u.walk(view.element);
 assert(view.element.textContent.includes('<img src=bad onerror=bad>'));assert(!nodes.some(n=>n.tag==='img'));
 assert(nodes.some(n=>n.tag==='td'&&n.style.textAlign==='right'));assert(view.element.textContent.includes('0.0'));
});
test('profile/schema exposes only approved view fields and network routing stays read-only',()=>{
 const base=path.join(__dirname,'../cfg_kanban/doctype/'),p=JSON.parse(fs.readFileSync(base+'cfg_kanban_dashboard_profile/cfg_kanban_dashboard_profile.json'));
 assert(p.fields.find(f=>f.fieldname==='view_type').options.includes('Service Task Floor'));
 assert(p.fields.some(f=>f.fieldname==='service_columns'&&f.options==='CFG Kanban Dashboard Column'));
 for(const name of ['service_assigned_operator','service_assigned_supervisor','service_include_overdue','service_completed_retention','service_layout','service_highlight'])assert(p.fields.some(f=>f.fieldname===name));
 const task=JSON.parse(fs.readFileSync(base+'cfg_kanban_task/cfg_kanban_task.json'));const supervisor=task.fields.find(f=>f.fieldname==='assigned_supervisor');assert.equal(supervisor.options,'Employee');assert.equal(supervisor.read_only,1);
 const network=fs.readFileSync(path.join(__dirname,'../public/js/network_display.js'),'utf8');assert(network.includes("data.mode === 'service_task_floor'"));assert(!network.includes('cfg_kanban.api.task.complete'));
});
