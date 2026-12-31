app_name = "cfg_kanban"
app_title = "CFG Kanban"
app_publisher = "CFG"
app_description = "Kanban process-control layer for ERPNext manufacturing"
app_email = "engineering@example.com"
app_license = "MIT"
required_apps = ["erpnext"]

app_include_css = "cfg_kanban.bundle.css"
app_include_js = [
    "/assets/cfg_kanban/js/number_input.js",
    "/assets/cfg_kanban/js/material_table_columns.js",
    "/assets/cfg_kanban/js/certificate_settlements.js",
    "/assets/cfg_kanban/js/certificate_item_barcode.js",
    "/assets/cfg_kanban/js/certificate_output_destination.js",
    "/assets/cfg_kanban/js/reservation_inspection.js",
    "/assets/cfg_kanban/js/finished_certificate_data.js",
    "/assets/cfg_kanban/js/map_defaults.js",
    "/assets/cfg_kanban/js/cfg_kanban_navigation.js",
    "cfg_kanban_field_ui.bundle.js",
]

# Planner history inherits its Trip/source access; these hooks grant no new ERP rights.
has_permission = {
    "CFG Kanban Media": "cfg_kanban.services.adhoc_task_media.native_has_permission",
    "CFG Kanban Task": "cfg_kanban.services.adhoc_tasks.native_has_permission",
    "CFG Kanban Journey Stop": "cfg_kanban.services.journey_monitoring.journey_has_permission",
    "CFG Kanban Journey ETA": "cfg_kanban.services.journey_monitoring.journey_has_permission",
    "CFG Kanban Route Artifact": "cfg_kanban.services.route_artifacts.artifact_has_permission",
    "CFG Kanban Google Application": "cfg_kanban.services.google_route_application.application_has_permission",
    "CFG Kanban Route Planning Run": "cfg_kanban.services.route_planner.run_has_permission",
    "CFG Kanban Google Preview": "cfg_kanban.services.google_route_preview.preview_has_permission",
}
permission_query_conditions = {
    "CFG Kanban Media": "cfg_kanban.services.adhoc_task_media.native_query_conditions",
    "CFG Kanban Task": "cfg_kanban.services.adhoc_tasks.native_query_conditions",
    "CFG Kanban Journey Stop": "cfg_kanban.services.journey_monitoring.timing_query_conditions",
    "CFG Kanban Journey ETA": "cfg_kanban.services.journey_monitoring.eta_query_conditions",
    "CFG Kanban Route Artifact": "cfg_kanban.services.route_artifacts.artifact_query_conditions",
    "CFG Kanban Google Application": "cfg_kanban.services.google_route_application.application_query_conditions",
    "CFG Kanban Route Planning Run": "cfg_kanban.services.route_planner.run_query_conditions",
    "CFG Kanban Google Preview": "cfg_kanban.services.google_route_preview.preview_query_conditions",
}

doctype_js = {
    "CFG Kanban Custody Item": "public/js/cfg_kanban_custody_item.js",
    "CFG Kanban Permission Bridge": "public/js/cfg_kanban_permission_bridge.js",
    "BOM": "public/js/bom.js",
    "CFG Kanban Master": "public/js/cfg_kanban_master.js",
    "CFG Kanban Dashboard Profile": "public/js/cfg_kanban_dashboard_profile.js",
    "Work Order": "public/js/work_order.js",
    "Sales Order": "public/js/sales_order.js",
    "CFG Kanban Card": "public/js/cfg_kanban_card.js",
    "CFG Kanban Signal": "public/js/cfg_kanban_signal.js",
    "CFG Kanban Process Execution": "public/js/cfg_kanban_process_execution.js",
    "CFG Kanban Cycle": "public/js/cfg_kanban_cycle.js",
    "CFG Kanban Production Cancellation": "public/js/cfg_kanban_production_cancellation.js",
    "CFG Process Certificate Type": "public/js/cfg_process_certificate_type.js",
    "CFG Process Certificate Run": "public/js/cfg_process_certificate_run.js",
    "CFG Process Certificate Recovery": "public/js/cfg_process_certificate_recovery.js",
    "CFG Kanban Handling Unit": "public/js/cfg_kanban_handling_unit.js",
    "CFG Kanban Stock Adoption": "public/js/cfg_kanban_stock_adoption.js",
    "CFG Kanban Stock Tag Reconciliation": "public/js/stock_tag_reconciliation.js",
    "CFG Kanban Tag Range Registry": "public/js/cfg_kanban_tag_range_registry.js",
    "CFG Kanban Logistics Route": "public/js/cfg_kanban_logistics_route.js",
    "CFG Kanban Customer Scan Point": "public/js/cfg_kanban_customer_scan_point.js",
    "CFG Kanban Demand": "public/js/cfg_kanban_demand.js",
    "CFG Kanban Operator Profile": "public/js/cfg_kanban_operator_profile.js",
    "CFG Kanban Employee Competency": "public/js/cfg_kanban_employee_competency.js",
    "CFG Kanban Crew Requirement Profile": "public/js/cfg_kanban_crew_requirement_profile.js",
    "CFG Kanban Workstation Crew Requirement": "public/js/cfg_kanban_workstation_crew_requirement.js",
    "CFG Kanban Crew Template": "public/js/cfg_kanban_crew_template.js",
    "CFG Kanban Task Schedule": "public/js/cfg_kanban_task_schedule.js",
    "CFG Kanban Task": "public/js/cfg_kanban_task.js",
    "CFG Kanban Process Task": "public/js/cfg_kanban_process_task.js",
    "CFG Kanban Delivery Proof": "public/js/cfg_kanban_delivery_proof.js",
    "CFG Kanban Return Case": "public/js/cfg_kanban_return_case.js",
    "CFG Kanban Media": "public/js/cfg_kanban_media.js",
    "CFG Kanban DocType Action Profile": "public/js/cfg_kanban_doctype_action_profile.js",
    "CFG Kanban DocType Action Run": "public/js/cfg_kanban_doctype_action_run.js",
    "Purchase Receipt": "public/js/purchase_receipt.js",
    "Stock Entry": "public/js/stock_entry.js",
}

doctype_list_js = {
    "CFG Kanban DocType Action Profile":
        "public/js/cfg_kanban_doctype_action_profile_list.js",
}

jinja = {
    "methods": [
        "cfg_kanban.services.printing.get_card_route",
        "cfg_kanban.services.printing.get_card_print_context",
        "cfg_kanban.services.printing.get_qr_svg",
        "cfg_kanban.services.mobile_printing.trip_stock_rows",
        "cfg_kanban.services.driver_routes.trip_vehicle_warehouse",
        "cfg_kanban.services.driver_routes.trip_driver_display",
        "cfg_kanban.services.mobile_printing.stock_tag_print_context",
        "cfg_kanban.services.delivery_note_printing.delivery_note_item_tags",
        "cfg_kanban.services.delivery_note_printing.delivery_note_acknowledgement",
        "cfg_kanban.services.printing.get_code128_svg",
        "cfg_kanban.services.media.get_print_media",
        "cfg_kanban.services.genealogy.get_genealogy_print_context",
        "cfg_kanban.services.genealogy.get_genealogy_print_html",
    ]
}

fixtures = [
    {
        "dt": "Custom Field",
        "filters": [["module", "=", "CFG Kanban"]],
    }
]

doc_events = {
    "Item": {
        "validate": "cfg_kanban.services.item_packed_weights.validate_item",
    },
    "Batch": {
        "validate": "cfg_kanban.services.batch_rotation.validate_batch_exclusion",
        "on_update": "cfg_kanban.services.batch_rotation.audit_batch_exclusion",
    },
    "BOM": {
        "validate": "cfg_kanban.integrations.bom_validation.validate_job_card_item_operations",
    },
    "CFG Kanban Cycle": {
        "after_insert": "cfg_kanban.services.process_tasks.on_cycle_created",
    },
    "CFG Kanban Process Execution": {
        "on_update": "cfg_kanban.services.dispatch.on_execution_update",
    },
    "Sales Order": {
        "validate": "cfg_kanban.services.delivery_trips.validate_sales_order_route",
        "before_update_after_submit": "cfg_kanban.services.delivery_trips.validate_sales_order_route",
        "on_submit": "cfg_kanban.integrations.sales_order_feedback.on_submit",
        "on_update_after_submit": "cfg_kanban.integrations.sales_order_feedback.on_update_after_submit",
        "on_cancel": "cfg_kanban.integrations.sales_order_feedback.on_cancel",
    },
    "Work Order": {
        "before_cancel": "cfg_kanban.services.hopper_carry_in.protect_source_cancellation",
        "before_submit": "cfg_kanban.integrations.erp_feedback.prepare_work_order",
        "on_update": "cfg_kanban.integrations.erp_feedback.on_work_order_update",
        "on_submit": "cfg_kanban.integrations.erp_feedback.on_work_order_update",
        "on_cancel": "cfg_kanban.integrations.erp_feedback.on_work_order_cancel",
    },
    "Job Card": {
        "before_validate": "cfg_kanban.services.hopper_carry_in.prepare_carry_credit_validation",
        "before_cancel": "cfg_kanban.services.hopper_carry_in.protect_source_cancellation",
        "before_submit": "cfg_kanban.services.wip_bin_loads.validate_job_card_wip_bin_submission",
        "on_update": "cfg_kanban.integrations.erp_feedback.on_job_card_update",
        "on_submit": "cfg_kanban.integrations.erp_feedback.on_job_card_update",
        "on_cancel": "cfg_kanban.integrations.erp_feedback.on_job_card_cancel",
    },
    "Stock Entry": {
        "before_cancel": ["cfg_kanban.services.production_output_topups.protect_receipt_cancellation",
                          "cfg_kanban.services.certificate_inputs.protect_source_cancellation",
                          "cfg_kanban.services.certificate_inputs.protect_repack_cancellation",
                          "cfg_kanban.services.stock_tag_reconciliation.protect_transfer_cancellation",
                          "cfg_kanban.services.hopper_carry_in.protect_source_cancellation",
                          "cfg_kanban.services.container_repacking.protect_receipt_cancellation",
                          "cfg_kanban.services.dispatch_reconciliation.protect_review_movement_cancellation",
                          "cfg_kanban.services.return_disposition.protect_owned_issue_cancel"],
        "before_validate": ["cfg_kanban.services.dispatch_recovery.protect_recovery_document_identity",
                            "cfg_kanban.integrations.erp_feedback.prepare_stock_entry",
                            "cfg_kanban.services.logistics_stock_identity.prepare_controlled_transfer"],
        "before_submit": ["cfg_kanban.services.logistics_stock_identity.validate_logistics_document",
                          "cfg_kanban.services.material_quantity_control.validate_material_variance",
                          "cfg_kanban.integrations.erp_feedback.validate_stock_entry",
                          "cfg_kanban.services.certificate_inputs.validate_repack",
                          "cfg_kanban.services.certificate_data.validate_repack_capture"],
        "on_submit": "cfg_kanban.integrations.erp_feedback.on_stock_entry_submit",
        "on_cancel": "cfg_kanban.integrations.erp_feedback.on_stock_entry_cancel",
        "on_trash": ["cfg_kanban.services.dispatch_recovery.protect_recovery_draft_delete",
                     "cfg_kanban.services.output_declarations.protect_draft_delete",
                     "cfg_kanban.services.wip_bin_loads.abandon_draft_stock_entry"],
    },
    "Delivery Note": {
        "before_submit": [
            "cfg_kanban.services.logistics_stock_identity.validate_logistics_document",
            "cfg_kanban.services.dispatch_fulfilment.validate_prepared_delivery_note",
            "cfg_kanban.services.delivery_product_scans.validate_delivery_note",
        ],
        "on_submit": "cfg_kanban.integrations.logistics_feedback.on_delivery_note_submit",
        "on_cancel": "cfg_kanban.integrations.logistics_feedback.on_delivery_note_cancel",
    },
    "Credit Note": {
        "before_submit": "cfg_kanban.services.custom_credit_notes.before_submit",
        "on_submit": "cfg_kanban.services.custom_credit_notes.on_submit",
        "before_cancel": "cfg_kanban.services.custom_credit_notes.before_cancel",
        "on_cancel": "cfg_kanban.services.custom_credit_notes.on_cancel",
    },
    "Sales Invoice": {
        "before_insert": "cfg_kanban.services.custom_credit_notes.bind_invoice",
        "before_submit": "cfg_kanban.services.custom_credit_notes.bind_invoice",
        "on_trash": "cfg_kanban.services.custom_credit_notes.invoice_draft_deleted",
        "on_submit": "cfg_kanban.integrations.return_accounting_feedback.on_submit",
        "on_cancel": "cfg_kanban.integrations.return_accounting_feedback.on_cancel",
    },
    "Purchase Order": {
        "on_submit": "cfg_kanban.integrations.purchase_feedback.on_purchase_order_submit",
    },
    "Purchase Receipt": {
        "before_cancel": "cfg_kanban.services.container_repacking.protect_receipt_cancellation",
        "before_submit": "cfg_kanban.services.logistics_stock_identity.validate_logistics_document",
        "on_submit": "cfg_kanban.integrations.purchase_feedback.on_purchase_receipt_submit",
        "on_cancel": "cfg_kanban.integrations.purchase_feedback.on_purchase_receipt_cancel",
    },
}

scheduler_events = {
    "cron": {"* * * * *": ["cfg_kanban.services.display_health.monitor_displays"]},
    "hourly": [
        "cfg_kanban.services.standalone_tasks.generate_due_tasks",
        "cfg_kanban.services.route_artifacts.cleanup_expired",
        "cfg_kanban.services.standalone_tasks.update_overdue_tasks",
        "cfg_kanban.services.inventory_threshold.evaluate_inventory_thresholds",
    ]
}

before_install = "cfg_kanban.install.before_install"
after_install = "cfg_kanban.install.after_install"
after_migrate = "cfg_kanban.install.after_migrate"

# Fresh-only inventory reports. Every other native report/file delegates unchanged.
override_whitelisted_methods = {
    'frappe.desk.query_report.run': 'cfg_kanban.services.inventory_report_routes.run',
    'frappe.desk.query_report.export_query': 'cfg_kanban.services.inventory_report_routes.export_query',
    'frappe.core.doctype.prepared_report.prepared_report.make_prepared_report': 'cfg_kanban.services.inventory_report_routes.make_prepared_report',
    'frappe.core.doctype.prepared_report.prepared_report.download_attachment': 'cfg_kanban.services.inventory_report_routes.download_attachment',
    'frappe.core.doctype.prepared_report.prepared_report.get_reports_in_queued_state': 'cfg_kanban.services.inventory_report_routes.get_reports_in_queued_state',
}
override_doctype_class = {
    'Report': 'cfg_kanban.services.inventory_report_controllers.CFGInventoryReport',
    'File': 'cfg_kanban.services.inventory_report_controllers.CFGInventoryFile',
    'Prepared Report': 'cfg_kanban.services.inventory_report_controllers.CFGInventoryPreparedReport',
}
has_permission['Prepared Report'] = 'cfg_kanban.services.inventory_report_routes.prepared_has_permission'
has_permission['File'] = 'cfg_kanban.services.inventory_report_routes.file_has_permission'
permission_query_conditions['Prepared Report'] = 'cfg_kanban.services.inventory_report_routes.prepared_query_conditions'
permission_query_conditions['File'] = 'cfg_kanban.services.inventory_report_routes.file_query_conditions'
doc_events.setdefault('Prepared Report', {})['before_insert'] = 'cfg_kanban.services.inventory_report_routes.protect_prepared'
doc_events.setdefault('File', {}).update({
    'before_insert': 'cfg_kanban.services.inventory_report_routes.protect_file',
    'validate': 'cfg_kanban.services.inventory_report_routes.protect_file',
})
doc_events.setdefault('Report', {})['validate'] = 'cfg_kanban.services.inventory_report_routes.protect_report'

# Dedicated browser displays: headers apply to success and error responses.
after_request = ["cfg_kanban.services.network_display.after_request", "cfg_kanban.services.mobile_identity.after_request", "cfg_kanban.services.genealogy.after_request"]

# Dedicated bridge identities cannot be used for interactive or API access.
auth_hooks = ["cfg_kanban.services.permission_bridge.deny_execution_user_http"]
on_login = "cfg_kanban.services.permission_bridge.deny_execution_user_login"

# Denial-only masks in the private Driver Route worker. Native ERP requests have
# no Driver context; these hooks return None and retain their original rules.
from cfg_kanban.services.driver_bridge_policy import READ_TYPES as _driver_bridge_types
for _driver_type in _driver_bridge_types:
    _existing = has_permission.get(_driver_type, [])
    has_permission[_driver_type] = ([*_existing] if isinstance(_existing, list) else [_existing]) + [
        "cfg_kanban.services.driver_bridge_permissions.has_permission"]
    _existing_query = permission_query_conditions.get(_driver_type, [])
    permission_query_conditions[_driver_type] = ([*_existing_query] if isinstance(_existing_query, list) else [_existing_query]) + [
        "cfg_kanban.services.driver_bridge_permissions.query_" + _driver_type.lower().replace(" ", "_")]
doc_events.setdefault("*", {}).update({
    "before_insert": "cfg_kanban.services.driver_bridge_permissions.validate_write",
    "validate": "cfg_kanban.services.driver_bridge_permissions.validate_write",
    "before_submit": "cfg_kanban.services.driver_bridge_permissions.validate_write",
})

# Personal mobile supplies identity only. Fixed receiving adapters gate exact receipt writes.
for _mobile_event in ('before_insert', 'validate', 'before_submit'):
    _mobile_existing = doc_events.setdefault('*', {}).get(_mobile_event, [])
    doc_events['*'][_mobile_event] = ([_mobile_existing] if isinstance(_mobile_existing, str) else list(_mobile_existing)) + [
        'cfg_kanban.services.mobile_operations.protect_receiving']

# Assignment alerts capture metadata in the Task transaction; sending is queued
# after commit and uses a separate dependency environment, never stock actions.
doc_events.setdefault("CFG Kanban Task", {})["on_update"] = "cfg_kanban.services.mobile_notifications.capture_task"
scheduler_events["cron"]["* * * * *"].append("cfg_kanban.services.mobile_notifications.dispatch_due")
scheduler_events["cron"].setdefault("*/5 * * * *", []).append("cfg_kanban.services.custody_handover.expire_due")
scheduler_events["cron"]["*/5 * * * *"].append("cfg_kanban.services.custody_assignment.expire_due")
scheduler_events["cron"]["*/5 * * * *"].append("cfg_kanban.services.certificate_deferred.sweep")

# Resource status observes an explicitly initiated operation; it starts no work.
_resource_events=doc_events.setdefault('CFG Kanban Process Execution',{})
for _resource_event in ('on_update','on_change'):
    _resource_old=_resource_events.get(_resource_event,[])
    _resource_events[_resource_event]=([_resource_old]if isinstance(_resource_old,str)else list(_resource_old))+['cfg_kanban.services.production_resources.execution_changed']

# Fixed outbound dispatch worker: denial-only fence, no browser permission grant.
for _dispatch_event in ('before_insert', 'validate', 'before_submit'):
    _dispatch_existing = doc_events.setdefault('Stock Entry', {}).get(_dispatch_event, [])
    doc_events['Stock Entry'][_dispatch_event] = ([_dispatch_existing] if isinstance(_dispatch_existing, str) else list(_dispatch_existing)) + [
        'cfg_kanban.services.dispatch_posting_bridge.protect_stock_entry']

# Fixed supplier receipt worker uses native ERP posting within its exact PO scope.
for _supplier_event in ('before_insert', 'validate', 'before_submit'):
    _existing = doc_events.setdefault('Purchase Receipt', {}).get(_supplier_event, [])
    doc_events['Purchase Receipt'][_supplier_event] = ([_existing] if isinstance(_existing, str) else list(_existing)) + [
        'cfg_kanban.services.supplier_receiving_bridge.protect_purchase_receipt']

# Supervisor Panel masks only deny extra rights inside its fixed private worker.
from cfg_kanban.services.supervisor_bridge_permissions import READ_TYPES as _supervisor_bridge_types
for _supervisor_type in _supervisor_bridge_types:
    _existing = has_permission.get(_supervisor_type, [])
    has_permission[_supervisor_type] = ([*_existing] if isinstance(_existing, list) else [_existing]) + [
        "cfg_kanban.services.supervisor_bridge_permissions.has_permission"]
    _existing = permission_query_conditions.get(_supervisor_type, [])
    permission_query_conditions[_supervisor_type] = ([*_existing] if isinstance(_existing, list) else [_existing]) + [
        "cfg_kanban.services.supervisor_bridge_permissions.query_" + _supervisor_type.lower().replace(" ", "_")]
for _supervisor_event in ('before_insert', 'validate', 'before_submit', 'before_cancel'):
    _existing = doc_events.setdefault('*', {}).get(_supervisor_event, [])
    doc_events['*'][_supervisor_event] = ([*_existing] if isinstance(_existing, list) else [_existing]) + [
        'cfg_kanban.services.supervisor_bridge_permissions.validate_write']

# Controlled unproduced short close protects native forms and floor APIs equally.
for _short_dt, _short_events in {
    'Work Order': ('validate', 'before_cancel'),
    'Job Card': ('before_validate', 'before_cancel'),
    'Stock Entry': ('before_validate', 'before_submit', 'before_cancel'),
}.items():
    for _short_event in _short_events:
        _short_existing = doc_events.setdefault(_short_dt, {}).get(_short_event, [])
        doc_events[_short_dt][_short_event] = ([_short_existing] if isinstance(_short_existing, str) else list(_short_existing)) + [
            'cfg_kanban.services.production_short_close.validate_native']


# Approved B2B ordering is opt-in and runs only after seller submission commits.
for _order_dt, _order_event, _order_hook in [
    ('Sales Order','validate','cfg_kanban.services.order_to_make.validate_sales_order'),
    ('Purchase Order','on_cancel','cfg_kanban.services.order_to_make.on_change'),
    ('Purchase Order','on_update_after_submit','cfg_kanban.services.order_to_make.on_change')]:
    _old_order = doc_events.setdefault(_order_dt, {}).get(_order_event, [])
    doc_events[_order_dt][_order_event] = ([_old_order] if isinstance(_old_order, str) else list(_old_order)) + [_order_hook]
for _order_dt, _permission_hook, _query_hook in [
    ('CFG Kanban Demand','demand_permission','demand_query'),
    ('CFG Kanban B2B Order','request_permission','request_query'),
    ('CFG Kanban Intercompany Order Policy','policy_permission','policy_query')]:
    _old_order = has_permission.get(_order_dt, [])
    has_permission[_order_dt] = ([_old_order] if isinstance(_old_order, str) else list(_old_order)) + ['cfg_kanban.services.order_to_make_access.'+_permission_hook]
    _old_order = permission_query_conditions.get(_order_dt, [])
    permission_query_conditions[_order_dt] = ([_old_order] if isinstance(_old_order, str) else list(_old_order)) + ['cfg_kanban.services.order_to_make_access.'+_query_hook]
scheduler_events['cron'].setdefault('*/5 * * * *', []).append('cfg_kanban.services.order_to_make.sweep')

for _order_dt in ('Sales Order','Purchase Order'):
    _old_order=doc_events.setdefault(_order_dt,{}).get('validate',[])
    doc_events[_order_dt]['validate']=([_old_order] if isinstance(_old_order,str) else list(_old_order))+['cfg_kanban.services.order_to_make.protect_native']
_old_order=doc_events.setdefault('CFG Kanban Handling Unit',{}).get('validate',[])
doc_events['CFG Kanban Handling Unit']['validate']=([_old_order] if isinstance(_old_order,str) else list(_old_order))+['cfg_kanban.services.exact_sales_identity.validate_tag']

_old_order=doc_events.setdefault('Customer',{}).get('validate',[])
doc_events['Customer']['validate']=([_old_order] if isinstance(_old_order,str) else list(_old_order))+['cfg_kanban.services.order_to_make.protect_customer']

_old_order=doc_events.setdefault('Work Order',{}).get('validate',[])
doc_events['Work Order']['validate']=([_old_order] if isinstance(_old_order,str) else list(_old_order))+['cfg_kanban.services.exact_sales_production.protect_work_order']

doctype_js['Customer'] = 'public/js/customer_order_to_make.js'
