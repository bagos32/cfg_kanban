'use strict';
const {test} = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../public/js/supervisor_dispatch_approvals.js'), 'utf8');
const tick = () => new Promise(resolve => setImmediate(resolve));
const deferred = () => { let resolve, reject; const promise = new Promise((yes, no) => {resolve = yes; reject = no;}); return {promise, resolve, reject}; };
const supervisor = () => ({employee: 'SUP', kanban_role: 'Supervisor', permissions: {override: true}});
const plan = () => ({name: 'DPL-1', state: 'Awaiting Approval', company: 'Company A', customer: 'Customer A',
 priority: 'High', office_delivery_trip: 'TRIP-1', can_approve: true, review_hash: 'HASH', lines: [{item_code: 'ITEM', requested_qty: 24, stock_uom: 'Nos'}]});

function harness({respond, session = 'TOKEN'} = {}) {
 const nodes = new Map(), events = new Map(), calls = [], dialogs = [], listeners = new Map(), data = new Map();
 if (session) data.set('cfg_kanban_operator_session', session);
 let active = true, busyCount = 0, idleCount = 0, count = -1;
 class Node {
  constructor(selector = '') { this.selector = selector; this.value = ''; this.content = ''; this.visible = true; this.props = {}; }
  find(selector) { return node(this.selector + ' ' + selector); }
  html(value) { if (value === undefined) return this.content; this.content = value; return this; }
  text(value) { if (value === undefined) return this.content; this.content = value; return this; }
  empty() { this.content = ''; return this; }
  show() { this.visible = true; return this; } hide() { this.visible = false; return this; }
  toggle(value) { this.visible = value; return this; }
  val(value) { if (value === undefined) return this.value; this.value = value;
   for (const part of this.selector.split(',')) { if (nodes.has(part)) nodes.get(part).value = value; } return this; }
  prop(name, value) { if (value === undefined) return this.props[name]; this.props[name] = value; return this; }
  on(name, selector, handler) { events.set(name + ' ' + selector, handler); return this; }
  one(name, handler) { this.closed = handler; return this; }
 }
 function node(selector) { if (!nodes.has(selector)) nodes.set(selector, new Node(selector)); return nodes.get(selector); }
 const host = node(''), storage = {getItem: key => data.get(key) || null, setItem: (key, value) => data.set(key, value)};
 const f = {utils: {escape_html: value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;')},
  ui: {Dialog: class {
   constructor(options) { this.options = options; this.$wrapper = node('dialog-' + dialogs.length); this.button = node('button-' + dialogs.length); dialogs.push(this); }
   show() { this.visible = true; } hide() { this.visible = false; this.$wrapper.closed?.(); } get_primary_btn() { return this.button; }
  }}, call: async request => {
   calls.push(request);
   if (respond) { const value = await respond(request); if (value !== undefined) return {message: value}; }
   if (request.method.endsWith('login_operator')) return {message: {operator: supervisor(), session_token: 'NEW'}};
   if (request.method.endsWith('list_dispatch_approvals')) return {message: {operator: {employee: 'SUP', employee_name: 'Sara'}, rows: [plan()], next_start: null}};
   if (request.method.endsWith('review_dispatch_approval')) return {message: plan()};
   if (request.method.endsWith('approve_dispatch_approval')) return {message: {...plan(), state: 'Approved'}};
   throw Error('Unexpected method');
  }};
 const sandbox = {module: {exports: {}}, window: {addEventListener: (name, fn) => listeners.set(name, fn)}, __: value => value, URL, URLSearchParams};
 vm.runInNewContext(source, sandbox);
 const panel = sandbox.module.exports.bind({frappe: f, host, storage, active: () => active, nonce: () => 'REQUEST-1',
  error: failure => failure.message || 'Server denied', onBusy: () => busyCount++, onIdle: () => idleCount++, onCount: value => count = value});
 return {panel, calls, nodes, dialogs, data, events, host, sandbox, node: selector => node(' ' + selector),
  hidePage() { active = false; panel.hide(); }, switched() { listeners.get('storage')({key: 'cfg_kanban_operator_session'}); },
  counts: () => ({busyCount, idleCount, count})};
}

test('loads Dispatch Approval with passive session checks and approved display fields', async () => {
 const h = harness(); await h.panel.refresh();
 assert.equal(h.calls[0].method, 'cfg_kanban.services.dispatch_approvals.list_dispatch_approvals');
 assert.equal(h.calls[0].args.interactive, 0); assert.equal(h.counts().count, 1);
 assert.match(h.node('.cfg-dispatch-rows').content, /Review \/ Approve Plan/);
 assert.match(h.node('.cfg-dispatch-identity').content, /Sara/); assert(!h.node('.cfg-dispatch-login').visible);
});
test('the same approval queue and review display native permission mode', async () => {
 const native = {...plan(), permission_mode: 'Native ERP User'};
 const h = harness({respond: request => {
  if (request.method.endsWith('list_dispatch_approvals')) return {operator: {employee: 'SUP', employee_name: 'Sara'}, rows: [native]};
  if (request.method.endsWith('review_dispatch_approval')) return native;
 }});
 await h.panel.refresh(); assert.match(h.node('.cfg-dispatch-rows').content, /Native ERP User/);
 await h.panel.open('DPL-1'); assert.match(h.dialogs[0].options.fields[0].options, /Native ERP User/);
 assert.equal(h.data.get('cfg_kanban_operator_session'), 'TOKEN');
});
test('without an operator login the panel asks for identity and performs no protected reads', async () => {
 const h = harness({session: null}); await h.panel.refresh();
 assert.equal(h.calls.length, 0); assert.match(h.node('.cfg-dispatch-notice').content, /Supervisor/);
});
test('the Signal Type, priority and search filters select the dispatch provider', async () => {
 const h = harness(); h.panel.setFilters({type: 'Dispatch Approval', priority: 'High', search: 'trip-1'}); await tick();
 assert.equal(h.calls[0].args.priority, 'High'); assert.equal(h.calls[0].args.search, 'trip-1');
 h.panel.setFilters({type: 'Production Replenishment', priority: 'All', search: ''});
 assert(!h.host.visible); assert.equal(h.counts().count, 0);
});
test('review shows quantities and stock UOM and pauses refresh until it closes', async () => {
 const h = harness(); await h.panel.open('DPL-1');
 assert(h.panel.busy()); assert.match(h.dialogs[0].options.fields[0].options, /24/);
 assert.match(h.dialogs[0].options.fields[0].options, /Nos/);
 const before = h.calls.length; await h.panel.refresh(); assert.equal(h.calls.length, before);
 h.dialogs[0].hide(); assert(!h.panel.busy()); assert(h.counts().idleCount > 0);
});
test('approval uses the reviewed hash and stable request token and refreshes the queue', async () => {
 const h = harness(); await h.panel.open('DPL-1'); await h.panel.approve();
 const request = h.calls.find(row => row.method.endsWith('approve_dispatch_approval'));
 assert.equal(request.args.review_hash, 'HASH'); assert.equal(request.args.event_token, 'REQUEST-1');
 assert(!h.dialogs[0].visible); assert.match(h.node('.cfg-dispatch-notice').content, /Plan approved/);
});
test('double tap cannot start a second in-flight approval', async () => {
 const d = deferred(), h = harness({respond: request => request.method.endsWith('approve_dispatch_approval') ? d.promise : undefined});
 await h.panel.open('DPL-1'); const first = h.panel.approve(); await h.panel.approve();
 assert.equal(h.calls.filter(row => row.method.endsWith('approve_dispatch_approval')).length, 1);
 d.resolve({...plan(), state: 'Approved'}); await first;
});
test('permission or stale-review errors remain visible in dialog and retain the login', async () => {
 const h = harness({respond: request => { if (request.method.endsWith('approve_dispatch_approval')) throw Error('Changed after review'); }});
 await h.panel.open('DPL-1'); await h.panel.approve();
 assert(h.dialogs[0].visible); assert.match(h.node('.cfg-dispatch-notice').content, /Changed after review/);
 assert.equal(h.dialogs[0].$wrapper.find('.cfg-dispatch-review-message').content, 'Changed after review');
 assert.equal(h.data.get('cfg_kanban_operator_session'), 'TOKEN'); assert(!h.dialogs[0].button.props.disabled);
});
test('unknown request outcome can retry with the same request identifier', async () => {
 let attempts = 0; const h = harness({respond: request => {
  if (request.method.endsWith('approve_dispatch_approval') && ++attempts === 1) throw Error('Network unavailable');
 }});
 await h.panel.open('DPL-1'); await h.panel.approve(); await h.panel.approve();
 assert.equal(h.calls.filter(row => row.method.endsWith('approve_dispatch_approval')).length, 2);
 assert(h.calls.filter(row => row.method.endsWith('approve_dispatch_approval')).every(row => row.args.event_token === 'REQUEST-1'));
});
test('operator switch removes the review and rejects a late response', async () => {
 const d = deferred(), h = harness({respond: request => request.method.endsWith('review_dispatch_approval') ? d.promise : undefined});
 const opening = h.panel.open('DPL-1'); h.data.set('cfg_kanban_operator_session', 'OTHER'); h.switched();
 d.resolve(plan()); await opening; assert.equal(h.dialogs.length, 0);
});
test('same-page operator switch is checked before sending approval', async () => {
 const h = harness(); await h.panel.open('DPL-1'); h.data.set('cfg_kanban_operator_session', 'OTHER'); await h.panel.approve();
 assert(!h.dialogs[0].visible); assert(!h.calls.some(row => row.method.endsWith('approve_dispatch_approval')));
 assert.match(h.node('.cfg-dispatch-notice').content, /Operator changed/);
});
test('navigation ignores late review results and clears the protected queue', async () => {
 const d = deferred(), h = harness({respond: request => request.method.endsWith('review_dispatch_approval') ? d.promise : undefined});
 const opening = h.panel.open('DPL-1'); h.hidePage(); d.resolve(plan()); await opening;
 assert.equal(h.dialogs.length, 0); assert.equal(h.counts().count, 0);
});
test('filter change while a queue request is pending ignores the older result', async () => {
 const d = deferred(); let listCalls = 0; const h = harness({respond: request => {
  if (request.method.endsWith('list_dispatch_approvals') && ++listCalls === 1) return d.promise;
 }});
 const first = h.panel.refresh(); h.panel.setFilters({type: 'Dispatch Approval', priority: 'High', search: 'new'}); await tick();
 d.resolve({operator: {employee: 'OLD'}, rows: [{...plan(), name: 'OLD'}]}); await first;
 assert(!h.node('.cfg-dispatch-rows').content.includes('OLD')); assert.match(h.node('.cfg-dispatch-identity').content, /Sara/);
});
test('Enter and scanner Tab identify Supervisor through the same login path', async () => {
 const h = harness({session: null}); h.node('.cfg-dispatch-credential').val('SUP-CREDENTIAL');
 let prevented = 0; h.events.get('keydown.cfg_dispatch .cfg-dispatch-credential,.cfg-dispatch-pin')({key: 'Tab', preventDefault() {prevented++;}, stopPropagation() {}}); await tick();
 assert.equal(prevented, 1); assert.equal(h.calls[0].args.token, 'SUP-CREDENTIAL');
 assert.equal(h.data.get('cfg_kanban_operator_session'), 'NEW');
});
test('credential URLs extract the operator token and typed PIN remains supported', async () => {
 const h = harness({session: null}); h.node('.cfg-dispatch-pin').val('1234');
 await h.panel.signIn('https://example.com/app/kanban-operator#operator=CREDENTIAL');
 assert.equal(h.calls[0].args.token, 'CREDENTIAL'); assert.equal(h.calls[0].args.pin, '1234');
});
test('denied refresh clears old rows and never logs out the shared operator', async () => {
 let deny = false; const h = harness({respond: request => { if (deny && request.method.endsWith('list_dispatch_approvals')) throw Error('Company permission revoked'); }});
 await h.panel.refresh(); deny = true; await h.panel.refresh();
 assert.equal(h.counts().count, 0); assert.equal(h.node('.cfg-dispatch-rows').content, '');
 assert.equal(h.data.get('cfg_kanban_operator_session'), 'TOKEN');
});
test('background polling does not repeat an identity or permission denial; explicit Refresh can recheck', async () => {
 const h = harness({respond: request => { if (request.method.endsWith('list_dispatch_approvals')) throw Error('Supervisor required'); }});
 await h.panel.refresh(); const attempts = h.calls.length; await h.panel.refresh();
 assert.equal(h.calls.length, attempts); await h.panel.refresh(true); assert.equal(h.calls.length, attempts + 1);
});
test('server-provided customer names are escaped in queue and review', async () => {
 const h = harness({respond: request => {
  if (request.method.endsWith('review_dispatch_approval')) return {...plan(), customer: '<script>bad</script>'};
 }});
 await h.panel.open('DPL-1'); assert(!h.dialogs[0].options.fields[0].options.includes('<script>'));
 assert.match(h.dialogs[0].options.fields[0].options, /&lt;script>/);
});

test('actual Supervisor Centre wiring filters Dispatch Approval and pauses its timer during review', async () => {
 const controls = new Map(), fields = new Map(), roots = [], filters = [];
 let dispatchOptions, dispatchBusy = false, timer = null, route = ['kanban-supervisor'];
 class Node {
  constructor(markup = '') { this.markup = markup; this.content = ''; this.visible = true; roots.push(this); }
  appendTo() { return this; } empty() { this.content = ''; return this; }
  append(value) { this.content += typeof value === 'string' ? value : value.markup; return this; }
  find() { return this; } on() { return this; } text(value) {this.content = value; return this;} html(value) { this.content = value; return this; }
  toggle(value) { this.visible = value; return this; }
 }
 const page = {main: {}, add_field(spec) { const field = {value: spec.default || '', get_value() {return this.value;}};
  controls.set(spec.fieldname, field); fields.set(spec.fieldname, spec); return field; }, set_primary_action() {}, add_inner_button() {}};
 const f = {pages: {'kanban-supervisor': {}}, ui: {make_app_page: () => page}, require: async () => {},
  get_route: () => route, router: {on() {}}, utils: {escape_html: value => String(value || '')},
  call: async () => ({message: {counts: {signals: 4}, signals: []}})};
 const context = {frappe: f, $: value => new Node(value), __: value => value, format_number: value => value,
  localStorage: {getItem: () => null}, navigator: {locks: {}}, crypto: {randomUUID: () => 'ID'},
  setTimeout: fn => {timer = fn; return 1;}, clearTimeout: () => {timer = null;},
  window: {cfg_supervisor_signal_client: require('../public/js/supervisor_signal_client.js'), cfg_supervisor_route_changes: {bind: () => ({busy: () => false, update() {}, show() {}, hide() {}})},
   cfg_supervisor_dispatch_approvals: {bind: opts => {dispatchOptions = opts; return {busy: () => dispatchBusy,
    refresh: async () => {}, show() {}, hide() {}, setFilters: value => filters.push(value)};}}}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_supervisor/kanban_supervisor.js'), 'utf8'), context);
 f.pages['kanban-supervisor'].on_page_load({}); await tick(); assert(timer);
 assert(fields.get('signal_type').options.includes('Dispatch Approval'));
 controls.get('signal_type').value = 'Dispatch Approval'; fields.get('signal_type').change();
 assert.equal(filters.at(-1).type, 'Dispatch Approval');
 const root = roots.find(row => String(row.markup).includes('cfg-supervisor-centre'));
 assert(!root.content.includes('Signal Approval Queue'));
 dispatchBusy = true; dispatchOptions.onBusy(); assert.equal(timer, null);
 dispatchOptions.onIdle(); assert.equal(timer, null);
 dispatchBusy = false; dispatchOptions.onIdle(); assert(timer);
 route = ['another']; f.pages['kanban-supervisor'].on_page_hide(); assert.equal(timer, null);
});
