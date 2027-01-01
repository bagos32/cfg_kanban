"""Real scoped Reader + Logistics lookup; SQLite/native adapters, not site acceptance."""
import ast
import copy
import json
import sys
import types
import unittest
from unittest.mock import patch

from cfg_kanban.tests.genealogy_fixture import Fixture, Row, ROLE, DRIVER_ROLE, ROOT


class TestLogisticsStockReadAccess(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.close)
        self.fx.terminal(['All', 'Desk User'])
        self.fx.native_roles['executor'] += ['All', 'Desk User']
        # Model a normal native shared-master grant instead of manufacturing a
        # direct Read row for every mirrored business role in the fixture.
        self.fx.meta['UOM'].permissions = [Row(role='All', read=1, permlevel=0)]
        # The task-company adapter is separate from this shared stock Reader.
        # Keep its home-Company rule without importing the whole ERP task stack.
        adhoc = types.ModuleType('cfg_kanban.services.adhoc_tasks')
        adhoc.company_allowed = lambda profile, company: company == self.fx.f.db.get_value('Employee', profile.employee, 'company')
        self.fx.stack.enter_context(patch.dict(__import__('sys').modules, {adhoc.__name__:adhoc}))


    def actor(self):
        return (self.fx.doc('CFG Kanban Operator Profile', 'PROFILE-A'),
                self.fx.doc('CFG Kanban Operator Session', 'SESSION-A'))

    def reader(self, genealogy=False):
        profile, session = self.actor()
        return self.fx.access.Reader(profile=profile, session=session, genealogy=genealogy)

    def guard(self, name='HU-A'):
        return self.fx.access.assert_logistics_stock_read(self.fx.doc(self.fx.access.HU, name), *self.actor())

    def test_all_role_master_read_keeps_authorized_stock_tag_access(self):
        reader = self.guard()
        user, roles = reader.authority('A')
        self.assertEqual(user, 'executor')
        self.assertEqual(set(roles), {ROLE, 'All', 'Desk User'})
        self.assertTrue(reader.unit(self.fx.doc(self.fx.access.HU, 'HU-A')))
        self.assertTrue(reader.readable('UOM', self.fx.doc('UOM', 'Nos'), 'A'))

    def test_desk_user_base_read_is_supported_when_actually_assigned(self):
        self.fx.meta['UOM'].permissions = [Row(role='Desk User', read=1, permlevel=0)]
        self.guard()
        self.fx.native_roles['terminal'].remove('Desk User')
        with self.assertRaises(PermissionError):
            self.guard()

    def test_read_only_baseline_for_each_required_common_master(self):
        for dt in ('Company', 'Warehouse', 'Item', 'UOM'):
            old = self.fx.meta[dt].permissions
            self.fx.meta[dt].permissions = [Row(role='All', read=1, permlevel=0)]
            with self.subTest(doctype=dt):
                self.guard()
            self.fx.meta[dt].permissions = old

    def test_full_genealogy_and_print_use_the_same_baseline_without_stock_mutation(self):
        data = self.fx.service.get_handling_unit_genealogy(handling_unit='HU-A', operator_session_token='OP-A')
        self.assertEqual(data['focus']['visible_code'], 'TAG-A')
        report = self.fx.service.get_handling_unit_genealogy_print('HU-A', operator_session_token='OP-A')
        self.assertIn('TAG-A', report['html'])
        self.assertTrue(all(action == 'read' for _, action, _, _ in self.fx.native_calls))
        self.assertEqual(self.fx.stock_writes, [])

    def test_baseline_read_is_not_a_missing_or_disabled_company_mirror(self):
        for mappings in ([], [dict(erp_role=ROLE, company='B')],
                         [dict(erp_role=ROLE, company='A', effective_until='2026-12-30')]):
            self.fx.update('CFG Kanban Operator Profile', 'PROFILE-A', erp_bridge_roles=json.dumps(mappings))
            with self.subTest(mappings=mappings), self.assertRaises((PermissionError, ValueError)):
                # The empty-mapping native baseline lacks tag Read; no added
                # base role may turn that into a stock/genealogy entitlement.
                self.guard()

    def test_disabled_base_or_mirrored_role_does_not_supply_read(self):
        self.fx.update('Role', 'All', disabled=1)
        with self.assertRaises(PermissionError):
            self.guard()
        self.fx.update('Role', 'All', disabled=0)
        self.fx.update('Role', ROLE, disabled=1)
        with self.assertRaises(PermissionError):
            self.guard()

    def test_native_business_roles_are_never_unioned_into_mirrored_read(self):
        self.fx.native_roles['terminal'].append('Stock Manager')
        self.fx.meta[self.fx.access.HU].permissions = [Row(role='Stock Manager', read=1, permlevel=0)]
        with self.assertRaises(PermissionError):
            self.guard()

    def test_field_level_read_cannot_be_filled_from_terminal_manager_role(self):
        self.fx.native_roles['terminal'].append('Stock Manager')
        meta = self.fx.meta[self.fx.access.HU]
        meta.get_field('inventory_company').permlevel = 1
        meta.permissions.append(Row(role='Stock Manager', permlevel=1, read=1))
        with self.assertRaises(PermissionError):
            self.guard()

    def test_executor_document_and_field_read_remain_independent(self):
        self.fx.denied.add(('UOM', 'executor'))
        with self.assertRaises(PermissionError):
            self.guard()
        self.fx.denied.clear()
        self.fx.field_denials[(self.fx.access.HU, 'executor')] = {'handling_unit_id'}
        with self.assertRaises(PermissionError):
            self.guard()

    def test_company_warehouse_item_and_tag_user_permissions_still_apply(self):
        for dt, value in (('Company', 'B'), ('Warehouse', 'WH-B'), ('Item', 'RAW'),
                          (self.fx.access.HU, 'HU-B'), ('UOM', 'OTHER')):
            previous = copy.deepcopy(self.fx.user_permissions['terminal'].get(dt))
            self.fx.user_permissions['terminal'][dt] = [Row(doc=value, applicable_for=None)]
            with self.subTest(doctype=dt), self.assertRaises(PermissionError):
                self.guard()
            if previous is None:
                self.fx.user_permissions['terminal'].pop(dt)
            else:
                self.fx.user_permissions['terminal'][dt] = previous

    def test_foreign_company_not_mapped_cannot_use_terminal_manager_permissions(self):
        self.fx.native_roles['terminal'].append('Stock Manager')
        with self.assertRaises(PermissionError):
            self.guard('HU-B')

    def test_operation_scoped_mapping_stays_exact(self):
        self.fx.update('CFG Kanban Operator Profile', 'PROFILE-A',
            erp_bridge_roles=json.dumps([dict(erp_role=ROLE, company='A', operation='Pack')]))
        with self.assertRaises(PermissionError):
            self.guard()
        self.fx.update(self.fx.access.HU, 'HU-A', current_operation='Pack')
        self.guard()

    def test_base_roles_do_not_qualify_genealogy_without_a_qualifying_mirror(self):
        self.fx.update('CFG Kanban Operator Profile', 'PROFILE-A', erp_bridge_roles='[]')
        self.fx.native_roles['terminal'].append('Stock Manager')
        with self.assertRaises(PermissionError):
            self.fx.service.get_handling_unit_genealogy(handling_unit='HU-A', operator_session_token='OP-A')

    def test_basic_stock_read_does_not_require_full_genealogy_capability(self):
        self.fx.update('CFG Kanban Permission Bridge', 'A', allow_material_genealogy=0)
        self.guard()
        with self.assertRaises(PermissionError):
            self.fx.service.get_handling_unit_genealogy(handling_unit='HU-A', operator_session_token='OP-A')

    def test_driver_mirror_qualifies_genealogy_but_hr_manager_alone_does_not(self):
        driver, hr = 'CFG Driver Route Operator', 'HR Manager'
        self.fx.put('Role', hr, disabled=0)
        self.fx.update('CFG Kanban Operator Profile', 'PROFILE-A', erp_bridge_roles=json.dumps([
            dict(erp_role=driver, company='A'), dict(erp_role=hr, company='A')]))
        self.guard()
        result = self.lookup()
        self.assertTrue(result['can_view_genealogy'])
        data=self.fx.service.get_handling_unit_genealogy(handling_unit='HU-A',operator_session_token='OP-A')
        self.assertEqual(data['focus']['visible_code'],'TAG-A')
        self.fx.update('CFG Kanban Operator Profile','PROFILE-A',erp_bridge_roles=json.dumps([dict(erp_role=hr,company='A')]))
        with self.assertRaises(PermissionError):
            self.fx.service.get_handling_unit_genealogy(handling_unit='HU-A', operator_session_token='OP-A')

    def test_bridge_disable_and_executor_scope_denial_still_fail(self):
        self.fx.update('CFG Kanban Permission Bridge', 'A', enabled=0)
        with self.assertRaises(PermissionError):
            self.guard()
        self.fx.update('CFG Kanban Permission Bridge', 'A', enabled=1)
        self.fx.denied.add((self.fx.access.HU, 'executor'))
        with self.assertRaises(PermissionError):
            self.guard()

    def lookup(self, identity=None):
        node = next(node for node in ast.parse((ROOT/'api/logistics.py').read_text()).body
                    if isinstance(node, ast.FunctionDef) and node.name == 'lookup_logistics_tag')
        node.decorator_list = []
        def stub(name, **attributes):
            module = types.ModuleType('cfg_kanban.services.'+name)
            module.__dict__.update(attributes)
            return module
        modules = {
            'cfg_kanban.services.container_contents': stub('container_contents', container_status_for_unit=lambda unit:None),
            'cfg_kanban.services.stock_certificate_view': stub('stock_certificate_view', details=lambda *a:dict(items=[], notices=[])),
            'cfg_kanban.services.stock_activity': stub('stock_activity', activity=lambda *a:dict(items=[], notices=[])),
            'cfg_kanban.services.serial_evidence': stub('serial_evidence', active_serials_for_unit=lambda name:[]),
            'cfg_kanban.services.output_declarations': stub('output_declarations', pending_identity=lambda scan:None),
        }
        namespace = dict(frappe=self.fx.f, require_operator=self.fx.auth.require_operator,
            _resolve_kanban_card_scan=lambda scan:None,
            resolve_logistics_scan=lambda scan:identity or dict(identity_type='Handling Unit', name='HU-A', visible_code='TAG-A'),
            _authorized_route_names=lambda profile:[], can_stock_retag=lambda profile:False,
            _can_view_all=lambda profile:False, _responsibilities=lambda profile:set())
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'logistics.py', 'exec'), namespace)
        with patch.dict(__import__('sys').modules, modules):
            return namespace['lookup_logistics_tag']('TAG-A', 'OP-A')

    def test_real_lookup_returns_stock_with_genealogy_button_off_when_not_enabled(self):
        self.fx.update('CFG Kanban Permission Bridge', 'A', allow_material_genealogy=0)
        result = self.lookup()
        self.assertEqual(result['handling_unit']['name'], 'HU-A')
        self.assertFalse(result['can_view_genealogy'])
        self.assertEqual(self.fx.stock_writes, [])

    def test_real_lookup_can_offer_authorized_genealogy_without_new_native_roles(self):
        result = self.lookup()
        self.assertTrue(result['can_view_genealogy'])
        self.assertNotIn('Stock Manager', self.fx.native_roles['terminal'])

    def test_real_lookup_unauthorized_root_remains_a_403_style_permission_error(self):
        with self.assertRaises(PermissionError):
            self.lookup(dict(identity_type='Handling Unit', name='HU-B', visible_code='SECRET-B'))

    def test_unmaterialized_range_is_not_treated_as_existing_stock(self):
        result = self.lookup(dict(identity_type='Tag Range Candidate', name='STK0188', visible_code='STK0188', state='Unmaterialized'))
        self.assertIsNone(result['handling_unit'])
        self.assertEqual(result['identity']['state'], 'Unmaterialized')
        self.assertFalse(self.fx.f.db.exists(self.fx.access.HU, 'STK0188'))


class TestDriverGenealogyAccess(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.close)
        self.api = self.fx.service
        self.fx.put('Role', 'HR Manager', disabled=0)
        self.fx.terminal(['All', 'Desk User'])
        self.fx.native_roles['executor'] += ['All', 'Desk User']
        self.mapping()

    def mapping(self, **scope):
        self.fx.update('CFG Kanban Operator Profile', 'PROFILE-A', erp_bridge_roles=json.dumps([
            dict(erp_role=DRIVER_ROLE, company='A', **scope), dict(erp_role='HR Manager', company='A')]))

    def read(self, name='HU-A'):
        return self.api.get_handling_unit_genealogy(handling_unit=name, operator_session_token='OP-A')

    def native_driver(self):
        self.fx.f.session.user = 'stock-a'
        self.fx.f.local.session_obj.user = 'stock-a'
        self.fx.native_roles['stock-a'] = [DRIVER_ROLE]

    def test_native_driver_can_view_and_print_without_stock_or_hr_role(self):
        self.native_driver()
        self.fx.production()
        data = self.api.get_handling_unit_genealogy(handling_unit='HU-A')
        self.assertEqual(data['focus']['visible_code'], 'TAG-A')
        self.assertIn('RAW-TAG', json.dumps(data, default=str))
        self.assertEqual(data['permission_mode'], 'Native ERP User')
        html = self.api.get_handling_unit_genealogy_print('HU-A')['html']
        self.assertIn('TAG-A', html)
        self.assertNotIn('SECRET-B', html)
        self.assertTrue(all(action == 'read' for _, action, _, _ in self.fx.native_calls))
        self.assertEqual(self.fx.stock_writes, [])

    def test_native_driver_requires_explicit_company_and_rechecks_linked_root(self):
        self.native_driver()
        with self.assertRaises(PermissionError):
            self.api.get_handling_unit_genealogy(handling_unit='HU-B')
        self.fx.user_permissions['stock-a'] = {}
        with self.assertRaisesRegex(PermissionError, 'explicit Company'):
            self.api.get_handling_unit_genealogy(handling_unit='HU-A')

    def test_driver_mirror_views_and_prints_exact_evidence_with_foreign_segments_masked(self):
        self.fx.production()
        self.fx.certificates()
        data = self.read()
        text = json.dumps(data, default=str)
        for value in ('TAG-A', 'RAW-TAG', 'WO-A', 'JOB-A', 'RUN-1', 'PRINT'):
            self.assertIn(value, text)
        for value in ('SECRET-B', 'HU-B', 'WH-B', '98765', '989898', 'PRIVATE-AUTH', 'PRIVATE-CAPTURE'):
            self.assertNotIn(value, text)
        html = self.api.get_handling_unit_genealogy_print('HU-A', operator_session_token='OP-A')['html']
        self.assertIn('TAG-A', html)
        self.assertNotIn('SECRET-B', html)
        self.assertEqual(data['permission_mode'], 'Mirrored ERP Roles')
        self.assertTrue(any(user == 'executor' for _, _, user, _ in self.fx.native_calls))
        self.assertTrue(all(action == 'read' for _, action, _, _ in self.fx.native_calls))
        self.assertEqual(self.fx.stock_writes, [])

    def test_driver_mirror_does_not_delegate_native_erp_forms(self):
        with self.assertRaisesRegex(PermissionError, 'native ERP forms are not delegated'):
            self.api.open_genealogy_reference('HU-A', 'Stock Entry', 'SECRET-STE-B', operator_session_token='OP-A')

    def test_hr_only_mirror_cannot_borrow_terminal_native_driver_or_manager(self):
        self.fx.native_roles['terminal'] += [DRIVER_ROLE, 'Stock Manager']
        self.fx.update('CFG Kanban Operator Profile', 'PROFILE-A', erp_bridge_roles=json.dumps([
            dict(erp_role='HR Manager', company='A')]))
        with self.assertRaises(PermissionError):
            self.read()
        with self.assertRaises(PermissionError):
            self.api.get_handling_unit_genealogy_print('HU-A', operator_session_token='OP-A')

    def test_hr_only_native_user_is_not_qualified(self):
        self.native_driver()
        self.fx.native_roles['stock-a'] = ['HR Manager']
        with self.assertRaisesRegex(PermissionError, 'requires CFG Kanban'):
            self.api.get_handling_unit_genealogy(handling_unit='HU-A')

    def test_native_driver_on_terminal_still_needs_current_employee_session(self):
        self.fx.native_roles['terminal'] += [DRIVER_ROLE]
        with self.assertRaisesRegex(ValueError, 'operator QR'):
            self.api.get_handling_unit_genealogy(handling_unit='HU-A')
        self.fx.update('CFG Kanban Operator Session', 'SESSION-A', expires_on='2026-12-30 09:00:00')
        with self.assertRaises((ValueError, PermissionError)):
            self.read()

    def test_disabled_or_expired_driver_is_not_replaced_by_hr_mirror(self):
        self.fx.update('Role', DRIVER_ROLE, disabled=1)
        with self.assertRaises(PermissionError):
            self.read()
        self.fx.update('Role', DRIVER_ROLE, disabled=0)
        self.mapping(effective_until='2026-12-30')
        with self.assertRaises(PermissionError):
            self.read()

    def test_driver_mapping_operation_and_workstation_scopes_are_not_broadened(self):
        for scope in (dict(operation='Pack'), dict(workstation='STATION-A'), dict(responsibility='DELIVERY')):
            self.mapping(**scope)
            with self.subTest(scope=scope), self.assertRaises(PermissionError):
                self.read()

    def test_driver_company_warehouse_executor_and_bridge_ceilings_still_apply(self):
        with self.assertRaises(PermissionError):
            self.read('HU-B')
        self.fx.user_permissions['terminal']['Warehouse'] = [Row(doc='WH-B', applicable_for=None)]
        with self.assertRaises(PermissionError):
            self.read()
        self.fx.user_permissions['terminal'].pop('Warehouse')
        self.fx.denied.add((self.fx.access.HU, 'executor'))
        with self.assertRaises(PermissionError):
            self.read()
        self.fx.denied.clear()
        self.fx.update('CFG Kanban Permission Bridge', 'A', allow_material_genealogy=0)
        with self.assertRaises(PermissionError):
            self.read()

    def test_driver_print_rechecks_revoked_mirror_and_field_permissions(self):
        self.read()
        self.fx.field_denials[(self.fx.access.HU, 'executor')] = {'handling_unit_id'}
        with self.assertRaises(PermissionError):
            self.api.get_handling_unit_genealogy_print('HU-A', operator_session_token='OP-A')
        self.fx.field_denials.clear()
        self.fx.update('CFG Kanban Operator Profile', 'PROFILE-A', erp_bridge_roles='[]')
        with self.assertRaises(PermissionError):
            self.api.get_handling_unit_genealogy_print('HU-A', operator_session_token='OP-A')

    def test_unused_stk0188_is_registration_only_and_never_creates_stock(self):
        candidate = dict(identity_type='Tag Range Candidate', name='STK0188', visible_code='STK0188',
                         state='Unmaterialized', issued_company='A')
        resolver = sys.modules['cfg_kanban.services.logistics_foundation']
        with patch.object(resolver, 'resolve_logistics_scan', return_value=candidate):
            data = self.api.get_handling_unit_genealogy(scan_value='STK0188', operator_session_token='OP-A')
            self.assertFalse(data['activated'])
            self.assertEqual(data['evidence_level'], 'Registered identity only')
            self.assertIsNone(data['focus'])
            candidate['issued_company'] = 'B'
            with self.assertRaises(PermissionError):
                self.api.get_handling_unit_genealogy(scan_value='STK0188', operator_session_token='OP-A')
        self.assertFalse(self.fx.f.db.exists(self.fx.access.HU, 'STK0188'))
        self.assertEqual(self.fx.stock_writes, [])

    def test_page_shell_adds_driver_but_does_not_add_hr_manager(self):
        page = json.loads((ROOT/'cfg_kanban/page/material_genealogy/material_genealogy.json').read_text())
        roles = {row['role'] for row in page['roles']}
        self.assertTrue({ROLE, DRIVER_ROLE, 'Kanban Terminal', 'Stock Manager'} <= roles)
        self.assertNotIn('HR Manager', roles)


if __name__ == '__main__':
    unittest.main()
