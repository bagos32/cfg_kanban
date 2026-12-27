frappe.ui.form.on("CFG Kanban Card", {
	setup(frm) {
        frm.set_query("material_run_data_certificate_type",()=>({filters:{active:1,docstatus:1}}));
		frm.set_query("operation", () => ({
			query: "cfg_kanban.api.form_queries.master_operations",
			filters: { kanban_master: frm.doc.kanban_master || "" },
		}));
		frm.set_query("doctype_action_profile", () => ({
			filters: { enabled: 1, validation_status: "Valid" },
		}));
		frm.set_query("crew_requirement_profile", () => ({
			filters: { active: 1, docstatus: 1 },
		}));
		frm.set_query("owner_job_code", () => ({ filters: { active: 1 } }));
		frm.set_query("job_code", "job_role_requirements", () => ({ filters: { active: 1 } }));
		frm.set_query("authority_role", "job_role_requirements", () => ({ filters: { active: 1 } }));
		frm.set_query("skill", "job_role_requirements", () => ({ filters: { active: 1 } }));
	},
	kanban_master(frm) {
		frm.set_value("operation", null);
		if (!frm.doc.kanban_master) {
			refresh_owner_policy_visibility(frm);
			return;
		}
		frappe.db.get_value("CFG Kanban Master", frm.doc.kanban_master,
			["item_code", "stock_uom", "replenishment_qty", "source_warehouse", "destination_warehouse", "control_type"])
			.then(async ({ message }) => {
				const stock_control = ["Purchase Replenishment", "Transfer", "Withdrawal"].includes(message.control_type);
				refresh_owner_policy_visibility(frm, message.control_type);
				if (stock_control && !["Physical Unit Card", "Physical Batch Card"].includes(frm.doc.card_type)) {
					await frm.set_value("card_type", "Physical Batch Card");
					frappe.show_alert({
						message: __("{0} uses a physical stock-control card; Task Schedule is not required.", [message.control_type]),
						indicator: "blue",
					});
				}
				return frm.set_value({
				item_code: message.item_code,
				stock_uom: message.stock_uom,
				kanban_qty: frm.doc.kanban_qty || message.replenishment_qty,
				source_warehouse: message.source_warehouse,
				destination_warehouse: message.destination_warehouse,
				current_warehouse: frm.doc.current_warehouse || message.destination_warehouse,
				});
			});
	},
    material_run_data_input: cfg_material_run_scan_choices,
    material_run_data_certificate_type: cfg_material_run_scan_choices,
	operation(frm) {
		if (!frm.doc.kanban_master || !frm.doc.operation) {
			frm.set_value({ workstation: null, handoff_mode: null });
			return;
		}
		frappe.call({ method: "cfg_kanban.api.form_queries.operation_profile_context", args: {
			kanban_master: frm.doc.kanban_master, operation: frm.doc.operation,
		} }).then(({ message }) => {
			const values = message || {};
			if (frm.doc.card_type !== "Station Kanban") values.workstation = null;
			frm.set_value(values);
		});
	},
	card_type(frm) {
		const production = ["Physical Unit Card", "Physical Batch Card", "Process Kanban", "Station Kanban"].includes(frm.doc.card_type);
        if(!production && frm.doc.material_run_data_input === "Normal and CMD")frm.set_value("material_run_data_input","Normal Flow");
		const required = ["Process Kanban", "Station Kanban"].includes(frm.doc.card_type);
		frm.set_df_property("kanban_master", "reqd", production);
		frm.set_df_property("kanban_qty", "reqd", production);
		frm.set_df_property("operation", "reqd", required);
		if (frm.doc.card_type !== "Station Kanban" && frm.doc.workstation) {
			frm.set_value("workstation", null);
		}
		if (!["Process Kanban", "Station Kanban"].includes(frm.doc.card_type) &&
			frm.doc.crew_requirement_profile) {
			frm.set_value("crew_requirement_profile", null);
		}
		if (frm.doc.card_type !== "Task Card" && frm.doc.task_schedule) {
			frm.set_value("task_schedule", null);
		}
		if (frm.doc.card_type !== "DocType Action Card" && frm.doc.doctype_action_profile) {
			frm.set_value("doctype_action_profile", null);
		}
		if (!production && frm.doc.kanban_master) {
			frappe.show_alert({
				message: __("Permanent identity and DocType Action cards do not use a Kanban Master. Select a physical card for stock control."),
				indicator: "orange",
			});
		}
		if (!production && frm.doc.enforce_job_owner) {
			frm.set_value({ enforce_job_owner: 0, owner_job_code: null });
		}
		if (!production && (frm.doc.job_role_requirements || []).length) {
			frm.clear_table("job_role_requirements");
			frm.refresh_field("job_role_requirements");
		}
		if (frm.doc.card_type !== "Workstation Queue Card" && frm.doc.queue_company) {
			frm.set_value("queue_company", null);
		}
		refresh_owner_policy_visibility(frm);
		refresh_signal_approval_policy(frm);
	},
	refresh(frm) {
		frm.trigger("card_type");
		refresh_owner_policy_visibility(frm);
		if (frm.is_new()) return;
        if(frm.doc.material_run_data_input === "Normal and CMD" && frm.doc.material_run_data_certificate_type)cfg_material_run_scan_choices(frm);
		if(frm.doc.adhoc_enabled)frm.add_custom_button(__("Check Voice Runtime"),async()=>{const result=await frappe.call({method:"cfg_kanban.services.task_voice.inspect_runtime"});frappe.msgprint(__("Voice decoder ready: {0}; isolated: {1}",[result.message.decoder_version,result.message.isolated]));});
		frm.add_custom_button(__("Open Operator Console"), () => {
			frappe.set_route("kanban-operator");
		});
		const master_backed = Boolean(frm.doc.kanban_master);
		if (master_backed) {
			frm.add_custom_button(__("Print Card with QR"), () => cfg_card_print(frm,
				"CFG Kanban Operational Card"));
			frm.add_custom_button(__("Print Standard Card"), () => cfg_card_print(frm,
				"CFG Kanban Standard Card"), __("Print Kanban"));
			frm.add_custom_button(__("Print Operational Card"), () => cfg_card_print(frm,
				"CFG Kanban Operational Card"), __("Print Kanban"));
		}
		if (frm.doc.card_type === "Location Card" && frm.doc.location_purpose === "General Service Point") {
			frm.add_custom_button(__("Print General Service Location Card"), () => cfg_card_print(frm,
				"CFG General Service Location Card"), __("Print Kanban"));
		}
		if (frm.doc.card_type === "Location Card" && frm.doc.location_purpose === "Take & Return Home Point") {
			frm.add_custom_button(__("Print Home Point QR"), () => cfg_card_print(frm,
				"CFG General Service Location Card"), __("Print Kanban"));
			frm.add_custom_button(__("Open Logistics Panel"), () => frappe.set_route("kanban-logistics"));
		}
		if (frm.doc.card_type === "Location Card" && frm.doc.location_purpose === "Supplier Receiving") {
			frm.add_custom_button(__("Print Supplier Receiving Location Card"), () => cfg_card_print(frm,
				"CFG Supplier Receiving Location Card"), __("Print Kanban"));
			frm.add_custom_button(__("Open Logistics Panel"), () => frappe.set_route("kanban-logistics"));
		}
		if (frm.doc.card_type === "Location Card" && frm.doc.location_purpose === "Warehouse Operations") {
			frm.add_custom_button(__("Print Warehouse Operations Card"), () => cfg_card_print(frm,
				"CFG Warehouse Operations Card"), __("Print Kanban"));
			frm.add_custom_button(__("Open Logistics Panel"), () => frappe.set_route("kanban-logistics"));
		}
		if (frm.doc.card_type === "Location Card" && frm.doc.location_purpose === "Dispatch Operations") {
			frm.add_custom_button(__("Print Dispatch Operations Card"), () => cfg_card_print(frm,
				"CFG Dispatch Operations Card"), __("Print Kanban"));
			frm.add_custom_button(__("Open Logistics Panel"), () => frappe.set_route("kanban-logistics"));
		}
		if (frm.doc.card_type === "Workstation Queue Card") {
			frm.add_custom_button(__("Print Workstation Queue Card"), () => cfg_card_print(frm,
				"CFG Workstation Queue Card"), __("Print Kanban"));
			frm.add_custom_button(__("Open Production Operator Panel"), () => frappe.set_route("kanban-operator"));
		}
		if (frm.doc.card_type === "DocType Action Card") {
			frm.add_custom_button(__("Print DocType Action Card"), () => cfg_card_print(frm,
				"CFG DocType Action Card"), __("Print Kanban"));
		}
		if (frm.doc.active) {
			frm.add_custom_button(__("Replace Card Identity"), () => cfg_replace_card(frm),
				__("Card Identity"));
		}
		if (frm.doc.current_state === "Available" && !frm.doc.active_cycle && frm.doc.active &&
			["Physical Unit Card", "Physical Batch Card"].includes(frm.doc.card_type)) {
			frm.add_custom_button(__("Consume / Trigger"), async () => {
				await frappe.call({ method: "cfg_kanban.api.scan.scan", args: {
					token: frm.doc.qr_code, action: "consume", event_token: frappe.utils.get_random(16),
					operator_session_token: localStorage.getItem("cfg_kanban_operator_session"),
				}, freeze: true });
				frappe.show_alert({ message: __("Kanban signal created"), indicator: "green" });
				frm.reload_doc();
			}, __("Kanban Actions"));
		}
	},
});

async function cfg_material_run_scan_choices(frm) {
    if(frm.doc.material_run_data_input !== "Normal and CMD" || !frm.doc.material_run_data_certificate_type)return;
    if(frm.is_new())return frappe.msgprint(__("Save the Card with Normal Flow first, then configure its scan commands."));
    const card=frm.doc.name,type=frm.doc.material_run_data_certificate_type;
    const response=await frappe.call({method:"cfg_kanban.services.material_run_scan_data.configuration_options",args:{card_name:card,certificate_type:type}});
    if(frm.doc.name!==card || frm.doc.material_run_data_certificate_type!==type || frm.doc.material_run_data_input!=="Normal and CMD")return;
    const fields=response.message.fields || [];
    for(const [name,allowed,preferred] of [
        ["material_run_data_boundary_field",fields.filter(field=>["Data","Integer"].includes(field.data_type)),"first_output_serial"],
        ["material_run_data_expiry_field",fields.filter(field=>field.data_type==="Date" && field.value_scope==="Shared Value"),"printed_expiry"]]){
        const options=allowed.map(field=>field.field_key);
        frm.set_df_property(name,"options",["",...options].join("\n"));
        if(!options.includes(frm.doc[name]))await frm.set_value(name,options.includes(preferred)?preferred:"");
    }
}

async function refresh_owner_policy_visibility(frm, known_control_type = null) {
	const production_card = ["Physical Unit Card", "Physical Batch Card", "Process Kanban", "Station Kanban"]
		.includes(frm.doc.card_type);
	let control_type = known_control_type;
	if (!control_type && frm.doc.kanban_master) {
		const response = await frappe.db.get_value("CFG Kanban Master", frm.doc.kanban_master, "control_type");
		control_type = response?.message?.control_type;
	}
	const supported = Boolean(production_card && control_type === "Production");
	frm.toggle_display(["certificate_item_barcode_section", "certificate_print_variant", "certificate_item_barcode_allowlist"],
		production_card && control_type === "Certificate Process");
	const barcode_setup = frappe.session?.user === "Administrator" ||
		["System Manager", "Manufacturing Manager", "Stock Manager", "Purchase Manager", "CFG Kanban System Maintenance"]
			.some(role => (frappe.user_roles || []).includes(role));
	for (const name of ["certificate_print_variant", "certificate_item_barcode_allowlist"]) {
		frm.set_df_property(name, "read_only", !barcode_setup);
	}
	frm.toggle_display([
		"job_owner_policy_section", "enforce_job_owner", "owner_job_code",
		"job_role_requirement_section", "job_role_requirements",
	], supported);
}

async function cfg_card_print(frm, format) {
	let reason = null;
	if (frm.doc.print_count) {
		reason = await new Promise((resolve) => frappe.prompt([
			{ fieldname: "reason", label: __("Reason for reprint"), fieldtype: "Small Text", reqd: 1 },
		], (values) => resolve(values.reason), __("Reprint Control"), __("Continue")));
	}
	await frappe.call({ method: "cfg_kanban.services.printing.record_print", args: {
		doctype: frm.doctype, name: frm.doc.name, print_format: format, reason,
	} });
	await frm.reload_doc();
	window.open(`/printview?doctype=${encodeURIComponent(frm.doctype)}&name=${encodeURIComponent(frm.doc.name)}` +
		`&format=${encodeURIComponent(format)}&no_letterhead=1`, "_blank");
}

function cfg_replace_card(frm) {
	frappe.prompt([
		{ fieldname: "new_card_number", label: __("New Card Number"), fieldtype: "Data", reqd: 1 },
		{ fieldname: "reason", label: __("Replacement Reason"), fieldtype: "Small Text", reqd: 1 },
	], async (values) => {
		const response = await frappe.call({ method: "cfg_kanban.services.printing.replace_card", args: {
			card_name: frm.doc.name, new_card_number: values.new_card_number, reason: values.reason,
		}, freeze: true });
		frappe.set_route("Form", "CFG Kanban Card", response.message.new_card);
	}, __("Replace Reusable Kanban Card"), __("Create Replacement"));
}

function refresh_signal_approval_policy(frm) {
    const physical = ["Physical Unit Card", "Physical Batch Card"].includes(frm.doc.card_type);
    if (!physical && frm.doc.signal_approval_policy && frm.doc.signal_approval_policy !== "Inherit Master / Settings") {
        frm.set_value("signal_approval_policy", "Inherit Master / Settings");
    }
    const roles = ["CFG Kanban System Maintenance", "System Manager", "Manufacturing Manager", "Purchase Manager", "Stock Manager"];
    const manager = frappe.session.user === "Administrator" || roles.some(role => (frappe.user_roles || []).includes(role));
    frm.set_df_property("signal_approval_policy", "read_only", !manager || Boolean(frm.doc.active_cycle));
}
