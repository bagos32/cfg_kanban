/* Shared allowlisted list-view configuration; operational actions live elsewhere. */
(function(){
    const listViews=['Sales Order Delivery Queue','Service Task Floor','Process Synchronization Board','Stock Balance'];
    function table(frm){return frm.doc.view_type==='Stock Balance'?'stock_columns':frm.doc.view_type==='Process Synchronization Board'?'sync_columns':frm.doc.view_type==='Service Task Floor'?'service_columns':'delivery_columns';}
    async function catalogue(frm){
        const view=frm.doc.view_type;
        const response=await frappe.call({method:'cfg_kanban.api.dashboard.get_view_columns',args:{view_type:view}});
        return response.message;
    }
    async function fill(frm,info){
        const view=frm.doc.view_type;info=info||await catalogue(frm);if(frm.doc.view_type!==view)return;
        const name=table(frm),labels=Object.fromEntries(info.columns.map(row=>[row.key,row.label]));
        frm.clear_table(name);
        info.defaults.forEach(([key,width_weight])=>frm.add_child(name,{column:labels[key],width_weight,enabled:1,alignment:'Auto',display_format:'Auto'}));
        frm.refresh_field(name);preview(frm);
    }
    function preview(frm){
        const stock=frm.doc.view_type==='Stock Balance',service=frm.doc.view_type==='Service Task Floor',target=frm.get_field(stock?'stock_layout_preview':service?'service_layout_preview':'delivery_layout_preview')?.$wrapper;if(!target)return;
        target.empty();
        const rows=(frm.doc[table(frm)]||[]).filter(r=>r.enabled);
        $('<p class="text-muted"></p>').text(__(stock?'Drag rows to order columns; Show controls visibility. Company Balances expands to the ordered Stock Companies and shares its width between them. Safety Stock is the Item threshold, once per row, compared with Combined On Hand.':'Relative widths; the TV adapts rows per page to its screen and text size. Edit each column row for alignment and format.')).appendTo(target);
        const bar=$('<div class="d-flex" style="gap:4px;min-height:50px"></div>').appendTo(target);
        rows.forEach(row=>$('<div class="border rounded p-2 small" style="min-width:0;overflow-wrap:anywhere"></div>').text(row.column||'—')
            .css('flex',Math.max(1,Number(row.width_weight)||10)+' 1 0').appendTo(bar));
        $('<small></small>').text(rows.length+' '+__('visible columns')).appendTo(target);
    }
    async function view(frm){
        const type=frm.doc.view_type,sequence=type==='Profile Sequence',stock=type==='Stock Balance',sync=type==='Process Synchronization Board',service=type==='Service Task Floor',list=listViews.includes(type);
        frm.toggle_display('show_output_followups',['Station Display','Plant Queue','Supervisor Sequence Control'].includes(type));
        frm.toggle_display(['workstations','queue_depth','column_count','show_completed'],!list&&!stock&&!sequence);
        frm.toggle_display(['refresh_interval_seconds','show_statistics','show_alerts'],!sequence);
        frm.toggle_display('default_shift',service?frm.doc.service_completed_retention==='Current Shift':!list&&!stock&&!sequence);
        frm.toggle_display(['production_line','warehouse','customer','company'],!service&&!sync&&!stock&&!sequence);
        frm.toggle_display('item_group',!service&&!sync&&!sequence);
        if((service||sync||stock||sequence)&&frm.doc.access_mode!=='Read Only')await frm.set_value('access_mode','Read Only');
        frm.toggle_enable('access_mode',!service&&!sync&&!stock&&!sequence);
        if(!list)return;
        const request=(frm.__cfg_list_request||0)+1;frm.__cfg_list_request=request;
        const info=await catalogue(frm);if(frm.doc.view_type!==type||frm.__cfg_list_request!==request)return;
        frm.fields_dict[table(frm)]?.grid.update_docfield_property('column','options',info.columns.map(row=>row.label).join('\n'));
        if(service){
            frm.toggle_enable('service_assigned_supervisor',Boolean(info.assigned_supervisor_field));
            frm.set_df_property('service_assigned_supervisor','description',info.assigned_supervisor_field?'Uses the actual Task Employee assignment.':'Not Configured: this Task schema has no supervisor assignment. Publisher and verifier are not substitutes.');
            frm.set_df_property('service_status','options',['All',...info.statuses].join('\n'));
            frm.set_df_property('service_priority','options',['All',...info.priorities].join('\n'));
        }
        if(!(frm.doc[table(frm)]||[]).length)await fill(frm,info);
        preview(frm);
    }
    frappe.ui.form.on('CFG Kanban Dashboard Profile',{
        setup(frm){
            frm.set_query('dashboard_profile','sequence_entries',()=>({filters:{active:1,view_type:['!=','Profile Sequence'],name:['!=',frm.doc.name||'__new__']}}));
            frm.set_query('stock_items',()=>({filters:{is_stock_item:1,disabled:0}}));
            frm.set_query('company','stock_warehouses',()=>({filters:{name:['in',(frm.doc.stock_companies||[]).map(r=>r.company).filter(Boolean)]}}));
            frm.set_query('warehouse','stock_warehouses',(doc,cdt,cdn)=>({filters:{company:locals[cdt][cdn].company||'__none__',is_group:0,disabled:0,warehouse_type:['!=','Transit']}}));
        },
        refresh(frm){
            view(frm).catch(error=>frappe.msgprint(error.message||__('Could not load approved Dashboard columns.')));
            if(listViews.includes(frm.doc.view_type))frm.add_custom_button(__('Reset Default Columns'),()=>fill(frm));
            if(frm.doc.view_type==='Process Synchronization Board')frm.add_custom_button(__('Load Pilot Status Rules'),async()=>{
                const info=await catalogue(frm);if(frm.doc.view_type!=='Process Synchronization Board')return;
                frm.clear_table('sync_rules');for(const rule of info.rules)frm.add_child('sync_rules',rule);frm.refresh_field('sync_rules');
            });
            if(frm.is_new()||!frm.doc.active)return;
            frm.add_custom_button(__('Open Saved Screen'),()=>window.open('/app/kanban-floor?profile='+encodeURIComponent(frm.doc.name),'_blank')).addClass('btn-primary');
        },
        async view_type(frm){if(frm.doc.view_type==='Process Synchronization Board')await frm.set_value('refresh_interval_seconds',5);return view(frm);}, service_completed_retention:view,
    });
    frappe.ui.form.on('CFG Kanban Dashboard Column',{
        column:preview,width_weight:preview,enabled:preview,alignment:preview,display_format:preview,
        delivery_columns_add:preview,delivery_columns_remove:preview,delivery_columns_move:preview,
        service_columns_add:preview,service_columns_remove:preview,service_columns_move:preview,
        sync_columns_add:preview,sync_columns_remove:preview,sync_columns_move:preview,
        stock_columns_add:preview,stock_columns_remove:preview,stock_columns_move:preview,
    });
}());
