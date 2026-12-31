"""Actual additive setup with native permission-utility adapters; not Bench acceptance."""
from copy import deepcopy
import sys
from types import ModuleType
from unittest import TestCase
from unittest.mock import patch
from cfg_kanban.tests.genealogy_fixture import Fixture, Meta, Row, ROLE


class TestGenealogySetup(TestCase):
    def setUp(self):
        self.fx=Fixture();self.addCleanup(self.fx.close);self.f=self.fx.f;self.setup=self.fx.load('genealogy_setup')
        self.roles=set();self.custom={};self.calls=[]
        self.standard={dt:deepcopy(self.fx.meta[dt].permissions) for dt in self.setup.READ_TYPES}
        for rows in self.standard.values():rows[:]=[row for row in rows if row.role!=ROLE]
        self.standard['Item'].append(Row(role=ROLE,permlevel=0,read=0,create=1,write=1,export=1))
        self.standard['Item'].append(Row(role='Other Role',permlevel=1,read=1,write=1))
        self.standard['Item'].append(Row(role=ROLE,permlevel=1,read=1,write=0))
        self.standard['Item'].append(Row(role=ROLE,permlevel=0,if_owner=1,read=1,write=0))
        self.original=deepcopy(self.standard)
        self.f.get_meta=lambda dt,**kwargs:Row(permissions=self.custom.get(dt,self.standard[dt]))
        self.f.clear_cache=lambda **kwargs:None
        self.f.db.exists=lambda dt,name: name in self.roles if dt=='Role' else name in self.standard if dt=='DocType' else False
        self.f.db.get_value=self.value;self.f.get_doc=self.doc
        module=ModuleType('frappe.permissions');module.add_permission=self.add;module.update_permission_property=self.update
        self.patching=patch.dict(sys.modules,{'frappe.permissions':module});self.patching.start();self.addCleanup(self.patching.stop)
    def value(self,dt,filters,field,**kwargs):
        self.assertEqual(dt,'Custom DocPerm')
        return 'MATCH' if any(all(row.get(k)==v for k,v in filters.items() if k!='parent') for row in self.custom.get(filters['parent'],[])) else None
    def doc(self,values):
        self.assertEqual(values['doctype'],'Role');self.assertEqual(values['role_name'],ROLE)
        doc=Row(values);doc.insert=lambda **kwargs:self.roles.add(ROLE) or doc;return doc
    def add(self,dt,role,ptype):
        self.calls.append(('add',dt,role,ptype));rows=self.custom.setdefault(dt,deepcopy(self.standard[dt]))
        if not any(r.role==role and not r.get('permlevel') and not r.get('if_owner') for r in rows):rows.append(Row(role=role,permlevel=0,if_owner=0,read=1))
    def update(self,dt,role,level,right,value):
        self.calls.append(('update',dt,role,right,value))
        for row in self.custom[dt]:
            if row.role==role and int(row.get('permlevel') or 0)==level:row[right]=value
    def test_adds_only_read_no_transaction_or_user_assignment_and_retains_existing_stock_rights(self):
        self.setup.ensure_genealogy();self.assertEqual(self.roles,{ROLE})
        self.assertEqual(len(self.custom),len(self.setup.READ_TYPES))
        for dt,rows in self.custom.items():
            stock=next(r for r in rows if r.role==ROLE);self.assertEqual(stock.read,1)
            for right in self.setup.OTHER_RIGHTS:self.assertEqual(stock.get(right) or 0,next((r.get(right) or 0 for r in self.original[dt] if r.role==ROLE),0))
            self.assertEqual([dict(r) for r in rows if r.role!=ROLE],[dict(r) for r in self.original[dt] if r.role!=ROLE])
        self.assertTrue(all(dt not in self.custom for dt in ('Stock Entry','Work Order','Job Card','User','Employee','File','Has Role')))
        self.assertEqual(next(r for r in self.custom['Item'] if r.role==ROLE).write,1)
    def test_repeated_migration_is_idempotent_and_preserves_other_roles(self):
        self.setup.ensure_genealogy();once=deepcopy(self.custom);self.setup.ensure_genealogy();self.assertEqual(once,self.custom)
        self.assertTrue(all(c[3]=='read' for c in self.calls))
    def test_unexpected_native_utility_mutation_fails_the_migration_guard(self):
        original=self.update
        def unsafe(dt,role,level,right,value):
            original(dt,role,level,right,value);self.custom[dt][0]['create']=1
        sys.modules['frappe.permissions'].update_permission_property=unsafe
        with self.assertRaisesRegex(ValueError,'protected permission'):self.setup.ensure_genealogy()
