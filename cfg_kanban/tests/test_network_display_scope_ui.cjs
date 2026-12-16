/* Actual TV controller and shared renderer with deterministic time/transport. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const base=path.join(__dirname,'..');
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.text='';this.attributes={};this.style={setProperty(){}};this.classList={toggle(){}};}
 appendChild(n){this.children.push(n);return n;}removeChild(n){this.children.splice(this.children.indexOf(n),1);}
 get firstChild(){return this.children[0];}set textContent(s){this.text=String(s);this.children=[];}
 get textContent(){return this.text+this.children.map(n=>n.textContent).join(' ');}
 setAttribute(k,v){this.attributes[k]=String(v);}
}
const walk=n=>[n,...n.children.flatMap(walk)];
function data(index=0,{pages=5,version='v1',root='COMBINED',source,stock=true}={}){
 const profile=source || (index?'SALES':'STOCK');
 return {state:'Active',render_receipt:'receipt-'+index,mode:stock?'stock_balance':'sales_order_delivery',stations:[],
  sequence:{name:root,title:'Company A + B',version,index,current_profile:profile,page_seconds:5,entries:[{profile:'STOCK'},{profile:'SALES'}]},
  updated_at:'2026-12-16 12:00',today:'2026-12-16',data_age_seconds:0,
  device:{name:'TV',location:'Office',display_scale:100,page_seconds:15,stale_seconds:60,reload_revision:0},
  profile:{title:profile,page_rows:1,refresh_seconds:30,stale_seconds:60},statistics:{},group_by:'None',warnings:[],
  columns:[{key:'item_code',label:'Item',kind:'text',weight:30},{key:'company_0',company:'A',label:'MFG',kind:'stock_quantity',weight:35},
   {key:'combined_on_hand',label:'Combined On Hand',kind:'stock_quantity',weight:35}],
  rows:Array.from({length:pages},(_,i)=>({name:profile+i,item_code:'Item '+i,company_0:100+i,combined_on_hand:200+i,due_band:'Upcoming'}))};
}
function fixture(){
 let now=0,id=0;const calls=[],timers=new Map(),frames=[],events={},main=new Element('main'),status=new Element('div'),footer=new Element('footer');
 const document={hidden:false,body:new Element('body'),documentElement:new Element('html'),createElement:t=>new Element(t),querySelector:()=>null,addEventListener:(k,v)=>events[k]=v};
 const window={CFG_DISPLAY_TEST:true,innerWidth:1920,innerHeight:1080,addEventListener:(k,v)=>events[k]=v,requestAnimationFrame:fn=>frames.push(fn)};
 const ctx={window,document,Intl,console,Math,setTimeout:(fn,ms)=>{timers.set(++id,{fn,ms});return id;},clearTimeout:k=>timers.delete(k),setInterval:()=>++id,clearInterval(){}};
 for(const file of ['sales_delivery_queue.js','network_display.js'])vm.runInNewContext(fs.readFileSync(path.join(base,'public/js',file),'utf8'),ctx);
 const app=new window.CFGNetworkDisplay.Display({main,status,footer,now:()=>now,request:(method,callback,payload)=>{calls.push({method,callback,payload});}});
 return {app,main,status,footer,calls,timers,window,document,events,frames,
  advance:ms=>{now+=ms;app.tick();},now:ms=>{now=ms;},flush:()=>{while(frames.length)frames.shift()();},
  reply:(d,error=null)=>{const call=calls.findLast(c=>!c.done&&c.method==='display_data');assert(call);call.done=true;call.callback(error,d);}};
}

test('all five source pages finish before the next source, all two pages finish before wrapping',()=>{
 const f=fixture();f.app.receive(null,data());
 assert.equal(f.app.pages,5);const seen=[];
 for(let i=0;i<5;i++){seen.push(f.app.page);f.advance(5000);if(i<4)assert.equal(f.calls.length,0);}
 assert.deepEqual(seen,[0,1,2,3,4]);assert.equal(f.calls.length,1);
 assert.equal(f.calls[0].payload.sequence_position,1);assert.equal(f.calls[0].payload.sequence_version,'v1');
 assert.equal(f.app.data,null);assert(!f.main.textContent.includes('Item'));
 f.reply(data(1,{pages:2}));assert.equal(f.app.page,0);
 f.advance(5000);assert.equal(f.app.page,1);assert.equal(f.calls.length,1);
 f.advance(5000);assert.equal(f.calls.at(-1).payload.sequence_position,0);
 f.reply(data());assert.equal(f.app.page,0);assert.equal(f.app.data.sequence.index,0);
});

test('ordinary source refresh preserves current page and elapsed dwell',()=>{
 const f=fixture();f.app.receive(null,data());f.advance(5000);assert.equal(f.app.page,1);
 const turned=f.app.turned;f.now(7000);f.app.receive(null,data());assert.equal(f.app.page,1);assert.equal(f.app.turned,turned);
 f.advance(3000);assert.equal(f.app.page,2);
});

test('sequence duration overrides display default and consecutive identical sources get separate full runs',()=>{
 const f=fixture(),d=data(0,{pages:1,source:'STOCK'});d.sequence.entries[1].profile='STOCK';
 f.app.receive(null,d);f.advance(4999);assert.equal(f.calls.length,0);f.advance(1);assert.equal(f.calls[0].payload.sequence_position,1);
 const next=data(1,{pages:1,source:'STOCK'});next.sequence.entries[1].profile='STOCK';f.reply(next);
 assert.equal(f.app.page,0);f.advance(4999);assert.equal(f.calls.length,1);f.advance(1);assert.equal(f.calls.length,2);
});

test('single-entry sequences repeat every complete page run',()=>{
 const f=fixture(),d=data(0,{pages:2});d.sequence.entries=[{profile:'STOCK'}];f.app.receive(null,d);
 f.advance(5000);f.advance(5000);assert.equal(f.calls[0].payload.sequence_position,0);
 f.reply(d);assert.equal(f.app.page,0);f.advance(4999);assert.equal(f.app.page,0);
});

test('server config revision or source/root replacement resets to page one',()=>{
 const f=fixture();f.app.receive(null,data());f.advance(5000);assert.equal(f.app.page,1);
 f.app.receive(null,data(0,{version:'v2'}));assert.equal(f.app.page,0);
 f.advance(5000);f.app.receive(null,data(0,{version:'v2',root:'OTHER'}));assert.equal(f.app.page,0);
});

test('a failed source transition clears old quantities and retries the same saved index',()=>{
 const f=fixture();f.app.receive(null,data(0,{pages:1}));f.advance(5000);
 f.reply(null,{network:true});assert.equal(f.app.data,null);assert.equal(f.app.sequencePosition,1);
 assert(!f.main.textContent.includes('200'));f.app.poll();assert.equal(f.calls.at(-1).payload.sequence_position,1);
 f.reply(data(1,{pages:2}));assert.equal(f.app.data.sequence.index,1);assert.equal(f.app.page,0);
});

test('transient Stock/sequence failures clear displayed data immediately',()=>{
 for(const sequence of [true,false]){
  const f=fixture(),d=data();if(!sequence)delete d.sequence;
  f.app.receive(null,d);assert(f.main.textContent.includes('200'));f.app.receive({network:true});
  assert.equal(f.app.data,null);assert(!f.main.textContent.includes('200'));assert(!f.status.textContent.includes('Live'));
 }
});

test('transport time and server age count against source freshness; stale numbers never render',()=>{
 const f=fixture(),d=data();d.data_age_seconds=59;f.app.receive(null,d,2);
 assert.equal(f.app.data,null);assert(!f.main.textContent.includes('200'));
 const fresh=data();f.app.receive(null,fresh,1);f.advance(59000);assert.equal(f.app.data,null);
});

test('denied authorization and CSRF clear all profiles with no automatic re-pair',()=>{
 for(const error of [{denied:true},{csrf:true}]){
  const f=fixture();f.app.receive(null,data());f.app.receive(error);
  assert.equal(f.app.data,null);assert(!f.main.textContent.includes('Item'));
  assert(!f.calls.some(c=>c.method==='begin_pairing'));
 }
});

test('Stock TV uses shared renderer, literal company names and quantities, no drill/write controls',()=>{
 const f=fixture(),d=data();d.rows[0].item_code='<img src=x onerror=alert(1)>';d.columns[1].label='A <script>bad</script>';
 delete d.sequence;f.app.receive(null,d);const nodes=walk(f.main);
 assert(f.main.textContent.includes('<img'));assert(f.main.textContent.includes('A <script>'));
 assert(!nodes.some(n=>['button','a','input','select','textarea','form','script','img'].includes(n.tag)));
 assert(f.main.textContent.includes('200'));assert.equal(f.app.sequenceVersion,null);
});

test('sequence footer distinguishes source position from current page count',()=>{
 const f=fixture();f.app.receive(null,data(1,{pages:2}));
 assert(f.footer.textContent.includes('Company A + B · Profile 2/2 · Page 1/2'));
 f.advance(5000);assert(f.footer.textContent.includes('Page 2/2'));
});

test('sequence end waits for a running poll and cannot create overlapping transitions',()=>{
 const f=fixture();f.app.receive(null,data(0,{pages:1}));f.app.poll();f.advance(5000);
 assert.equal(f.calls.length,1);assert.equal(f.calls[0].payload.sequence_position,0);
 f.reply(data(0,{pages:1}));f.advance(1000);assert.equal(f.calls.length,2);assert.equal(f.calls[1].payload.sequence_position,1);
});

test('late older requests cannot replace the selected sequence source',()=>{
 const f=fixture();f.app.receive(null,data(0,{pages:1}));f.app.poll();const old=f.calls[0];
 ++f.app.epoch;f.app.busy=false;f.advance(5000);f.reply(data(1,{pages:2}));
 old.callback(null,data());assert.equal(f.app.data.sequence.index,1);
});

test('scope-changed receipt reports clear the screen and request a fresh snapshot',()=>{
 const f=fixture();f.app.receive(null,data());f.flush();const report=f.calls.find(c=>c.method==='report_display');assert(report);
 report.callback(null,{state:'Active',acknowledged:false,refresh_required:true});
 assert.equal(f.app.data,null);assert(!f.main.textContent.includes('200'));assert.equal(f.calls.at(-1).method,'display_data');
});

test('a receipt is sent only after rendering and belongs to the displayed source',()=>{
 const f=fixture();f.app.receive(null,data());assert.equal(f.calls.length,0);f.flush();
 assert.equal(f.calls[0].method,'report_display');assert.equal(f.calls[0].payload.render_receipt,'receipt-0');
 f.calls[0].callback(null,{state:'Active',acknowledged:true});const next=data();next.render_receipt='receipt-new';f.app.receive(null,next);f.flush();f.app.poll();assert.equal(f.calls.at(-1).payload.render_receipt,'receipt-new');
});

test('hide clears quantities, late callbacks are ignored and return fetches saved sequence cursor',()=>{
 const f=fixture();f.app.start();f.reply(data(1,{pages:2}));f.document.hidden=true;f.events.visibilitychange();
 assert.equal(f.app.data,null);assert(!f.main.textContent.includes('200'));
 f.document.hidden=false;f.events.visibilitychange();assert.equal(f.calls.at(-1).payload.sequence_position,1);
});

test('ordinary production display still cycles its existing station pages',()=>{
 const f=fixture(),d=data();delete d.sequence;delete d.mode;d.profile={title:'Production',columns:1,show_statistics:0};
 d.device.page_seconds=5;d.stations=Array.from({length:2},(_,i)=>({workstation:'Station '+i,total_queued:0,rows:[]}));
 f.app.receive(null,d);assert.equal(f.app.pages,2);f.advance(5000);assert.equal(f.app.page,1);f.advance(5000);assert.equal(f.app.page,0);assert.equal(f.calls.length,0);
});
