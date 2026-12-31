frappe.ui.form.on("Sales Order", {
	setup(frm) {
		if (frm.fields_dict.cfg_delivery_route) frm.set_query("cfg_delivery_route", () => ({ filters: [
			["CFG Kanban Route Template", "active", "=", 1],
			["CFG Kanban Route Template", "company", "=", frm.doc.company],
			["CFG Kanban Route Template Stop", "customer", "=", frm.doc.customer],
		] }));
	},
	refresh(frm) {
		if (!frm.is_new() && frm.doc.cfg_delivery_route) {
			frm.add_custom_button(__("Open Route Inbox"), () =>
				frappe.set_route("Form", "CFG Kanban Route Template", frm.doc.cfg_delivery_route));
		}
		if (frm.doc.docstatus !== 1) return;
		frm.add_custom_button(__("Evaluate Kanban Demand"), async () => {
			const response = await frappe.call({ method: "cfg_kanban.services.sales_demand.evaluate_order",
				args: { sales_order: frm.doc.name }, freeze: true,
				freeze_message: __("Evaluating Kanban demand...") });
			const created = (response.message || []).filter((row) => row.status === "Waiting Approval").length;
			frappe.show_alert({ message: __("Kanban evaluation complete: {0} proposal(s) waiting approval", [created]),
				indicator: created ? "orange" : "green" });
			frappe.set_route("List", "CFG Kanban Demand", { sales_order: frm.doc.name });
		}, __("Create"));
	},
});


// Back-to-back ordering changes no production scanner or hands-free handlers.
frappe.ui.form.on('Sales Order', {
    async customer(frm) {
        if (!frm.doc.customer || !frm.doc.company || frm.doc.docstatus || frm.doc.cfg_b2b_origin === 'Manufacturer Target') return;
        const customer = frm.doc.customer;
        const r = await frappe.call({method: 'cfg_kanban.services.order_to_make.defaults', args: {customer, company: frm.doc.company}});
        if (frm.doc.customer !== customer) return;
        const apply = async () => {
            const old = frm.doc.cfg_fulfilment_mode;
            await frm.set_value('cfg_fulfilment_mode', r.message.mode);
            await frm.set_value('cfg_b2b_policy', r.message.policy || '');
            for (const row of frm.doc.items || []) {
                if (!row.cfg_fulfilment_mode) row.cfg_fulfilment_mode = r.message.mode;
            }
            frm.refresh_field('items');
        };
        if (frm.doc.cfg_fulfilment_mode) frappe.confirm(__('Apply this Customer’s fulfilment defaults? Deliberate line overrides are retained.'), apply);
        else await apply();
    },
    refresh(frm) {
        if (!frm.doc.cfg_b2b_request) return;
        frm.add_custom_button(__('View Order Progress'), async () => {
            const r = await frappe.call({method:'cfg_kanban.services.order_to_make.progress',args:{request_name:frm.doc.cfg_b2b_request}});
            const d = r.message;
            frappe.msgprint({title:__('Back-to-Back Order'),message:frappe.utils.escape_html(
                [d.status, d.purchase_order ? 'Internal PO: '+d.purchase_order : '', d.sales_order ? 'Manufacturer SO: '+d.sales_order : '', d.message].filter(Boolean).join(' · '))});
        });
        if (frm.doc.cfg_b2b_origin === 'Manufacturer Target' || frm.doc.docstatus !== 1) return;
        const action = (label, method) => frm.add_custom_button(__(label), () => {
            frappe.prompt([{fieldname:'reason',label:__('Reason'),fieldtype:'Small Text',reqd:1}], async values => {
                await frappe.call({method:'cfg_kanban.services.order_to_make.'+method,args:{request_name:frm.doc.cfg_b2b_request,reason:values.reason},freeze:true});
                await frm.reload_doc();
            },__(label));
        },__('Back-to-Back'));
        if (['Pending','Pending Setup','Failed','Demand Pending'].includes(frm.doc.cfg_b2b_status)) action('Retry Order Automation','retry');
        if (['Pending','Pending Setup','Failed'].includes(frm.doc.cfg_b2b_status)) action('Cancel Pending Automation','cancel_pending');
        if (frm.doc.cfg_b2b_status === 'Needs Reconciliation' && frappe.user.has_role(['Manufacturing Manager','System Manager'])) {
            action('Resume Reconciled Amendment','reconcile_amendment');
            action('Verify Restored Order Contracts','resume_reconciled');
        }
    }
});
