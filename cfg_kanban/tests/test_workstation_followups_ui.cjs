/* Actual Floor card and TV renderer; no operational APIs are available. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const base=path.resolve(__dirname,'..');
const source=fs.readFileSync(path.join(base,'cfg_kanban/page/kanban_floor/kanban_floor.js'),'utf8');
const fragment=source.slice(source.indexOf('\tfunction output_followup_card('),source.indexOf('\tfunction execution_card('));
const escaped=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const card=new Function('frappe','__',fragment+'\nreturn output_followup_card;')({utils:{escape_html:escaped}},value=>value);
const row={name:'bundle:WO',kind:'followup',status:'Waiting to bundle / tag',qty:75,stock_uom:'Nos',item_code:'WR1,5KG',item_name:'Washed output',next_action:'Scan Workstation Queue Card → Bundle / Tag Finished Output',company:'A',reference:'WO',work_order:'WO',tone:'warning',reported_qty:100,received_qty:0,pending_declared_qty:25};
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.text='';this.style={setProperty(){}};this.classList={add(){},toggle(){},remove(){}};}
 appendChild(child){this.children.push(child);return child;}removeChild(child){this.children.splice(this.children.indexOf(child),1);}
 get firstChild(){return this.children[0];}set textContent(value){this.text=String(value);this.children=[];}get textContent(){return this.text+this.children.map(r=>r.textContent).join(' ');}
}
function tv(){
 const main=new Element('main'),status=new Element('status'),footer=new Element('footer');
 const document={createElement:tag=>new Element(tag),body:new Element('body'),documentElement:new Element('html'),querySelector:()=>null,getElementById:()=>null,readyState:'complete'};
 const window={CFG_DISPLAY_TEST:true,innerWidth:1920,innerHeight:1080,performance:{now:()=>0},addEventListener(){}};
 vm.runInNewContext(fs.readFileSync(path.join(base,'public/js/network_display.js'),'utf8'),{window,document,setTimeout,clearTimeout,setInterval,clearInterval,console,performance:window.performance});
 const app=new window.CFGNetworkDisplay.Display({main,status,footer,now:()=>0,request(){throw Error('Read-only rendering cannot request an action');}});
 app.data={device:{name:'TV',location:'WASHING',display_scale:100},profile:{title:'Washing',columns:1,show_statistics:false,show_alerts:true},updated_at:'NOW',stations:[{workstation:'WASHING',total_queued:0,total_followups:1,rows:[row]}],statistics:{}};
 return {app,main,footer,api:window.CFGNetworkDisplay};
}
test('Floor shows washing quantity and original receipt facts without dispatch controls',()=>{
 const html=card(row);assert.match(html,/75 Nos/);assert.match(html,/Final operation good.*100/);assert.match(html,/ERP received.*0/);assert.match(html,/Declared pending ERP.*25/);
 assert.match(html,/Bundle \/ Tag Finished Output/);assert.doesNotMatch(html,/draggable|cfg-move|cfg-pause|data-queue-entry|<button/);
});
test('missing quantity is unavailable rather than a fabricated zero; references are escaped',()=>{
 const html=card({...row,qty:null,item_code:'<img src=x>',reference:'<script>bad</script>',next_action:'<iframe>'});
 assert.match(html,/Unavailable/);assert.doesNotMatch(html,/<img|<script|<iframe/);assert.match(html,/&lt;script&gt;/);
});
test('TV uses the same next action and quantity, without a second Good/Target progress bar',()=>{
 const h=tv();h.app.render();assert.match(h.main.textContent,/75 Nos/);assert.match(h.main.textContent,/Bundle \/ Tag/);assert.match(h.main.textContent,/Final good 100.*ERP received 0.*Pending declared 25/);
 assert.doesNotMatch(h.main.textContent,/Good 0 \/ Target 0/);
});
test('TV paginates every follow-up independently of dispatch queue depth',()=>{
 const h=tv();h.app.data.stations[0].rows=Array.from({length:45},(_,i)=>({...row,name:'followup-'+i}));
 const landscape=h.api.chunks(h.app.data,1920,1080),portrait=h.api.chunks(h.app.data,1080,1920);
 for(const view of [landscape,portrait]){const panels=view.pages.flat();assert.equal(panels.flatMap(r=>r.rows).length,45);assert.ok(panels.every(r=>r.rows.length<=2));}
});
test('Floor puts follow-up work outside execution dispatch and clears failed/stale reads',()=>{
 assert.match(source,/station\.followups\.forEach\(row => \$body\.append\(output_followup_card\(row\)\)\)/);
 assert.ok(source.indexOf('Output next actions')<source.indexOf('Upcoming Queue'));
 const refresh=source.slice(source.indexOf('async function load_dashboard()'),source.indexOf('function apply_snapshot('));
 assert.match(refresh,/dashboard_error\(\);return;/);assert.match(refresh,/state\.staleTimer=setTimeout\(check_sync_age/);
});
