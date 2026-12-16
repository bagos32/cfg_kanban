/* DOM input and Frappe's debounced model are deliberately separate here. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');

const panel = fs.readFileSync(path.join(__dirname, '../cfg_kanban/page/kanban_operator/kanban_operator.js'), 'utf8');
const binder = panel.slice(panel.indexOf('\tfunction bind_confirmation_scanner('), panel.indexOf('\tasync function handle_confirmation_scanner_value('));
const handler = panel.slice(panel.indexOf('\tasync function handle_confirmation_scanner_value('), panel.indexOf('\tfunction scanner_selection_dialog('));

function harness(initialModel = '') {
    const h = {received: [], quantities: [], pending: [], focused: 0, visible: true, modelBusy: false};
    const input = {value: '', handlers: {}, attr() {return this;}, off() {return this;},
        on(name, fn) {this.handlers[name] = fn; return this;},
        val(value) {if (arguments.length) {this.value = value; return this;} return this.value;}};
    const field = {$input: input, set_focus: () => h.focused++};
    const dialog = {model: {scanner_command: initialModel}, get_field: () => field,
        $wrapper: {is: () => h.visible},
        set_value(name, value) {
            // ControlData can skip an equal model write even though wedge input
            // has already changed the DOM, before its 500 ms input debounce.
            if (h.modelBusy || this.model[name] === value) return Promise.resolve();
            this.model[name] = value;
            input.val(value);
            return Promise.resolve();
        },
        cfg_raw_scanner_handler: async value => {h.received.push(value); if (value === 'BAD') throw Error('Rejected identity');},
        cfg_quantity_handler: async (...args) => h.quantities.push(args),
        hide() {h.visible = false; this.onhide?.();},
    };
    const window = {setTimeout: fn => fn()};
    const frappe = {show_alert: () => {}};
    const dispatch = new Function('frappe', '__', 'window', handler + '\nreturn handle_confirmation_scanner_value;')(frappe, text => text, window);
    const track = (...args) => {const promise = dispatch(...args); h.pending.push(promise); return promise;};
    new Function('state', 'window', 'restore_scanner_focus', 'handle_confirmation_scanner_value', binder + '\nreturn bind_confirmation_scanner;')(
        {}, window, () => h.focused++, track)(dialog);
    h.input = input; h.dialog = dialog;
    h.scan = (text, terminator = 'Enter') => {
        input.value += text;
        input.handlers['keydown.cfg_confirmation_scan']({key: terminator, preventDefault() {}});
        return h.pending.at(-1);
    };
    return h;
}

test('a scanner field clears immediately when its Frappe model is already blank', async () => {
    const h = harness();
    const first = h.scan('100');
    assert.equal(h.input.value, '', 'the DOM must clear before awaiting a model update');
    await first;
    for (let i = 0; i < 3; i++) {
        await h.scan('+1');
        assert.equal(h.input.value, '');
    }
    assert.deepEqual(h.received, ['100', '+1', '+1', '+1']);
    assert.equal(h.dialog.model.scanner_command, '');
});

test('an initially unset model also accepts repeated identical labels with Tab suffix', async () => {
    const h = harness(undefined);
    delete h.dialog.model.scanner_command;
    await h.scan('100', 'Tab');
    await h.scan('+1', 'Tab');
    await h.scan('+1', 'Tab');
    assert.deepEqual(h.received, ['100', '+1', '+1']);
    assert.equal(h.input.value, '');
});

test('rapid scans remain separate while the model is inside a change event', async () => {
    const h = harness(); h.modelBusy = true;
    await Promise.all([h.scan('100'), h.scan('+1'), h.scan('+1')]);
    assert.deepEqual(h.received, ['100', '+1', '+1']);
    assert.equal(h.input.value, '');
});

test('existing repeated material commands retain their own quantity handler', async () => {
    const h = harness();
    await h.scan('CFG:QTY:MATERIAL:+1');
    await h.scan('CFG:QTY:MATERIAL:+1');
    assert.deepEqual(h.quantities, [[1, true], [1, true]]);
    assert.deepEqual(h.received, []);
    assert.equal(h.input.value, '');
});

test('a rejected scan clears its input and the next scan restores focus normally', async () => {
    const h = harness();
    await assert.rejects(h.scan('BAD'), /Rejected identity/);
    assert.equal(h.input.value, '');
    await h.scan('+1');
    assert.deepEqual(h.received, ['BAD', '+1']);
    assert(h.focused > 1);
});

test('Cancel clears the scanner input without executing a physical scan', async () => {
    const h = harness();
    await h.scan('CFG:CMD:CANCEL');
    assert.equal(h.input.value, '');
    assert.equal(h.visible, false);
    assert.deepEqual(h.received, []);
});
