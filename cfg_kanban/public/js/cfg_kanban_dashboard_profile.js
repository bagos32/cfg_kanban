(function(){
    const defaults=[['Sales Order',12],['Customer',18],['Item',20],['Delivery Date',12],['Ordered',8],['Delivered',8],['Outstanding',10],['Production / Dispatch Supply',16]];
    function fill(frm){
        frm.clear_table('delivery_columns');
        defaults.forEach(([column,width_weight])=>frm.add_child('delivery_columns',{column,width_weight,enabled:1}));
        frm.refresh_field('delivery_columns');preview(frm);
    }
    function preview(frm){
        const target=frm.get_field('delivery_layout_preview')?.$wrapper;if(!target)return;
        target.empty();
        const rows=(frm.doc.delivery_columns||[]).filter(r=>r.enabled),total=rows.reduce((sum,r)=>sum+Math.max(1,Number(r.width_weight)||10),0);
        $('<p class="text-muted"></p>').text(__('Relative widths; the TV adapts rows per page to its screen and text size.')).appendTo(target);
        const bar=$('<div class="d-flex" style="gap:4px;min-height:50px"></div>').appendTo(target);
        rows.forEach(row=>$('<div class="border rounded p-2 small" style="min-width:0;overflow-wrap:anywhere"></div>').text(row.column||'—')
            .css('flex',Math.max(1,Number(row.width_weight)||10)+' 1 0').appendTo(bar));
        $('<small></small>').text(rows.length+' '+__('visible columns')+(total?' · '+__('weights total')+' '+total:'')).appendTo(target);
    }
    function view(frm){
        const sales=frm.doc.view_type==='Sales Order Delivery Queue';
        frm.toggle_display(['workstations','queue_depth','column_count','show_completed','default_shift'],!sales);
        if(sales && !(frm.doc.delivery_columns||[]).length)fill(frm);
        if(sales)preview(frm);
    }
    frappe.ui.form.on('CFG Kanban Dashboard Profile',{
        refresh(frm){
            view(frm);
            if(frm.doc.view_type==='Sales Order Delivery Queue')frm.add_custom_button(__('Reset Default Columns'),()=>fill(frm));
            if(frm.is_new()||!frm.doc.active)return;
            frm.add_custom_button(__('Open Saved Screen'),()=>window.open('/app/kanban-floor?profile='+encodeURIComponent(frm.doc.name),'_blank')).addClass('btn-primary');
        },
        view_type:view,
    });
    frappe.ui.form.on('CFG Kanban Dashboard Column',{
        column:preview,width_weight:preview,enabled:preview,delivery_columns_add:preview,delivery_columns_remove:preview,delivery_columns_move:preview,
    });
}());
