"""Optional Warehouse refresh is quiet and denied data stays inaccessible."""
import ast
import copy
import datetime as dt
import hashlib
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cfg_kanban.services import permission_bridge_model as model
from cfg_kanban.tests.test_custody import Row
from cfg_kanban.tests.test_permission_bridge import ChildDocument

ROOT=Path(__file__).resolve().parents[1]


def functions(relative,names,namespace):
    body=[n for n in ast.parse((ROOT/relative).read_text()).body if isinstance(n,ast.FunctionDef)and n.name in names]
    for n in body:n.decorator_list=[]
    exec(compile(ast.Module(body=body,type_ignores=[]),relative,'exec'),namespace)
    return namespace


class WarehouseProbeTests(unittest.TestCase):
    def setUp(self):
        self.readable=False;self.exists=True;self.markers=[];self.messages=[]
        self.warehouse=Row(name='LORRY',company='C1',check_permission=Mock(side_effect=AssertionError('Throwing optional permission check')))
        self.operator=Row(employee='OP',erp_bridge_roles=[Row(erp_role='Stock Manager',company='C1')])
        self.auth=Mock(return_value=(self.operator,Row(name='SESSION')))
        def permission(doctype,ptype='read',doc=None,throw=True):
            self.assertEqual((doctype,ptype,doc),('Warehouse','read','LORRY'))
            if throw and not self.readable:
                self.messages.append('Not permitted');raise PermissionError('No permission for Warehouse')
            return self.readable
        def value(doctype,filters,fields,**kwargs):
            self.markers.append((doctype,copy.deepcopy(filters),fields));return '2026-12-11 10:00:00'
        self.f=Row(has_permission=Mock(side_effect=permission),get_doc=Mock(return_value=self.warehouse),
            get_all=lambda *a,**k:[],db=Row(exists=lambda *a:self.exists,get_value=value),
            session=Row(user='stock@example.invalid'))
        self.api=functions('api/logistics.py',{'get_logistics_live_revision'},dict(frappe=self.f,
            hashlib=hashlib,now_datetime=lambda:dt.datetime(2026,12,11,10),require_operator=self.auth,
            _authorized_route_names=lambda profile:set(),_responsibilities=lambda profile:set(),_can_view_all=lambda profile:False))

    def probe(self,warehouse='LORRY'):
        return self.api['get_logistics_live_revision']('TOKEN',selected_warehouse=warehouse)

    def test_mirror_only_terminal_does_not_raise_or_probe_denied_warehouse_stock(self):
        result=self.probe();self.assertFalse(result['stock_revision_available']);self.assertEqual(self.messages,[])
        self.f.has_permission.assert_called_once_with('Warehouse',ptype='read',doc='LORRY',throw=False)
        self.f.get_doc.assert_not_called();self.warehouse.check_permission.assert_not_called()
        self.assertFalse(any(kind in ('Stock Ledger Entry','CFG Kanban Handling Unit')for kind,_,_ in self.markers))
        self.assertEqual(len(result['revision']),64)
        self.assertNotIn('Stock Manager',json.dumps(result,default=str))
        self.auth.assert_called_once_with('TOKEN',touch_activity=False)
        self.assertEqual(self.f.session.user,'stock@example.invalid')

    def test_native_read_retains_exact_warehouse_and_company_markers(self):
        self.readable=True;result=self.probe();self.assertTrue(result['stock_revision_available'])
        stock=[(kind,filters)for kind,filters,_ in self.markers if kind in ('Stock Ledger Entry','CFG Kanban Handling Unit')]
        self.assertEqual(stock,[('Stock Ledger Entry',{'warehouse':'LORRY','company':'C1'}),
            ('CFG Kanban Handling Unit',{'current_warehouse':'LORRY','inventory_company':'C1'})])
        self.assertEqual(self.messages,[])

    def test_revoking_native_read_changes_revision_without_repeated_permission_messages(self):
        self.readable=True;first=self.probe();self.readable=False;second=self.probe()
        self.assertNotEqual(first['revision'],second['revision']);self.assertFalse(second['stock_revision_available'])
        self.assertEqual(self.messages,[])

    def test_missing_invalid_and_unselected_warehouse_do_not_attempt_document_reads(self):
        for name in (None,'',{},['LORRY'],'x'*141):
            result=self.probe(name);self.assertNotEqual(result['stock_revision_available'],True)
        self.exists=False;self.assertFalse(self.probe()['stock_revision_available'])
        self.f.has_permission.assert_not_called();self.f.get_doc.assert_not_called()

    def test_operator_denial_still_blocks_the_request(self):
        self.auth.side_effect=PermissionError('Operator session expired')
        with self.assertRaisesRegex(PermissionError,'session expired'):self.probe()
        self.assertEqual(self.markers,[])


class MirrorIndicatorTests(unittest.TestCase):
    def test_plain_profiles_have_no_mirror_indicator(self):
        for rows in ([],[Row(company='C1',erp_role='Administrator')],[Row(company='',erp_role='Stock Manager')]):
            self.assertIsNone(model.profile_status(rows))

    def test_child_documents_and_mappings_produce_only_configuration_counts(self):
        rows=[ChildDocument(company='C1',erp_role='Stock Manager'),Row(company='C2',erp_role='Stock Manager')]
        before=copy.deepcopy(rows);value=model.profile_status(rows)
        self.assertEqual(value['state'],'configured');self.assertEqual(value['label'],'Mirror configured')
        self.assertEqual((value['role_count'],value['company_count']),(1,2))
        for text in ('Stock Manager','C1','C2','execution_user','session_token'):
            self.assertNotIn(text,json.dumps(value))
        self.assertEqual(rows[0].__dict__,before[0].__dict__)

    def test_configured_is_not_an_effective_permission_or_active_role_claim(self):
        rows=[Row(company='C1',erp_role='Stock Manager',effective_until='2026-01-01')]
        self.assertEqual(model.profile_status(rows)['state'],'configured')
        self.assertEqual(model.selected_roles(rows,{'company':'C1'},{'Stock Manager'},dt.date(2026,12,11)),[])
        self.assertFalse(model.allowed([],['Stock Manager'],'read'))
        self.assertNotIn('active',model.profile_status(rows))

    def test_public_identity_and_logistics_summary_include_same_safe_indicator(self):
        profile=Row(name='PROFILE',employee='OP',kanban_role='Operator',responsibilities=[],erp_bridge_roles=[Row(company='C1',erp_role='Stock Manager')],can_start=1)
        session=Row(name='SESSION');authority=types.ModuleType('cfg_kanban.services.authority')
        authority.resolve_authorities=lambda p:dict(roles=[],capabilities=[],legacy_fallback_active=False,legacy_fallback=False)
        f=Row(db=Row(get_value=lambda *a,**k:'Operator'))
        with patch.dict(sys.modules,{authority.__name__:authority}):
            ns=functions('services/operator_auth.py',{'public_operator'},dict(frappe=f,cint=lambda n:int(n or 0),ACTION_FLAGS={}))
            identity=ns['public_operator'](profile,session)
        ns=functions('api/logistics.py',{'_operator_summary'},dict(frappe=f,
            _responsibilities=lambda p:set(),_can_view_all=lambda p:False,can_stock_retag=lambda p:False))
        summary=ns['_operator_summary'](profile,session)
        self.assertEqual(summary['permission_bridge'],identity['permission_bridge'])
        self.assertEqual(summary['permission_bridge']['state'],'configured')


if __name__=='__main__':unittest.main()
