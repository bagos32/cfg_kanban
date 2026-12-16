/* Actual label configurator; mocked data service never generates business records. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const text=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
const source=text.slice(text.indexOf('\tasync function configure_scanner_command_sheet('),text.indexOf('\tasync function print_scanner_command_sheet('));
function env(saved){
 const h={calls:[],prints:[],messages:[],saved:saved||{},pending:[],delay:false};
 const editor={rows:[],handlers:{},html(content){this.content=content;this.rows=[...content.matchAll(/data-index="(\d+)"[\s\S]*?<input class="cfg-command-select" type="checkbox" ([^>]*)>[\s\S]*?<input class="form-control cfg-command-custom-label" maxlength="100" value="([^"]*)"/g)].map(m=>({index:Number(m[1]),checked:m[2].includes('checked'),custom:m[3]}));return this;},find(selector){
  if(selector==='.cfg-command-print-row')return {each(fn){editor.rows.forEach(r=>fn.call(r));}};
  return {on(name,fn){editor.handlers[selector]=fn;},prop(key,value){editor.rows.forEach(r=>r.checked=value);}};
 }};
 const $=value=>typeof value==='object'?{data:()=>value.index,find:selector=>({prop:()=>value.checked,val:()=>value.custom})}:{text(){return this;},on(){return this;}};
 const storage={getItem:()=>JSON.stringify(h.saved),removeItem(){h.saved={};},setItem:(k,v)=>{h.saved=JSON.parse(v);}};
 const frappe={utils:{escape_html:x=>String(x)},msgprint:s=>h.messages.push(s),
 ui:{Dialog:class{constructor(options){this.options=options;this.values=Object.fromEntries(options.fields.filter(f=>f.fieldname).map(f=>[f.fieldname,f.default]));this.$wrapper={is:()=>true};h.dialog=this;}
 get_value(k){return this.values[k];}show(){}get_primary_btn(){return {before(){}};}get_field(k){return {$wrapper:editor,$input:{on:(event,fn)=>{h[k+'Change']=fn;}}};}}},
 call:async request=>{h.calls.push(structuredClone(request));if(h.delay)await new Promise(resolve=>h.pending.push(resolve));return {message:(request.args.number_steps||[]).flatMap(n=>[{payload:n,label:'Number '+n,category:'Plain Numbers'},{payload:'+'+n,label:'Add +'+n,category:'Add Numbers'}])};}};
 h.open=new Function('frappe','localStorage','__','$','command_print_key','print_scanner_command_sheet',source+'\nreturn configure_scanner_command_sheet;')(
 frappe,storage,x=>x,$,'saved',(quantity,selected,custom,all,numbers)=>h.prints.push({quantity,selected,custom,all,numbers}));
 h.choose=(payload)=>{const catalog=h.calls.at(-1).args.number_steps.flatMap(n=>[n,'+'+n]);const row=editor.rows.find(r=>catalog[r.index]===payload);assert(row,'Missing '+payload);row.checked=true;};
 h.editor=editor;return h;
}
test('number values are separate from material quantities and selected raw payloads reach print',async()=>{
 const h=env();await h.open();h.dialog.values.number_steps='100, 5';await h.number_stepsChange();h.choose('100');h.choose('+5');
 await h.dialog.options.primary_action();assert.deepEqual(h.prints[0].numbers,['100','5']);assert.deepEqual(h.prints[0].selected,['100','+5']);
 assert.deepEqual(h.prints[0].quantity,['1','5','10','50','100']);assert.equal(h.prints[0].all,false);assert.equal(h.saved.number_steps,'100, 5');
});
test('saved numeric lists and custom label selection survive reopening',async()=>{
 const h=env({number_steps:'0.5, 100',quantity_steps:'2, 4',selected:['+100'],custom_labels:{'+100':'Add a hundred'}});await h.open();
 assert.deepEqual(h.calls[0].args.number_steps,['0.5','100']);assert.deepEqual(h.calls[0].args.quantity_steps,['2','4']);
 await h.dialog.options.primary_action();assert.deepEqual(h.prints[0].selected,['+100']);assert.equal(h.prints[0].custom['+100'],'Add a hundred');
});
test('an older delayed catalogue cannot overwrite the latest numeric choices',async()=>{
 const h=env();await h.open();h.delay=true;h.dialog.values.number_steps='7';const first=h.number_stepsChange();
 h.dialog.values.number_steps='9';const second=h.number_stepsChange();assert.equal(h.pending.length,2);
 h.pending[1]();await second;assert(h.editor.content.includes('Number 9'));h.pending[0]();await first;assert(h.editor.content.includes('Number 9'));assert(!h.editor.content.includes('Number 7'));
 h.delay=false;h.choose('9');await h.dialog.options.primary_action();assert.deepEqual(h.prints[0].numbers,['9']);
});
test('blank numbers remove their labels without changing existing material quantity values',async()=>{
 const h=env();await h.open();h.dialog.values.number_steps='';await h.number_stepsChange();await h.dialog.options.primary_action();
 assert.equal(h.prints.length,0);assert(h.messages.some(m=>m.includes('Select at least one')));assert.deepEqual(h.calls.at(-1).args.number_steps,[]);
});
