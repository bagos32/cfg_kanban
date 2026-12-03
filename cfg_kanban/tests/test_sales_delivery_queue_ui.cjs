const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../public/js/sales_delivery_queue.js'),'utf8');
function setup(width=1920,height=1080){
 class Element{
  constructor(tag){this.tag=tag;this.children=[];this.attributes={};this.style={};this.className='';this.text='';}
  appendChild(el){this.children.push(el);return el;}
  setAttribute(key,value){this.attributes[key]=value;}
  set textContent(value){this.text=String(value);this.children=[];}
  get textContent(){return this.text+this.children.map(c=>c.textContent).join(' ');}
 }
 const window={innerWidth:width,innerHeight:height};
 vm.runInNewContext(source,{window,document:{createElement:tag=>new Element(tag)},console});
 const walk=el=>[el,...el.children.flatMap(walk)];
 return {render:window.CFGSalesDeliveryQueue.render,walk};
}
function data(){return {profile:{title:'Delivery Queue',page_rows:8,show_statistics:true},today:'2026-12-03',warnings:[],statistics:{'Due Today':12},group_by:'Delivery Date',
 columns:[{key:'sales_order',label:'Sales Order',kind:'text',weight:12},{key:'customer',label:'Customer',kind:'text',weight:18},{key:'item',label:'Item',kind:'text',weight:20},{key:'delivery_date',label:'Delivery Date',kind:'date',weight:12},{key:'ordered_qty',label:'Ordered',kind:'quantity',weight:8},{key:'outstanding_qty',label:'Outstanding',kind:'quantity',weight:10},{key:'supply',label:'Production / Dispatch Supply',kind:'supply',weight:16}],
 rows:Array.from({length:12},(_,i)=>({name:'LINE-'+i,sales_order:'SO-'+i,customer:'Customer '+i,item:'Rice <script>invalid</script>',delivery_date:'2026-12-03',date_source:'Item',due_band:'Due Today',order_status:'To Deliver',uom:'Carton',ordered_qty:10,outstanding_qty:8,supply_mode:i?'Stock Fulfilment':'Make to Order',in_making_qty:7,posted_qty:3,planned_production_qty:0,ready_qty:4,unallocated_qty:21,warehouse:'FG'}))};}
test('Desk and TV use the same columns and all order identities across pages',()=>{
 const e=setup(),d=data(),seen=new Set();
 const desk=e.render(d),tv=e.render(d,{network:true});
 assert.equal(e.walk(desk.element).filter(n=>n.tag==='th').length,d.columns.length);
 assert.equal(e.walk(tv.element).filter(n=>n.tag==='th').length,d.columns.length);
 for(let page=0;page<tv.pages;page++)for(const n of e.walk(e.render(d,{network:true,page}).element))if(n.attributes['data-line'])seen.add(n.attributes['data-line']);
 assert.equal(seen.size,12);
});
test('MTO in-making and allocated-ready stock are distinct, unallocated hint is small text',()=>{
 const e=setup(),view=e.render(data()).element,text=view.textContent;
 assert.match(text,/In production: 7 Carton/);assert.match(text,/Posted: 3 Carton/);
 assert.match(text,/Allocated ready: 4 Carton/);assert.match(text,/Shared unallocated \(conservative\): 21 Carton/);
 assert(e.walk(view).some(n=>n.tag==='small'&&n.className==='cfg-soq-supply-hint'));
 assert(!e.walk(view).some(n=>['button','input','a','script'].includes(n.tag)));
});
test('text is escaped by DOM text nodes and relative column widths are normalized',()=>{
 const e=setup(),d=data();d.columns=d.columns.slice(0,2);d.columns[0].weight=30;d.columns[1].weight=10;d.rows[0].customer='<img onerror=bad>';
 const view=e.render(d).element,cols=e.walk(view).filter(n=>n.tag==='col');
 assert.equal(cols[0].style.width,'75%');assert.equal(cols[1].style.width,'25%');
 assert(view.textContent.includes('<img onerror=bad>'));assert(!e.walk(view).some(n=>n.tag==='img'));
});
test('portrait and large text reduce page size and retain every line',()=>{
 const e=setup(1080,1920),d=data(),view=e.render(d,{network:true,scale:150});
 assert(view.pageSize<d.profile.page_rows);assert(view.pages>1);
 const seen=new Set();for(let page=0;page<view.pages;page++)for(const n of e.walk(e.render(d,{network:true,scale:150,page}).element))if(n.attributes['data-line'])seen.add(n.attributes['data-line']);
 assert.equal(seen.size,12);
});
test('unknown supply stays unknown and has a useful explanation',()=>{
 const e=setup(),d=data();d.rows=d.rows.slice(1,2);d.rows[0].ready_qty=null;d.rows[0].unallocated_qty=null;d.rows[0].supply_note='Batch check needed';
 const text=e.render(d).element.textContent;assert.match(text,/Allocated ready: Unknown/);assert.match(text,/Batch check needed/);
 assert(!text.includes('Allocated ready: 0'));
});
