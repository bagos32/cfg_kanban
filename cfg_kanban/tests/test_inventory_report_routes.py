"""Actual adapters/controllers and report SQL with native-compatible export adapters."""
import ast
import csv
import datetime
import io
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.tests.test_inventory_report_access import PermissionFixture
from cfg_kanban.tests.test_material_run_inventory_balance import AttrDict, ROOT


class TestInventoryReportRoutes(unittest.TestCase):
    def setUp(self):
        self.fx=PermissionFixture();self.addCleanup(self.fx.close)
        self.f=self.fx.frappe;self.f.whitelist=lambda *args,**kwargs:lambda function:function
        self.f.local=AttrDict(form_dict=AttrDict());self.calls=[];self.allow_export=False;self.download=None
        self.routes=self.fx.load('cfg_kanban.services.inventory_report_routes','services/inventory_report_routes.py')
        self.modules=patch.dict(sys.modules,{'cfg_kanban.services.inventory_report_routes':self.routes});self.modules.start();self.addCleanup(self.modules.stop)
        from cfg_kanban.services import inventory_report_routes as resolved
        self.assertIs(resolved,self.routes)
        self.native=self.fx.query
        self.native.run=self.native_run
        self.native.get_report_doc=lambda name:AttrDict(name=name,ref_doctype=self.fx.access.HU,custom_columns=[],custom_filters={})
        self.native.export_query=lambda:self.calls.append(('other-export',None)) or 'other-export'
        self.native.clean_params=lambda params:None
        self.native.parse_json=lambda params:None
        self.f.permissions.can_export=self.can_export
        # Native-compatible export projection adapter; real native Bench/file
        # integration is a separate acceptance gate.
        from cfg_kanban.tests.inventory_native_export_fixture import build_xlsx_data, format_fields
        self.native.build_xlsx_data=build_xlsx_data;self.native.format_fields=format_fields
        utils=types.ModuleType('frappe.desk.utils')
        def csv_bytes(rows,params):
            output=io.StringIO();csv.writer(output).writerows(rows);return output.getvalue().encode()
        utils.get_csv_bytes=csv_bytes;utils.pop_csv_params=lambda params:{}
        utils.provide_binary_file=self.binary
        self.more=patch.dict(sys.modules,{'frappe.desk.utils':utils});self.more.start();self.addCleanup(self.more.stop)
        class BaseReport(AttrDict):
            def is_permitted(self):return True
            def execute_script_report(self,filters):
                self.called_flag=self.prepared_report
                if self.get('fail'):raise ValueError('Native execution failed')
                return 'native-script'
            def run_query_report(self,*args):self.arguments=args;return 'native-other-report'
            def execute_module(self,filters):return 'native-module'
        class BaseFile(AttrDict):
            def get_content(self,*args,**kwargs):return b'native-bytes'
            def is_downloadable(self):return True
            def on_trash(self):return 'native-file-delete'
        class BasePrepared(AttrDict):
            def has_permission(self,*args,**kwargs):return True
            def get_prepared_data(self,*args,**kwargs):return b'native-prepared'
            def on_trash(self):return 'native-prepared-delete'
        self.base_report,self.base_file=BaseReport,BaseFile
        self.f.get_hooks=lambda key:{}
        report_module=types.ModuleType('frappe.core.doctype.report.report');report_module.Report=BaseReport
        file_module=types.ModuleType('frappe.core.doctype.file.file');file_module.File=BaseFile
        make_module=types.ModuleType('frappe.core.doctype.prepared_report.prepared_report')
        make_module.PreparedReport=BasePrepared
        make_module.make_prepared_report=lambda name,filters:self.calls.append(('other-prepared',name)) or name
        make_module.download_attachment=lambda name:self.calls.append(('other-download',name)) or name
        make_module.get_reports_in_queued_state=lambda name,filters:['other-queue']
        self.core=patch.dict(sys.modules,{report_module.__name__:report_module,file_module.__name__:file_module,make_module.__name__:make_module})
        self.core.start();self.addCleanup(self.core.stop)
        self.controllers=self.fx.load('inventory_controllers_subject','services/inventory_report_controllers.py')
        self.native.get_column_as_dict=lambda column:column
        self.provider_path='cfg_kanban.cfg_kanban.report.kanban_operational_inventory_balance.kanban_operational_inventory_balance'
        self.provider=patch.dict(sys.modules,{self.provider_path:self.fx.report});self.provider.start();self.addCleanup(self.provider.stop)

    def native_run(self,name,**kwargs):
        self.calls.append((name,kwargs))
        if name!='Kanban Operational Inventory Balance' and not self.routes.is_inventory_report(name):return 'native-other'
        columns,rows,message,chart,summary=self.fx.report.execute(kwargs['filters'])
        if getattr(self,'narrow_result',False):rows=[r for r in rows if r.warehouse=='WH-A1']
        return dict(columns=columns,result=rows,message=message,report_summary=[{'label':'Old unsafe total','value':999}])

    def can_export(self,doctype,raise_exception=False):
        self.assertEqual(doctype,'CFG Kanban Handling Unit')
        if not self.allow_export:raise PermissionError('Native Export is not granted')
        return True

    def binary(self,name,extension,content):self.download=(name,extension,content);return content

    def export_params(self,**overrides):
        self.f.local.form_dict=AttrDict(report_name=self.fx.access.REPORT,filters='{}',custom_columns='[]',
            file_format_type='CSV',visible_idx=[],include_indentation=0,include_filters=0,**overrides)

    def test_direct_report_api_forces_fresh_real_user_and_rebuilds_final_cards(self):
        self.narrow_result=True
        result=self.routes.run(self.fx.access.REPORT,ignore_prepared_report=False)
        self.assertTrue(self.calls[-1][1]['ignore_prepared_report'])
        self.assertEqual(self.calls[-1][1]['user'],'viewer-a')
        self.assertFalse(result['prepared_report'])
        self.assertNotIn('Old unsafe total',{r['label'] for r in result['report_summary']})
        self.assertEqual({r.company for r in result['result']},{'A'})

    def test_foreign_user_and_explicit_cached_id_fail_before_native_run(self):
        for values in ({'user':'Administrator'},{'filters':{'prepared_report_name':'SAVED-B'}}):
            with self.subTest(values=values),self.assertRaises(PermissionError):self.routes.run(self.fx.access.REPORT,**values)
        self.assertEqual(self.calls,[])

    def test_unapproved_custom_fields_are_rejected_and_cannot_browse_another_doctype(self):
        for column in ({'fieldname':'salary','doctype':'Employee'},
                       {'fieldname':'company','fieldtype':'Link','options':'User'},
                       {'fieldname':'company','fieldtype':'Link','options':'Company','link_field':'employee'}):
            with self.subTest(column=column),self.assertRaises(PermissionError):
                self.routes.run(self.fx.access.REPORT,custom_columns=[column])

    def test_viewer_export_requires_separate_native_export_permission(self):
        self.export_params()
        with self.assertRaises(PermissionError):self.routes.export_query()
        self.assertIsNone(self.download)

    def test_authorized_csv_uses_actual_sql_scope_for_summary_and_detail(self):
        self.allow_export=True
        for mode in ('Summary','Tag Detail'):
            self.export_params();self.f.local.form_dict.filters=__import__('json').dumps({'display_mode':mode})
            self.routes.export_query()
            _,extension,content=self.download
            rows=list(csv.reader(io.StringIO(content.decode())))
            company=rows[0].index('Company')
            self.assertEqual({r[company] for r in rows[1:]},{'A'})
            self.assertNotIn('PENDING-B',content.decode());self.assertEqual(extension,'csv')

    def test_exports_reject_manipulated_company_and_username_even_with_export_right(self):
        self.allow_export=True
        self.export_params();self.f.local.form_dict.filters='{"company":"B"}'
        with self.assertRaises(PermissionError):self.routes.export_query()
        self.export_params(user='Administrator')
        with self.assertRaises(PermissionError):self.routes.export_query()
        self.assertIsNone(self.download)

    def test_nested_custom_reports_keep_the_same_fresh_scope(self):
        self.fx.documents['CUSTOM']=AttrDict(report_type='Custom Report',reference_report='MID')
        self.fx.documents['MID']=AttrDict(report_type='Custom Report',reference_report=self.fx.access.REPORT)
        result=self.routes.run('CUSTOM')
        self.assertEqual({r.company for r in result['result']},{'A'})
        with self.assertRaises(PermissionError):self.routes.make_prepared_report('CUSTOM')

    def test_prepared_generation_and_saved_attachment_are_denied(self):
        self.fx.prepared['OLD']=self.fx.access.REPORT
        with self.assertRaises(PermissionError):self.routes.make_prepared_report(self.fx.access.REPORT)
        with self.assertRaises(PermissionError):self.routes.download_attachment('OLD')
        with self.assertRaises(PermissionError):self.routes.protect_prepared(AttrDict(report_name=self.fx.access.REPORT))
        self.assertFalse(self.routes.prepared_has_permission(AttrDict(report_name=self.fx.access.REPORT),ptype='read'))
        self.assertEqual(self.routes.get_reports_in_queued_state(self.fx.access.REPORT,{}),[])

    def test_owner_private_file_zip_and_alias_content_paths_cannot_read_saved_stock(self):
        self.fx.prepared['OLD']=self.fx.access.REPORT
        original=AttrDict(attached_to_doctype='Prepared Report',attached_to_name='OLD',file_url='/private/files/old.json.gz',content_hash='HASH',owner='viewer-a')
        self.fx.files['ORIGINAL']=original
        for doc in (original,AttrDict(file_url=original.file_url,owner='viewer-a'),AttrDict(content_hash='HASH',owner='viewer-a')):
            file=self.controllers.CFGInventoryFile(doc)
            self.assertFalse(file.is_downloadable())
            with self.assertRaises(PermissionError):file.get_content()
        # A document flag supplied through an API is not the server ContextVar.
        original.inventory_privacy_repair=True
        with self.assertRaises(PermissionError):self.controllers.CFGInventoryFile(original).get_content()

    def test_native_script_timer_is_suppressed_only_for_this_report_and_restored_on_error(self):
        doc=self.controllers.CFGInventoryReport(name=self.fx.access.REPORT,prepared_report=0)
        self.assertEqual(doc.execute_script_report({}),'native-script')
        self.assertEqual(doc.called_flag,1);self.assertEqual(doc.prepared_report,0)
        doc.fail=True
        with self.assertRaises(ValueError):doc.execute_script_report({})
        self.assertEqual(doc.prepared_report,0)

    def test_native_internal_get_data_path_uses_fresh_authorized_provider(self):
        doc=self.controllers.CFGInventoryReport(name=self.fx.access.REPORT)
        columns,rows=doc.run_query_report(user='viewer-a',ignore_prepared_report=False)
        self.assertTrue(columns);self.assertEqual({r.company for r in rows},{'A'})
        self.assertTrue(self.calls[-1][1]['ignore_prepared_report'])

    def test_unrelated_report_exports_controllers_and_files_delegate_unchanged(self):
        self.assertEqual(self.routes.run('Other',user='someone',ignore_prepared_report=False),'native-other')
        self.export_params();self.f.local.form_dict.report_name='Other'
        self.assertEqual(self.routes.export_query(),'other-export')
        self.assertEqual(self.routes.make_prepared_report('Other'),'Other')
        self.assertEqual(self.routes.download_attachment('OTHER'),'OTHER')
        self.assertEqual(self.routes.get_reports_in_queued_state('Other',{}),['other-queue'])
        doc=self.controllers.CFGInventoryReport(name='Other',prepared_report=0)
        self.assertEqual(doc.execute_script_report({}),'native-script');self.assertEqual(doc.called_flag,0)
        file=self.controllers.CFGInventoryFile(file_url='/private/files/other.pdf')
        self.assertTrue(file.is_downloadable());self.assertEqual(file.get_content(),b'native-bytes')

    def test_prior_native_controller_customizations_survive_for_unrelated_records(self):
        class OtherReport(self.base_report):
            def execute_script_report(self,filters):return 'other-custom-script'
        class OtherFile(self.base_file):
            def get_content(self,*args,**kwargs):return b'other-custom-storage'
        self.f.get_hooks=lambda key:{'Report':['other.Report','cfg_kanban.services.inventory_report_controllers.CFGInventoryReport'],
                                    'File':['other.File','cfg_kanban.services.inventory_report_controllers.CFGInventoryFile']}
        self.f.get_attr=lambda path:OtherReport if path=='other.Report' else OtherFile
        module=self.fx.load('inventory_composed_subject','services/inventory_report_controllers.py')
        self.assertEqual(module.CFGInventoryReport(name='Other').execute_script_report({}),'other-custom-script')
        self.assertEqual(module.CFGInventoryFile(file_url='/private/files/other').get_content(),b'other-custom-storage')
        self.assertEqual(module.CFGInventoryReport(name=self.fx.access.REPORT,prepared_report=0).execute_script_report({}),'native-script')

    def test_saved_result_metadata_cannot_be_detached_to_expose_its_content(self):
        self.fx.prepared['OLD']=self.fx.access.REPORT
        original=AttrDict(attached_to_doctype='Prepared Report',attached_to_name='OLD')
        changed=AttrDict(attached_to_doctype=None,attached_to_name=None,is_new=lambda:False,get_doc_before_save=lambda:original)
        with self.assertRaises(PermissionError):self.routes.protect_file(changed)

    def test_excel_writer_receives_only_fresh_authorized_rows(self):
        self.allow_export=True;captured=[]
        xlsx=types.ModuleType('frappe.utils.xlsxutils')
        def make(rows,name,column_widths):captured.extend(rows);return io.BytesIO(b'native-excel-adapter')
        xlsx.make_xlsx=make
        self.export_params();self.f.local.form_dict.file_format_type='Excel'
        with patch.dict(sys.modules,{'frappe.utils.xlsxutils':xlsx}):self.routes.export_query()
        company=captured[0].index('Company')
        self.assertEqual({row[company] for row in captured[1:]},{'A'})
        self.assertEqual(self.download[1],'xlsx')

    def test_database_canonical_names_prevent_case_or_space_bypasses(self):
        name=self.fx.access.REPORT.lower()+' '
        result=self.routes.run(name)
        self.assertEqual({r.company for r in result['result']},{'A'})
        with self.assertRaises(PermissionError):self.routes.make_prepared_report(name)
        self.fx.prepared['LOWER']=name
        file=self.controllers.CFGInventoryFile(attached_to_doctype='prepared report',attached_to_name='LOWER')
        with self.assertRaises(PermissionError):file.get_content()

    def test_native_prepared_owner_share_and_cleanup_paths_preserve_saved_audits(self):
        target=self.controllers.CFGInventoryPreparedReport(report_name=self.fx.access.REPORT)
        self.assertFalse(target.has_permission())
        with self.assertRaises(PermissionError):target.get_prepared_data()
        with self.assertRaises(PermissionError):target.on_trash()
        other=self.controllers.CFGInventoryPreparedReport(report_name='Other')
        self.assertTrue(other.has_permission());self.assertEqual(other.get_prepared_data(),b'native-prepared')
        self.assertEqual(other.on_trash(),'native-prepared-delete')

    def test_inventory_audit_file_cannot_be_deleted_before_native_on_trash(self):
        self.fx.prepared['OLD']=self.fx.access.REPORT
        target=self.controllers.CFGInventoryFile(attached_to_doctype='Prepared Report',attached_to_name='OLD')
        with self.assertRaises(PermissionError):target.on_trash()
        self.assertEqual(self.controllers.CFGInventoryFile().on_trash(),'native-file-delete')

    def test_dedicated_viewer_cannot_inherit_unrelated_hu_reports_from_empty_report_role_lists(self):
        self.f.get_meta=lambda name:AttrDict(permissions=[AttrDict(role=self.fx.access.VIEWER,read=1,report=1),
                                                        AttrDict(role='Stock Manager',read=1,report=1)])
        other=self.controllers.CFGInventoryReport(name='OTHER-HU',ref_doctype=self.fx.access.HU)
        self.assertFalse(other.is_permitted())
        self.assertTrue(self.controllers.CFGInventoryReport(name=self.fx.access.REPORT,ref_doctype=self.fx.access.HU).is_permitted())
        self.fx.roles=['Stock Manager'];self.assertTrue(other.is_permitted())

    def test_native_bulk_lists_exclude_saved_results_and_their_file_aliases(self):
        self.fx.documents['CUSTOM']=AttrDict(report_type='Custom Report',reference_report=self.fx.access.REPORT)
        self.fx.documents['OTHER']=AttrDict(report_type='Script Report')
        original=self.f.get_all
        self.f.get_all=lambda doctype,**kwargs: ([AttrDict(name=name) for name in self.fx.documents] if doctype=='Report' else original(doctype,**kwargs))
        self.fx.db.executescript('''create table `tabPrepared Report` (name text,report_name text);
            create table `tabFile` (name text,attached_to_doctype text,attached_to_name text,file_url text,content_hash text);
            insert into `tabPrepared Report` values ('OLD','Kanban Operational Inventory Balance'),('CUSTOM-OLD','CUSTOM'),('OTHER-OLD','OTHER');
            insert into `tabFile` values ('CACHE','Prepared Report','OLD','/private/cache','HASH'),
            ('ALIAS',null,null,'/private/cache','HASH'),('OTHER','Prepared Report','OTHER-OLD','/private/other','OTHER-HASH');''')
        prepared=self.fx.db.execute('select name from `tabPrepared Report` where '+self.routes.prepared_query_conditions()).fetchall()
        files=self.fx.db.execute('select name from `tabFile` where '+self.routes.file_query_conditions()).fetchall()
        self.assertEqual([r[0] for r in prepared],['OTHER-OLD']);self.assertEqual([r[0] for r in files],['OTHER'])


if __name__=='__main__':unittest.main()
