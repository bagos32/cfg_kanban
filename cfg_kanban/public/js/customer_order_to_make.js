frappe.ui.form.on('Customer', {
    setup(frm) {
        const allowed = frappe.session.user === 'Administrator' || frappe.user.has_role('System Manager');
        for (const field of ['cfg_default_fulfilment_mode', 'cfg_b2b_policy']) {
            if (frm.fields_dict[field]) frm.set_df_property(field, 'read_only', !allowed);
        }
    }
});
