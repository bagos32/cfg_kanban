const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname, "../cfg_kanban/page/kanban_logistics/kanban_logistics.js"), "utf8");
const start = source.indexOf("\tasync function wait_supplier_receipt(");
const end = source.indexOf("\n\tasync function open_supplier_tagging(", start);
assert.ok(start >= 0 && end > start);
const queued = {_cfg_supplier_receipt_bridge: true, job_name: "CMD-1", state: "Pending"};

function fixture(result) {
    const calls = [], messages = [];
    const state = {token: "OPERATOR"};
    const env = {
        state, is_current_panel: () => true, setTimeout: fn => fn(),
        __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_, i) => args[i]),
        frappe: {call: async options => { calls.push(options); return result(state); }},
    };
    vm.createContext(env);
    vm.runInContext(source.slice(start, end), env);
    return {wait: value => env.wait_supplier_receipt(value, "OPERATOR", message => messages.push(message)), calls, messages, state};
}

test("private supplier receipt polls only the saved command", async () => {
    const value = {purchase_receipt: "PR-1", docstatus: 1};
    const f = fixture(() => ({message: {...queued, state: "Completed", value}}));
    assert.equal(await f.wait(queued), value);
    assert.equal(f.calls.length, 1);
    assert.equal(f.calls[0].method, "cfg_kanban.services.supplier_receiving_bridge.result");
    assert.equal(f.calls[0].args.job_name, "CMD-1");
    assert.match(f.messages[0], /CMD-1/);
});

test("native receipt stays on its immediate result path", async () => {
    const value = {purchase_receipt: "PR-NATIVE", docstatus: 0};
    const f = fixture(() => { throw new Error("Unexpected request"); });
    assert.equal(await f.wait(value), value);
    assert.equal(f.calls.length, 0);
});

test("failed receipt remains a visible command error", async () => {
    const f = fixture(() => ({message: {...queued, state: "Failed", message: "Review ERP Command CMD-1"}}));
    await assert.rejects(f.wait(queued), /Review ERP Command CMD-1/);
    assert.equal(f.calls.length, 1);
});

test("operator switching cannot return another operator's completed receipt", async () => {
    const f = fixture(state => {
        state.token = "DIFFERENT";
        return {message: {...queued, state: "Completed", value: {purchase_receipt: "PR-1"}}};
    });
    await assert.rejects(f.wait(queued), /Operator or panel changed/);
    assert.equal(f.calls.length, 1);
});
