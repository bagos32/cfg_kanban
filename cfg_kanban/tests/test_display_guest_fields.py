"""Native v15 field-filter regression with fixture SQL; no ERP site or TV contacted."""
import ast
from collections import Counter
import copy
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

from cfg_kanban.tests.test_network_display import Env, Row
from cfg_kanban.tests.test_display_read_access import load_helper

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(os.environ.get('CFG_FRAPPE_SOURCE',ROOT.parents[1]/'frappe/frappe'))
NATIVE=SOURCE/'model/db_query.py' if (SOURCE/'model/db_query.py').is_file() else SOURCE/'db_query.py'


def native_query(frappe, field_reader, sql):
    original=next(n for n in ast.parse(NATIVE.read_text()).body if isinstance(n,ast.ClassDef) and n.name=='DatabaseQuery')
    names={'__init__','execute','check_read_permission','_set_permission_map','apply_fieldlevel_read_permissions','remove_field'}
    original.body=[n for n in original.body if isinstance(n,ast.FunctionDef) and n.name in names]
    namespace={'frappe':frappe,'Counter':Counter,'DefaultOrderBy':'creation desc','cint':lambda x:int(x or 0),
        'sbool':bool,'copy':copy,'json':json,'is_virtual_doctype':lambda dt:False,'get_permitted_fields':field_reader,
        'OPTIONAL_FIELDS':{'name','owner','creation','modified','modified_by','docstatus','idx'}}
    exec(compile(ast.Module(body=[original],type_ignores=[]),str(NATIVE),'exec'),namespace)
    native=namespace['DatabaseQuery']
    native.get_table_columns=lambda query:['name','company']
    def build(query):
        query.apply_fieldlevel_read_permissions()
        return sql(query)
    native.build_and_run=build
    return native


@unittest.skipUnless(NATIVE.is_file(),'Provide CFG_FRAPPE_SOURCE for the native v15 Guest field regression')
class NativeGuestFieldTests(unittest.TestCase):
    def setUp(self):
        self.e=Env();self.addCleanup(self.e.close)
        self.device=self.e.approve();self.calls=[];self.field_denied=False
        self.e.frappe.has_permission=lambda doctype, ptype=None, user=None, throw=False, **k:self.permission(user,ptype)
        self.e.frappe.only_has_select_perm=lambda *a,**k:False
        reportview=types.ModuleType('frappe.desk.reportview')
        # Inputs in these probes are explicit flat columns only. SQL parsing is
        # not simulated or accepted by the display reader.
        reportview.extract_fieldnames=lambda field:[field]
        self.module_patch=patch.dict(sys.modules,{'frappe':types.ModuleType('frappe'),
            'frappe.desk':types.ModuleType('frappe.desk'),'frappe.desk.reportview':reportview})
        self.module_patch.start();self.addCleanup(self.module_patch.stop)
        def field_reader(doctype, user=None, **kwargs):
            user=user or self.e.frappe.session.user
            self.calls.append((doctype,user,kwargs))
            fields=set(self.e.permitted_fields(doctype))|{'name','creation','modified','owner'} if user=='OFFICE' else {'name','creation','modified','owner'}
            if self.field_denied:fields.discard('good_qty')
            return list(fields)
        self.field_reader=field_reader
        def sql(query):
            self.assertFalse(query.flags.ignore_permissions)
            self.assertEqual(query.user,'OFFICE')
            return self.e.get_list(query.doctype,fields=query.fields,filters=query.filters,user=query.user,
                limit_page_length=query.limit_page_length or 1001)
        self.native=native_query(self.e.frappe,field_reader,sql)
        self.helper=load_helper(self.native,self.e.frappe,field_reader)
        self.e.prod['readable_rows']=self.helper['readable_rows']
        self.e.prod['get_permitted_fields']=field_reader
    def permission(self,user,ptype):
        if user!='OFFICE' or ptype!='read':raise PermissionError('Read rejected')
        return True
    def legacy_reader(self):
        # Before this correction only the initial DocType guard was delegated.
        # Preserve that guard, inheriting the real v15 Guest-based field filter.
        fixed=self.helper['_DisplayReadQuery']
        legacy=type('PreviousDisplayRead',(self.native,),{'_set_permission_map':fixed._set_permission_map})
        return lambda doctype,**kw:legacy(doctype,user=kw['user']).execute(ignore_permissions=False,**kw)
    def test_reproduces_empty_tv_with_business_links_stripped_from_guest_query(self):
        office=self.e.dash._execution_rows(self.e.profile,['RINSE','PACK'])
        self.assertEqual(len(office),1)
        self.e.prod['readable_rows']=self.legacy_reader()
        data=self.e.prod['snapshot'](self.device,self.e.profile)
        self.assertTrue(all(not station['rows'] for station in data['stations']))
        self.assertEqual(data['statistics']['running'],0)
        self.assertTrue(any(user=='Guest' for _,user,_ in self.calls))
        self.assertEqual(self.e.frappe.session.user,'Guest')
    def test_guest_tv_matches_office_active_paused_and_queued_jobs_after_correction(self):
        template=dict(self.e.data['CFG Kanban Process Execution']['EXEC'])
        original=self.e.data['CFG Kanban Process Execution']['EXEC'];original.target_qty=50;original.good_qty=46
        self.e.add('Workstation','ASSEMBLE')
        self.e.profile.workstations.append(Row(workstation='ASSEMBLE',enabled=1,display_order=3,idx=3))
        self.e.add('Item','BULK',item_name='Bulk product',item_group='Food')
        cycle=dict(self.e.data['CFG Kanban Cycle']['CYCLE']);cycle.pop('name');cycle.pop('doctype');cycle['item_code']='BULK'
        self.e.add('CFG Kanban Cycle','BULK-CYCLE',**cycle)
        fixtures=[('Blocked','ASSEMBLE',20,0),('Paused','RINSE',50,14),('Paused','RINSE',5,5),
                  ('Paused','PACK',50,0),('Paused','PACK',5,0),('Ready','RINSE',65,0),
                  ('Ready','ASSEMBLE',65,0),('Waiting Input','PACK',65,0),('Blocked','PACK',65,0)]
        for index,(status,station,target,good) in enumerate(fixtures):
            values={k:v for k,v in template.items() if k not in ('doctype','name')}
            values.update(status=status,workstation=station,target_qty=target,good_qty=good,blocked=int(status=='Blocked'))
            if index==0:values['kanban_cycle']='BULK-CYCLE'
            self.e.add('CFG Kanban Process Execution','EXEC-'+str(index),**values)
        before=list(self.e.writes)
        office=self.e.dash._execution_rows(self.e.profile,['RINSE','PACK','ASSEMBLE'])
        self.assertEqual(len(office),10)
        snapshot=self.e.prod['snapshot'](self.device,self.e.profile)
        rows=[row for station in snapshot['stations'] for row in station['rows']]
        self.assertEqual({r.name for r in office},{r['name'] for r in rows})
        self.assertEqual(snapshot['statistics'],self.e.dash._statistics(office))
        self.assertEqual(snapshot['statistics']['running'],1)
        self.assertEqual(snapshot['statistics']['paused'],4)
        self.assertEqual(snapshot['statistics']['ready'],2)
        self.assertEqual(snapshot['statistics']['blocked'],2)
        self.assertEqual(snapshot['statistics']['good_qty'],65)
        self.assertEqual(snapshot['statistics']['target_qty'],440)
        self.assertEqual({r['item_code'] for r in rows},{'RAW','BULK'})
        self.assertTrue(any(r['job_card']=='JC' and r['work_order']=='WO' and r['good_qty']==46 for r in rows))
        self.assertTrue(all(user=='OFFICE' for _,user,_ in self.calls))
        self.assertTrue(all(kwargs['permission_type']=='read' for _,_,kwargs in self.calls))
        self.assertTrue(any(kwargs.get('ignore_virtual') for _,_,kwargs in self.calls))
        self.assertEqual(self.e.frappe.session.user,'Guest');self.assertEqual(self.e.writes,before)
    def test_field_rights_are_checked_for_the_approver_without_silently_dropping_required_fields(self):
        self.field_denied=True
        with self.assertRaisesRegex(PermissionError,'required production fields'):
            self.helper['readable_rows']('CFG Kanban Process Execution',user='OFFICE',fields=['name','good_qty'],filters={},limit_page_length=10)
        self.assertEqual(self.e.frappe.session.user,'Guest')
    def test_no_wildcards_joins_aliases_expressions_or_empty_field_lists(self):
        for fields in (['*'],['name as alias'],['company.name'],['count(name)'],['`name`'],[],['name',None],'name'):
            with self.subTest(fields=fields),self.assertRaisesRegex(PermissionError,'plain field names'):
                self.helper['readable_rows']('Company',user='OFFICE',fields=fields,filters={},limit_page_length=10)
    def test_company_and_native_row_permissions_are_not_bypassed(self):
        values=dict(self.e.data['CFG Kanban Cycle']['CYCLE']);values.pop('doctype');values.pop('name');values['company']='B'
        self.e.add('CFG Kanban Cycle','B-CYCLE',**values)
        rows=self.helper['readable_rows']('CFG Kanban Cycle',user='OFFICE',fields=['name','company'],filters={},limit_page_length=10)
        self.assertEqual([r.name for r in rows],['CYCLE'])
        self.e.hidden.add(('CFG Kanban Cycle','CYCLE'))
        self.assertEqual(self.helper['readable_rows']('CFG Kanban Cycle',user='OFFICE',fields=['name','company'],filters={},limit_page_length=10),[])
    def test_warm_snapshot_is_still_rejected_when_approver_field_access_is_removed(self):
        self.e.prod['snapshot'](self.device,self.e.profile);self.field_denied=True
        with self.assertRaises(PermissionError):self.e.prod['snapshot'](self.device,self.e.profile)
        self.assertEqual(self.e.frappe.session.user,'Guest')
    def test_old_empty_cache_is_not_reused_after_fix(self):
        # Build the precise old v1 key; cache generation changed independently of
        # profile/config edits so deploying cannot reuse its empty projection.
        import hashlib
        basis={'site':self.e.local.site,'company':self.device.company,'authority':self.device.authorized_by,
               'profile':self.e.profile.as_dict(),'version':1}
        key='cfg-display-snapshot:'+hashlib.sha256(json.dumps(basis,sort_keys=True,default=str).encode()).hexdigest()
        self.e.cache.set_value(key,{'rows':[],'dependencies':{},'created':0,'updated_at':'old'},expires_in_sec=30)
        current=self.e.prod['snapshot'](self.device,self.e.profile)
        self.assertEqual(current['statistics']['running'],1)
        self.assertNotEqual(current['updated_at'],'old')


if __name__=='__main__':unittest.main()
