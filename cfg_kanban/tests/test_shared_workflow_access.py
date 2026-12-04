"""Offline permission/identity regressions; native Frappe site acceptance is separate."""
import copy
import json
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.services import shared_workflow_access as access
from cfg_kanban.tests.test_vehicle_overview import Row

CASE = 'CFG Kanban Return Case'
SESSION = 'CFG Kanban Delivery Session'
ROOT = Path(__file__).resolve().parents[1]


class Record(Row):
    def check_permission(self, ptype):
        return self["native_check"](ptype)


class TestSharedWorkflowAccess(unittest.TestCase):
    def setUp(self):
        self.user = 'terminal@example.com'
        self.rules = {'Employee': [Row(doc='EMP-SELF')]}
        self.meta = {}; self.strict = True; self.role = True; self.controller = True
        self.print_role = False; self.shared = False; self.rows = []; self.queries = []
        self.operator = Row(employee='EMP-SELF')
        self.session = Row(employee='EMP-SELF', terminal_user=self.user)
        self.f = Row(session=Row(user=self.user), PermissionError=PermissionError,
            throw=lambda message, kind=ValueError:(_ for _ in ()).throw(kind(message)),
            get_meta=lambda dt:self.meta[dt], get_system_settings=lambda key:self.strict)
        self.f.permissions = Row(
            has_controller_permissions=lambda *a, **kw:self.controller,
            get_role_permissions=lambda *a, **kw:dict(read=self.role, print=self.print_role),
            get_user_permissions=lambda user:self.rules,
            get_allowed_docs_for_doctype=lambda rules, dt:[r.doc for r in rules if not r.get('applicable_for') or r.applicable_for==dt])
        self.f.has_permission = lambda dt, doc, ptype:self.native(doc, ptype)
        self.f.get_list = self.native_rows
        self.addCleanup(lambda:self.assertIsNone(access.current_operator(self.f)))

    def metadata(self, dt, *fields):
        links = [Row(fieldname=f, options=t, ignore_user_permissions=0) for f,t in fields]
        meta = Row(name=dt,issingle=0,istable=0)
        meta.get_link_fields = lambda:list(links)
        self.meta[dt]=meta
        return meta

    def doc(self, dt=CASE, name='CASE-1', **values):
        if dt not in self.meta:
            self.metadata(dt, ('created_by_operator','Employee'), ('selling_company','Company'))
        doc = Record(doctype=dt, name=name, owner='creator@example.com', meta=self.meta[dt],
            created_by_operator='EMP-OTHER', selling_company='A')
        doc.update(values);doc.get_all_children=lambda:doc.get('_children',[])
        doc.native_check=lambda ptype:self.require_native(doc,ptype)
        return doc

    def native(self, doc, ptype, *, meta=None):
        if self.shared:return True
        if not self.controller or not (self.role if ptype=='read' else self.print_role):return False
        def allowed(doctype):
            return self.f.permissions.get_allowed_docs_for_doctype(self.rules.get(doctype,[]),doc.doctype)
        if allowed(doc.doctype) and doc.name not in allowed(doc.doctype):return False
        for row in [doc,*doc.get_all_children()]:
            for field in (meta if row is doc and meta else self.meta[row.doctype]).get_link_fields():
                if field.ignore_user_permissions or (not self.strict and not row.get(field.fieldname)):continue
                permitted=allowed(field.options)
                if permitted and str(row.get(field.fieldname)) not in permitted:return False
        return True

    def require_native(self, doc, ptype):
        if not self.native(doc,ptype):raise PermissionError('Native '+ptype+' denied')

    @contextmanager
    def scope(self):
        with access.operator_scope(self.operator,self.session,framework=self.f):yield

    def read(self, doc):return access.check_read(doc,framework=self.f)

    def native_rows(self, dt, **kwargs):
        return self.execute_query(dt,self.meta[dt],kwargs)

    def execute_query(self, dt, meta, kwargs):
        self.queries.append((dt,kwargs,meta))
        rows=[d for d in self.rows if d.doctype==dt and self.native(d,'read',meta=meta)]
        if kwargs.get('pluck'):return [r[kwargs['pluck']] for r in rows]
        return rows

    @contextmanager
    def query_engine(self, fail=False):
        fixture=self
        class DatabaseQuery:
            def __init__(self,doctype,user=None):
                self.doctype=doctype;self.user=user;self._doctype_meta=fixture.meta[doctype]
                self.flags=Row(ignore_permissions=False)
            @property
            def doctype_meta(self):return self._doctype_meta
            def add_user_permissions(self,rules):
                self.evaluated_meta=self.doctype_meta
                if fail:raise RuntimeError('Native query failed')
            def execute(self,**kwargs):
                self.add_user_permissions(fixture.rules)
                fixture.last_query=self
                return fixture.execute_query(self.doctype,self.evaluated_meta,kwargs)
        module=types.ModuleType('frappe.model.db_query');module.DatabaseQuery=DatabaseQuery
        with patch.dict(sys.modules,{'frappe':self.f,'frappe.model':types.ModuleType('frappe.model'),module.__name__:module}):yield

    def test_catalogued_audit_fields_exist_and_are_employee_links(self):
        schemas={json.loads(p.read_text())['name']:json.loads(p.read_text())
            for p in (ROOT/'cfg_kanban/doctype').glob('*/*.json')}
        for dt,fields in access.AUDIT_EMPLOYEES.items():
            schema={f['fieldname']:f for f in schemas[dt]['fields']}
            for field in fields:
                with self.subTest(dt=dt,field=field):
                    self.assertEqual((schema[field]['fieldtype'],schema[field]['options']),('Link','Employee'))
        protected={'CFG Kanban Delivery Trip':'driver','CFG Kanban Task':'assigned_employee',
            'CFG Kanban Process Task':'assigned_employee','CFG Kanban Process Execution':'operator',
            'CFG Kanban Mobile Print Job':'operator','CFG Kanban Media':'operator_employee',
            'CFG Kanban Employee Competency':'employee','CFG Kanban Operator Profile':'employee',
            'CFG Kanban Trip GPS':'source_employee','CFG Kanban Cycle':'job_owner'}
        for dt,field in protected.items():self.assertNotIn(field,access.AUDIT_EMPLOYEES.get(dt,()))

    def test_each_catalogued_audit_link_allows_only_scoped_read_with_immutable_audit(self):
        for dt,fields in access.AUDIT_EMPLOYEES.items():
            for field in fields:
                with self.subTest(dt=dt,field=field):
                    self.metadata(dt,(field,'Employee'),('company','Company'))
                    doc=self.doc(dt,**{field:'EMP-OTHER','company':'A'})
                    with self.assertRaises(PermissionError):self.read(doc)
                    with self.scope():self.read(doc)
                    self.assertEqual(doc[field],'EMP-OTHER')
                    with self.assertRaises(PermissionError):self.read(doc)
                    self.assertFalse(any(f.ignore_user_permissions for f in self.meta[dt].get_link_fields()))

    def test_strict_blank_audit_can_be_read_but_blank_company_cannot(self):
        doc=self.doc(created_by_operator=None)
        with self.scope():
            self.read(doc)
            self.rules['Company']=[Row(doc='A')];doc.selling_company=None
            with self.assertRaises(PermissionError):self.read(doc)

    def test_company_customer_warehouse_root_and_new_employee_links_still_deny(self):
        for target,field in [('Company','selling_company'),('Customer','customer'),('Warehouse','warehouse'),('Employee','assigned_employee')]:
            with self.subTest(target=target):
                self.metadata(CASE,('created_by_operator','Employee'),(field,target))
                doc=self.doc(**{field:'DENIED'})
                self.rules[target]=[Row(doc='EMP-SELF' if target=='Employee' else 'ALLOWED')]
                with self.scope(),self.assertRaises(PermissionError):self.read(doc)
                if target!='Employee':del self.rules[target]
        doc=self.doc();self.metadata(CASE,('created_by_operator','Employee'))
        self.rules[CASE]=[Row(doc='OTHER-CASE')]
        with self.scope(),self.assertRaises(PermissionError):self.read(doc)

    def test_company_rules_scoped_to_workflow_apply_to_parent_and_children(self):
        doc=self.doc();self.rules['Company']=[Row(doc='B',applicable_for=CASE)]
        with self.scope(),self.assertRaises(PermissionError):self.read(doc)
        self.rules['Company'][0].applicable_for='Sales Invoice'
        with self.scope():self.read(doc)
        childtype='CFG Kanban Manifest Line'
        self.metadata(childtype,('scanned_by','Employee'),('warehouse','Warehouse'))
        child=self.doc(childtype,scanned_by='EMP-OTHER',warehouse='DENIED')
        doc._children=[child];self.rules['Warehouse']=[Row(doc='ALLOWED',applicable_for=CASE)]
        with self.scope(),self.assertRaises(PermissionError):self.read(doc)
        child.warehouse='ALLOWED'
        with self.scope():self.read(doc)

    def test_missing_role_or_controller_denial_cannot_be_overridden(self):
        doc=self.doc()
        for field in ('role','controller'):
            setattr(self,field,False)
            with self.scope(),self.assertRaises(PermissionError):self.read(doc)
            setattr(self,field,True)

    def test_print_requires_its_own_role_and_never_grants_write_create_or_submit(self):
        doc=self.doc()
        with self.scope():
            with self.assertRaises(PermissionError):access.check_print(doc,framework=self.f)
            self.print_role=True;access.check_print(doc,framework=self.f)
            for action in ('write','create','submit','cancel'):
                with self.assertRaises(ValueError):access.check_permission(doc,action,framework=self.f)

    def test_native_share_success_remains_native_and_requires_no_audit_rewrite(self):
        doc=self.doc();self.shared=True
        with self.scope():self.read(doc)
        self.assertEqual(doc.created_by_operator,'EMP-OTHER')

    def test_delivery_session_owner_is_delegated_only_by_current_native_team_check(self):
        self.metadata(SESSION,('started_by_operator','Employee'))
        doc=self.doc(SESSION,started_by_operator='EMP-OTHER')
        self.team_allowed=False
        module=types.ModuleType('cfg_kanban.services.customer_delivery')
        module._can_view_delivery=lambda actor,session:self.team_allowed
        with patch.dict(sys.modules,{module.__name__:module}),self.scope():
            with self.assertRaises(PermissionError):self.read(doc)
            self.team_allowed=True;self.read(doc)
            self.team_allowed=False
            with self.assertRaises(PermissionError):self.read(doc)
        self.assertNotIn('started_by_operator',access.AUDIT_EMPLOYEES[SESSION])

    def test_unscoped_unknown_types_and_unlisted_identity_links_remain_native(self):
        doc=self.doc('CFG Kanban Employee Competency',employee='EMP-OTHER')
        with self.scope(),self.assertRaises(PermissionError):self.read(doc)
        self.metadata(CASE,('created_by_operator','Customer'))
        doc=self.doc();self.rules['Customer']=[Row(doc='ALLOWED')]
        with self.scope(),self.assertRaises(PermissionError):self.read(doc)

    def test_query_exempts_audit_links_but_preserves_role_company_and_original_metadata(self):
        doc=self.doc();self.rows=[doc]
        with self.query_engine():
            self.assertEqual(access.readable_rows(CASE,framework=self.f),[])
            with self.scope():
                self.assertEqual(access.readable_rows(CASE,framework=self.f,pluck='name'),['CASE-1'])
                self.assertIs(self.last_query._doctype_meta,self.meta[CASE])
                self.rules['Company']=[Row(doc='B')]
                self.assertEqual(access.readable_rows(CASE,framework=self.f),[])
                del self.rules['Company'];self.role=False
                self.assertEqual(access.readable_rows(CASE,framework=self.f),[])
            self.assertFalse(self.meta[CASE].get_link_fields()[0].ignore_user_permissions)
            self.role=True;self.assertEqual(access.readable_rows(CASE,framework=self.f),[])

    def test_queries_do_not_exempt_owner_employee_or_accept_another_authority(self):
        self.metadata(SESSION,('started_by_operator','Employee'))
        self.rows=[self.doc(SESSION,started_by_operator='EMP-OTHER')]
        with self.query_engine(),self.scope():
            self.assertEqual(access.readable_rows(SESSION,framework=self.f),[])
            for options in (dict(ignore_permissions=True),dict(user='Administrator')):
                with self.assertRaises(PermissionError):access.readable_rows(SESSION,framework=self.f,**options)

    def test_scope_rejects_terminal_or_employee_changes_and_always_resets(self):
        with self.scope():
            self.f.session.user='someone-else@example.com'
            with self.assertRaises(PermissionError):access.current_operator(self.f)
            self.f.session.user=self.user;self.operator.employee='OTHER'
            with self.assertRaises(PermissionError):access.current_operator(self.f)
        self.operator.employee='EMP-SELF'
        for field,value in [('employee','OTHER'),('terminal_user','OTHER')]:
            old=self.session[field];self.session[field]=value
            with self.assertRaises(PermissionError),self.scope():pass
            self.session[field]=old
        with self.assertRaisesRegex(RuntimeError,'failed'),self.scope():raise RuntimeError('failed')
        self.assertIsNone(access.current_operator(self.f))

    def test_decorator_validates_token_and_resets_scope_on_action_failure(self):
        module=types.ModuleType('cfg_kanban.services.operator_auth')
        def require(token,**kwargs):
            self.assertEqual(kwargs,dict(touch_activity=False))
            if token!='VALID':raise PermissionError('Expired')
            return self.operator,self.session
        module.require_operator=require
        @access.operator_scoped
        def action(operator_session_token):
            self.assertIs(access.current_operator(self.f),self.operator)
            raise ValueError('Action denied')
        with patch.dict(sys.modules,{'frappe':self.f,module.__name__:module}):
            with self.assertRaisesRegex(PermissionError,'Expired'):action('INVALID')
            with self.assertRaisesRegex(ValueError,'Action denied'):action('VALID')
        self.assertIsNone(access.current_operator(self.f))


if __name__=='__main__':unittest.main()
