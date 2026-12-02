frappe.pages['kanban-display-manager'].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __('CFG Kanban Display Manager'), single_column: true});
    const host = $('<div class="p-3"></div>').appendTo(page.main);
    $('<p></p>').text(__('Development demonstration · Open /kanban-display in the display browser. No ERP user or operator login is needed there.')).appendTo(host);
    const status = $('<p role="status"></p>').appendTo(host);
    const listing = $('<div class="table-responsive"></div>').appendTo(host);
    const formHost = $('<div></div>').appendTo(host);
    let devices = [], busy = false;
    const fields = [
        {fieldname:'selected_device', fieldtype:'Link', options:'CFG Kanban Display Device', label:__('Existing Display (configure or replace only)'), change:select},
        {fieldname:'replace_confirmed', fieldtype:'Check', label:__('I intend to replace this existing Display browser'), default:0, description:__('Re-pairing revokes its previous browser. Leave unchecked for a new TV.')},
        {fieldname:'pairing_code', fieldtype:'Data', label:__('Six-digit Browser Code')},
        {fieldname:'device_name', fieldtype:'Data', label:__('Device Name'), reqd:1},
        {fieldname:'company', fieldtype:'Link', options:'Company', label:__('Company'), reqd:1},
        {fieldtype:'Column Break'},
        {fieldname:'location', fieldtype:'Data', label:__('Physical Location'), reqd:1},
        {fieldname:'dashboard_profile', fieldtype:'Link', options:'CFG Kanban Dashboard Profile', label:__('Dashboard Profile'), reqd:1,
            get_query:()=>({filters:{active:1, company:form.get_value('company'), view_type:['in',['Station Display','Plant Queue','Supervisor Sequence Control']]}})},
        {fieldname:'display_theme', fieldtype:'Select', options:'Dark\nLight', label:__('Theme'), default:'Dark'},
        {fieldtype:'Section Break', label:__('Display Options')},
        {fieldname:'display_scale', fieldtype:'Int', label:__('Text Scale (%)'), default:100},
        {fieldname:'page_seconds', fieldtype:'Int', label:__('Page Rotation (seconds)'), default:15},
        {fieldname:'stale_seconds', fieldtype:'Int', label:__('Clear Stale Data After (seconds)'), default:90},
        {fieldtype:'Column Break'},
        {fieldname:'allowed_networks', fieldtype:'Small Text', label:__('Allowed IP / CIDR Networks (one per line)')},
        {fieldname:'notes', fieldtype:'Small Text', label:__('Installation Notes')},
        {fieldname:'reason', fieldtype:'Small Text', label:__('Reason for Change / Replacement')}
    ];
    const form = new frappe.ui.FieldGroup({fields, body:formHost}); form.make();
    function select() {
        const row = devices.find(d=>d.name===form.get_value('selected_device'));
        if (!row) return;
        fields.forEach(f=>{if (row[f.fieldname]!==undefined) form.set_value(f.fieldname,row[f.fieldname]);});
        form.set_value('pairing_code','');
        form.set_value('replace_confirmed',0);
    }
    function newDisplay() {
        // Keep Company/Profile/layout defaults useful for a group of TVs, but
        // clear the identity, code and replacement intent of the previous TV.
        for (const field of ['selected_device','pairing_code','device_name','location','reason']) form.set_value(field,'');
        form.set_value('replace_confirmed',0);
        status.text(__('New Display: enter this TV’s own code, name and location. Existing displays stay paired.'));
    }
    async function refresh() {
        const result = await frappe.call('cfg_kanban.services.network_display.manager_state');
        devices = result.message.devices || [];
        status.text(result.message.enabled ? __('Displays enabled · credentials expire after 30 days; use re-pairing to rotate.') : __('Site switch is off: enable cfg_network_display_enabled after migration and HTTPS setup.'));
        listing.empty();
        const table=$('<table class="table table-bordered"><thead><tr></tr></thead><tbody></tbody></table>').appendTo(listing);
        ['Display','Company / Location','Profile','Authorization','Connection','Last Connected','Last IP'].forEach(s=>$('<th></th>').text(__(s)).appendTo(table.find('thead tr')));
        devices.forEach(row=>{
            const tr=$('<tr></tr>').appendTo(table.find('tbody'));
            [row.device_name,row.company+' / '+row.location,row.dashboard_profile,row.state,row.connection,row.last_connected||'—',row.ip||'—'].forEach(s=>$('<td></td>').text(s).appendTo(tr));
            tr.on('click',()=>{form.set_value('selected_device',row.name);select();});
        });
    }
    const actions = $('<div class="d-flex flex-wrap my-3" style="gap:8px"></div>').appendTo(host);
    async function execute(action) {
        if (busy) return;
        if (action === 'New Display') {newDisplay();return;}
        const values = form.get_values();
        if (!values) return;
        const registration = action === 'Register New Display';
        const replacement = action === 'Re-pair Existing Display';
        if (registration && values.selected_device) {
            frappe.throw(__('Choose New Display before registering another TV. Use Re-pair Existing Display only to replace that browser.'));
        }
        if ((registration || replacement) && !/^\d{6}$/.test(String(values.pairing_code || '').trim())) {
            frappe.throw(__('Enter the six-digit code currently shown on this TV.'));
        }
        if (replacement && (!values.selected_device || !values.replace_confirmed || !String(values.reason || '').trim())) {
            frappe.throw(__('Select the existing Display, check the replacement confirmation and enter a reason. Its previous browser will lose access.'));
        }
        busy = true;
        actions.find('button').prop('disabled', true);
        try {
            if (registration || replacement) {
                const result = await frappe.call({method:'cfg_kanban.services.network_display.register_display', args:{
                    pairing_code:values.pairing_code, device_name:values.device_name, company:values.company,
                    location:values.location, dashboard_profile:values.dashboard_profile,
                    settings:values, replace_device:replacement ? values.selected_device : null,
                    replace_confirmed:replacement ? 1 : 0, reason:values.reason || ''}});
                await refresh();
                form.set_value('selected_device',result.message.device);
                select();
                form.set_value('reason','');
                status.text(registration
                    ? __('Registered this TV. Choose New Display to register the next TV.')
                    : __('Existing Display re-paired. Its previous browser access was revoked.'));
            } else {
                if (!values.selected_device) frappe.throw(__('Select an existing Display first'));
                await frappe.call({method:'cfg_kanban.services.network_display.configure_display', args:{
                    device_name:values.selected_device, action, settings:values, reason:values.reason || ''}});
                await refresh();
                status.text(__('Display action recorded. The browser updates on its next refresh.'));
            }
        } finally { busy = false; actions.find('button').prop('disabled', false); }
    }
    ['New Display','Register New Display','Re-pair Existing Display','Configure','Disable','Enable','Revoke','Require Re-pair','Reload'].forEach(action=>{
        $('<button type="button" class="btn btn-default btn-sm"></button>').text(__(action)).appendTo(actions).on('click',()=>execute(action).catch(()=>{}));
    });
    page.add_inner_button(__('Refresh Displays'),()=>refresh());
    refresh();
};
