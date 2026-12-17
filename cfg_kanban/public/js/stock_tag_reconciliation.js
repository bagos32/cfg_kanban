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
    async function clearDraftList(frm) {
        if (frm._stock_reconciliation_busy || frm.doc.state === 'Applied') return;
        frm._stock_reconciliation_busy = true;
        try {
            frm.clear_table('lines');
            frm.dirty();
            await frm.save();
            await frm.reload_doc();
        } finally {
            frm._stock_reconciliation_busy = false; focus(frm);
        }
    }
    function readReview(frm) {
        try { return JSON.parse(frm.doc.review_json || 'null'); } catch (_) { return null; }
    }
    const tagExcess = row => row.allocation_unresolved && !row.is_scope_total ? null
        : row.tag_excess_after ?? Math.max(0, Number(row.tagged_after || 0) - Number(row.erp_qty || 0));
    const remainingExcess = data => (data?.balances || []).filter(row => tagExcess(row) > 0.000001);
    const unresolvedScopes = rows => (rows || []).filter(row => row.is_scope_total && row.allocation_unresolved);
    const quantity = value => e(value == null ? __('Unresolved') : value);
    const certificateLabel = row => e(row.is_scope_total ? __('Overall Item stock (all certificates)') : row.certificate_set);
    function allocationWarning(rows, stage, applied = false) {
        const scopes = unresolvedScopes(rows);
        if (!scopes.length) return '';
        const title = stage === 'loaded' ? __('Certificate allocation unresolved when tags were loaded')
            : __('Certificate allocation unresolved in this review');
        const message = applied
            ? __('The selected tag decreases were applied. This review did not resolve ERP certificate allocation. ERP stock and certificate identities were unchanged; follow up the allocation history separately.')
            : __('The ERP Item total is shown separately. Stock for each certificate is Unresolved. Only verified same-warehouse quantity decreases can be applied; increases and warehouse moves remain blocked. No certificate allocation will be guessed or changed.');
        return `<div class="alert alert-warning" role="status"><strong>${e(title)}</strong><p>${e(message)}</p><ul>${scopes.map(row => `<li>${e(row.warehouse)} / ${e(row.item_code)} / ${e(row.batch_no || __('No Batch'))}</li>`).join('')}</ul></div>`;
    }
    function display(frm) {
        const data = readReview(frm);
        let loaded = [];
        try { loaded = JSON.parse(frm.doc.balance_json || '[]'); } catch (_) { /* No saved comparison. */ }
        const initial = loaded.length ? `<h4>${__('ERP comparison when tags were loaded')}</h4>${allocationWarning(loaded,'loaded')}<div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__('Item / Batch / Certificate')}</th><th>${__('ERP')}</th><th>${__('Tagged')}</th><th>${__('Tag Excess')}</th><th>${__('Untagged ERP')}</th></tr></thead><tbody>${loaded.map(r => `<tr class="${r.allocation_unresolved ? 'table-warning' : r.tagged_excess > 0 ? 'table-danger' : ''}"><td>${e(r.item_code)} / ${e(r.batch_no || __('No Batch'))}<br>${certificateLabel(r)}</td><td>${quantity(r.erp_qty)}</td><td>${quantity(r.tagged_qty)}</td><td>${quantity(r.tagged_excess)}</td><td>${quantity(r.untagged_qty)}</td></tr>`).join('')}</tbody></table></div><p class="text-muted">${__('Review checks current ERP stock and all affected tag balances again. Overall Item stock is a separate total; do not add it to certificate rows.')}</p>` : '';
        if (!data) {
            frm.fields_dict.review_display.$wrapper.html(initial + `<div class="alert alert-info">${__('Load Kanban Tags reads the recorded warehouse; no physical scan is required. Add individual tags with Select Existing Stock Tag. Delete rows to exclude them from this draft only. For goods no longer present, select the affected tag and enter the verified quantity (zero if none remain), or record its posted transfer. Removing a row does not correct or delete the Stock Tag. Verified decreases, including zero, can be applied one tag at a time while an existing excess remains. Quantity increases and warehouse moves require full ERP coverage and resolved certificate allocation. Save and Review before applying.')}</div>`);
            return;
        }
        const counts = (data.adjustments || []).map(r => `<tr><td>${e(r.tag_code)}</td><td>${e(r.item)}</td><td>${e(r.before)}</td><td>${e(r.after)} ${e(r.uom)}</td><td>${e(r.source)} → ${e(r.destination)}</td></tr>`).join('');
        const balances = (data.balances || []).map(r => `<tr class="${r.allocation_unresolved || tagExcess(r) > 0.000001 ? 'table-warning' : ''}"><td>${e(r.warehouse)}</td><td>${e(r.item_code)} / ${e(r.batch_no || __('No Batch'))}<br>${certificateLabel(r)}</td><td>${quantity(r.erp_qty)}</td><td>${e(r.tagged_before ?? __('Not recorded'))}</td><td>${quantity(r.tagged_after)}</td><td>${quantity(tagExcess(r))} ${e(r.stock_uom)}</td><td>${quantity(r.untagged_after)} ${e(r.stock_uom)}</td></tr>`).join('');
        const warningMessage = frm.doc.state === 'Applied'
            ? __('The selected tag corrections were applied. This review recorded a remaining excess; continue verifying the affected tags. Other tags and ERP stock were unchanged. Applied does not mean all warehouse tags matched ERP.')
            : __('Only the selected quantity reductions will be applied. The remaining excess is recorded below; continue verifying the affected tags. Unselected tags and ERP stock will be unchanged.');
        const warning = remainingExcess(data).length ? `<div class="alert alert-warning" role="status"><strong>${__('Tag excess remains in this review')}</strong><br>${e(warningMessage)}</div>` : '';
        frm.fields_dict.review_display.$wrapper.html(initial + allocationWarning(data.balances,'review',frm.doc.state === 'Applied') + warning + `<h4>${__('Reviewed corrections')}</h4><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__('Tag')}</th><th>${__('Item')}</th><th>${__('Before')}</th><th>${__('Verified')}</th><th>${__('Warehouse')}</th></tr></thead><tbody>${counts}</tbody></table></div><h4>${__('ERP and reviewed tag balances')}</h4><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__('Warehouse')}</th><th>${__('Item / Batch / Certificate')}</th><th>${__('ERP')}</th><th>${__('Tagged before')}</th><th>${__('Tagged after')}</th><th>${__('Remaining Tag Excess')}</th><th>${__('Untagged after')}</th></tr></thead><tbody>${balances}</tbody></table></div><p class="text-muted">${__('Overall Item stock is a separate total; do not add it to certificate rows. Unresolved certificate quantities do not mean zero.')}</p>`);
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
            frm.set_query('tag_to_add', () => ({filters:{inventory_company:frm.doc.company,
                current_warehouse:frm.doc.warehouse,identity_state:'Active',
                tag_kind:['!=','Reusable Container'],current_qty:['>',0.000001],
                ...(frm.doc.item_code ? {item_code:frm.doc.item_code} : {})}}));
        },
        refresh(frm) {
            const applied = frm.doc.state === 'Applied';
            for (const field of ['company','warehouse','item_code']) frm.set_df_property(field,'read_only',applied || Boolean(frm.doc.lines?.length));
            for (const field of ['lines','reason','scan_value','tag_to_add']) frm.set_df_property(field,'read_only',applied);
            frm.fields_dict.lines.grid.cannot_add_rows = true;
            frm.fields_dict.lines.grid.cannot_delete_rows = applied;
            frm.fields_dict.lines.grid.df.cannot_delete_rows = applied;
            frm.fields_dict.lines.grid.refresh_remove_rows_button?.();
            display(frm);
            if (!applied) {
                frm.add_custom_button(__('Load Kanban Tags (No Scan)'), () => {
                    if (frm.doc.lines?.length) return frappe.confirm(__('Reloading resets the entered tag counts. Continue?'), () => run(frm,'load_tags'));
                    else return run(frm,'load_tags');
                });
                if (frm.doc.lines?.length) frm.add_custom_button(__('Clear Draft List'), () =>
                    frappe.confirm(__('Remove all entries from this draft list? Stock Tags, ERP stock and their history will remain unchanged.'),
                        () => clearDraftList(frm)));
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
                    const confirmation = unresolvedScopes(readReview(frm)?.balances).length
                        ? __('Apply only the selected verified quantity decreases? ERP certificate allocation will remain unresolved. ERP stock and certificate identities will be unchanged; increases and warehouse moves remain blocked.')
                        : remainingExcess(readReview(frm)).length
                        ? __('Apply only the selected tag corrections? Other tagged quantities will still exceed ERP stock. The remaining excess stays visible in the review. No ERP stock movement will be created.')
                        : __('Apply these verified tag corrections? No ERP stock movement will be created.');
                    return frappe.confirm(confirmation, () => run(frm,'apply',{expected_review_hash}));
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
        tag_to_add: async frm => {
            const tag_name = frm.doc.tag_to_add;
            if (!tag_name || frm._stock_reconciliation_busy) return;
            await run(frm,'load_tags',{tag_name});
            await frm.set_value('tag_to_add',''); focus(frm);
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
