frappe.ui.form.on("CFG Kanban Signal", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (["Waiting Approval", "Validated", "Failed"].includes(frm.doc.status)) {
			const purchase = frm.doc.signal_type === "Purchase Replenishment";
			const transfer = frm.doc.signal_type === "Transfer Replenishment";
			const label = purchase ? __("Approve Purchase Replenishment") : transfer ?
				__("Approve Internal Transfer") : __("Approve and Create Work Order");
			frm.add_custom_button(label, () => {
			frappe.confirm(purchase
				? __("Approve this purchase signal? The Kanban Master controls whether processing stops at Material Request, Draft Purchase Order, or Submitted Purchase Order.")
				: transfer ? __("Approve this internal Warehouse replenishment and release it to the Logistics Operator Panel?")
				: __("Approve this signal and send its Work Order command to ERPNext?"), async () => {
				const response = await frappe.call({ method: "cfg_kanban.api.operator.approve_signal",
					args: { signal_name: frm.doc.name }, freeze: true,
					freeze_message: purchase ? __("Running controlled purchase execution...") : transfer ?
						__("Releasing internal transfer...") : __("Creating Work Order...") });
				if (purchase) window.cfg_purchase_feedback.show(response.message);
				else frappe.show_alert({ message: transfer ? __("Internal transfer released") : __("Work Order created"), indicator: "green" });
				frm.reload_doc();
			});
			}).addClass("btn-primary");
		}
		if (frm.doc.status !== "Cancelled" &&
			(frappe.user.has_role("Manufacturing Manager") || frappe.user.has_role("Purchase Manager") || frappe.user.has_role("System Manager"))) {
			if (frm.doc.signal_type === "Production Replenishment" && frm.doc.kanban_cycle &&
				(frappe.user.has_role("Manufacturing Manager") || frappe.user.has_role("System Manager"))) {
				frm.add_custom_button(__("Controlled Production Cancellation"), () =>
					request_controlled_production_cancellation(frm.doc.kanban_cycle), __("Actions"));
			}
			frm.add_custom_button(__("Safe Cancel (No Activity)"), () => {
				const dialog = new frappe.ui.Dialog({
					title: __("Cancel Kanban Signal"),
					fields: [{ fieldname: "reason", label: __("Cancellation Reason"),
						fieldtype: "Small Text", reqd: 1 }],
					primary_action_label: __("Cancel Signal and Roll Back"),
					primary_action: async (values) => {
						await frappe.call({ method: "cfg_kanban.api.operator.cancel_signal",
							args: { signal_name: frm.doc.name, reason: values.reason },
							freeze: true, freeze_message: __("Checking and rolling back...") });
						dialog.hide();
						frappe.show_alert({ message: __("Signal cancelled and safe records rolled back"), indicator: "green" });
						await frm.reload_doc();
					},
				});
				dialog.show();
			}, __("Actions"));
		}
	},
});

async function request_controlled_production_cancellation(cycle_name) {
	const preview = (await frappe.call({
		method: "cfg_kanban.services.production_cancellation.preview_production_cancellation",
		args: { cycle_name }, freeze: true,
		freeze_message: __("Assessing production dependencies..."),
	})).message || {};
	if (preview.existing_cancellation) {
		frappe.set_route("Form", "CFG Kanban Production Cancellation", preview.existing_cancellation);
		return;
	}
	const dialog = new frappe.ui.Dialog({
		title: __("Controlled Production Cancellation"),
		fields: [
			{ fieldname: "warning", fieldtype: "HTML", options:
				`<div class="alert alert-warning"><strong>${__("Production will be frozen immediately.")}</strong><br>${__("ERPNext and physical records must then be reversed and reconciled before the Card can be released.")}</div>` },
			{ fieldname: "reason_category", label: __("Reason Category"), fieldtype: "Select",
				options: ["Mistaken Release", "Demand Withdrawn", "Material or Quality Issue",
					"Equipment or Capacity Issue", "Duplicate Production", "Other"], reqd: 1 },
			{ fieldname: "reason", label: __("Detailed Reason"), fieldtype: "Small Text", reqd: 1 },
		],
		primary_action_label: __("Freeze Production"),
		primary_action: async (values) => {
			const result = await frappe.call({
				method: "cfg_kanban.services.production_cancellation.request_production_cancellation",
				args: { cycle_name, ...values }, freeze: true,
				freeze_message: __("Freezing production..."),
			});
			dialog.hide();
			frappe.set_route("Form", "CFG Kanban Production Cancellation", result.message.name);
		},
	});
	dialog.show();
}
