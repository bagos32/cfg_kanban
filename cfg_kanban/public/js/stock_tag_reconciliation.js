/* Supervisor stock-identity corrections. All stock/proof decisions are server-side. */
(() => {
    const DT = 'CFG Kanban Stock Tag Reconciliation';
    const LINE = 'CFG Kanban Stock Tag Reconciliation Line';
    const API = 'cfg_kanban.services.stock_tag_reconciliation.';
    const e = value => frappe.utils.escape_html(String(value ?? ''));
    const focus = frm => frm.fields_dict.scan_value?.$input?.trigger('focus');
    function token() {
        const value = localStorage.getItem('cfg_kanban_operator_session');
        if (!value) frappe.throw(__('Scan your Supervisor QR in Kanban Logistics first.'));
        return value;
    }
    async function saved(frm) {
        if (frm.is_new() || frm.is_dirty()) await frm.save();
    }
    async function run(frm, action, args = {}) {
        if (frm._stock_reconciliation_busy) return;
        frm._stock_reconciliation_busy = true;
        try {
            const operator_session_token = token();
            await saved(frm);
            const response = await frappe.call({method: API + action,
                args: {name: frm.doc.name, operator_session_token, ...args}, freeze: true,
                freeze_message: __('Checking stock tag reconciliation...')});
            await frm.reload_doc();
            return response.message;
        } finally {
            frm._stock_reconciliation_busy = false; focus(frm);
        }
    }
    function display(frm) {
        let data;
        try { data = JSON.parse(frm.doc.review_json || 'null'); } catch (_) { data = null; }
        let loaded = [];
        try { loaded = JSON.parse(frm.doc.balance_json || '[]'); } catch (_) { /* No saved comparison. */ }
        const initial = loaded.length ? `<h4>${__('ERP comparison when tags were loaded')}</h4><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__('Item / Batch / Certificate')}</th><th>${__('ERP')}</th><th>${__('Tagged')}</th><th>${__('Tag Excess')}</th><th>${__('Untagged ERP')}</th></tr></thead><tbody>${loaded.map(r => `<tr class="${r.tagged_excess > 0 ? 'table-danger' : ''}"><td>${e(r.item_code)} / ${e(r.batch_no || __('No Batch'))}<br>${e(r.certificate_set)}</td><td>${e(r.erp_qty)}</td><td>${e(r.tagged_qty)}</td><td>${e(r.tagged_excess)}</td><td>${e(r.untagged_qty)}</td></tr>`).join('')}</tbody></table></div><p class="text-muted">${__('Review checks current ERP stock and all affected tag balances again.')}</p>` : '';
        if (!data) {
            frm.fields_dict.review_display.$wrapper.html(initial + `<div class="alert alert-info">${__('Load or scan tags, select only affected tags, enter verified quantities and warehouses, then Save and Review. ERP stock is not posted by this action.')}</div>`);
            return;
        }
        const counts = (data.adjustments || []).map(r => `<tr><td>${e(r.tag_code)}</td><td>${e(r.item)}</td><td>${e(r.before)}</td><td>${e(r.after)} ${e(r.uom)}</td><td>${e(r.source)} → ${e(r.destination)}</td></tr>`).join('');
        const balances = (data.balances || []).map(r => `<tr><td>${e(r.warehouse)}</td><td>${e(r.item_code)} / ${e(r.batch_no || __('No Batch'))}<br>${e(r.certificate_set)}</td><td>${e(r.erp_qty)}</td><td>${e(r.tagged_after)}</td><td>${e(r.untagged_after)} ${e(r.stock_uom)}</td></tr>`).join('');
        frm.fields_dict.review_display.$wrapper.html(initial + `<h4>${__('Reviewed corrections')}</h4><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__('Tag')}</th><th>${__('Item')}</th><th>${__('Before')}</th><th>${__('Verified')}</th><th>${__('Warehouse')}</th></tr></thead><tbody>${counts}</tbody></table></div><h4>${__('ERP and proposed tag balances')}</h4><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__('Warehouse')}</th><th>${__('Item / Batch / Certificate')}</th><th>${__('ERP')}</th><th>${__('Tagged after')}</th><th>${__('Untagged after')}</th></tr></thead><tbody>${balances}</tbody></table></div>`);
    }
    async function choices(frm, row) {
        if (!row.transfer_stock_entry || !row.destination_warehouse) return;
        const result = await frappe.call({method: API + 'transfer_rows', args: {name: frm.doc.name,
            stock_entry: row.transfer_stock_entry, item_code: row.item_code,
            destination_warehouse: row.destination_warehouse}});
        frm._transfer_choices = {...frm._transfer_choices, ...Object.fromEntries((result.message || []).map(r => [r.value,r]))};
        const values = [{value:'',label:''}, ...Object.values(frm._transfer_choices)];
        frm.fields_dict.lines.grid.update_docfield_property('transfer_detail', 'options', values);
        frm.refresh_field('lines');
    }
    frappe.ui.form.on(DT, {
        setup(frm) {
            frm.set_query('warehouse', () => ({filters:{company:frm.doc.company,disabled:0,is_group:0}}));
            frm.set_query('destination_warehouse','lines', () => ({filters:{company:frm.doc.company,disabled:0,is_group:0}}));
            frm.set_query('transfer_stock_entry','lines', () => ({filters:{company:frm.doc.company,docstatus:1,purpose:'Material Transfer'}}));
        },
        refresh(frm) {
            const applied = frm.doc.state === 'Applied';
            for (const field of ['company','warehouse','item_code']) frm.set_df_property(field,'read_only',applied || Boolean(frm.doc.lines?.length));
            for (const field of ['lines','reason','scan_value']) frm.set_df_property(field,'read_only',applied);
            frm.fields_dict.lines.grid.cannot_add_rows = true;
            frm.fields_dict.lines.grid.cannot_delete_rows = true;
            display(frm);
            if (!applied) {
                frm.add_custom_button(__('Load / Reload Warehouse Tags'), () => {
                    if (frm.doc.lines?.length) return frappe.confirm(__('Reloading resets the entered tag counts. Continue?'), () => run(frm,'load_tags'));
                    else return run(frm,'load_tags');
                });
                frm.add_custom_button(__('Scan With Camera'), () => {
                    token();
                    if (!frappe.ui.Scanner) return frappe.msgprint(__('Camera scanning is unavailable; enter or scan the Stock Tag in the scan field.'));
                    let accepted = false, camera;
                    camera = new frappe.ui.Scanner({dialog:true,multiple:false,on_scan(data) {
                        if (accepted) return;
                        accepted = true; camera?.stop_scan?.(); camera?.hide_dialog?.();
                        run(frm,'load_tags',{scan_value:String(data.decodedText || '').trim()});
                    }});
                });
                frm.add_custom_button(__('Review Corrections'), () => run(frm,'review'));
                if (frm.doc.state === 'Reviewed') frm.add_custom_button(__('Apply Tag Reconciliation'), () => {
                    if (frm.is_dirty()) return frappe.msgprint(__('Save and review your changes before applying.'));
                    const expected_review_hash = frm.doc.review_hash;
                    return frappe.confirm(__('Apply these verified tag corrections? No ERP stock movement will be created.'), () => run(frm,'apply',{expected_review_hash}));
                });
            }
            // Keep stored row references displayable after a reload without a network request.
            frm._transfer_choices = frm._transfer_choices || {};
            for (const row of frm.doc.lines || []) if (row.transfer_detail)
                frm._transfer_choices[row.transfer_detail] ||= {value:row.transfer_detail,label:row.transfer_detail};
            frm.fields_dict.lines.grid.update_docfield_property('transfer_detail','options',[{value:'',label:''},...Object.values(frm._transfer_choices)]);
        },
        scan_value: async frm => {
            const code = (frm.doc.scan_value || '').trim();
            if (!code || frm._stock_reconciliation_busy) return;
            await run(frm,'load_tags',{scan_value:code});
            await frm.set_value('scan_value',''); focus(frm);
        },
    });
    frappe.ui.form.on(LINE, {
        transfer_stock_entry: async (frm,cdt,cdn) => {
            const row = locals[cdt][cdn]; await frappe.model.set_value(cdt,cdn,'transfer_detail','');
            await choices(frm,row);
        },
        destination_warehouse: async (frm,cdt,cdn) => {
            await frappe.model.set_value(cdt,cdn,{transfer_stock_entry:'',transfer_detail:''});
        },
    });
})();
