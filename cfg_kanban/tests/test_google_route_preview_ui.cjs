const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const vm = require('node:vm');
const ui = require('../public/js/google_route_preview.js');
const flush = () => new Promise(resolve => setImmediate(resolve));
function harness(t) {
  const old = Object.fromEntries(['frappe', '__', 'document', 'crypto', 'setTimeout', 'clearTimeout', 'addEventListener', 'removeEventListener'].map(key => [key, Object.getOwnPropertyDescriptor(global, key)]));
  const calls = [], events = new Map(), timers = new Map(), windowEvents = new Map(), routeEvents = new Set(), routes = [];
  const document = new EventTarget(); document.hidden = false;
  const data = { trip: 'TRIP1', company: 'A', source_modified: '2026-11-30 08:00:00', source_revision: 1,
    input_key: 'INPUT', ready: true, errors: [], warnings: [], history: [], attempts_used: 0, attempts_limit: 3,
    shipment_count: 2, planning_timezone: 'Asia/Kuala_Lumpur', terms_url: 'https://example.test/terms', privacy_url: 'https://example.test/privacy',
    original: [{ stop_key: 'A', site_name: 'Customer A' }, { stop_key: 'B', site_name: 'Customer B' }] };
  const wrapper = { value: '', html(value) { this.value = value; return this; }, empty() { this.value = ''; return this; }, off() { return this; }, on() { return this; } };
  let route = ['kanban-google-preview', 'TRIP1'], sequence = 0, api, loseReply = false, paid = 0;
  const normal = async request => {
    calls.push(request);
    if (request.method.endsWith('get_preview_panel')) return { message: structuredClone(data) };
    if (request.method.endsWith('request_preview')) {
      let row = data.history.find(row => row.request_token === request.args.request_token);
      if (!row) { paid++; row = { name: 'GPR' + paid, status: 'Queued', requested_by: 'office@example.com', request_token: request.args.request_token }; data.history.unshift(row); data.attempts_used++; }
      if (loseReply) throw new Error('Lost reply');
      return { message: structuredClone(row) };
    }
    if (request.method.endsWith('mark_interrupted')) { data.history[0].status = 'Interrupted'; return { message: data.history[0] }; }
    throw new Error('Unexpected endpoint');
  };
  global.__ = value => value; global.document = document;
  Object.defineProperty(global, 'crypto', { configurable: true, value: { randomUUID: () => '00000000-0000-4000-8000-' + String(++sequence).padStart(12, '0') } });
  global.setTimeout = (fn, ms) => { const id = {}; timers.set(id, { fn, ms }); return id; };
  global.clearTimeout = id => timers.delete(id);
  global.addEventListener = (name, fn) => windowEvents.set(name, fn);
  global.removeEventListener = name => windowEvents.delete(name);
  global.frappe = { session: { user: 'office@example.com' }, call: normal, get_route: () => route,
    confirm: (_message, yes) => yes(), set_route: (...args) => routes.push(args),
    realtime: { socket: { connected: true }, on: (name, fn) => events.set(name, fn), off: name => events.delete(name) },
    router: { on: (_name, fn) => routeEvents.add(fn), off: (_name, fn) => routeEvents.delete(fn) } };
  t.after(() => { api?.destroy(); for (const [key, value] of Object.entries(old)) { if (value) Object.defineProperty(global, key, value); else delete global[key]; } });
  const content = () => ({ preview_name: data.history[0]?.name, request_token: data.history[0]?.request_token,
    trip: 'TRIP1', company: 'A', requested_by: 'office@example.com', source_modified: data.source_modified,
    input_key: data.input_key, planning_timezone: data.planning_timezone, live_trip_acceptance: false,
    proposed: [{ stop_key: 'B', start_time: '2026-11-30T09:00:00+08:00' }, { stop_key: 'A', start_time: '2026-11-30T10:00:00+08:00' }], end_time: '2026-11-30T11:00:00+08:00' });
  return { data, calls, wrapper, timers, document, events, routes, windowEvents,
    mount() { api = ui.mount(wrapper, 'TRIP1'); return api; }, content, normal,
    async complete() { data.history[0].status = 'Preview Sent'; await api.receive(content()); },
    lose(value) { loseReply = value; }, paid: () => paid,
    leave() { route = ['Form', 'CFG Kanban Delivery Trip', 'TRIP1']; for (const fn of [...routeEvents]) fn(); } };
}
test('Google preview opens a separate map-free comparison and never offers apply', async t => {
  const h = harness(t); h.mount(); await flush();
  assert.match(h.wrapper.value, /Google preview only/); assert.match(h.wrapper.value, /Saved office order/);
  assert.doesNotMatch(h.wrapper.value, /iframe|leaflet|Apply|Accept Proposal/);
  assert.equal(h.calls.length, 1); assert.equal(h.paid(), 0);
});

test('incomplete setup shows its configured cap, named settings shortcut and no empty notice separator', async t => {
  const h=harness(t);h.data.ready=false;h.data.settings='RPS-00001';h.data.terms_url=null;h.data.privacy_url=null;
  h.data.errors=['Company Planner Settings: enter Public Application Terms URL'];
  const api=h.mount();await flush();
  assert.match(h.wrapper.value,/Requests used: 0 \/ 3/);assert.match(h.wrapper.value,/Public Application Terms URL/);
  assert.doesNotMatch(h.wrapper.value,/<p> · <\/p>/);assert.match(h.wrapper.value,/data-google-preview="request" disabled/);
  await api.act('settings');assert.deepEqual(h.routes[0],['Form','CFG Kanban Route Planner Settings','RPS-00001']);
  assert.equal(h.paid(),0);assert.equal(h.events.size,0);
});

test('absent or invalid limits show Not configured instead of zero quota', () => {
  for (const limit of [undefined,null,0,-1,'3']) {
    const html=ui.render({original:[],history:[],attempts_used:0,attempts_limit:limit},null,false,'',false);
    assert.match(html,/Requests used: 0 \/ Not configured/);assert.doesNotMatch(html,/Requests used: 0 \/ 0/);
  }
});
test('one explicit confirmation queues a nonce and realtime returns the original/proposed comparison', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request');
  assert.equal(h.paid(), 1); assert.equal(h.calls.find(c => c.method.endsWith('request_preview')).args.expected_modified, h.data.source_modified);
  await h.complete();
  assert.match(h.wrapper.value, /Google Maps/); assert.match(h.wrapper.value, /30 Nov 2026/);
  assert.match(h.wrapper.value, /Customer A[\s\S]*Customer B/); assert.match(h.wrapper.value, /No live traffic/);
  assert.ok(h.timers.size); assert.equal(h.paid(), 1);
});
test('the secure nonce survives an ambiguous response and original-request retry cannot pay twice', async t => {
  const h = harness(t), api = h.mount(); await flush(); h.lose(true);
  const normal = frappe.call; let loseMetadata = false;
  frappe.call = args => { if (loseMetadata && args.method.endsWith('get_preview_panel')) throw new Error('Offline metadata'); if (args.method.endsWith('request_preview')) loseMetadata = true; return normal(args); };
  await api.act('request'); assert.match(h.wrapper.value, /Retry Original Request/); assert.equal(h.paid(), 1);
  loseMetadata = false; h.lose(false); await api.act('retry');
  const requests = h.calls.filter(c => c.method.endsWith('request_preview'));
  assert.equal(requests.length, 2); assert.equal(requests[0].args.request_token, requests[1].args.request_token); assert.equal(h.paid(), 1);
});
test('refresh and reopening metadata do not regenerate or retrieve a sent result', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request'); await h.complete();
  await api.act('refresh'); assert.doesNotMatch(h.wrapper.value, /Google Maps/); assert.match(h.wrapper.value, /Preview Sent/);
  assert.equal(h.paid(), 1);
});
test('wrong user, company, Trip and nonce results are ignored', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request'); h.data.history[0].status = 'Preview Sent';
  for (const [key, value] of [['requested_by', 'other'], ['company', 'B'], ['trip', 'OTHER'], ['request_token', 'FOREIGN']]) {
    await api.receive({ ...h.content(), [key]: value }); assert.doesNotMatch(h.wrapper.value, /Google Maps/);
  }
});
test('stale inputs or a missed/duplicated mandatory visit cannot display a result', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request'); h.data.history[0].status = 'Preview Sent';
  const content = h.content(); content.proposed[1].stop_key = 'B'; await api.receive(content);
  assert.doesNotMatch(h.wrapper.value, /Google Maps/);
  await api.receive({ ...h.content(), input_key: 'OLD' }); assert.doesNotMatch(h.wrapper.value, /Google Maps/);
});
test('late result after permission rejection is discarded immediately', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request'); h.data.history[0].status = 'Preview Sent';
  frappe.call = async () => { throw new Error('Permission revoked'); };
  await api.receive(h.content()); assert.doesNotMatch(h.wrapper.value, /Google Maps/); assert.match(h.wrapper.value, /discarded/);
});
test('expiry clears the visible provider result without storing or refetching it', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request'); await h.complete();
  const expiry = [...h.timers.values()].find(timer => timer.ms === 300000); assert.ok(expiry); expiry.fn();
  assert.doesNotMatch(h.wrapper.value, /Google Maps/); assert.match(h.wrapper.value, /Preview expired/); assert.equal(h.paid(), 1);
});
test('hiding the tab, printing and leaving the route clear preview memory and listeners', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request'); await h.complete();
  h.document.hidden = true; h.document.dispatchEvent(new Event('visibilitychange'));
  assert.doesNotMatch(h.wrapper.value, /Google Maps/);
  h.document.hidden = false; h.document.dispatchEvent(new Event('visibilitychange')); await flush();
  await api.act('request'); await h.complete(); h.windowEvents.get('beforeprint')(); assert.doesNotMatch(h.wrapper.value, /Google Maps/);
  h.leave(); assert.equal(h.wrapper.value, ''); assert.equal(h.events.size, 0); assert.equal(h.timers.size, 0);
});
test('source edits during an open preview clear it on the next status read', async t => {
  const h = harness(t), api = h.mount(); await flush(); await api.act('request'); await h.complete();
  h.data.input_key = 'EDITED'; await api.refresh(true); assert.doesNotMatch(h.wrapper.value, /Google Maps/);
});
test('a disconnected realtime socket and cancelled confirmation never start a paid request', async t => {
  const h = harness(t), api = h.mount(); await flush(); frappe.realtime.socket.connected = false;
  await api.act('request'); assert.equal(h.paid(), 0); assert.match(h.wrapper.value, /Realtime connection is unavailable/);
  frappe.realtime.socket.connected = true; frappe.confirm = (_message, _yes, no) => no(); await api.act('request'); assert.equal(h.paid(), 0);
});
test('provider/source labels and notice URLs cannot inject HTML or script links', () => {
  const html = ui.render({ original: [{ stop_key: 'A', site_name: '<img onerror=boom()>' }], history: [], terms_url: 'javascript:alert(1)' },
    { proposed: [{ stop_key: 'A', start_time: 'invalid' }], end_time: 'invalid' }, false, '', false);
  assert.match(html, /&lt;img/); assert.doesNotMatch(html, /<img|javascript:/); assert.match(html, /Invalid estimate/);
});
test('page uses a hashed bundle and component has no browser persistence or map integration', () => {
  const root = path.resolve(__dirname, '..');
  const source = fs.readFileSync(path.join(root, 'public/js/google_route_preview.js'), 'utf8');
  assert.doesNotMatch(source, /localStorage|sessionStorage|indexedDB|delivery_maps|google\.maps|navigator\.clipboard/);
  const page = fs.readFileSync(path.join(root, 'cfg_kanban/page/kanban_google_preview/kanban_google_preview.js'), 'utf8');
  assert.match(page, /frappe.require\('cfg_google_preview.bundle.js'\)/);
  assert.match(page, /on_page_hide/);
});

test('overlapping native page load/show callbacks mount only the latest view', async () => {
  const pending = [], mounted = [], destroyed = [], host = { html() {} };
  const page = {}, context = { __: value => value, $: () => host,
    frappe: { pages: { 'kanban-google-preview': page }, get_route: () => ['kanban-google-preview', 'TRIP'],
      ui: { make_app_page: () => ({ body: {} }) }, require: () => new Promise(resolve => pending.push(resolve)) },
    window: { cfg_google_route_preview: { mount(_wrapper, trip) { mounted.push(trip); return { destroy() { destroyed.push(trip); } }; } } } };
  vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, '../cfg_kanban/page/kanban_google_preview/kanban_google_preview.js'), 'utf8'), context);
  page.on_page_load({}); const latest = page.on_page_show();
  pending[0](); await flush(); assert.equal(mounted.length, 0);
  pending[1](); await latest; assert.deepEqual(mounted, ['TRIP']);
  const leaving = page.on_page_show(); page.on_page_hide(); pending[2](); await leaving;
  assert.equal(mounted.length, 1); assert.equal(destroyed.length, 1);
});

test('failed page bundle loading gives a visible recovery message', async () => {
  let html = ''; const page = {}, context = { __: value => value, $: () => ({ html(value) { html = value; } }), window: {},
    frappe: { pages: { 'kanban-google-preview': page }, get_route: () => ['kanban-google-preview', 'TRIP'],
      ui: { make_app_page: () => ({ body: {} }) }, require: async () => { throw new Error('Asset unavailable'); } } };
  vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, '../cfg_kanban/page/kanban_google_preview/kanban_google_preview.js'), 'utf8'), context);
  page.on_page_load({}); await flush(); assert.match(html, /Preview assets could not load/);
});
