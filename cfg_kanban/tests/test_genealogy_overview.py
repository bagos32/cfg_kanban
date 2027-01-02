import json
import unittest
from unittest.mock import patch

from cfg_kanban.tests.genealogy_fixture import Fixture


class TestGenealogyOverview(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.close)

    def container(self):
        self.fx.put('CFG Kanban Handling Unit', 'TANK', handling_unit_id='HOLDING TANK 2',
            tag_kind='Reusable Container', reusable_container_role='Production Output Container',
            inventory_company='A', current_warehouse='WH-A', current_qty=0, reserved_qty=0,
            available_qty=0, identity_state='Active')
        self.fx.update('CFG Kanban Handling Unit', 'HU-A', current_qty=45, available_qty=45,
            virtual_content=1, physical_container='TANK')
        self.fx.put('CFG Kanban Container Content', 'CURRENT', container_handling_unit='TANK',
            content_handling_unit='HU-A', state='Loaded', company='A', warehouse='WH-A',
            item_code='FG', stock_uom='Nos', qty=50, loaded_on='2026-12-30 10:00:00')

    def overview(self, **args):
        return self.fx.service.get_handling_unit_overview(**args)

    def test_live_fill_is_not_original_membership_or_physical_own_zero(self):
        self.container()
        with patch.object(self.fx.graph, 'walk', side_effect=AssertionError('No graph on overview')):
            data = self.overview(handling_unit='TANK')
        contents = data['current_contents']
        self.assertEqual(contents['items'][0]['current_qty'], 45)
        self.assertFalse(contents['empty'])
        self.assertNotIn('qty', contents['items'][0])
        self.assertNotIn('relationships', data)
        self.assertEqual(self.fx.stock_writes, [])

    def test_five_newest_events_with_stable_ties_and_exact_root_scope(self):
        self.container()
        for i in range(9):
            self.fx.put('CFG Kanban Handling Unit Quantity Ledger', 'RECENT-'+str(i),
                source_handling_unit='HU-A', source_company='A', source_warehouse='WH-A',
                item_code='FG', stock_uom='Nos', event_type='Production Consume', stock_qty=1,
                posting_datetime='2026-12-31 09:00:00')
        self.fx.put('CFG Kanban Handling Unit Quantity Ledger', 'UNRELATED',
            source_handling_unit='HU-C', source_company='C', source_warehouse='WH-C',
            posting_datetime='2027-01-01 00:00:00', event_type='Split', stock_qty=99999)
        data = self.overview(handling_unit='TANK')
        recent = data['recent_activity']
        self.assertEqual([r['name'] for r in recent['items']], ['RECENT-'+str(i) for i in (8,7,6,5,4)])
        self.assertTrue(recent['has_more'])
        self.assertNotIn('99999', json.dumps(data, default=str))

    def test_native_and_mirror_reader_both_enforce_company(self):
        self.container()
        self.assertEqual(self.overview(handling_unit='TANK')['permission_mode'], 'Native ERP User')
        self.fx.terminal(extra_roles=('Stock Manager',))
        data = self.overview(handling_unit='TANK', operator_session_token='OP-A')
        self.assertEqual(data['employee'], 'EMP-A')
        self.assertEqual(data['current_contents']['items'][0]['current_qty'], 45)
        with self.assertRaises(PermissionError):
            self.overview(handling_unit='HU-B', operator_session_token='OP-A')
        with self.assertRaises(ValueError):
            self.overview(handling_unit='TANK')

    def test_wrong_browser_expired_session_and_disabled_bridge_rejected(self):
        self.fx.terminal()
        self.fx.f.local.session_obj.sid = 'OTHER'
        with self.assertRaises(ValueError):
            self.overview(handling_unit='HU-A', operator_session_token='OP-A')
        self.fx.f.local.session_obj.sid = 'BROWSER-A'
        self.fx.update('CFG Kanban Operator Session', 'SESSION-A', expires_on='2020-01-01 00:00:00')
        with self.assertRaises(ValueError):
            self.overview(handling_unit='HU-A', operator_session_token='OP-A')
        self.fx.update('CFG Kanban Operator Session','SESSION-A',active=1,expires_on='2027-01-01 00:00:00')
        self.fx.update('CFG Kanban Permission Bridge','A',allow_material_genealogy=0)
        with self.assertRaises(PermissionError):
            self.overview(handling_unit='HU-A',operator_session_token='OP-A')

    def test_unauthorized_root_fails_before_current_contents_or_ledger_queries(self):
        reads=[]
        self.fx.db.set_trace_callback(reads.append)
        with self.assertRaises(PermissionError):
            self.overview(handling_unit='HU-B')
        self.assertFalse(any('tabCFG Kanban Container Content' in sql or
                             'tabCFG Kanban Handling Unit Quantity Ledger' in sql for sql in reads))

    def test_unreadable_membership_or_fill_does_not_report_empty_or_expose_quantity(self):
        self.container()
        self.fx.denied.add(('CFG Kanban Container Content', 'stock-a'))
        data = self.overview(handling_unit='TANK')
        self.assertFalse(data['current_contents']['empty'])
        self.assertTrue(data['current_contents']['incomplete'])
        self.assertEqual(data['current_contents']['items'], [])
        self.assertEqual(data['recent_activity']['items'], [])

    def test_hidden_membership_field_cannot_disclose_member_activity(self):
        self.container()
        self.fx.field_denials[('CFG Kanban Container Content','stock-a')] = {'content_handling_unit'}
        data = self.overview(handling_unit='TANK')
        self.assertEqual(data['current_contents']['items'], [])
        self.assertEqual(data['recent_activity']['items'], [])

    def test_foreign_event_endpoints_stay_opaque(self):
        data = self.overview(handling_unit='HU-A')
        dumped = json.dumps(data, default=str)
        self.assertNotIn('SECRET-B', dumped)
        self.assertNotIn('SECRET-STE-B', dumped)
        self.assertNotIn('123456', dumped)

    def test_missing_fill_never_falls_back_to_original_loaded_qty(self):
        self.container()
        self.fx.update('CFG Kanban Container Content', 'CURRENT', content_handling_unit='MISSING')
        data = self.overview(handling_unit='TANK')
        self.assertEqual(data['current_contents']['items'], [])
        self.assertTrue(data['current_contents']['incomplete'])

    def test_current_contents_are_bounded_and_cursor_cannot_pivot_root_or_actor(self):
        self.container()
        for i in range(14):
            name='FILL-'+str(i)
            self.fx.put('CFG Kanban Handling Unit',name,handling_unit_id='FILL-CODE-'+str(i),
                inventory_company='A',current_warehouse='WH-A',item_code='FG',stock_uom='Nos',
                tag_kind='Main Stock Tag',current_qty=i+1,available_qty=i+1,identity_state='Active')
            self.fx.put('CFG Kanban Container Content', 'MORE-'+str(i), container_handling_unit='TANK',
                content_handling_unit=name, state='Loaded', company='A', warehouse='WH-A',
                item_code='FG', stock_uom='Nos', qty=50, loaded_on='2026-12-31 10:00:00')
        data = self.overview(handling_unit='TANK')
        content = data['current_contents']
        self.assertEqual(len(content['items']), 10)
        self.assertTrue(content['has_more'])
        token = content['next_cursor']
        next_page = self.overview(handling_unit='TANK', content_cursor=token)
        self.assertEqual(next_page['current_contents']['page'], 2)
        self.assertEqual(len(next_page['current_contents']['items']), 5)
        with self.assertRaises(PermissionError):
            self.overview(handling_unit='HU-A', content_cursor=token)
        self.fx.update('CFG Kanban Handling Unit','TANK',current_operation='Different context')
        with self.assertRaises(PermissionError):
            self.overview(handling_unit='TANK',content_cursor=token)
        self.fx.update('CFG Kanban Handling Unit','TANK',current_operation=None)
        self.fx.f.local.session_obj.sid = 'OTHER-BROWSER'
        with self.assertRaises(PermissionError):
            self.overview(handling_unit='TANK', content_cursor=token)

    def test_pending_physical_output_is_separate_and_never_added_to_posted_balance(self):
        self.container()
        self.fx.put('CFG Kanban Output Declaration', 'DECL', company='A', warehouse='WH-A',
            physical_container='TANK', item_code='FG', stock_uom='Nos', qty=75, status='Bound to Draft')
        data = self.overview(handling_unit='TANK')
        self.assertEqual(data['current_contents']['items'][0]['current_qty'], 45)
        self.assertEqual(data['pending_output']['items'][0]['qty'], 75)
        self.assertIn('Pending ERP', data['pending_output']['items'][0]['stock_state'])

    def test_pending_certificate_blocks_available_balance_without_mutation(self):
        self.fx.certificates()
        data = self.overview(handling_unit='HU-A')
        self.assertTrue(data['focus']['pending_certification'])
        self.assertEqual(data['focus']['available_qty'], 0)
        self.assertEqual(data['focus']['current_qty'], 20)
        self.assertEqual(self.fx.stock_writes, [])

    def test_print_is_bounded_escaped_and_freshly_authorized(self):
        self.container()
        self.fx.update('CFG Kanban Handling Unit', 'TANK', handling_unit_id='<script>BAD</script>')
        with patch.object(self.fx.graph, 'walk', side_effect=AssertionError('No full graph in current print')):
            value = self.fx.service.get_handling_unit_overview_print('TANK')
        self.assertIn('&lt;script&gt;BAD&lt;/script&gt;', value['html'])
        self.assertNotIn('<script>BAD', value['html'])
        self.fx.denied.add(('CFG Kanban Handling Unit', 'stock-a'))
        with self.assertRaises(PermissionError):
            self.fx.service.get_handling_unit_overview_print('TANK')

    def test_wip_identity_is_not_misrepresented_as_empty_physical_zero(self):
        self.container()
        self.fx.update('CFG Kanban Handling Unit','TANK',reusable_container_role='Loose Multi-Item WIP Bin')
        data = self.overview(handling_unit='TANK')
        self.assertFalse(data['current_contents']['empty'])
        self.assertTrue(data['current_contents']['incomplete'])

    def test_empty_container_with_pending_declared_goods_does_not_say_physically_empty(self):
        self.container()
        self.fx.update('CFG Kanban Container Content','CURRENT',state='Unloaded')
        self.fx.put('CFG Kanban Output Declaration','PENDING',company='A',warehouse='WH-A',
            physical_container='TANK',status='Declared',qty=75,item_code='FG',stock_uom='Nos')
        data=self.overview(handling_unit='TANK')
        self.assertFalse(data['current_contents']['empty'])
        self.assertEqual(data['current_contents']['items'],[])
        self.assertEqual(data['pending_output']['items'][0]['qty'],75)

    def test_registered_tag_can_show_authorized_pending_output_without_becoming_stock(self):
        self.fx.put('CFG Kanban Output Declaration','PENDING',company='A',warehouse='WH-A',
            tag_code='UNUSED',status='Declared',qty=12,item_code='FG',stock_uom='Nos')
        resolver='cfg_kanban.services.logistics_foundation.resolve_logistics_scan'
        with patch(resolver,return_value={'identity_type':'Tag Range Candidate','visible_code':'UNUSED','issued_company':'A'}):
            data=self.overview(scan_value='UNUSED')
        self.assertFalse(data['activated'])
        self.assertIsNone(data['focus'])
        self.assertEqual(data['pending_output']['items'][0]['qty'],12)
        self.assertEqual(self.fx.stock_writes,[])

    def test_pending_output_needs_item_master_read_and_cannot_reveal_foreign_company(self):
        self.container()
        self.fx.put('CFG Kanban Output Declaration','PENDING',company='A',warehouse='WH-A',
            physical_container='TANK',status='Declared',qty=75,item_code='FG',stock_uom='Nos')
        self.fx.put('CFG Kanban Output Declaration','SECRET',company='B',warehouse='WH-B',
            physical_container='TANK',status='Declared',qty=98765,item_code='FG',stock_uom='Nos')
        self.fx.denied.add(('Item','stock-a'))
        data=self.overview(handling_unit='TANK')
        self.assertEqual(data['pending_output']['items'],[])
        self.assertNotIn('98765',json.dumps(data,default=str))

    def test_quantity_field_restriction_never_falls_back_to_a_load_quantity(self):
        self.container()
        self.fx.field_denials[('CFG Kanban Handling Unit','stock-a')]={'current_qty','available_qty'}
        row=self.overview(handling_unit='TANK')['current_contents']['items'][0]
        self.assertNotIn('current_qty',row)
        self.assertNotIn('available_qty',row)
        self.assertNotIn('qty',row)

    def test_duplicate_loaded_member_is_flagged_and_not_counted_twice(self):
        self.container()
        self.fx.put('CFG Kanban Container Content','DUPLICATE',container_handling_unit='TANK',
            content_handling_unit='HU-A',state='Loaded',company='A',warehouse='WH-A',
            item_code='FG',stock_uom='Nos',qty=50,loaded_on='2026-12-31 10:00:00')
        contents=self.overview(handling_unit='TANK')['current_contents']
        self.assertEqual(len(contents['items']),1)
        self.assertTrue(contents['incomplete'])

    def test_source_warehouse_restriction_applies_to_members_and_activities(self):
        self.container()
        self.fx.update('CFG Kanban Handling Unit','HU-A',current_warehouse='WH-B',inventory_company='B')
        data=self.overview(handling_unit='TANK')
        self.assertEqual(data['current_contents']['items'],[])
        self.assertEqual(data['recent_activity']['items'],[])
        self.assertTrue(data['current_contents']['incomplete'])

    def test_native_reference_is_bounded_exact_and_terminals_get_no_form_rights(self):
        self.fx.production()
        self.fx.update('CFG Kanban Handling Unit','HU-A',origin_reference_doctype='Stock Entry',origin_reference_name='STE-M')
        self.fx.f.session.user='manager';self.fx.f.local.session_obj.user='manager'
        with patch.object(self.fx.graph,'walk',side_effect=AssertionError('No full graph for overview reference')):
            ref=self.fx.service.open_genealogy_overview_reference('HU-A','Stock Entry','STE-M')
        self.assertEqual(ref['name'],'STE-M')
        self.fx.put('Stock Entry','UNLINKED-ENTRY',company='A',docstatus=1,purpose='Material Receipt')
        with self.assertRaises(PermissionError):
            self.fx.service.open_genealogy_overview_reference('HU-A','Stock Entry','UNLINKED-ENTRY')
        self.fx.terminal(extra_roles=('Stock Manager',))
        with self.assertRaises(PermissionError):
            self.fx.service.open_genealogy_overview_reference('HU-A','Stock Entry','STE-M',operator_session_token='OP-A')

    def test_long_history_keeps_read_count_and_response_bounded_without_graph_or_collect(self):
        self.container()
        ledger='CFG Kanban Handling Unit Quantity Ledger'
        self.fx.db.executemany('insert into `tab'+ledger+'` (name,posting_datetime,source_handling_unit,source_company,source_warehouse,item_code,stock_uom,event_type,stock_qty) values (?,?,?,?,?,?,?,?,?)',
            [(f'HISTORY-{i:05}','2026-12-31 09:00:00','HU-A','A','WH-A','FG','Nos','Production Consume',1) for i in range(10000)])
        reads=[]
        self.fx.db.set_trace_callback(lambda sql:reads.append(sql) if sql.lstrip().lower().startswith('select') else None)
        with (patch.object(self.fx.graph,'walk',side_effect=AssertionError('No graph')),
              patch.object(self.fx.evidence.Evidence,'collect',side_effect=AssertionError('No eager evidence collection'))):
            data=self.overview(handling_unit='TANK')
        self.assertEqual(len(data['recent_activity']['items']),5)
        self.assertLess(len(reads),150)
        self.assertLess(len(json.dumps(data,default=str)),20000)
        self.assertTrue(all(call[1]=='read' for call in self.fx.native_calls))
        self.assertEqual(self.fx.stock_writes,[])


if __name__ == '__main__':
    unittest.main()
