"""Delegated Guest display reads, using the native v15 query order when available.

Set CFG_FRAPPE_SOURCE to the frappe package containing model/db_query.py, or to
our version-pinned flat compatibility-source folder. No real database is used.
"""
import ast
from collections import Counter
import copy
import json
import os
from pathlib import Path
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get('CFG_FRAPPE_SOURCE', ROOT.parent.parent / 'frappe' / 'frappe'))
NATIVE = SOURCE / 'model/db_query.py' if (SOURCE / 'model/db_query.py').is_file() else SOURCE / 'db_query.py'


class Row(dict):
    def __getattr__(self, key):
        return self.get(key)
    def __setattr__(self, key, value):
        self[key] = value


def load_helper(base, frappe, field_reader=None):
    source = ast.parse((ROOT / 'services/display_read_access.py').read_text())
    source.body = [n for n in source.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    namespace = {'frappe': frappe, 'DatabaseQuery': base,
                 'get_permitted_fields': field_reader or (lambda *a, **k: ['name', 'company'])}
    exec(compile(source, 'display_read_access.py', 'exec'), namespace)
    return namespace


class DisplayReadContractTests(unittest.TestCase):
    def test_identity_is_set_at_construction_and_no_permission_bypass(self):
        calls = []
        class Query:
            def __init__(self, doctype, user=None):
                calls.append(('construct', doctype, user))
            def execute(self, **kwargs):
                calls.append(('execute', kwargs));return [{'name': 'A'}]
        frappe = Row(PermissionError=PermissionError, throw=lambda msg, error: (_ for _ in ()).throw(error(msg)))
        reader = load_helper(Query, frappe)['readable_rows']
        result = reader('Company', user='OFFICE', fields=['name'], filters={'name':'A'}, limit_page_length=1)
        self.assertEqual(result, [{'name':'A'}])
        self.assertEqual(calls[0], ('construct','Company','OFFICE'))
        self.assertIs(calls[1][1]['ignore_permissions'], False)
        self.assertEqual(calls[1][1]['user'], 'OFFICE')
        reader('Sales Order Item', user='OFFICE', fields=['name'], filters={'parent':'SO'}, limit_page_length=1,
               parent_doctype='Sales Order', or_filters=[['name','=','SOI']], distinct=True)
        self.assertEqual(calls[-1][1]['parent_doctype'],'Sales Order')
        self.assertTrue(calls[-1][1]['distinct'])
        self.assertEqual(calls[-1][1]['or_filters'],[['name','=','SOI']])
        for user in (None, '', 'Guest'):
            with self.assertRaises(PermissionError):
                reader('Company', user=user, fields=['name'], filters={}, limit_page_length=1)


class DisplayFieldContractTests(unittest.TestCase):
    def setUp(self):
        self.calls=[];self.allowed=['name','company','good_qty']
        self.frappe=Row(session=Row(user='Guest'),PermissionError=PermissionError,
            throw=lambda msg,error:(_ for _ in ()).throw(error(msg)))
        class Query:
            def __init__(query,doctype,user=None):
                query.doctype=doctype;query.user=user;query.parent_doctype=None;query.flags=Row(ignore_permissions=False)
            def execute(query,**kwargs):
                query.fields=kwargs['fields'];query.flags.ignore_permissions=kwargs['ignore_permissions']
                query.apply_fieldlevel_read_permissions()
                return list(query.fields)
        def rights(*args,**kwargs):
            self.calls.append((args,kwargs));return self.allowed
        self.helper=load_helper(Query,self.frappe,rights)
    def test_field_validation_uses_approver_read_rights_without_changing_guest(self):
        fields=self.helper['readable_rows']('Company',user='OFFICE',fields=['name','company','company'],filters={},limit_page_length=1)
        self.assertEqual(fields,['name','company'])
        self.assertEqual(self.calls[0][1],dict(parenttype=None,user='OFFICE',permission_type='read',ignore_virtual=True))
        self.assertEqual(self.frappe.session.user,'Guest')
    def test_missing_approver_field_permission_rejects_the_whole_read(self):
        self.allowed=['name']
        with self.assertRaises(PermissionError):
            self.helper['readable_rows']('Execution',user='OFFICE',fields=['name','good_qty'],filters={},limit_page_length=1)
    def test_query_expressions_are_not_a_supported_display_projection(self):
        for fields in (['*'],['name as alias'],['parent.name'],['count(name)'],[],None):
            with self.subTest(fields=fields),self.assertRaises(PermissionError):
                self.helper['readable_rows']('Company',user='OFFICE',fields=fields,filters={},limit_page_length=1)


@unittest.skipUnless(NATIVE.is_file(), 'Provide CFG_FRAPPE_SOURCE for native v15 query-order regression')
class NativeDisplayReadTests(unittest.TestCase):
    def setUp(self):
        self.calls=[];self.allowed=True;self.guest_select=False
        def has_permission(doctype, ptype=None, user=None, throw=False, **kwargs):
            self.calls.append((doctype,ptype,user))
            granted = user == 'OFFICE' and self.allowed and ptype == 'read'
            if not granted and throw:
                raise PermissionError('Read denied for '+str(user))
            return granted
        self.frappe=Row(session=Row(user='Guest'),_dict=Row,has_permission=has_permission,
            only_has_select_perm=lambda *a,**k:self.guest_select,PermissionError=PermissionError,
            throw=lambda msg,error:(_ for _ in ()).throw(error(msg)))
        module=ast.parse(NATIVE.read_text())
        original=next(n for n in module.body if isinstance(n,ast.ClassDef) and n.name=='DatabaseQuery')
        names={'__init__','execute','check_read_permission','_set_permission_map'}
        original.body=[n for n in original.body if isinstance(n,ast.FunctionDef) and n.name in names]
        namespace={'frappe':self.frappe,'Counter':Counter,'DefaultOrderBy':'creation desc',
                   'cint':lambda x:int(x or 0),'sbool':bool,'copy':copy,'json':json,'is_virtual_doctype':lambda dt:False}
        exec(compile(ast.Module(body=[original],type_ignores=[]),str(NATIVE),'exec'),namespace)
        self.native=namespace['DatabaseQuery']
        self.native.get_table_columns=lambda query:['name','company']
        def build(query):
            # SQL is replaced with a tiny data fixture; native identity and the
            # initial DocType Read guard above are not replaced.
            self.assertFalse(query.flags.ignore_permissions)
            self.assertEqual(query.user,'OFFICE')
            rows=[{'name':'ROW-A','company':'A'},{'name':'ROW-B','company':'B'}]
            return [r for r in rows if r['company']=='A' and all(r.get(k)==v for k,v in (query.filters or {}).items())]
        self.native.build_and_run=build
        self.helper=load_helper(self.native,self.frappe)

    def test_native_v15_reproduces_guest_denial_before_execute_user_is_applied(self):
        # This is precisely what v15 frappe.get_list(doctype,user='OFFICE') does.
        with self.assertRaisesRegex(PermissionError,'Guest'):
            self.native('Company').execute(user='OFFICE',fields=['name'],filters={})
        self.assertEqual(self.calls[0],('Company','read','Guest'))

    def test_guest_request_reads_only_under_explicit_approving_authority(self):
        rows=self.helper['readable_rows']('Company',user='OFFICE',fields=['name','company'],
                                         filters={'company':'A'},limit_page_length=100)
        self.assertEqual(rows,[{'name':'ROW-A','company':'A'}])
        self.assertEqual(self.calls[0],('Company','read','OFFICE'))
        self.assertEqual(self.frappe.session.user,'Guest')

    def test_revoked_authorizer_read_access_is_still_rejected(self):
        self.allowed=False
        with self.assertRaises(PermissionError):
            self.helper['readable_rows']('Company',user='OFFICE',fields=['name'],filters={},limit_page_length=1)
        self.assertEqual(self.frappe.session.user,'Guest')

    def test_guest_select_only_permission_does_not_replace_office_read_check(self):
        self.guest_select=True
        self.helper['readable_rows']('Company',user='OFFICE',fields=['name'],filters={},limit_page_length=1)
        self.assertEqual(self.calls[0],('Company','read','OFFICE'))
        self.allowed=False
        with self.assertRaises(PermissionError):
            self.helper['readable_rows']('Company',user='OFFICE',fields=['name'],filters={},limit_page_length=1)

if __name__=='__main__':
    unittest.main()
