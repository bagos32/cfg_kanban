/* Scoped Pending/History pages. Operational retry/cancellation stays in the existing review. */
(function(root, factory) {
    const api = factory(root);
    if (typeof module === 'object' && module.exports) module.exports = api;
    else root.cfg_certificate_settlements = api;
})(typeof window === 'undefined' ? globalThis : window, function(root) {
    'use strict';
    const COMMANDS = ['SETTLEMENT_PENDING', 'SETTLEMENT_HISTORY', 'SETTLEMENT_SEARCH',
        'SETTLEMENT_FROM_DATE', 'SETTLEMENT_TO_DATE', 'SETTLEMENT_APPLY_FILTERS',
        'SETTLEMENT_CLEAR_FILTERS', 'SETTLEMENT_REFRESH', 'SETTLEMENT_NEXT', 'SETTLEMENT_PREVIOUS'];

    function open({state, frappe, translate: t = value => value, bindScanner, review,
                   notify, onClose = () => {}, view = 'Pending'}) {
        const token = state.session_token, employee = state.operator?.employee;
        const card = state.context?.card?.name, user = frappe.session?.user;
        if (!token || !employee || !card) return null;
        let dialog, controller, ready = false, painting = false, busy = false, closed = false;
        let reviewing = false, serial = 0, armed = null, data = null, applied = null;
        let page = 0, anchors = [null], choices = [];
        const identity = () => state.session_token === token && state.operator?.employee === employee &&
            state.context?.card?.name === card && frappe.session?.user === user;
        const current = () => !closed && identity() && state.active_settlement_browser === controller;
        const visible = () => current() && !reviewing && dialog.$wrapper.is(':visible');
        const e = value => frappe.utils.escape_html(String(value ?? ''));
        const focus = () => root.setTimeout(() => {
            if (visible() && state.active_command_dialog === dialog) dialog.get_field('scanner_command')?.set_focus();
        }, 80);
        const query = () => ({view: dialog.get_value('view'), search: String(dialog.get_value('search') || '').trim(),
            from_date: dialog.get_value('from_date') || null, to_date: dialog.get_value('to_date') || null});
        const unchanged = () => applied && JSON.stringify(query()) === JSON.stringify(applied);
        const tell = message => {if (current()) notify(t(message));};

        function paint(message) {
            if (!visible()) return;
            const history = dialog.get_value('view') === 'History';
            choices = data ? data.rows.map(row => ({value: row.name, row,
                label: `${row.name} · ${row.good_qty} ${row.stock_uom} · ${row.settlement_state || row.status}${row.repack_stock_entry ? ' · ' + row.repack_stock_entry : ''}`})) : [];
            if (page > 0) choices.push({value: '__previous__', label: t('Previous page')});
            if (data?.has_next) choices.push({value: '__next__', label: t('Next page')});
            let summary = message;
            if (!summary && data) {
                if (!data.rows.length) summary = history ? t('No completed or cancelled settlements match these filters.') :
                    (query().search || query().from_date || query().to_date ? t('No pending settlements match these filters.') : t('All certification settlements completed.'));
                else summary = `${t(history ? 'History' : 'Pending Settlements')} · ${t('Page')} ${page + 1} · ${data.total} ${t('matching Runs')}`;
            }
            dialog.get_field('results').$wrapper.html(`<div class="alert alert-info"><strong>${e(summary || '')}</strong><br><small>${e(t('Card'))}: ${e(card)} · ${e(t('Your permitted employee scope'))}</small><br>${
                choices.map((choice, index) => `${index + 1}. ${e(choice.label)}`).join('<br>')}</div>`);
            dialog.set_df_property('selected_value', 'options', [{label: '', value: ''}, ...choices.map(({value,label}) => ({value,label}))]);
            dialog.set_df_property('previous_page', 'hidden', page === 0 ? 1 : 0);
            dialog.set_df_property('next_page', 'hidden', data?.has_next ? 0 : 1);
            void dialog.set_value('selected_value', '');
        }

        function changed(isView = false) {
            if (!ready || painting || !visible()) return;
            serial++; busy = false; data = null; applied = null; page = 0; anchors = [null];
            if (isView) void load(true);
            else paint(t('Filters changed. Apply Filters before selecting a settlement.'));
        }

        async function load(reset = false) {
            if (!visible()) return;
            if (reset) {page = 0; anchors = [null];}
            const request = ++serial, requested = query(), cursor = anchors[page];
            busy = true; data = null; applied = null; paint(t('Loading settlements...'));
            try {
                const response = await frappe.call({method: 'cfg_kanban.services.certificate_deferred.get_settlement_page',
                    args: {card_name: card, operator_session_token: token, ...requested, cursor, page_size: 8}});
                if (!visible() || request !== serial || JSON.stringify(query()) !== JSON.stringify(requested)) return;
                const result = response.message;
                if (!result || !Array.isArray(result.rows) || result.rows.length > 8 || result.view !== requested.view ||
                        !Number.isInteger(result.total) || result.total < 0 || Boolean(result.has_next) !== Boolean(result.next_cursor)) throw Error('Invalid settlement page');
                data = result; applied = requested;
                if (!data.rows.length && page > 0) {busy = false; return load(true);}
                paint();
            } catch (_) {
                if (visible() && request === serial) {
                    data = null; paint(t('Could not load settlements. Check filters and access, then Refresh.'));
                    tell('Settlement list was not refreshed. Keep the filters and retry Refresh.');
                }
            } finally {
                if (!identity() && !closed) dialog.hide();
                if (request === serial) {busy = false; focus();}
            }
        }

        function move(forward) {
            if (busy) return tell('Wait for the settlement page to finish loading.');
            if (!unchanged()) return tell('Apply the filters before changing pages.');
            if (forward) {
                if (!data?.has_next) return tell('This is the last matching page.');
                anchors = anchors.slice(0, page + 1); anchors.push(data.next_cursor); page++;
            } else {
                if (!page) return tell('This is the first matching page.');
                page--;
            }
            return load();
        }

        function choose() {
            if (!visible() || busy) return;
            if (armed || !unchanged()) return tell('Apply the filters before selecting a settlement.');
            const selected = dialog.get_value('selected_value');
            if (selected === '__next__') return move(true);
            if (selected === '__previous__') return move(false);
            const row = data?.rows.find(row => row.name === selected);
            if (!row) return tell('Select a displayed settlement with CFG:SELECT:n, then Confirm.');
            // Retain this browser/filter context while the existing operational form is open.
            reviewing = true; serial++; dialog.hide();
            const resume = () => {
                if (!current()) {reviewing = false; dialog.hide(); return;}
                reviewing = false; dialog.show(); state.active_command_dialog = dialog; void load();
            };
            try {review(data.view === 'History' ? {...row, can_retry:false} : row, resume);}
            catch (_) {resume(); tell('The selected settlement could not be opened. Refresh and retry.');}
        }

        async function setFields(values) {
            painting = true;
            try {for (const [key,value] of Object.entries(values)) await dialog.set_value(key,value);}
            finally {painting = false;}
        }

        async function command(raw) {
            if (!visible()) return;
            const value = String(raw || '').trim(), name = value.toUpperCase().replace(/^CFG:CMD:/, '');
            if (['SETTLEMENT_PENDING','SETTLEMENT_HISTORY'].includes(name)) {
                armed = null; dialog.cfg_require_prefixed_selection = false;
                await setFields({view: name === 'SETTLEMENT_HISTORY' ? 'History' : 'Pending'}); return load(true);
            }
            const target = {SETTLEMENT_SEARCH: 'search', SETTLEMENT_FROM_DATE: 'from_date', SETTLEMENT_TO_DATE: 'to_date'}[name];
            if (target) {
                armed = target; dialog.cfg_require_prefixed_selection = true;
                tell(target === 'search' ? 'Scan the Run, Cycle, Repack or visible output-tag ID next, then Apply Filters.' : 'Scan YYYY-MM-DD next, then Apply Filters.');
                return focus();
            }
            if (name === 'SETTLEMENT_APPLY_FILTERS' || name === 'SETTLEMENT_REFRESH') {
                armed = null; dialog.cfg_require_prefixed_selection = false; return load(true);
            }
            if (name === 'SETTLEMENT_CLEAR_FILTERS') {
                armed = null; dialog.cfg_require_prefixed_selection = false;
                await setFields({search:'', from_date:'', to_date:''}); return load(true);
            }
            if (name === 'SETTLEMENT_NEXT') return move(true);
            if (name === 'SETTLEMENT_PREVIOUS') return move(false);
            if (/^CFG:CMD:/i.test(value)) return tell('Use a settlement view, filter or page command in this list.');
            if (armed) {
                if (armed !== 'search') {
                    const parsed = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(value+'T00:00:00Z') : null;
                    if (!parsed || !Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0,10) !== value) return tell('Use a valid YYYY-MM-DD physical finish date.');
                }
                if (armed === 'search' && value.length > 100) return tell('Search must contain at most 100 characters.');
                const field = armed; armed = null; dialog.cfg_require_prefixed_selection = false;
                await dialog.set_value(field, value); changed(); focus(); return;
            }
            tell('Select a numbered settlement, switch Pending/History, or scan a filter command.');
        }

        dialog = new frappe.ui.Dialog({title: t('Certificate Settlements'), size: 'large', fields: [
            {fieldname:'view', fieldtype:'Select', label:t('View'), options:[{label:t('Pending Settlements'),value:'Pending'},{label:t('History'),value:'History'}],
                default:view, onchange:()=>changed(true)},
            {fieldname:'search', fieldtype:'Data', label:t('Search Run / Cycle / Repack / Output Tag'), onchange:()=>changed()},
            {fieldname:'from_date', fieldtype:'Date', label:t('Physical Finished From'), onchange:()=>changed()},
            {fieldtype:'Column Break'},
            {fieldname:'to_date', fieldtype:'Date', label:t('Physical Finished To'), onchange:()=>changed()},
            {fieldtype:'Section Break'},
            {fieldname:'apply_filters', fieldtype:'Button', label:t('Apply Filters'), click:()=>command('SETTLEMENT_APPLY_FILTERS')},
            {fieldname:'clear_filters', fieldtype:'Button', label:t('Clear Filters'), click:()=>command('SETTLEMENT_CLEAR_FILTERS')},
            {fieldname:'refresh', fieldtype:'Button', label:t('Refresh'), click:()=>command('SETTLEMENT_REFRESH')},
            {fieldname:'results', fieldtype:'HTML'},
            {fieldname:'previous_page', fieldtype:'Button', label:t('Previous Page'), click:()=>command('SETTLEMENT_PREVIOUS')},
            {fieldname:'next_page', fieldtype:'Button', label:t('Next Page'), click:()=>command('SETTLEMENT_NEXT')},
            {fieldname:'selected_value', fieldtype:'Select', label:t('Selected Settlement'), options:[]},
            {fieldname:'scanner_status', fieldtype:'HTML', options:`<div class="alert alert-success"><strong>${e(t('Scanner Ready'))}</strong><br>${e(t('Select Option 1–10, then Confirm. Search and date commands arm the next scan. Apply Filters loads matching pages; Cancel closes safely.'))}</div>`},
            {fieldname:'scanner_command', fieldtype:'Data', label:t('Scanner Input')}],
            primary_action_label:t('Review Selected Settlement'), primary_action:choose});
        controller = {dialog, command, focus, identity, close:()=>{reviewing=false;dialog.hide();}, get visible() {return visible();}};
        state.active_settlement_browser = controller;
        dialog.cfg_numbered_selection_handler = index => {
            if (!visible() || busy || armed || !unchanged()) return tell('Apply the filters before selecting a settlement.');
            if (!Number.isInteger(index) || !choices[index]) return tell('Select a displayed settlement number.');
            return dialog.set_value('selected_value', choices[index].value);
        };
        dialog.cfg_raw_scanner_handler = command;
        dialog.onhide = () => {
            if (reviewing) return;
            closed = true; serial++; data = null; choices = []; applied = null;
            dialog.get_field('results').$wrapper.html('');
            if (state.active_settlement_browser === controller) state.active_settlement_browser = null;
            if (identity()) onClose();
        };
        dialog.show(); bindScanner(dialog,true); ready = true;
        controller.ready = load(true);
        return controller;
    }
    return {open, COMMANDS};
});
