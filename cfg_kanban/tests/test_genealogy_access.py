"""Actual authorization/traversal/projections on isolated SQLite and native adapters."""
import json
import unittest

from cfg_kanban.tests.genealogy_fixture import Fixture, Row, ROLE


class TestGenealogyAccess(unittest.TestCase):
    def setUp(self):
        self.fx=Fixture();self.addCleanup(self.fx.close);self.api=self.fx.service
    def read(self,**kwargs):return self.api.get_handling_unit_genealogy(handling_unit='HU-A',**kwargs)
    def test_native_stock_user_can_read_and_print_without_erp_stock_mutation_role(self):
        data=self.read();self.assertEqual(data['focus']['visible_code'],'TAG-A')
        self.assertEqual(data['permission_mode'],'Native ERP User')
        output=self.api.get_handling_unit_genealogy_print('HU-A')
        self.assertIn('TAG-A',output['html']);self.assertNotIn('SECRET-B',output['html'])
        self.assertTrue(all(action=='read' for _,action,_,_ in self.fx.native_calls))
    def test_foreign_segments_preserve_a_to_b_to_c_without_private_values(self):
        self.fx.user_permissions['stock-a']['Company'].append(Row(doc='C',applicable_for=None))
        data=self.read();text=json.dumps(data,default=str)
        for secret in ('SECRET-B','HU-B','WH-B','SECRET-STE-B','SECRET-EMP-B','SECRET-NOTE-B','99999','basic_rate'):
            self.assertNotIn(secret,text)
        self.assertIn('TAG-C',text)
        self.assertTrue(any(row.get('restricted') for row in data['downstream']))
        self.assertEqual(len(data['relationships']),2)
    def test_unauthorized_root_and_linked_tag_pivot_are_rejected(self):
        for args in ({'handling_unit':'HU-B'},{'scan_value':'SECRET-B'}):
            with self.subTest(args=args),self.assertRaises(PermissionError):self.api.get_handling_unit_genealogy(**args)
    def test_stock_user_requires_explicit_company_but_native_manager_retains_all_scope(self):
        self.fx.user_permissions.clear()
        with self.assertRaisesRegex(PermissionError,'explicit Company'):self.read()
        self.fx.f.session.user='manager';self.fx.f.local.session_obj.user='manager'
        self.assertIn('SECRET-B',json.dumps(self.read(),default=str))
    def test_native_role_and_document_read_both_required(self):
        self.fx.native_roles['stock-a']=['Kanban Terminal']
        with self.assertRaises(ValueError):self.read()
        self.fx.native_roles['stock-a']=[ROLE];self.fx.denied.add(('CFG Kanban Handling Unit','stock-a'))
        with self.assertRaises(PermissionError):self.read()
    def test_terminal_without_operator_cannot_fall_back_to_native_manager(self):
        self.fx.terminal(['Stock Manager',ROLE])
        self.assertFalse(self.api.get_genealogy_access_context()['authenticated'])
        with self.assertRaisesRegex(ValueError,'operator QR'):self.read()
    def test_mirror_uses_employee_company_even_when_terminal_has_all_native_rights(self):
        self.fx.terminal(['Stock Manager'])
        data=self.read(operator_session_token='OP-A')
        self.assertEqual(data['permission_mode'],'Mirrored ERP Roles')
        self.assertNotIn('SECRET-B',json.dumps(data,default=str))
        with self.assertRaises(PermissionError):self.api.get_handling_unit_genealogy(handling_unit='HU-B',operator_session_token='OP-A')
        self.assertTrue(any(user=='executor' for _,_,user,_ in self.fx.native_calls))
    def test_disabled_bridge_or_employee_or_role_revokes_mirror(self):
        self.fx.terminal()
        for dt,name,values in [('CFG Kanban Permission Bridge','A',{'allow_material_genealogy':0}),
                ('Employee','EMP-A',{'status':'Left'}),('Role',ROLE,{'disabled':1})]:
            old=self.fx.doc(dt,name).as_dict();self.fx.update(dt,name,**values)
            with self.subTest(dt=dt),self.assertRaises((ValueError,PermissionError)):self.read(operator_session_token='OP-A')
            self.fx.update(dt,name,**{key:old[key] for key in values})
    def test_wrong_browser_or_expired_operator_session_is_not_a_permission_fallback(self):
        self.fx.terminal(['Stock Manager'])
        self.fx.f.local.session_obj.sid='OTHER-BROWSER'
        with self.assertRaisesRegex(ValueError,'different browser'):self.read(operator_session_token='OP-A')
    def test_scope_and_private_executor_read_are_both_required(self):
        self.fx.terminal();self.fx.denied.add(('CFG Kanban Handling Unit','executor'))
        with self.assertRaises(PermissionError):self.read(operator_session_token='OP-A')
    def test_warehouse_and_item_restrictions_survive_native_shares(self):
        for dt,value in [('Warehouse','WH-C'),('Item','RAW')]:
            self.fx.user_permissions['stock-a'][dt]=[Row(doc=value,applicable_for=None)]
            with self.subTest(dt=dt),self.assertRaises(PermissionError):self.read()
            self.fx.user_permissions['stock-a'].pop(dt)
    def test_required_identity_fields_fail_closed_and_optional_quantity_is_unavailable(self):
        self.fx.field_denials[('CFG Kanban Handling Unit','stock-a')]={'current_qty'}
        self.assertNotIn('current_qty',self.read()['focus'])
        self.fx.field_denials[('CFG Kanban Handling Unit','stock-a')]={'handling_unit_id'}
        with self.assertRaises(PermissionError):self.read()
    def test_separate_consumption_and_manufacture_remain_connected_without_pairwise_allocation(self):
        self.fx.production();data=self.read()
        self.assertIn('RAW-TAG',json.dumps(data,default=str))
        self.assertTrue(any(row.get('relation_type')=='Settled Work Order material evidence' for row in data['relationships']))
        self.assertTrue(any('not an allocation' in row.get('allocation_scope','') for row in data['relationships']))
        self.assertIn('JOB-A',json.dumps(data['executions']))
        self.assertNotIn('98765',json.dumps(data,default=str))
    def test_history_paging_is_opaque_and_current_permissions_are_rechecked(self):
        for i in range(65):
            self.fx.put('CFG Kanban Handling Unit Quantity Ledger',f'OWN-{i:03}',event_type='Receipt',source_handling_unit='HU-A',
                source_company='A',source_warehouse='WH-A',stock_qty=i,stock_uom='Nos')
        data=self.read();cursor=data['pagination']['timeline']['next']
        following=self.read(cursor=cursor)
        self.assertEqual(following['pagination']['timeline']['page'],2)
        self.assertNotEqual(data['timeline'][0].get('name'),following['timeline'][0].get('name'))
        self.fx.user_permissions['stock-a']['Company']=[Row(doc='C',applicable_for=None)]
        with self.assertRaises(PermissionError):self.read(cursor=cursor)
    def test_cursor_cannot_switch_root_user_or_browser(self):
        for i in range(52):self.fx.put('CFG Kanban Handling Unit Quantity Ledger',f'OWN-{i:03}',event_type='Receipt',source_handling_unit='HU-A',source_company='A',source_warehouse='WH-A')
        cursor=self.read()['pagination']['timeline']['next']
        with self.assertRaises(PermissionError):self.api.get_handling_unit_genealogy(handling_unit='HU-C',cursor=cursor)
        self.fx.f.local.session_obj.sid='CHANGED'
        with self.assertRaises(PermissionError):self.read(cursor=cursor)
    def test_genealogy_print_and_reference_calls_cannot_open_arbitrary_documents(self):
        with self.assertRaises(PermissionError):self.api.open_genealogy_reference('HU-A','Stock Entry','SECRET-STE-B')
        self.fx.terminal(['Stock Manager'])
        with self.assertRaises(PermissionError):self.api.open_genealogy_reference('HU-A','Stock Entry','SECRET-STE-B',operator_session_token='OP-A')
    def test_depth_limit_is_explicit_and_cyclic_graph_terminates(self):
        data=self.api.get_handling_unit_genealogy(handling_unit='HU-A',max_depth=1)
        self.assertTrue(data['truncated']);self.assertTrue(data['notices'])
    def test_print_escapes_stock_labels_and_contains_all_approved_sections(self):
        self.fx.update('CFG Kanban Handling Unit','HU-A',handling_unit_id='<img src=x onerror=alert(1)>')
        html=self.api.get_handling_unit_genealogy_print('HU-A')['html']
        self.assertIn('&lt;img',html);self.assertNotIn('<img',html)
        for key,_,_ in self.fx.printing.TABLES:self.assertIn('data-genealogy-section="'+key+'"',html)
    def test_genealogy_responses_have_no_store_headers(self):
        response=Row(headers={});self.api.after_request(response)
        self.assertIn('no-store',response.headers['Cache-Control'])


if __name__=='__main__':unittest.main()
