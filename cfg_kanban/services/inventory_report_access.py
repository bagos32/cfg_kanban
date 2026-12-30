"""Native, current-user read scope for Operational Inventory Balance.

Permission SQL is compiled by Frappe's native reader, never supplied by a caller.
No stock writes, user switches, mirrored-role grants or cached authorizations.
"""
import re

import frappe
from frappe.model import get_permitted_fields
from cfg_kanban.services.display_read_access import _DisplayReadQuery

REPORT = 'Kanban Operational Inventory Balance'
VIEWER = 'CFG Kanban Inventory Viewer'
HU = 'CFG Kanban Handling Unit'
DRAW = 'CFG Kanban Operation Material Draw'
FILL = 'CFG Kanban Operation Hopper Fill'
PROGRESS = 'CFG Certificate Process Progress'
RUN = 'CFG Process Certificate Run'
SET = 'CFG Process Certificate Set'
MANAGERS = {'Manufacturing User', 'Manufacturing Manager', 'Stock User', 'Stock Manager', 'System Manager'}
MR_FIELDS = ('material_run_reserved_qty', 'material_run_pending_consumed_qty', 'operational_qty', 'operational_available_qty')
FIELDS = {
    'Company': ('name',), 'Warehouse': ('name', 'company'),
    'Item': ('name', 'item_name', 'is_stock_item'), 'Bin': ('name', 'item_code', 'warehouse', 'actual_qty'),
    'UOM': ('name',), 'Batch': ('name',),
    SET: ('name', 'set_name', 'member_codes'),
    HU: ('name', 'inventory_company', 'current_warehouse', 'item_code', 'stock_uom', 'tag_kind',
         'identity_state', 'quality_state', 'process_certificate_set', 'current_qty', 'reserved_qty',
         'available_qty', 'last_reconciled_on'),
    DRAW: ('name', 'source_handling_unit', 'status', 'remaining_qty', 'used_qty', 'material_trace'),
    PROGRESS: ('name', 'company', 'item_code', 'stock_uom', 'certificate_process_run', 'result_certificate_set',
               'status', 'good_qty', 'output_tag_code', 'output_handling_unit', 'output_batch', 'source_handling_unit', 'recorded_on'),
    RUN: ('name', 'company', 'output_warehouse'),
    FILL: ('name', 'company', 'handling_unit', 'current_handling_unit', 'current_work_order', 'work_order',
           'carry_in', 'stock_uom', 'status', 'qty', 'used_qty', 'cleared_qty', 'reserved_qty',
           'source_operation', 'destination_operation', 'source_execution', 'source_material_run', 'source_progress'),
    'Work Order': ('name', 'company', 'production_item', 'status'),
    'CFG Kanban Hopper Carry In': ('name',),
    'CFG Kanban Process Execution': ('name', 'kanban_master'),
    'CFG Kanban Master': ('name', 'company', 'item_code'),
}
DETAIL_FIELDS = ('handling_unit_id', 'virtual_content', 'physical_container', 'container_reference',
                 'short_description', 'batch_no', 'expiry_date', 'inherited_certificate_data_json',
                 'movement_state', 'physical_custodian', 'source_location', 'destination_location', 'last_scan_time')
FILTERS = {'company', 'warehouse', 'item_code', 'stock_uom', 'quality_state', 'process_certificate_set',
           'operation_hopper', 'display_mode', 'inventory_control_mode', 'certificate_posting_status',
           'include_zero_balance', 'translate_data'}


def deny(message='Inventory report access is outside your permitted Company, Warehouse or source Read scope.'):
    frappe.throw(message, frappe.PermissionError)


def _column(value):
    if not re.fullmatch(r'[a-z_]+\.[a-z_]+', value):
        raise ValueError('Inventory scope columns must be server-owned identifiers')
    return value


def _filters(value):
    if isinstance(value, str):
        value = frappe.parse_json(value)
    if value is None:
        value = {}
    if not isinstance(value, dict) or set(value) - FILTERS:
        frappe.throw('Use the supported Inventory Balance filters; saved prepared results are unavailable.')
    for key, item in value.items():
        if item is not None and not isinstance(item, (str, bool, int)):
            frappe.throw('Inventory report filters must be single values, not filter operators or lists.')
        if isinstance(item, str) and len(item) > 140:
            frappe.throw('Inventory report filter is too long.')
    result = frappe._dict(value)
    for key, choices in {
        'display_mode': ('', 'Summary', 'Tag Detail'),
        'inventory_control_mode': ('', 'ERP Stock', 'Kanban Operational Inventory', 'Operation WIP'),
        'certificate_posting_status': ('', 'ERP Posted', 'Pending ERP Consolidation', 'Operation WIP'),
        'quality_state': ('', 'Released', 'Hold', 'Quarantined', 'Rejected'),
    }.items():
        if result.get(key) is not None and result[key] not in choices:
            frappe.throw('Unsupported Inventory Balance filter: ' + key)
    for key in ('include_zero_balance', 'translate_data'):
        if result.get(key) not in (None, '', 0, 1, '0', '1', False, True):
            frappe.throw('Inventory report check filters must be 0 or 1.')
        if result.get(key) not in (None, ''):
            result[key] = int(result[key])
    return result


class InventoryReadScope:
    def __init__(self, filters):
        self.user = frappe.session.user
        if not self.user or self.user == 'Guest':
            deny('Sign in with an authorized ERPNext Inventory Viewer account.')
        self.filters = _filters(filters)
        self.warnings, self.queries = set(), {}
        report = frappe.get_doc('Report', REPORT)
        if not report.is_permitted():
            deny('Your ERPNext login does not have access to this report. Employee mirrors do not grant native report access.')
        for action in ('read', 'report'):
            if not frappe.has_permission(HU, ptype=action, user=self.user):
                deny('Inventory Balance requires native Handling Unit Read and Report permission.')
        permissions = frappe.permissions.get_user_permissions(self.user)
        self.companies = set(frappe.permissions.get_allowed_docs_for_doctype(permissions.get('Company', []), HU))
        # Native get_user_permissions already expands permitted tree descendants.
        # Keep these explicit ceilings even when native document shares exist.
        self.allowed_warehouses = set(frappe.permissions.get_allowed_docs_for_doctype(permissions.get('Warehouse', []), HU))
        self.warehouse_restricted = bool(self.allowed_warehouses)
        roles = set(frappe.get_roles(self.user))
        if self.user != 'Administrator' and VIEWER in roles and not roles.intersection(MANAGERS) and not self.companies:
            deny('Configure explicit Company User Permissions for this Inventory Viewer, applicable to all documents or Handling Units.')
        self.hu_sql = self.source(HU, extra=DETAIL_FIELDS if self.filters.display_mode == 'Tag Detail' else (), required=True)
        self.source('Company', required=True)
        self.source('Warehouse', required=True)
        self.source('Item', required=True)
        self._validate_requested()

    def source(self, doctype, *, extra=(), required=False):
        key = (doctype, tuple(extra))
        if key not in self.queries:
            fields = set(FIELDS[doctype]) | set(extra)
            permitted = (set(get_permitted_fields(doctype, user=self.user, permission_type='read', ignore_virtual=True))
                         if frappe.has_permission(doctype, ptype='read', user=self.user) else set())
            if not fields.issubset(permitted):
                self.queries[key] = None
            else:
                # run=False compiles the native permission/owner/share/hook query.
                # It has no pagination truncation, stock read or caller SQL fragment.
                sql = _DisplayReadQuery(doctype, user=self.user).execute(fields=['name'], filters={},
                    user=self.user, ignore_permissions=False, run=False, order_by='', limit_page_length=0)
                if not isinstance(sql, str) or not sql.lstrip().lower().startswith('select '):
                    deny('The installed Frappe version cannot compile a permission-safe inventory query.')
                # The compiled query has literal values (no bind parameters).
                # Escape literal % once for its enclosing parameterized query.
                self.queries[key] = sql.rstrip().rstrip(';').replace('%', '%%')
        sql = self.queries[key]
        if not sql:
            if required:
                deny('Inventory report requires native Read of the requested ' + doctype + ' fields.')
            self.warnings.add('Some source data is unavailable because native Read or field permission is missing.')
        return sql

    def member(self, column, doctype, *, blank=False, extra=()):
        column = _column(column)
        sql = self.source(doctype, extra=extra)
        predicate = column + ' in (' + sql + ')' if sql else '1=0'
        return '(coalesce(' + column + ", '')='' or (" + predicate + '))' if blank else '(' + predicate + ')'

    def location(self, company, warehouse):
        company, warehouse = _column(company), _column(warehouse)
        clauses = [self.member(company, 'Company')]
        if self.companies:
            clauses.append(company + ' in (' + ','.join(frappe.db.escape(name) for name in sorted(self.companies)) + ')')
        if self.allowed_warehouses:
            clauses.append(warehouse + ' in (' + ','.join(frappe.db.escape(name) for name in sorted(self.allowed_warehouses)) + ')')
        wh = self.source('Warehouse', required=True)
        owned = "exists (select 1 from `tabWarehouse` cfg_iw where cfg_iw.name=" + warehouse + \
                ' and cfg_iw.company=' + company + ' and cfg_iw.name in (' + wh + '))'
        if not self.warehouse_restricted and not self.filters.get('warehouse'):
            owned = '(coalesce(' + warehouse + ", '')='' or " + owned + ')'
        clauses.append(owned)
        return clauses

    def posted(self, alias='hu', *, item=True):
        clauses = [alias + '.name in (' + self.hu_sql + ')', *self.location(alias + '.inventory_company', alias + '.current_warehouse')]
        if item:
            clauses += [self.member(alias + '.item_code', 'Item'), self.member(alias + '.stock_uom', 'UOM'),
                        self.member(alias + '.batch_no', 'Batch', blank=True),
                        self.member(alias + '.process_certificate_set', SET, blank=True)]
        return clauses

    def pending(self):
        return [self.member('p.name', PROGRESS), self.member('run.name', RUN),
                'p.company=run.company', *self.location('p.company', 'run.output_warehouse'),
                self.member('p.item_code', 'Item'), self.member('p.stock_uom', 'UOM'),
                self.member('p.output_batch', 'Batch', blank=True),
                self.member('p.result_certificate_set', SET, blank=True),
                self.member('p.output_handling_unit', HU, blank=True),
                self.member('p.source_handling_unit', HU, blank=True),
                "(coalesce(p.output_handling_unit,'')='' or exists (select 1 from `tabCFG Kanban Handling Unit` cfg_po "
                'where cfg_po.name=p.output_handling_unit and cfg_po.inventory_company=p.company '
                'and cfg_po.current_warehouse=run.output_warehouse))',
                "(coalesce(p.source_handling_unit,'')='' or exists (select 1 from `tabCFG Kanban Handling Unit` cfg_ps "
                'where cfg_ps.name=p.source_handling_unit and cfg_ps.inventory_company=p.company))']

    def wip(self):
        # The native schema has company on both WO and HU. Inconsistent provenance
        # is not accepted as a route into a different Company's Warehouse.
        return [self.member('fill.name', FILL), *self.posted(item=False),
                self.member('hu.name', HU, extra=('handling_unit_id', 'movement_state', 'operation_hopper_fill')),
                'fill.company=hu.inventory_company', *self.location('fill.company', 'hu.current_warehouse'),
                self.member('fill.work_order', 'Work Order'), self.member('ow.name', 'Work Order'),
                'ow.company=fill.company',
                'exists (select 1 from `tabWork Order` cfg_original_wo where cfg_original_wo.name=fill.work_order '
                'and cfg_original_wo.company=fill.company)',
                self.member('fill.carry_in', 'CFG Kanban Hopper Carry In', blank=True),
                '((' + self.member('ow.production_item', 'Item') + ') or (' +
                "coalesce(ow.production_item,'')='' and " + self.member('master.name', 'CFG Kanban Master') +
                ' and master.company=fill.company and ' + self.member('execution.name', 'CFG Kanban Process Execution') +
                ' and ' + self.member('master.item_code', 'Item') + '))', self.member('fill.stock_uom', 'UOM')]

    def _validate_requested(self):
        for name, doctype in (('company', 'Company'), ('warehouse', 'Warehouse'), ('item_code', 'Item'),
                              ('stock_uom', 'UOM'), ('process_certificate_set', SET), ('operation_hopper', HU)):
            value = self.filters.get(name)
            if value in (None, ''):
                continue
            if not isinstance(value, str):
                frappe.throw('Inventory identity filters must be text.')
            sql = self.source(doctype, required=True)
            rows = frappe.db.sql('select name from (' + sql + ') cfg_allowed where name=%s', (value,), as_dict=True)
            if (not rows or (name == 'company' and self.companies and value not in self.companies)
                    or (name == 'warehouse' and self.allowed_warehouses and value not in self.allowed_warehouses)):
                deny()
        if self.filters.get('warehouse'):
            company = frappe.db.get_value('Warehouse', self.filters.warehouse, 'company')
            if (not company or (self.companies and company not in self.companies)
                    or (self.filters.get('company') and company != self.filters.company)):
                deny()

    def finalize(self, columns, data):
        # Defence in depth: native linked-DocType matching runs BEFORE our cards
        # are calculated too. HTTP wrappers also recalculate after custom columns.
        from frappe.desk.query_report import get_filtered_data
        return get_filtered_data(HU, columns, data, self.user) if data else data

    def message(self):
        return ' '.join(sorted(self.warnings)) or None


def authorize(filters=None):
    return InventoryReadScope(filters)
