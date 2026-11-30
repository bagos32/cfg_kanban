const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname,
  '../cfg_kanban/doctype/cfg_kanban_route_planner_settings/cfg_kanban_route_planner_settings.js'), 'utf8');
function harness() {
  let events; const calls = [], properties = [], queries = {};
  const frappe = { ui: { form: { on(name, value) { events = value; } } },
    async call(request) { calls.push(request); return { message: { operating_country: 'Germany',
      timezones: ['Asia/Kuala_Lumpur', 'Europe/Berlin'], google_profiles: ['shared'] } }; } };
  const context = vm.createContext({ frappe }); vm.runInContext(source, context);
  const frm = { fields_dict: { planning_timezone: { set_data() {} }, google_connection_profile: { set_data() {} } },
    doc: { company: 'A' }, is_new() { return true; },
    set_query(name, value) { queries[name] = value; },
    set_df_property(...args) { properties.push(args); },
    async set_value(name, value) { if (typeof name === 'object') Object.assign(this.doc, name); else this.doc[name] = value; } };
  return { frappe, events, frm, calls, properties, queries };
}
test('setup uses normal DocType queries and separate country/timezone/profile choices', async () => {
  const h = harness(); h.events.setup(h.frm); await h.events.refresh(h.frm);
  assert.equal(h.queries.source_warehouse().filters.company, 'A');
  assert.equal(h.queries.vehicle_warehouse().filters.cfg_is_vehicle_warehouse, 1);
  assert.equal(h.frm.doc.operating_country, 'Germany'); assert.equal(h.frm.doc.planning_timezone, undefined);
  assert.equal(h.frm.doc.google_billing_country, undefined);
  assert.equal(h.calls[0].args.company, 'A');
  assert.equal(h.properties.find(p => p[0] === 'planning_timezone')[2][1], 'Europe/Berlin');
});
test('Malaysia retains its existing timezone default', async () => {
  const h = harness(); h.frappe.call = async () => ({ message: { operating_country: 'Malaysia' } });
  await h.events.refresh(h.frm); assert.equal(h.frm.doc.planning_timezone, 'Asia/Kuala_Lumpur');
});
test('changing Company clears previous connection, billing and timezone choices', async () => {
  const h = harness(); Object.assign(h.frm.doc, { operating_country: 'Malaysia', planning_timezone: 'Asia/Kuala_Lumpur',
    google_connection_profile: 'another-company', google_billing_country: 'Malaysia', google_agreement_type: 'Standard non-EEA' });
  await h.events.company(h.frm);
  assert.equal(h.frm.doc.operating_country, 'Germany'); assert.equal(h.frm.doc.planning_timezone, null);
  assert.equal(h.frm.doc.google_connection_profile, null); assert.equal(h.frm.doc.google_billing_country, null);
  assert.equal(h.frm.doc.google_agreement_type, 'Not Reviewed');
  assert.equal(h.frm.doc.google_road_preview_enabled,0);assert.equal(h.frm.doc.google_road_storage_enabled,0);
  assert.equal(h.frm.doc.google_road_retention_days,0);assert.equal(h.frm.doc.google_road_costs_configured,0);
});
test('late setup reply from a previous Company cannot overwrite current choices', async () => {
  const h = harness(); let finish; h.frappe.call = () => new Promise(resolve => { finish = resolve; });
  const pending = h.events.refresh(h.frm); h.frm.doc.company = 'B';
  finish({ message: { operating_country: 'Malaysia', timezones: ['wrong'], google_profiles: ['wrong'] } });
  await pending; assert.equal(h.properties.length, 0); assert.equal(h.frm.doc.operating_country, undefined);
});
