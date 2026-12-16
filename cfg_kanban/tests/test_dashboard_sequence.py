"""Read-only sequence routing over existing stock/production providers."""
import copy
import hashlib
import json
import sys
import types
import unittest
from unittest.mock import patch

from cfg_kanban.tests.test_stock_balance_floor import StockEnv, PROFILE, MODEL_SOURCE, META_SOURCE
from cfg_kanban.tests.test_network_display import Row, load


class SequenceEnv(StockEnv):
    def __init__(self):
        super().__init__()
        self.profile.modified='v1'
        self.other=self.add(PROFILE,'SECOND',**{k:copy.deepcopy(v) for k,v in self.profile.items() if k not in ('name','doctype')})
        self.other.stock_items=[Row(item_code='TPJ')];self.other.profile_name='Second stock'
        self.root=self.add(PROFILE,'COMBINED',profile_name='Combined floor',active=1,access_mode='Read Only',
            view_type='Profile Sequence',modified='v1',company=None,workstations=[],
            sequence_entries=[Row(dashboard_profile='STOCK',page_seconds=15),Row(dashboard_profile='SECOND',page_seconds=10)])
        self.root2=self.add(PROFILE,'ANOTHER',**{k:copy.deepcopy(v) for k,v in self.root.items() if k not in ('name','doctype')})
        self.root2.profile_name='Another combination';self.root2.sequence_entries.reverse()
        self.sequence=load('services/dashboard_sequence.py',dict(frappe=self.f,hashlib=hashlib,json=json,
            lists=self.service['lists'],get_permitted_fields=self.fields,readable_rows=self.read))
        mod=types.ModuleType('cfg_kanban.services.dashboard_sequence');mod.__dict__.update(self.sequence)
        self.sequence_patch=patch.dict(sys.modules,{mod.__name__:mod});self.sequence_patch.start()

    def fields(self,doctype,**kwargs):
        fields=super().fields(doctype,**kwargs)
        if doctype==PROFILE:return [f for f in fields if f!='sequence_entries']
        if doctype=='CFG Kanban Dashboard Sequence Entry':
            return [f for f in ['dashboard_profile','page_seconds'] if (doctype,f) not in self.denied_fields]
        return fields

    def close(self):
        if hasattr(self,'sequence_patch'):self.sequence_patch.stop()
        super().close()

    def combined(self,position=0,version=None,name='COMBINED'):
        return self.api['get_dashboard'](name,sequence_position=position,sequence_version=version)


class DashboardSequenceTests(unittest.TestCase):
    def setUp(self):self.e=SequenceEnv();self.addCleanup(self.e.close)

    def test_multiple_independent_combined_profiles_keep_own_order_and_duration(self):
        a=self.e.combined();b=self.e.combined(name='ANOTHER')
        self.assertEqual(a['sequence']['current_profile'],'STOCK')
        self.assertEqual(a['sequence']['page_seconds'],15)
        self.assertEqual(b['sequence']['current_profile'],'SECOND')
        self.assertEqual(b['sequence']['page_seconds'],10)
        self.assertEqual(a['sequence']['title'],'Combined floor')
        self.assertEqual(b['sequence']['title'],'Another combination')

    def test_each_source_uses_its_actual_stock_filter_totals_uom_and_safety(self):
        a=self.e.combined();b=self.e.combined(1,a['sequence']['version'])
        self.assertEqual(len(a['dashboard']['rows']),4)
        self.assertEqual([r['item_code'] for r in b['dashboard']['rows']],['TPJ'])
        self.assertEqual(b['dashboard']['rows'][0]['combined_on_hand'],62)
        self.assertEqual(b['dashboard']['rows'][0]['stock_uom'],'Bag')
        self.assertEqual(b['dashboard']['rows'][0]['safety_stock'],62)

    def test_only_active_source_data_is_built_and_existing_cache_is_reused(self):
        first=self.e.combined()
        bins=[c for c in self.e.calls if c[0]=='Bin' and 'actual_qty' in c[1]]
        self.assertEqual(len(bins),1)
        again=self.e.combined()
        self.assertEqual(first['dashboard']['snapshot_token'],again['dashboard']['snapshot_token'])
        self.assertEqual(len([c for c in self.e.calls if c[0]=='Bin' and 'actual_qty' in c[1]]),1)

    def test_scope_and_source_field_revocation_refuse_cached_child_data(self):
        self.e.combined()
        for hidden in [('Company','B'),('Warehouse','A2'),('Bin','FLV_WATER@A2')]:
            self.e.hidden.add(hidden)
            with self.assertRaises(PermissionError):self.e.combined()
            self.e.hidden.clear()
        self.e.denied_fields.add(('Bin','actual_qty'))
        with self.assertRaises(PermissionError):self.e.combined()

    def test_root_and_any_selected_profile_must_be_readable_before_data_is_loaded(self):
        for hidden in [(PROFILE,'COMBINED'),(PROFILE,'SECOND')]:
            self.e.hidden.add(hidden)
            with self.assertRaises(PermissionError):self.e.combined()
            self.e.hidden.clear()

    def test_private_worker_or_guest_identity_cannot_borrow_desk_user(self):
        for user in ('Guest','LIMITED'):
            with self.assertRaises(PermissionError):self.e.sequence['snapshot'](self.e.root,user,0,None,lambda _:None)

    def test_source_data_is_always_read_only_without_mutating_source_result(self):
        source=dict(mode='production',profile=dict(access_mode='Supervisor',can_control_dispatch=True),stations=[])
        result=self.e.sequence['snapshot'](self.e.root,'OFFICE',0,None,lambda _:source)
        self.assertFalse(result['dashboard']['profile']['can_control_dispatch'])
        self.assertEqual(result['dashboard']['profile']['access_mode'],'Read Only')
        self.assertTrue(source['profile']['can_control_dispatch'])
        self.assertEqual(source['profile']['access_mode'],'Supervisor')

    def test_inactive_missing_self_and_nested_sources_do_not_form_a_partial_sequence(self):
        self.e.other.active=0
        with self.assertRaises(ValueError):self.e.combined()
        self.e.other.active=1;self.e.other.view_type='Profile Sequence'
        with self.assertRaisesRegex(ValueError,'nested'):self.e.combined()
        self.e.other.view_type='Stock Balance'
        self.e.root.sequence_entries[0].dashboard_profile='COMBINED'
        with self.assertRaises(ValueError):self.e.combined()
        self.e.root.sequence_entries[0].dashboard_profile='MISSING'
        with self.assertRaises(PermissionError):self.e.combined()

    def test_native_table_container_and_child_field_read_levels_are_preserved(self):
        self.e.combined()
        field=self.e.meta(PROFILE).get_field('sequence_entries');field.permlevel=1
        with self.assertRaises(PermissionError):self.e.combined()
        self.e.table_levels=[0,1];self.e.combined()
        field.permlevel=0;self.e.table_levels=[0]
        self.e.denied_fields.add(('CFG Kanban Dashboard Sequence Entry','dashboard_profile'))
        with self.assertRaises(PermissionError):self.e.combined()

    def test_configuration_rejects_empty_overlong_non_readonly_and_invalid_durations(self):
        old=copy.deepcopy(self.e.root.sequence_entries)
        for rows in ([],old*11):
            self.e.root.sequence_entries=rows
            with self.assertRaises(ValueError):self.e.combined()
        self.e.root.sequence_entries=old
        for duration in (0,4,301,15.5,'bad'):
            self.e.root.sequence_entries[0].page_seconds=duration
            with self.assertRaises(ValueError):self.e.combined()
        self.e.root.sequence_entries=old;self.e.root.access_mode='Supervisor'
        with self.assertRaises(ValueError):self.e.combined()

    def test_row_and_source_configuration_changes_restart_a_stale_cursor_at_first_entry(self):
        original=self.e.combined()
        version=original['sequence']['version']
        self.e.root.sequence_entries.reverse()
        changed=self.e.combined(1,version)
        self.assertEqual(changed['sequence']['index'],0)
        self.assertEqual(changed['sequence']['current_profile'],'SECOND')
        self.assertNotEqual(changed['sequence']['version'],version)
        self.e.other.modified='v2'
        self.assertEqual(self.e.combined(1,changed['sequence']['version'])['sequence']['index'],0)

    def test_position_cannot_select_an_unconfigured_profile(self):
        self.assertEqual(self.e.combined(19)['sequence']['index'],0)
        for index in (-1,20,'STOCK'):
            with self.assertRaises(ValueError):self.e.combined(index)

    def test_selected_source_is_rechecked_if_changed_to_sequence_between_metadata_and_load(self):
        def changed(name):
            self.e.profile.view_type='Profile Sequence'
            return self.e.api['_sequence_source'](name)
        with self.assertRaisesRegex(ValueError,'Nested'):
            self.e.sequence['snapshot'](self.e.root,'OFFICE',0,None,changed)

    def test_existing_single_profile_response_is_unchanged_and_sequences_are_listed(self):
        response=self.e.api['get_dashboard']('STOCK')
        self.assertEqual(response['mode'],'stock_balance');self.assertNotIn('sequence',response)
        self.assertIn('COMBINED',[r.name for r in self.e.api['get_profiles']()])

    def test_profiles_are_reusable_across_combinations_and_can_repeat_with_distinct_durations(self):
        self.e.root.sequence_entries=[Row(dashboard_profile='STOCK',page_seconds=5),Row(dashboard_profile='STOCK',page_seconds=10)]
        self.assertEqual(self.e.combined(1)['sequence']['page_seconds'],10)
        self.assertEqual(self.e.combined(name='ANOTHER')['sequence']['current_profile'],'SECOND')

    def test_sequence_validation_is_part_of_profile_controller(self):
        class Document:pass
        controller=load('cfg_kanban/doctype/cfg_kanban_dashboard_profile/cfg_kanban_dashboard_profile.py',dict(frappe=self.e.f,Document=Document,cint=int))
        controller['CFGKanbanDashboardProfile'].validate(self.e.root)

    def test_legacy_exact_company_helper_cannot_bypass_explicit_sequence_device_scope(self):
        from cfg_kanban.tests.test_network_display import Env
        env=Env();self.addCleanup(env.close);env.profile.view_type='Profile Sequence'
        with self.assertRaises(PermissionError):env.net['profile_scope'](env.profile.name,'A','OFFICE')


@unittest.skipUnless(MODEL_SOURCE.is_file() and META_SOURCE.is_file(),'Provide CFG_FRAPPE_SOURCE for native sequence field regression')
class NativeSequenceFieldTests(unittest.TestCase):
    def setUp(self):
        from cfg_kanban.tests.test_stock_balance_floor import NativeStockFieldPermissionTests
        native=NativeStockFieldPermissionTests();native.setUp();self.addCleanup(native.doCleanups)
        self.e=native.e;self.native_fields=native.native_fields
        self.e.profile.modified='v1'
        self.root=self.e.add(PROFILE,'COMBINED',profile_name='Combined',active=1,access_mode='Read Only',
            view_type='Profile Sequence',modified='v1',company=None,workstations=[],
            sequence_entries=[Row(dashboard_profile='STOCK',page_seconds=15)])
        sequence=load('services/dashboard_sequence.py',dict(frappe=self.e.f,hashlib=hashlib,json=json,
            lists=self.e.service['lists'],get_permitted_fields=self.native_fields,readable_rows=self.e.read))
        mod=types.ModuleType('cfg_kanban.services.dashboard_sequence');mod.__dict__.update(sequence)
        context=patch.dict(sys.modules,{mod.__name__:mod});context.start();self.addCleanup(context.stop)

    def test_administrator_reads_sequence_without_treating_its_table_as_a_database_column(self):
        self.e.f.session.user='Administrator';self.e.companies['Administrator']={'A','B'}
        self.assertNotIn('sequence_entries',self.native_fields(PROFILE,user='Administrator',permission_type='read',ignore_virtual=True))
        self.assertEqual(self.e.api['get_dashboard']('COMBINED')['dashboard']['rows'][0]['combined_on_hand'],2400)

    def test_native_table_and_child_read_levels_are_enforced_before_cache_reuse(self):
        self.e.api['get_dashboard']('COMBINED')
        meta=self.e.f.get_meta(PROFILE);meta.get_field('sequence_entries').permlevel=1
        with self.assertRaises(PermissionError):self.e.api['get_dashboard']('COMBINED')
        meta.permissions.append(Row(role='Stock User',read=1,permlevel=1))
        self.assertEqual(self.e.api['get_dashboard']('COMBINED')['mode'],'profile_sequence')
        self.e.f.get_meta('CFG Kanban Dashboard Sequence Entry').get_field('dashboard_profile').permlevel=2
        with self.assertRaises(PermissionError):self.e.api['get_dashboard']('COMBINED')


if __name__=='__main__':unittest.main()
