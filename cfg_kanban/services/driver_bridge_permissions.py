"""Additional denial gates inside a private Driver Route worker.

No hook grants native permission. Outside this exact worker context the hooks
return None and native ERP forms, lists, reports and APIs are unchanged.
"""
import frappe
from cfg_kanban.services import driver_bridge_policy as policy
from cfg_kanban.services import permission_bridge_model as roles


def current():
    return policy.ACTOR.get()


def _deny(message):
    frappe.throw(message, frappe.PermissionError)


def _private(actor):
    return (getattr(frappe.local, 'request', None) is None
            and frappe.session.user == actor['setup'].execution_user)


def _meta(doc):
    return frappe.get_meta(doc.get('parenttype') if doc.get('parenttype') else doc.doctype)


def assert_record(actor, doc):
    """Bind every checked source to the saved Trip/Company, never an input ACL."""
    trip = actor['trip']
    if doc.doctype == 'Location' and doc.get('disabled'):
        _deny('Inspection Custody Location is disabled')
    if doc.doctype == policy.TRIP and doc.name != trip.name:
        _deny('Driver bridge cannot open another Trip')
    if doc.doctype == 'Company' and doc.name != trip.company:
        _deny('Driver bridge cannot open another Company')
    if doc.doctype == 'Employee':
        team={trip.driver, actor['profile'].employee, actor.get('assistant_candidate')} | {r.employee for r in trip.get('assistant_drivers') or []}
        if doc.name not in team:
            _deny('Employee identity is outside this Trip team or lead-driver selection')
    for key in ('company', 'selling_company'):
        if doc.doctype != 'Employee' and doc.get(key) and doc.get(key) != trip.company:
            _deny('Driver source belongs to another Company')
    for key in ('office_delivery_trip', 'delivery_trip', 'driver_trip'):
        if doc.get(key) and doc.get(key) != trip.name:
            _deny('Driver source belongs to another Trip')
    plans = {r.dispatch_plan for r in trip.get('dispatch_plans') or []}
    if trip.get('open_route_plan'):
        plans.add(trip.open_route_plan)
    if doc.doctype == 'CFG Kanban Dispatch Plan' and doc.name not in plans:
        _deny('Dispatch Plan is outside this Trip')
    if doc.get('dispatch_plan') and doc.dispatch_plan not in plans:
        _deny('Driver source has a Dispatch Plan outside this Trip')
    customers = {r.customer for r in trip.get('stops') or []}
    if doc.doctype == 'Customer' and doc.name not in customers:
        _deny('Customer is outside this Trip')
    if doc.get('customer') and doc.customer not in customers:
        _deny('Driver source has a customer outside this Trip')
    if doc.doctype == 'Sales Order' and doc.name not in {r.sales_order for r in trip.get('orders') or []}:
        _deny('Sales Order is outside this Trip')
    if doc.doctype == 'CFG Kanban Customer Scan Point':
        if doc.name not in {r.customer_scan_point for r in trip.get('stops') or []}:
            _deny('Customer Site is outside this Trip')
    if doc.doctype == 'Address' and doc.name not in {r.customer_address for r in trip.get('stops') or []}:
        _deny('Customer Address is outside this Trip')
    if doc.doctype == 'CFG Kanban Media' and doc.get('reference_doctype'):
        # Native evidence APIs also verify the exact Proof/Case and media ID.
        if doc.reference_doctype not in ('CFG Kanban Delivery Proof', 'CFG Kanban Return Case'):
            _deny('This evidence type is outside Driver Route')


def require(actor, doctype, action, doc=None, fields=()):
    meta = frappe.get_meta(doctype)
    if doc is not None and doc.get('parenttype'):
        meta = _meta(doc)
    allowed_companies = frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(actor['session'].terminal_user).get('Company', []), meta.name)
    if allowed_companies and actor['trip'].company not in allowed_companies:
        _deny('Company is outside the terminal user permissions for '+meta.name)
    owner = bool(doc and doc.get('owner') == actor['session'].terminal_user)
    if not roles.allowed(meta.permissions, actor['roles'], action, is_owner=owner):
        _deny('Mirrored ERP roles do not permit '+action.title()+' on '+meta.name)
    if doc is not None:
        assert_record(actor, doc)
    for name in fields:
        field = frappe.get_meta(doctype).get_field(name)
        if field and not roles.field_allowed(meta.permissions, actor['roles'], field, action, is_owner=owner):
            _deny('Mirrored ERP roles do not permit '+action.title()+' for '+doctype+'.'+name)


def has_permission(doc, user=None, ptype=None, **kwargs):
    actor = current()
    if not actor:
        return None
    if not _private(actor):
        return False
    try:
        require(actor, doc.doctype, ptype or 'read', doc, policy.READ_FIELDS.get(doc.doctype, ()))
    except frappe.PermissionError:
        return False
    return None


def query_conditions(doctype, user=None):
    actor = current()
    if not actor:
        return None
    if not _private(actor):
        return '1=0'
    meta = frappe.get_meta(doctype)
    unconditional=roles.allowed(meta.permissions,actor['roles'],'read')
    owner_only=not unconditional and roles.allowed(meta.permissions,actor['roles'],'read',is_owner=True)
    if not (unconditional or owner_only):
        return '1=0'
    for name in policy.READ_FIELDS.get(doctype,()):
        field=meta.get_field(name)
        if field and not roles.field_allowed(meta.permissions,actor['roles'],field,'read',is_owner=owner_only):
            return '1=0'
    permitted=frappe.permissions.get_allowed_docs_for_doctype(
        frappe.permissions.get_user_permissions(actor['session'].terminal_user).get('Company',[]),doctype)
    if permitted and actor['trip'].company not in permitted:
        return '1=0'
    conditions=[]
    if owner_only:
        conditions.append('`tab'+doctype+'`.`owner`='+frappe.db.escape(actor['session'].terminal_user))
    key = 'company' if meta.get_field('company') else 'selling_company' if meta.get_field('selling_company') else None
    if key:
        same_company='`tab'+doctype+'`.`'+key+'`='+frappe.db.escape(actor['trip'].company)
        if doctype == 'Location':
            # Existing direct intake permits an active shared Location without
            # a Company; other-Company locations remain excluded.
            column='`tabLocation`.`'+key+'`'
            conditions.append('('+same_company+' or '+column+"='' or "+column+' is null)')
        else:
            conditions.append(same_company)
    if doctype in ('Company',policy.TRIP):
        conditions.append('`tab'+doctype+'`.`name`='+frappe.db.escape(actor['trip'].company if doctype=='Company' else actor['trip'].name))
    return ' and '.join(conditions) or None



def _unchecked_native_default(field, value):
    """An omitted restricted Check is filled with zero by native insert().

    Only accept the unchanged disabled default on new documents. This grants no
    field Read, enabled value, non-Check value or later edit permission.
    """
    return (field.fieldtype == 'Check' and field.get('default') in (None, '', 0, '0')
            and value in (0, '0', False))


def validate_write(doc, method=None):
    actor = current()
    if not actor:
        return
    if not _private(actor):
        _deny('Driver bridge context is valid only in its private worker')
    parent = doc.get('parenttype') or doc.doctype
    if parent in policy.INTERNAL_WRITES:
        return
    if parent == 'Location':
        _deny('Driver Route can select an inspection Location but cannot create or change it')
    if actor.get('read_only'):
        _deny('A Driver Route read cannot post or change a business document')
    if parent not in policy.READ_TYPES:
        _deny('This document cannot be written through Driver Route')
    action = 'submit' if method == 'before_submit' else 'create' if doc.is_new() else 'write'
    if doc.get('parenttype') and frappe.db.exists(doc.parenttype, doc.get('parent')):
        action = 'write'
    if method == 'before_insert' and hasattr(doc, 'owner'):
        doc.owner = actor['session'].terminal_user
    require(actor, doc.doctype, action, doc)
    # Controlled native services may use ignore_permissions for internal records.
    # It must never enlarge the private executor's reviewed target authority.
    target = frappe.get_doc(doc.parenttype, doc.parent) if doc.get('parenttype') else doc
    if not frappe.has_permission(target.doctype, action, doc=target, user=actor['setup'].execution_user):
        _deny('The private execution user cannot '+action+' this Driver document')
    if action == 'submit':
        require(actor, doc.doctype, 'write', doc)
    meta = frappe.get_meta(doc.doctype)
    before = doc.get_doc_before_save()
    for field in meta.fields:
        if int(field.get('permlevel') or 0) and (not before or doc.get(field.fieldname) != before.get(field.fieldname)):
            if doc.get(field.fieldname) not in (None, ''):
                if action == 'create' and _unchecked_native_default(field, doc.get(field.fieldname)):
                    continue
                require(actor, doc.doctype, 'create' if action == 'create' else 'write', doc, [field.fieldname])


# Each native query hook is bound to one explicit DocType; no caller-selected SQL.
for _doctype in policy.READ_TYPES:
    def _bound(user=None, _name=_doctype):
        return query_conditions(_name, user)
    globals()['query_'+_doctype.lower().replace(' ', '_')] = _bound


def require_trip_projection(actor):
    trip=actor['trip'];meta=frappe.get_meta(policy.TRIP)
    owner=trip.get('owner')==actor['session'].terminal_user
    for table,names in policy.TRIP_CHILD_FIELDS.items():
        field=meta.get_field(table)
        if not field or field.fieldtype!='Table':continue
        child=frappe.get_meta(field.options)
        for name in names:
            value=child.get_field(name)
            if value and not roles.field_allowed(meta.permissions,actor['roles'],value,'read',is_owner=owner):
                _deny('Mirrored roles cannot read projected Trip field '+table+'.'+name)
