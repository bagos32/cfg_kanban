frappe.query_reports["Kanban Operational Inventory Balance"] = {
	filters: [
		{ fieldname: "display_mode", label: __("Display Mode"), fieldtype: "Select",
			options: "Summary\nTag Detail", default: "Summary" },
		{ fieldname: "company", label: __("Inventory Company"), fieldtype: "Link", options: "Company" },
		{ fieldname: "warehouse", label: __("Current Warehouse"), fieldtype: "Link", options: "Warehouse",
			get_query: () => {
				const company = frappe.query_report.get_filter_value("company");
				return company ? { filters: { company } } : {};
			} },
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
        {fieldname:"operation_hopper",label:__("Operation Hopper"),fieldtype:"Link",options:"CFG Kanban Handling Unit"},
		{ fieldname: "stock_uom", label: __("Stock UOM"), fieldtype: "Link", options: "UOM" },
		{ fieldname: "inventory_control_mode", label: __("Inventory Control Mode"), fieldtype: "Select",
			options: "\nKanban Operational Inventory\nERP Stock\nOperation WIP", default: "Kanban Operational Inventory" },
		{ fieldname: "process_certificate_set", label: __("Process Certificate Set"),
			fieldtype: "Link", options: "CFG Process Certificate Set" },
		{ fieldname: "certificate_posting_status", label: __("Certificate Posting Status"),
			fieldtype: "Select", options: "\nERP Posted\nPending ERP Consolidation\nOperation WIP" },
		{ fieldname: "quality_state", label: __("Quality State"), fieldtype: "Select",
			options: "\nReleased\nHold\nQuarantined\nRejected" },
		{ fieldname: "include_zero_balance", label: __("Include Empty / Zero Balance"), fieldtype: "Check", default: 0 },
	],
	onload(report) {
        report.ignore_prepared_report = true;
        report.prepared_report = false;
        report.prepared_report_name = null;
        if (report.report_doc) report.report_doc.prepared_report = 0;
        if ((frappe.boot?.user?.can_create || []).includes("CFG Kanban Stock Tag Reconciliation")) {
            report.page.add_inner_button(__("Reconcile Stock Tags"), () => frappe.new_doc(
                "CFG Kanban Stock Tag Reconciliation", {
                    company: report.get_filter_value("company"),
                    warehouse: report.get_filter_value("warehouse"),
                    item_code: report.get_filter_value("item_code"),
                }));
        }
		report.page.add_inner_button(__("Summary View"), () => {
			report.set_filter_value("display_mode", "Summary");
			report.refresh();
		});
		report.page.wrapper
			.off("click.cfg_inventory_tag_detail")
			.on("click.cfg_inventory_tag_detail", "[data-cfg-inventory-tag-detail]", (event) => {
				event.preventDefault();
				const payload = JSON.parse(decodeURIComponent(
					$(event.currentTarget).attr("data-cfg-inventory-tag-detail")
				));
				Object.entries(payload).forEach(([fieldname, value]) => {
					report.set_filter_value(fieldname, value || "");
				});
				report.set_filter_value("display_mode", "Tag Detail");
				report.refresh();
			});
	},
	formatter(value, row, column, data, default_formatter) {
        if (data && data[column.fieldname] === null && ["erp_actual_qty", "all_active_tagged_qty",
            "untagged_erp_qty", "tagged_excess_qty", "material_run_reserved_qty",
            "material_run_pending_consumed_qty", "operational_qty", "operational_available_qty"].includes(column.fieldname)) {
            return `<span class="text-muted" title="${__("Unavailable or not applicable; review the report permission message.")}">${__("Unavailable")}</span>`;
        }
		const rendered = default_formatter(value, row, column, data);
		if (!["tag_count", "pending_tag_count"].includes(column.fieldname)
			|| !data || !Number(value)) return rendered;
		const payload = encodeURIComponent(JSON.stringify({
			company: data.company,
			warehouse: data.warehouse,
			item_code: data.item_code,
			stock_uom: data.stock_uom,
			process_certificate_set: data.process_certificate_set,
			certificate_posting_status: data.certificate_posting_status,
		}));
		return `<a href="#" data-cfg-inventory-tag-detail="${payload}" title="${__("List the exact posted or pending physical tags in this balance")}">${rendered} · ${__("View Tags")}</a>`;
	},
};
