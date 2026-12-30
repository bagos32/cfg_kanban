"""Actual authorization builder and report SQL; native permission compiler adapters.

SQLite does not establish MariaDB permissions/locking or native-site acceptance.
The adapters assert that the real builder requests native Read with no bypass.
"""
import importlib.util
import re
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.tests import test_hopper_inventory as hopper_fixture
from cfg_kanban.tests.test_material_run_inventory_balance import AttrDict, ROOT


class PermissionFixture:
    def __init__(self):
        self.h = hopper_fixture.TestHopperInventory()
        self.h.setUp()
        self.db, self.report = self.h.db, self.h.report
        self.denied, self.field_denials, self.ids = set(), {}, {}
        self.roles, self.company_permissions = ['CFG Kanban Inventory Viewer'], [{'doc':'A','applicable_for':None}]
        self.warehouses = None
        self.permission_calls, self.query_calls = [], []
        self.documents, self.files, self.prepared = {}, {}, {}
        self.sql_calls = []
        self._seed()
        self.frappe = self.report.frappe
        f = self.frappe
        f.session = AttrDict(user='viewer-a')
        f.PermissionError = PermissionError
        f.throw = self.throw
        f.parse_json = __import__('json').loads
        f.get_roles = lambda user=None:list(self.roles)
        f.get_doc = self.get_doc
        f.get_all = self.get_all
        f.has_permission = self.has_permission
        f.permissions = types.SimpleNamespace(get_user_permissions=self.user_permissions,
            get_allowed_docs_for_doctype=self.allowed_docs)
        f.db.sql, f.db.get_value, f.db.escape = self.sql, self.get_value, self.escape
        model = types.ModuleType('frappe.model')
        model.get_permitted_fields = self.permitted_fields
        display = types.ModuleType('cfg_kanban.services.display_read_access')
        fixture = self
        class NativeQuery:
            def __init__(self, doctype, user): self.doctype,self.user=doctype,user
            def execute(self, **kwargs):
                fixture.query_calls.append((self.doctype,self.user,kwargs))
                assert kwargs['user']==self.user and kwargs['ignore_permissions'] is False
                assert kwargs['run'] is False and kwargs['fields']==['name'] and kwargs['limit_page_length']==0
                return fixture.permission_sql(self.doctype)
        display._DisplayReadQuery = NativeQuery
        query = types.ModuleType('frappe.desk.query_report')
        query.get_filtered_data = lambda doctype,columns,data,user:data
        desk = types.ModuleType('frappe.desk');desk.query_report=query
        self.query = query
        self.modules = patch.dict(sys.modules, {'frappe':f,'frappe.model':model,'frappe.desk':desk,
            'frappe.desk.query_report':query,display.__name__:display})
        self.modules.start()
        name='cfg_kanban.services.inventory_report_access'
        self.access = self.load(name, 'services/inventory_report_access.py')
        self.access_patch=patch.dict(sys.modules,{name:self.access});self.access_patch.start()
        self.report.authorize=self.access.authorize

    def load(self,name,path):
        spec=importlib.util.spec_from_file_location(name,ROOT/path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

    def close(self):
        self.access_patch.stop();self.modules.stop();self.h.tearDown();self.h.doCleanups()

    def _seed(self):
        self.db.executescript('''
          update `tabCFG Kanban Handling Unit` set inventory_company='A',current_warehouse='WH-A1';
          update `tabCFG Kanban Operation Hopper Fill` set company='A';
          update `tabCFG Kanban Handling Unit` set current_warehouse='WH-A1' where name='HU-1';
          alter table `tabWork Order` add column company text default 'A';
          alter table `tabCFG Kanban Master` add column company text default 'A';
          alter table `tabCFG Kanban Operation Material Draw` add column company text default 'A';
          create table `tabCompany` (name text);
          insert into `tabCompany` values ('A'),('B');
          create table `tabWarehouse` (name text,company text);
          insert into `tabWarehouse` values ('WH-A1','A'),('WH-A2','A'),('WH-B','B');
          create table `tabUOM` (name text);insert into `tabUOM` values ('Kg'),('Nos');
          create table `tabBatch` (name text);insert into `tabBatch` values ('BATCH-A'),('BATCH-B');
          create table `tabCFG Kanban Hopper Carry In` (name text);
          delete from `tabBin`;
          insert into `tabBin` values ('BIN-A1','RAW','WH-A1',1000),('BIN-A2','RAW','WH-A2',20),('BIN-B','RAW','WH-B',200);
          create table `tabCFG Process Certificate Run` (name text,company text,output_warehouse text);
          insert into `tabCFG Process Certificate Run` values ('RUN-A','A','WH-A1'),('RUN-B','B','WH-B');
          create table `tabCFG Certificate Process Progress` (
            name text,company text,certificate_process_run text,item_code text,stock_uom text,
            result_certificate_set text,output_tag_code text,good_qty real,recorded_on text,
            status text,output_handling_unit text,output_batch text,source_handling_unit text);
          insert into `tabCFG Certificate Process Progress` values
            ('P-A','A','RUN-A','RAW','Kg',null,'PENDING-A',5,'2026-12-30','Recorded',null,null,'TAG-1'),
            ('P-B','B','RUN-B','RAW','Kg',null,'PENDING-B',7,'2026-12-30','Recorded',null,null,'TAG-B');
          insert into `tabWork Order` values ('WO-B','PRODUCT','In Process','B');
          insert into `tabCFG Kanban Handling Unit`
            (name,handling_unit_id,inventory_company,current_warehouse,tag_kind,identity_state,quality_state,movement_state,operation_hopper_fill)
            values ('HU-B','HOPPER-B','B','WH-B','Reusable Container','Active','Released','Loaded','FILL-B');
          insert into `tabCFG Kanban Operation Hopper Fill` values
            ('FILL-B','HU-B',null,'HU-B','WO-B','B','WH-B','Rinse','Pack','RINSE','RUN','P','Nos','Ready',9,0,0,0,null,null,null);
        ''')
        self.h.add_tag('TAG-B',current=200)
        self.db.execute("update `tabCFG Kanban Handling Unit` set inventory_company='B',current_warehouse='WH-B' where name='TAG-B'")
        self.h.add_tag('TAG-A2',current=20)
        self.db.execute("update `tabCFG Kanban Handling Unit` set inventory_company='A',current_warehouse='WH-A2' where name='TAG-A2'")

    @staticmethod
    def throw(message, exc=ValueError): raise exc(message)

    @staticmethod
    def escape(value, **kwargs): return "'"+str(value).replace("'","''")+"'"

    @staticmethod
    def allowed_docs(rows,doctype):
        return [r['doc'] for r in rows if not r.get('applicable_for') or r['applicable_for']==doctype]

    def user_permissions(self,user):
        return {'Company':self.company_permissions, **({'Warehouse':[{'doc':'GROUP-A'}]+[{'doc':name} for name in self.warehouses]} if self.warehouses is not None else {})}

    def has_permission(self,doctype,ptype='read',user=None,**kwargs):
        self.permission_calls.append((doctype,ptype,user))
        return doctype not in self.denied and doctype!='Stock Entry' and ptype in ('read','report')

    def permitted_fields(self,doctype,**kwargs):
        assert kwargs['user']==self.frappe.session.user and kwargs['permission_type']=='read'
        extra=() if doctype!='CFG Kanban Handling Unit' else self.access.DETAIL_FIELDS+('operation_hopper_fill',)
        return (set(self.access.FIELDS[doctype])|set(extra))-set(self.field_denials.get(doctype,()))

    def permission_sql(self,doctype):
        conditions=[]
        company_column={'Company':'name','Warehouse':'company','CFG Kanban Handling Unit':'inventory_company',
            'CFG Certificate Process Progress':'company','CFG Process Certificate Run':'company','Work Order':'company',
            'CFG Kanban Master':'company','CFG Kanban Operation Hopper Fill':'company','CFG Kanban Operation Material Draw':'company'}.get(doctype)
        companies=self.allowed_docs(self.company_permissions,doctype)
        if company_column and companies:
            conditions.append(company_column+' in ('+','.join(map(self.escape,companies))+')')
        if self.warehouses is not None:
            wh_column={'Warehouse':'name','CFG Kanban Handling Unit':'current_warehouse','Bin':'warehouse',
                       'CFG Process Certificate Run':'output_warehouse'}.get(doctype)
            if wh_column:conditions.append(wh_column+' in ('+','.join(map(self.escape,self.warehouses))+')')
        if doctype in self.ids:
            conditions.append('name in ('+','.join(map(self.escape,self.ids[doctype] or ['__none__']))+')')
        return 'select name from `tab'+doctype+'`'+(' where '+' and '.join(conditions) if conditions else '')

    def sql(self,query,values=None,as_dict=False,**kwargs):
        self.sql_calls.append((query,values))
        query=re.sub(r'%\((\w+)\)s',r':\1',query)
        if isinstance(values,tuple):query=query.replace('%s','?')
        query=query.replace('%%','%')
        rows=self.db.execute(query,values or {}).fetchall()
        return [AttrDict(dict(r)) if as_dict else tuple(r) for r in rows]

    def get_value(self,doctype,name,fields,as_dict=False,**kwargs):
        if doctype=='Report':
            canonical=next((key for key in self.documents if key.casefold()==str(name).strip().casefold()),None)
            if str(name).strip().casefold()==self.access.REPORT.casefold():canonical=self.access.REPORT
            record=AttrDict(name=canonical or name,**dict(self.documents.get(canonical,AttrDict(report_type='Script Report',reference_report=None))))
            if isinstance(fields,list):return AttrDict({k:record.get(k) for k in fields})
            return record.get(fields)
        if doctype=='Prepared Report':return self.prepared.get(name)
        if doctype=='Warehouse':
            row=self.db.execute('select company from `tabWarehouse` where name=?',(name,)).fetchone()
            return row[0] if row else None
        return None

    def get_doc(self,doctype,name):
        if doctype=='Report':return AttrDict(name=name,ref_doctype='CFG Kanban Handling Unit',is_permitted=lambda:True,
                                           custom_columns=[],roles=[])
        if doctype=='File':return self.files[name]
        raise ValueError(doctype)

    def get_all(self,doctype,filters=None,fields=None,**kwargs):
        if doctype=='File':
            return [AttrDict({k:row.get(k) for k in fields}) for row in self.files.values()
                    if all(row.get(k)==v for k,v in (filters or {}).items())]
        raise ValueError(doctype)

    def result(self,mode='Summary',**filters):
        return self.report.execute(dict(display_mode=mode,**filters))


class TestInventoryReportAccess(unittest.TestCase):
    def setUp(self):self.fx=PermissionFixture();self.addCleanup(self.fx.close)

    def test_viewer_blank_filters_scope_all_branches_and_summary_cards(self):
        for mode in ('Summary','Tag Detail'):
            columns,rows,message,_,cards=self.fx.result(mode)
            self.assertEqual({r.company for r in rows},{'A'})
            self.assertEqual({r.certificate_posting_status for r in rows},{'ERP Posted','Pending ERP Consolidation','Operation WIP'})
            self.assertNotIn('B',str(rows));self.assertIsNone(message)
            values={r['label']:r['value'] for r in cards}
            self.assertEqual(values['Operation WIP Hoppers'],1)
            self.assertEqual(values['Pending Certificate Output Tags' if mode=='Summary' else 'Pending Certificate Tags'],1)
            self.assertEqual(values['ERP-Posted Tags Included' if mode=='Summary' else 'Posted Tags Listed'],2)

    def test_manipulated_company_and_cross_company_warehouse_filters_fail(self):
        for mode in ('Summary','Tag Detail'):
            for filters in ({'company':'B'},{'warehouse':'WH-B'},{'company':'A','warehouse':'WH-B'}):
                with self.subTest(mode=mode,filters=filters),self.assertRaises(PermissionError):self.fx.result(mode,**filters)

    def test_lists_operators_bad_modes_and_prepared_parameters_are_rejected(self):
        for filters in ({'company':['A','B']},{'warehouse':{'in':['WH-B']}},{'display_mode':'Other'},
                        {'include_zero_balance':'false'},{'authorized_companies':['B']},{'prepared_report_name':'OTHER'}):
            with self.subTest(filters=filters),self.assertRaises((ValueError,PermissionError)):
                self.fx.report.execute(filters)

    def test_native_warehouse_tree_allowances_and_item_rights_apply_to_every_query(self):
        self.fx.warehouses=['WH-A1']
        for mode in ('Summary','Tag Detail'):
            rows=self.fx.result(mode)[1]
            self.assertEqual({r.warehouse for r in rows},{'WH-A1'})
        self.fx.warehouses=['WH-A1','WH-A2']
        self.assertEqual({r.warehouse for r in self.fx.result()[1]},{'WH-A1','WH-A2'})
        self.fx.ids['Item']={'RAW'}
        self.assertNotIn('Operation WIP',{r.certificate_posting_status for r in self.fx.result()[1]})

    def test_company_restriction_applicable_to_handling_units_bounds_pending_and_wip_too(self):
        self.fx.company_permissions=[{'doc':'A','applicable_for':'CFG Kanban Handling Unit'}]
        self.assertEqual({r.company for r in self.fx.result()[1]},{'A'})

    def test_viewer_without_explicit_company_is_denied_but_native_manager_retains_unrestricted_access(self):
        self.fx.company_permissions=[]
        with self.assertRaises(PermissionError):self.fx.result()
        self.fx.roles=['Stock Manager']
        self.assertEqual({r.company for r in self.fx.result()[1]},{'A','B'})
        self.fx.company_permissions=[{'doc':'A'}]
        self.assertEqual({r.company for r in self.fx.result()[1]},{'A'})

    def test_guest_and_mirror_without_native_hu_access_cannot_enter(self):
        self.fx.frappe.session.user='Guest'
        with self.assertRaises(PermissionError):self.fx.result()
        self.fx.frappe.session.user='terminal';self.fx.denied.add('CFG Kanban Handling Unit')
        self.fx.roles=['Kanban Terminal']
        with self.assertRaises(PermissionError):self.fx.result()

    def test_unreadable_pending_and_wip_sources_are_excluded_with_notice(self):
        self.fx.denied.update({'CFG Process Certificate Run','CFG Kanban Operation Hopper Fill'})
        rows=self.fx.result()[1]
        self.assertEqual({r.certificate_posting_status for r in rows},{'ERP Posted'})
        self.assertIn('unavailable',self.fx.result()[2])

    def test_wip_and_pending_inconsistent_company_joins_cannot_cross_the_boundary(self):
        self.fx.db.execute("update `tabCFG Kanban Handling Unit` set current_warehouse='WH-B' where name='HU-1'")
        self.fx.db.execute("update `tabCFG Process Certificate Run` set output_warehouse='WH-B' where name='RUN-A'")
        self.assertEqual({r.certificate_posting_status for r in self.fx.result()[1]},{'ERP Posted'})

    def test_bin_field_permission_loss_is_unavailable_not_zero(self):
        self.fx.field_denials['Bin']={'actual_qty'}
        rows=self.fx.result(inventory_control_mode='ERP Stock',certificate_posting_status='ERP Posted')[1]
        self.assertTrue(all(r.erp_actual_qty is None and r.untagged_erp_qty is None for r in rows))

    def test_complete_bin_and_tag_comparison_uses_only_authorized_pairs(self):
        rows=self.fx.result(inventory_control_mode='ERP Stock',certificate_posting_status='ERP Posted')[1]
        self.assertEqual({(r.warehouse,r.erp_actual_qty,r.all_active_tagged_qty) for r in rows},
                         {('WH-A1',1000,1000),('WH-A2',20,20)})
        self.assertTrue(all(r.untagged_erp_qty==0 for r in rows))

    def test_partial_tag_visibility_cannot_be_presented_as_untagged_erp(self):
        self.fx.h.add_tag('HIDDEN',current=10)
        self.fx.db.execute("update `tabCFG Kanban Handling Unit` set inventory_company='A',current_warehouse='WH-A1' where name='HIDDEN'")
        self.fx.ids['CFG Kanban Handling Unit']={'TAG-1'}
        row=self.fx.result(inventory_control_mode='ERP Stock',certificate_posting_status='ERP Posted')[1][0]
        self.assertEqual(row.erp_actual_qty,1000)
        self.assertIsNone(row.all_active_tagged_qty);self.assertIsNone(row.untagged_erp_qty)
        self.assertIsNone(row.tagged_excess_qty)

    def test_hidden_draws_make_operational_figures_unavailable_and_remove_summary_card(self):
        hopper_fixture.InventoryHarness.draw(self.fx.h,used=5,remaining=5)
        hopper_fixture.InventoryHarness.draw(self.fx.h,used=7,remaining=3)
        self.fx.ids['CFG Kanban Operation Material Draw']={1}
        _,rows,message,_,cards=self.fx.result(inventory_control_mode='ERP Stock',certificate_posting_status='ERP Posted')
        row=next(r for r in rows if r.warehouse=='WH-A1')
        self.assertIsNone(row.operational_qty);self.assertIsNone(row.material_run_reserved_qty)
        self.assertIn('complete reservation',message)
        self.assertNotIn('Operational Remaining (Kg)',{c['label'] for c in cards})

    def test_revocation_is_checked_again_next_request_and_native_compiler_is_read_only(self):
        self.fx.result();self.fx.company_permissions=[{'doc':'B'}]
        self.assertEqual({r.company for r in self.fx.result()[1]},{'B'})
        self.assertTrue(self.fx.query_calls)
        self.assertTrue(all(action in ('read','report') for _,action,_ in self.fx.permission_calls))

    def test_percent_and_quote_in_authorized_names_are_not_filter_operators(self):
        name="A% O'Neil"
        self.fx.db.execute('update `tabCompany` set name=? where name=?',(name,'A'))
        for table,column in [('Warehouse','company'),('CFG Kanban Handling Unit','inventory_company'),
            ('CFG Certificate Process Progress','company'),('CFG Process Certificate Run','company'),
            ('Work Order','company'),('CFG Kanban Operation Hopper Fill','company'),('CFG Kanban Master','company')]:
            self.fx.db.execute('update `tab'+table+'` set '+column+'=? where '+column+'=?',(name,'A'))
        self.fx.company_permissions=[{'doc':name}]
        self.assertEqual({r.company for r in self.fx.result(company=name)[1]},{name})

    def test_stock_manager_keeps_native_stock_view_when_operational_sources_are_not_readable(self):
        self.fx.roles=['Stock Manager'];self.fx.denied.update({'CFG Kanban Operation Material Draw','CFG Kanban Operation Hopper Fill'})
        _,rows,message,_,_=self.fx.result()
        posted=[r for r in rows if r.certificate_posting_status=='ERP Posted']
        self.assertTrue(posted);self.assertEqual(sum(r.total_qty for r in posted),1020)
        self.assertTrue(all(r.operational_qty is None for r in posted));self.assertIn('unavailable',message)

    def test_no_authorized_records_is_empty_and_never_becomes_an_unrestricted_query(self):
        self.fx.company_permissions=[{'doc':'MISSING'}]
        self.assertEqual(self.fx.result()[1],[])

    def test_tag_detail_requires_its_certificate_and_physical_identity_field_permissions(self):
        self.fx.field_denials['CFG Kanban Handling Unit']={'inherited_certificate_data_json'}
        with self.assertRaises(PermissionError):self.fx.result('Tag Detail')
        self.assertTrue(self.fx.result('Summary')[1])

    def test_native_shares_cannot_expand_explicit_company_or_warehouse_ceilings(self):
        self.fx.warehouses=['WH-A1']
        self.fx.permission_sql=lambda doctype:'select name from `tab'+doctype+'`'
        for mode in ('Summary','Tag Detail'):
            rows=self.fx.result(mode)[1]
            self.assertEqual({(r.company,r.warehouse) for r in rows},{('A','WH-A1')})
        with self.assertRaises(PermissionError):self.fx.result(warehouse='WH-A2')


if __name__=='__main__':unittest.main()
