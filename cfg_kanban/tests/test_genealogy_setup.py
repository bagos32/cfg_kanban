"""Actual installer against pinned native v15 helpers and metadata-default adapters."""
from copy import deepcopy
from unittest import TestCase

from cfg_kanban.tests.genealogy_fixture import Row, ROLE
from cfg_kanban.tests.read_permission_fixture import NativeReadPermissionFixture


class TestGenealogySetup(TestCase):
    def setUp(self):
        self.env=NativeReadPermissionFixture();self.addCleanup(self.env.close)
        self.setup=self.env.setup
    def test_native_add_helper_reproduces_export_default_that_triggers_old_guard(self):
        dt='CFG Kanban Handling Unit'
        before=self.setup.signature(self.env.f.get_meta(dt),exclude_stock_read=True)
        self.env.native.add_permission(dt,ROLE,ptype='read')
        added=next(r for r in self.env.custom[dt] if r.role==ROLE)
        self.assertEqual(added['export'],1)
        self.assertNotEqual(before,self.setup.signature(self.env.f.get_meta(dt),exclude_stock_read=True))
    def test_fixed_setup_explicitly_adds_only_read_and_preserves_existing_matrices(self):
        self.setup.ensure_genealogy();self.assertEqual(self.env.roles,{ROLE})
        for dt,rows in self.env.custom.items():
            original=self.env.original[dt]
            self.assertEqual(self.setup.signature(Row(permissions=rows),exclude_stock_read=True),
                self.setup.signature(Row(permissions=original),exclude_stock_read=True))
            nonowner=next(r for r in rows if r.role==ROLE and not r.get('permlevel') and not r.get('if_owner'))
            self.assertEqual(nonowner.read,1)
            if dt!='Item':self.assertTrue(all(not nonowner.get(right) for right in self.setup.OTHER_RIGHTS))
        stock=[r for r in self.env.custom['Item'] if r.role==ROLE]
        self.assertEqual([(r.permlevel,r.if_owner,r.write) for r in stock],[(0,0,1),(1,0,0),(0,1,1)])
        self.assertEqual(self.env.validations,[])
        self.assertFalse(set(self.env.custom).intersection(('Stock Entry','Work Order','Job Card','Employee','User','File')))
    def test_already_customized_matrix_and_effective_grants_are_idempotent(self):
        self.env.custom['Item']=[Row(name='EXISTING',role=ROLE,permlevel=0,if_owner=0,read=1,write=1),
            Row(name='OTHER',role='Existing Job Role',permlevel=0,if_owner=0,read=1,create=1)]
        self.env.roles.add(ROLE)
        self.setup.ensure_genealogy();once=deepcopy(self.env.custom);writes=len(self.env.writes)
        self.setup.ensure_genealogy();self.assertEqual(self.env.custom,once);self.assertEqual(len(self.env.writes),writes)
        self.assertEqual(self.env.custom['Item'][1].role,'Existing Job Role')
    def test_existing_row_update_touches_read_only_and_never_owner_or_higher_level(self):
        self.setup.ensure_genealogy()
        updates=[w for w in self.env.writes if w[2]!='insert']
        self.assertEqual(updates,[('Item',ROLE,'read',1)])
        self.assertEqual(self.env.validations,[])
    def test_adversarial_metadata_defaults_cannot_enable_unrequested_rights(self):
        self.env.defaults={key:1 for key in self.env.defaults}
        self.setup.ensure_genealogy()
        unit=next(r for r in self.env.custom['CFG Kanban Handling Unit'] if r.role==ROLE)
        self.assertEqual(unit.if_owner,0);self.assertEqual(unit.permlevel,0)
        self.assertTrue(all(not unit.get(key) for key in self.setup.OTHER_RIGHTS))
    def test_guard_stays_enabled_and_rolls_back_the_whole_feature_on_late_mutation(self):
        before=deepcopy((self.env.custom,self.env.roles))
        def corrupt(row):
            if row.parent=='Company' and row.role==ROLE:row.write=1
        self.env.on_insert=corrupt
        with self.assertRaisesRegex(ValueError,'Company.*protected permission'):self.setup.ensure_genealogy()
        self.assertEqual((self.env.custom,self.env.roles),before)
        self.assertIn({},self.env.cache_clears)
    def test_foreign_hook_failure_restores_prior_permissions_and_new_role(self):
        def fail(row):raise RuntimeError('Injected native insert failure')
        self.env.on_insert=fail
        with self.assertRaisesRegex(RuntimeError,'Injected native'):self.setup.ensure_genealogy()
        self.assertEqual(self.env.custom,{});self.assertEqual(self.env.roles,set())

    def test_report_only_addition_also_uses_explicit_native_defaults(self):
        dt='CFG Kanban Handling Unit';role='CFG Kanban Inventory Viewer'
        self.env.roles.add(role)
        # Use a source whose effective matrix does not already contain Viewer.
        self.env.standard[dt]=[r for r in self.env.standard[dt] if r.role!=role]
        self.env.helper.ensure_read_permission(dt,role,report=True)
        row=next(r for r in self.env.custom[dt] if r.role==role)
        self.assertEqual((row.read,row.report),(1,1))
        self.assertTrue(all(not row.get(right) for right in self.setup.OTHER_RIGHTS if right!='report'))
        self.assertEqual(self.env.validations,[])
    def test_existing_row_hook_cannot_change_another_right_during_read_update(self):
        before=deepcopy((self.env.custom,self.env.roles))
        def corrupt(row):
            if row.parent=='Item' and row.role==ROLE:row.share=1
        self.env.on_update=corrupt
        with self.assertRaisesRegex(ValueError,'Item.*protected permission'):self.setup.ensure_genealogy()
        self.assertEqual((self.env.custom,self.env.roles),before)
