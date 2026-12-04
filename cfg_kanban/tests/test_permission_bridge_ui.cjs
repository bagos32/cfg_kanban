/* Real Service Task bridge controls with offline DOM/RPC adapters. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_tasks/kanban_tasks.js'), 'utf8');
function extract(name) {
 const start = source.search(new RegExp(`\\t(?:async )?function ${name}\\(`));
 assert(start >= 0, name);
 const rest = source.slice(start + 1), next = rest.search(/\n\t(?:async )?function /);
 return source.slice(start, start + 1 + next);
}
function fixture(jobState = 'Queued') {
 const s = { calls: [], timers: new Map(), token: 'TOKEN', loads: 0, dialogs: [], alerts: [], state: {token: 'TOKEN'} };
 class Element {
  constructor() { this.children = {}; this.events = {}; }
  find(name) { return this.children[name] ||= new Element(); }
  prop(name, value) { this[name] = value; return this; }
  one(name, fn) { this.events[name] = fn; return this; }
  empty() { this.emptied = true; return this; }
  hide() { this.hidden = true; return this; }
  html(value) { this.content = value; return this; }
  addClass() { return this; }
 }
 class Dialog {
  constructor(options) { this.options = options; this.$wrapper = new Element(); this.primary = new Element(); this.fields = {}; s.dialogs.push(this); }
  show() { this.visible = true; }
  hide() { this.visible = false; this.$wrapper.events['hidden.bs.modal.cfg_bridge']?.(); }
  get_primary_btn() { return this.primary; }
  get_field(name) { return this.fields[name] ||= {$wrapper:new Element()}; }
 }
 const form = () => ({run:{name:'RUN',state:jobState === 'Completed' ? 'Submitted' : 'Posting'}, permission_bridge:{mode:'Mirrored ERP Roles',job:{name:'KBJ-1',state:jobState,message:'Controlled result'}},parent_fields:[],child_tables:[],source:{name:'CARD'}});
 s.form = form;
 const frappe = { ui:{Dialog}, utils:{escape_html:v=>String(v??''),get_random:()=> 'retry-token-12345'},
  get_route:()=>[s.route || 'kanban-tasks'], show_alert:a=>s.alerts.push(a),
  call:async args=> { s.calls.push(args); if(s.error)throw s.error; if(s.wait)return s.wait; return {message:args.method.endsWith('.post')?{ok:true,queued:true,bridge_job:{state:'Queued'},message:'Queued'}:form()}; } };
 const context = vm.createContext({frappe, __:v=>v, state:s.state, session_key:'SESSION',
  localStorage:{getItem:()=>s.token}, setTimeout:fn=>{const id=s.timers.size+1;s.timers.set(id,fn);return id;},clearTimeout:id=>s.timers.delete(id),
  load:async()=>s.loads++, action_field_read_only:field=>!!field.read_only,
  mount_action_parent_fields:()=>({values:()=>({}),refresh_visibility(){}}),mount_action_child_table:()=>({}),
  bind_action_target_link(){},bind_action_evidence(){},bind_action_recovery(){},action_summary_html:()=>'',action_parent_shell_html:()=>'',action_child_shell_html:()=>'',action_evidence_html:()=>''});
 vm.runInContext(['open_action_form','action_result_html','post_action_form','action_bridge_link_query','poll_bridge_action','update_action_result'].map(extract).join('\n'),context);
 s.api=context; s.dialog=()=>{const d=new Dialog({});d.show();d.__cfg_action_parent_manager={collect:()=>({summary:'Check'})};d.__cfg_action_child_managers=[];return d;};
 s.tick=async()=>{const [id,fn]=s.timers.entries().next().value;s.timers.delete(id);await fn();};
 s.setJob=value=>{jobState=value;}; return s;
}
const tests=[];function test(name,fn){tests.push([name,fn]);}
test('pending form has no duplicate posting button and automatically checks the same Run',async()=>{
 const s=fixture();await s.api.open_action_form('RUN');const d=s.dialogs[0];assert(!d.options.primary_action);assert.equal(s.timers.size,1);
 await s.tick();assert(s.calls.every(c=>c.method.endsWith('.get_operator_form')));assert(s.calls.every(c=>c.args.run_name==='RUN'));
});
test('one user confirmation enqueues once; polling never posts another document',async()=>{
 const s=fixture();const d=s.dialog();await s.api.post_action_form(d,{run:{name:'RUN'},child_tables:[]});
 assert(d.primary.disabled);await s.tick();assert.equal(s.calls.filter(c=>c.method.endsWith('.post')).length,1);
 s.api.poll_bridge_action(d,{run:{name:'RUN'}});assert.equal(s.timers.size,1);
});
test('completed result reloads and reopens the same immutable Run receipt',async()=>{
 const s=fixture();const d=s.dialog();s.api.poll_bridge_action(d,{run:{name:'RUN'}});s.setJob('Completed');await s.tick();
 assert.equal(s.loads,1);assert(!d.visible);assert.equal(s.dialogs.length,2);assert(s.dialogs[1].visible);assert(!s.dialogs[1].options.primary_action);
 assert(s.calls.every(c=>c.args.run_name==='RUN'));
});
test('permission failure retains operator login and clears mapped private form data',async()=>{
 const s=fixture();const d=s.dialog();s.api.poll_bridge_action(d,{run:{name:'RUN'}});s.error=new Error('Read denied');await s.tick();
 assert.equal(s.state.token,'TOKEN');assert.equal(s.token,'TOKEN');assert.equal(s.timers.size,0);
 assert(d.$wrapper.find('.cfg-action-parent-controls, .cfg-action-child-rows, .cfg-action-evidence-grid').emptied);
 assert(d.get_field('action_result').$wrapper.content.includes('Your login is retained'));
});
test('switching operator stops polling before another private read',async()=>{
 const s=fixture();const d=s.dialog();s.api.poll_bridge_action(d,{run:{name:'RUN'}});s.state.token='OTHER';await s.tick();assert.equal(s.calls.length,0);assert(!d.visible);
});
test('closing dialog or leaving Service Tasks stops polling',async()=>{
 const s=fixture();const d=s.dialog();s.api.poll_bridge_action(d,{run:{name:'RUN'}});d.hide();assert.equal(s.timers.size,0);
 const e=s.dialog();s.api.poll_bridge_action(e,{run:{name:'RUN'}});s.route='kanban-driver-route';await s.tick();assert.equal(s.calls.length,0);assert(!e.visible);
});
test('a late response after login changed cannot reopen or render the old result',async()=>{
 const s=fixture();const d=s.dialog();let reply;s.wait=new Promise(resolve=>{reply=resolve;});s.api.poll_bridge_action(d,{run:{name:'RUN'}});
 const pending=s.tick();s.state.token='OTHER';reply({message:s.form()});await pending;assert.equal(s.dialogs.length,1);assert(!d.visible);assert.equal(s.loads,0);assert.equal(s.timers.size,0);
});
test('Link lookup carries the Run and current session and is absent in native mode',()=>{
 const s=fixture();const field={fieldname:'warehouse',table_fieldname:'rows',fieldtype:'Link'};const query=s.api.action_bridge_link_query(field,s.form());
 assert(query().query.endsWith('.permission_bridge.search_link'));assert.equal(query().filters.operator_session_token,'TOKEN');assert.equal(query().filters.table_field,'rows');
 assert.equal(s.api.action_bridge_link_query(field,{run:{name:'RUN'}}),undefined);assert.equal(s.api.action_bridge_link_query({...field,read_only:1},s.form()),undefined);
});
test('pending bridge displays a pending result rather than an uncertain native posting warning',()=>{
 const s=fixture();const html=s.api.action_result_html(s.form());assert(html.includes('Controlled result'));assert(!html.includes('uncertain result'));assert(!html.includes('Open ERP Document'));
});
(async()=>{for(const [name,fn] of tests){await fn();console.log('ok '+name);}console.log(`${tests.length} bridge UI checks passed`);})().catch(error=>{console.error(error);process.exitCode=1;});
