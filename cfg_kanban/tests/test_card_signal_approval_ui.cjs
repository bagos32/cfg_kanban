/* Full Card form script with Frappe form/role substitutes; no ERP writes. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const root = path.join(__dirname, '..');
const script = fs.readFileSync(path.join(root, 'public/js/cfg_kanban_card.js'), 'utf8');
function fixture(roles = [], user = 'worker@example.com', activeCycle = null) {
    let handlers;
    const changes = [];
    const frappe = {session: {user}, user_roles: roles, ui: {form: {on(name, callbacks) {handlers = callbacks;}}}};
    const context = vm.createContext({frappe, __: value => value});
    vm.runInContext(script, context);
    const form = {doc: {card_type: 'Physical Batch Card', active_cycle: activeCycle},
        set_df_property(...args) {changes.push(args);}, toggle_display() {}, set_value(field, value) {this.doc[field] = value;}};
    return {context, handlers, form, changes};
}
test('ordinary Card edit keeps activation policy read-only', () => {
    const f = fixture(['Manufacturing User']);
    f.handlers.card_type(f.form);
    assert.deepEqual(f.changes.find(c => c[0] === 'signal_approval_policy'), ['signal_approval_policy', 'read_only', true]);
});
test('each setup manager can edit the idle Card policy', () => {
    for (const role of ['CFG Kanban System Maintenance', 'System Manager', 'Manufacturing Manager', 'Purchase Manager', 'Stock Manager']) {
        const f = fixture([role]);
        f.context.refresh_signal_approval_policy(f.form);
        assert.equal(f.changes.at(-1)[2], false);
    }
});
test('builtin Administrator can configure without user_roles', () => {
    const f = fixture(undefined, 'Administrator');
    f.context.refresh_signal_approval_policy(f.form);
    assert.equal(f.changes.at(-1)[2], false);
});
test('active Cycle locks policy even for Administrator', () => {
    const f = fixture(['System Manager'], 'Administrator', 'CYCLE');
    f.context.refresh_signal_approval_policy(f.form);
    assert.equal(f.changes.at(-1)[2], true);
});
test('existing activation scanner and touch routes remain the shared entry', () => {
    const api = fs.readFileSync(path.join(root, 'api/operator.py'), 'utf8');
    const panel = fs.readFileSync(path.join(root, 'cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
    assert(api.includes('"CFG:CMD:ACTIVATE"'));
    assert(panel.includes('CFG:CMD:ACTIVATE'));
    assert(script.includes('method: "cfg_kanban.api.scan.scan"'));
    assert(script.includes('action: "consume"'));
    assert(panel.includes('automation_policy_source'));
});
test('switching to a nonphysical Card clears the now-inapplicable override', () => {
    const f = fixture(['System Manager']);
    f.form.doc.card_type = 'Task Card';
    f.form.doc.signal_approval_policy = 'Automatic Activation';
    f.context.refresh_signal_approval_policy(f.form);
    assert.equal(f.form.doc.signal_approval_policy, 'Inherit Master / Settings');
});
