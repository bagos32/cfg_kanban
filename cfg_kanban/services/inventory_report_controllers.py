"""Native controller extensions, restricted to saved inventory report artifacts.

All unrelated Report/File methods keep their native implementation. These hooks
also cover internal consumers and private/zip downloads that bypass HTTP overrides.
"""
import frappe
from frappe.core.doctype.report.report import Report
from frappe.core.doctype.file.file import File
from frappe.core.doctype.prepared_report.prepared_report import PreparedReport
from cfg_kanban.services import inventory_report_routes as routes
from cfg_kanban.services.inventory_report_access import HU, VIEWER


def _previous_controller(doctype, native, own_path):
    configured = (frappe.get_hooks('override_doctype_class') or {}).get(doctype, [])
    configured = [configured] if isinstance(configured, str) else list(configured)
    previous = [path for path in configured if path != own_path]
    base = frappe.get_attr(previous[-1]) if previous else native
    if not isinstance(base, type) or not issubclass(base, native):
        frappe.throw('The installed ' + doctype + ' override must inherit its native Frappe controller.')
    return base


class CFGInventoryReport(_previous_controller('Report', Report,
        'cfg_kanban.services.inventory_report_controllers.CFGInventoryReport')):
    def is_permitted(self):
        if not routes.is_inventory_report(self.name) and str(self.get('ref_doctype') or '').strip().casefold() == HU.casefold():
            roles = set(frappe.get_roles())
            if VIEWER in roles and frappe.session.user != 'Administrator':
                independent = any(row.role in roles - {VIEWER} and row.get('read') and row.get('report')
                                  and not int(row.get('permlevel') or 0) for row in frappe.get_meta(HU).permissions)
                if not independent:
                    # HU Report is required by the native gate. It must not turn
                    # the dedicated Viewer into access to other HU reports whose
                    # empty role list otherwise permits every HU report reader.
                    return False
        return super().is_permitted()

    def execute_script_report(self, filters):
        if not routes.is_inventory_report(self.name):
            return super().execute_script_report(filters)
        original = self.prepared_report
        try:
            # Suppress only the native slow-report auto-promotion timer. The
            # temporary flag is never saved and no result file is generated.
            self.prepared_report = 1
            return Report.execute_script_report(self, filters)
        finally:
            self.prepared_report = original

    def run_query_report(self, filters=None, user=None, ignore_prepared_report=False, are_default_filters=True):
        if not routes.is_inventory_report(self.name):
            return super().run_query_report(filters, user, ignore_prepared_report, are_default_filters)
        result = routes.run(self.name, filters=filters, user=user, ignore_prepared_report=True,
                            are_default_filters=are_default_filters)
        from frappe.desk.query_report import get_column_as_dict
        return [frappe._dict(get_column_as_dict(column)) for column in result['columns']], result['result']


    def execute_module(self, filters):
        if routes.is_inventory_report(self.name):
            return Report.execute_module(self, filters)
        return super().execute_module(filters)


class CFGInventoryFile(_previous_controller('File', File,
        'cfg_kanban.services.inventory_report_controllers.CFGInventoryFile')):
    def get_content(self, *args, **kwargs):
        # Native File.has_permission permits owners before checking the parent.
        # Guard the content operation itself, including native ZIP/internal reads.
        if not routes.PRIVACY_REPAIR.get() and routes.protected_file(self):
            routes.deny(routes.READ_ONLY_MESSAGE)
        return super().get_content(*args, **kwargs)

    def is_downloadable(self):
        if routes.protected_file(self):
            return False
        return super().is_downloadable()

    def on_trash(self):
        # Block before native File.on_trash removes the binary. An after-method
        # event hook would be too late to preserve the audit attachment.
        if not routes.PRIVACY_REPAIR.get() and routes.protected_file(self):
            routes.deny(routes.READ_ONLY_MESSAGE)
        return super().on_trash()


class CFGInventoryPreparedReport(_previous_controller('Prepared Report', PreparedReport,
        'cfg_kanban.services.inventory_report_controllers.CFGInventoryPreparedReport')):
    def has_permission(self, *args, **kwargs):
        if routes.is_inventory_report(self.report_name):
            # Native cleanup asks has_permission() before deletion. Preserve
            # these audit records as well as preventing owner/share reopening.
            return False
        return super().has_permission(*args, **kwargs)

    def get_prepared_data(self, *args, **kwargs):
        if routes.is_inventory_report(self.report_name):
            routes.deny(routes.READ_ONLY_MESSAGE)
        return super().get_prepared_data(*args, **kwargs)

    def on_trash(self):
        if routes.is_inventory_report(self.report_name):
            routes.deny(routes.READ_ONLY_MESSAGE)
        return super().on_trash()
