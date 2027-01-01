"""Current native or Employee-bound authority for fixed genealogy reads only.

No user switches, stock actions, HTTP permission grants or terminal-role unions.
Private topology reads are root-bound; every emitted business field is checked here.
"""
import frappe
from frappe.model import get_permitted_fields
from frappe.utils import getdate, get_datetime, now_datetime

from cfg_kanban.services import permission_bridge_model as permissions

HU = 'CFG Kanban Handling Unit'
STOCK_ROLE = 'CFG Kanban Stock User'
DRIVER_ROLE = 'CFG Driver Route Operator'
READ_ROLES = frozenset((STOCK_ROLE, DRIVER_ROLE))
MANAGERS = frozenset(('Manufacturing Manager', 'Stock Manager', 'System Manager'))
QUALIFYING = MANAGERS | READ_ROLES
BASE_READ_ROLES = frozenset(('All', 'Desk User'))
BRIDGE = 'CFG Kanban Permission Bridge'
STANDARD = frozenset(('name', 'owner', 'creation', 'modified', 'docstatus', 'doctype'))
COMPANY_FIELDS = ('company', 'inventory_company', 'selling_company')
READ_TYPES = (HU, 'CFG Kanban Handling Unit Quantity Ledger', 'CFG Kanban Material Trace',
    'CFG Kanban Container Content', 'CFG Kanban Handling Unit Serial', 'CFG Kanban Movement Manifest',
    'CFG Kanban Delivery Allocation', 'CFG Kanban Delivery Session', 'CFG Process Certificate Set',
    'CFG Process Certificate Type', 'CFG Process Certificate', 'CFG Process Certificate Run',
    'CFG Certificate Input', 'CFG Certificate Output', 'CFG Certificate Process Progress',
    'CFG Kanban Process Execution', 'CFG Kanban Operation Material Run', 'CFG Kanban Operation Material Draw',
    'CFG Kanban Operation Progress', 'CFG Kanban Output Declaration', 'Company', 'Warehouse', 'Item', 'Batch', 'UOM')


def deny(message='This stock identity is unavailable or outside your current genealogy permissions.'):
    frappe.throw(message, frappe.PermissionError)


def identity_text(value, label='Stock identity'):
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        frappe.throw(label + ' must be one scanned identity.')
    return value.strip()


class Reader:
    def __init__(self, token=None, *, profile=None, session=None, genealogy=True, touch_activity=False):
        self.genealogy = genealogy
        self.profile, self.session = profile, session
        self.user = session.terminal_user if session else frappe.session.user
        if not self.user or self.user == 'Guest':
            deny('Sign in before opening Material Genealogy.')
        if not frappe.db.get_value('User', self.user, 'enabled'):
            deny('The ERP login is disabled.')
        self.native_roles = set(frappe.get_roles(self.user))
        self.terminal = 'Kanban Terminal' in self.native_roles
        enabled = set(frappe.get_all('Role', filters={'name': ['in', sorted(self.native_roles)], 'disabled': 0},
                                    pluck='name', limit_page_length=0))
        self.native_roles.intersection_update(enabled)
        if genealogy and self.terminal and self.profile is None:
            from cfg_kanban.services.operator_auth import require_operator
            self.profile, self.session = require_operator(token, touch_activity=touch_activity)
        if self.profile is not None:
            p, s = self.profile, self.session
            if (not s or not p.active or not s.active or s.development_proxy or not p.employee
                    or p.employee != s.employee or p.name != s.operator_profile or s.terminal_user != self.user
                    or not s.expires_on or get_datetime(s.expires_on) <= now_datetime()
                    or frappe.db.get_value('Employee', p.employee, 'status') != 'Active'):
                deny('Scan a current active Employee operator QR for genealogy.')
        elif genealogy:
            if self.user != 'Administrator' and not self.native_roles.intersection(QUALIFYING):
                deny('Material Genealogy requires CFG Kanban Stock User, CFG Driver Route Operator or existing native manager access.')
        self.up = frappe.permissions.get_user_permissions(self.user)
        self.companies = self.allowed_values('Company', HU)
        if (genealogy and not self.terminal and self.user != 'Administrator'
                and not self.native_roles.intersection(MANAGERS) and not self.companies):
            deny('Configure explicit Company User Permissions for this genealogy user.')
        self.metadata, self.documents, self.fields, self.setups, self.role_cache = {}, {}, {}, {}, {}
        self.notices = set()
        self.assignments = self.profile.get('erp_bridge_roles') or [] if self.profile else []
        names = sorted({row.erp_role for row in self.assignments if row.erp_role})
        self.active_roles = set(frappe.get_all('Role', filters={'name': ['in', names], 'disabled': 0},
            pluck='name', limit_page_length=0)) if names else set()

    @property
    def mode(self):
        return 'Mirrored ERP Roles' if self.terminal and self.genealogy else 'Native ERP User'

    def meta(self, doctype):
        if doctype not in self.metadata:
            self.metadata[doctype] = frappe.get_meta(doctype)
        return self.metadata[doctype]

    def doc(self, doctype, name):
        if not name:
            return None
        key = (doctype, name)
        if key not in self.documents:
            self.documents[key] = frappe.get_doc(doctype, name) if frappe.db.exists(doctype, name) else None
        return self.documents[key]

    def allowed_values(self, field_doctype, target):
        return set(frappe.permissions.get_allowed_docs_for_doctype(self.up.get(field_doctype, []), target))

    def values_allowed(self, field_doctype, values, target=HU):
        allowed = self.allowed_values(field_doctype, target)
        return not allowed or all(value in allowed for value in values if value)

    def company(self, company, target=HU):
        return bool(company and (not self.companies or company in self.companies)
                    and self.values_allowed('Company', [company], target))

    def location(self, company, warehouse, target=HU):
        if not self.company(company, target):
            return False
        for dt in (HU, target):
            allowed = self.allowed_values('Warehouse', dt)
            if allowed and (not warehouse or warehouse not in allowed):
                return False
        if warehouse and frappe.db.get_value('Warehouse', warehouse, 'company') != company:
            return False
        return True

    def context(self, unit):
        context = {'company': unit.inventory_company, 'operation': unit.get('current_operation'),
                   'workstation': None, 'responsibility': None}
        if context['operation'] and unit.get('kanban_cycle'):
            matches = frappe.get_all('CFG Kanban Process Execution', filters={
                'kanban_cycle': unit.kanban_cycle, 'operation': context['operation']},
                fields=['workstation'], limit_page_length=2)
            if len(matches) == 1:
                context['workstation'] = matches[0].workstation
        return context

    def selected(self, company, context=None):
        context = dict(context or {}, company=company)
        key = permissions.fingerprint(context)
        if key not in self.role_cache:
            self.role_cache[key] = permissions.selected_roles(self.assignments, context, self.active_roles, getdate())
        return self.role_cache[key]

    def setup(self, company):
        if company not in self.setups:
            name = frappe.db.get_value(BRIDGE, {'company': company, 'enabled': 1}, 'name')
            setup = self.doc(BRIDGE, name) if name else None
            executor = self.doc('User', setup.execution_user) if setup else None
            if (not executor or not executor.enabled or executor.user_type != 'System User'
                    or executor.name in ('Administrator', 'Guest', self.user)):
                setup = None
            self.setups[company] = setup
        return self.setups[company]

    def authority(self, company, context=None):
        """Return (native read user, mirrored roles or None). Never fall back after mirror denial."""
        if not self.company(company):
            return None, None
        if self.profile is None:
            return self.user, None
        if self.genealogy:
            roles = self.selected(company, context)
            setup = self.setup(company)
            if not (set(roles).intersection(QUALIFYING) and setup and setup.get('allow_material_genealogy')):
                return None, None
            return setup.execution_user, self.mirrored_read_roles(roles)
        # Existing logistics native reads remain Employee-Company bounded. A
        # configured matching mirror is never supplemented by terminal stock roles.
        roles = self.selected(company, context)
        if roles:
            setup = self.setup(company)
            return (setup.execution_user, self.mirrored_read_roles(roles)) if setup else (None, None)
        if self.terminal and self.assignments:
            return None, None
        from cfg_kanban.services.adhoc_tasks import company_allowed
        return (self.user, None) if company_allowed(self.profile, company) else (None, None)

    def mirrored_read_roles(self, roles):
        """Keep authenticated baseline Read, never terminal business authority.

        Frappe grants common master Read through All/Desk User. Both are native
        login entitlements, not assignable mirror roles. Add them only AFTER a
        current scoped mirror is selected; they cannot qualify genealogy, fill
        a missing Company mapping, or supply native Stock/Manager roles. The
        private executor's own document/field Read remains an independent gate.
        """
        return sorted(set(roles) | (self.native_roles & BASE_READ_ROLES))

    def permitted_fields(self, doctype, user, parenttype=None):
        key = (doctype, user, parenttype)
        if key not in self.fields:
            self.fields[key] = set(get_permitted_fields(doctype, parenttype=parenttype, user=user,
                permission_type='read', ignore_virtual=True)) | STANDARD
        return self.fields[key]

    def readable(self, doctype, row, company, context=None, *, parent=None):
        if not row or not self.company(company, doctype):
            return False
        if any(row.get(key) and row.get(key) != company for key in COMPANY_FIELDS):
            return False
        user, roles = self.authority(company, context)
        if not user:
            return False
        doc = self.doc(doctype, row.name)
        if doc is None:
            return False
        multiparty = bool(doc.get('source_company') or doc.get('destination_company'))
        for definition in self.meta(doctype).fields:
            if definition.fieldtype == 'Link' and definition.options == 'Warehouse' and not multiparty:
                value = doc.get(definition.fieldname)
                if value and not self.location(company, value, doctype):
                    return False
            if definition.fieldtype == 'Link' and definition.options in ('Item', 'Batch', 'UOM'):
                value = doc.get(definition.fieldname)
                if value and (not self.values_allowed(definition.options, [value], HU)
                        or not self.values_allowed(definition.options, [value], doctype)):
                    return False
        check_doc = parent or doc
        if parent and doc.get('parent') != parent.name:
            return False
        check_dt = check_doc.doctype
        if not frappe.has_permission(check_dt, ptype='read', doc=check_doc, user=user):
            return False
        if parent:
            table = self.meta(check_dt).get_field(doc.get('parentfield'))
            if not table or table.options != doctype:
                return False
            if user != 'Administrator' and not permissions.field_allowed(self.meta(check_dt).permissions,
                    frappe.get_roles(user), table, 'read', is_owner=check_doc.get('owner') == user):
                return False
            if roles is not None and not permissions.field_allowed(self.meta(check_dt).permissions,
                    roles, table, 'read', is_owner=check_doc.get('owner') == self.user):
                return False
        if roles is not None and not permissions.allowed(self.meta(check_dt).permissions, roles, 'read',
                is_owner=check_doc.get('owner') == self.user):
            return False
        return True

    def field(self, doctype, row, company, field, context=None, *, parent=None):
        user, roles = self.authority(company, context)
        if not user or field not in self.permitted_fields(doctype, user, parent.doctype if parent else None):
            return False
        if roles is None:
            return True
        check_doc = parent or row
        if field in STANDARD:
            return permissions.allowed(self.meta(check_doc.doctype).permissions, roles, 'read',
                                       is_owner=check_doc.get('owner') == self.user)
        definition = self.meta(doctype).get_field(field)
        return bool(definition and permissions.field_allowed(self.meta(check_doc.doctype).permissions,
            roles, definition, 'read', is_owner=check_doc.get('owner') == self.user))

    def project(self, doctype, row, company, fields, context=None, *, parent=None):
        if not self.readable(doctype, row, company, context, parent=parent):
            self.notices.add('Some source evidence is restricted by current Company, document or field permissions.')
            return None
        return {key: row.get(key) for key in fields if self.field(doctype, row, company, key, context, parent=parent)}

    def unit(self, unit, *, required=False):
        context = self.context(unit)
        good = self.location(unit.inventory_company, unit.current_warehouse)
        good = good and self.values_allowed(HU, [unit.name])
        if self.profile and self.genealogy:
            for table, key in (('allowed_operations', 'operation'), ('allowed_workstations', 'workstation')):
                allowed = {row.get(key) for row in self.profile.get(table) or [] if row.get(key)}
                good = good and (not allowed or context.get(key) in allowed)
        good = good and self.readable(HU, unit, unit.inventory_company, context)
        essential = ('name', 'handling_unit_id', 'inventory_company', 'current_warehouse', 'item_code')
        good = good and all(self.field(HU, unit, unit.inventory_company, field, context) for field in essential)
        for key, dt in (('inventory_company', 'Company'), ('current_warehouse', 'Warehouse'),
                        ('item_code', 'Item'), ('batch_no', 'Batch'), ('stock_uom', 'UOM')):
            value = unit.get(key)
            if not value:
                continue
            good = good and self.values_allowed(dt, [value])
            master = self.doc(dt, value)
            good = good and bool(master and self.readable(dt, master, unit.inventory_company, context))
        if required and not good:
            if not self.genealogy:
                deny('This stock identity is unavailable or outside your current Logistics read permissions.')
            deny()
        return bool(good)

    def node(self, name):
        row = frappe.db.get_value(HU, name, ['name', 'inventory_company', 'current_warehouse',
            'current_operation', 'kanban_cycle'], as_dict=True)
        if not row or not self.location(row.inventory_company, row.current_warehouse):
            return None
        if not self.authority(row.inventory_company, self.context(row))[0]:
            return None
        unit = self.doc(HU, name)
        return unit if unit and self.unit(unit) else None

    def reference(self, doctype, name, company, context=None):
        """Source-link labels are projected by callers. Form opening is always native."""
        if not name or doctype not in REFERENCE_TYPES:
            return None
        doc = self.doc(doctype, name)
        owners = [doc.get(key) for key in (*COMPANY_FIELDS, 'source_company', 'destination_company') if doc and doc.get(key)]
        owning_company = company if company in owners else next(iter(owners), company)
        target_context = dict(context or {}, company=owning_company)
        if (not self.company(owning_company) or not self.authority(owning_company, target_context)[0]
                or (doctype == HU and doc and not self.unit(doc))):
            return dict(restricted=True, label='Restricted reference', can_open=False)
        if not doc:
            return dict(restricted=True, label='Unavailable reference', can_open=False)
        allowed = self.readable(doctype, doc, owning_company, target_context)
        can_open = bool(allowed and not self.terminal and
            frappe.has_permission(doctype, ptype='read', doc=doc, user=self.user))
        return dict(doctype=doctype, name=name, can_open=can_open, reference_only=not allowed)

    def public(self):
        return {'permission_mode': self.mode, 'operator_required': self.terminal,
                'employee': self.profile.employee if self.profile else None, 'erp_user': self.user}

    def binding(self):
        from cfg_kanban.services.operator_auth import _terminal_browser_hash
        return permissions.fingerprint(dict(user=self.user, browser=_terminal_browser_hash(),
            session=self.session.name if self.session else None))

    def scope_stamp(self):
        """Invalidation marker only, never an authorization grant or result cache."""
        definitions = {}
        for dt in READ_TYPES:
            if frappe.db.exists('DocType', dt):
                meta = self.meta(dt)
                definitions[dt] = dict(permissions=[{key: row.get(key) for key in
                    ('role', 'permlevel', 'if_owner', 'read')} for row in meta.permissions],
                    fields=[(field.fieldname, field.get('permlevel') or 0) for field in meta.fields])
        companies = {row.company for row in self.assignments if row.company}
        setups = [{key: row.get(key) for key in ('company', 'enabled', 'allow_material_genealogy', 'execution_user', 'modified')}
            for row in frappe.get_all(BRIDGE, filters={'company': ['in', sorted(companies)]},
                fields=['company', 'enabled', 'allow_material_genealogy', 'execution_user', 'modified'], limit_page_length=0)] if companies else []
        mappings = [{key: row.get(key) for key in ('erp_role', 'company', 'operation', 'workstation',
                    'responsibility', 'effective_from', 'effective_until')} for row in self.assignments]
        constraints = {key: [dict(row) if isinstance(row, dict) else row.as_dict() for row in self.profile.get(key) or []]
            for key in ('allowed_operations', 'allowed_workstations')} if self.profile else {}
        executors = {row['execution_user'] for row in setups if row.get('execution_user')}
        executor_scope = {user: dict(roles=frappe.get_roles(user), permissions=frappe.permissions.get_user_permissions(user),
            enabled=frappe.db.get_value('User', user, 'enabled')) for user in executors}
        return permissions.fingerprint(dict(binding=self.binding(), native=sorted(self.native_roles),
            active_mirrors=sorted(self.active_roles), definitions=definitions, user_permissions=self.up,
            mappings=mappings, setups=setups, constraints=constraints, executor_scope=executor_scope))


REFERENCE_TYPES = frozenset((HU, 'Stock Entry', 'Work Order', 'Job Card', 'Purchase Receipt', 'Delivery Note',
    'CFG Kanban Cycle', 'CFG Kanban Material Trace', 'CFG Kanban Movement Manifest',
    'CFG Kanban Delivery Session', 'CFG Process Certificate', 'CFG Process Certificate Set', 'CFG Process Certificate Type',
    'CFG Process Certificate Run', 'CFG Kanban Operation Material Run', 'CFG Kanban Output Declaration'))


def assert_logistics_stock_read(unit, profile, session):
    """Called only after the existing logistics operator authentication."""
    reader = Reader(profile=profile, session=session, genealogy=False)
    reader.unit(unit, required=True)
    return reader


def logistics_pending_output(scan, reader):
    """Preserve the Logistics pending-tag view after authorizing its saved scope."""
    from cfg_kanban.services.output_declarations import pending_identity
    pending = pending_identity(scan)
    if not pending:
        return None
    dt = 'CFG Kanban Output Declaration'
    row = reader.doc(dt, pending['name'])
    if not row or not reader.location(row.company, row.warehouse, dt):
        return None
    context = {'company': row.company}
    data = reader.project(dt, row, row.company, ('name', 'work_order', 'item_code', 'stock_uom',
        'qty', 'workstation', 'status', 'tag_code', 'container_code'), context)
    if data and data.get('work_order'):
        ref = reader.reference('Work Order', data['work_order'], row.company, context)
        if not ref or ref.get('restricted'):
            data.pop('work_order', None)
    return data
