"""G2 SQL/projection contracts with the v15-shaped SQLite permission adapter."""
from datetime import timedelta
import json
import unittest
from unittest.mock import patch

from cfg_kanban.tests.genealogy_fixture import Fixture, Row, ROLE

HU='CFG Kanban Handling Unit'
LEDGER='CFG Kanban Handling Unit Quantity Ledger'
CONTENT='CFG Kanban Container Content'


class TestGenealogyHistory(unittest.TestCase):
    def setUp(self):
        self.fx=Fixture(); self.addCleanup(self.fx.close)

    def page(self, **values):
        return self.fx.service.get_genealogy_history(**{'handling_unit':'HU-A', 'filters':{'all_dates':1}, **values})

    def events(self, count=47):
        for i in range(count):
            self.fx.put(LEDGER, f'PAGE-{i:04}', source_handling_unit='HU-A',source_company='A',source_warehouse='WH-A',
                item_code='FG',stock_uom='Nos',event_type='Production Consume',stock_qty=i,
                reference_doctype='Work Order',reference_name='WO-A',posting_datetime='2026-12-31 09:00:00')

    def tank(self):
        self.fx.put(HU,'TANK',handling_unit_id='HOLDING TANK 2',tag_kind='Reusable Container',
            reusable_container_role='Production Output Container',inventory_company='A',current_warehouse='WH-A',identity_state='Active')
        self.fx.put(CONTENT,'NOW',container_handling_unit='TANK',content_handling_unit='HU-A',company='A',warehouse='WH-A',state='Loaded',
            item_code='FG',stock_uom='Nos',qty=50,loaded_on='2026-12-30 10:00:00')
        self.fx.put(CONTENT,'OLD',container_handling_unit='TANK',content_handling_unit='HU-C',company='A',warehouse='WH-A',state='Unloaded',
            item_code='FG',stock_uom='Nos',qty=999,loaded_on='2026-10-01 10:00:00')

    def test_twenty_row_keyset_pages_ties_previous_and_no_graph_or_collect(self):
        self.events()
        with patch.object(self.fx.graph,'walk',side_effect=AssertionError('graph prohibited')),patch.object(self.fx.evidence.Evidence,'collect',side_effect=AssertionError('lifetime DTO prohibited')):
            first=self.page();second=self.page(cursor=first['pagination']['next']);third=self.page(cursor=second['pagination']['next'])
            back=self.page(cursor=third['pagination']['previous'])
        names=[r['name'] for p in (first,second,third) for r in p['rows']]
        self.assertEqual([len(p['rows']) for p in (first,second,third)],[20,20,8])
        self.assertEqual(len(names),len(set(names)))
        self.assertEqual([r['name'] for r in back['rows']],[r['name'] for r in second['rows']])
        self.assertNotIn('next',third['pagination'])
        self.assertEqual(self.fx.stock_writes,[])

    def test_default_seven_site_dates_and_exact_reference_can_find_old_record(self):
        self.fx.put(LEDGER,'OLD-EVENT',source_handling_unit='HU-A',source_company='A',source_warehouse='WH-A',
            posting_datetime='2025-01-01 10:00:00',reference_name='OLD-WO',reference_doctype='Work Order')
        normal=self.fx.service.get_genealogy_history(handling_unit='HU-A')
        self.assertEqual(normal['filters']['date_from'],'2026-12-25')
        self.assertNotIn('OLD-EVENT',[r['name'] for r in normal['rows']])
        exact=self.fx.service.get_genealogy_history(handling_unit='HU-A',filters={'exact_reference':'OLD-WO'})
        self.assertEqual([r['name'] for r in exact['rows']],['OLD-EVENT'])
        self.assertFalse(exact['filters']['date_from'])
        bounded=self.fx.service.get_genealogy_history(handling_unit='HU-A',filters={'exact_reference':'OLD-WO','date_from':'2026-01-01'})
        self.assertEqual(bounded['rows'],[])

    def test_invalid_filters_dates_section_and_size_rejected(self):
        for args in ({'filters':{'sql':'1=1'}},{'filters':{'date_from':'2026-13-01'}},{'filters':{'date_from':'2027-01-01','date_to':'2026-01-01'}},
            {'section':'all_tables'},{'page_size':0},{'page_size':51},{'page_size':'1;drop'},{'page_size':True}):
            with self.subTest(args=args),self.assertRaises(ValueError):
                self.fx.service.get_genealogy_history(handling_unit='HU-A',**args)
        self.events(60);self.assertEqual(len(self.page(page_size=50)['rows']),50)

    def test_cursor_bound_to_root_actor_filters_category_size_and_root_revision(self):
        self.events();token=self.page()['pagination']['next']
        for changes in ({'handling_unit':'HU-C'},{'section':'serial_history'},{'page_size':10},
                {'filters':{'exact_reference':'WO-A'}},{'cursor':'invented'}):
            values=dict(handling_unit='HU-A',filters={'all_dates':1},cursor=token);values.update(changes)
            with self.subTest(changes=changes),self.assertRaises(PermissionError):self.fx.service.get_genealogy_history(**values)
        self.fx.f.local.session_obj.sid='OTHER'
        with self.assertRaises(PermissionError):self.page(cursor=token)
        self.fx.f.local.session_obj.sid='BROWSER-A'
        self.fx.update(HU,'HU-A',current_operation='New operation')
        with self.assertRaises(PermissionError):self.page(cursor=token)

    def test_scope_revocation_and_unauthorized_root_precede_evidence_query(self):
        calls=[];self.fx.db.set_trace_callback(calls.append)
        with self.assertRaises(PermissionError):self.page(handling_unit='HU-B')
        self.assertFalse(any('tab'+LEDGER in s for s in calls))
        self.events();token=self.page()['pagination']['next']
        self.fx.native_roles['stock-a']=[]
        with self.assertRaises(PermissionError):self.page(cursor=token)

    def test_company_warehouse_batch_and_foreign_fields_remain_restricted(self):
        dumped=json.dumps(self.page(),default=str)
        for secret in ('SECRET-B','SECRET-STE-B','SECRET-EMP-B','SECRET-NOTE-B','123456'):
            self.assertNotIn(secret,dumped)
        self.fx.user_permissions['stock-a']['Warehouse']=[Row(doc='WH-C',applicable_for=LEDGER)]
        self.assertEqual(self.page()['rows'],[])

    def test_native_manager_and_employee_scoped_mirrors_no_terminal_fallback(self):
        self.events(2);self.fx.terminal(extra_roles=('Stock Manager',))
        with self.assertRaises(ValueError):self.page()
        data=self.page(operator_session_token='OP-A')
        self.assertEqual(data['employee'],'EMP-A')
        self.assertEqual(len(data['rows']),3)
        with self.assertRaises(PermissionError):self.page(handling_unit='HU-B',operator_session_token='OP-A')
        self.fx.update('CFG Kanban Permission Bridge','A',allow_material_genealogy=0)
        with self.assertRaises(PermissionError):self.page(operator_session_token='OP-A')
        self.fx.f.session.user='manager';self.assertEqual(len(self.page()['rows']),3)

    def test_background_revalidation_does_not_extend_employee_inactivity(self):
        self.fx.terminal();before=self.fx.doc('CFG Kanban Operator Session','SESSION-A').expires_on
        self.fx.now+=timedelta(minutes=5)
        self.page(operator_session_token='OP-A',passive=1)
        self.fx.service.get_handling_unit_overview(handling_unit='HU-A',operator_session_token='OP-A',passive=1)
        self.assertEqual(self.fx.doc('CFG Kanban Operator Session','SESSION-A').expires_on,before)
        self.assertIsNone(self.fx.doc('CFG Kanban Operator Session','SESSION-A').last_activity_on)
        self.fx.now+=timedelta(hours=2)
        with self.assertRaises(ValueError):self.page(operator_session_token='OP-A',passive=1)

    def test_container_default_is_current_fill_and_history_selects_exact_episode(self):
        self.tank()
        data=self.page(handling_unit='TANK')
        self.assertEqual([r['name'] for r in data['rows']],['L-AB'])
        episodes=self.page(handling_unit='TANK',section='container_history')
        self.assertEqual(len(episodes['rows']),2)
        self.assertEqual(episodes['page_size'],10)
        old=next(r for r in episodes['rows'] if r['episode']=='OLD')
        self.assertFalse(old['can_select_episode'])  # Company C fill remains opaque for A.
        with self.assertRaises(PermissionError):self.page(handling_unit='TANK',episode='OLD')
        exact=self.page(handling_unit='TANK',episode='NOW')
        self.assertEqual(exact['focus_code'],'TAG-A')
        unrelated=self.fx.doc(CONTENT,'OLD').copy();self.fx.update(CONTENT,'OLD',container_handling_unit='OTHER')
        with self.assertRaises(PermissionError):self.page(handling_unit='TANK',episode='OLD')

    def test_membership_hidden_field_cannot_leak_fill_events(self):
        self.tank();self.fx.field_denials[(CONTENT,'stock-a')]={'content_handling_unit'}
        self.assertEqual(self.page(handling_unit='TANK')['rows'],[])
        with self.assertRaises(PermissionError):self.page(handling_unit='TANK',episode='NOW')

    def test_selected_fill_scope_cursor_cannot_pivot_episode(self):
        self.tank();self.events();first=self.page(handling_unit='TANK',episode='NOW')
        with self.assertRaises(PermissionError):self.page(handling_unit='TANK',cursor=first['pagination']['next'])

    def test_single_selected_table_does_not_materialize_all_certificate_or_trace_pages(self):
        self.fx.production();self.fx.certificates(extra_reports=60)
        with patch.object(self.fx.graph,'walk',side_effect=AssertionError('no graph')),patch.object(self.fx.evidence.Evidence,'collect',side_effect=AssertionError('no collect')):
            for section in self.fx.history.DEFINITIONS:
                with self.subTest(section=section):
                    data=self.page(section=section)
                    self.assertLessEqual(len(data['rows']),20)
                    self.assertNotIn('relationships',data)
                    self.assertFalse(any(key in data for key in self.fx.history.DEFINITIONS if key!=section))
        reports=self.page(section='certificate_reports')
        self.assertEqual(len(reports['rows']),20)
        dump=json.dumps(reports,default=str)
        for secret in ('PRIVATE-CAPTURE','PRIVATE-AUTH','PRIVATE-RUN-B','989898','settlement_authorization_json'):
            self.assertNotIn(secret,dump)
        self.assertIn('printed_expiry',dump)

    def test_trace_drill_checks_parent_and_root_link_then_shows_separate_inputs(self):
        self.fx.production()
        self.fx.put('CFG Kanban Material Trace Line','EXTRA',parent='TRACE-STE-M',parenttype='CFG Kanban Material Trace',parentfield='lines',
            direction='Input',status='Confirmed',handling_unit='RAW-A',qty=80,item_code='RAW',stock_uom='Nos',warehouse='WH-A')
        data=self.page(section='trace_lines')
        self.assertEqual(len(data['rows']),2)
        with self.assertRaises(PermissionError):self.page(section='trace_lines',filters={'all_dates':1,'trace':'TRACE-STE-C'})
        self.fx.field_denials[('CFG Kanban Material Trace Line','stock-a')]={'handling_unit'}
        self.assertEqual(self.page(section='production_records')['rows'],[])

    def test_run_drill_rechecks_child_link_and_source_read(self):
        self.fx.certificates();data=self.page(section='certificate_runs')
        self.assertEqual(len(data['rows']),2)
        outputs=self.page(section='certificate_outputs',filters={'all_dates':1,'run':'RUN-1'})
        self.assertEqual(len(outputs['rows']),1)
        self.fx.denied.add(('CFG Process Certificate Run','stock-a'))
        self.assertEqual(self.page(section='certificate_reports')['rows'],[])
        with self.assertRaises(PermissionError):self.page(section='certificate_reports',filters={'all_dates':1,'run':'RUN-1'})

    def test_exact_search_does_not_expose_hidden_reference_relationship(self):
        self.fx.field_denials[(LEDGER,'stock-a')]={'reference_name'}
        self.assertEqual(self.page(filters={'exact_reference':'SECRET-STE-B'})['rows'],[])

    def test_parent_table_permission_blocks_trace_children(self):
        self.fx.production();self.fx.field_denials[('CFG Kanban Material Trace Line','stock-a')]={'qty'}
        rows=self.page(section='trace_lines')['rows'];self.assertTrue(rows)
        self.assertNotIn('qty',rows[0])
        self.fx.denied.add(('CFG Kanban Material Trace','stock-a'))
        self.assertEqual(self.page(section='trace_lines')['rows'],[])

    def test_print_rebuilds_only_current_page_and_reference_cannot_pivot(self):
        self.fx.f.session.user='manager';self.events();first=self.page()
        second=self.page(cursor=first['pagination']['next'])
        printed=self.fx.service.get_genealogy_history_print(handling_unit='HU-A',filters={'all_dates':1},cursor=second['page_token'])
        self.assertIn('Current history page',printed['html'])
        self.assertIn(second['rows'][0]['name'],printed['html'])
        self.assertNotIn(first['rows'][0]['name'],printed['html'])
        with self.assertRaises(PermissionError):self.fx.service.open_genealogy_history_reference(handling_unit='HU-A',reference_doctype='Stock Entry',reference_name='SECRET-STE-B',filters={'all_dates':1})
        self.fx.terminal()
        with self.assertRaises(PermissionError):self.fx.service.open_genealogy_history_reference(handling_unit='HU-A',reference_doctype='Stock Entry',reference_name='STE',operator_session_token='OP-A')

    def test_paging_watermark_does_not_insert_new_records_into_existing_walk(self):
        self.events();first=self.page()
        self.fx.put(LEDGER,'LATE',source_handling_unit='HU-A',source_company='A',source_warehouse='WH-A',
            creation='2026-12-31 11:00:00',posting_datetime='2026-12-30 10:00:00')
        second=self.page(cursor=first['pagination']['next'])
        third=self.page(cursor=second['pagination']['next'])
        self.assertNotIn('LATE',[r['name'] for p in (first,second,third) for r in p['rows']])

    def test_budget_short_page_explicit_and_scanning_can_continue(self):
        self.events(100)
        with patch.object(self.fx.history,'_project',return_value=None):
            page=self.page()
        self.assertEqual(page['rows'],[]);self.assertTrue(page['incomplete']);self.assertIn('next',page['pagination'])

    def test_pending_certificate_rows_with_no_warehouse_do_not_disappear_under_warehouse_scope(self):
        self.fx.certificates()
        self.fx.user_permissions['stock-a']['Warehouse']=[Row(doc='WH-A',applicable_for=None)]
        self.assertEqual(len(self.page(section='certificate_inputs')['rows']),2)
        self.assertEqual(len(self.page(section='certificate_runs')['rows']),2)
        self.assertEqual(self.page(section='certificate_reports')['rows'][0]['captured_fields']['printed_expiry'],'2027-01-10')

    def test_native_driver_has_same_read_only_history_path_without_stock_roles(self):
        self.fx.native_roles['stock-a']=['CFG Driver Route Operator']
        self.assertEqual(len(self.page()['rows']),1)
        self.assertEqual(self.fx.stock_writes,[])

    def test_historical_serials_keep_their_recorded_company_and_reference_scope(self):
        dt='CFG Kanban Handling Unit Serial'
        for company in ('A','B'):
            self.fx.put(dt,'SERIAL-'+company,handling_unit='HU-A',company=company,warehouse_at_assignment='WH-'+company,
                serial_no='SER-'+company,item_code='FG',state='Released',assigned_on='2026-12-30 10:00:00')
        data=self.page(section='serial_history')
        self.assertEqual([r['name'] for r in data['rows']],['SERIAL-A'])
        self.assertEqual(data['rows'][0]['serial_no'],'SER-A')
        self.assertNotIn('SER-B',json.dumps(data,default=str))

    def test_fill_cursor_cannot_follow_changed_content_identity(self):
        self.tank();self.events();first=self.page(handling_unit='TANK',episode='NOW')
        self.fx.put(HU,'REPLACEMENT',handling_unit_id='NEW',tag_kind='Main Stock Tag',inventory_company='A',current_warehouse='WH-A',item_code='FG',stock_uom='Nos')
        self.fx.update(CONTENT,'NOW',content_handling_unit='REPLACEMENT')
        with self.assertRaises(PermissionError):self.page(handling_unit='TANK',episode='NOW',cursor=first['pagination']['next'])

    def test_child_run_link_hidden_cannot_prove_root_or_export_capture(self):
        self.fx.certificates();self.fx.update('CFG Process Certificate Run','RUN-1',source_handling_unit=None,output_handling_unit=None)
        self.fx.update('CFG Process Certificate Run','RUN-2',source_handling_unit=None,output_handling_unit=None)
        self.fx.field_denials[('CFG Certificate Output','stock-a')]={'certificate_process_run'}
        self.assertEqual(self.page(section='certificate_runs')['rows'],[])
        self.assertEqual(self.page(section='certificate_reports')['rows'],[])

    def test_sql_candidates_are_bounded_before_projection_no_count_or_offset(self):
        self.events(1200);statements=[];self.fx.db.set_trace_callback(statements.append)
        page=self.page();self.assertEqual(len(page['rows']),20)
        candidates=[s for s in statements if s.lower().startswith('select t.name,')]
        self.assertEqual(len(candidates),1)
        self.assertIn('limit 21',candidates[0].lower())
        self.assertNotIn('offset',candidates[0].lower());self.assertNotIn('count(',candidates[0].lower())
        self.assertLess(len(json.dumps(page,default=str)),40000)


if __name__=='__main__':unittest.main()
