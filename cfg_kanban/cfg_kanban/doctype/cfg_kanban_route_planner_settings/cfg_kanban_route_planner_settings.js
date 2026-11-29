frappe.ui.form.on('CFG Kanban Route Planner Settings', {
  setup(frm) {
    for (const field of ['source_warehouse', 'vehicle_warehouse']) {
      frm.set_query(field, () => ({ filters: { company: frm.doc.company || '', is_group: 0, disabled: 0,
        ...(field === 'vehicle_warehouse' ? { cfg_is_vehicle_warehouse: 1 } : {}) } }));
    }
  },
  refresh(frm) { return cfg_route_setup_options(frm); },
  async company(frm) {
    const company = frm.doc.company;
    frm._cfg_setup_ticket = (frm._cfg_setup_ticket || 0) + 1;
    await frm.set_value({ operating_country: null, planning_timezone: null,
      google_connection_profile: null, google_billing_country: null,
      google_agreement_type: 'Not Reviewed', google_terms_url: null,
      google_privacy_url: null, google_review_reference: null });
    if (frm.doc.company === company) return cfg_route_setup_options(frm, true);
  },
});

async function cfg_route_setup_options(frm, changedCompany = false) {
  const company = frm.doc.company;
  const ticket = (frm._cfg_setup_ticket || 0) + 1;
  frm._cfg_setup_ticket = ticket;
  if (!company) return;
  const { message } = await frappe.call({
    method: 'cfg_kanban.services.route_planner.get_setup_options', args: { company },
  });
  if (frm._cfg_setup_ticket !== ticket || frm.doc.company !== company) return;
  frm.set_df_property('planning_timezone', 'options', message.timezones || []);
  frm.set_df_property('google_connection_profile', 'options', message.google_profiles || []);
  frm.fields_dict.planning_timezone?.set_data(message.timezones || []);
  frm.fields_dict.google_connection_profile?.set_data(message.google_profiles || []);
  // Do not infer the Google billing account or agreement from operating geography.
  if ((frm.is_new() || changedCompany) && !frm.doc.operating_country && message.operating_country) {
    await frm.set_value('operating_country', message.operating_country);
    if (frm._cfg_setup_ticket !== ticket || frm.doc.company !== company) return;
  }
  if ((frm.is_new() || changedCompany) && !frm.doc.planning_timezone && frm.doc.operating_country === 'Malaysia') {
    await frm.set_value('planning_timezone', 'Asia/Kuala_Lumpur');
  }
}
