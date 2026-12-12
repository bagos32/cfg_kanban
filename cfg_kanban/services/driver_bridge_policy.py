"""Fixed Driver Route surface; ERPNext Role names are never hardcoded here."""
from contextvars import ContextVar

ACTOR = ContextVar('cfg_driver_bridge_actor', default=None)
TRIP = 'CFG Kanban Delivery Trip'
JOB = 'CFG Kanban Driver Bridge Job'
VERSION = 'driver-bridge-v1'

# A private worker may call only these existing route APIs. The browser cannot
# turn this into a generic ERP method/document gateway.
OPERATIONS = {
 'cfg_kanban.services.driver_routes.get_driver_trip': 'read',
 'cfg_kanban.services.driver_route_actions.driver_action_context': 'read',
 'cfg_kanban.services.driver_route_actions.perform_driver_action': 'action',
 'cfg_kanban.services.driver_route_actions.reconcile_driver_action': 'reconcile',
 'cfg_kanban.services.driver_route_actions.preview_driver_collection': 'read',
 'cfg_kanban.services.driver_route_actions.preview_driver_quantities': 'read',
 'cfg_kanban.services.loose_tags.preview_open_quantities': 'read',
 'cfg_kanban.services.loose_tags.scan_loose_tag': 'write',
 'cfg_kanban.services.mobile_printing.get_mobile_print_context': 'read',
 'cfg_kanban.services.mobile_printing.get_mobile_print_job': 'read',
 'cfg_kanban.services.mobile_printing.get_driver_invoice_requirements': 'read',
 'cfg_kanban.services.delivery_note_printing.driver_signature_view_url': 'read',
 'cfg_kanban.services.google_route_application.driver_road_view': 'read',
 'cfg_kanban.services.journey_monitoring.journey_context': 'read',
 'cfg_kanban.services.journey_monitoring.request_eta': 'write',
 'cfg_kanban.services.journey_monitoring.record_stop_time': 'write',
 'cfg_kanban.services.trip_gps.driver_context': 'read',
 'cfg_kanban.services.trip_gps.source_status': 'device-read',
 'cfg_kanban.services.trip_gps.publish_position': 'device-write',
 'cfg_kanban.services.trip_gps.pause_source': 'device-write',
 'cfg_kanban.services.trip_gps.stop_source': 'device-write',
}
for name in ('list_delivery_proof_media', 'create_delivery_proof_view_url', 'get_delivery_proof_camera_stamp',
             'create_delivery_proof_upload_url', 'confirm_delivery_proof_upload', 'archive_delivery_proof_media'):
 OPERATIONS['cfg_kanban.api.media.'+name] = 'read' if name.startswith(('list_', 'get_', 'create_delivery_proof_view')) else 'write'

# Read/print hooks only DENY extra authority inside the private worker. They
# return None everywhere else, including native ERP forms, reports and REST.
READ_TYPES = frozenset((TRIP, 'Company', 'Customer', 'Address', 'Contact', 'Item', 'Warehouse', 'Employee', 'Location',
 'Batch', 'Print Format', 'Sales Order', 'Delivery Note', 'Sales Invoice', 'Credit Note', 'Stock Entry',
 'CFG Kanban Customer Scan Point', 'CFG Kanban Dispatch Plan', 'CFG Kanban Dispatch Allocation', 'CFG Kanban Delivery Allocation',
 'CFG Kanban Route Sheet', 'CFG Kanban Route Stop', 'CFG Kanban Route Change Request', 'CFG Kanban Delivery Session',
 'CFG Kanban Delivery Proof', 'CFG Kanban Delivery Outcome', 'CFG Kanban Return Case',
 'CFG Kanban Return Custody Label', 'CFG Kanban Loose Tag', 'CFG Kanban Handling Unit',
 'CFG Kanban Mobile Print Job', 'CFG Kanban Mobile Print Profile', 'CFG Kanban Media',
 'CFG Kanban Journey Stop', 'CFG Kanban Journey ETA', 'CFG Kanban Trip GPS',
 'CFG Kanban Movement Manifest', 'CFG Kanban Google Application', 'CFG Kanban Route Artifact',
 'CFG Kanban Google Preview', 'CFG Kanban Route Planner Settings'))

# Framework and controlled audit records inherit the authorised operation.
# These are not selectable business targets and are never accepted from inputs.
INTERNAL_WRITES = frozenset(('CFG Kanban Event', 'CFG ERP Command', 'CFG Kanban Exception', JOB,
 'CFG Kanban Stock Tag Quantity Ledger', 'CFG Kanban Handling Unit Quantity Ledger',
 'CFG Kanban Stop Document', 'CFG Kanban Stop Document Task', 'CFG Kanban Delivery Product Scan',
 'Version', 'Comment', 'Communication', 'Activity Log', 'Error Log', 'Notification Log',
 'File', 'Serial and Batch Bundle', 'Serial and Batch Entry', 'Stock Ledger Entry', 'GL Entry',
 'Payment Ledger Entry', 'Repost Item Valuation', 'Repost Accounting Ledger'))

# Required intent rights for db_set-based operational state changes. Native
# Insert/Save/Submit additionally run under the executor plus the denial hooks.
INTENT_RIGHTS = {
 'Start Route': (),
 'Begin Delivery': (('CFG Kanban Delivery Session','create'), ('CFG Kanban Dispatch Plan','write'),
                    ('CFG Kanban Dispatch Allocation','write'), ('CFG Kanban Delivery Allocation','create')),
 'Begin Open Sale': (('CFG Kanban Delivery Session','create'), ('CFG Kanban Dispatch Plan','write'),
                     ('CFG Kanban Delivery Allocation','create')),
 'Confirm Allocations': (('CFG Kanban Delivery Session','write'), ('CFG Kanban Delivery Allocation','write')),
 'Create Delivery Note': (('Delivery Note','create'), ('CFG Kanban Delivery Session','write')),
 'Verify Delivery Goods': (('CFG Kanban Delivery Session','write'), ('CFG Kanban Delivery Allocation','write')),
 'Open Proof': (('CFG Kanban Delivery Proof','create'), ('CFG Kanban Delivery Session','write')),
 'Submit Proof': (('CFG Kanban Delivery Proof','write'), ('CFG Kanban Delivery Session','write'), ('CFG Kanban Dispatch Plan','write')),
 'Complete Stop': (),
 'Create Sales Invoice': (('Sales Invoice','create'),),
 'Create Custody Label': (('CFG Kanban Return Custody Label','create'), ('CFG Kanban Return Case','read')),
 'Collect Old Return': (('CFG Kanban Return Case','create'),),
 'Request Route Change': (('CFG Kanban Route Change Request','create'),),
 'Request Stop Cancellation': (('CFG Kanban Route Change Request','create'),),
 'Change Route Order': (('CFG Kanban Route Sheet','write'),),
 'Cancel Route Change': (('CFG Kanban Route Change Request','write'),),
 'Decide Route Change': (('CFG Kanban Route Change Request','write'),),
 'Cancel Customer Stop': (('CFG Kanban Route Change Request','create'), ('CFG Kanban Dispatch Plan','write')),
 'Release Refused Stock': (('CFG Kanban Delivery Outcome','write'),),
 'Start GPS': (('CFG Kanban Trip GPS','write'),),
 'Release GPS': (('CFG Kanban Trip GPS','write'),),
 'Add Assistant': (),
 'Prepare Mobile Print': (('CFG Kanban Mobile Print Job','create'),),
 'Record Print Segment': (('CFG Kanban Mobile Print Job','write'),),
 'Close Mobile Print': (('CFG Kanban Mobile Print Job','write'),),
 'Run Stop Document': (),
}

# Only fields actually displayed by route listing/opening. Higher native
# permission levels on these fields must also be readable by the mirror roles.
READ_FIELDS = {
 TRIP: ('trip_title','company','driver','assistant_drivers','trip_date','expected_return_date',
        'vehicle_warehouse','state','stops','orders','dispatch_plans','route_template','region','direction',
        'google_route_application','follow_on_of','follow_on_trip','gps_auto_start','gps_publish_interval_seconds',
        'team_revision','driver_route_state','sequence_policy','planning_revision'),
 'Customer': ('customer_name',), 'Employee': ('employee_name',),
 'Item': ('item_name','stock_uom','is_stock_item'),
 'Delivery Note': ('company','customer','items','docstatus'),
 'CFG Kanban Delivery Session': ('selling_company','customer','state','delivery_note','delivery_proof'),
}


# The DTO contains these saved child values without exposing whole child documents.
# A higher permission level on a projected child field must use the parent's Role
# rights too; a Trip Read grant cannot reveal a protected customer/order field.
TRIP_CHILD_FIELDS = {
 'stops': ('stop_key','customer','site_name','customer_scan_point','customer_address','delivery_sequence',
           'stop_purpose','driver_completed_on','driver_notes','instructions','cancellation_request',
           'stop_cancelled_on','stop_cancellation_reason'),
 'orders': ('stop_key','sales_order','sales_order_item','customer_po','item_code','item_name',
            'stock_uom','is_stock_item','planned_qty'),
 'dispatch_plans': ('stop_key','sales_order','dispatch_plan','plan_purpose','plan_state'),
 'assistant_drivers': ('employee','employee_name'),
}


def list_if_enabled(frappe, operator, session, include_closed=0, start=0, page_length=30):
    # A cheap native-off probe keeps the original route path independent of the
    # private adapter, including lightweight tooling and migration contexts.
    setups = frappe.get_all('CFG Kanban Permission Bridge', filters={'enabled':1,'allow_driver_routes':1}, pluck='name')
    if not setups:
        return None
    from cfg_kanban.services.driver_bridge import list_trips
    return list_trips(operator, session, include_closed, start, page_length)


def eta_worker(function):
    from functools import wraps
    @wraps(function)
    def routed(eta_name):
        import frappe
        row=frappe.get_doc('CFG Kanban Journey ETA',eta_name)
        if not row.get('driver_bridge_job'):
            return function(eta_name)
        from cfg_kanban.services.driver_bridge import child_eta_context
        with child_eta_context(row):
            return function(eta_name)
    return routed


def requested_user(frappe):
    actor=ACTOR.get()
    return actor['session'].terminal_user if actor else frappe.session.user
