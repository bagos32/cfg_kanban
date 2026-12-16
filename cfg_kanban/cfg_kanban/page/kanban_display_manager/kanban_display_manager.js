frappe.pages['kanban-display-manager'].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __('CFG Kanban Display Manager'), single_column: true});
    const host = $('<div class="p-3 cfg-display-manager"></div>').appendTo(page.main);
    $('<p></p>').text(__('Live fleet monitoring · Online means the browser reported a fresh screen update. It does not prove the physical panel is powered on.')).appendTo(host);
    $('<p></p>').text(__('Open /kanban-display on each TV and register its own code here. No ERP login is needed on the TV.')).appendTo(host);
    const status = $('<p role="status"></p>').appendTo(host);
    const summary = $('<div class="d-flex flex-wrap my-3" style="gap:8px"></div>').appendTo(host);
    let devices = [], busy = false, polling = false, active = true, timer, offset = 0, generation = 0, selection = 0, historyPage = 0, filling = false, failures = 0, ready = false;
    const colours = {Online:'green', Offline:'red', Stale:'orange', Pending:'blue', Disabled:'gray', Revoked:'red', Expired:'red', 'Authorization Required':'orange'};
    const filterForm = new frappe.ui.FieldGroup({body:$('<div></div>').appendTo(host), fields:[
        {fieldname:'company', fieldtype:'Link', options:'Company', label:__('Primary Company'), change:filterChanged},
        {fieldname:'profile', fieldtype:'Link', options:'CFG Kanban Dashboard Profile', label:__('Profile'), change:filterChanged},
        {fieldtype:'Column Break'},
        {fieldname:'location', fieldtype:'Data', label:__('Location contains'), change:filterChanged},
        {fieldname:'status', fieldtype:'Select', options:'\n'+Object.keys(colours).join('\n'), label:__('Connection Status'), change:filterChanged}
    ]}); filterForm.make();
    const listing = $('<div class="table-responsive"></div>').appendTo(host);
    const pagination = $('<div class="d-flex flex-wrap my-2" style="gap:8px"></div>').appendTo(host);
    const previous = button('Previous Displays',pagination,()=>{offset=Math.max(0,offset-50);generation++;return refresh();});
    const next = button('Next Displays',pagination,()=>{offset+=50;generation++;return refresh();});
    $('<h4></h4>').text(__('Register or Manage a Display')).appendTo(host);
    const formHost = $('<div></div>').appendTo(host);
    const fields = [
        {fieldname:'selected_device', fieldtype:'Link', options:'CFG Kanban Display Device', label:__('Existing Display (configure or replace only)'), change:()=>{if(ready && !filling)select().catch(()=>{});}},
        {fieldname:'replace_confirmed', fieldtype:'Check', label:__('I intend to replace this existing Display browser'), default:0, description:__('Re-pairing revokes its previous browser. Leave unchecked for a new TV.')},
        {fieldname:'pairing_code', fieldtype:'Data', label:__('Six-digit Browser Code')},
        {fieldname:'device_name', fieldtype:'Data', label:__('Device Name'), reqd:1},
        {fieldname:'company', fieldtype:'Link', options:'Company', label:__('Primary Company'), reqd:1,
            description:__('Administrative owner; include it in Approved Companies.')},
        {fieldname:'approved_companies', fieldtype:'MultiSelectList', label:__('Approved Companies'),
            description:__('Explicit TV data scope, up to 8 Companies. Every source profile must fit this list. Blank on registration uses Primary Company only.'),
            get_data:txt=>frappe.db.get_link_options('Company',txt)},
        {fieldtype:'Column Break'},
        {fieldname:'location', fieldtype:'Data', label:__('Physical Location'), reqd:1},
        {fieldname:'dashboard_profile', fieldtype:'Link', options:'CFG Kanban Dashboard Profile', label:__('Dashboard Profile'), reqd:1,
            get_query:()=>({query:'cfg_kanban.services.network_display.profile_query', filters:{
                primary_company:form.get_value('company'), approved_companies:form.get_value('approved_companies') || []}})},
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
    const actions = $('<div class="d-flex flex-wrap my-3" style="gap:8px"></div>').appendTo(host);
    const historyStatus = $('<p role="status"></p>').appendTo(host);
    const history = $('<div class="table-responsive"></div>').appendTo(host);
    const historyButtons = $('<div class="d-flex flex-wrap my-2" style="gap:8px"></div>').appendTo(host);
    const historyPrevious = button('Previous History',historyButtons,()=>{historyPage=Math.max(0,historyPage-25);return loadHistory();});
    const historyNext = button('Next History',historyButtons,()=>{historyPage+=25;return loadHistory();});
    function button(label,target,fn) {
        return $('<button type="button" class="btn btn-default btn-sm"></button>').text(__(label)).appendTo(target).on('click',()=>{try{return Promise.resolve(fn()).catch(()=>{});}catch(_){return Promise.resolve();}});
    }
    function pill(target,text,colour) {
        return $('<span class="indicator-pill '+(colour || colours[text] || 'gray')+'"></span>').text(__(text)).appendTo(target);
    }
    function table(target,headings) {
        const result=$('<table class="table table-bordered"><thead><tr></tr></thead><tbody></tbody></table>').appendTo(target);
        headings.forEach(label=>$('<th></th>').text(__(label)).appendTo(result.find('thead tr')));
        return result.find('tbody');
    }
    function denied(error) {
        return [error?.exc_type,error?.responseJSON?.exc_type,error?.responseJSON?.exception].some(value=>String(value||'').includes('PermissionError'));
    }
    function choose(name) {
        filling=true;form.set_value('selected_device',name);filling=false;
        return select();
    }
    function clearSelection() {
        ++selection; history.empty(); historyStatus.text(__('Select a Display to view its history.'));
        historyPrevious.prop('disabled',true); historyNext.prop('disabled',true);
        filling=true;
        for(const field of fields) if(field.fieldname) form.set_value(field.fieldname,field.fieldtype==='MultiSelectList'?[]:(field.default ?? ''));
        filling=false;
    }
    async function select() {
        const name=form.get_value('selected_device'), ticket=++selection;
        history.empty(); historyPage=0;historyPrevious.prop('disabled',true);historyNext.prop('disabled',true);
        if(!name){historyStatus.text(__('Select a Display to view its history.'));return;}
        let row;
        try{const response=await frappe.call({method:'cfg_kanban.services.network_display.display_configuration',args:{device_name:name}});row=response.message;}
        catch(error){if(ticket===selection){if(denied(error))clearSelection();status.text(__('Could not load this Display. Check access or connectivity.'));}return;}
        if(ticket!==selection || name!==form.get_value('selected_device'))return;
        fields.forEach(f=>{if(f.fieldname!=='selected_device' && row[f.fieldname]!==undefined)form.set_value(f.fieldname,row[f.fieldname]);});
        form.set_value('pairing_code',''); form.set_value('replace_confirmed',0); form.set_value('reason','');
        await loadHistory();
    }
    async function loadHistory() {
        const name=form.get_value('selected_device'), ticket=selection, start=historyPage;
        if(!name)return;
        try {
            const response=await frappe.call({method:'cfg_kanban.services.network_display.display_history',args:{device_name:name,start}});
            if(ticket!==selection || name!==form.get_value('selected_device') || start!==historyPage || !active)return;
            history.empty();
            historyStatus.text(__('Connection and administration history')+' · '+name+' · '+__('Observed transitions are sampled each minute; brief interruptions may not appear.'));
            const body=table(history,['Time','Event / Outcome','Actor','Reason / Diagnostic']);
            (response.message.events||[]).forEach(row=>{
                const tr=$('<tr></tr>').appendTo(body), details=row.details||{};
                $('<td></td>').text(row.occurred_on||'—').appendTo(tr);
                const cell=$('<td></td>').text(row.event_type).appendTo(tr);
                if(details.to_state)pill(cell,details.to_state);
                if(details.outcome)pill(cell,details.outcome,colours[details.outcome]||'orange');
                $('<td></td>').text(row.actor||'—').appendTo(tr);
                $('<td></td>').text([row.reason,row.diagnostic].filter(Boolean).join(' · ')||'—').appendTo(tr);
            });
            if(!(response.message.events||[]).length)$('<p></p>').text(__('No history in your permitted scope.')).appendTo(history);
            historyPrevious.prop('disabled',start===0);historyNext.prop('disabled',!response.message.has_more);
        } catch(error) {
            if(ticket===selection){history.empty();if(denied(error))clearSelection();historyStatus.text(__('Display history is unavailable. Check permissions or connectivity and refresh.'));}
        }
    }
    function newDisplay() {
        ++selection; history.empty(); historyStatus.text('');
        for (const field of ['selected_device','pairing_code','device_name','location','reason']) form.set_value(field,'');
        form.set_value('replace_confirmed',0);
        // Preserve explicit Company/Profile choices when registering the next TV.
        status.text(__('New Display: enter this TV’s own code, name and location. Existing displays stay paired.'));
    }
    function filterChanged() {
        if(!ready)return;
        offset=0; generation++; clearTimeout(timer);
        if(!polling)refresh();
    }
    function schedule(seconds=15*Math.pow(2,Math.min(failures,3))) {
        clearTimeout(timer);
        if(active && !document.hidden)timer=setTimeout(()=>refresh(),seconds*1000);
    }
    async function refresh() {
        if(polling || !active || document.hidden)return;
        polling=true;
        const ticket=generation, selected=form.get_value('selected_device');
        try {
            const response=await frappe.call({method:'cfg_kanban.services.network_display.manager_state',args:{...filterForm.get_values(),start:offset,page_length:50,selected_device:selected}});
            if(!active || document.hidden || ticket!==generation)return;
            const data=response.message;failures=0;
            devices=data.devices||[];
            if(selected && selected===form.get_value('selected_device') && data.selected_accessible===false)clearSelection();
            status.text((data.enabled ? __('Live fleet · refreshes every 15 seconds') : __('Site switch is off: enable cfg_network_display_enabled after migration and HTTPS setup.'))+' · '+(data.updated_on||'')+(data.limited?' · '+__('First 2000 only; narrow Company, Profile or Location filters.'):'')+' · '+__('Matching Displays')+': '+Number(data.total_matching||0));
            summary.empty();
            const counts=data.summary||{};
            pill(summary,__('Registered')+': '+Number(counts.registered||0),'gray');
            Object.keys(colours).forEach(state=>pill(summary,__(state)+': '+Number(counts[state]||0),colours[state]));
            pill(summary,__('Credentials expiring within 7 days')+': '+Number(counts.expiring_soon||0),'orange');
            if(data.pending_unassigned!==null && data.pending_unassigned!==undefined)pill(summary,__('Unassigned browser codes')+': '+data.pending_unassigned,'blue');
            listing.empty();
            const body=table(listing,['Display / Profile','Primary Company / Location','Connection / Diagnostic','Last Server Contact','Browser Screen Update / Snapshot','Credential Expiry / Last IP']);
            devices.forEach(row=>{
                const tr=$('<tr tabindex="0" role="button"></tr>').appendTo(body);
                $('<td></td>').text(row.device_name+' · '+row.name+' / '+row.dashboard_profile).appendTo(tr);
                $('<td></td>').text(row.company+' / '+row.location).appendTo(tr);
                const connection=$('<td></td>').appendTo(tr);pill(connection,row.connection);
                $('<div class="small"></div>').text(row.diagnostic||'').appendTo(connection);
                if(row.last_error)$('<div class="small text-muted"></div>').text(__('Last diagnostic')+': '+row.last_error+' · '+(row.last_error_on||'')).appendTo(connection);
                $('<td></td>').text(row.last_connected||'—').appendTo(tr);
                $('<td></td>').text((row.last_successful_refresh||'—')+' / '+(row.last_snapshot_on||'—')).appendTo(tr);
                const expiry=$('<td></td>').text((row.credential_expiry||'—')+' / '+(row.last_ip||'—')).appendTo(tr);
                if(row.expiry_warning)pill(expiry,__('Renew within')+' '+row.credential_days_left+' '+__('days'),'orange');
                const choose=()=>{form.set_value('selected_device',row.name);};
                tr.on('click',choose).on('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();choose();}});
            });
            if(!devices.length)$('<p></p>').text(__('No Displays match your filters and read permissions.')).appendTo(listing);
            previous.prop('disabled',offset===0);next.prop('disabled',!data.has_more);
            // Polling updates health only: never overwrite an operator's unsaved setup/code.
            if(selected && selected===form.get_value('selected_device'))await loadHistory();
        } catch(error) {
            if(ticket===generation){failures++;devices=[];listing.empty();summary.empty();history.empty();if(denied(error))clearSelection();status.text(__('Fleet data is unavailable. Check permissions or connectivity, then Refresh Displays.'));}
        } finally {
            polling=false;
            if(ticket!==generation && active && !document.hidden)refresh(); else schedule();
        }
    }
    async function execute(action) {
        if (busy) return;
        if (action === 'New Display') {newDisplay();return;}
        const values = form.get_values();
        if (!values) return;
        if (!values.approved_companies?.length) values.approved_companies=[values.company];
        const registration = action === 'Register New Display';
        const replacement = action === 'Re-pair Existing Display';
        if (registration && values.selected_device)frappe.throw(__('Choose New Display before registering another TV. Use Re-pair Existing Display only to replace that browser.'));
        if ((registration || replacement) && !/^\d{6}$/.test(String(values.pairing_code || '').trim()))frappe.throw(__('Enter the six-digit code currently shown on this TV.'));
        if (replacement && (!values.selected_device || !values.replace_confirmed || !String(values.reason || '').trim()))frappe.throw(__('Select the existing Display, check the replacement confirmation and enter a reason. Its previous browser will lose access.'));
        busy = true; actions.find('button').prop('disabled', true);
        try {
            if (registration || replacement) {
                const result = await frappe.call({method:'cfg_kanban.services.network_display.register_display', args:{
                    pairing_code:values.pairing_code, device_name:values.device_name, company:values.company,
                    location:values.location, dashboard_profile:values.dashboard_profile,
                    settings:values, replace_device:replacement ? values.selected_device : null,
                    replace_confirmed:replacement ? 1 : 0, reason:values.reason || ''}});
                devices=[];await choose(result.message.device);
                status.text(registration ? __('Registered this TV. Choose New Display to register the next TV.') : __('Existing Display re-paired. Its previous browser access was revoked.'));
            } else {
                if (!values.selected_device) frappe.throw(__('Select an existing Display first'));
                await frappe.call({method:'cfg_kanban.services.network_display.configure_display', args:{device_name:values.selected_device, action, settings:values, reason:values.reason || ''}});
                devices=devices.filter(row=>row.name!==values.selected_device);await select(); status.text(__('Display action recorded. The browser updates on its next refresh.'));
            }
            generation++;await refresh();
        } finally { busy = false; actions.find('button').prop('disabled', false); }
    }
    ['New Display','Register New Display','Re-pair Existing Display','Configure','Disable','Enable','Revoke','Require Re-pair','Reload'].forEach(action=>button(action,actions,()=>execute(action)));
    page.add_inner_button(__('Refresh Displays'),()=>refresh());
    const resume=()=>{active=true;generation++;refresh();};
    const pause=()=>{active=false;generation++;clearTimeout(timer);};
    $(wrapper).on('show',resume).on('hide',pause);
    frappe.pages['kanban-display-manager'].on_page_show=resume;
    frappe.pages['kanban-display-manager'].on_page_hide=pause;
    frappe.router?.on?.('change',()=>{if(frappe.get_route()?.[0]!=='kanban-display-manager')pause();});
    const visibility=()=>{generation++;clearTimeout(timer);if(!document.hidden && active)refresh();};
    document.addEventListener('visibilitychange',visibility);
    historyPrevious.prop('disabled',true);historyNext.prop('disabled',true);
    ready=true;refresh();
};
