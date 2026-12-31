frappe.ui.form.on('CFG Kanban Intercompany Order Policy', {
    refresh(frm) {
        frm.set_intro(__('Route is disabled by default. Complete finance approval, internal parties, both tax templates, Price List, Company permissions and the dedicated ordering User before enabling. Enabling a route does not approve production.'), frm.doc.enabled ? 'blue' : 'orange');
    }
});
