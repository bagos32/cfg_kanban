"""Real Manifest scan/prepare and scoped stock readers with offline ERP adapters."""
import ast
import hashlib
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cfg_kanban.tests import test_dispatch_stock_bridge as stock_fixture
from cfg_kanban.tests import test_dispatch_e3_behavior as e3_fixture

ROOT = Path(__file__).resolve().parents[1]
Row = stock_fixture.Row
MANIFEST = 'CFG Kanban Movement Manifest'
ROUTE = 'CFG Kanban Logistics Route'
ALLOC = 'CFG Kanban Dispatch Allocation'


def load(path, scope, names=None):
    nodes = []
    for node in ast.parse((ROOT / path).read_text()).body:
        if isinstance(node, ast.FunctionDef) and (names is None or node.name in names):
            node.decorator_list = []; nodes.append(node)
        elif names is None and isinstance(node, ast.Assign): nodes.append(node)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), path, 'exec'), scope)
    return scope


class Doc(Row):
    def append(self, field, values):
        row = Doc(values); row.name = 'ML-' + str(len(self[field]) + 1)
        self[field].append(row); return row
    def save(self, **kwargs): return self
    def db_set(self, field, value=None, **kwargs):
        self.update(field if isinstance(field, dict) else {field: value})


class TestManifestLoadingBridge(unittest.TestCase):
    def setUp(self):
        self.c = stock_fixture.TestDispatchStockBridge(); self.c.setUp(); self.addCleanup(self.c.doCleanups)
        self.f, self.data, self.op, self.session = self.c.f, self.c.data, self.c.op, self.c.session
        self.op.can_complete = 1
        self.manifest = Doc(doctype=MANIFEST, name='KMF-1', state='Draft', logistics_route='ROUTE', lines=[],
            source_company=self.c.plan.company, source_warehouse=self.c.plan.source_warehouse,
            destination_company=self.c.plan.company, destination_warehouse='LORRY', total_quantity=24,
            manifest_type='Internal Warehouse Transfer', internal_transfer_mode='Direct Transfer', inventory_control_mode='ERP Stock')
        self.route = Doc(doctype=ROUTE, name='ROUTE', active=1, source_company=self.manifest.source_company,
            source_warehouse=self.manifest.source_warehouse, destination_company=self.manifest.destination_company,
            destination_warehouse='LORRY', dispatch_responsibility='Logistics Dispatch')
        self.data[MANIFEST] = {self.manifest.name: self.manifest}; self.data[ROUTE] = {'ROUTE': self.route}
        for field in ('source_company', 'source_warehouse', 'destination_company', 'destination_warehouse',
                      'logistics_route', 'dispatch_plan', 'dispatch_plan_line', 'handling_unit', 'allocated_qty'):
            self.c.b.fields[field] = Row(fieldname=field, permlevel=0)
        for name in (MANIFEST, ALLOC):
            meta = Row(self.c.b.meta[stock_fixture.PLAN]); meta.name = name; self.c.b.meta[name] = meta
        planning = sys.modules['cfg_kanban.services.dispatch_planning']
        planning._view_all = self.c.b.planning._view_all
        planning._responsibilities = self.c.b.planning._responsibilities
        load('services/dispatch_stock_bridge.py', self.c.ns)
        module = types.ModuleType('cfg_kanban.services.dispatch_stock_bridge'); module.__dict__.update(self.c.ns)
        patcher = patch.dict(sys.modules, {module.__name__: module}); patcher.start(); self.addCleanup(patcher.stop)
        self.reader_module = module
        foundation = types.ModuleType('cfg_kanban.services.logistics_foundation')
        foundation.assert_erp_stock = self.c.foundation['assert_erp_stock']
        containers = types.ModuleType('cfg_kanban.services.container_contents')
        containers.assert_not_loaded_in_container = Mock()
        containers.assert_container_not_in_open_delivery = Mock()
        containers.active_container_membership = lambda name: Row(container_handling_unit='CONTAINER')
        containers.active_container_contents = lambda name: [Row(content_handling_unit=self.c.unit.name)]
        patcher = patch.dict(sys.modules, {foundation.__name__: foundation, containers.__name__: containers})
        patcher.start(); self.addCleanup(patcher.stop)
        self.unit = self.c.unit; self.unit.update(tag_kind='Main Stock Tag', handling_unit_id='TAG1')
        self.events = []; self.ledger = []
        def require(token, action):
            if token != 'TOKEN' or not self.op.get({'start': 'can_start', 'complete': 'can_complete'}[action]):
                raise PermissionError('Operator action denied')
            return self.op, self.session
        self.api = load('api/logistics.py', dict(frappe=self.f,
            flt=lambda x: float(x or 0), cint=lambda x: int(x or 0), now_datetime=lambda: stock_fixture.NOW,
            canonical_key=lambda *x: hashlib.sha256(json.dumps(x, default=str).encode()).hexdigest(),
            require_operator=require, get_manifest=lambda *a: self.manifest,
            resolve_logistics_scan=lambda value: dict(identity_type='Handling Unit', name=self.unit.name),
            _lock_manifest_inventory_control_mode=Mock(return_value=False), _validate_transfer_manifest_quantity=Mock(),
            _assert_not_in_other_open_manifest=Mock(),
            record=lambda kind, **values: self.events.append((kind, values)),
            post_quantity_event=lambda **values: self.ledger.append(values)),
            {'scan_dispatch_tag', 'prepare_manifest', '_assert_erp_stock', '_validate_dispatch_unit',
             '_scan_dispatch_container', '_validate_dispatch_container', '_validate_manifest_container_groups',
             '_require_route_responsibility', '_responsibilities', '_can_view_all'})

    def scan(self): return self.api['scan_dispatch_tag']('KMF-1', 'TAG1', 'SCAN-1', 'TOKEN')
    def prepare(self): return self.api['prepare_manifest']('KMF-1', 'PREPARE-1', 'TOKEN')

    def test_native_goods_scan_and_prepare_need_no_mirror_or_private_user(self):
        self.c.enable_native();self.c.setup.execution_user='NOT-CONFIGURED'
        self.scan();self.scan();self.assertEqual(len(self.manifest.lines),1)
        self.prepare();self.assertEqual(self.manifest.state,'Prepared')
        self.assertEqual(len(self.ledger),1)
        self.assertTrue(self.c.native_calls);self.assertFalse(self.c.ledger_reads)
        self.f.set_user.assert_not_called()
    def test_native_manifest_read_is_required_before_goods_are_added(self):
        self.c.enable_native();self.c.native_denied.add(MANIFEST)
        with self.assertRaisesRegex(PermissionError,'Native ERP Read'):self.scan()
        self.assertFalse(self.manifest.lines);self.assertFalse(self.ledger)
    def test_native_read_revocation_between_scan_and_prepare_blocks_the_prepare(self):
        self.c.enable_native();self.scan();self.c.native_denied.add('Item')
        with self.assertRaises(PermissionError):self.prepare()
        self.assertEqual(self.manifest.state,'Draft');self.assertFalse(self.ledger)
    def test_native_source_still_requires_complete_permission_and_sufficient_stock(self):
        self.c.enable_native();self.c.ledger_qty=1
        with self.assertRaisesRegex(ValueError,'below requested quantity'):self.scan()
        self.c.ledger_qty=30;self.scan();self.op.can_complete=0
        with self.assertRaises(PermissionError):self.prepare()
        self.assertFalse(self.ledger)
    def test_native_plain_manifest_still_requires_the_exact_active_route(self):
        self.c.enable_native();self.route.source_warehouse='OTHER'
        with self.assertRaises(PermissionError):self.scan()
        self.assertFalse(self.manifest.lines);self.assertFalse(self.c.native_calls)
    def test_native_plan_loading_keeps_exact_allocation_and_manifest_binding(self):
        self.c.enable_native()
        plan=self.c.plan;plan.movement_manifest='PLAN-MANIFEST'
        allocation=Doc(doctype=ALLOC,name='ALLOC',dispatch_plan=plan.name,dispatch_plan_line=self.c.line.name,
            handling_unit=self.unit.name,allocated_qty=24,item_code=self.unit.item_code,stock_uom=self.unit.stock_uom,
            source_company=plan.company,source_warehouse=plan.source_warehouse,state='Reserved',movement_manifest='PLAN-MANIFEST')
        manifest=Doc(doctype=MANIFEST,name='PLAN-MANIFEST',dispatch_plan=plan.name,source_company=plan.company,
            source_warehouse=plan.source_warehouse,lines=[],state='Draft')
        self.assertIsNone(self.reader_module.reader(self.c.setup.name,plan,self.c.line,self.unit,self.op,self.session,
            allocation=allocation,manifest=manifest))
        allocation.dispatch_plan='OTHER'
        with self.assertRaises(PermissionError):
            self.reader_module.reader(self.c.setup.name,plan,self.c.line,self.unit,self.op,self.session,
                allocation=allocation,manifest=manifest)

    def test_real_goods_scan_and_prepare_work_without_native_item_or_driver_role(self):
        self.scan(); self.assertEqual(len(self.manifest.lines), 1)
        self.prepare(); self.assertEqual(self.manifest.state, 'Prepared')
        self.assertEqual(len(self.ledger), 1)
        self.assertFalse(self.c.native_calls)
        self.assertFalse(self.f.has_permission('Item', 'read', user=self.session.terminal_user))
        self.f.set_user.assert_not_called()

    def test_bridge_off_reproduces_native_item_denial_before_adding_goods(self):
        self.c.setup.allow_dispatch_reservations = 0
        with self.assertRaisesRegex(PermissionError, 'No permission for Item'): self.scan()
        self.assertFalse(self.manifest.lines); self.assertFalse(self.ledger)

    def test_insufficient_stock_blocks_goods_scan_and_prepare(self):
        self.c.ledger_qty = 1
        with self.assertRaisesRegex(ValueError, 'below requested quantity'): self.scan()
        self.assertFalse(self.manifest.lines)
        self.c.ledger_qty = 30; self.scan(); self.c.ledger_qty = 1
        with self.assertRaisesRegex(ValueError, 'below requested quantity'): self.prepare()
        self.assertEqual(self.manifest.state, 'Draft'); self.assertFalse(self.ledger)

    def test_duplicate_goods_scan_does_not_add_a_second_line(self):
        self.scan(); self.scan(); self.assertEqual(len(self.manifest.lines), 1)

    def test_permissions_are_rechecked_between_scan_and_prepare(self):
        self.scan(); self.op.erp_bridge_roles = []
        with self.assertRaises(PermissionError): self.prepare()
        self.assertEqual(self.manifest.state, 'Draft'); self.assertFalse(self.ledger)

    def test_prepare_uses_complete_permission_instead_of_requiring_start(self):
        self.scan(); self.op.can_start = 0
        self.prepare(); self.assertEqual(self.manifest.state, 'Prepared')

    def test_missing_start_and_complete_permissions_are_refused(self):
        self.op.can_start = 0
        with self.assertRaises(PermissionError): self.scan()
        self.op.can_start = 1; self.scan(); self.op.can_complete = 0
        with self.assertRaises(PermissionError): self.prepare()

    def test_wrong_company_source_qc_and_reserved_stock_remain_blocked(self):
        for field, value in [('inventory_company', 'Company B'), ('current_warehouse', 'OTHER'),
                              ('quality_state', 'Hold'), ('identity_state', 'Archived'), ('reserved_qty', 1)]:
            old = self.unit[field]; self.unit[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): self.scan()
            self.unit[field] = old
        self.assertFalse(self.manifest.lines)

    def test_route_snapshot_mismatch_and_foreign_role_scope_are_refused(self):
        self.route.source_warehouse = 'OTHER'
        with self.assertRaises(PermissionError): self.scan()
        self.route.source_warehouse = self.manifest.source_warehouse
        self.op.erp_bridge_roles[0].company = 'Company B'
        with self.assertRaises(PermissionError): self.scan()

    def test_manifest_and_item_field_read_are_checked(self):
        saved = self.c.b.meta[MANIFEST].permissions; self.c.b.meta[MANIFEST].permissions = []
        with self.assertRaises(PermissionError): self.scan()
        self.c.b.meta[MANIFEST].permissions = saved
        self.c.b.fields['stock_uom'].permlevel = 1
        with self.assertRaises(PermissionError): self.scan()

    def test_container_contents_use_the_same_bridge_without_changing_scan_workflow(self):
        container = Doc(self.unit); container.name = 'CONTAINER'; container.tag_kind = 'Reusable Container'
        self.data[stock_fixture.HU][container.name] = container
        self.api['resolve_logistics_scan'] = lambda value: dict(identity_type='Handling Unit', name=container.name)
        self.scan(); self.assertEqual(len(self.manifest.lines), 1)
        self.assertEqual(self.manifest.lines[0].container_handling_unit, container.name)
        self.assertFalse(self.c.native_calls)

    def test_existing_private_worker_path_keeps_native_checks(self):
        self.f.session.user = 'private@example.com'
        with patch.object(self.reader_module, 'manifest_reader', side_effect=AssertionError('Must retain worker adapter')):
            with self.assertRaisesRegex(PermissionError, 'No permission for Item'): self.scan()
        self.assertTrue(self.c.native_calls)

    def test_second_company_uses_its_own_bridge_without_using_default_company(self):
        secondary = 'Company B'; wh = 'SECONDARY'
        second = Doc(self.c.setup); second.name = secondary; second.company = secondary
        self.data[stock_fixture.BRIDGE][secondary] = second
        self.op.erp_bridge_roles.append(Row(erp_role='Dispatch Supervisor', company=secondary, responsibility='Logistics Dispatch'))
        self.manifest.source_company = self.manifest.destination_company = secondary
        self.manifest.source_warehouse = wh; self.route.source_company = self.route.destination_company = secondary
        self.route.source_warehouse = wh; self.unit.inventory_company = secondary; self.unit.current_warehouse = wh
        self.data['Warehouse'][wh] = Doc(doctype='Warehouse', name=wh, company=secondary, is_group=0, disabled=0)
        self.scan(); self.prepare(); self.assertEqual(self.manifest.state, 'Prepared')
        self.assertEqual(self.c.ledger_reads[0][0]['warehouse'], wh)

    def test_plan_allocation_and_manifest_binding_is_enforced_for_loading_reader(self):
        plan = self.c.plan; plan.movement_manifest = 'PLAN-MANIFEST'
        allocation = Doc(doctype=ALLOC, name='ALLOC', dispatch_plan=plan.name, dispatch_plan_line=self.c.line.name,
            handling_unit=self.unit.name, allocated_qty=24, item_code=self.unit.item_code, stock_uom=self.unit.stock_uom,
            source_company=plan.company, source_warehouse=plan.source_warehouse, state='Reserved', movement_manifest='PLAN-MANIFEST')
        manifest = Doc(doctype=MANIFEST, name='PLAN-MANIFEST', dispatch_plan=plan.name, source_company=plan.company,
            source_warehouse=plan.source_warehouse, lines=[], state='Draft')
        read = self.reader_module.reader(self.c.setup.name, plan, self.c.line, self.unit, self.op, self.session,
                                         allocation=allocation, manifest=manifest)
        self.assertEqual(read(self.unit, plan.source_warehouse), 30)
        allocation.dispatch_plan = 'OTHER'
        with self.assertRaises(PermissionError):
            self.reader_module.reader(self.c.setup.name, plan, self.c.line, self.unit, self.op, self.session,
                                      allocation=allocation, manifest=manifest)

    def test_untagged_loading_uses_bound_quantity_and_keeps_commitment_comparison(self):
        plan = self.c.plan
        allocation = Doc(doctype=ALLOC, name='ALLOC', dispatch_plan=plan.name, dispatch_plan_line=self.c.line.name,
            handling_unit=None, allocated_qty=24, item_code=self.unit.item_code, stock_uom=self.unit.stock_uom,
            source_company=plan.company, source_warehouse=plan.source_warehouse, state='Reserved')
        reader = self.reader_module.reader(self.c.setup.name, plan, self.c.line, None, self.op, self.session,
                                           allocation=allocation)
        self.assertEqual(reader(None, plan.source_warehouse), 30)
        funcs = types.ModuleType('cfg_kanban.services.dispatch_fulfilment')
        funcs.active_untagged_delivery_qty = lambda *a: 0
        funcs.waiting_prepared_untagged_qty = lambda *a: 0
        check = load('services/dispatch_planning.py', dict(frappe=self.f, flt=lambda x: float(x or 0)),
                     {'_assert_untagged_allocation_available'})['_assert_untagged_allocation_available']
        with patch.dict(sys.modules, {funcs.__name__: funcs}), patch.dict(self.f.db, sql=lambda *a: [(24,)]):
            with self.assertRaisesRegex(ValueError, 'commitments require'): check(allocation, balance_reader=reader)


class TestPlanLoadingWiring(unittest.TestCase):
    def setUp(self):
        self.c = e3_fixture.TestDispatchE3Behavior(); self.c.setUp(); self.addCleanup(self.c.doCleanups)
        names = {'claim_dispatch_vehicle', '_assert_e3_allocations_ready', '_assert_loading_tag_stock',
                 '_loading_stock_reader', '_reservation_stock_reader', '_plan_line',
                 'confirm_plan_tag_loaded', 'confirm_dispatch_untagged_loaded', 'validate_plan_manifest_for_prepare'}
        load('services/dispatch_planning.py', self.c.fn, names)
        self.calls = []
        def scoped(plan, allocation, operator, session, unit=None, manifest=None, action='start'):
            self.calls.append((plan.name, allocation.name, unit.name if unit else None, action))
            return lambda unit, warehouse: 5
        self.c.fn['_loading_stock_reader'] = scoped

    def test_lorry_claim_loading_scan_and_prepare_use_bound_stock_context(self):
        self.c.claim(); self.c.load()
        self.c.fn['validate_plan_manifest_for_prepare'](self.c.manifest(), self.c.operator, self.c.session)
        self.assertEqual([row[3] for row in self.calls], ['start', 'start', 'complete'])
        self.assertTrue(self.c.erp_stock.call_args.kwargs.get('balance_reader'))


if __name__ == '__main__': unittest.main()
