"""Actual installer against pinned native v15 helpers and metadata-default adapters."""
from copy import deepcopy
from unittest import TestCase

from cfg_kanban.tests.genealogy_fixture import Row, ROLE, DRIVER_ROLE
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
        self.setup.ensure_genealogy();self.assertEqual(self.env.roles,set(self.setup.READ_ROLES))
        for dt,rows in self.env.custom.items():
            original=self.env.original[dt]
            self.assertEqual(self.setup.signature(Row(permissions=rows),exclude_feature_read=True),
                self.setup.signature(Row(permissions=original),exclude_feature_read=True))
            nonowner=next(r for r in rows if r.role==ROLE and not r.get('permlevel') and not r.get('if_owner'))
            self.assertEqual(nonowner.read,1)
            if dt!='Item':self.assertTrue(all(not nonowner.get(right) for right in self.setup.OTHER_RIGHTS))
            driver=next(r for r in rows if r.role=='CFG Driver Route Operator' and not r.get('permlevel') and not r.get('if_owner'))
            self.assertEqual(driver.read,1)
            self.assertTrue(all(not driver.get(right) for right in self.setup.OTHER_RIGHTS))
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

    def test_existing_driver_mutation_owner_and_higher_level_rights_are_preserved(self):
        driver_rows = [
            Row(role=DRIVER_ROLE, permlevel=0, if_owner=0, read=0, create=1, write=1, submit=1,
                cancel=1, delete=1, report=1, export=1),
            Row(role=DRIVER_ROLE, permlevel=1, if_owner=0, read=1, write=1),
            Row(role=DRIVER_ROLE, permlevel=0, if_owner=1, read=1, write=1),
        ]
        self.env.standard['Item'] += deepcopy(driver_rows)
        self.env.roles.add(DRIVER_ROLE)
        before = self.setup.signature(self.env.f.get_meta('Item'), exclude_feature_read=True)
        self.setup.ensure_genealogy()
        after = self.env.f.get_meta('Item')
        self.assertEqual(before, self.setup.signature(after, exclude_feature_read=True))
        actual = [row for row in after.permissions if row.role == DRIVER_ROLE]
        self.assertEqual(len(actual), 3)
        for original, saved in zip(driver_rows, actual):
            for field in ('permlevel', 'if_owner', *self.setup.OTHER_RIGHTS):
                self.assertEqual(original.get(field) or 0, saved.get(field) or 0, field)
        self.assertEqual(actual[0].read, 1)
        self.assertIn(('Item', DRIVER_ROLE, 'read', 1), self.env.writes)
        self.assertEqual(self.env.validations, [])

    def test_driver_read_insertion_cannot_leak_an_extra_right_and_rolls_back_all_types(self):
        before = deepcopy((self.env.custom, self.env.roles))
        def corrupt(row):
            if row.parent == 'Company' and row.role == DRIVER_ROLE:
                row.export = 1
        self.env.on_insert = corrupt
        with self.assertRaisesRegex(ValueError, 'Company.*protected permission'):
            self.setup.ensure_genealogy()
        self.assertEqual((self.env.custom, self.env.roles), before)

    def test_existing_driver_read_update_cannot_modify_other_permissions(self):
        self.env.standard['Item'].append(Row(role=DRIVER_ROLE, permlevel=0, if_owner=0, read=0))
        before = deepcopy((self.env.custom, self.env.roles))
        def corrupt(row):
            if row.parent == 'Item' and row.role == DRIVER_ROLE:
                row.submit = 1
        self.env.on_update = corrupt
        with self.assertRaisesRegex(ValueError, 'Item.*protected permission'):
            self.setup.ensure_genealogy()
        self.assertEqual((self.env.custom, self.env.roles), before)

    def test_custom_page_roles_append_driver_only_and_preserve_existing_members(self):
        self.env.page_roles['Custom Genealogy'] = [Row(role='Custom Viewer'), Row(role='Kanban Terminal')]
        self.setup.ensure_genealogy()
        self.assertEqual([row.role for row in self.env.page_roles['Custom Genealogy']],
                         ['Custom Viewer', 'Kanban Terminal', DRIVER_ROLE])
        once = deepcopy((self.env.page_roles, self.env.writes))
        self.setup.ensure_genealogy()
        self.assertEqual((self.env.page_roles, self.env.writes), once)

    def test_page_save_failure_rolls_back_source_grants_and_keeps_existing_page_roles(self):
        self.env.page_roles['Custom Genealogy'] = [Row(role='Custom Viewer')]
        before = deepcopy((self.env.custom, self.env.roles, self.env.page_roles))
        def fail(page):
            raise RuntimeError('Injected Page role save failure')
        self.env.on_page_save = fail
        with self.assertRaisesRegex(RuntimeError, 'Page role save'):
            self.setup.ensure_genealogy()
        self.assertEqual((self.env.custom, self.env.roles, self.env.page_roles), before)
