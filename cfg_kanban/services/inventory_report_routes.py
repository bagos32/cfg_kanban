"""Fresh-only native report adapters; unrelated reports delegate unchanged."""
from contextvars import ContextVar

import frappe
from cfg_kanban.services.inventory_report_access import REPORT, HU, deny

PRIVACY_REPAIR = ContextVar('cfg_inventory_cache_privacy_repair', default=False)
READ_ONLY_MESSAGE = 'Inventory Balance uses fresh authorized results. Saved prepared results are retained for audit and cannot be opened or downloaded.'
OVERRIDES = {
    'frappe.desk.query_report.run': 'cfg_kanban.services.inventory_report_routes.run',
    'frappe.desk.query_report.export_query': 'cfg_kanban.services.inventory_report_routes.export_query',
    'frappe.core.doctype.prepared_report.prepared_report.make_prepared_report': 'cfg_kanban.services.inventory_report_routes.make_prepared_report',
    'frappe.core.doctype.prepared_report.prepared_report.download_attachment': 'cfg_kanban.services.inventory_report_routes.download_attachment',
    'frappe.core.doctype.prepared_report.prepared_report.get_reports_in_queued_state': 'cfg_kanban.services.inventory_report_routes.get_reports_in_queued_state',
}


def _delegate(method, native):
    configured = (frappe.get_hooks('override_whitelisted_methods') or {}).get(method, [])
    configured = [configured] if isinstance(configured, str) else list(configured)
    previous = [path for path in configured if path != OVERRIDES[method]]
    return frappe.get_attr(previous[-1]) if previous else native


def is_inventory_report(name):
    seen = set()
    for _ in range(12):
        if name == REPORT:
            return True
        if not isinstance(name, str) or not name or name in seen:
            return False
        seen.add(name)
        record = frappe.db.get_value('Report', name, ['name', 'report_type', 'reference_report'], as_dict=True)
        # MariaDB can resolve a differently cased/trailing-space spelling of a
        # name. Classify the stored identity rather than trusting the URL text.
        if record and record.name == REPORT:
            return True
        if not record or record.report_type != 'Custom Report':
            return False
        name = record.reference_report
    deny('The saved report reference chain is too deep; review its setup.')


def protected_prepared(name):
    return bool(name and is_inventory_report(frappe.db.get_value('Prepared Report', name, 'report_name')))


def protected_file(doc):
    parent = doc.get('attached_to_doctype')
    if isinstance(parent, str) and parent.strip().casefold() == 'prepared report' and protected_prepared(doc.get('attached_to_name')):
        return True
    # A duplicate File alias must not expose the same saved bytes under a new
    # parent. These are metadata-only checks; no saved inventory is loaded.
    for key in ('file_url', 'content_hash'):
        if doc.get(key):
            aliases = frappe.get_all('File', filters={key: doc.get(key), 'attached_to_doctype': 'Prepared Report'},
                                    fields=['attached_to_name'], limit_page_length=0)
            if any(protected_prepared(row.attached_to_name) for row in aliases):
                return True
    return False


def require_current_user(user=None):
    if frappe.session.user in (None, '', 'Guest') or (user and user != frappe.session.user):
        deny('Inventory Balance must use the authenticated ERPNext user, not another filtering username.')


def _validate_columns(columns):
    if not columns:
        return
    if isinstance(columns, str):
        columns = frappe.parse_json(columns)
    if not isinstance(columns, list):
        deny('Inventory report columns must be the approved report columns.')
    from cfg_kanban.cfg_kanban.report.kanban_operational_inventory_balance import kanban_operational_inventory_balance as provider
    approved = {row['fieldname']: row for row in provider._columns() + provider._tag_detail_columns()}
    for column in columns:
        if (not isinstance(column, dict) or column.get('link_field') or column.get('doctype')
                or column.get('fieldname') not in approved
                or any(key in column and column[key] != approved[column['fieldname']].get(key)
                       for key in ('fieldtype', 'options'))):
            deny('Only the canonical Inventory Balance columns can be selected or reordered.')


@frappe.whitelist()
def run(report_name, filters=None, user=None, ignore_prepared_report=False, custom_columns=None,
        is_tree=False, parent_field=None, are_default_filters=True):
    from frappe.desk import query_report as native
    if not is_inventory_report(report_name):
        return _delegate('frappe.desk.query_report.run', native.run)(report_name, filters=filters, user=user, ignore_prepared_report=ignore_prepared_report,
            custom_columns=custom_columns, is_tree=is_tree, parent_field=parent_field, are_default_filters=are_default_filters)
    require_current_user(user)
    # Resolve native Report/Custom Role gates first; get_report_doc also resolves
    # saved default filters/columns. Saved metadata is not an authorization grant.
    report = native.get_report_doc(report_name)
    _validate_columns(custom_columns)
    _validate_columns(report.get('custom_columns'))
    parsed = frappe.parse_json(filters) if isinstance(filters, str) else ({} if filters is None else filters)
    if not isinstance(parsed, dict):
        frappe.throw('Inventory report filters must be an object.')
    if parsed.get('prepared_report_name'):
        deny(READ_ONLY_MESSAGE)
    parsed.pop('prepared_report_name', None)
    result = native.run(report_name, filters=parsed, user=frappe.session.user, ignore_prepared_report=True,
        custom_columns=custom_columns, is_tree=is_tree, parent_field=parent_field, are_default_filters=are_default_filters)
    if result.get('prepared_report'):
        deny(READ_ONLY_MESSAGE)
    # Native custom-column filtering can further narrow rows. Recompute cards
    # after that final native pass too, rather than reusing pre-filter totals.
    from cfg_kanban.cfg_kanban.report.kanban_operational_inventory_balance import kanban_operational_inventory_balance as provider
    active_filters = result.get('custom_filters') or parsed
    detail = active_filters.get('display_mode') == 'Tag Detail'
    result['report_summary'] = (provider._tag_detail_summary if detail else provider._summary)(result.get('result') or [])
    result['prepared_report'] = False
    return result


@frappe.whitelist()
def export_query():
    from frappe.desk import query_report as native
    if not is_inventory_report(frappe.local.form_dict.get('report_name')):
        return _delegate('frappe.desk.query_report.export_query', native.export_query)()
    from frappe.desk.utils import get_csv_bytes, pop_csv_params, provide_binary_file
    params = frappe._dict(frappe.local.form_dict.copy())
    csv_params = pop_csv_params(params)
    native.clean_params(params)
    native.parse_json(params)
    require_current_user(params.get('user'))
    report = native.get_report_doc(params.report_name)
    frappe.permissions.can_export(report.ref_doctype, raise_exception=True)
    if params.file_format_type not in ('CSV', 'Excel'):
        frappe.throw('Choose CSV or Excel for an Inventory Balance export.')
    data = frappe._dict(run(params.report_name, filters=params.filters,
        custom_columns=frappe.parse_json(params.custom_columns or '[]'), are_default_filters=False))
    # Actual validated filters, not an untrusted applied_filters display payload.
    data.filters = frappe.parse_json(params.filters or '{}')
    visible = frappe.parse_json(params.visible_idx) if isinstance(params.visible_idx, str) else (params.visible_idx or [])
    if not isinstance(visible, list) or any(not isinstance(index, int) or isinstance(index, bool) or index < 0 for index in visible):
        frappe.throw('Export visible rows must be nonnegative row numbers.')
    native.format_fields(data)
    rows, widths = native.build_xlsx_data(data, visible, params.include_indentation, include_filters=params.include_filters)
    if params.file_format_type == 'CSV':
        content, extension = get_csv_bytes(rows, csv_params), 'csv'
    else:
        from frappe.utils.xlsxutils import make_xlsx
        content, extension = make_xlsx(rows, 'Query Report', column_widths=widths).getvalue(), 'xlsx'
    return provide_binary_file(params.report_name, extension, content)


@frappe.whitelist()
def make_prepared_report(report_name, filters=None):
    if is_inventory_report(report_name):
        deny(READ_ONLY_MESSAGE)
    from frappe.core.doctype.prepared_report.prepared_report import make_prepared_report as native
    return _delegate('frappe.core.doctype.prepared_report.prepared_report.make_prepared_report', native)(report_name, filters)


@frappe.whitelist()
def download_attachment(dn):
    if protected_prepared(dn):
        deny(READ_ONLY_MESSAGE)
    from frappe.core.doctype.prepared_report.prepared_report import download_attachment as native
    return _delegate('frappe.core.doctype.prepared_report.prepared_report.download_attachment', native)(dn)


@frappe.whitelist()
def get_reports_in_queued_state(report_name, filters):
    if is_inventory_report(report_name):
        return []
    from frappe.core.doctype.prepared_report.prepared_report import get_reports_in_queued_state as native
    return _delegate('frappe.core.doctype.prepared_report.prepared_report.get_reports_in_queued_state', native)(report_name, filters)


def protect_prepared(doc, method=None):
    if is_inventory_report(doc.get('report_name')):
        deny(READ_ONLY_MESSAGE)


def prepared_has_permission(doc, user=None, ptype=None, **kwargs):
    if ptype in (None, 'read', 'select', 'create') and is_inventory_report(doc.get('report_name')):
        return False
    return None


def file_has_permission(doc, user=None, ptype=None, **kwargs):
    if ptype in (None, 'read', 'select', 'write', 'create') and protected_file(doc):
        return False
    return None


def protect_file(doc, method=None):
    before = doc.get_doc_before_save() if not doc.is_new() else None
    if not PRIVACY_REPAIR.get() and (protected_file(doc) or (before and protected_file(before))):
        deny(READ_ONLY_MESSAGE)


def protect_report(doc, method=None):
    if doc.get('prepared_report') and is_inventory_report(doc.name):
        frappe.throw('Inventory Balance is fresh-only. Prepared Report mode cannot be enabled.')


def _protected_report_sql():
    names = {REPORT}
    names.update(row.name for row in frappe.get_all('Report', fields=['name'], limit_page_length=0)
                 if is_inventory_report(row.name))
    return ','.join(frappe.db.escape(name, percent=False) for name in sorted(names))


def prepared_query_conditions(user=None):
    return '`tabPrepared Report`.report_name not in (' + _protected_report_sql() + ')'


def file_query_conditions(user=None):
    # Native owner/share list access must not expose saved-result metadata or
    # aliases. get_all calls in the denial guards remain private metadata checks.
    return '''not exists (select 1 from `tabFile` cfg_archive
        inner join `tabPrepared Report` cfg_pr on cfg_pr.name=cfg_archive.attached_to_name
        where cfg_archive.attached_to_doctype='Prepared Report'
          and cfg_pr.report_name in (''' + _protected_report_sql() + ''')
          and (cfg_archive.name=`tabFile`.name
            or (coalesce(cfg_archive.file_url,'')!='' and cfg_archive.file_url=`tabFile`.file_url)
            or (coalesce(cfg_archive.content_hash,'')!='' and cfg_archive.content_hash=`tabFile`.content_hash)))'''
