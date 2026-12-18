"""Permission-aware reader for the existing Supervisor Centre queue builders."""
import frappe
from frappe.utils import cint
from cfg_kanban.services import supervisor_bridge as bridge

ROOT_TYPES = frozenset((bridge.SIGNAL, 'CFG Kanban Task', 'CFG Kanban Process Task',
    'CFG Kanban DocType Action Run', 'CFG Kanban Production Cancellation',
    'CFG Kanban Exception', 'CFG Kanban Route Change Request'))


class Reader:
    def __init__(self, profile, session):
        self.profile, self.session = profile, session
        assigned = sorted({r.get('company') for r in profile.get('erp_bridge_roles') or [] if r.get('company')})
        self.companies = frappe.get_all(bridge.BRIDGE,
            filters={'enabled': 1, 'allow_supervisor_panel': 1, 'company': ['in', assigned or ['__none__']]},
            pluck='company', limit_page_length=0)
        self.setups = {}
        self.bindings = {}
        self.denied = 0

    def actor(self, doc):
        candidates = self.bindings.get((doc.doctype, doc.name), [])
        if doc.doctype in ROOT_TYPES:
            candidates = [bridge._actor(self.profile, self.session, doc, validated_identity=True, setup_cache=self.setups)]
        for actor in candidates:
            try:
                bridge.require(actor, doc.doctype, 'read', doc)
                return actor
            except frappe.PermissionError:
                continue
        bridge._deny('This related record is outside the authorised supervisor queue')

    def __call__(self, doctype, *, filters=None, fields=None, **kwargs):
        if doctype not in ROOT_TYPES | {bridge.MASTER, bridge.CYCLE, 'Item', 'Company', 'CFG Kanban Delivery Trip'}:
            bridge._deny('This record type is outside the Supervisor Centre read surface')
        if not frappe.db.table_exists(doctype):
            return []
        filters = dict(filters or {})
        meta = frappe.get_meta(doctype)
        if doctype in ROOT_TYPES and meta.get_field('company'):
            filters['company'] = ['in', self.companies or ['__none__']]
        if doctype in (bridge.SIGNAL, 'CFG Kanban Process Task'):
            masters = frappe.get_all(bridge.MASTER, filters={'company': ['in', self.companies or ['__none__']]},
                pluck='name', limit_page_length=0)
            # Queue builders supply a status filter, not an external Master ACL.
            filters['kanban_master'] = ['in', masters or ['__none__']]
        rows = frappe.get_all(doctype, filters=filters, fields=fields, **kwargs)
        result = []
        for row in rows:
            try:
                doc = frappe.get_doc(doctype, row.name)
                actor = self.actor(doc)
                bridge.require(actor, doctype, 'read', doc, fields or ())
                if doctype == 'CFG Kanban Task':
                    from cfg_kanban.services.task_access import can_view_service_task
                    if not can_view_service_task(doc, self.profile):
                        bridge._deny('Task assignment visibility is outside this Supervisor profile')
                if doctype == 'CFG Kanban Process Task' and doc.get('resource_cycle'):
                    from cfg_kanban.services.production_resources import can_access_qc_task
                    if not can_access_qc_task(doc, self.profile):
                        bridge._deny('Resource QC task is outside this Supervisor profile')
                if doctype == 'CFG Kanban Route Change Request':
                    if not (self.profile.view_all_responsibilities and self.profile.can_override
                            and self.profile.can_complete and actor['setup'].allow_driver_routes):
                        bridge._deny('Route decisions need the existing Driver Route Supervisor controls')
                    trip = frappe.get_doc('CFG Kanban Delivery Trip', doc.delivery_trip)
                    bridge.require(actor, trip.doctype, 'read', trip)
                    self.bindings.setdefault((trip.doctype, trip.name), []).append(actor)
                if doctype == 'CFG Kanban DocType Action Run':
                    task = frappe.get_doc('CFG Kanban Task', doc.source_name)
                    from cfg_kanban.services.task_access import can_view_service_task
                    if not can_view_service_task(task, self.profile):
                        bridge._deny('Task recovery is outside this Supervisor profile')
                    bridge.require(actor, task.doctype, 'read', task)
                    self.bindings.setdefault((task.doctype, task.name), []).append(actor)
                if doctype == 'CFG Kanban Exception' and doc.get('standalone_task'):
                    task = frappe.get_doc('CFG Kanban Task', doc.standalone_task)
                    from cfg_kanban.services.task_access import can_view_service_task
                    bridge.require(actor, task.doctype, 'read', task)
                    if not can_view_service_task(task, self.profile):
                        bridge._deny('Task exception is outside this Supervisor profile')
                if actor.get('master'):
                    key = (bridge.MASTER, actor['master'].name)
                    self.bindings.setdefault(key, []).append(actor)
                if doctype == bridge.SIGNAL:
                    for related, name in ((bridge.CYCLE, doc.kanban_cycle), ('Item', doc.item_code)):
                        if name:
                            self.bindings.setdefault((related, name), []).append(actor)
                result.append(row)
            except frappe.PermissionError:
                self.denied += 1
        return result


def action_centre(token, limit=100):
    profile, session = bridge._operator(token)
    from cfg_kanban.api import supervisor
    reader = Reader(profile, session)
    limit = min(500, max(1, cint(limit) or 100))
    data = {
        'signals': supervisor._signal_actions(limit, reader=reader),
        'service_verifications': supervisor._service_verifications(limit, reader=reader),
        'process_verifications': supervisor._process_verifications(limit, reader=reader),
        'action_recoveries': supervisor._doctype_action_recoveries(limit, reader=reader),
        'production_cancellations': supervisor._production_cancellations(limit, reader=reader),
        'exceptions': supervisor._open_exceptions(limit, reader=reader),
    }
    data['signals'] = [row for row in data['signals'] if row.get('company') in reader.companies]
    for row in data['signals']:
        try:
            bridge._signal_actor(profile, session, frappe.get_doc(bridge.SIGNAL, row['name']), 'Approve Signal')
            row['can_approve'] = row['can_cancel'] = True
        except frappe.PermissionError:
            row['can_approve'] = row['can_cancel'] = False
    data['route_changes'] = []
    if frappe.db.table_exists('CFG Kanban Route Change Request'):
        from cfg_kanban.services.trip_sequence import supervisor_requests
        data['route_changes'] = supervisor_requests(limit, reader=reader)
    for rows in data.values():
        for row in rows:
            row['permission_mode'] = 'Mirrored ERP Roles'
    return dict(**data, permission_mode='Mirrored ERP Roles',
        operator=dict(employee=profile.employee, employee_name=frappe.db.get_value('Employee', profile.employee, 'employee_name')),
        permissions=dict(can_approve_signals=any(r['can_approve'] for r in data['signals']),
            can_cancel_signals=any(r['can_cancel'] for r in data['signals']), can_manage_production_cancellation=False),
        counts={key: (sum(row['state'] == 'Pending' for row in rows) if key == 'route_changes' else len(rows))
            for key, rows in data.items()},
        message=('Supervisor Panel Bridge is not enabled for any assigned Company.' if not reader.companies else
            'Mirror permissions apply to this Kanban panel. ERPNext forms and setup keep native permissions.'))
